"""Carry one single-boss raid settlement through the original damage event."""
import ctypes as C


def boss_entity(obs, battle):
    entities = obs.items(obs.call(battle, 'get_AllActiveCharacters'))
    bosses = [entity for entity in entities if entity and obs.typename(entity).endswith('.RaidBossCharacter')]
    return bosses[0] if len(bosses) == 1 else None


def settlement(obs, wrapper, battle):
    if not obs.r.method(obs.r.object_class(battle), b'get_RaidBossIndex', 0):
        return None
    summary = obs.call(wrapper, 'get_Summary')
    if not obs.r.method(obs.r.object_class(summary), b'get_RaidSummary', 0):
        return None
    raid = obs.call(summary, 'get_RaidSummary')
    if not raid:
        return None
    bosses = obs.items(obs.call(raid, 'get_RaidBossResults'))
    if len(bosses) != 1:
        return None
    result = bosses[0]
    marks = obs.props(obs.call(result, 'get_RaidDamage'), ['Index', 'GivenDamage', 'GivenGroggyPoint'])
    parts = obs.call(result, 'get_SubPartsHPs')
    entity = boss_entity(obs, battle)
    hp = obs.props(entity, ['HitPoint', 'MaxHitPoint']) if entity else None
    return {'bossIndex': int(marks['Index']), 'damage': int(marks['GivenDamage']),
            'groggy': int(marks['GivenGroggyPoint']), 'phase': int(obs.scalar(obs.call(result, 'get_AIPhase'))),
            'subparts': [obs.props(x, ['Key', 'Value']) for x in obs.items(parts)] if parts else [],
            'hp': int(hp['HitPoint']) if hp else None, 'maxHP': int(hp['MaxHitPoint']) if hp else None}


class RaidContinuation:
    def __init__(self, fixture, carry):
        self.source = carry
        self.event_frame = 2
        self.entered = None
        for name, size in (('bossIndex', 32), ('phase', 32), ('hp', 64),
                           ('maxHP', 64), ('damage', 64), ('groggy', 64)):
            value = carry.get(name)
            if type(value) is not int or not 0 <= value < 2**(size - 1):
                raise ValueError('Unsupported native raid settlement field ' + name)
        if (carry['bossIndex'] != 0 or carry.get('subparts') != []
                or not 0 < carry['hp'] < carry['maxHP']
                or carry['maxHP'] - carry['hp'] != carry['damage']):
            raise ValueError('Continuation requires a first-team settlement with one surviving boss and matching damage')
        nodes = [n for n in fixture['nodes'] if n['type'].split(',')[0].endswith('.RaidSetting')]
        if len(nodes) != 1:
            raise ValueError('Expected a single RaidSetting in the next team fixture')
        fields = {entry['name']: entry['value'] for entry in nodes[0]['fields']}
        original_hp = fields.get('<RaidBossHP>k__BackingField', {})
        if int.from_bytes(bytes.fromhex(original_hp.get('hex', '')), 'little', signed=True) != carry['maxHP']:
            raise ValueError('Next team requires a full-health fixture for the same boss')
        for field, name, expected in (('RaidBossHP', 'hp', 'System.Int64'),
                                      ('RaidBossInitialPhase', 'phase', 'System.Int32'),
                                      ('GroggyPoint', 'groggy', 'System.Int64')):
            slot = fields.get(f'<{field}>k__BackingField', {})
            if slot.get('type', '').split(',')[0] != expected or slot.get('kind') != 'value':
                raise ValueError('Unexpected native raid setting field ' + field)
            width = len(bytes.fromhex(slot['hex']))
            if width != (4 if expected == 'System.Int32' else 8):
                raise ValueError('Unexpected native raid setting width ' + field)
            slot['hex'] = carry[name].to_bytes(width, 'little', signed=True).hex()

    def bind(self, obs, setting):
        runtime = obs.r
        account, index, damage = C.c_int64(1), C.c_int32(0), C.c_int64(self.source['damage'])
        raid = obs.call(setting, 'get_RaidSetting')
        self.members = obs.call(raid, 'get_RaidMembers')
        args = [C.addressof(index)]
        if int(obs.scalar(obs.call(self.members, 'GetTotalDamage', args))) != 0:
            raise RuntimeError('Expected a fresh native raid damage collection')
        member_type = runtime.resolve('MX.Logic.Data.RaidMemberDescription, BlueArchive')
        member = runtime.keep(runtime.object_new(member_type))
        if runtime.method(member_type, b'.ctor', 0):
            runtime.call(member_type, '.ctor', member)
        obs.call(member, 'set_AccountId', [C.addressof(account)])
        collection_type = runtime.resolve('MX.Logic.Data.RaidDamageCollection, BlueArchive')
        collection = runtime.keep(runtime.object_new(collection_type))
        runtime.call(collection_type, '.ctor', collection)
        obs.call(member, 'set_DamageCollection', [collection])
        obs.call(self.members, 'Add', [member])
        obs.call(self.members, 'SetDamage', [C.addressof(account), C.addressof(index), C.addressof(damage)])
        if int(obs.scalar(obs.call(self.members, 'GetTotalDamage', args))) != damage.value:
            raise RuntimeError('Native raid damage carry failed readback')

    def advance_limit(self, obs, battle, frame, limit):
        if self.entered is not None:
            return limit
        if frame < self.event_frame:
            return min(limit, self.event_frame - frame)
        entity = boss_entity(obs, battle)
        if not entity:
            raise RuntimeError('Native continuation could not find exactly one boss')
        values = obs.props(entity, ['HitPoint', 'MaxHitPoint'])
        maximum, current = int(values['MaxHitPoint']), int(values['HitPoint'])
        if maximum != self.source['maxHP']:
            raise RuntimeError('Native continuation boss maximum HP differs')
        if frame == self.event_frame:
            runtime = obs.r
            index = C.c_int32(int(obs.scalar(obs.call(battle, 'get_RaidBossIndex'))))
            if index.value != self.source['bossIndex']:
                raise RuntimeError('Native continuation boss index differs')
            cls = runtime.resolve('MX.Logic.Battles.DamageUpdatedEventArgs, BlueArchive')
            event = runtime.keep(runtime.object_new(cls))
            runtime.call(cls, '.ctor', event, [C.addressof(index), self.members])
            obs.call(battle, 'OnDamageUpdated', [event])
            return 1
        if frame != self.event_frame + 1 or current != self.source['hp']:
            raise RuntimeError('Native continuation failed to match first-team remaining HP')
        self.entered = {'eventFrame': self.event_frame, 'entryFrame': frame, 'hp': current, 'maxHP': maximum,
                        'phase': int(obs.scalar(obs.call(battle, 'get_RaidBossAIPhase'))),
                        'groggy': int(obs.scalar(obs.call(battle, 'get_TotalGroggyPoint')))}
        if self.entered['phase'] != self.source['phase'] or self.entered['groggy'] != self.source['groggy']:
            raise RuntimeError('Native continuation failed to match first-team phase or groggy')
        return limit
