"""Run isolated, affinity-pinned standalone Update comparisons on Windows.

Times cover a fresh battle after Begin, including input, state observations,
logging, root release and post-battle GC. They do not include loading the
runtime or preparing a new initial setting. See UPDATE-BENCHMARK.md.
"""
import argparse
import ctypes as C
import gzip
import hashlib
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import time

from update_r40 import GROUPS, R40, series_flags

HERE = Path(__file__).resolve().parent
RICH = ('--internals', '--buffs', '--support', '--queues', '--boss-state')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def pin(cpu):
    kernel = C.WinDLL('kernel32', use_last_error=True)
    set_mask = kernel.SetProcessAffinityMask
    set_mask.argtypes, set_mask.restype = [C.c_void_p, C.c_size_t], C.c_int
    require(0 <= cpu < 8 * C.sizeof(C.c_size_t), 'Bad CPU index')
    # Inherited by the launcher and its worker. Never change another process.
    if not set_mask(C.c_void_p(-1), 1 << cpu):
        raise C.WinError(C.get_last_error())


def sample(path, args, index):
    r = read(path / 'report.json')
    c = read(path / 'configuration.json')
    gc = read(path / 'native-gc.json')
    require(r['completed'] and r['battle_executed'] and r['loop'] == 'native-direct'
            and not r['original_exe_loaded'] and not r['unity_player_loaded']
            and not r['timing_is_diagnostic'], 'Invalid worker or timing mode')
    require(r['worker_affinity_mask'] == 1 << args.cpu, 'Worker affinity mismatch')
    require(r['reused_data'] == (index > 0), 'Cold/warm classification mismatch')
    require(c['initial']['RandomSeed'] == args.seed and c['checkpoint_frames'] == args.checkpoint,
            'Seed or interval mismatch')
    require(r['updates'] == args.frames and r['accepted_steps'] == r['planned_steps']
            and r['accepted_steps'] == r['submitted_steps'], 'Incomplete battle')
    if args.casts is not None:
        require(r['accepted_steps'] == args.casts, 'Wrong number of EX casts')
    with gzip.open(path / 'checkpoints.jsonl.gz', 'rb') as log:
        states = hashlib.sha256()
        count = 0
        for line in log:
            frame = json.loads(line)['battle']['CurrentFrame']
            require(frame == min(count * args.checkpoint, args.frames), 'Missing checkpoint')
            states.update(line)
            count += 1
    require(count == 1 + (args.frames + args.checkpoint - 1) // args.checkpoint, 'Wrong checkpoint count')
    inputs = path / 'inputs.jsonl'
    require(inputs.exists() or not r['accepted_steps'], 'Missing inputs')
    timing = r['timings_ms']
    return dict(warm=index > 0, updates=r['updates'], accepted=r['accepted_steps'],
                frames_logged=count, checkpoints_sha256=states.hexdigest(),
                inputs_sha256=digest(inputs.read_bytes() if inputs.exists() else b''),
                casts_sha256=digest(json.dumps(r['casts'], sort_keys=True).encode()),
                report_sha256=digest((path / 'report.json').read_bytes()),
                worker_mask=r['worker_affinity_mask'], standalone=True,
                host_compute_ms=timing['compute_with_host_calls'],
                observed_ms=timing['battle_with_observation'], gc_ms=gc['maintenance_ms'],
                total_ms=timing['battle_with_observation'] + gc['maintenance_ms'],
                peak_private_bytes=gc['sampled_peak_private_bytes'],
                polling=r['skill_polling'], metadata=r['observation_metadata'],
                entity_batch=r.get('entity_batch'), released_roots=r['native_roots']['released_observations'],
                borrow=r.get('borrowed_checkpoint'), hash_r47=r.get('hash_r47'), query_r51=r.get('query_r51'),
                templates_r52=r.get('templates_r52'), steps_r54=r.get('steps_r54'),
                marks_r55=r.get('marks_r55'), reserve_r57=r.get('reserve_r57'),
                filters_r58=r.get('filters_r58'), pools_r59=r.get('pools_r59'),
                **({'stats_r61':r['stats_r61']} if r.get('stats_r61') else {}),
                **({'aura_r62':r['aura_r62']} if r.get('aura_r62') else {}),
                **({'iter_r64':r['iter_r64']} if r.get('iter_r64') else {}),
                **({'keys_r66':r['keys_r66']} if r.get('keys_r66') else {}),
                **({'layout_r63':r['layout_r63']} if r.get('layout_r63') else {}),
                **({'control_r60':r['control_r60']} if r.get('control_r60') else {}))


def run(args):
    pin(args.cpu)
    args.output.mkdir(parents=True, exist_ok=False)
    jobs, reference, warm = [], None, {}
    result = dict(cpu_index=args.cpu, processor=platform.processor(), python=platform.python_version(),
                  seed=args.seed, checkpoint=args.checkpoint, rich=args.rich, repeat=args.repeat,
                  fixture_sha256=digest(args.fixture.read_bytes()), plan_sha256=digest(args.plan.read_bytes()),
                  order=args.order, jobs=jobs)
    for index, group in enumerate(args.order):
        path = args.output / f'{index+1:02}-{group}'
        flags = series_flags(group, args)
        command = [sys.executable, '-B', str(HERE / 'run-battle.py'),
                   '--game', str(args.game), '--data-dir', str(args.data_dir),
                   '--fixture', str(args.fixture), '--plan', str(args.plan), '--seed', str(args.seed),
                   '--engine', 'native-direct', '--ground-visual-directions', '--compress-checkpoints',
                   '--release-observation-roots', '--release-battle-roots', '--defer-native-gc',
                   '--repeat', str(args.repeat), '--checkpoint-frames', str(args.checkpoint),
                   '--timeout-seconds', '1200', '--output', str(path), *flags]
        if args.rich:
            command.extend(RICH)
        save(path.with_suffix('.command.json'), command)
        start = time.perf_counter()
        subprocess.run(command, check=True)
        elapsed = time.perf_counter() - start
        manifest = read(path / 'manifest.json')
        files = sorted((Path(f['path']).name, f['sha256']) for f in manifest)
        libraries = {name: sha for name, sha in files if name.endswith(('.dll', '.dat')) or
                     (group=='layout63' and name==args.layout_r63.name)}
        if group == 'dirty45':
            lib = args.dirty_r45.resolve()
            expected = digest(lib.read_bytes())
            require(libraries.get(lib.name) == expected, 'Dirty-mark library mismatch')
            for i in range(args.repeat):
                worker = path if args.repeat == 1 else path / f'run-{i+1:03}'
                mark = read(worker / 'report.json')['dirty_r45']
                require(mark['batches'] > 0 and mark['sha256'] == expected and mark['deferred'],
                        'Missing dirty-mark optimization or incorrect collector mode')
        if group == 'stream44':
            lib = args.entity_r44.resolve()
            require(libraries.get(lib.name) == digest(lib.read_bytes()), 'Live schedule library mismatch')
        if group in R40 or group in ('host', 'stream44', 'dirty45', 'borrow46', 'hash47', 'combined48', 'reader49', 'query51', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66', 'r41', 'history', 'enums'):
            path_used = Path(flags[flags.index('--experimental-passive-scan') + 1])
            require(libraries.get(path_used.name) == digest(path_used.read_bytes()), 'Passive library mismatch')
        rows = [sample(path if args.repeat == 1 else path / f'run-{i+1:03}', args, i)
                for i in range(args.repeat)]
        for row in rows:
            require(row['metadata'].get('fast', False) == (group in ('observe', 'both', 'stream44', 'dirty45', 'borrow46', 'hash47', 'combined48', 'reader49', 'query51', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66', 'r41', 'history', 'enums')),
                    'Fast observation mismatch')
            memo = row.get('hash_r47')
            require(bool(memo) == (group in ('hash47', 'combined48')), 'Wrong hash path')
            if memo:
                lib = args.hash_r47.resolve()
                require(memo['sha256'] == libraries[lib.name] == digest(lib.read_bytes())
                        and not memo['shadow'] and not memo['mismatches'] and not memo['checked']
                        and memo['text_hits'] + memo['bytes_hits'] > 0, 'Inactive R47 hash path')
            borrow = row.get('borrow')
            require(bool(borrow) == (group in ('borrow46', 'combined48', 'reader49', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66')), 'Wrong checkpoint scope')
            if group in ('marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66'):
                from native_marks_r55 import check_report
                check_report(row.get('marks_r55'), True)
            else:
                require(row.get('marks_r55') is None, 'Unexpected R55 mark operation')
            if group == 'reserve57':
                lib = args.reserve_r57.resolve(strict=True)
                require(libraries[lib.name] == digest(lib.read_bytes()) and
                        row['reserve_r57'] == dict(sha256=libraries[lib.name], diagnostic=False,
                                                   windows=row['marks_r55']['batches']),
                        'R57 inactive or diagnostic')
            else:
                require(row.get('reserve_r57') is None,'Unexpected R57 reservation')
            if group == 'stats61':
                lib = args.stats_r61.resolve(strict=True)
                require(row.get('stats_r61') == dict(sha256=libraries[lib.name], diagnostic=False)
                        and libraries[lib.name] == digest(lib.read_bytes()), 'Wrong R61 stat helper')
            else:
                require(row.get('stats_r61') is None, 'Unexpected R61 helper')
            if group == 'aura62':
                lib = args.aura_r62.resolve(strict=True)
                require(row.get('aura_r62') == dict(sha256=libraries[lib.name], diagnostic=False)
                        and libraries[lib.name] == digest(lib.read_bytes()), 'Wrong R62 aura helper')
            else:
                require(row.get('aura_r62') is None, 'Unexpected R62 helper')
            if group == 'iter64':
                lib = args.iter_r64.resolve(strict=True)
                require(row.get('iter_r64') == dict(sha256=libraries[lib.name], diagnostic=False)
                        and libraries[lib.name] == digest(lib.read_bytes()), 'Wrong R64 iter helper')
            else:
                require(row.get('iter_r64') is None, 'Unexpected R64 helper')
            if group == 'keys66':
                lib = args.keys_r66.resolve(strict=True)
                require(row.get('keys_r66') == dict(sha256=libraries[lib.name], diagnostic=False)
                        and libraries[lib.name] == digest(lib.read_bytes()), 'Wrong R66 key scan helper')
            else:
                require(row.get('keys_r66') is None, 'Unexpected R66 helper')
            if group == 'layout63':
                lib = args.layout_r63.resolve(strict=True)
                require(row.get('layout_r63') == dict(sha256=libraries[lib.name], diagnostic=False)
                        and libraries[lib.name] == digest(lib.read_bytes()), 'Wrong R63 layout helper')
            else:
                require(row.get('layout_r63') is None, 'Unexpected R63 helper')
            if group in ('control60','stats61','aura62','layout63','iter64','keys66'):
                from control_reads_r60 import check_report as check_control
                check_control(row.get('control_r60'),borrow,row['marks_r55']['batches'])
            else:
                require(row.get('control_r60') is None,'Unexpected R60 control reader')
            if group in ('pools59','control60','stats61','aura62','layout63','iter64','keys66'):
                lib = args.pools_r59.resolve(strict=True)
                require(libraries[lib.name] == digest(lib.read_bytes()) and
                        row['pools_r59'] == dict(sha256=libraries[lib.name], diagnostic=False,
                                                 windows=row['marks_r55']['batches']),
                        'R59 inactive or diagnostic')
            else:
                require(row.get('pools_r59') is None,'Unexpected R59 allocation pools')
            if group in ('filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66'):
                lib = args.filters_r58.resolve(strict=True)
                require(libraries[lib.name] == digest(lib.read_bytes()) and
                        row['filters_r58'] == dict(sha256=libraries[lib.name], diagnostic=False),
                        'R58 inactive or diagnostic')
            else:
                require(row.get('filters_r58') is None,'Unexpected R58 candidate predicates')
            steps = row.get('steps_r54')
            require(bool(steps)==(group in ('steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66')), 'Wrong coroutine iteration mode')
            if steps:
                lib = args.steps_r54.resolve(strict=True)
                require(not steps['diagnostic'] and steps['sha256']==libraries[lib.name]==digest(lib.read_bytes()),
                        'R54 coroutine iteration library mismatch')
            templates = row.get('templates_r52')
            require(bool(templates) == (group == 'templates52'), 'Wrong template query mode')
            if templates:
                lib = args.templates_r52.resolve(strict=True)
                require(not templates['shadow'] and templates['sha256'] == libraries[lib.name] ==
                        digest(lib.read_bytes()), 'R52 library mismatch')
            query = row.get('query_r51')
            require(bool(query) == (group in ('query51', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66')), 'Wrong live query mode')
            if query:
                lib = args.query_r51.resolve(strict=True)
                require(not query['shadow'] and query['sha256'] == libraries[lib.name] ==
                        digest(lib.read_bytes()), 'R51 library mismatch')
            compiled = (borrow or {}).get('compiled')
            require(bool(compiled) == (group in ('reader49', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66')), 'Wrong compiled checkpoint mode')
            if compiled:
                lib = args.reader_r49.resolve(strict=True)
                require(compiled['reads'] > 0 and compiled['sha256'] == libraries[lib.name] ==
                        digest(lib.read_bytes()), 'Inactive R49 checkpoint reader')
            if borrow:
                require(borrow['borrowed'] > 0 and borrow['deferred'] and
                        borrow['checkpoints'] == row['frames_logged'], 'Missing borrowed checkpoints')
            history = row['metadata'].get('history')
            enums = row['metadata'].get('enums')
            require(bool(enums) == (group == 'enums'), 'Enum label mode mismatch')
            if enums:
                require(not enums['shadow'] and not enums['checked'] and enums['hits'] > 0,
                        'Enum reader was not active or is in shadow mode')
            require(bool(history) == (group in ('history', 'enums')), 'History mode mismatch')
            if group in ('history', 'enums'):
                require(not row['metadata']['history_shadow'] and history['checked'] == 0,
                        'Unexpected shadow profile in timing')
                if row['accepted'] > 1:
                    require(history['fast'] > 0, 'History reader did not run')
            actual = tuple(row[key] for key in ('checkpoints_sha256', 'inputs_sha256', 'casts_sha256'))
            if reference is None:
                reference = actual
            require(actual == reference, f'{path} changed state, inputs or casts')
            if row['warm']:
                warm.setdefault(group, []).append(row['total_ms'])
        jobs.append(dict(group=group, process_seconds=elapsed, libraries=libraries,
                         options=[Path(f).name if f.endswith(('.dll', '.plan')) else f for f in flags],
                         files_sha256=digest(json.dumps(files).encode()), rows=rows))
        result['warm_ms'] = {name: dict(n=len(times), median=statistics.median(times),
                                       minimum=min(times), maximum=max(times)) for name, times in warm.items()}
        save(args.output / 'series.json', result)
        print(path.name, [round(r['total_ms'], 3) for r in rows], flush=True)
    print(json.dumps(result['warm_ms'], indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('game', 'data-dir', 'fixture', 'helpers', 'output'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--entity-batch', type=Path)
    p.add_argument('--passive-r40', type=Path)
    p.add_argument('--entity-r44', type=Path, help='R44 streaming entity traversal with fresh schedule reads')
    p.add_argument('--passive-r41', type=Path, help='Non-diagnostic R41 candidate for comparisons with both')
    p.add_argument('--plan', type=Path, default=HERE / 'examples/geburah-torment-best-axis.json')
    p.add_argument('--dirty-r45', type=Path, help='R45 collector mark optimization')
    p.add_argument('--hash-r47', type=Path, help='R47 round-local content hash helper')
    p.add_argument('--reader-r49', type=Path, help='R49 CPython checkpoint extension')
    p.add_argument('--query-r51', type=Path, help='R51 live query library')
    p.add_argument('--templates-r52', type=Path, help='R52 direct template queries')
    p.add_argument('--steps-r54', type=Path, help='R54 live coroutine iteration on joint51')
    p.add_argument('--reserve-r57',type=Path,help='R57 small block reservations on marks55')
    p.add_argument('--filters-r58',type=Path,help='R58 candidate predicates on marks55')
    p.add_argument('--pools-r59',type=Path,help='R59 batch-local free lists on filters58')
    p.add_argument('--stats-r61',type=Path,help='Live StatType dictionary on control60')
    p.add_argument('--aura-r62',type=Path,help='Duplicate-only aura elimination on control60')
    p.add_argument('--iter-r64',type=Path,help='Reference-list reads on control60')
    p.add_argument('--keys-r66',type=Path,help='Effect-key scans on control60')
    p.add_argument('--layout-r63',type=Path,help='Bulk constant table setup on control60')
    p.add_argument('--seed', type=int, default=371)
    p.add_argument('--frames', type=int, default=7200)
    p.add_argument('--casts', type=int)
    p.add_argument('--cpu', type=int, required=True)
    p.add_argument('--repeat', type=int, default=4)
    p.add_argument('--checkpoint', type=int, default=600)
    p.add_argument('--rich', action='store_true')
    p.add_argument('--order', nargs='+', choices=(*GROUPS, 'stream44', 'dirty45', 'borrow46', 'hash47', 'combined48', 'reader49', 'query51', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66', 'r41', 'history', 'enums'), default=['legacy', 'host', 'host', 'legacy'])
    run(p.parse_args())
