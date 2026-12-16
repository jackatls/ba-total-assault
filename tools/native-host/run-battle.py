"""Run the original battle in an isolated process; equivalence is not assumed.

All data and observations stay in the explicitly selected local output folder.
The default path calls the untouched native battle methods.
"""
import argparse
from contextlib import ExitStack, nullcontext
import ctypes as C
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from managed_effects import EffectReader
from native_input import validate_native_input, read_native_input, restore_native_input

spec = importlib.util.spec_from_file_location('restore_setting', Path(__file__).with_name('restore-setting.py'))
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)
P = C.c_void_p
STATE = 'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604'
WRAPPER = 'MX.Visual.Battles.O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56, BlueArchive'
COST_FIELDS = ['Oc1f93d48b603aaa34d662940d00e47746bbdaa75a3a883f98363f1065704ef4e',
               'Ob068340ef3867c90529eabeaa25fdf63cc8855f735950ca0a282d23bbfe5231c',
               'O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62']


def batch_counters(helper):
    read = getattr(helper, 'ba_entity_batch_counters', None)
    if not read:
        return None
    names = ('resets', 'uncached', 'builds', 'hits', 'entities', 'spawners',
             'misses', 'invalidations', 'empty', 'malformed')
    values = (C.c_uint64 * len(names))()
    read.argtypes, read.restype = [C.POINTER(C.c_uint64)], None
    read(values)
    return dict(zip(names, values))


def process_affinity():
    current, system = C.c_size_t(), C.c_size_t()
    query = C.WinDLL('kernel32', use_last_error=True).GetProcessAffinityMask
    query.argtypes, query.restype = [P, C.POINTER(C.c_size_t), C.POINTER(C.c_size_t)], C.c_int
    if not query(P(-1), C.byref(current), C.byref(system)):
        raise C.WinError(C.get_last_error())
    return current.value


def memory_query():
    class Counters(C.Structure):
        _fields_ = [('cb', C.c_uint32), ('page_faults', C.c_uint32)] + [(name, C.c_size_t) for name in
            ('peak_working_set', 'working_set', 'peak_paged_pool', 'paged_pool', 'peak_nonpaged_pool',
             'nonpaged_pool', 'pagefile', 'peak_pagefile', 'private_bytes')]
    query = C.WinDLL('kernel32', use_last_error=True).K32GetProcessMemoryInfo
    query.argtypes, query.restype = [P, C.POINTER(Counters), C.c_uint32], C.c_int
    return Counters, query


def process_memory(binding=None):
    Counters, query = binding or memory_query()
    counters = Counters()
    counters.cb = C.sizeof(counters)
    if not query(P(-1), C.byref(counters), counters.cb):
        raise C.WinError(C.get_last_error())
    return {name: getattr(counters, name) for name in ('working_set', 'peak_working_set', 'private_bytes')}


class BatchContext(C.Structure):
    _fields_ = [(name, P) for name in ('invoke', 'unbox', 'battle', 'update', 'pop_snapshot', 'state', 'update_direct', 'pop_direct', 'state_direct')]


class BatchResult(C.Structure):
    _fields_ = [('advanced', C.c_int32), ('finished', C.c_int32), ('exception', P), ('failed_operation', C.c_int32)]


class BatchProfile(C.Structure):
    _fields_ = [(name, C.c_uint64) for name in ('state_ticks', 'update_ticks', 'pop_ticks')]


class NativeBatch:
    def __init__(self, runtime, battle, library, direct=False, profile=False):
        self.runtime = runtime
        self.library = C.CDLL(str(library.resolve()))
        self.library.ba_loop_abi.restype = C.c_int32
        if self.library.ba_loop_abi() != 2:
            raise RuntimeError('Unsupported batching library ABI')
        klass = runtime.object_class(battle)
        methods = [runtime.method(klass, name.encode(), 0) for name in ('Update', 'PopSnapshot', STATE)]
        if not all(methods):
            raise RuntimeError('Native loop methods missing')
        self.context = BatchContext(C.cast(runtime.invoke, P), C.cast(runtime.unbox, P), battle, *methods,
                                    *[P.from_address(method).value for method in methods])
        self.profile = {name: 0 for name, _ in BatchProfile._fields_} if profile else None
        self.function = self.library.ba_profile_direct if profile else self.library.ba_advance_direct if direct else self.library.ba_advance
        self.function.argtypes = [C.POINTER(BatchContext), C.c_int32, C.POINTER(BatchResult)] + ([C.POINTER(BatchProfile)] if profile else [])
        self.function.restype = None

    def advance(self, count):
        result = BatchResult()
        if self.profile is not None:
            sample = BatchProfile()
            self.function(C.byref(self.context), count, C.byref(result), C.byref(sample))
            for name in self.profile:
                self.profile[name] += getattr(sample, name)
        else:
            self.function(C.byref(self.context), count, C.byref(result))
        if result.failed_operation or result.exception:
            typename = None
            if result.exception:
                self.runtime.keep(result.exception)
                typename = self.runtime.api('class_get_name', C.c_char_p, P)(self.runtime.object_class(result.exception)).decode()
            raise RuntimeError('Native batch operation ' + str(result.failed_operation) + ': ' + str(typename))
        if not 0 <= result.advanced <= count:
            raise RuntimeError('Invalid native loop update count')
        return result


class Observation:
    fast = False
    _primitives = None
    _skill_fields = (('frame', 'Frame'), ('characterId', 'CharId'), ('cost', 'Used'), ('level', 'Level'))

    def __init__(self, runtime, include_stats=False, include_buffs=False, include_internals=False, include_support=False, include_queues=False, include_world=False, include_boss_state=False):
        self.r = runtime
        self.include_stats = include_stats
        self.include_buffs = include_buffs
        self.include_internals = include_internals
        self.include_support = include_support
        self.effect_reader = EffectReader(self) if include_queues else None
        self.world_reader = EffectReader(self) if include_world else None
        self.include_boss_state = include_boss_state
        self.world_fields = {}
        self.indexed_uses = False
        self.use_polls = dict(indexed=0, fallback=0)
        self.cache_metadata = False
        self.methods, self.fields, self.scalar_types = {}, {}, {}

    def metadata_report(self):
        return dict(enabled=self.cache_metadata, fast=self.fast, methods=len(self.methods),
                    fields=len(self.fields), scalar_types=len(self.scalar_types))

    def call(self, obj, name, args=()):
        klass = self.r.object_class(obj)
        if self.cache_metadata:
            key = (klass, name, len(args))
            if key not in self.methods:
                method = self.r.method(klass, name.encode(), len(args))
                if not method:
                    raise RuntimeError('Method not found: ' + name)
                owner = self.r.api('method_get_class', P, P)(method)
                self.methods[key] = (method, self.r.is_value(owner))
            method, unbox = self.methods[key]
            return self.r.invoke_resolved(method, name, self.r.unbox(obj) if unbox else obj, args)
        method = self.r.method(klass, name.encode(), len(args))
        owner = self.r.api('method_get_class', P, P)(method) if method else klass
        return self.r.call(klass, name, self.r.unbox(obj) if self.r.is_value(owner) else obj, args)

    def field(self, obj, name):
        klass = self.r.object_class(obj)
        definition = self.fields.get((klass, name))
        if not definition:
            definition = self.r.field(klass, name.encode())
            if self.cache_metadata and definition:
                self.fields[klass, name] = definition
        if not definition:
            raise RuntimeError('Observation field missing: ' + name)
        return self.r.keep(self.r.api('field_get_value_object', P, P, P)(definition, obj))

    def scalar(self, obj):
        if not obj:
            return None
        r = self.r
        klass = r.object_class(obj)
        if klass not in self.scalar_types:
            name = r.api('class_get_name', C.c_char_p, P)(klass).decode()
            is_enum = name != 'String' and r.api('class_is_enum', C.c_bool, P)(klass)
            if self.cache_metadata:
                self.scalar_types[klass] = name, is_enum
        else:
            name, is_enum = self.scalar_types[klass]
        if name == 'String':
            return C.wstring_at(r.api('string_chars', P, P)(obj), r.api('string_length', C.c_int, P)(obj))
        if is_enum:
            return self.enum_scalar(obj, klass)
        primitives = self._primitives or {'Boolean': C.c_bool, 'Byte': C.c_uint8, 'SByte': C.c_int8,
                      'Int16': C.c_int16, 'UInt16': C.c_uint16, 'Int32': C.c_int32,
                      'UInt32': C.c_uint32, 'Int64': C.c_int64, 'UInt64': C.c_uint64,
                      'Single': C.c_float, 'Double': C.c_double}
        if self.fast and self._primitives is None:
            self._primitives = primitives
        if name in primitives:
            value = primitives[name].from_address(r.unbox(obj)).value
            return str(value) if name in ('Int64', 'UInt64') else value
        if name == 'EntityId':
            return C.c_int32.from_address(r.unbox(obj)).value
        if name == 'BasisPoint':
            return {'raw': str(C.c_int64.from_address(r.unbox(obj)).value), 'scale': 10000}
        if name in ('Vector2', 'Vector3'):
            return {axis: self.scalar(self.field(obj, axis)) for axis in ('x', 'y', 'z')[:int(name[-1])]}
        raise RuntimeError('Unsupported observation scalar: ' + name)

    def enum_scalar(self, obj, klass):
        return {'value': self.scalar(self.field(obj, 'value__')), 'label': self.scalar(self.call(obj, 'ToString'))}

    def props(self, obj, names):
        return {name: self.scalar(self.call(obj, 'get_' + name)) for name in names}

    def world(self, battle):
        def properties(obj, names):
            return {name: self.scalar(self.call(obj, 'get_' + name))
                    if self.r.method(self.r.object_class(obj), ('get_' + name).encode(), 0) else {'applicable': False}
                    for name in names}
        groups, entities, seen = {}, [], set()
        for group in ('AllActiveCharacters', 'PlayerSupporters', 'EnemySupporters', 'BattleItems', 'GroundEffectAreas',
                      'GroundProjectiles', 'Beams', 'Auras', 'NormalAttacks', 'Spawners', 'GroundObstacles', 'RuntimeObstacles', 'BarrierObstacles'):
            values = self.items(self.call(battle, 'get_' + group))
            groups[group] = len(values)
            for entity in values:
                if not entity or entity in seen:
                    continue
                seen.add(entity)
                klass = self.r.object_class(entity)
                if klass not in self.world_fields:
                    typed = []
                    for field, name in self.world_reader.fields(klass):
                        t = self.r.api('field_get_type', P, P)(field)
                        text = self.r.api('type_get_name', P, P)(t)
                        try:
                            typed.append((field, C.string_at(text).decode()))
                        finally:
                            self.r.api('free', None, P)(text)
                    self.world_fields[klass] = typed
                row = dict(group=group, type=self.typename(entity), **properties(entity, ['EntityId', 'Name', 'Active', 'Alive',
                    'GroupTag', 'HitPoint', 'MaxHitPoint', 'Position2D', 'PositionVisual', 'Direction', 'CurrentBehavior', 'CurrentActionState']))
                for name, suffix in (('shield', 'ShieldInfo'), ('temporaryHP', 'TemporaryHpInfo'), ('actionLock', 'ActionLock'), ('knockback', 'KnockbackInfo')):
                    field = next((f for f, t in self.world_fields[klass] if t == suffix or t.endswith('.' + suffix)), None)
                    if field is None:
                        row[name] = {'applicable': False}
                    else:
                        value = self.r.keep(self.r.api('field_get_value_object', P, P, P)(field, entity))
                        row[name] = self.world_reader.graph(value, max_nodes=350, max_items=200, max_depth=14) if value else None
                entities.append(row)
        return dict(frame=self.scalar(self.call(battle, 'get_CurrentFrame')), groups=groups, entities=entities,
                    boss=self.boss_state(battle),
                    completeWorldEquivalenceVerified=False,
                    scope='registered entities, transforms, boss phase/groggy, shield/temporaryHP/actionLock/knockback managed state')

    def boss_state(self, battle):
        names = ('CurrentBattlePlayerDamage', 'RaidBossHPRate', 'RaidBossAIPhase',
                 'TotalGroggyPoint', 'GroggyProgressValue', 'MaxGroggyPoint', 'GroggyCount')
        klass = self.r.object_class(battle)
        return {name: self.scalar(self.call(battle, 'get_' + name))
                if self.r.method(klass, ('get_' + name).encode(), 0) else {'applicable': False}
                for name in names}

    def typename(self, obj):
        klass = self.r.object_class(obj)
        return self.r.api('class_get_namespace', C.c_char_p, P)(klass).decode() + '.' + self.r.api('class_get_name', C.c_char_p, P)(klass).decode()

    def card(self, card):
        if not card:
            return None
        row = {'type': self.typename(card), **self.props(card, ['CharacterId', 'OwnerEntityId', 'CastCharacterId',
               'SkillGroupId', 'SkillLevel', 'State', 'HandIndex', 'CoolTime', 'RemainCoolTime', 'CostUsed',
               'SkillRemainCount', 'IsCopyCard', 'BaseCostLength', 'MinBaseCost'])}
        row.update({name: self.scalar(self.field(card, name)) for name in
                    ['SkillCardUniqueId', 'SelectedSkillIndex', 'CopyUseCount', 'CopyUseMaxCount']})
        row['costOptions'] = []
        for index in range(row['BaseCostLength']):
            arg = C.c_int32(index)
            row['costOptions'].append({'index': index,
                'base': self.scalar(self.call(card, 'GetBaseCost', [C.addressof(arg)])),
                'extra': self.scalar(self.call(card, 'GetExtraCost', [C.addressof(arg)]))})
        owner = self.call(card, 'get_OwnerEntity')
        if owner:
            row['owner'] = self.props(owner, ['EntityId', 'Alive', 'CurrentActionState', 'CurrentBehavior'])
        return row

    def manager(self, battle):
        return self.call(self.call(battle, 'get_PlayerGroup'), 'get_PlayerSkillCardManager')

    def cards(self, battle):
        manager = self.manager(battle)
        return {'manager': self.props(manager, ['CostPerFrame', 'IsRegenBan', 'IsAutoUse', 'LastSkillUseIndex', 'IsBulletTime']),
                'costFields': {name: self.scalar(self.field(manager, name)) for name in COST_FIELDS},
                'hand': [{'index': i, 'slotCoolFrame': self.scalar(self.field(slot, 'SlotCoolFrame')),
                          'card': self.card(self.field(slot, 'SkillCard'))}
                         for i, slot in enumerate(self.items(self.call(manager, 'get_Hand')))],
                'deck': [self.card(card) for card in self.items(self.call(manager, 'get_Deck'))], 'ui': []}

    def skill_history(self, wrapper):
        summary = self.call(wrapper, 'get_Summary')
        costs = self.call(self.call(summary, 'get_Group01Summary'), 'get_SkillCostSummary')
        return self.call(costs, 'get_CostUseSnapshots')

    def skill_use(self, item):
        return {label: self.scalar(self.field(item, '<' + name + '>k__BackingField'))
                for label, name in self._skill_fields}

    def skill_uses(self, wrapper):
        return [self.skill_use(item) for item in self.items(self.skill_history(wrapper))]

    def poll_skills(self, wrapper, before=None):
        # Only the count and the new tail are consumed during acceptance.
        # Reacquire the live collection after every Update. No value or object
        # pointer is retained. Checkpoints always enumerate the entire history.
        if self.indexed_uses:
            history = self.skill_history(wrapper)
            if history and self.typename(history) == 'System.Collections.Generic.List`1':
                count = self.scalar(self.call(history, 'get_Count'))
                if not 0 <= count <= 100000:
                    raise RuntimeError('Observation collection limit')
                self.use_polls['indexed'] += 1
                if before is None or count != before + 1:
                    return count, None
                index = C.c_int32(before)
                return count, self.skill_use(self.call(history, 'get_Item', [C.addressof(index)]))
            self.use_polls['fallback'] += 1
        history = self.skill_uses(wrapper)
        return len(history), history[-1] if history else None

    def buffs(self, battle):
        def members(obj, names):
            result = {}
            for name in names:
                field = self.r.field(self.r.object_class(obj), ('<' + name + '>k__BackingField').encode())
                if field:
                    result[name] = self.scalar(self.field(obj, '<' + name + '>k__BackingField'))
            return result
        def holder(obj):
            row = members(obj, ['Elapsed', 'DurationFrame', 'IsExpired', 'IsRemoved', 'IsDispelled', 'IsExpiredByDuplicate'])
            row['remaining'] = self.props(obj, ['RemainDuration'])
            value = self.field(obj, '<Value>k__BackingField')
            effect = {'type': self.typename(value), **members(value, ['LogicEffectGroupId', 'Category', 'LogicEffectLevel', 'SkillEntityName',
                'StatType', 'BaseAmount', 'TargetCoefficientAmount', 'CasterStatType', 'CasterCoefficientAmount', 'CasterStatAmount',
                'StackSameEffectCount', 'ExpireOldIfStackCountOver', 'StatChangeLayer', 'EndCondition', 'EndConditionArgumentFirst', 'EndConditionArgumentSecond',
                'RemoveCondition', 'RemoveConditionArgumentFirst', 'RemoveConditionArgumentSecond', 'Status', 'IsCrowdControl', 'ParameterNumber', 'ParameterSecond',
                'DotInvokerEntityId', 'Interval', 'CurrentCount', 'TotalCount', 'StartDelay', 'EndConditionArgument'])}
            if self.r.field(self.r.object_class(value), b'<Invoker>k__BackingField'):
                invoker = self.field(value, '<Invoker>k__BackingField')
                effect['invoker'] = self.props(invoker, ['EntityId', 'Name']) if invoker else None
            if self.r.field(self.r.object_class(value), b'templateId'):
                effect['TemplateId'] = self.scalar(self.field(value, 'templateId'))
            row['effect'] = effect
            return row
        entities = []
        source = self.items(self.call(battle, 'get_AllActiveCharacters'))
        if self.include_support:
            for group in ('PlayerSupporters', 'EnemySupporters'):
                source.extend(self.items(self.call(battle, 'get_' + group)))
        for entity in dict.fromkeys(source):
            readers = {'stats': self.call(self.field(entity, '<statProcessor>k__BackingField'), 'get_RuntimeEffects'),
                       'dots': self.call(entity, 'get_RuntimeDotAbilities')}
            groups = {}
            status_field = 'Of90ffd1c3f051642392b2315820c9330e7c46ed129ca5ff4257d110d9a1bc1df'
            if self.r.field(self.r.object_class(entity), status_field.encode()):
                readers['statuses'] = self.field(self.field(entity, status_field), '<runningStatusList>k__BackingField')
            elif self.typename(entity) == 'MX.Logic.BattleEntities.SupportActor':
                groups['statuses'] = {'applicable': False}
            else:
                raise RuntimeError('Unexpected missing status processor')
            for name, collection in readers.items():
                if collection and 'Dictionary' in self.typename(collection):
                    collection = self.call(collection, 'get_Values')
                values = self.items(collection)
                groups[name] = {'count': len(values), 'items': [holder(value) for value in values]}
            entities.append({**self.props(entity, ['EntityId', 'Name']), 'groups': groups})
        return {'frame': self.scalar(self.call(battle, 'get_CurrentFrame')), 'entities': entities}

    def internals(self, battle):
        random = self.field(battle, '<PseudoRandom>k__BackingField')
        if self.typename(random) != 'MX.Core.Math.PseudoRandom':
            raise RuntimeError('Unsupported RNG observation type')
        mt = self.field(random, 'random')
        arrays = {}
        for name in ('mag01', 'mt'):
            array = self.field(mt, name)
            length = self.r.api('array_length', C.c_size_t, P)(array)
            if self.typename(array) != 'System.UInt32[]' or length > 10000:
                raise RuntimeError('Unsupported RNG array type')
            arrays[name] = dict(length=length, hex=C.string_at(array + 32, length * 4).hex())
        clock = self.field(battle, 'O9e51a96a0436a7f468ec1a161bed0b12e52f33299f48e481d03a3f80230879d6')
        timing = {name: self.scalar(self.field(clock, '<' + name + '>k__BackingField'))
                  for name in ('FramePerSecond', 'CurrentFrame', 'Paused', 'TimeoutFrame', 'Timeout')}
        for name in ('SecondPerFrame', 'TotalGameTime'):
            timing[name] = dict(ticks=str(C.c_int64.from_address(self.r.unbox(self.field(clock, '<' + name + '>k__BackingField'))).value))
        queue = self.field(self.field(battle, '<CommandQueue>k__BackingField'), '<Queue>k__BackingField')
        delayed = self.field(battle, 'delayedLogicEffects')
        counts = [dict(frame=self.scalar(self.call(pair, 'get_Key')), count=len(self.items(self.call(pair, 'get_Value'))))
                  for pair in self.items(delayed)]
        payloads = dict(commands=self.effect_reader.graph(queue), delayedEffects=self.effect_reader.graph(delayed)) if self.effect_reader else None
        return dict(random=dict(sequence=self.scalar(self.field(random, '<Sequence>k__BackingField')),
                                seed=self.scalar(self.field(mt, '<Seed>k__BackingField')),
                                index=self.scalar(self.field(mt, 'mti')), arrays=arrays), clock=timing,
                    commandQueueCount=len(self.items(queue)), delayedEffectCounts=counts, queuePayloadsObserved=payloads is not None,
                    **({'queuePayloads': payloads} if payloads is not None else {}))

    def submit_when_ready(self, battle, step):
        manager = self.manager(battle)
        cards = [self.field(slot, 'SkillCard') for slot in self.items(self.call(manager, 'get_Hand'))]
        matches = [card for card in cards if card and self.scalar(self.call(card, 'get_CharacterId')) == str(step['card']['characterId'])]
        if len(matches) != 1:
            return None
        card = matches[0]
        owner = self.call(card, 'get_OwnerEntity')
        if self.scalar(self.call(card, 'get_State'))['value'] not in (1, 7) or not self.scalar(self.call(owner, 'get_Alive')):
            return None
        if self.scalar(self.call(card, 'get_BaseCostLength')) != 1:
            raise RuntimeError('Multi-input skill not supported')
        zero = C.c_int32(0)
        cost = self.scalar(self.call(card, 'GetBaseCost', [C.addressof(zero)]))
        if self.scalar(self.field(manager, COST_FIELDS[2])) < cost:
            return None
        target = step.get('target', {})
        entity = None
        r = self.r
        world = None
        if 'nativeInput' in step:
            info = restore_native_input(self, battle, step['nativeInput'])
        else:
            info, entity, world = self.legacy_input(battle, card, owner, target)
        native_input = read_native_input(self, info)
        definition = r.field(r.object_class(card), b'<InputInfos>k__BackingField')
        list_class = r.api('class_from_type', P, P)(r.api('field_get_type', P, P)(definition))
        inputs = r.keep(r.object_new(list_class))
        r.call(list_class, '.ctor', inputs)
        self.call(inputs, 'Add', [info])
        self.call(card, 'ReceiveInput', [inputs])
        return {'atFrame': self.scalar(self.call(battle, 'get_CurrentFrame')), 'characterId': str(step['card']['characterId']),
                'target': target, 'resolvedWorld': world, 'nativeInput': native_input,
                'inputMode': 'raw-native' if 'nativeInput' in step else 'legacy-target',
                'resolvedEntityId': self.scalar(self.call(entity, 'get_EntityId')) if entity else None}

    def legacy_input(self, battle, card, owner, target):
        entity = None
        if target.get('self') is True:
            entity = owner
        elif target.get('boss') is True:
            bosses = [e for e in self.items(self.call(battle, 'get_AllActiveCharacters'))
                      if self.typename(e).endswith('.RaidBossCharacter') and self.scalar(self.call(e, 'get_Alive'))]
            if len(bosses) != 1:
                raise RuntimeError('Native target not unique')
            entity = bosses[0]
        world = target.get('world') or (self.scalar(self.call(entity, 'get_PositionVisual')) if entity else None)
        if not world:
            raise RuntimeError('World target required')
        vector = (C.c_float * 3)(world['x'], world['y'], world['z'])
        r = self.r
        klass = r.resolve('MX.Logic.Battles.SkillCardInputInfo, BlueArchive')
        info = r.keep(r.object_new(klass))
        r.call(klass, '.ctor', info)
        self.call(info, 'set_InputPosition', [C.addressof(vector)])
        self.call(info, 'set_GuidePosition', [C.addressof(vector)])
        targets = r.keep(r.api('array_new', P, P, C.c_size_t)(r.resolve('MX.Logic.BattleEntities.BattleEntity, BlueArchive'), 1 if entity else 0))
        if entity:
            r.barrier(targets, targets + 32, entity)
        self.call(info, 'set_SelectTargets', [targets])
        return info, entity, world

    def items(self, obj):
        if not obj:
            return []
        iterator = self.call(obj, 'GetEnumerator')
        values = []
        while self.scalar(self.call(iterator, 'MoveNext')):
            values.append(self.call(iterator, 'get_Current'))
            if len(values) > 100000:
                raise RuntimeError('Observation collection limit')
        return values

    def state(self, wrapper, battle):
        if getattr(self, 'ground_visual', None):
            self.ground_visual.check()
        summary = self.call(wrapper, 'get_Summary')
        state = {
            'battle': self.props(battle, ['CurrentFrame', 'CurrentGameTimeFrame', 'RemainGameTimeFrame', 'IsPlayerWin', 'StageId']),
            'logicState': self.scalar(self.call(battle, STATE)),
            'entities': [self.props(entity, ['EntityId', 'Name', 'Alive', 'HitPoint', 'MaxHitPoint',
                                           'Position2D', 'Direction', 'CurrentBehavior', 'CurrentActionState'])
                         for entity in self.items(self.call(battle, 'get_AllActiveCharacters'))],
            'summary': self.props(summary, ['EndType', 'EndFrame', 'Winner']),
            'cards': self.cards(battle), 'skillUses': self.skill_uses(wrapper),
            'buffs': self.buffs(battle) if self.include_buffs else None,
            'internals': self.internals(battle) if self.include_internals else None,
            'world': self.world(battle) if self.world_reader else None,
            'stats': [{'EntityId': self.scalar(self.call(entity, 'get_EntityId')),
                       'Name': self.scalar(self.call(entity, 'get_Name')),
                       'stats': {self.scalar(self.call(pair, 'get_Key'))['label']: self.scalar(self.call(pair, 'get_Value'))
                                 for pair in self.items(self.field(self.call(entity, 'get_CurrentStat'), 'valueTable'))}}
                      for entity in self.items(self.call(battle, 'get_AllActiveCharacters'))] if self.include_stats else None,
        }
        if self.include_boss_state:
            state['boss'] = self.boss_state(battle)
        return state


class FastObservation(Observation):
    """Round-local metadata only. Never retain a managed object or a getter result."""
    fast = True

    def __init__(self, runtime, *args, **kwargs):
        super().__init__(runtime, *args, **kwargs)
        self.cache_metadata = True
        self.type_names, self.property_plans, self.skill_plans, self.iterator_plans = {}, {}, {}, {}
        self.field_value = runtime.api('field_get_value_object', P, P, P) if runtime.cache_api else None

    def typename(self, obj):
        klass = self.r.object_class(obj)
        if klass not in self.type_names:
            self.type_names[klass] = super().typename(obj)
        return self.type_names[klass]

    def props(self, obj, names):
        # Learn the plan only after the original read completed. This preserves
        # the first failing getter, property order and per-getter root lifetime.
        r = self.r
        klass, names = r.object_class(obj), tuple(names)
        key = klass, names
        plan = self.property_plans.get(key)
        if plan is None:
            row = super().props(obj, names)
            self.property_plans[key] = tuple(
                (name, 'get_' + name, *self.methods[klass, 'get_' + name, 0]) for name in names)
            return row
        return {name: self.scalar(r.invoke_resolved(method, getter, r.unbox(obj) if value else obj, ()))
                for name, getter, method, value in plan}

    def skill_use(self, item):
        if self.field_value is None:
            return super().skill_use(item)
        r = self.r
        klass = r.object_class(item)
        plan = self.skill_plans.get(klass)
        if plan is None:
            row = super().skill_use(item)
            self.skill_plans[klass] = tuple((label, self.fields[klass, '<' + name + '>k__BackingField'])
                                           for label, name in self._skill_fields)
            return row
        return {label: self.scalar(r.keep(self.field_value(field, item))) for label, field in plan}

    def items(self, obj):
        if not obj:
            return []
        iterator = self.call(obj, 'GetEnumerator')
        r = self.r
        klass = r.object_class(iterator)
        plan = self.iterator_plans.get(klass)
        values = []
        if plan is None:
            # Empty iterators need not implement a usable Current.
            if not self.scalar(self.call(iterator, 'MoveNext')):
                return values
            values.append(self.call(iterator, 'get_Current'))
            plan = self.methods[klass, 'MoveNext', 0], self.methods[klass, 'get_Current', 0]
            self.iterator_plans[klass] = plan
        (move, unbox_move), (current, unbox_current) = plan
        while self.scalar(r.invoke_resolved(move, 'MoveNext', r.unbox(iterator) if unbox_move else iterator, ())):
            values.append(r.invoke_resolved(current, 'get_Current', r.unbox(iterator) if unbox_current else iterator, ()))
            if len(values) > 100000:
                raise RuntimeError('Observation collection limit')
        return values


def make_observation(runtime, args):
    # Older search workers may send a namespace without the experimental flags.
    observe = FastObservation if getattr(args, 'experimental_fast_observation', False) else Observation
    mode = getattr(args, 'experimental_history', None)
    if mode:
        if observe is not FastObservation or not runtime.cache_api:
            raise ValueError('Live history requires fast observation and API cache')
        from history_r42 import observer
        observe = observer(observe)
    enums = getattr(args, 'experimental_enum_labels', None)
    if enums:
        if not issubclass(observe, FastObservation) or not runtime.cache_api:
            raise ValueError('Enum labels require fast observation and API cache')
        from enum_r43 import observer
        observe = observer(observe, enums == 'shadow')
    obs = observe(runtime, args.stats, args.buffs, args.internals, args.support, args.queues, args.world,
                  getattr(args, 'boss_state', False))
    if mode:
        obs.history_shadow = mode == 'shadow'
    obs.indexed_uses = getattr(args, 'experimental_indexed_uses', False)
    obs.cache_metadata = obs.fast or getattr(args, 'experimental_observation_metadata', False)
    return obs


class InputLog(ExitStack):
    """Open only on submission, before the separate acceptance check. Flush each line."""

    def __init__(self, path, reuse):
        super().__init__()
        self.path, self.reuse, self.stream = path, reuse, None

    def append(self, submitted):
        if not self.reuse:
            with self.path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(submitted) + '\n')
            return
        if self.stream is None:
            self.stream = self.enter_context(self.path.open('a', encoding='utf-8', buffering=1))
        self.stream.write(json.dumps(submitted) + '\n')


def data_files(args):
    files = {path.name: path for path in args.data_dir.glob('*.json')}
    overlay = getattr(args, 'data_overlay', None)
    if overlay is not None:
        overrides = {path.name: path for path in overlay.glob('*.json')}
        if not overrides or not overrides.keys() <= files.keys():
            raise ValueError('Data overlay must replace existing data files by name')
        files.update(overrides)
    return [files[name] for name in sorted(files)]


class NativeGcWindow:
    limit_bytes = 1536 * 1024**2

    def __init__(self, output, binding=None):
        self.output = output
        self.memory_binding = binding
        self.runtime = None
        self.sampled_peak_bytes = 0

    def begin(self, runtime):
        if runtime.api('gc_is_disabled', C.c_bool)():
            raise RuntimeError('Native GC already disabled before battle')
        self.check()
        runtime.api('gc_disable', None)()
        self.runtime = runtime

    def check(self):
        size = process_memory(self.memory_binding)['private_bytes']
        self.sampled_peak_bytes = max(size, self.sampled_peak_bytes)
        if size > self.limit_bytes:
            raise RuntimeError('Deferred native GC exceeded the private-memory limit at a checkpoint')

    def restore(self):
        if self.runtime is None:
            return
        started = time.perf_counter()
        self.runtime.api('gc_enable', None)()
        self.runtime.api('gc_collect', None, C.c_int)(2)
        result = dict(maintenance_ms=(time.perf_counter()-started)*1000,
                      sampled_peak_private_bytes=self.sampled_peak_bytes, private_memory_limit_bytes=self.limit_bytes,
                      private_bytes_after_collection=process_memory(self.memory_binding)['private_bytes'])
        (self.output / 'native-gc.json').write_text(json.dumps(result, indent=2), encoding='utf-8')


def worker(args, runtime=None, controller=None):
    if not getattr(args, 'defer_native_gc', False):
        return run_round(args, runtime, controller)
    if args.checkpoint_frames > 600 or not args.release_observation_roots or not args.release_battle_roots:
        raise ValueError('Deferred native GC requires both root-release options and checkpoints at most 600 frames apart')
    window = NativeGcWindow(args.output)
    try:
        return run_round(args, runtime, controller, window)
    finally:
        window.restore()


def run_round(args, runtime=None, controller=None, gc_window=None):
    C.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    execution_started_ns, cpu_started = time.perf_counter_ns(), time.process_time()
    started = time.perf_counter()
    reuse_data = runtime is not None
    runtime = runtime or host.Runtime(args.game.resolve(), cache_api=args.api_cache)
    combined67 = getattr(args, 'experimental_combined_r67', False)
    if combined67:
        from update_r40 import stats_library, aura_library, layout_library, keys_library
        if (args.engine not in ('native-direct', 'native-profile') or not args.experimental_control_r60
                or not args.experimental_hash_r47 or args.experimental_hash_shadow
                or args.experimental_iter_r64 or args.experimental_templates_r52):
            raise ValueError('R67 requires the complete standalone combined profile')
        if not reuse_data:
            stats_library(args.experimental_stats_r61,allow_read_probe=True)
            aura_library(args.experimental_aura_r62)
            layout_library(args.experimental_layout_r63)
            keys_library(args.experimental_keys_r66,allow_set_probe=True)
    hash_path = getattr(args, 'experimental_hash_r47', None)
    hash_shadow = getattr(args, 'experimental_hash_shadow', False)
    memo = None
    if hash_path:
        if args.engine not in ('native-direct', 'native-profile'):
            raise ValueError('R47 requires the standalone native loop')
        if not reuse_data:
            from native_hash_r47 import HashWindow
            runtime.hash_window = HashWindow(runtime, args.game, hash_path)
        memo = runtime.hash_window
    elif hash_shadow:
        raise ValueError('R47 shadow requires --experimental-hash-r47')
    dirty_path = getattr(args, 'experimental_dirty_r45', None)
    use_marks = getattr(args, 'experimental_marks_r55', False)
    count_marks = getattr(args, 'count_marks_r55', False)
    marks = None
    if count_marks and not use_marks:
        raise ValueError('Counting R55 requires --experimental-marks-r55')
    if use_marks:
        if dirty_path or args.engine not in ('native-direct', 'native-profile') or args.checkpoint_frames > 600:
            raise ValueError('R55 requires offline batches of at most 600 frames without R45')
        if not reuse_data:
            from native_marks_r55 import MarkWindow
            runtime.mark_window = MarkWindow(runtime, args.game, count_marks)
        marks = runtime.mark_window
    reserve = None
    reserve_path = getattr(args, 'experimental_reserve_r57', None)
    if reserve_path:
        if not marks or count_marks:
            raise ValueError('R57 requires R55 mark windows without counters')
        if not reuse_data:
            from native_reserve_r57 import Reservation
            marks.reserve = Reservation(runtime, args.game, reserve_path)
        reserve = marks.reserve
    filter_path = getattr(args, 'experimental_filters_r58', None)
    filters = None
    if filter_path:
        if not marks or reserve or count_marks:
            raise ValueError('R58 requires R55 without other heap experiments')
        if not reuse_data:
            from native_filters_r58 import Filters
            runtime.filters58 = Filters(runtime, args.game, filter_path)
        filters = runtime.filters58
        if hasattr(filters.lib, 'ba_only_census72') and args.engine != 'native-profile':
            raise ValueError('The R72 allocation observer requires a separate diagnostic process')
    pools = None
    pools_path = getattr(args, 'experimental_pools_r59', None)
    if pools_path:
        if not marks or reserve or count_marks or not filters or filters.trace:
            raise ValueError('R59 requires R58 without counters or R57')
        if not reuse_data:
            from native_pools_r59 import Pools
            marks.reserve = Pools(runtime, args.game, pools_path)
        pools = marks.reserve
    conditions68 = None
    cond_path = getattr(args, 'experimental_conditions_r68', None)
    if filters and hasattr(filters.lib,'ba_predicate75'):
        if cond_path or not combined67 or not pools or pools.trace:
            raise ValueError('R75 requires combined67 without R68 or pool diagnostics')
        if hasattr(filters.lib,'ba_only_census75') and args.engine!='native-profile':
            raise ValueError('R75 allocation observer is diagnostic only')
        if not reuse_data:
            from native_passive_r75 import install as install_passive75
            install_passive75(runtime,args.game)
    if filters and hasattr(filters.lib,'ba_target76'):
        if hasattr(filters.lib,'ba_only_census76') and args.engine!='native-profile':
            raise ValueError('R76 allocation observer is diagnostic only')
        if not reuse_data:
            from native_target_r76 import install as install_target76
            install_target76(runtime,args.game)
    if cond_path:
        if not combined67 or not pools or pools.trace:
            raise ValueError('R68 requires the combined67 profile')
        if not reuse_data:
            from native_conditions_r68 import Conditions
            runtime.conditions68 = Conditions(runtime, args.game, cond_path)
        conditions68 = runtime.conditions68
    elif getattr(runtime, 'conditions68', None):
        raise ValueError('Restart worker before changing R68 profile')
    stats61 = None
    stats_path = getattr(args, 'experimental_stats_r61', None)
    if stats_path:
        if not getattr(args, 'experimental_control_r60', False) or not pools or pools.trace:
            raise ValueError('R61 requires control60 without pool counters')
        if not reuse_data:
            from native_stats_r61 import Stats
            runtime.stats61 = Stats(runtime, args.game, stats_path)
        stats61 = runtime.stats61
    elif getattr(runtime, 'stats61', None):
        raise ValueError('Restart worker before changing R61 profile')
    dirty = None
    dirty_batches = 0
    if dirty_path:
        if args.engine not in ('native-direct', 'native-profile') or args.checkpoint_frames > 600:
            raise ValueError('Dirty R45 requires direct offline batches of at most 600 frames')
        if not reuse_data:
            from native_dirty_r45 import DirtyWindow
            runtime.dirty_window = DirtyWindow(runtime, args.game, dirty_path)
        dirty = runtime.dirty_window
    steps_path = getattr(args, 'experimental_steps_r54', None)
    if steps_path and not reuse_data:
        from native_steps_r54 import install
        install(runtime, args.game, steps_path)
    templates_path = getattr(args, 'experimental_templates_r52', None)
    if templates_path and not reuse_data:
        from native_templates_r52 import TemplateQueries
        runtime.templates_r52 = TemplateQueries(runtime, args.game, templates_path)
    status_query = getattr(args, 'experimental_status_query', None)
    if status_query and not reuse_data:
        from native_update import install_status_query
        runtime.update_optimization = install_status_query(runtime, args.game, status_query)
    if getattr(args, 'experimental_coroutine_closures', False) and not reuse_data:
        from native_coroutines import install_coroutine_closures
        coroutine_report = install_coroutine_closures(runtime, args.game)
        if status_query:
            coroutine_report['status_query'] = runtime.update_optimization
        runtime.update_optimization = coroutine_report
    position_center = getattr(args, 'experimental_position_center', None)
    if position_center and not reuse_data:
        from native_position_center import install_position_center
        position_report = install_position_center(runtime, args.game, position_center)
        if previous_update := getattr(runtime, 'update_optimization', None):
            position_report['other_optimizations'] = previous_update
        runtime.update_optimization = position_report
    passive_schedule = getattr(args, 'experimental_passive_schedule', None)
    if passive_schedule and not reuse_data:
        from native_passive_schedule import install_passive_schedule
        schedule_report = install_passive_schedule(runtime, args.game, passive_schedule)
        if previous_update := getattr(runtime, 'update_optimization', None):
            schedule_report['other_optimizations'] = previous_update
        runtime.update_optimization = schedule_report
    expiry = getattr(args, 'experimental_expiry', None)
    if expiry and not reuse_data:
        from native_expiry import install_expiry
        expiry_report = install_expiry(runtime, args.game, expiry)
        if previous_update := getattr(runtime, 'update_optimization', None):
            expiry_report['other_optimizations'] = previous_update
        runtime.update_optimization = expiry_report
    binary_expression = getattr(args, 'experimental_binary_expression', None)
    if binary_expression and not reuse_data:
        from native_binary_expression import install_binary_expression
        expression_report = install_binary_expression(runtime, args.game, binary_expression)
        if previous_update := getattr(runtime, 'update_optimization', None):
            expression_report['other_optimizations'] = previous_update
        runtime.update_optimization = expression_report
    entity_traversal = getattr(args, 'experimental_entity_traversal', None)
    if entity_traversal and not reuse_data:
        from native_entity_traversal import install_entity_traversal
        traversal_report = install_entity_traversal(runtime, args.game, entity_traversal)
        if previous_update := getattr(runtime, 'update_optimization', None):
            traversal_report['other_optimizations'] = previous_update
        runtime.update_optimization = traversal_report
    traversal_helper = getattr(runtime, 'entity_traversal', None)
    counter_start = batch_counters(traversal_helper)
    if entity_traversal and (reset := getattr(traversal_helper, 'ba_reset_entity_batch', None)):
        reset.argtypes, reset.restype = [], None
        reset()
    passive_scan = getattr(args, 'experimental_passive_scan', None)
    if passive_scan and not reuse_data:
        from native_passive_scan import install_passive_scan
        scan_report = install_passive_scan(runtime, args.game, passive_scan)
        if previous_update := getattr(runtime, 'update_optimization', None):
            scan_report['other_optimizations'] = previous_update
        runtime.update_optimization = scan_report
    aura_effect_scan = getattr(args, 'experimental_aura_effect_scan', None)
    if aura_effect_scan and not reuse_data:
        from native_aura_effect_scan import install_aura_effect_scan
        aura_report = install_aura_effect_scan(runtime, args.game, aura_effect_scan)
        if previous_update := getattr(runtime, 'update_optimization', None):
            aura_report['other_optimizations'] = previous_update
        runtime.update_optimization = aura_report
    aura62 = None
    aura62_path = getattr(args, 'experimental_aura_r62', None)
    if aura62_path:
        if not getattr(args, 'experimental_control_r60', False) or not pools or pools.trace or (stats61 and not combined67) or not aura_effect_scan:
            raise ValueError('R62 requires control60 with the R40 aura scan and no R61 or pool counters')
        if not reuse_data:
            from native_aura_r62 import Aura
            runtime.aura62 = Aura(runtime, args.game, aura62_path)
        aura62 = runtime.aura62
    elif getattr(runtime, 'aura62', None):
        raise ValueError('Restart worker before changing R62 profile')
    layout63 = None
    layout63_path = getattr(args, 'experimental_layout_r63', None)
    if layout63_path:
        if not getattr(args, 'experimental_control_r60', False) or not pools or pools.trace or ((stats61 or aura62) and not combined67):
            raise ValueError('R63 requires control60 without additional R61/R62 helpers or pool counters')
        if not reuse_data:
            from native_layout_r63 import Layout
            runtime.layout63 = Layout(runtime, args.game, layout63_path)
        layout63 = runtime.layout63
    elif getattr(runtime, 'layout63', None):
        raise ValueError('Restart worker before changing R63 profile')
    iter64 = None
    iter64_path = getattr(args, 'experimental_iter_r64', None)
    if iter64_path:
        if not getattr(args, 'experimental_control_r60', False) or not pools or pools.trace or stats61 or aura62 or layout63:
            raise ValueError('R64 requires control60 without additional R61/R62/R63 helpers or pool counters')
        if not reuse_data:
            from native_iter_r64 import Iter
            runtime.iter64 = Iter(runtime, args.game, iter64_path)
        iter64 = runtime.iter64
    elif getattr(runtime, 'iter64', None):
        raise ValueError('Restart worker before changing R64 profile')
    keys66 = None
    keys66_path = getattr(args, 'experimental_keys_r66', None)
    if keys66_path:
        if not getattr(args, 'experimental_control_r60', False) or not pools or pools.trace or ((stats61 or aura62 or layout63) and not combined67) or iter64:
            raise ValueError('R66 requires control60 without additional R61/R62/R63/R64 helpers or pool counters')
        if not reuse_data:
            from native_keys_r66 import Keys
            runtime.keys66 = Keys(runtime, args.game, keys66_path)
        keys66 = runtime.keys66
        if keys66.begin79 and keys66.begin79()!=1:
            raise RuntimeError('R79 requires an idle R55 worker')
    elif getattr(runtime, 'keys66', None):
        raise ValueError('Restart worker before changing R66 profile')
    static81 = getattr(args, 'experimental_static_r81', None)
    if static81:
        if not combined67 or not keys66:
            raise ValueError('R81 requires combined67 with R79')
        if not reuse_data:
            from native_static_r81 import StaticReads
            runtime.static81 = StaticReads(runtime, keys66, static81)
        if runtime.static81.mode != static81:
            raise ValueError('Restart before changing static getter mode')
    elif getattr(runtime, 'static81', None):
        raise ValueError('Restart before disabling static getter mode')
    effect_constraints = getattr(args, 'experimental_effect_constraints', None)
    if effect_constraints and not reuse_data:
        from native_effect_constraints import install_effect_constraints
        constraint_report = install_effect_constraints(runtime, args.game, effect_constraints)
        if previous_update := getattr(runtime, 'update_optimization', None):
            constraint_report['other_optimizations'] = previous_update
        runtime.update_optimization = constraint_report
    late_expiry = getattr(args, 'experimental_late_expiry', None)
    if late_expiry and not reuse_data:
        from native_late_expiry import install_late_expiry
        late_report = install_late_expiry(runtime, args.game, late_expiry)
        if previous_update := getattr(runtime, 'update_optimization', None):
            late_report['other_optimizations'] = previous_update
        runtime.update_optimization = late_report
    skill_miss = getattr(args, 'experimental_skill_miss', None)
    if skill_miss and not reuse_data:
        from native_skill_miss import install_skill_miss
        skill_report = install_skill_miss(runtime, args.game, skill_miss)
        if previous_update := getattr(runtime, 'update_optimization', None):
            skill_report['other_optimizations'] = previous_update
        runtime.update_optimization = skill_report
    coroutine_cleanup = getattr(args, 'experimental_coroutine_cleanup', None)
    if coroutine_cleanup and not reuse_data:
        from native_coroutine_cleanup import install_coroutine_cleanup
        cleanup_report = install_coroutine_cleanup(runtime, args.game, coroutine_cleanup)
        if previous_update := getattr(runtime, 'update_optimization', None):
            cleanup_report['other_optimizations'] = previous_update
        runtime.update_optimization = cleanup_report
    effect_compaction = getattr(args, 'experimental_effect_compaction', None)
    if effect_compaction and not reuse_data:
        from native_effect_compaction import install_effect_compaction
        compaction_report = install_effect_compaction(
            runtime, args.game, effect_compaction, args.experimental_support_effect_snapshot
        )
        if previous_update := getattr(runtime, 'update_optimization', None):
            compaction_report['other_optimizations'] = previous_update
        runtime.update_optimization = compaction_report
    if filters and not reuse_data and hasattr(filters.lib,'ba_start72'):
        from native_dispatch_r72 import install as install_dispatch
        install_dispatch(runtime,runtime.dll._handle)
    interface_sites=filters and (hasattr(filters.lib,'ba_interface73') or hasattr(filters.lib,'ba_center74'))
    if interface_sites and not reuse_data:
        from native_interface_r73 import install as install_interface
        install_interface(runtime,runtime.dll._handle)
    if interface_sites:
        filters.lib.ba_reset73()
    lists89 = None
    if memo and hasattr(memo.lib, 'ba_bind89'):
        if not reuse_data:
            from native_lists_r89 import Lists
            runtime.lists89 = Lists(runtime, args.game, memo)
        lists89 = runtime.lists89
        lists89.idle()
    frame91 = None
    if memo and hasattr(memo.lib, 'ba_bind91'):
        if not reuse_data:
            from native_frame_r91 import Frame
            runtime.frame91 = Frame(runtime, args.game, memo)
        frame91 = runtime.frame91
        frame91.idle()
    round_root_mark = len(runtime.handles)
    if args.trace:
        host.emit(check='trace_ready', pid=os.getpid())
        if sys.stdin.readline().strip() != 'continue':
            raise RuntimeError('Trace handshake missing')
    fixture = json.loads(args.fixture.read_text(encoding='utf-8'))
    setting = runtime.restore(fixture)
    if not reuse_data:
        for path in data_files(args):
            runtime.register_data_row(json.loads(path.read_text(encoding='utf-8')))
    runtime.bootstrap_repository()
    if not reuse_data:
        # Keep shared data and the first initial-setting graph rooted. Later
        # rounds restore fresh settings inside their own scope. No load order
        # or native initialization behavior changes for this ownership option.
        round_root_mark = len(runtime.handles)
    loaded = time.perf_counter()
    obs = make_observation(runtime, args)
    context = fixture.get('initialRuntimeContext')
    if context:
        card_base = runtime.resolve('MX.Logic.Battles.O77533641b82ba6e89f996bbc3b5e92529689bb22f4cb6de3fd954b660194fff1, BlueArchive')
        runtime.api('runtime_class_init', None, P)(card_base)
        definition = runtime.field(card_base, b'SkillUniqueIndex')
        counter = C.c_int32(context['skillUniqueIndex'])
        runtime.api('field_static_set_value', None, P, P)(definition, C.addressof(counter))
        actual = runtime.api('field_get_value_object', P, P, P)(definition, None)
        if obs.scalar(actual) != context['skillUniqueIndex']:
            raise RuntimeError('Card identity context readback failed')
        host.emit(check='initial_card_identity_context', passed=True)
    if args.seed is not None:
        seed = C.c_int32(args.seed)
        obs.call(setting, 'set_RandomSeed', [C.addressof(seed)])
    plan = json.loads(args.plan.read_text(encoding='utf-8-sig')) if args.plan else {'steps': []}
    steps = plan['steps']
    if controller is not None and (steps or plan.get('controls')):
        raise ValueError('Search controller cannot be combined with a replay plan')
    if any(s['atFrame'] < 0 or s.get('latestFrame', s['atFrame']) < s['atFrame'] for s in steps):
        raise ValueError('Invalid plan frame window')
    for step in steps:
        if 'nativeInput' in step:
            if 'target' in step:
                raise ValueError('Raw native input and convenience target are mutually exclusive')
            validate_native_input(step['nativeInput'])
    if plan.get('stageId') not in (None, obs.scalar(obs.call(setting, 'get_StageId'))):
        raise ValueError('Plan stage mismatch')
    initial = obs.props(setting, ['RandomSeed', 'StageId', 'BattleDurationInFrame'])
    duration = initial['BattleDurationInFrame']
    if type(duration) is not int or duration <= 0:
        raise ValueError('Positive native battle duration required')
    max_updates = args.max_updates if args.max_updates is not None else duration + 600
    configuration = dict(initial=initial,
                         ground_visual_directions=args.ground_visual_directions,
                         plan=plan, checkpoint_frames=args.checkpoint_frames, max_updates=max_updates,
                         release_observation_roots=args.release_observation_roots,
                         release_battle_roots=args.release_battle_roots,
                         api_cache=args.api_cache,
                         update_optimization=getattr(runtime, 'update_optimization', None),
                         observations={name: getattr(args, name, False)
                                       for name in ('stats', 'buffs', 'internals', 'support', 'queues', 'world', 'boss_state')},
                         search_genome=controller.genome if controller is not None else None,
                         inputs=[], equivalence_verified=False)
    (args.output / 'configuration.json').write_text(json.dumps(configuration, indent=2), encoding='utf-8')
    klass = runtime.resolve(WRAPPER)
    wrapper = runtime.keep(runtime.object_new(klass))
    runtime.call(klass, '.ctor', wrapper)
    runtime.call(klass, 'Initialize', wrapper, [setting])
    host.emit(check='native_initialize', passed=True)
    battle = obs.call(wrapper, 'get_Battle')
    if args.ground_visual_directions:
        from ground_visual import GroundVisualDirections
        obs.ground_visual = GroundVisualDirections(obs, battle, args.output / 'ground-visual.jsonl')
    obs.call(battle, 'Prepare')
    host.emit(check='native_prepare', passed=True)
    obs.call(battle, 'Begin')
    host.emit(check='native_begin', passed=True)
    from native_controls import NativeControls
    controls = NativeControls(obs, battle, plan, args.output / 'controls.jsonl')
    if controller is not None:
        controller.bind(obs, battle, wrapper)
    if args.profile_wait:
        host.emit(check='profile_ready', pid=os.getpid(), thread_id=C.windll.kernel32.GetCurrentThreadId())
        if sys.stdin.readline().strip() != 'continue':
            raise RuntimeError('Profile handshake missing')
    ready = time.perf_counter()
    if memo:
        memo.begin(hash_shadow)
    observation_mark, released_roots = len(runtime.handles), 0
    reader = obs
    if getattr(args, 'experimental_borrow_r46', False):
        if not args.release_observation_roots or not obs.fast:
            raise ValueError('Borrowed checkpoints require fast observation and temporary root release')
        from borrow_r46 import BorrowedCheckpoint
        reader_path = getattr(args, 'experimental_reader_r49', None)
        if reader_path:
            if type(obs) is not FastObservation:
                raise ValueError('R49 requires the ordinary fast observation class')
            from compiled_r49 import CompiledCheckpoint
            reader = CompiledCheckpoint(obs, gc_window is not None, reader_path)
        else:
            reader = BorrowedCheckpoint(obs, gc_window is not None)
    elif getattr(args, 'experimental_reader_r49', None):
        raise ValueError('R49 requires the R46 borrowed observation scope')
    batch = NativeBatch(runtime, battle, args.game / 'ba-loop.dll', args.engine == 'native-direct', args.engine == 'native-profile') if args.engine != 'python' else None
    control_reads = None
    if getattr(args, 'experimental_control_r60', False):
        if not pools or pools.trace or reader is obs or not getattr(reader, 'bridge', None):
            raise ValueError('R60 requires pools59 and a compiled checkpoint reader')
        from control_reads_r60 import ControlReads
        control_reads = ControlReads(reader, STATE)
        if gc_window:
            gc_window.memory_binding = memory_query()
    control_scope = control_reads or nullcontext()
    if gc_window:
        gc_window.begin(runtime)
    updates, compute_seconds, step_index, inputs, casts, pending = 0, 0.0, 0, [], [], None
    compress_checkpoints = getattr(args, 'compress_checkpoints', False)
    if compress_checkpoints:
        checkpoint_log = gzip.open(args.output / 'checkpoints.jsonl.gz', 'xt', compresslevel=6, encoding='utf-8')
    else:
        checkpoint_log = (args.output / 'checkpoints.jsonl').open('x', encoding='utf-8')
    with checkpoint_log as log, InputLog(args.output / 'inputs.jsonl', obs.fast) as input_log:
        state = reader.state(wrapper, battle)
        if args.release_observation_roots:
            released_roots += runtime.release_since(observation_mark)
        log.write(json.dumps(state) + '\n')
        if not compress_checkpoints:
            log.flush()
        while state['logicState']['value'] != 3 and updates < max_updates:
            batch_start = time.perf_counter()
            remaining = min(args.checkpoint_frames, max_updates - updates)
            while remaining:
                with control_scope:
                    if obs.scalar(obs.call(battle, STATE))['value'] == 3:
                        break
                    advance_count = remaining if batch else 1
                    frame = obs.scalar(obs.call(battle, 'get_CurrentFrame'))
                    if controller is not None:
                        controller.tick(frame)
                        if controller.next_frame is not None:
                            advance_count = min(advance_count, max(1, controller.next_frame - frame))
                    # A checkpoint describes the state after Update. External UI
                    # calls at that frame happen afterwards, before the next one.
                    if step_index < len(steps):
                        step = steps[step_index]
                        frame = obs.scalar(obs.call(battle, 'get_CurrentFrame'))
                        if pending:
                            count, last = obs.poll_skills(wrapper, pending['before'])
                            if count > pending['before']:
                                if count != pending['before'] + 1 or last['characterId'] != str(step['card']['characterId']):
                                    raise RuntimeError('Unexpected native skill acceptance')
                                if int(last['frame']) > step['latestFrame']:
                                    raise RuntimeError('Native skill accepted after deadline')
                                casts.append(dict(step=step_index, plannedFrame=step['atFrame'], inputFrame=pending['inputFrame'], actual=last))
                                step_index += 1
                                pending = None
                                # Next step may target this same frame, as in the
                                # reference runner; do not force a gameplay delay.
                                if step_index < len(steps):
                                    step = steps[step_index]
                            elif frame >= step['latestFrame']:
                                raise RuntimeError('Native skill acceptance timed out')
                        if step_index < len(steps) and not pending and frame >= step['latestFrame']:
                            raise RuntimeError('Native card missed legal input window')
                        if step_index < len(steps) and not pending and frame >= step['atFrame']:
                            if 'nativeInput' in step and frame != step['atFrame']:
                                raise RuntimeError('Native replay input frame missed; refusing to move recorded input')
                            controls.apply(frame, step.get('sequence'))
                            before, _ = obs.poll_skills(wrapper)
                            submitted = obs.submit_when_ready(battle, step)
                            if 'nativeInput' in step and not submitted:
                                raise RuntimeError('Native replay card not ready at recorded input frame')
                            if submitted:
                                inputs.append(submitted)
                                input_log.append(submitted)
                                pending = dict(before=before, inputFrame=frame)
                        if pending:
                            advance_count = 1
                        elif step_index < len(steps):
                            advance_count = min(advance_count, max(1, steps[step_index]['atFrame'] - frame))
                    controls.apply(frame)
                    if controls.next_frame is not None:
                        advance_count = min(advance_count, max(1, controls.next_frame - frame))
                if batch:
                    if dirty:
                        advanced = dirty.advance(batch, advance_count, gc_window is not None)
                        dirty_batches += 1
                    elif marks:
                        advanced = marks.advance(batch, advance_count, gc_window is not None)
                    else:
                        advanced = batch.advance(advance_count)
                    updates += advanced.advanced
                    remaining -= advanced.advanced
                    if advanced.finished:
                        break
                    if not advanced.advanced:
                        raise RuntimeError('Native batch made no progress')
                else:
                    obs.call(battle, 'Update')
                    obs.call(battle, 'PopSnapshot')
                    updates += 1
                    remaining -= 1
            compute_seconds += time.perf_counter() - batch_start
            state = reader.state(wrapper, battle)
            if args.release_observation_roots:
                released_roots += runtime.release_since(observation_mark)
            log.write(json.dumps(state) + '\n')
            if not compress_checkpoints:
                log.flush()
            host.emit(check='native_checkpoint', frame=state['battle']['CurrentFrame'], updates=updates)
            if gc_window:
                gc_window.check()
    hash_report = memo.end() if memo else None
    removal_report = memo.queues.finish(args.output) if memo and memo.queues else None
    skill_key_report = memo.queries.finish() if memo and memo.queries else None
    queries = getattr(runtime, 'live_queries', None)
    query_report = queries.report() if queries else None
    templates = getattr(runtime, 'templates_r52', None)
    template_report = templates.report() if templates else None
    steps_report = getattr(runtime, 'steps54_report', None)
    if hasattr(getattr(runtime, 'steps54_lib', None), 'ba_read_timers69'):
        from native_timers_r69 import report as timer_report
        steps_report = dict(steps_report, timers=timer_report(runtime.steps54_lib))
        if hasattr(runtime.steps54_lib, 'ba_counts77'):
            from native_chains_r77 import report as report77
            steps_report = dict(steps_report, chains=report77(runtime.steps54_lib))
    steps_trace = None
    if getattr(getattr(runtime, 'coroutine_cleanup', None), 'ba_trace54', None):
        from native_steps_r54 import trace as trace_steps
        steps_trace = trace_steps(runtime.coroutine_cleanup, args.output)
    controls.finish()
    program_result = controller.finish(state) if controller is not None else None
    if controller is not None:
        inputs, casts, step_index = controller.inputs, controller.casts, len(controller.casts)
    modules = runtime.module_paths()
    ground_visual_report = {'enabled': False}
    if getattr(obs, 'ground_visual', None):
        obs.ground_visual.close()
        ground_visual_report = obs.ground_visual.report()
    if Path(modules['GameAssembly.dll']).resolve() != (args.game / 'GameAssembly.dll').resolve():
        raise RuntimeError('Native assembly loaded outside requested runtime')
    # Every observation/input/report value is now plain Python data. The old
    # wrapper, Battle, and batch-context pointers must never be invoked again.
    roots_before_release = len(runtime.handles)
    released_battle_roots = runtime.release_since(round_root_mark) if args.release_battle_roots else 0
    store88 = getattr(runtime, 'store88', None)
    batch_counts = None
    if counter_start is not None:
        batch_counts = {k: v - counter_start[k] for k, v in batch_counters(traversal_helper).items()}
    report = dict(engine='original GameAssembly in standalone Python process', loop=args.engine,
                  update_optimization=getattr(runtime, 'update_optimization', None),
                  worker_pid=os.getpid(), worker_affinity_mask=process_affinity(),
                  execution_interval_ns=[execution_started_ns, time.perf_counter_ns()],
                  worker_cpu_seconds=time.process_time()-cpu_started, process_memory_bytes=process_memory(),
                  original_exe_loaded=bool(modules['BlueArchive.exe']), unity_player_loaded=bool(modules['UnityPlayer.dll']),
                  loaded_modules=modules,
                  ground_visual=ground_visual_report,
                  battle_executed=updates > 0, completed=state['logicState']['value'] == 3,
                  equivalence_verified=False, updates=updates, final=state,
                  inputs=inputs, casts=casts, planned_steps=len(steps) if controller is None else None,
                  submitted_steps=len(inputs), accepted_steps=step_index,
                  native_controls=controls.applied,
                  search_program=program_result,
                  reused_data=reuse_data,
                  profile_tsc_buckets=batch.profile if batch else None,
                  timing_is_diagnostic=args.engine == 'native-profile' or args.profile_wait or args.trace or batch_counts is not None
                                       or getattr(obs, 'history_shadow', False) or hash_shadow
                                       or bool(memo and memo.events and memo.events.shadow)
                                       or bool(memo and memo.queues and memo.queues.diagnostic)
                                       or bool(memo and memo.queries and memo.queries.diagnostic)
                                       or bool(lists89 and lists89.trace)
                                       or bool(frame91 and frame91.trace)
                                       or bool(query_report and query_report['shadow'])
                                       or bool(template_report and template_report['shadow'])
                                       or bool(store88 and store88.trace)
                                       or count_marks or bool(reserve and reserve.trace)
                                       or bool(filters and (filters.trace or filters.rosters or filters.due or filters.route or filters.interface or filters.passive or filters.target))
                                       or bool(pools and pools.trace)
                                       or bool(stats61 and stats61.trace)
                                       or bool(aura62 and aura62.trace)
                                       or bool(iter64 and iter64.trace)
                                       or bool(conditions68 and conditions68.trace)
                                       or bool(keys66 and (keys66.trace or keys66.set_trace))
                                       or bool(layout63 and layout63.trace)
                                       or bool(steps_trace) or bool(steps_report and steps_report['diagnostic']),
                  reserve_r57=reserve.report() if reserve else None,
                  filters_r58=filters.report() if filters else None,
                  pools_r59=pools.report() if pools else None,
                  stats_r61=stats61.report() if stats61 else None,
                  reads_r82=stats61.reads82.report() if stats61 and stats61.reads82 else None,
                  aura_r62=aura62.report() if aura62 else None,
                  iter_r64=iter64.report() if iter64 else None,
                  conditions_r68=conditions68.report() if conditions68 else None,
                  keys_r66=keys66.report() if keys66 else None,
                  static_r81=runtime.static81.report() if static81 else None,
                  layout_r63=layout63.report() if layout63 else None,
                  control_r60=control_reads.report() if control_reads else None,
                  marks_r55=marks.report(gc_window is not None) if marks else None,
                  steps_r54=steps_report, steps_trace_r54=steps_trace,
                  templates_r52=template_report,
                  query_r51=query_report,
                  hash_r47=hash_report,
                  digest_r83=memo.event_report if memo else None,
                  lists_r89=lists89.report() if lists89 else None,
                  frame_r91=frame91.report() if frame91 else None,
                  remove_r84=removal_report,
                  keys_r85=skill_key_report,
                  entity_batch=batch_counts, store_r88=store88.report() if store88 else None,
                  dirty_r45=(dict(sha256=dirty.sha, batches=dirty_batches, deferred=gc_window is not None)
                             if dirty else None),
                  native_roots=dict(retained=len(runtime.handles), released_observations=released_roots,
                                    round_baseline=round_root_mark, before_battle_release=roots_before_release,
                                    released_battle=released_battle_roots, release_battle_roots=args.release_battle_roots,
                                    release_observation_roots=args.release_observation_roots),
                  api_cache=dict(enabled=runtime.cache_api, signatures=len(runtime.api_cache)),
                  skill_polling=dict(enabled=obs.indexed_uses, **obs.use_polls),
                  observation_metadata=obs.metadata_report(),
                  borrowed_checkpoint=reader.report() if reader is not obs else None,
                  timings_ms=dict(load=(loaded-started)*1000, initialize=(ready-loaded)*1000,
                                  compute_with_host_calls=compute_seconds*1000,
                                  battle_with_observation=(time.perf_counter()-ready)*1000))
    (args.output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    host.emit(check='native_battle_result', **{k:v for k,v in report.items() if k != 'final'})
    if not report['completed']:
        raise RuntimeError('Battle did not finish within update budget')
    if controller is None and (step_index != len(steps) or [use['characterId'] for use in state['skillUses']] != [str(s['card']['characterId']) for s in steps]):
        raise RuntimeError('Submitted inputs do not match original accepted cost-use records')
    if args.profile_wait:
        host.emit(check='profile_finished')
        if sys.stdin.readline().strip() != 'finish':
            raise RuntimeError('Profile completion handshake missing')
    return runtime


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--data-overlay', type=Path, help='Replace named base data files for this scenario')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--max-updates', type=int, help='Host safety budget; default is original duration plus 600 updates')
    parser.add_argument('--checkpoint-frames', type=int, default=300)
    parser.add_argument('--compress-checkpoints', action='store_true', help='Store complete checkpoint JSONL in a gzip stream')
    parser.add_argument('--experimental-indexed-uses', action='store_true',
                        help='Read live native List count and accepted tail between full checkpoints')
    parser.add_argument('--experimental-observation-metadata', action='store_true',
                        help='Cache only IL2CPP class metadata for the current battle')
    parser.add_argument('--experimental-hash-r47', type=Path, metavar='DLL',
                        help='Memoize the exact pure hash service by content for one standalone round')
    parser.add_argument('--experimental-hash-shadow', action='store_true',
                        help='Recompute all R47 hits using the original service and compare')
    parser.add_argument('--experimental-steps-r54', type=Path, metavar='DLL',
                        help='R54 live reverse coroutine iteration')
    parser.add_argument('--experimental-templates-r52', type=Path, metavar='DLL',
                        help='R52 typed effect template lookups in the standalone worker')
    parser.add_argument('--experimental-reader-r49', type=Path, metavar='DLL',
                        help='Use a CPython 3.13 native checkpoint reader inside an R46 scope')
    parser.add_argument('--experimental-borrow-r46', action='store_true',
                        help='Borrow temporary objects only during each collection-free observation')
    parser.add_argument('--experimental-control-r60', action='store_true',
                        help='Reuse R49 read methods during pre-Update controls on R59')
    parser.add_argument('--experimental-aura-r62', type=Path, metavar='DLL',
                        help='Elide duplicate-only aura walks for the offline control60 worker')
    parser.add_argument('--experimental-iter-r64', type=Path, metavar='DLL',
                        help='Read reference lists in the standalone R60 window')
    parser.add_argument('--experimental-conditions-r68', type=Path, metavar='DLL',
                        help='Use checked live integer conditions with the standalone R67 profile')
    parser.add_argument('--experimental-combined-r67', action='store_true',
                        help='Joint standalone experiment with R47, R61, R62, R63 and R66 on control60')
    parser.add_argument('--experimental-static-r81', choices=('inline','stack'),
                        help='Use an inline full barrier for generic static reads on R79')
    parser.add_argument('--experimental-keys-r66', type=Path, metavar='DLL',
                        help='Use local key arguments for native scans in the standalone R60 window')
    parser.add_argument('--experimental-layout-r63', type=Path, metavar='PLAN',
                        help='Bulk fixed table setup for the offline control60 worker')
    parser.add_argument('--experimental-stats-r61', type=Path, metavar='DLL',
                        help='Live StatType lookups for the offline control60 worker')
    parser.add_argument('--experimental-pools-r59', type=Path, metavar='DLL',
                        help='Scope worker-local pools to each R58 batch')
    parser.add_argument('--experimental-filters-r58', type=Path, metavar='DLL',
                        help='Fuse default candidate predicates in the offline worker')
    parser.add_argument('--experimental-reserve-r57', type=Path, metavar='DLL',
                        help='Batch native free block requests within R55 windows')
    parser.add_argument('--experimental-marks-r55', action='store_true',
                        help='Use the two checked R55 dirty mark sites only in deferred native batches')
    parser.add_argument('--count-marks-r55', action='store_true',
                        help='Diagnostic R55 repeated mark counters, excluded from timing')
    parser.add_argument('--experimental-dirty-r45', type=Path, metavar='DLL',
                        help='Offline experiment reusing already set page marks inside collection-free batches')
    parser.add_argument('--experimental-enum-labels', choices=('shadow', 'live'),
                        help='Reuse enum names for repeated class/value pairs under fast observation')
    parser.add_argument('--experimental-history', choices=('shadow', 'live'),
                        help='Test a metadata-validated primitive history reader with fast observation')
    parser.add_argument('--experimental-fast-observation', action='store_true',
                        help='Cache per-class read plans for one battle and reuse the line-buffered input log')
    parser.add_argument('--experimental-status-query', type=Path, metavar='DLL',
                        help='Opt in to the exact-build standalone status query fast path')
    parser.add_argument('--experimental-coroutine-closures', action='store_true',
                        help='Create native coroutine wait closures only when consumed')
    parser.add_argument('--experimental-position-center', type=Path, metavar='DLL',
                        help='Use native List enumerators on the stack in CalcPositionCenter')
    parser.add_argument('--experimental-passive-schedule', type=Path, metavar='DLL',
                        help='Skip native schedule entry copies when the live schedule has no matching frame')
    parser.add_argument('--experimental-expiry', type=Path, metavar='DLL',
                        help='Elide temporary removal collections at verified native call sites')
    parser.add_argument('--experimental-binary-expression', type=Path, metavar='DLL',
                        help='Evaluate native logical and relational expression operands without closures')
    parser.add_argument('--experimental-entity-traversal', type=Path, metavar='DLL',
                        help='Optimize traversal of native sorted entity collections')
    parser.add_argument('--experimental-passive-scan', type=Path, metavar='DLL',
                        help='Traverse passive skill entries and native handlers directly')
    parser.add_argument('--experimental-aura-effect-scan', type=Path, metavar='DLL',
                        help='Read the native Aura.ApplyAbility effect lists directly')
    parser.add_argument('--experimental-effect-constraints', type=Path, metavar='DLL',
                        help='Evaluate native effect count predicates without temporary delegates')
    parser.add_argument('--experimental-late-expiry', type=Path, metavar='DLL',
                        help='Allocate the native LateUpdate expiration action on the branch that uses it')
    parser.add_argument('--experimental-skill-miss', type=Path, metavar='DLL',
                        help='Reject absent skill slots before allocating managed lookup keys')
    parser.add_argument('--experimental-coroutine-cleanup', type=Path, metavar='DLL',
                        help='Use a typed scan for the four native coroutine cleanup sites')
    parser.add_argument('--experimental-effect-compaction', type=Path, metavar='DLL',
                        help='Use typed native effect list compaction')
    parser.add_argument('--experimental-support-effect-snapshot', action='store_true',
                        help='Use a stack snapshot with the native effect compaction helper')
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--trace', action='store_true')
    parser.add_argument('--plan', type=Path)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--stats', action='store_true', help='Include expensive full current-stat observations')
    parser.add_argument('--buffs', action='store_true', help='Observe runtime stat/status/DoT holders, matching bridge scope')
    parser.add_argument('--internals', action='store_true', help='Observe complete RNG state, logic clock, and queue counts')
    parser.add_argument('--support', action='store_true', help='Include player/enemy supporters in buff observations')
    parser.add_argument('--queues', action='store_true', help='Read queued effect graphs; requires --internals')
    parser.add_argument('--world', action='store_true', help='Observe registered entities, transforms, boss phase/groggy and special state')
    parser.add_argument('--boss-state', action='store_true', help='Observe raid phase, damage and groggy without expanding world entities')
    parser.add_argument('--ground-visual-directions', action='store_true', help='Experimental native-timed ground visual direction side-effect adapter')
    parser.add_argument('--release-observation-roots', action='store_true', help='Release temporary managed roots after each complete observation')
    parser.add_argument('--release-battle-roots', action='store_true', help='Release per-round host GC roots after capturing the final native state')
    parser.add_argument('--defer-native-gc', action='store_true', help='Defer IL2CPP collection during battle and collect after releasing the round')
    parser.add_argument('--api-cache', action=argparse.BooleanOptionalAction, default=True, help='Cache typed native API bindings; --no-api-cache retains baseline behavior')
    parser.add_argument('--engine', choices=['python', 'native-batch', 'native-direct', 'native-profile'], default='python')
    parser.add_argument('--repeat', type=int, default=1, help='Sequential new battles with shared loaded data; no battle snapshot reuse')
    parser.add_argument('--timeout-seconds', type=int, default=60, help='Worker wall-time limit per requested round')
    parser.add_argument('--profile-wait', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.experimental_support_effect_snapshot and not args.experimental_effect_compaction:
        parser.error('The support effect snapshot requires --experimental-effect-compaction')
    if args.queues and not args.internals:
        parser.error('--queues requires --internals')
    if (args.max_updates is not None and args.max_updates < 1) or args.checkpoint_frames < 1:
        parser.error('Positive update/checkpoint budgets required')
    if args.seed is not None and not -(2**31) <= args.seed < 2**31:
        parser.error('Seed must fit native Int32')
    if not 1 <= args.repeat <= 100:
        parser.error('Repeat must be between 1 and 100')
    if not 1 <= args.timeout_seconds <= 3600:
        parser.error('Timeout must be between 1 and 3600 seconds')
    if args.worker:
        runtime, output = None, args.output
        for index in range(args.repeat):
            if args.repeat > 1:
                args.output = output / ('run-' + str(index + 1).zfill(3))
                args.output.mkdir(exist_ok=False)
            runtime = worker(args, runtime)
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        files = [args.fixture, *([args.plan] if args.plan else []),
                 *(path for path in (args.experimental_status_query, args.experimental_position_center,
                                     args.experimental_passive_schedule, args.experimental_expiry,
                                     args.experimental_binary_expression, args.experimental_entity_traversal,
                                     args.experimental_passive_scan, args.experimental_aura_effect_scan,
                                     args.experimental_effect_constraints, args.experimental_late_expiry,
                                     args.experimental_skill_miss, args.experimental_coroutine_cleanup,
                                     args.experimental_effect_compaction, args.experimental_dirty_r45,
                                     args.experimental_hash_r47, args.experimental_reader_r49,
                                     args.experimental_templates_r52, args.experimental_steps_r54,
                                     args.experimental_reserve_r57, args.experimental_filters_r58,
                                     args.experimental_pools_r59, args.experimental_stats_r61, args.experimental_aura_r62,
                                     args.experimental_conditions_r68,
                                     args.experimental_layout_r63, args.experimental_iter_r64, args.experimental_keys_r66) if path),
                 *data_files(args),
                 *sorted(args.game.rglob('*')), *sorted(Path(__file__).parent.glob('*.py'))]
        manifest = [{'path': str(path.resolve()), 'bytes': path.stat().st_size,
                     'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in files if path.is_file()]
        (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        command = [sys.executable, '-B', str(Path(__file__).resolve()), *sys.argv[1:], '--worker']
        with (args.output / 'stdout.jsonl').open('xb') as stdout, (args.output / 'stderr.log').open('xb') as stderr:
            try:
                process = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=args.timeout_seconds * args.repeat)
                result = dict(exit_hex=hex(process.returncode & 0xffffffff), timeout=False)
            except subprocess.TimeoutExpired:
                result = dict(exit_hex=None, timeout=True)
        (args.output / 'process.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(json.dumps(result))
        sys.exit(0 if result['exit_hex'] == '0x0' else 1)
