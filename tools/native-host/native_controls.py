"""Replay recorded card-manager controls between original Battle.Update calls.

Only the two audited native bullet-time methods are supported. This does not
emulate Unity timeScale, selection UI, or arbitrary callbacks inside Update.
"""
import ctypes as C
import json


class NativeControls:
    def __init__(self, observation, battle, plan, log_path):
        self.obs, self.battle, self.log_path = observation, battle, log_path
        self.events = plan.get('controls', [])
        if not isinstance(self.events, list):
            raise ValueError('Native controls must be a list')
        self.index = 0
        self.applied = []
        order = []
        for event in self.events:
            if set(event) != {'atFrame', 'sequence', 'method', 'value', 'before', 'after'}:
                raise ValueError('Unsupported native control fields')
            if event['method'] not in ('SetBulletTime', 'set_IsBulletTime'):
                raise ValueError('Unsupported native control method')
            if any(type(event[k]) is not bool for k in ('value', 'before', 'after')):
                raise ValueError('Native control values must be boolean')
            if event['value'] != event['after']:
                raise ValueError('Recorded native control did not reach its requested value')
            if any(type(event[k]) is not int or event[k] < 0 for k in ('atFrame', 'sequence')):
                raise ValueError('Invalid native control frame or sequence')
            order.append((event['sequence'], event['atFrame']))
        if order != sorted(order):
            raise ValueError('Native controls are out of order')
        if self.events:
            steps = plan['steps']
            for step in steps:
                if 'nativeInput' not in step or type(step.get('sequence')) is not int or step['sequence'] < 0:
                    raise ValueError('Controls require sequenced raw native inputs')
                order.append((step['sequence'], step['atFrame']))
            if [s['sequence'] for s in steps] != sorted(s['sequence'] for s in steps):
                raise ValueError('Native inputs are out of sequence')
            if len({s['atFrame'] for s in steps}) != len(steps):
                raise ValueError('Multiple inputs in one frame are not supported')
            ordered = sorted(order)
            if len({seq for seq, _ in ordered}) != len(ordered):
                raise ValueError('Duplicate external event sequence')
            if [frame for _, frame in ordered] != sorted(frame for _, frame in ordered):
                raise ValueError('External event frames are out of sequence')

    @property
    def next_frame(self):
        return self.events[self.index]['atFrame'] if self.index < len(self.events) else None

    def apply(self, frame, before_sequence=None):
        while self.index < len(self.events):
            event = self.events[self.index]
            if event['atFrame'] < frame:
                raise RuntimeError('Native control frame missed; refusing to move recorded call')
            if event['atFrame'] > frame or (before_sequence is not None and event['sequence'] >= before_sequence):
                return
            manager = self.obs.call(self.obs.call(self.battle, 'get_PlayerGroup'), 'get_PlayerSkillCardManager')
            before = self.obs.scalar(self.obs.call(manager, 'get_IsBulletTime'))
            if before != event['before']:
                raise RuntimeError('Native control precondition differs from real UI recording')
            value = C.c_bool(event['value'])
            self.obs.call(manager, event['method'], [C.addressof(value)])
            after = self.obs.scalar(self.obs.call(manager, 'get_IsBulletTime'))
            if after != event['after']:
                raise RuntimeError('Native control readback differs from real UI recording')
            row = dict(event, observedBefore=before, observedAfter=after)
            with self.log_path.open('a', encoding='utf-8') as log:
                log.write(json.dumps(row) + '\n')
            self.applied.append(row)
            self.index += 1

    def finish(self):
        if self.index != len(self.events):
            raise RuntimeError('Battle ended with unapplied native controls')
