"""Experimental native automatic-targeting input space, without combat tactics.

This is not a manual-UI equivalence claim. ReceiveInput enters the normal native
cost/acceptance path; only hand selection and waiting are optimized.
"""
import ctypes as C
import json



class SearchController:
    def __init__(self, genome, output, objective='win-frames'):
        self.genome, self.output = genome, output
        self.objective = objective
        self.kind = genome.get('kind')
        if self.kind not in ('program', 'sequence', 'axis'):
            raise ValueError('Unknown native search genome')
        self.slots = genome.get('slots', [])
        if not 1 <= len(self.slots) <= 256:
            raise ValueError('One to 256 action slots required')
        for slot in self.slots:
            if self.kind in ('program', 'sequence'):
                if set(slot) != {'hand', 'wait'} or type(slot['hand']) is not int or not 0 <= slot['hand'] < 3 or type(slot['wait']) is not int or not 0 <= slot['wait'] <= 600:
                    raise ValueError('Invalid hand/wait program slot')
            elif set(slot) != {'characterId', 'atFrame'} or not isinstance(slot['characterId'], str) or type(slot['atFrame']) is not int or slot['atFrame'] < 0:
                raise ValueError('Invalid exact-frame axis slot')
        if self.kind == 'axis' and [s['atFrame'] for s in self.slots] != sorted(s['atFrame'] for s in self.slots):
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
        if self.kind == 'program':
            self.next_frame = frame + self.slots[self.slot_index % len(self.slots)]['wait']
        elif self.kind == 'sequence':
            self.next_frame = frame + self.slots[self.slot_index]['wait'] if self.slot_index < len(self.slots) else None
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
            count, last = o.poll_skills(self.wrapper, self.pending['before'])
            if count > self.pending['before']:
                if count != self.pending['before'] + 1 or last['characterId'] != self.pending['characterId']:
                    raise RuntimeError('Unexpected native auto-skill acceptance')
                cast = dict(step=len(self.casts), inputFrame=self.pending['atFrame'], actual=last)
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
        if self.kind in ('program', 'sequence'):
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
            if ready and o.typename(card) == 'MX.Logic.Battles.CharacterSkillCard':
                # Original CharacterSkillCard.UseAsSelf calls this owner gate
                # before consuming the input (pinned native RVA 0x12a0840).
                # Reuse it; do not duplicate CC/behavior/animation rules.
                behavior = C.c_int32(o.scalar(o.call(card, 'get_CastSkillBehavior'))['value'])
                ready = bool(o.scalar(o.call(owner,
                    'O4b13896f317e72e56e983254567f06cfeb8911b37d1fa215b72ab02a73e18353',
                    [C.addressof(behavior)])))
        if not ready:
            if self.kind == 'axis':
                self.reject(frame, 'card_not_ready_at_exact_frame')
            else:
                self.next_frame = frame + 1
            return
        character = str(o.scalar(o.call(card, 'get_CharacterId')))
        before, _ = o.poll_skills(self.wrapper)
        native_input = {name: dict(x=0.0, y=0.0, z=0.0) for name in ('InputPosition', 'GuidePosition', 'GuideDirection')}
        native_input.update(AutoTargeting=True, IsAutoUse=False, IsIgnoreCoolTime=False, IsEmpty=False, SelectTargets=None)
        previous_inputs = o.call(card, 'get_InputInfos')
        event = o.submit_when_ready(self.battle, dict(card=dict(characterId=character), nativeInput=native_input))
        if not event:
            raise RuntimeError('Native readiness changed without an update')
        # CharacterSkillCard.ReceiveInput can return without taking the input
        # while the owner is action-locked/controlled. Let that original method
        # decide readiness, instead of reproducing its combat conditions here.
        # A consumed input changes State to 5 and installs its InputInfos list.
        if o.scalar(o.call(card, 'get_State'))['value'] != 5:
            if o.call(card, 'get_InputInfos') != previous_inputs:
                raise RuntimeError('Unrecognized native input transition')
            self.log('ignored_by_native', dict(frame=frame, slot=self.slot_index, characterId=character))
            if self.kind == 'axis':
                self.reject(frame, 'native_input_ignored_at_exact_frame')
            else:
                self.next_frame = frame + 1
            return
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
        if len(final['skillUses']) != len(self.casts) and self.valid:
            raise RuntimeError('Native skill uses do not match search acceptance log')
        return dict(genome=self.genome, valid=self.valid, rejections=self.rejections,
                    # A rejected candidate may finish a previously queued cast
                    # after the host acceptance deadline. Preserve it as invalid
                    # evidence; never promote it to a successful search axis.
                    unmatchedNativeSkillUses=final['skillUses'][len(self.casts):],
                    nativeRaidMetrics=self.obs.props(self.battle, ['CurrentBattlePlayerDamage', 'RaidBossHPRate'])
                        if self.objective == 'raid-progress' else None,
                    inputMode='ReceiveInput with native automatic targeting; manual UI reproduction unverified',
                    expandedAxis={'kind': 'axis', 'slots': [dict(characterId=x['characterId'], atFrame=x['atFrame']) for x in self.inputs]})
