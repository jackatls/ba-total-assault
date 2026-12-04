"""Validate observed checkpoints before summarizing equal-budget loop benchmarks."""
import argparse
import gzip
import importlib.util
import json
from pathlib import Path
import statistics

spec = importlib.util.spec_from_file_location('comparison', Path(__file__).with_name('compare-checkpoints.py'))
comparison = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--reference', type=Path, required=True)
parser.add_argument('--runs', type=Path, nargs='+', required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
def open_trace(path):
    if path.suffix == '.gz':
        return gzip.open(path, 'rt', encoding='utf-8-sig')
    return path.open(encoding='utf-8-sig')


with open_trace(args.reference) as stream:
    reference = [json.loads(row) for row in stream]
by_frame = {row['battle']['CurrentFrame']: row for row in reference}
if len(by_frame) != len(reference):
    raise ValueError('Duplicate reference frames')
fields = ['battle', 'logicState', 'entities', 'summary', 'cards', 'skillUses']
engines = []
for directory in args.runs:
    process = json.loads((directory / 'process.json').read_text())
    if process['exit_hex'] != '0x0' or process['timeout']:
        raise ValueError('Failed benchmark process: ' + str(directory))
    results = []
    for run in sorted(directory.glob('run-*')):
        report = json.loads((run / 'report.json').read_text())
        if report.get('timing_is_diagnostic'):
            raise ValueError('Instrumented profiling run cannot enter performance benchmark')
        config = json.loads((run / 'configuration.json').read_text())
        trace = run / 'checkpoints.jsonl'
        if not trace.is_file():
            trace = trace.with_suffix('.jsonl.gz')
        with open_trace(trace) as stream:
            rows = [json.loads(line) for line in stream]
        end = reference[-1]['battle']['CurrentFrame']
        expected_frames = list(range(0, end + 1, config['checkpoint_frames']))
        if expected_frames[-1] != end:
            expected_frames.append(end)
        if [row['battle']['CurrentFrame'] for row in rows] != expected_frames:
            raise ValueError('Benchmark checkpoint coverage differs: ' + str(run))
        for row in rows:
            original = by_frame[row['battle']['CurrentFrame']]
            difference = comparison.first_difference({key: original[key] for key in fields}, {key: row[key] for key in fields})
            if difference:
                raise ValueError(str(run) + ': ' + json.dumps(difference))
        if not report['completed'] or report['accepted_steps'] != report['planned_steps']:
            raise ValueError('Incomplete benchmark: ' + str(run))
        timings = report['timings_ms']
        results.append(dict(run=run.name, reused_data=report['reused_data'], timings_ms=timings,
                            native_roots=report.get('native_roots'),
                            process_memory_bytes=report['process_memory_bytes'],
                            update_optimization=report.get('update_optimization'),
                            warm_total_ms=sum(timings[k] for k in ('load', 'initialize', 'battle_with_observation')),
                            same_observed_state=True, checkpoints=len(rows)))
    if not results:
        raise ValueError('No benchmark rounds')
    warm = [row for row in results if row['reused_data']]
    engines.append(dict(directory=str(directory), engine=report['loop'], rounds=results,
                        release_observation_roots=config.get('release_observation_roots', False),
                        api_cache=config.get('api_cache', False),
                        median_warm_compute_ms=statistics.median(row['timings_ms']['compute_with_host_calls'] for row in warm),
                        median_warm_battle_ms=statistics.median(row['timings_ms']['battle_with_observation'] for row in warm),
                        median_warm_total_ms=statistics.median(row['warm_total_ms'] for row in warm)))
result = dict(reference=str(args.reference), compared_fields=fields, engines=engines,
              complete_world_equivalence_verified=False, ui_equivalence_verified=False,
              parallel_instances_tested=False, snapshot_restore_used=False)
with args.output.open('x', encoding='utf-8') as output:
    json.dump(result, output, indent=2)
print(json.dumps([{k: v for k, v in row.items() if k != 'rounds'} for row in engines]))
