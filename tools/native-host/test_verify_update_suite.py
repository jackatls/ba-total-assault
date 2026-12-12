"""Parser and input integrity tests. Artificial records are never battle evidence."""
import contextlib
import gzip
import hashlib
import io
import json
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch


verify = runpy.run_path(str(Path(__file__).with_name('verify-update-suite.py')))


class RecordedPlanTest(unittest.TestCase):
    def test_original_holdout_inputs(self):
        # Exported from geburah-multiseed-20261204/holdout/candidate-000003-seed-609
        # and candidate-000004-seed-932. All accepted native inputs are retained
        # at the recorded frame with the original 30-frame acceptance deadline.
        root = Path(__file__).parent / 'examples' / 'r38'
        cases = [('003-seed-609', 39, 'c44836c111340716a91ce2bf881c5463fac0a67ca0fa0c776aac490781ffe331'),
                 ('004-seed-932', 50, '5b97fd3f173c15e27b0bdf18c7b476134b0c6ba9f20750a08cc06e564b302845')]
        for name, count, expected in cases:
            path = root / f'geburah-torment-holdout-{name}.json'
            raw = path.read_bytes().replace(b'\r\n', b'\n')
            self.assertEqual(hashlib.sha256(raw).hexdigest(), expected)
            plan = json.loads(raw)
            self.assertEqual(plan['stageId'], '1122107')
            self.assertEqual(len(plan['steps']), count)
            for step in plan['steps']:
                self.assertIsInstance(step['nativeInput'], dict)
                self.assertEqual(step['latestFrame'] - step['atFrame'], 30)


def lines(objects):
    return b''.join(json.dumps(obj).encode() + b'\n' for obj in objects)


def fixture(directory, seed=17, frames=3, stride=1, legacy=False, fallback=0, mutate=None):
    """Write a fixed two-input plan. A two-frame run ends before input two."""
    directory.mkdir()
    schedule = [*range(0, frames, stride), frames]
    steps = [dict(atFrame=i, latestFrame=i + 1, card=dict(characterId='1'),
                  nativeInput=dict(AutoTargeting=True)) for i in (0, 2)]
    plan = dict(steps=steps, stageId='test')
    flags = dict(buffs=True, internals=True, support=True, queues=True, world=False, stats=False)
    if not legacy:
        flags['boss_state'] = True
    config = dict(initial=dict(RandomSeed=seed, StageId='test', BattleDurationInFrame=3),
                  plan=plan, checkpoint_frames=stride, observations=flags)
    inputs = [dict(atFrame=s['atFrame'], characterId='1', nativeInput=s['nativeInput'],
                   inputMode='raw-native') for s in steps if s['atFrame'] < frames]
    casts = [dict(step=i, plannedFrame=x['atFrame'], inputFrame=x['atFrame'],
                  actual=dict(frame=str(x['atFrame'] + 1), characterId='1')) for i, x in enumerate(inputs)]
    states = []
    for frame in schedule:
        rng = dict(seed=seed, sequence=frame, index=0,
                   arrays={key: dict(length=1, hex='00000000') for key in ('mt', 'mag01')})
        payloads = {k: dict(coverage=dict(complete=True, gaps=[])) for k in ('commands', 'delayedEffects')}
        states.append(dict(battle=dict(CurrentFrame=frame, StageId='test'),
                           logicState=dict(value=3 if frame == frames else 2), summary={}, entities=[dict(hp=5)],
                           cards=dict(manager={}, hand=[], deck=[], ui={}), buffs=dict(frame=frame),
                           internals=dict(clock=dict(CurrentFrame=frame), random=rng,
                                          queuePayloadsObserved=True, queuePayloads=payloads),
                           boss=dict(CurrentBattlePlayerDamage='0', RaidBossAIPhase='0'),
                           skillUses=[c['actual'] for c in casts if int(c['actual']['frame']) <= frame]))
    report = dict(engine='test', loop='test', original_exe_loaded=False, unity_player_loaded=False,
                  completed=True, battle_executed=True, updates=frames, final=states[-1], casts=casts,
                  inputs=inputs, planned_steps=2, submitted_steps=len(inputs), accepted_steps=len(casts),
                  native_controls=[])
    if not legacy:
        report.update(skill_polling=dict(enabled=True, indexed=2, fallback=fallback),
                      observation_metadata=dict(enabled=True))
    files = ('fixture.json', 'plan.json', 'GameAssembly.dll', 'baselib.dll', 'global-metadata.dat', 'stats.json')
    manifest = [dict(path=name, bytes=1, sha256=f'{i:064x}') for i, name in enumerate(files)]
    if mutate:
        mutate(config, report, states, manifest)
    events = [dict(check='native_checkpoint', frame=i, updates=i) for i in schedule[1:]]
    events.append(dict(check='native_battle_result', **{k: v for k, v in report.items() if k != 'final'}))
    for name, value in [('configuration', config), ('report', report), ('manifest', manifest),
                        ('process', dict(exit_hex='0x0', timeout=False))]:
        (directory / (name + '.json')).write_text(json.dumps(value), encoding='utf-8')
    (directory / 'stdout.jsonl').write_bytes(lines(events))
    (directory / 'inputs.jsonl').write_bytes(lines(inputs))
    if legacy:
        (directory / 'checkpoints.jsonl').write_bytes(lines(states))
    else:
        (directory / 'checkpoints.jsonl.gz').write_bytes(gzip.compress(lines(states)))
    return directory


class VerifySuiteTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.baseline = fixture(self.root / 'ref', legacy=True)
        self.n = 0

    def run_case(self, candidate, *extra, ok=True):
        self.n += 1
        output = self.root / f'out-{self.n}.json'
        args = ['verify', '--pair', str(self.baseline), str(candidate), '--output', str(output), *map(str, extra)]
        with patch.object(sys, 'argv', args), contextlib.redirect_stdout(io.StringIO()):
            code = verify['main']()
        result = json.loads(output.read_bytes())
        self.assertEqual(result['matched'], ok, result)
        self.assertEqual(code, 0 if ok else 1)
        return result

    def test_seed_coverage_and_variable_cast_count(self):
        a = fixture(self.root / 'a')
        b = fixture(self.root / 'b', seed=99, frames=2, legacy=True)
        c = fixture(self.root / 'c', seed=99, frames=2)
        options = ('--pair', b, c, '--require-full', '--require-indexed', '--require-seeds', 17, 99)
        cases = self.run_case(a, *options)['cases']
        self.assertEqual([x['candidate']['casts'] for x in cases], [2, 1])
        self.assertEqual(cases[0]['candidate']['skill_polling']['fallback'], 0)
        self.assertIsNone(cases[0]['baseline']['skill_polling'])
        self.assertEqual(cases[0]['candidate']['observation_metadata'], dict(enabled=True))
        self.run_case(a, *options, '--casts', 2, ok=False)
        self.run_case(a, '--require-seeds', 17, 99, ok=False)

    def test_nested_sampling_and_last_partial_stride(self):
        candidate = fixture(self.root / 'new', stride=2)
        case = self.run_case(candidate)['cases'][0]
        self.assertEqual((case['scope'], case['matched_pairs']), ('sampled', 3))
        self.assertEqual(case['baseline']['records'], 4)
        self.run_case(candidate, '--require-full', ok=False)

    def test_fallback_telemetry_is_not_battle_state(self):
        candidate = fixture(self.root / 'new', fallback=1)
        self.assertEqual(self.run_case(candidate)['cases'][0]['candidate']['skill_polling']['fallback'], 1)
        self.run_case(candidate, '--require-indexed', ok=False)

    def test_negative_records(self):
        def changed_seed(config, report, states, manifest):
            config['initial']['RandomSeed'] += 1

        def changed_axis(config, report, states, manifest):
            config['plan']['steps'][0]['latestFrame'] += 1

        def changed_table(config, report, states, manifest):
            manifest[-1]['sha256'] = 'a' * 64

        def missing_helper(config, report, states, manifest):
            report['update_optimization'] = dict(helper_sha256='a' * 64)

        def changed_state(config, report, states, manifest):
            states[1]['entities'][0]['hp'] = 5.0000000001

        def lost_queue(config, report, states, manifest):
            states[1]['internals']['queuePayloads']['commands']['coverage']['complete'] = False

        def repeated_frame(config, report, states, manifest):
            states[1] = states[0]

        for change, reason in [(changed_seed, 'RandomSeed'), (changed_axis, 'latestFrame'),
                               (changed_table, 'runtime_tables_sha256'), (missing_helper, 'absent from manifest DLLs'),
                               (changed_state, 'frame[1].entities[0].hp'),
                               (lost_queue, 'coverage gap'), (repeated_frame, 'stage/frame mismatch')]:
            with self.subTest(change=change):
                candidate = fixture(self.root / change.__name__, mutate=change)
                case = self.run_case(candidate, ok=False)['cases'][0]
                self.assertIn(reason, case['error'])

    def test_truncated_input_and_gzip(self):
        for name in ('inputs.jsonl', 'checkpoints.jsonl.gz', 'stdout.jsonl'):
            with self.subTest(name=name):
                candidate = fixture(self.root / name)
                path = candidate / name
                path.write_bytes(path.read_bytes()[:-5])
                self.run_case(candidate, ok=False)


if __name__ == '__main__':
    unittest.main()
