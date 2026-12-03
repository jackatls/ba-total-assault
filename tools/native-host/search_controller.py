"""Experimental native automatic-targeting input space, without combat tactics.

This is not a manual-UI equivalence claim. ReceiveInput enters the normal native
cost/acceptance path; only hand selection and waiting are optimized.
"""
import ctypes as C
import json



class SearchController:
    def __init__(self, genome, output):
        self.genome, self.output = genome, output
        if genome.get('kind') not in ('program', 'axis'):
            raise ValueError('Unknown native search genome')
        self.slots = genome.get('slots', [])
        if not 1 <= len(self.slots) <= 256:
            raise ValueError('One to 256 action slots required')
        for slot in self.slots:
            if genome['kind'] == 'program':
                if set(slot) != {'hand', 'wait'} or type(slot['hand']) is not int or not 0 <= slot['hand'] < 3 or type(slot['wait']) is not int or not 0 <= slot['wait'] <= 600:
                    raise ValueError('Invalid hand/wait program slot')
            elif set(slot) != {'characterId', 'atFrame'} or not isinstance(slot['characterId'], str) or type(slot['atFrame']) is not int or slot['atFrame'] < 0:
                raise ValueError('Invalid exact-frame axis slot')
        if genome['kind'] == 'axis' and [s['atFrame'] for s in self.slots] != sorted(s['atFrame'] for s in self.slots):
            raise ValueError('Axis frames must be ordered')
        self.inputs, self.casts, self.rejections = [], [], []
        self.slot_index, self.pending, self.valid = 0, None, True
        self.next_frame = self.slots[0].get('wait', self.slots[0].get('atFrame'))

    def bind(self, obs, battle, wrapper):
        self.obs, self.battle, self.wrapper = obs, battle, wrapper
        self.manager = obs.manager(battle)
        if obs.scalar(obs.call(self.manager, 'get_IsAutoUse')):
            raise RuntimeError('Search requires automatic manager playback disabled')

    def log(self, kind, value):
        with (self.output / 'program-events.jsonl').open('a', encoding='utf-8') as log:
            log.write(json.dumps(dict(kind=kind, **value)) + '\n')

    def advance_slot(self, frame):
        self.slot_index += 1
        if self.genome['kind'] == 'program':
            self.next_frame = frame + self.slots[self.slot_index % len(self.slots)]['wait']
        else:
            self.next_frame = self.slots[self.slot_index]['atFrame'] if self.slot_index < len(self.slots) else None

    def reject(self, frame, reason):
        event = dict(frame=frame, slot=self.slot_index, reason=reason)
        self.rejections.append(event)
        self.log('rejected', event)
        self.valid = False
        self.pending, self.next_frame = None, None

    def tick(self, frame, submit=True):
        o = self.obs
        if self.pending:
            uses = o.skill_uses(self.wrapper)
            if len(uses) > self.pending['before']:
                if len(uses) != self.pending['before'] + 1 or uses[-1]['characterId'] != self.pending['characterId']:
                    raise RuntimeError('Unexpected native auto-skill acceptance')
                cast = dict(step=len(self.casts), inputFrame=self.pending['atFrame'], actual=uses[-1])
                self.casts.append(cast)
                self.log('accepted', cast)
                self.pending = None
                self.advance_slot(frame)
            elif frame >= self.pending['atFrame'] + 30:
                self.reject(frame, 'native_acceptance_deadline')
            else:
                self.next_frame = frame + 1
                return
        if not submit or self.next_frame is None or frame < self.next_frame:
            return
        if len(self.inputs) >= 256:
            self.reject(frame, 'action_budget')
            return
        slot = self.slots[self.slot_index % len(self.slots)]
        hand = [o.field(s, 'SkillCard') for s in o.items(o.call(self.manager, 'get_Hand'))]
        if self.genome['kind'] == 'program':
            card = hand[slot['hand']] if slot['hand'] < len(hand) else None
        else:
            if frame != slot['atFrame']:
                self.reject(frame, 'exact_input_frame_missed')
                return
            cards = [c for c in hand if c and str(o.scalar(o.call(c, 'get_CharacterId'))) == slot['characterId']]
            card = cards[0] if len(cards) == 1 else None
        ready = card and o.scalar(o.call(card, 'get_State'))['value'] in (1, 7)
        zero = C.c_int32(0)
        if ready:
            owner = o.call(card, 'get_OwnerEntity')
            ready = o.scalar(o.call(owner, 'get_Alive'))
            if o.scalar(o.call(card, 'get_BaseCostLength')) != 1:
                self.reject(frame, 'multi_stage_card_not_supported')
                return
            cost = o.scalar(o.call(card, 'GetBaseCost', [C.addressof(zero)]))
            # Read exactly the versioned native current-cost field; no cost model.
            available = o.scalar(o.field(self.manager, 'O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62'))
            ready = ready and available >= cost
        if not ready:
            if self.genome['kind'] == 'axis':
                self.reject(frame, 'card_not_ready_at_exact_frame')
            else:
                self.next_frame = frame + 1
            return
        character = str(o.scalar(o.call(card, 'get_CharacterId')))
        before = len(o.skill_uses(self.wrapper))
        native_input = {name: dict(x=0.0, y=0.0, z=0.0) for name in ('InputPosition', 'GuidePosition', 'GuideDirection')}
        native_input.update(AutoTargeting=True, IsAutoUse=False, IsIgnoreCoolTime=False, IsEmpty=False, SelectTargets=None)
        event = o.submit_when_ready(self.battle, dict(card=dict(characterId=character), nativeInput=native_input))
        if not event:
            raise RuntimeError('Native readiness changed without an update')
        event.update(programSlot=self.slot_index, availableCostBefore=available, baseCostBefore=cost)
        self.inputs.append(event)
        self.log('input', event)
        self.pending = dict(event, before=before)
        self.next_frame = frame + 1

    def finish(self, final):
        if self.pending:
            self.tick(final['battle']['CurrentFrame'], submit=False)
        if self.pending:
            self.reject(final['battle']['CurrentFrame'], 'battle_ended_before_acceptance')
        if len(final['skillUses']) != len(self.casts):
            raise RuntimeError('Native skill uses do not match search acceptance log')
        return dict(genome=self.genome, valid=self.valid, rejections=self.rejections,
                    inputMode='ReceiveInput with native automatic targeting; manual UI reproduction unverified',
                    expandedAxis={'kind': 'axis', 'slots': [dict(characterId=x['characterId'], atFrame=x['atFrame']) for x in self.inputs]})
