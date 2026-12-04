"""Replay saved native references in isolated workers and record each comparison."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
import sys
import time


TOOLS = Path(__file__).resolve().parent
FIELDS = ['battle', 'logicState', 'entities', 'summary', 'cards', 'skillUses']
OBSERVATIONS = {'buffs', 'internals', 'support', 'queues', 'world'}


def read(path):
    return json.loads(path.read_bytes())


def run_stage(source, args):
    stage = source['stageId']
    reference = args.references / stage
    output = args.output / stage
    row = dict(stageId=stage, group=source['group'], referenceStatus=source['status'],
               completed=False, observedEquivalent=False)
    if source['status'] != 'native_reference_completed' or source.get('dependencyExitCode', 0) != 0:
        return dict(row, status='reference_unavailable')

    config = read(reference / 'trace-config.json')
    initial = read(reference / 'initial.json')
    plan = read(reference / 'plan.json')
    if initial['initial']['StageId'] != stage or initial['initial']['RandomSeed'] != source['seed']:
        raise ValueError('Reference stage or seed does not match batch record')
    if not config['allNativeUpdatesExecuted']:
        raise ValueError('Reference must execute all native updates')
    modes = set(config['observationModes']) - {''}
    if not modes <= OBSERVATIONS:
        raise ValueError('Unsupported observation modes: ' + str(modes - OBSERVATIONS))
    fields = FIELDS + [mode for mode in ('buffs', 'internals', 'world') if mode in modes]
    stride = str(config['observationStride'])
    command = [sys.executable, str(TOOLS / 'run-battle.py'), '--game', str(args.runtime),
               '--fixture', str(reference / 'fixture.json'), '--plan', str(reference / 'plan.json'),
               '--data-dir', str(args.data_dir), '--output', str(output), '--engine', 'native-batch',
               '--timeout-seconds', str(args.timeout_seconds), '--checkpoint-frames', stride,
               '--release-observation-roots', '--release-battle-roots', *('--' + mode for mode in sorted(modes))]
    if source.get('dependencyDirectory'):
        overlay = args.references / (stage + '-dependencies')
        if not overlay.is_dir():
            raise ValueError('Scenario data folder missing: ' + str(overlay))
        command += ['--data-overlay', str(overlay)]
    started = time.perf_counter()
    with (args.output / (stage + '.log')).open('xb') as log:
        result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
    row.update(seed=source['seed'], wallSeconds=time.perf_counter() - started, command=command)
    if (output / 'process.json').is_file():
        row['process'] = read(output / 'process.json')
    if result.returncode != 0:
        return dict(row, status='worker_failed', exitCode=result.returncode)

    report = read(output / 'report.json')
    row.update(completed=report['completed'], updates=report['updates'], timingsMs=report['timings_ms'])
    if not report['completed'] or report['original_exe_loaded'] or report['unity_player_loaded']:
        return dict(row, status='worker_did_not_complete_independently')
    if report['accepted_steps'] != len(plan['steps']):
        return dict(row, status='input_coverage_mismatch', acceptedSteps=report['accepted_steps'])

    comparison = output / 'compare.json'
    diff_command = [sys.executable, str(TOOLS / 'compare-frame-reference.py'), str(reference), str(output),
                    '--output', str(comparison), '--stride', stride, '--fields', *fields]
    with (output / 'comparison.log').open('xb') as log:
        result = subprocess.run(diff_command, stdout=log, stderr=subprocess.STDOUT)
    if not comparison.is_file():
        return dict(row, status='comparison_failed', comparisonExitCode=result.returncode)
    evidence = read(comparison)
    matched = result.returncode == 0 and evidence['same_observed_state']
    return dict(row, status='observed_match' if matched else 'observed_mismatch',
                observedEquivalent=matched, comparison=evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--references', type=Path, required=True)
    parser.add_argument('--runtime', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage', action='append', help='Select one or more stage IDs')
    parser.add_argument('--workers', type=int, default=1, help='Explicit independent process limit; no shared native state')
    parser.add_argument('--timeout-seconds', type=int, default=120)
    args = parser.parse_args()
    rows = [json.loads(line) for line in (args.references / 'results.jsonl').read_text(encoding='utf-8-sig').splitlines()]
    ids = [row['stageId'] for row in rows]
    if any(not re.fullmatch(r'[0-9]+', stage) for stage in ids) or len(ids) != len(set(ids)):
        parser.error('Expected unique numeric stage IDs')
    if args.stage and not set(args.stage) <= set(ids):
        parser.error('Selected stage missing from the reference suite')
    if args.workers < 1:
        parser.error('Worker count must be positive')
    selected = [source for source in rows if not args.stage or source['stageId'] in args.stage]
    args.output.mkdir(parents=True, exist_ok=False)

    def run(source):
        try:
            return run_stage(source, args)
        except (OSError, ValueError, KeyError) as error:
            return dict(stageId=source['stageId'], group=source['group'], status='invalid_inputs',
                        observedEquivalent=False, error=str(error))

    passed = True
    with ThreadPoolExecutor(max_workers=args.workers) as pool, (args.output / 'results.jsonl').open('x', encoding='utf-8') as log:
        for result in pool.map(run, selected):
            line = json.dumps(result)
            log.write(line + '\n')
            log.flush()
            print(line, flush=True)
            passed &= result['observedEquivalent']
    return 0 if selected and passed else 1


if __name__ == '__main__':
    sys.exit(main())
