r"""Compare the R41 passive helper and fast observations with pinned R40 native traces.

  python -B tools/native-host/replay-equivalence-r41.py --local-root ../ba-total-assault/.local

Defaults to logical CPU 6 and a new r41-eq directory beneath --local-root.
Use --output for a different destination. --audit-only rechecks the raw runs in
that directory without calling the battle engine. --dry-run validates inputs only.
No historical logs, runtime libraries, fixtures, plans or scores are rewritten.

On a second authorized Windows host, preserve the original bytes of the plans,
R40 native traces and inputs under a relocated local root. It must contain
all-raid-runtime-01, geburah-tm-fixture-01.json, geburah-tm-data-02,
native-shiro-portable-raw-input-02, geburah-effect-compaction-01/offline-release/runtime,
r40-eq/full-02/371/native and r40-eq/baseline-01/{609,932,314159}/native.
From tools/native-host, with Zig 0.15.2 on PATH and a writable build directory:

  $dll = 'D:/build/passive41.dll'
  zig cc -O3 -Wall -Wextra -Werror -target x86_64-windows-gnu -shared native-passive-r41.c -o $dll
  if ($LASTEXITCODE -ne 0) { throw 'R41 build failed' }
  $sha = (Get-FileHash -Algorithm SHA256 -LiteralPath $dll).Hash
  python -B replay-equivalence-r41.py --local-root D:/local --passive $dll --expected-sha256 $sha --output D:/build/eq

The override pins only that locally built DLL. The resulting evidence records
its actual digest. Other helper, native reference and data checks remain active.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
R40 = runpy.run_path(str(HERE / 'run-suite-r40.py'))
read, write, digest = R40['read'], R40['write'], R40['digest']
require, invoke = R40['require'], R40['invoke']
INDEX = HERE / 'evidence' / 'r40-equivalence.json'
EXPECTED_DLL = '12a3c43350f025f39e16b951cbf79c236d72815993ee8741717ac84fb248d324'
RAW = {'process.json', 'configuration.json', 'report.json', 'manifest.json',
       'inputs.jsonl', 'stdout.jsonl', 'checkpoints.jsonl.gz'}


def prepare(args):
    root = args.local_root.resolve()
    library = (args.passive or root / 'r41-hotpath/passive41.dll').resolve()
    require(digest(library) == args.expected_sha256, 'wrong R41 passive library')
    image = library.read_bytes()
    require(b'ba_passive_scan' in image and b'ba_reference_passive_scan' in image
            and b'ba_passive_r41_counts' not in image and b'ba_passive_r40_counts' not in image,
            'expected a non-diagnostic passive helper')
    extra = []
    if args.dirty_r45:
        lib = args.dirty_r45.resolve(strict=True)
        require(digest(lib) == args.dirty_sha256 and b'ba_dirty_mark_r45' in lib.read_bytes(),
                'wrong R45 dirty library')
        extra.extend(['--experimental-dirty-r45', str(lib)])
    if args.entity_r44:
        traversal = args.entity_r44.resolve(strict=True)
        require(digest(traversal) == args.entity_sha256, 'wrong R44 entity library')
        data = traversal.read_bytes()
        require(b'ba_live_schedule_revision' in data and b'ba_read_phase_ticks' not in data,
                'expected non-diagnostic R44 live schedule')
        extra.extend(['--experimental-entity-traversal', str(traversal)])
    if args.hash_r47:
        lib = args.hash_r47.resolve(strict=True)
        require(digest(lib) == args.hash_sha256 and b'ba_hash_text47' in lib.read_bytes(),
                'wrong R47 hash library')
        extra.extend(['--experimental-hash-r47', str(lib)])
    if args.borrow_r46:
        extra.append('--experimental-borrow-r46')
    if args.reader_r49:
        lib = args.reader_r49.resolve(strict=True)
        require(digest(lib) == args.reader_sha256 and b'PyInit_checkpoint49' in lib.read_bytes(),
                'wrong R49 checkpoint reader')
        extra.extend(['--experimental-reader-r49', str(lib)])
    if args.query_r51:
        lib = args.query_r51.resolve(strict=True)
        require(digest(lib) == args.query_sha256 and b'ba_bind_query51' in lib.read_bytes()
                and b'ba_query_shadow51' not in lib.read_bytes(), 'wrong R51 query helper')
        extra.extend(['--experimental-status-query', str(lib)])
    if args.templates_r52:
        from update_r40 import template_library
        lib = template_library(args.templates_r52)
        require(digest(lib) == args.templates_sha256, 'wrong R52 template helper')
        extra.extend(['--experimental-templates-r52', str(lib)])
    if args.steps_r54:
        from update_r40 import steps_library
        lib = steps_library(args.steps_r54)
        require(digest(lib) == args.steps_sha256, 'wrong R54 coroutine helper')
        extra.extend(['--experimental-steps-r54', str(lib)])
    if args.marks_r55:
        extra.append('--experimental-marks-r55')
    if args.reserve_r57:
        from update_r40 import reserve_library
        lib=reserve_library(args.reserve_r57)
        require(digest(lib)==args.reserve_sha256,'wrong R57 reservation library')
        extra.extend(['--experimental-reserve-r57',str(lib)])
    if args.filters_r58:
        from update_r40 import filters_library
        lib=filters_library(args.filters_r58)
        require(digest(lib)==args.filters_sha256,'wrong R58 library')
        extra.extend(['--experimental-filters-r58',str(lib)])
    if args.pools_r59:
        from update_r40 import pools_library
        lib=pools_library(args.pools_r59)
        require(digest(lib)==args.pools_sha256,'wrong R59 library')
        extra.extend(['--experimental-pools-r59',str(lib)])
    if args.control_r60:
        extra.append('--experimental-control-r60')
    if args.stats_r61:
        from update_r40 import stats_library
        lib=stats_library(args.stats_r61)
        require(digest(lib)==args.stats_sha256,'wrong R61 library')
        extra.extend(['--experimental-stats-r61',str(lib)])
    if args.aura_r62:
        from update_r40 import aura_library
        lib=aura_library(args.aura_r62)
        require(digest(lib)==args.aura_sha256,'wrong R62 library')
        extra.extend(['--experimental-aura-r62',str(lib)])
    if args.iter_r64:
        from update_r40 import iter_library
        lib=iter_library(args.iter_r64)
        require(digest(lib)==args.iter_sha256,'wrong R64 library')
        extra.extend(['--experimental-iter-r64',str(lib)])
    if args.keys_r66:
        from update_r40 import keys_library
        lib=keys_library(args.keys_r66)
        require(digest(lib)==args.keys_sha256,'wrong R66 library')
        extra.extend(['--experimental-keys-r66',str(lib)])
    if args.layout_r63:
        from update_r40 import layout_library
        lib=layout_library(args.layout_r63)
        require(digest(lib)==args.layout_sha256,'wrong R63 library')
        extra.extend(['--experimental-layout-r63',str(lib)])
    config = R40['parse'](['--local-root', str(root), '--cpu', str(args.cpu), *extra,
                           '--output', str(args.output), '--candidate', 'custom',
                           '--experimental-passive-scan', str(library), '--experimental-fast-observation'])
    matrix = R40['build'](config)
    index = read(INDEX)
    require(index['matched'], 'incomplete reference index')
    refs = {x['seed']: x for x in index['comparisons'] if x['group'] == 'custom'}
    require(set(refs) == set(R40['SCENARIOS']), 'unexpected reference cases')
    expected = {**index['helper_sha256']['custom'], '--experimental-passive-scan': args.expected_sha256}
    if args.entity_r44:
        expected['--experimental-entity-traversal'] = args.entity_sha256
    if args.dirty_r45:
        expected['--experimental-dirty-r45'] = args.dirty_sha256
    if args.hash_r47:
        expected['--experimental-hash-r47'] = args.hash_sha256
    if args.reader_r49:
        expected['--experimental-reader-r49'] = args.reader_sha256
    if args.query_r51:
        expected['--experimental-status-query'] = args.query_sha256
    if args.templates_r52:
        expected['--experimental-templates-r52'] = args.templates_sha256
    if args.steps_r54:
        expected['--experimental-steps-r54'] = args.steps_sha256
    if args.reserve_r57:
        expected['--experimental-reserve-r57']=args.reserve_sha256
    if args.filters_r58:
        expected['--experimental-filters-r58']=args.filters_sha256
    if args.pools_r59:
        expected['--experimental-pools-r59']=args.pools_sha256
    if args.stats_r61:
        expected['--experimental-stats-r61']=args.stats_sha256
    if args.aura_r62:
        expected['--experimental-aura-r62']=args.aura_sha256
    if args.iter_r64:
        expected['--experimental-iter-r64']=args.iter_sha256
    if args.keys_r66:
        expected['--experimental-keys-r66']=args.keys_sha256
    if args.layout_r63:
        expected['--experimental-layout-r63']=args.layout_sha256
    for case in matrix['cases']:
        seed = case['seed']
        ref = refs[seed]
        # The successful 371 run used ordinary GC in full-02. The attempt in
        # baseline-01 hit the deferred GC limit and must never be substituted.
        directory = root / 'r40-eq' / ('full-02' if seed == 371 else 'baseline-01') / str(seed) / 'native'
        record = ref['baseline']
        require(set(record['raw_sha256']) == RAW, 'missing reference digest')
        for name, checksum in record['raw_sha256'].items():
            require(digest(directory / name) == checksum, f'{seed}: changed native {name}')
        native = read(directory / 'report.json')
        require(native['update_optimization'] is None and native['worker_affinity_mask'] == record['affinity_mask']
                and not native['skill_polling']['enabled'] and not native['observation_metadata']['enabled'],
                f'{seed}: unexpected native worker')
        prior = read(directory / 'manifest.json')
        for name in ('GameAssembly.dll', 'baselib.dll', 'ba-loop.dll', 'global-metadata.dat'):
            before = [x['sha256'] for x in prior if Path(x['path']).name == name]
            now = [sha for path, sha in matrix['pinned'].items() if Path(path).name == name]
            require(len(before) == 1 and now == before, f'{seed}: {name} changed')
        for key in ('stage', 'frames', 'casts', 'stride', 'fixture_sha256'):
            require(case[key] == ref[key], f'{seed}: {key} mismatch')
        require(case['plan_sha256'] == ref['plan_file_sha256']
                and case['defer_native_gc'] == record['deferred_gc'], f'{seed}: plan or GC mismatch')
        case['commands'].pop('native')
        verify = case['comparisons']['custom']
        verify[verify.index('--pair') + 1] = str(directory)
        flags = case['commands']['custom']
        helpers = matrix['helpers']['custom']
        actual = {flags[i - 1]: helpers[x] for i, x in enumerate(flags) if x in helpers}
        require(actual == expected, 'helper set differs from the requested replacements')
    return matrix, refs, expected


def check_case(out, matrix, case, ref, audit_only, expected_sha256, entity_sha256=None):
    directory = out / str(case['seed'])
    if not audit_only:
        directory.mkdir()
        invoke(case['commands']['custom'], directory / 'custom.log')
    R40['validate_run'](directory / 'custom', 'custom', case, matrix)
    verify = list(case['comparisons']['custom'])
    logs = Path(tempfile.mkdtemp(prefix='audit-', dir=directory)) if audit_only else directory
    verify[-1] = str(logs / 'custom.equivalence.json')
    invoke(verify, logs / 'verify.log')
    result = read(Path(verify[-1]))
    require(result['matched'] and len(result['cases']) == 1, 'trace mismatch')
    row = result['cases'][0]
    a, b = row['baseline'], row['candidate']
    require(row['matched_pairs'] == ref['states'] and row['scope'] == ref['coverage'], 'wrong coverage')
    require(a['raw_sha256'] == ref['baseline']['raw_sha256'], 'native logs changed during run')
    require(a['decompressed_sha256'] == b['decompressed_sha256'] == ref['decompressed_sha256'],
            'trace bytes changed')
    require(a['raw_sha256']['inputs.jsonl'] == b['raw_sha256']['inputs.jsonl']
            and a['raw_native'] == b['raw_native'] == case['casts'], 'input bytes changed')
    require(b['runtime_tables_sha256'] == ref['runtime_tables_sha256'], 'wrong runtime or tables')
    if entity_sha256:
        node = b['optimization']
        while node and node.get('helper_sha256') != entity_sha256:
            node = node.get('other_optimizations')
        require(node, 'R44 entity library is not active')
    optimization = b['optimization']
    while optimization and optimization['name'] != 'direct_native_passive_entry_scan':
        optimization = optimization.get('other_optimizations')
    require(optimization and optimization['helper_sha256'] == expected_sha256, 'wrong passive helper active')
    reports = [read(Path(side['path']) / 'report.json') for side in (a, b)]
    memo = reports[1].get('hash_r47')
    if '--experimental-hash-r47' in case['commands']['custom']:
        lib = case['commands']['custom'][case['commands']['custom'].index('--experimental-hash-r47') + 1]
        require(memo and memo['sha256'] == matrix['helpers']['custom'][lib] and not memo['shadow']
                and not memo['checked'] and not memo['mismatches']
                and memo['text_hits'] + memo['bytes_hits'] > 0, 'inactive hash service')
    else:
        require(not memo, 'unexpected R47 optimization')
    borrow = reports[1].get('borrowed_checkpoint')
    if '--experimental-borrow-r46' in case['commands']['custom']:
        require(borrow and borrow['checkpoints'] == ref['states'] and borrow['borrowed'] > 0
                and borrow['deferred'] == case['defer_native_gc'], 'borrowed checkpoint verification failed')
    else:
        require(not borrow, 'unexpected borrowed checkpoint reader')
    compiled = (borrow or {}).get('compiled')
    flags = case['commands']['custom']
    steps = reports[1].get('steps_r54')
    if '--experimental-steps-r54' in flags:
        path = flags[flags.index('--experimental-steps-r54')+1]
        require(steps==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False)
                and not reports[1].get('steps_trace_r54'), 'R54 coroutine helper inactive or diagnostic')
    else:
        require(not steps, 'unexpected coroutine step helper')
    templates = reports[1].get('templates_r52')
    if '--experimental-templates-r52' in flags:
        path = flags[flags.index('--experimental-templates-r52')+1]
        require(templates and not templates['shadow'] and
                templates['sha256']==matrix['helpers']['custom'][path], 'R52 template helper inactive')
    else:
        require(not templates, 'unexpected template query helper')
    query = reports[1].get('query_r51')
    status_lib = flags[flags.index('--experimental-status-query')+1]
    if b'ba_bind_query51' in Path(status_lib).read_bytes():
        require(query and not query['shadow'] and query['sha256']==matrix['helpers']['custom'][status_lib],
                'unverified R51 status query helper')
    else:
        require(not query, 'unexpected R51 status helper')
    if '--experimental-reader-r49' in flags:
        lib = Path(flags[flags.index('--experimental-reader-r49')+1])
        require(compiled and compiled['reads'] > 0 and compiled['sha256'] == digest(lib),
                'unverified R49 checkpoint reader')
    else:
        require(not compiled, 'unexpected R49 checkpoint reader')
    marks = reports[1].get('marks_r55')
    if '--experimental-marks-r55' in flags:
        from native_marks_r55 import check_report
        check_report(marks,case['defer_native_gc'])
    else:
        require(not marks, 'unexpected R55 marks')
    reserve = reports[1].get('reserve_r57')
    if '--experimental-reserve-r57' in flags:
        path=flags[flags.index('--experimental-reserve-r57')+1]
        require(reserve==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False,
                              windows=marks['batches']), 'R57 inactive or diagnostic')
    else:
        require(not reserve,'unexpected R57 reservation')
    filters=reports[1].get('filters_r58')
    if '--experimental-filters-r58' in flags:
        path=flags[flags.index('--experimental-filters-r58')+1]
        require(filters==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),
                'R58 inactive or diagnostic')
    else:
        require(not filters,'unexpected R58 candidate predicates')
    pools=reports[1].get('pools_r59')
    if '--experimental-pools-r59' in flags:
        path=flags[flags.index('--experimental-pools-r59')+1]
        require(pools==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False,
                            windows=marks['batches']), 'R59 inactive, wrong scope or diagnostic')
    else:
        require(not pools,'unexpected R59 pools')
    control=reports[1].get('control_r60')
    if '--experimental-control-r60' in flags:
        from control_reads_r60 import check_report as check_control
        check_control(control,borrow,marks['batches'])
    else:
        require(not control,'unexpected R60 controls')
    stats=reports[1].get('stats_r61')
    if '--experimental-stats-r61' in flags:
        path=flags[flags.index('--experimental-stats-r61')+1]
        require(stats==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),'wrong stat helper')
    else:
        require(not stats,'unexpected R61 helper')
    aura=reports[1].get('aura_r62')
    if '--experimental-aura-r62' in flags:
        path=flags[flags.index('--experimental-aura-r62')+1]
        require(aura==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),'wrong aura helper')
    else:
        require(not aura,'unexpected R62 helper')
    cursor=reports[1].get('iter_r64')
    if '--experimental-iter-r64' in flags:
        path=flags[flags.index('--experimental-iter-r64')+1]
        require(cursor==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),'wrong iter helper')
    else:
        require(not cursor,'unexpected R64 helper')
    scan66=reports[1].get('keys_r66')
    if '--experimental-keys-r66' in flags:
        path=flags[flags.index('--experimental-keys-r66')+1]
        require(scan66==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),'wrong key scan helper')
    else:
        require(not scan66,'unexpected R66 helper')
    layout=reports[1].get('layout_r63')
    if '--experimental-layout-r63' in flags:
        path=flags[flags.index('--experimental-layout-r63')+1]
        require(layout==dict(sha256=matrix['helpers']['custom'][path],diagnostic=False),'wrong layout helper')
    else:
        require(not layout,'unexpected R63 helper')
    dirty = reports[1].get('dirty_r45')
    if '--experimental-dirty-r45' in case['commands']['custom']:
        lib = case['commands']['custom'][case['commands']['custom'].index('--experimental-dirty-r45') + 1]
        require(dirty and dirty['batches'] > 0 and dirty['sha256'] == matrix['helpers']['custom'][lib]
                and dirty['deferred'] == case['defer_native_gc'], 'R45 page-mark helper is inactive')
    else:
        require(not dirty, 'unexpected R45 optimization')
    hashes = [hashlib.sha256(json.dumps(r['casts'], sort_keys=True, allow_nan=False).encode()).hexdigest()
              for r in reports]
    require(hashes[0] == hashes[1], 'accepted cast trace changed')
    require(b['skill_polling']['fallback'] == 0 and b['observation_metadata']['fast'] is True,
            'unexpected polling or observation mode')
    return dict(seed=case['seed'], stage=case['stage'], frames=case['frames'], casts=case['casts'],
                raw_native=b['raw_native'], controls=b['controls'], native_affinity_mask=reports[0]['worker_affinity_mask'],
                candidate_affinity_mask=reports[1]['worker_affinity_mask'], matched=True,
                stride=case['stride'], states=row['matched_pairs'], coverage=row['scope'],
                deferred_gc=case['defer_native_gc'], fixture_sha256=ref['fixture_sha256'],
                plan_sha256=case['plan_sha256'], runtime_tables_sha256=b['runtime_tables_sha256'],
                observations=b['observations'], boss_final=b['boss_final'], skill_polling=b['skill_polling'],
                observation_metadata=b['observation_metadata'], accepted_casts_sha256=hashes[1],
                decompressed_sha256=b['decompressed_sha256'], native_raw_sha256=a['raw_sha256'],
                candidate_raw_sha256=b['raw_sha256'], **({'dirty_r45': dirty} if dirty else {}),
                **({'steps_r54': steps} if steps else {}),
                **({'marks_r55': marks} if marks else {}),
                **({'reserve_r57': reserve} if reserve else {}),
                **({'filters_r58':filters} if filters else {}),
                **({'pools_r59':pools} if pools else {}),
                **({'control_r60':control} if control else {}),
                **({'stats_r61':stats} if stats else {}),
                **({'aura_r62':aura} if aura else {}),
                **({'iter_r64':cursor} if cursor else {}),
                **({'keys_r66':scan66} if scan66 else {}),
                **({'layout_r63':layout} if layout else {}),
                **({'templates_r52': templates} if templates else {}),
                **({'query_r51': query} if query else {}),
                **({'borrowed_checkpoint': borrow} if borrow else {}),
                **({'hash_r47': memo} if memo else {}))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                allow_abbrev=False)
    p.add_argument('--local-root', type=Path, required=True)
    p.add_argument('--output', type=Path)
    p.add_argument('--passive', type=Path)
    p.add_argument('--entity-r44', type=Path, help='Additionally replace the live entity iterator')
    p.add_argument('--entity-sha256', type=str.lower)
    p.add_argument('--dirty-r45', type=Path)
    p.add_argument('--dirty-sha256', type=str.lower)
    p.add_argument('--borrow-r46', action='store_true')
    p.add_argument('--hash-r47', type=Path)
    p.add_argument('--hash-sha256', type=str.lower)
    p.add_argument('--reader-r49', type=Path)
    p.add_argument('--reader-sha256', type=str.lower)
    p.add_argument('--query-r51', type=Path)
    p.add_argument('--query-sha256', type=str.lower)
    p.add_argument('--templates-r52', type=Path)
    p.add_argument('--templates-sha256', type=str.lower)
    p.add_argument('--steps-r54', type=Path)
    p.add_argument('--steps-sha256', type=str.lower)
    p.add_argument('--marks-r55', action='store_true')
    p.add_argument('--reserve-r57',type=Path)
    p.add_argument('--reserve-sha256',type=str.lower)
    p.add_argument('--filters-r58',type=Path)
    p.add_argument('--filters-sha256',type=str.lower)
    p.add_argument('--pools-r59',type=Path)
    p.add_argument('--control-r60',action='store_true')
    p.add_argument('--stats-r61',type=Path)
    p.add_argument('--stats-sha256',type=str.lower)
    p.add_argument('--aura-r62',type=Path)
    p.add_argument('--aura-sha256',type=str.lower)
    p.add_argument('--iter-r64',type=Path)
    p.add_argument('--iter-sha256',type=str.lower)
    p.add_argument('--keys-r66',type=Path)
    p.add_argument('--keys-sha256',type=str.lower)
    p.add_argument('--layout-r63',type=Path)
    p.add_argument('--layout-sha256',type=str.lower)
    p.add_argument('--pools-sha256',type=str.lower)
    p.add_argument('--expected-sha256', type=str.lower, default=EXPECTED_DLL,
                   help='exact digest of an explicit --passive build, defaults to the published R41 digest')
    p.add_argument('--cpu', type=int, default=6)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--dry-run', action='store_true')
    mode.add_argument('--audit-only', action='store_true')
    args = p.parse_args()
    if not re.fullmatch('[0-9a-f]{64}', args.expected_sha256):
        p.error('--expected-sha256 must be a 64-digit hexadecimal SHA-256')
    if args.expected_sha256 != EXPECTED_DLL and args.passive is None:
        p.error('a non-default digest requires an explicit --passive path')
    if (args.entity_r44 is None) != (args.entity_sha256 is None):
        p.error('--entity-r44 and --entity-sha256 must be provided together')
    if args.filters_r58 or args.filters_sha256:
        if not (args.filters_r58 and args.filters_sha256 and args.marks_r55) or args.reserve_r57:
            p.error('R58 requires --filters-r58, --filters-sha256 and --marks-r55 without R57')
    if args.pools_r59 or args.pools_sha256:
        if not (args.pools_r59 and args.pools_sha256 and args.filters_r58):
            p.error('R59 requires --pools-r59, --pools-sha256 and R58')
    if args.control_r60 and not args.pools_r59:
        p.error('R60 requires --pools-r59')
    if args.stats_r61 or args.stats_sha256:
        if not (args.stats_r61 and args.stats_sha256 and args.control_r60):
            p.error('R61 requires --stats-r61, --stats-sha256 and R60')
    if args.aura_r62 or args.aura_sha256:
        if not (args.aura_r62 and args.aura_sha256 and args.control_r60 and not args.stats_r61):
            p.error('R62 requires --aura-r62, --aura-sha256 and R60 without R61')
    if args.iter_r64 or args.iter_sha256:
        if not (args.iter_r64 and args.iter_sha256 and args.control_r60 and not (args.stats_r61 or args.aura_r62 or args.layout_r63)):
            p.error('R64 requires --iter-r64, --iter-sha256 and R60 without R61/R62/R63')
    if args.keys_r66 or args.keys_sha256:
        if not (args.keys_r66 and args.keys_sha256 and args.control_r60 and not (args.stats_r61 or args.aura_r62 or args.layout_r63 or args.iter_r64)):
            p.error('R66 requires --keys-r66, --keys-sha256 and R60 without R61/R62/R63/R64')
    if args.layout_r63 or args.layout_sha256:
        if not (args.layout_r63 and args.layout_sha256 and args.control_r60 and not args.stats_r61 and not args.aura_r62):
            p.error('R63 requires --layout-r63, --layout-sha256 and R60 without R61/R62')
    if args.reserve_r57 or args.reserve_sha256:
        if not (args.reserve_r57 and args.reserve_sha256 and args.marks_r55):
            p.error('R57 requires --reserve-r57, --reserve-sha256 and --marks-r55')
    if args.marks_r55 and not args.steps_r54:
        p.error('R55 requires the steps54 configuration')
    if args.steps_r54 or args.steps_sha256:
        if not (args.steps_r54 and args.steps_sha256 and args.query_r51 and args.reader_r49) or args.templates_r52:
            p.error('R54 requires --steps-r54 and --steps-sha256 on joint51 alone')
    if args.templates_r52 or args.templates_sha256:
        if not (args.templates_r52 and args.templates_sha256 and args.query_r51 and args.reader_r49):
            p.error('R52 requires --templates-r52 and --templates-sha256 plus the joint51 configuration')
    if args.query_r51 or args.query_sha256:
        if not (args.query_r51 and args.query_sha256 and args.output) or any(
                (args.entity_r44, args.hash_r47, args.dirty_r45, args.borrow_r46 and not args.reader_r49)):
            p.error('R51 requires --query-r51, --query-sha256 and --output, optional R49 only')
    if args.reader_r49 or args.reader_sha256:
        if not (args.reader_r49 and args.reader_sha256 and args.borrow_r46) or args.hash_r47:
            p.error('R49 requires --reader-r49, --reader-sha256 and --borrow-r46, without R47')
    if args.hash_r47 or args.hash_sha256:
        if not (args.hash_r47 and args.hash_sha256 and args.output) or any(
                (args.entity_r44, args.dirty_r45)):
            p.error('R47 needs --hash-r47, --hash-sha256 and --output as an isolated experiment')
    if args.borrow_r46 and (not args.output or args.dirty_r45 or args.entity_r44):
        p.error('Provide --output and verify R46 separately from R44/R45')
    if args.dirty_r45 or args.dirty_sha256:
        if not (args.dirty_r45 and args.dirty_sha256 and args.output) or args.entity_r44:
            p.error('Provide --dirty-r45, --dirty-sha256 and --output separately from R44')
    if args.entity_r44 and not args.output:
        p.error('R44 requires an explicit --output directory')
    args.output = (args.output or args.local_root / 'r41-eq').resolve()
    R40['BENCH']['pin'](args.cpu)
    matrix, refs, helpers = prepare(args)
    if args.dry_run:
        print('Verified native inputs and helper identities for all four cases. No replay executed.')
        return 0
    if not args.audit_only:
        args.output.mkdir(parents=True, exist_ok=False)
        write(args.output / 'matrix.json', matrix)
    evidence = dict(matched=False, cpu=args.cpu, reference_index_sha256=digest(INDEX),
                    protocol=('Pinned R40 native logs vs R66 local key arguments'
                              if args.keys_r66 else 'Pinned R40 native logs vs R64 reference lists'
                              if args.iter_r64 else 'Pinned R40 native logs vs R63 bulk fixed setup'
                              if args.layout_r63 else 'Pinned R40 native logs vs R62 duplicate aura elimination'
                              if args.aura_r62 else 'Pinned R40 native logs vs R61 live StatType queries'
                              if args.stats_r61 else 'Pinned R40 native logs vs R60 compiled control reads'
                              if args.control_r60 else 'Pinned R40 native logs vs R59 batch-local free lists'
                              if args.pools_r59 else 'Pinned R40 native logs vs R58 fused candidate predicates'
                              if args.filters_r58 else 'Pinned R40 native logs vs R57 small block reservations'
                              if args.reserve_r57 else 'Pinned R40 native logs vs R55 scoped page marks on steps54'
                              if args.marks_r55 else
                              'Pinned R40 native logs vs R54 live coroutine iteration on joint51'
                              if args.steps_r54 else
                              'Pinned R40 native logs vs R52 live template queries on joint51'
                              if args.templates_r52 else
                              'Pinned R40 native logs vs R51 live queries and R49 compiled reader'
                              if args.query_r51 and args.reader_r49 else
                              'Pinned R40 native logs vs R51 live queries'
                              if args.query_r51 else
                              'Pinned R40 native logs vs R49 compiled checkpoint reader'
                              if args.reader_r49 else
                              'Pinned R40 native logs vs R48 content hashes and borrowed checkpoints'
                              if args.hash_r47 and args.borrow_r46 else
                              'Pinned R40 native logs vs R47 content hashes, passive and fast observations'
                              if args.hash_r47 else
                              'Pinned R40 native logs vs R46 borrowed checkpoints, passive and fast observations'
                              if args.borrow_r46 else
                              'Pinned R40 native logs vs R45 dirty marks, passive and fast observations'
                              if args.dirty_r45 else
                              'Standalone native-direct, pinned R40 native logs vs live schedule, passive and fast observations'
                              if args.entity_r44 else 'Standalone native-direct, pinned R40 native logs vs passive41 and fast observations'),
                    original_exe_loaded=False, unity_player_loaded=False,
                    runner_sha256=matrix['pinned'][str(R40['RUNNER'])],
                    verifier_sha256=matrix['pinned'][str(R40['VERIFY'])],
                    helper_sha256=helpers, cases=[], failures=[])
    for case in matrix['cases']:
        seed = case['seed']
        print(f'Checking {seed}', flush=True)
        try:
            row = check_case(args.output, matrix, case, refs[seed], args.audit_only, args.expected_sha256,
                             args.entity_sha256)
            evidence['cases'].append(row)
            print(seed, row['states'], row['coverage'], row['decompressed_sha256'], flush=True)
        except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
            evidence['failures'].append(seed)
            print(f'{seed} failed: {exc}', flush=True)
        evidence['matched'] = len(evidence['cases']) == len(refs) and not evidence['failures']
        write(args.output / ('rechecked.json' if args.audit_only else 'evidence.json'), evidence)
    return 0 if evidence['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
