"""Run fresh standalone native/host comparisons using the R38 trace auditor.

  python -B run-suite-r40.py --local-root C:/work/.local --cpu 6 --output D:/runs/test \
      --experimental-entity-traversal D:/build/ba-entity-batch.dll --dry-run

Remove --dry-run and choose a new output directory to execute. DLL arguments
and --experimental-fast-observation apply only to custom. With overrides the
default compares both host and custom to a single clean native run for each
seed. --candidate custom skips host. --native-suite DIR reuses a previous
suite's native logs in place and checks their recorded hashes before reuse.
Each seed has its own recorded inputs. Full and sampled coverage stay separate.
The full 371 audit uses normal native GC in both arms. Retaining an entire
battle of per-frame observation allocations can exceed the deferred GC limit.
The timings of these single instrumented runs are not hot-loop benchmarks.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

from update_profiles import BASE, options


HERE = Path(__file__).resolve().parent
RUNNER = HERE / 'run-battle.py'
VERIFY = HERE / 'verify-update-suite.py'
BENCH = runpy.run_path(str(HERE / 'benchmark-update-series.py'))
HOST = (*BASE, 'coroutine-cleanup', 'skill-miss')
LIBRARIES = (*HOST, 'effect-compaction')
# Seed -> stage, ending frame, accepted count, stride, input file.
SCENARIOS = {
    371: ('1122107', 7200, 52, 1, 'geburah-torment-best-axis.json'),
    609: ('1122107', 6245, 39, 30, 'r38/geburah-torment-holdout-003-seed-609.json'),
    932: ('1122107', 7200, 50, 30, 'r38/geburah-torment-holdout-004-seed-932.json'),
    314159: ('24', 3588, 3, 30, 'scenario/plan.json'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def parse(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    p.add_argument('--local-root', type=Path, default=HERE.parents[1] / '.local')
    for name in ('game', 'helpers', 'fixture', 'data-dir', 'shiro-pack'):
        p.add_argument('--' + name, type=Path)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--native-suite', type=Path, help='reuse native logs from a completed R40 baseline')
    p.add_argument('--cpu', type=int, required=True)
    p.add_argument('--seeds', type=int, choices=tuple(SCENARIOS), nargs='+', default=list(SCENARIOS))
    p.add_argument('--dry-run', action='store_true', help='validate paths and write commands only')
    p.add_argument('--candidate', choices=('host', 'custom', 'both'))
    for name in (*LIBRARIES, 'dirty-r45', 'hash-r47', 'reader-r49', 'templates-r52', 'steps-r54', 'reserve-r57', 'filters-r58', 'pools-r59', 'stats-r61', 'aura-r62', 'layout-r63', 'iter-r64', 'keys-r66'):
        p.add_argument('--experimental-' + name, type=Path, metavar='DLL')
    p.add_argument('--experimental-support-effect-snapshot', action='store_true')
    p.add_argument('--experimental-fast-observation', action='store_true')
    p.add_argument('--experimental-borrow-r46', action='store_true')
    p.add_argument('--experimental-marks-r55', action='store_true')
    p.add_argument('--experimental-control-r60', action='store_true')
    a = p.parse_args(argv)
    if a.experimental_filters_r58 and (a.experimental_reserve_r57 or not a.experimental_marks_r55):
        p.error('R58 requires marks55 without R57')
    if a.experimental_pools_r59 and not a.experimental_filters_r58:
        p.error('R59 requires filters58')
    if a.experimental_control_r60 and not a.experimental_pools_r59:
        p.error('R60 requires pools59')
    if a.experimental_stats_r61 and not a.experimental_control_r60:
        p.error('R61 requires control60')
    if a.experimental_aura_r62 and (not a.experimental_control_r60 or a.experimental_stats_r61):
        p.error('R62 requires control60 without R61')
    if a.experimental_layout_r63 and (not a.experimental_control_r60 or a.experimental_stats_r61 or a.experimental_aura_r62):
        p.error('R63 requires control60 without R61/R62')
    if a.experimental_iter_r64 and (not a.experimental_control_r60 or a.experimental_stats_r61 or a.experimental_aura_r62 or a.experimental_layout_r63):
        p.error('R64 requires control60 without R61/R62/R63')
    if a.experimental_keys_r66 and (not a.experimental_control_r60 or a.experimental_stats_r61 or
                                   a.experimental_aura_r62 or a.experimental_layout_r63 or a.experimental_iter_r64):
        p.error('R66 requires control60 without R61/R62/R63/R64')
    if a.experimental_reserve_r57 and not a.experimental_marks_r55:
        p.error('R57 requires scoped R55 marks')
    if a.experimental_marks_r55 and not a.experimental_fast_observation:
        p.error('R55 requires a custom fast observation group')
    if a.experimental_borrow_r46 and not a.experimental_fast_observation:
        p.error('borrowed checkpoints require --experimental-fast-observation')
    root = a.local_root.resolve()
    a.game = (a.game or root / 'all-raid-runtime-01').resolve()
    a.helpers = (a.helpers or root / 'geburah-effect-compaction-01/offline-release/runtime').resolve()
    a.fixture = (a.fixture or root / 'geburah-tm-fixture-01.json').resolve()
    a.data_dir = (a.data_dir or root / 'geburah-tm-data-02').resolve()
    a.shiro_pack = (a.shiro_pack or root / 'native-shiro-portable-raw-input-02').resolve()
    a.output = a.output.resolve()
    a.overrides = {k: v.resolve() for k, v in vars(a).items()
                   if k.startswith('experimental_') and isinstance(v, Path)}
    custom = bool(a.overrides) or a.experimental_fast_observation
    a.candidate = a.candidate or ('both' if custom else 'host')
    if custom != (a.candidate != 'host'):
        p.error('experimental overrides require a custom candidate and vice versa')
    if a.experimental_support_effect_snapshot and not a.experimental_effect_compaction:
        p.error('--experimental-support-effect-snapshot requires --experimental-effect-compaction')
    if len(a.seeds) != len(set(a.seeds)) or not 0 <= a.cpu < 64:
        p.error('use unique seeds and a CPU index from 0 to 63')
    return a


def profiles(a):
    result = {'native': {}}
    if a.candidate in ('host', 'both'):
        result['host'] = options('host', a.helpers)
    if a.candidate in ('custom', 'both'):
        # Resolve overrides before checking paths. A replaced stock DLL need
        # not exist when running just the custom candidate.
        custom = dict(experimental_coroutine_closures=True, experimental_indexed_uses=True,
                      experimental_observation_metadata=True)
        for name in HOST:
            custom['experimental_' + name.replace('-', '_')] = a.helpers / ('ba-' + name + '.dll')
        custom.update(a.overrides)
        if a.experimental_support_effect_snapshot:
            custom['experimental_support_effect_snapshot'] = True
        if a.experimental_fast_observation:
            custom['experimental_fast_observation'] = True
        if getattr(a, 'experimental_borrow_r46', False):
            custom['experimental_borrow_r46'] = True
        if getattr(a, 'experimental_marks_r55', False):
            custom['experimental_marks_r55'] = True
        if getattr(a, 'experimental_control_r60', False):
            custom['experimental_control_r60'] = True
        result['custom'] = custom
    return result


def reuse_native(root, case, cpu, pinned):
    prior = read(root / 'matrix.json')
    require(prior['cpu'] == cpu, 'native suite used a different CPU')
    previous = next((x for x in prior['cases'] if x['seed'] == case['seed']), None)
    require(previous and 'native' in previous['commands'], 'missing fresh native run in previous suite')
    for key in ('stage', 'frames', 'casts', 'stride', 'fixture_sha256', 'plan_sha256'):
        require(previous[key] == case[key], f'previous native {key} mismatch')
    for name in ('GameAssembly.dll', 'baselib.dll', 'ba-loop.dll', 'global-metadata.dat'):
        old = [sha for path, sha in prior['pinned'].items() if Path(path).name == name]
        new = [sha for path, sha in pinned.items() if Path(path).name == name]
        require(old == new, f'previous native {name} mismatch')
    directory = root / str(case['seed'])
    evidence = read(directory / 'host.equivalence.json')
    require(evidence['matched'] and len(evidence['cases']) == 1, 'previous native/host pair did not pass')
    recorded = evidence['cases'][0]['baseline']
    for name in ('process.json', 'manifest.json', 'configuration.json', 'report.json',
                 'stdout.jsonl', 'inputs.jsonl', 'checkpoints.jsonl.gz'):
        require(digest(directory / 'native' / name) == recorded['raw_sha256'][name],
                f'previous native {name} changed')
    return validate_run(directory / 'native', 'native', previous, prior)


def build(a):
    groups = profiles(a)
    runtime = [a.game / name for name in ('GameAssembly.dll', 'baselib.dll', 'ba-loop.dll')]
    metadata = list(a.game.rglob('global-metadata.dat'))
    require(len(metadata) == 1, 'expected exactly one global-metadata.dat')
    pinned = {str(p): digest(p) for p in (*runtime, *metadata, RUNNER, VERIFY, HERE / 'update_profiles.py')}
    flags, dlls = {}, {}
    for group, settings in groups.items():
        flags[group], dlls[group] = [], {}
        for key, value in settings.items():
            flags[group].append('--' + key.replace('_', '-'))
            if isinstance(value, Path):
                path = value.resolve()
                if key=='experimental_layout_r63':
                    from update_r40 import layout_library
                    require(path.suffix.lower()=='.plan' and path==layout_library(path),'expected R63 plan')
                else:
                    require(path.suffix.lower() == '.dll', f'expected DLL: {path}')
                flags[group].append(str(path))
                dlls[group][str(path)] = digest(path)
    cases = []
    for seed in a.seeds:
        stage, frames, casts, stride, filename = SCENARIOS[seed]
        if stage == '24':
            fixture, data = a.shiro_pack / 'scenario/fixture.json', a.shiro_pack / 'data'
            plan = a.shiro_pack / filename
        else:
            fixture, data, plan = a.fixture, a.data_dir, HERE / 'examples' / filename
        require(any(data.glob('*.json')), f'empty data directory: {data}')
        axis = read(plan)
        require(str(axis['stageId']) == stage and len(axis['steps']) == casts and
                all('nativeInput' in step for step in axis['steps']), f'wrong recorded plan: {plan}')
        directory = a.output / str(seed)
        native = (a.native_suite.resolve() / str(seed) if a.native_suite else directory) / 'native'
        case = dict(seed=seed, stage=stage, frames=frames, casts=casts, stride=stride, defer_native_gc=stride > 1,
                    fixture_sha256=digest(fixture), plan_sha256=digest(plan), commands={}, comparisons={})
        if a.native_suite:
            case['reused_native'] = reuse_native(a.native_suite.resolve(), case, a.cpu, pinned)
        for group in groups:
            if a.native_suite and group == 'native':
                continue
            case['commands'][group] = [
                sys.executable, '-B', str(RUNNER), '--game', str(a.game), '--data-dir', str(data),
                '--fixture', str(fixture), '--plan', str(plan), '--seed', str(seed),
                '--engine', 'native-direct', '--ground-visual-directions', '--compress-checkpoints',
                '--release-observation-roots', '--release-battle-roots',
                *(['--defer-native-gc'] if case['defer_native_gc'] else []),
                '--checkpoint-frames', str(stride), '--timeout-seconds', '1200',
                '--output', str(directory / group), *BENCH['RICH'], *flags[group]]
            if group == 'native':
                continue
            case['comparisons'][group] = [
                sys.executable, '-B', str(VERIFY), '--pair', str(native), str(directory / group),
                '--require-seeds', str(seed), '--frames', str(frames), '--casts', str(casts),
                '--require-indexed', *(['--require-full'] if stride == 1 else []),
                '--output', str(directory / (group + '.equivalence.json'))]
        cases.append(case)
    return dict(cpu=a.cpu, pinned=pinned, helpers=dlls, cases=cases)


def validate_run(directory, group, case, matrix):
    report = read(directory / 'report.json')
    config = read(directory / 'configuration.json')
    manifest = {str(Path(x['path']).resolve()): x['sha256'] for x in read(directory / 'manifest.json')}
    for path, sha in {**matrix['pinned'], **matrix['helpers'][group]}.items():
        require(manifest.get(path) == sha, f'worker manifest differs from preflight for {path}')
    require(report['worker_affinity_mask'] == 1 << matrix['cpu'], 'unexpected worker affinity')
    require((directory / 'native-gc.json').is_file() == ('--defer-native-gc' in case['commands'][group]),
            'unexpected GC mode')
    require(report['loop'] == 'native-direct' and not report['reused_data'], 'unexpected loop or reused data')
    require((report['update_optimization'] is None) == (group == 'native'), 'unexpected optimization state')
    fast = report['observation_metadata'].get('fast', False)
    require(fast == ('--experimental-fast-observation' in case['commands'][group]),
            'worker fast observation switch mismatch')
    require(report['observation_metadata']['enabled'] == report['skill_polling']['enabled'] == (group != 'native'),
            'unexpected worker metadata cache or indexed polling')
    require(config['checkpoint_frames'] == case['stride'] and
            all(config['observations'][k] for k in ('buffs', 'internals', 'support', 'queues', 'boss_state')),
            'missing rich checkpoints')
    require(str(config['initial']['StageId']) == case['stage'] and
            config['initial']['RandomSeed'] == case['seed'], 'wrong stage or seed')
    return dict(worker_affinity_mask=report['worker_affinity_mask'], polling=report['skill_polling'],
                fast_observation=report['observation_metadata'].get('fast'),
                metadata=report['observation_metadata'], boss_final=report['final']['boss'])


def invoke(command, log):
    with log.open('xb') as stream:
        subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)


def export_evidence(output):
    """Publish only selected counts, switches and digests. Keep local paths in the raw records."""
    matrix = read(output / 'matrix.json')
    summary = read(output / 'summary.json')
    evidence = dict(matched=summary['matched'], cpu=matrix['cpu'], helpers={}, comparisons=[],
                    failures=[dict(seed=x['seed'], group=x['group']) for x in summary['errors']])
    for case in matrix['cases']:
        for group, command in case['commands'].items():
            digests = matrix['helpers'][group]
            evidence['helpers'][group] = {command[i - 1]: digests[v] for i, v in enumerate(command) if v in digests}
    for result in summary['results']:
        audit = read(Path(result['evidence']))
        require(audit['matched'] and len(audit['cases']) == 1, 'invalid comparison evidence')
        row = audit['cases'][0]
        record = dict(candidate_group=result['group'], scope=row['scope'], matched_pairs=row['matched_pairs'])
        for key in ('stage', 'seed', 'frames', 'casts', 'raw_native', 'controls', 'stride', 'observations',
                    'fixture_sha256', 'plan_file_sha256', 'runtime_tables_sha256', 'inputs_sha256', 'boss_final'):
            record[key] = row['candidate'][key]
        for side in ('baseline', 'candidate'):
            source = row[side]
            manifest = read(Path(source['path']) / 'manifest.json')
            record[side] = dict(trace_sha256=source['decompressed_sha256'],
                                raw_sha256=source['raw_sha256'], polling=source['skill_polling'],
                                observation_metadata=source['observation_metadata'],
                                runner_sha256=next(x['sha256'] for x in manifest
                                                   if Path(x['path']).name == 'run-battle.py'))
        evidence['comparisons'].append(record)
    write(output / 'evidence.json', evidence)


def run(a):
    matrix = build(a)
    a.output.mkdir(parents=True, exist_ok=False)
    write(a.output / 'matrix.json', matrix)
    if a.dry_run:
        print(f"Preflight only: {len(matrix['cases'])} cases, no battles run. {a.output / 'matrix.json'}")
        return 0
    BENCH['pin'](a.cpu)
    summary = dict(matched=False, results=[], errors=[])
    for case in matrix['cases']:
        seed = case['seed']
        directory = a.output / str(seed)
        directory.mkdir()
        done = {'native': case['reused_native']} if 'reused_native' in case else {}
        for group, command in case['commands'].items():
            print(f'{seed} {group}', flush=True)
            try:
                invoke(command, directory / (group + '.log'))
                done[group] = validate_run(directory / group, group, case, matrix)
                if group == 'native':
                    continue
                verify = case['comparisons'][group]
                invoke(verify, directory / (group + '.verify.log'))
                result = read(Path(verify[-1]))
                row = result['cases'][0]
                require(result['matched'] and row['candidate']['fixture_sha256'] == case['fixture_sha256']
                        and row['candidate']['plan_file_sha256'] == case['plan_sha256'], 'trace or input changed')
                summary['results'].append(dict(seed=seed, group=group, stage=case['stage'],
                                               scope=row['scope'], states=row['matched_pairs'],
                                               trace_sha256=row['candidate']['decompressed_sha256'],
                                               evidence=verify[-1], native=done['native'], candidate=done[group]))
                print(f"{seed} {group}: {row['matched_pairs']} {row['scope']} states matched", flush=True)
            except (subprocess.CalledProcessError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                summary['errors'].append(dict(seed=seed, group=group, error=str(exc)))
                print(f'{seed} {group} failed: {exc}', flush=True)
                if group == 'native':
                    break
            finally:
                write(a.output / 'summary.json', summary)
    expected = sum(len(case['comparisons']) for case in matrix['cases'])
    summary['matched'] = not summary['errors'] and len(summary['results']) == expected
    write(a.output / 'summary.json', summary)
    export_evidence(a.output)
    return 0 if summary['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(run(parse()))
