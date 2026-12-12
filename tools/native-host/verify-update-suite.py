"""Audit standalone run-battle.py logs without launching a game or a worker.

    python verify-update-suite.py --pair ref371 opt371 --pair ref17 opt17 \
        --require-seeds 371 17 --require-full --frames 7200 --output comparison.json

Use the run-NNN subdirectory for repeated workers. Omit --casts when different
seeds finish with different numbers of accepted inputs. A failed seed, changed
fixture or substituted axis cannot satisfy --require-seeds for another group.
Raw hashes identify the logs read here. Runtime/data hashes are the worker's
manifest claims, so the original source tree need not still exist.
"""
import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re
import zlib


def check(condition, message):
    if not condition:
        raise ValueError(message)


def object_from_pairs(pairs):
    result = dict(pairs)
    check(len(result) == len(pairs), 'duplicate JSON key')
    return result


def invalid_number(value):
    raise ValueError(f'invalid JSON number {value}')


def parse(raw):
    return json.loads(raw, object_pairs_hook=object_from_pairs, parse_constant=invalid_number)


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def compare(a, b, path):
    """Give the first differing field without dumping large RNG/queue arrays."""
    if type(a) is type(b):
        if isinstance(a, dict):
            check(a.keys() == b.keys(), f'{path}: changed fields {sorted(a.keys() ^ b.keys())}')
            for key in a:
                compare(a[key], b[key], f'{path}.{key}')
            return
        if isinstance(a, list):
            check(len(a) == len(b), f'{path}: length {len(a)} != {len(b)}')
            for i, (u, v) in enumerate(zip(a, b)):
                compare(u, v, f'{path}[{i}]')
            return
        if a == b and (not isinstance(a, float) or a.hex() == b.hex()):
            return
    raise ValueError(f'{path}: {repr(a)[:100]} != {repr(b)[:100]}')


def optimization_fields(node, keyword, path='update_optimization'):
    found = {}
    if isinstance(node, dict):
        for key, value in node.items():
            if keyword in key.lower():
                found[f'{path}.{key}'] = value
            else:
                found.update(optimization_fields(value, keyword, f'{path}.{key}'))
    return found


def manifest_identity(rows, has_plan):
    # run-battle emits fixture, optional plan, helpers, data, game and host files.
    # Offline packages relocate sources and omit packaging/build receipts.
    core = {'gameassembly.dll', 'baselib.dll', 'global-metadata.dat'}
    data = []
    for row in rows:
        check(re.fullmatch('[0-9a-f]{64}', row['sha256']) and row['bytes'] >= 0,
              'invalid manifest row')
    # Character stats, skills and AI tables include JSON files as well as
    # serialized binary tables. Exclude only known packaging receipts.
    receipts = {'ba-loop.build.json', 'import-manifest.json'}
    for row in rows[2 if has_plan else 1:]:
        p = PureWindowsPath(row['path'])
        name = p.name.lower()
        if name in core or (p.suffix.lower() in {'.bytes', '.bin', '.dat', '.json'} and name not in receipts):
            data.append((name, row['bytes'], row['sha256']))
    check(core <= {name for name, _, _ in data}, 'missing native runtime files in manifest')
    check(len(data) > len(core), 'manifest contains no battle data tables')
    result = dict(fixture_sha256=rows[0]['sha256'], runtime_tables_sha256=digest(sorted(data)),
                  runtime_tables_files=len(data))
    if has_plan:
        check(PureWindowsPath(rows[1]['path']).suffix.lower() == '.json', 'missing replay plan in manifest')
        result['plan_file_sha256'] = rows[1]['sha256']
    return result


def validate_inputs(config, report, read_log, args, info):
    plan = config['plan'] or {}
    steps = plan.get('steps', [])
    inputs, casts = report['inputs'], report['casts']
    controls = report.get('native_controls', [])
    check(config.get('search_genome') is None and report.get('search_program') is None,
          'expected replay logs, not search output')
    check(report['planned_steps'] == len(steps) and report['submitted_steps'] == len(inputs)
          and report['accepted_steps'] == len(casts) == len(inputs) <= len(steps),
          'inconsistent planned/submitted/accepted counts')
    check(args.casts is None or args.casts == len(casts), 'unexpected accepted cast count')
    for name, rows in [('inputs', inputs), ('controls', controls)]:
        compare(rows, read_log(name + '.jsonl', bool(rows)), name + '.jsonl')
    expected = [dict(x, observedBefore=x['before'], observedAfter=x['after'])
                for x in plan.get('controls', [])]
    compare(expected, controls, 'plan.controls')
    delayed = []
    for i, (step, command, cast) in enumerate(zip(steps, inputs, casts)):
        actual = cast['actual']
        frame = command['atFrame']
        check(cast['step'] == i and step['atFrame'] == cast['plannedFrame']
              and frame == cast['inputFrame'] and step['atFrame'] <= frame
              <= int(actual['frame']) <= step['latestFrame']
              and str(step['card']['characterId']) == command['characterId'] == actual['characterId'],
              f'input/cast {i} does not match plan or acceptance window')
        if 'nativeInput' in step:
            check(frame == step['atFrame'] and command['inputMode'] == 'raw-native',
                  f'raw input {i} moved or substituted')
            compare(step['nativeInput'], command['nativeInput'], f'inputs[{i}].nativeInput')
        elif frame != step['atFrame']:
            delayed.append(dict(step=i, planned=step['atFrame'], submitted=frame))
    # A completed battle may end before the last planned step.
    if len(steps) > len(casts):
        next_step = steps[len(casts)]
        deadline = next_step['atFrame'] if 'nativeInput' in next_step else next_step['latestFrame']
        check(deadline >= report['updates'], 'missing planned input')
    compare([c['actual'] for c in casts], report['final']['skillUses'], 'final.skillUses')
    info.update(casts=len(casts), planned=len(steps), delayed_inputs=delayed,
                raw_native=sum('nativeInput' in step for step in steps[:len(casts)]),
                inputs_sha256=digest(inputs), controls=len(controls))


class Round:
    def __init__(self, directory, args, info):
        self.directory = directory.resolve()
        self.info = info
        hashes = info['raw_sha256'] = {}
        parent = self.directory
        index = 1
        if not (parent / 'process.json').is_file() and re.fullmatch(r'run-\d+', parent.name):
            index = int(parent.name[4:])
            parent = parent.parent

        def read(name, root=None):
            raw = ((root or self.directory) / name).read_bytes()
            hashes[name] = hashlib.sha256(raw).hexdigest()
            return raw

        def read_log(name, required):
            if not required and not (self.directory / name).exists():
                return []
            return [parse(line) for line in read(name).splitlines()]

        process = parse(read('process.json', parent))
        check(process['exit_hex'] == '0x0' and process['timeout'] is False, 'failed worker')
        config = self.config = parse(read('configuration.json'))
        report = self.report = parse(read('report.json'))
        initial = config['initial']
        frames = self.frames = report['updates']
        stride = self.stride = config['checkpoint_frames']
        polling = report.get('skill_polling')
        if polling is not None:
            check(type(polling['enabled']) is bool and all(type(polling[k]) is int and polling[k] >= 0
                                                          for k in ('indexed', 'fallback')),
                  'invalid skill polling counters')
        optimization = report.get('update_optimization')
        info.update(stage=str(initial['StageId']), seed=initial['RandomSeed'], frames=frames, loop=report['loop'],
                    stride=stride, plan_sha256=digest(config['plan']), observations=config['observations'],
                    fallback_fields=optimization_fields(optimization, 'fallback') or None,
                    skill_polling=polling, observation_metadata=report.get('observation_metadata'),
                    optimization=optimization, entity_batch=report.get('entity_batch'),
                    worker_affinity_mask=report.get('worker_affinity_mask'))
        check(type(stride) is int and stride > 0 and type(frames) is int and frames > 0
              and (args.frames is None or frames == args.frames), 'unexpected update count/stride')
        check(report['original_exe_loaded'] is False and report['unity_player_loaded'] is False
              and report['battle_executed'] is True and report['completed'] is True
              and report['final']['logicState']['value'] == 3, 'not a finished standalone battle')
        plan = config['plan'] or {}
        check(str(plan.get('stageId', info['stage'])) == info['stage'], 'plan stage mismatch')
        # Older workers omitted the plan file from their manifest. The plan
        # embedded in configuration.json remains mandatory for every replay.
        manifest = parse(read('manifest.json', parent))
        info.update(manifest_identity(manifest, plan != {'steps': []} and bool(plan) and 'native_controls' in report))
        libraries = {row['sha256'] for row in manifest if row['path'].lower().endswith('.dll')}
        helpers = optimization_fields(optimization, 'helper_sha256')
        for key, sha in helpers.items():
            check(sha in libraries, f'{key} absent from manifest DLLs')
        for key, sha in optimization_fields(config.get('update_optimization'), 'helper_sha256').items():
            check(helpers.get(key) == sha, f'{key} differs between configuration and report')
        validate_inputs(config, report, read_log, args, info)
        self.schedule = [*range(0, frames, stride), frames]
        # stdout identifies the worker and the exact run within a repeated process.
        pending, n = [], 0
        for line in read('stdout.jsonl', parent).splitlines():
            event = parse(line)
            if event.get('check') == 'native_checkpoint':
                pending.append((event['frame'], event['updates']))
            if event.get('check') == 'native_battle_result':
                n += 1
                if n == index:
                    compare([(x, x) for x in self.schedule[1:]], pending, 'stdout checkpoints')
                    compare(dict(check='native_battle_result', **{k: v for k, v in report.items()
                                                                 if k != 'final'}), event, 'stdout result')
                    break
                pending = []
        check(n == index, 'missing stdout battle result')
        flags = config['observations']
        self.boss = flags.get('boss_state', report['final'].get('boss') is not None)
        info['boss_observed'] = self.boss
        if args.require_full:
            check(stride == 1 and self.boss and all(flags[k] for k in ('buffs', 'internals', 'support', 'queues')),
                  'full comparison requires every frame, boss, buffs, internals, support and queues')
        paths = [self.directory / ('checkpoints.jsonl' + ext) for ext in ('', '.gz')]
        check(sum(p.is_file() for p in paths) == 1, 'expected exactly one checkpoint log')
        self.trace = next(p for p in paths if p.is_file())
        with self.trace.open('rb') as f:
            hashes[self.trace.name] = hashlib.file_digest(f, 'sha256').hexdigest()

    def validate(self, state, frame):
        flags = self.config['observations']
        check(state['battle']['CurrentFrame'] == frame
              and str(state['battle']['StageId']) == self.info['stage'], 'stage/frame mismatch')
        check(state['entities'] and 'summary' in state and 'logicState' in state
              and {'manager', 'hand', 'deck', 'ui'} <= state['cards'].keys()
              and isinstance(state['skillUses'], list), 'incomplete battle snapshot')
        for key in ('buffs', 'internals', 'world', 'stats'):
            check((state.get(key) is not None) == flags[key], f'{key} observation mismatch')
        check((state.get('boss') is not None) == self.boss, 'boss observation mismatch')
        if self.boss:
            check({'CurrentBattlePlayerDamage', 'RaidBossAIPhase'} <= state['boss'].keys(),
                  'incomplete boss snapshot')
        if flags['buffs']:
            check(state['buffs']['frame'] == frame, 'buff frame mismatch')
        if flags['internals']:
            internals = state['internals']
            rng = internals['random']
            check(internals['clock']['CurrentFrame'] == frame and rng['seed'] == self.info['seed']
                  and {'index', 'sequence'} <= rng.keys(), 'RNG seed/state or clock mismatch')
            for key in ('mt', 'mag01'):
                row = rng['arrays'][key]
                check(row['length'] > 0 and len(row['hex']) == 8 * row['length'], 'incomplete RNG array')
        if flags['queues']:
            check(state['internals']['queuePayloadsObserved'] is True, 'queues not observed')
            for key in ('commands', 'delayedEffects'):
                coverage = state['internals']['queuePayloads'][key]['coverage']
                check(coverage['complete'] is True and coverage['gaps'] == [], f'{key} coverage gap')
        if frame == self.frames:
            compare(self.report['final'], state, 'report.final')
            self.info['boss_final'] = state.get('boss')


def audit(left, right, args, result):
    check(left.resolve() != right.resolve(), 'cannot compare a run to itself')
    a, b = [Round(p, args, result[key]) for key, p in [('baseline', left), ('candidate', right)]]
    if args.require_indexed:
        polls = b.info['skill_polling']
        check(polls and polls['enabled'] and polls['indexed'] > 0 and polls['fallback'] == 0,
              'candidate indexed polling missing, inactive or fell back')
    for key in ('initial', 'plan', 'ground_visual_directions'):
        compare(a.config.get(key), b.config.get(key), f'configuration.{key}')
    for key in ('frames', 'fixture_sha256', 'plan_file_sha256', 'runtime_tables_sha256', 'boss_observed'):
        compare(a.info.get(key), b.info.get(key), key)
    for key in ('engine', 'inputs', 'casts', 'native_controls'):
        compare(a.report.get(key), b.report.get(key), key)
    compare({k: v for k, v in a.config['observations'].items() if k != 'boss_state'},
            {k: v for k, v in b.config['observations'].items() if k != 'boss_state'}, 'observations')
    fine, coarse = sorted([a, b], key=lambda x: x.stride)
    check(coarse.stride % fine.stride == 0, 'sampling schedules are not nested')
    result.update(stride=coarse.stride, scope='every_frame' if coarse.stride == 1 else 'sampled',
                  matched_pairs=0)
    hashes = [hashlib.sha256(), hashlib.sha256()]
    with ExitStack() as files:
        streams = [files.enter_context((gzip.open if x.trace.suffix == '.gz' else open)(x.trace, 'rb'))
                   for x in (a, b)]
        for frame in fine.schedule:
            states = []
            for run, stream, sha in zip((a, b), streams, hashes):
                if frame != run.frames and frame % run.stride:
                    continue
                line = stream.readline()
                check(line, f'frame {frame}: {run.directory} trace truncated')
                sha.update(line)
                # For byte-identical lines, one strict parse validates both logs.
                state = states[0][1] if states and line == states[0][0] else parse(line)
                try:
                    run.validate(state, frame)
                except (ValueError, KeyError, TypeError) as exc:
                    raise ValueError(f'{run.directory}, frame {frame}: {exc}') from exc
                states.append((line, state))
            if len(states) == 2:
                if states[0][0] != states[1][0]:
                    compare(states[0][1], states[1][1], f'frame[{frame}]')
                result['matched_pairs'] += 1
        for run, stream, sha in zip((a, b), streams, hashes):
            check(not stream.read(1), f'{run.directory}: unexpected trailing checkpoint')
            run.info.update(records=len(run.schedule), decompressed_sha256=sha.hexdigest())
    check(result['matched_pairs'] == len(coarse.schedule), 'incomplete overlap')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--pair', nargs=2, action='append', type=Path, required=True, metavar=('BASE', 'TEST'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--frames', type=int)
    parser.add_argument('--casts', type=int)
    parser.add_argument('--require-seeds', nargs='+', type=int, help='required for every fixture/axis group')
    parser.add_argument('--require-full', action='store_true')
    parser.add_argument('--require-indexed', action='store_true',
                        help='require positive indexed polling count and zero fallbacks on every candidate')
    args = parser.parse_args()
    results, groups, errors = [], {}, []
    for left, right in args.pair:
        case = dict(baseline=dict(path=str(left)), candidate=dict(path=str(right)), matched=False)
        results.append(case)
        try:
            audit(left, right, args, case)
            case['matched'] = True
            info = case['baseline']
            key = (info['stage'], info['fixture_sha256'], info['runtime_tables_sha256'], info['plan_sha256'])
            groups.setdefault(key, set()).add(info['seed'])
            print(f"{left} vs {right}: {case['matched_pairs']} matching states ({case['scope']})", flush=True)
        except (ValueError, OSError, EOFError, zlib.error, KeyError, IndexError, TypeError, AttributeError) as exc:
            case['error'] = str(exc)
            print(f'{left} vs {right}: FAILED {exc}', flush=True)
    for key, seeds in groups.items():
        missing = sorted(set(args.require_seeds or []) - seeds)
        if missing:
            errors.append(f'stage/fixture/tables/plan {key} missing seeds {missing}')
    matched = all(r['matched'] for r in results) and not errors
    report = dict(matched=matched, required_seeds=args.require_seeds, errors=errors, cases=results)
    with args.output.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2, allow_nan=False)
    for error in errors:
        print(error)
    return 0 if matched else 1


if __name__ == '__main__':
    raise SystemExit(main())
