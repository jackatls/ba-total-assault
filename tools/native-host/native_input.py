"""Exact single-stage native skill input transport, not a targeting algorithm."""
import ctypes as C
import math
import struct
from copy import deepcopy

VECTORS = ('InputPosition', 'GuidePosition', 'GuideDirection')
FLAGS = ('AutoTargeting', 'IsAutoUse', 'IsIgnoreCoolTime', 'IsEmpty')
FIELDS = {*VECTORS, *FLAGS, 'SelectTargets'}


def set_starting_hand(fixture, character_ids):
    if (not isinstance(character_ids, list) or not 1 <= len(character_ids) <= 3
            or any(not isinstance(s, str) or not s.isascii() or not s.isdecimal()
                   or not 0 < int(s) < 2**63 for s in character_ids)
            or len({int(s) for s in character_ids}) != len(character_ids)):
        raise ValueError('Starting hand needs one to three distinct native character ID strings')
    nodes = fixture['nodes']

    def field(node, name):
        return next(f for f in node['fields'] if f['name'] == name)

    try:
        root = nodes[fixture['root']['$ref']]
        left = nodes[field(root, '<LeftTeam>k__BackingField')['value']['$ref']]
        hand = field(left, '<SkillCardMulliganCharacterIds>k__BackingField')
        values = deepcopy(nodes[hand['value']['$ref']])
        items_ref = field(values, '_items')['value']
        size = field(values, '_size')['value']
        items = nodes[items_ref['$ref']]
        if (left['type'].split(',')[0] != 'MX.Logic.Data.TeamSetting'
                or not values['type'].startswith('System.Collections.Generic.List`1[[System.Int64,')
                or size['type'].split(',')[0] != 'System.Int32'
                or size['kind'] != 'value' or len(size['hex']) != 8
                or items['type'].split(',')[0] != 'System.Int64[]' or items['kind'] != 'array'):
            raise ValueError('Unsupported starting-hand fixture layout')
    except (KeyError, IndexError, StopIteration, TypeError) as exc:
        raise ValueError('Starting-hand list unavailable in this fixture') from exc
    scalar_type = items['type'].replace('System.Int64[]', 'System.Int64', 1)
    # The captured empty arrays may be shared by unrelated native lists.
    item_id, list_id = len(nodes), len(nodes) + 1
    items_ref['$ref'] = item_id
    size['hex'] = len(character_ids).to_bytes(4, 'little').hex()
    values['id'] = list_id
    nodes.extend([{**items, 'id': item_id,
                   'items': [{'kind': 'value', 'type': scalar_type, 'hex': int(s).to_bytes(8, 'little').hex()}
                             for s in character_ids]}, values])
    hand['value'] = {'$ref': list_id}


def wire_float(value):
    # JSON's JavaScript serializer otherwise silently turns -0 into +0.
    return '-0' if value == 0 and math.copysign(1, value) < 0 else value


def validate_native_input(value):
    if not isinstance(value, dict) or set(value) != FIELDS:
        raise ValueError('Native input requires exactly all eight fields')
    normalized = dict(value)
    for name in VECTORS:
        vector = value[name]
        if not isinstance(vector, dict) or set(vector) != {'x', 'y', 'z'}:
            raise ValueError('Native input requires complete Vector3: ' + name)
        for coordinate in vector.values():
            if coordinate == '-0':
                continue
            if type(coordinate) not in (int, float) or not math.isfinite(coordinate):
                raise ValueError('Native input coordinate must be finite')
            try:
                exact = struct.unpack('<f', struct.pack('<f', coordinate))[0]
            except (OverflowError, struct.error):
                raise ValueError('Native input coordinate exceeds float32') from None
            if exact != coordinate:
                raise ValueError('Native input coordinate must already be exact float32')
        normalized[name] = {axis: wire_float(component) if type(component) in (int, float) else component for axis, component in vector.items()}
    if any(type(value[name]) is not bool for name in FLAGS):
        raise ValueError('Native input flags must be booleans')
    if value['IsIgnoreCoolTime']:
        raise ValueError('Ignoring native cooldown is not a legal replay input')
    targets = value['SelectTargets']
    if targets is not None:
        if not isinstance(targets, list) or len(targets) > 64:
            raise ValueError('Native input target list exceeds supported bound')
        for target in targets:
            if not isinstance(target, dict) or set(target) != {'EntityId', 'Name', 'GroupTag'}:
                raise ValueError('Native input target identity is incomplete')
            group = target['GroupTag']
            if (type(target['EntityId']) is not int or not -(2**31) <= target['EntityId'] < 2**31
                    or not isinstance(target['Name'], str) or not target['Name']
                    or not isinstance(group, dict) or set(group) != {'value', 'label'}
                    or type(group['value']) is not int or not isinstance(group['label'], str)):
                raise ValueError('Native input target identity is invalid')
    return normalized


def read_native_input(obs, info):
    result = {name: obs.scalar(obs.field(info, '<' + name + '>k__BackingField')) for name in (*VECTORS, *FLAGS)}
    for name in VECTORS:
        result[name] = {axis: wire_float(value) for axis, value in result[name].items()}
    targets = obs.field(info, '<SelectTargets>k__BackingField')
    result['SelectTargets'] = None if not targets else [obs.props(entity, ['EntityId', 'Name', 'GroupTag']) for entity in obs.items(targets)]
    return result


def restore_native_input(obs, battle, value):
    value = validate_native_input(value)
    runtime = obs.r
    klass = runtime.resolve('MX.Logic.Battles.SkillCardInputInfo, BlueArchive')
    info = runtime.keep(runtime.object_new(klass))
    runtime.call(klass, '.ctor', info)
    for name in VECTORS:
        vector = (C.c_float * 3)(*(float(value[name][axis]) for axis in ('x', 'y', 'z')))
        obs.call(info, 'set_' + name, [C.addressof(vector)])
    for name in FLAGS:
        flag = C.c_bool(value[name])
        obs.call(info, 'set_' + name, [C.addressof(flag)])
    targets = None
    if value['SelectTargets'] is not None:
        entities = obs.items(obs.call(battle, 'get_AllActiveCharacters'))
        for group in ('PlayerSupporters', 'EnemySupporters'):
            entities.extend(obs.items(obs.call(battle, 'get_' + group)))
        resolved = []
        for identity in value['SelectTargets']:
            matches = [entity for entity in entities if obs.props(entity, ['EntityId', 'Name', 'GroupTag']) == identity]
            matches = list(dict.fromkeys(matches))
            if len(matches) != 1:
                raise ValueError('Native replay target absent or ambiguous; no substitute chosen')
            resolved.append(matches[0])
        targets = runtime.keep(runtime.api('array_new', C.c_void_p, C.c_void_p, C.c_size_t)(
            runtime.resolve('MX.Logic.BattleEntities.BattleEntity, BlueArchive'), len(resolved)))
        for index, entity in enumerate(resolved):
            runtime.barrier(targets, targets + 32 + index * 8, entity)
    obs.call(info, 'set_SelectTargets', [targets])
    actual = read_native_input(obs, info)
    if actual != value:
        raise RuntimeError('Native input field readback differs before ReceiveInput')
    return info
