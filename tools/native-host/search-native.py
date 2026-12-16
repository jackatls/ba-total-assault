"""Persistent independent original-native evaluators. Local extracted assets required."""
import argparse
import contextlib
import hashlib
import importlib.util
import json
import multiprocessing
import os
from pathlib import Path
import random
import shutil
import sys
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
from search_controller import SearchController
from search_algorithm import optimize, random_program
from search_objective import score_native_result
from update_r40 import GROUPS, search_options

RUNTIME = None
RUNNER = None
RUNTIME_KEY = None


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def evaluate(job):
    global RUNTIME, RUNNER, RUNTIME_KEY
    settings = search_options(job.get('update_profile', 'native'), job.get('helpers'),
                              job.get('entity_batch'), job.get('passive_r40'),
                              job.get('query_r51'), job.get('reader_r49'), job.get('templates_r52'), job.get('steps_r54'), job.get('reserve_r57'),
                              job.get('filters_r58'), job.get('pools_r59'), job.get('stats_r61'), job.get('aura_r62'), job.get('layout_r63'), job.get('iter_r64'), job.get('keys_r66'), job.get('hash_r47'), job.get('conditions_r68'))
    if job.get('static_r81'):
        if job['update_profile']!='combined67' or job['static_r81'] not in ('stack','inline'):
            raise ValueError('R81 requires combined67 with R79')
        settings['experimental_static_r81']=job['static_r81']
    key = (str(Path(job['game']).resolve()), str(Path(job['data']).resolve()), tuple(settings.items()))
    if RUNTIME_KEY is not None and key != RUNTIME_KEY:
        raise RuntimeError('A persistent worker cannot change runtime, data or Update profile')
    RUNTIME_KEY = key
    if RUNNER is None:
        spec = importlib.util.spec_from_file_location('native_battle_runner', Path(__file__).with_name('run-battle.py'))
        RUNNER = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(RUNNER)
    output = Path(job['output'])
    output.mkdir(parents=True, exist_ok=False)
    save(output / 'request.json', job)
    full = job.get('full', False)
    args = SimpleNamespace(game=Path(job['game']), data_dir=Path(job['data']), fixture=Path(job['fixture']),
        output=output, max_updates=None, checkpoint_frames=job.get('checkpoint', 300),
        trace=False, profile_wait=False, plan=None, seed=job['seed'],
        stats=full, buffs=full, internals=full, support=full, queues=full, world=full,
        ground_visual_directions=True, release_observation_roots=True, release_battle_roots=True,
        api_cache=True, engine=job.get('engine', 'native-direct'), defer_native_gc=job.get('defer_native_gc', False),
        experimental_indexed_uses=job.get('experimental_indexed_uses', False),
        experimental_observation_metadata=job.get('experimental_observation_metadata', False))
    vars(args).update(settings)
    start = time.perf_counter()
    with (output / 'worker.log').open('w', encoding='utf-8') as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            RUNTIME = RUNNER.worker(args, RUNTIME, SearchController(job['genome'], output, job.get('objective', 'win-frames')))
        except Exception:
            traceback.print_exc()
            save(output / 'failed.json', dict(error=traceback.format_exc(), worker_pid=os.getpid()))
            raise
    report = json.loads((output / 'report.json').read_text(encoding='utf-8'))
    final = report['final']
    valid = report['completed'] and report['search_program']['valid']
    fitness, win, raid_progress = score_native_result(final, valid, job.get('objective', 'win-frames'),
                                                     report['search_program'].get('nativeRaidMetrics'))
    result = dict(id=job['id'], seed=job['seed'], fitness=fitness, valid=valid, win=win,
        frame=final['battle']['CurrentFrame'], casts=len(report['casts']),
        wall_seconds=time.perf_counter()-start, pid=os.getpid(), reused=report['reused_data'],
        interval_ns=report['execution_interval_ns'], output=str(output),
        genome=job['genome'], expandedAxis=report['search_program']['expandedAxis'], raidProgress=raid_progress)
    save(output / 'result.json', result)
    return result


def program(rng, length=None):
    return random_program(rng, length)


def summarize_seeds(genome_id, genome, rows):
    if len(rows) == 1:
        return rows[0]
    return dict(id=genome_id, genome=genome, fitness=min(row['fitness'] for row in rows),
                valid=all(row['valid'] for row in rows), win=all(row['win'] for row in rows),
                seedResults=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('game', 'data', 'fixture', 'output'):
        parser.add_argument('--' + key, type=Path, required=True)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--count', type=int, default=16)
    seeds = parser.add_mutually_exclusive_group()
    seeds.add_argument('--seed', type=int, default=371)
    seeds.add_argument('--seeds', type=int, nargs='+', help='Rebuild for every seed and rank by worst native fitness')
    parser.add_argument('--search-seed', type=int, default=20261204)
    parser.add_argument('--genomes', type=Path)
    parser.add_argument('--full', action='store_true')
    parser.add_argument('--checkpoint', type=int, default=300)
    parser.add_argument('--engine', choices=('python', 'native-direct'), default='native-direct')
    parser.add_argument('--defer-native-gc', action='store_true', help='Defer collection during battle and include collection time in candidate timing')
    parser.add_argument('--experimental-indexed-uses', action='store_true', help='Poll native cost-use count and tail between checkpoints')
    parser.add_argument('--experimental-observation-metadata', action='store_true', help='Cache observation metadata within each battle')
    parser.add_argument('--update-profile', choices=(*GROUPS, 'query51', 'joint51', 'templates52', 'steps54', 'marks55', 'reserve57', 'filters58', 'pools59', 'control60', 'stats61', 'aura62', 'layout63', 'iter64', 'keys66', 'combined67', 'conditions68'), default='native',
                        help='Opt into a benchmarked set of offline helpers')
    parser.add_argument('--query-r51', type=Path, help='Live queries for query51, joint51, templates52, steps54, marks55, reserve57, filters58, pools59, control60, stats61, aura62, layout63, iter64 and keys66')
    parser.add_argument('--reader-r49', type=Path, help='Compiled reader for joint51, templates52, steps54, marks55, reserve57, filters58, pools59, control60, stats61, aura62, layout63, iter64 and keys66')
    parser.add_argument('--templates-r52', type=Path, help='R52 effect templates on top of joint51')
    parser.add_argument('--steps-r54', type=Path, help='R54 live coroutine iteration on joint51')
    parser.add_argument('--reserve-r57',type=Path,help='R57 small block reservations on marks55')
    parser.add_argument('--filters-r58',type=Path,help='R58 candidate predicates on marks55')
    parser.add_argument('--pools-r59',type=Path,help='R59 batch-local free lists on filters58')
    parser.add_argument('--stats-r61',type=Path,help='Live StatType dictionary on control60')
    parser.add_argument('--aura-r62',type=Path,help='Duplicate-only aura elimination on control60')
    parser.add_argument('--iter-r64',type=Path,help='Reference-list reads on control60')
    parser.add_argument('--keys-r66',type=Path,help='Effect-key scans on control60')
    parser.add_argument('--static-r81',choices=('inline','stack'),help='Inline full read barrier on R79')
    parser.add_argument('--hash-r47',type=Path,help='Content hash library for combined67')
    parser.add_argument('--conditions-r68',type=Path,help='Live integer predicate helper for conditions68')
    parser.add_argument('--layout-r63',type=Path,help='Bulk constant table setup on control60')
    parser.add_argument('--helpers', type=Path, help='Directory with compiled ba-*.dll helpers')
    parser.add_argument('--passive-r40', type=Path, help='Non-diagnostic DLL for passive/both profiles')
    parser.add_argument('--entity-batch', type=Path, help='Versioned entity helper DLL for the batch Update profile')
    parser.add_argument('--method', choices=('batch', 'random', 'alns_uniform'), default='batch')
    parser.add_argument('--objective', choices=('win-frames', 'raid-progress'), default='win-frames')
    parser.add_argument('--refine-budget', type=int, default=128)
    args = parser.parse_args()
    battle_seeds = args.seeds if args.seeds is not None else [args.seed]
    if not 1 <= args.workers <= 16 or args.count < 1 or args.checkpoint < 1:
        parser.error('workers 1..16, positive count/checkpoint required')
    if len(set(battle_seeds)) != len(battle_seeds) or any(not -(2**31) <= seed < 2**31 for seed in battle_seeds):
        parser.error('Battle seeds must be distinct native Int32 values')
    if args.defer_native_gc and args.checkpoint > 600:
        parser.error('Deferred native GC requires checkpoints at most 600 frames apart')
    settings = search_options(args.update_profile, args.helpers, args.entity_batch, args.passive_r40,
                              args.query_r51, args.reader_r49, args.templates_r52, args.steps_r54, args.reserve_r57,
                              args.filters_r58, args.pools_r59, args.stats_r61, args.aura_r62, args.layout_r63, args.iter_r64, args.keys_r66, args.hash_r47, args.conditions_r68)
    if args.static_r81 and args.update_profile!='combined67':
        parser.error('R81 requires combined67 with R79')
    if settings and args.engine != 'native-direct':
        parser.error('Update profiles require native-direct')
    if args.method != 'batch' and (args.genomes or args.count < 256 or not 0 <= args.refine_budget <= args.count-256):
        parser.error('Search needs count >=256, valid refinement budget, no supplied genomes')
    args.output.mkdir(parents=True, exist_ok=False)
    rng = random.Random(args.search_seed)
    genomes = json.loads(args.genomes.read_text(encoding='utf-8-sig')) if args.genomes else [program(rng) for _ in range(args.count)] if args.method == 'batch' else [None]
    if not genomes:
        parser.error('Empty genomes')
    source_files = sorted(p for p in Path(__file__).parent.iterdir()
                          if p.is_file() and p.suffix in ('.py', '.c', '.pyx', '.h'))
    source = {str(p.name): hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files}
    (args.output / 'source').mkdir()
    for path in source_files:
        shutil.copyfile(path, args.output / 'source' / path.name)
    inputs = {str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in [args.fixture, *(p for p in settings.values() if isinstance(p, Path)),
                        *sorted(args.data.glob('*.json')),
                        *sorted(p for p in args.game.rglob('*') if p.is_file())]}
    save(args.output / 'manifest.json', dict(arguments={k:str(v) if isinstance(v, Path) else v for k,v in vars(args).items()},
         source_sha256=source, input_sha256=inputs,
         battle_seeds=battle_seeds, native_evaluations_per_genome=len(battle_seeds),
         seed_aggregation='minimum native fitness' if len(battle_seeds) > 1 else 'single seed',
         objective=('native win: remaining game frames; loss -1; invalid -2' if args.objective == 'win-frames' else
                    'native win: duration + remaining game frames; loss: duration * (10000 - RaidBossHPRate) / 10000; invalid -1') + '; NOT official raid score'))
    def job(i, genome, seed):
        folder = f'candidate-{i:06d}'
        if len(battle_seeds) > 1:
            folder += f'-seed-{seed}'
        return dict(id=i, game=str(args.game.resolve()), data=str(args.data.resolve()), fixture=str(args.fixture.resolve()),
            update_profile=args.update_profile, helpers=str(args.helpers.resolve()) if args.helpers else None,
            entity_batch=str(args.entity_batch.resolve()) if args.entity_batch else None,
            passive_r40=str(args.passive_r40.resolve()) if args.passive_r40 else None,
            query_r51=str(args.query_r51.resolve()) if args.query_r51 else None,
            reader_r49=str(args.reader_r49.resolve()) if args.reader_r49 else None,
            templates_r52=str(args.templates_r52.resolve()) if args.templates_r52 else None,
            steps_r54=str(args.steps_r54.resolve()) if args.steps_r54 else None,
            reserve_r57=str(args.reserve_r57.resolve()) if args.reserve_r57 else None,
            filters_r58=str(args.filters_r58.resolve()) if args.filters_r58 else None,
            pools_r59=str(args.pools_r59.resolve()) if args.pools_r59 else None,
            stats_r61=str(args.stats_r61.resolve()) if args.stats_r61 else None,
            aura_r62=str(args.aura_r62.resolve()) if args.aura_r62 else None,
            iter_r64=str(args.iter_r64.resolve()) if args.iter_r64 else None,
            keys_r66=str(args.keys_r66.resolve()) if args.keys_r66 else None,
            static_r81=args.static_r81,
            hash_r47=str(args.hash_r47.resolve()) if args.hash_r47 else None,
            conditions_r68=str(args.conditions_r68.resolve()) if args.conditions_r68 else None,
            layout_r63=str(args.layout_r63.resolve()) if args.layout_r63 else None,
            output=str((args.output / folder).resolve()), seed=seed, genome=genome,
            full=args.full, checkpoint=args.checkpoint, engine=args.engine, objective=args.objective,
            defer_native_gc=args.defer_native_gc, experimental_indexed_uses=args.experimental_indexed_uses,
            experimental_observation_metadata=args.experimental_observation_metadata)
    started = time.perf_counter()
    results = []
    with ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        def batch(proposals):
            start = len(results)
            jobs = [job(start+i, genome, seed) for i, genome in enumerate(proposals) for seed in battle_seeds]
            evaluated = iter(pool.map(evaluate, jobs))
            rows = []
            with (args.output / 'evaluations.jsonl').open('a', encoding='utf-8') as stream:
                for i, genome in enumerate(proposals):
                    seed_rows = [next(evaluated) for _ in battle_seeds]
                    row = summarize_seeds(start+i, genome, seed_rows)
                    rows.append(row)
                    stream.write(json.dumps(row)+'\n')
                    stream.flush()
            results.extend(rows)
            print(json.dumps(dict(evaluated=len(results), native_evaluations=len(results)*len(battle_seeds),
                                  best=max(r['fitness'] for r in results), elapsed=time.perf_counter()-started)), flush=True)
            return rows
        if args.method == 'batch':
            batch(genomes)
        else:
            search = optimize(batch, rng, args.count, args.method, args.refine_budget, multi_seed=len(battle_seeds) > 1)
            save(args.output / 'search.json', search)
    elapsed = time.perf_counter()-started
    native_evaluations = len(results)*len(battle_seeds)
    save(args.output / 'results.json', dict(wall_seconds=elapsed, candidates=len(results),
         candidates_per_second=len(results)/elapsed, native_evaluations=native_evaluations,
         native_evaluations_per_second=native_evaluations/elapsed, results=results))
    save(args.output / 'best.json', max(results, key=lambda x:x['fitness']))
    print(json.dumps(dict(wall_seconds=elapsed, candidates=len(results), native_evaluations=native_evaluations,
                         native_evaluations_per_second=native_evaluations/elapsed,
                         valid=sum(r['valid'] for r in results), best=max(r['fitness'] for r in results))))


if __name__ == '__main__':
    main()
