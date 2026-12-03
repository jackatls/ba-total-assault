"""Measure explicitly requested isolated native workers with equal simulation budgets.

Every job gets a separate process and new battles; no arbitrary snapshots or shared
native state. Validation runs after each timed group, outside its measured window.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

spec = importlib.util.spec_from_file_location('comparison', Path(__file__).with_name('compare-checkpoints.py'))
comparison = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison)
BASE_FIELDS = ['battle', 'logicState', 'entities', 'summary', 'cards', 'skillUses']


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as output:
        json.dump(value, output, indent=2)


def digest(path):
    with Path(path).open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def run_job(job, args, group):
    index, case = job
    output = group / f'job-{index:03}'
    command = [sys.executable, str(Path(__file__).with_name('run-battle.py').resolve()),
               '--game', case['runtime'], '--fixture', case['fixture'], '--data-dir', case['data'],
               '--plan', case['plan'], '--engine', 'native-direct', '--repeat', str(args.repeat),
               '--checkpoint-frames', str(args.checkpoint_frames), '--timeout-seconds', str(args.timeout_seconds),
               '--output', str(output)]
    if args.full_observations:
        command += ['--' + name for name in case['observations']]
        command += ['--release-observation-roots']
    elif args.release_observation_roots:
        command += ['--release-observation-roots']
    if args.release_battle_roots:
        command += ['--release-battle-roots']
    began = time.perf_counter_ns()
    with (group / f'job-{index:03}.stdout.log').open('xb') as stdout, (group / f'job-{index:03}.stderr.log').open('xb') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            code = process.wait(timeout=args.timeout_seconds * args.repeat + 60)
        except BaseException:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            process.wait()
            raise
    result = dict(job=index, case=case['name'], controller_pid=process.pid, command=command,
                  started_ns=began, finished_ns=time.perf_counter_ns(), exit_code=code, output=str(output))
    write(group / f'job-{index:03}.execution.json', result)
    return result


def verify(job, case, reference, args):
    directory = Path(job['output'])
    if job['exit_code'] or read(directory / 'process.json') != {'exit_hex': '0x0', 'timeout': False}:
        raise ValueError('Native job failed: ' + str(directory))
    folders = sorted(directory.glob('run-*')) if args.repeat > 1 else [directory]
    if len(folders) != args.repeat:
        raise ValueError('Wrong number of completed rounds')
    fields, by_frame, expected_frames = reference
    rounds = []
    for folder in folders:
        report, config = read(folder / 'report.json'), read(folder / 'configuration.json')
        if not report['completed'] or report['timing_is_diagnostic'] or report['accepted_steps'] != len(config['plan']['steps']):
            raise ValueError('Incomplete or instrumented native round: ' + str(folder))
        if config['initial']['RandomSeed'] != case['seed'] or report['original_exe_loaded'] or report['unity_player_loaded']:
            raise ValueError('Wrong seed or unexpected client dependency')
        if Path(report['loaded_modules']['GameAssembly.dll']).resolve() != (Path(case['runtime']) / 'GameAssembly.dll').resolve():
            raise ValueError('Native assembly outside selected runtime')
        frames = []
        for line in (folder / 'checkpoints.jsonl').open(encoding='utf-8'):
            row = json.loads(line)
            frame = row['battle']['CurrentFrame']
            frames.append(frame)
            if frame not in by_frame:
                raise ValueError('Unexpected checkpoint frame')
            difference = comparison.first_difference(by_frame[frame], {key: row[key] for key in fields})
            if difference:
                raise ValueError(str(folder) + ': ' + json.dumps(difference))
        if frames != expected_frames:
            raise ValueError('Wrong checkpoint coverage')
        rounds.append(dict(directory=str(folder), worker_pid=report['worker_pid'],
                           execution_interval_ns=report['execution_interval_ns'], reused_data=report['reused_data'],
                           worker_cpu_seconds=report['worker_cpu_seconds'], process_memory_bytes=report['process_memory_bytes'],
                           native_roots=report['native_roots'], checkpoints=len(frames), same_observed_state=True,
                           warm_total_ms=sum(report['timings_ms'][key] for key in ('load', 'initialize', 'battle_with_observation'))))
    if len({row['worker_pid'] for row in rounds}) != 1:
        raise ValueError('A repeat job unexpectedly changed native processes')
    return dict(case=case['name'], fields=fields, rounds=rounds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, required=True, help='JSON cases; paths relative to current working directory')
    parser.add_argument('--workers', type=int, nargs='+', required=True)
    parser.add_argument('--copies', type=int, default=1, help='Jobs per case; same jobs for every worker-count group')
    parser.add_argument('--repeat', type=int, default=12)
    parser.add_argument('--checkpoint-frames', type=int, default=300)
    parser.add_argument('--full-observations', action='store_true', help='Use each case observation flags/fields for correctness checks')
    parser.add_argument('--release-observation-roots', action='store_true')
    parser.add_argument('--release-battle-roots', action='store_true')
    parser.add_argument('--timeout-seconds', type=int, default=120)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt' or not 1 <= args.repeat <= 100 or not 1 <= args.copies <= 32 or args.checkpoint_frames < 1 or not 1 <= args.timeout_seconds <= 3600:
        parser.error('Windows and positive bounded run budgets required')
    if not args.workers or len(set(args.workers)) != len(args.workers) or any(not 1 <= n <= 16 for n in args.workers):
        parser.error('Unique worker counts between 1 and 16 required')
    cases = read(args.cases)
    if not isinstance(cases, list) or not cases or len(cases) > 16 or len({c['name'] for c in cases}) != len(cases):
        parser.error('One to sixteen uniquely named native cases required')
    references, manifest = {}, {}
    for case in cases:
        for key in ('runtime', 'fixture', 'data', 'plan', 'reference'):
            case[key] = str(Path(case[key]).resolve(strict=True))
        if any(flag not in ('internals', 'queues', 'buffs', 'support', 'world', 'stats') for flag in case['observations']):
            parser.error('Unknown observation flag')
        fields = case['fields'] if args.full_observations else BASE_FIELDS
        if not set(BASE_FIELDS).issubset(fields):
            parser.error('Base battle fields cannot be excluded')
        selected, last_frame = {}, None
        with Path(case['reference']).open(encoding='utf-8-sig') as source:
            for line in source:
                row = json.loads(line)
                last_frame = row['battle']['CurrentFrame']
                if last_frame % args.checkpoint_frames == 0 or row['logicState']['value'] == 3:
                    if last_frame in selected:
                        raise ValueError('Duplicate reference frame')
                    selected[last_frame] = {key: row[key] for key in fields}
        if not selected or row['logicState']['value'] != 3:
            parser.error('Complete original reference required')
        expected = list(range(0, last_frame + 1, args.checkpoint_frames))
        if expected[-1] != last_frame:
            expected.append(last_frame)
        if list(selected) != expected:
            parser.error('Reference does not cover every requested checkpoint')
        references[case['name']] = fields, selected, expected
        manifest.update({case[key]: digest(case[key]) for key in ('fixture', 'plan', 'reference')})
    manifest.update({str(p.resolve()): digest(p) for p in Path(__file__).parent.glob('*.py')})
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    (args.output / '.gitignore').write_text('*\n', encoding='utf-8')
    write(args.output / 'configuration.json', dict(cases=cases, workers=args.workers, copies=args.copies, repeat=args.repeat,
          checkpoint_frames=args.checkpoint_frames, full_observations=args.full_observations, timeout_seconds=args.timeout_seconds))
    write(args.output / 'ownership-options.json', dict(release_battle_roots=args.release_battle_roots,
          release_observation_roots=args.release_observation_roots or args.full_observations))
    write(args.output / 'source-manifest.json', manifest)
    jobs = [(i + 1, case) for i, case in enumerate(cases * args.copies)]
    groups = []
    for workers in args.workers:
        group = args.output / f'workers-{workers:02}'
        group.mkdir()
        start = time.perf_counter_ns()
        with ThreadPoolExecutor(max_workers=workers) as executor:
            results = list(executor.map(lambda job: run_job(job, args, group), jobs))
        finish = time.perf_counter_ns()
        try:
            validated = [verify(result, case, references[case['name']], args) for result, (_, case) in zip(results, jobs)]
        except Exception as error:
            write(group / 'validation-failure.json', dict(error=str(error), completed_group=False,
                                                        timed_interval_ns=[start, finish]))
            raise
        rounds = [r for job in validated for r in job['rounds']]
        warm = [r for r in rounds if r['reused_data']]
        intervals = sorted((t, delta) for r in rounds for t, delta in zip(r['execution_interval_ns'], (1, -1)))
        active = peak = 0
        for _, delta in intervals:
            active += delta
            peak = max(active, peak)
        if workers > 1 and len(jobs) > 1 and peak < 2:
            raise ValueError('Native worker overlap was not observed')
        report = dict(workers=workers, jobs=validated, completed_battles=len(rounds),
                      elapsed_seconds=(finish-start)/1e9, battles_per_second=len(rounds)/((finish-start)/1e9),
                      peak_overlapping_native_battles=peak, distinct_native_pids=len({r['worker_pid'] for r in rounds}),
                      median_warm_round_ms=statistics.median(r['warm_total_ms'] for r in warm) if warm else None,
                      maximum_worker_peak_working_set_bytes=max(r['process_memory_bytes']['peak_working_set'] for r in rounds),
                      same_observed_state=True, checkpoint_count=sum(r['checkpoints'] for r in rounds))
        write(group / 'validated-report.json', report)
        groups.append(report)
        print(json.dumps({k:v for k,v in report.items() if k!='jobs'}), flush=True)
    write(args.output / 'report.json', dict(groups=groups, equal_battle_budget=True,
          process_startup_hashing_initialization_logging_included=True, validation_outside_timed_window=True,
          snapshot_restore_used=False, complete_world_equivalence_verified=False, ui_equivalence_verified=False))


if __name__ == '__main__':
    main()
