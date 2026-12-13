"""Recheck raw native results, then retain only timing, fingerprints and counts."""
import argparse
from collections import defaultdict
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from statistics import median
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE / 'evidence' / 'r41-series.json'
LAYOUT = {
    'baseline': (4, 'both host host both'),
    'compare': (5, 'both r41 r41 both r41 both both r41'),
    'confirm': (6, 'r41 both both r41 both r41 r41 both'),
}
HASHES = ('checkpoints_sha256', 'inputs_sha256', 'casts_sha256')


def require(test, msg):
    if not test:
        raise ValueError(msg)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def collect(directory, r40, r41):
    spec = importlib.util.spec_from_file_location('series', HERE / 'benchmark-update-series.py')
    series = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(series)
    data = dict(libraries={'both': digest(r40), 'r41': digest(r41)}, runs={})
    for label in LAYOUT:
        d = directory / label
        obj = read(d / 'series.json')
        args = SimpleNamespace(cpu=obj['cpu_index'], seed=obj['seed'], checkpoint=obj['checkpoint'],
                               frames=7200, casts=52)
        for i, job in enumerate(obj['jobs'], 1):
            name = '%02d-%s' % (i, job['group'])
            folder = d / name
            hashes = sorted((Path(f['path']).name, f['sha256']) for f in read(folder / 'manifest.json'))
            libs = {n: h for n, h in hashes if n.endswith(('.dat', '.dll'))}
            require(libs == job['libraries'], 'Loaded libraries drift')
            require(series.digest(json.dumps(hashes).encode()) == job['files_sha256'], 'Manifest mismatch')
            for k, row in enumerate(job['rows']):
                run = folder / ('run-%03d' % (k+1))
                require(series.sample(run, args, k) == row, 'Raw evidence mismatch')
        data['runs'][label] = obj
    return data


def validate(data):
    reference = read(HERE / 'evidence' / 'r40-series.json')['timing']['confirm']['jobs'][0]['rows'][0]
    require(set(data['runs']) == set(LAYOUT), 'Incomplete R41 evidence')
    require(data['libraries']['both'] != data['libraries']['r41'], 'Identical images')
    common = None
    first = None
    stats = {}
    for label, (repeat, order) in LAYOUT.items():
        obj = data['runs'][label]
        require(obj['cpu_index'] == 10 and obj['seed'] == 371 and obj['checkpoint'] == 600 and not obj['rich'],
                'Configuration mismatch')
        require(obj['plan_sha256'] == digest(HERE / 'examples/geburah-torment-best-axis.json'), 'Axis mismatch')
        if first is None:
            first = obj['fixture_sha256']
        require(obj['fixture_sha256'] == first, 'Fixture drift')
        require(obj['order'] == order.split() == [x['group'] for x in obj['jobs']], 'Unbalanced order')
        require(obj['repeat'] == repeat, 'Wrong repeats')
        arms = defaultdict(list)
        processes = []
        for job in obj['jobs']:
            key = job['group']
            opt = job['options']
            require(opt.count('--experimental-passive-scan') == 1, 'Missing or duplicate passive scan')
            require(('--experimental-fast-observation' in opt) == (key != 'host'), 'Wrong mode')
            name = opt[opt.index('--experimental-passive-scan')+1]
            loaded = job['libraries'].copy()
            lib = loaded.pop(name)
            if key in data['libraries']:
                require(lib == data['libraries'][key], 'Different helper loaded')
            if common is None:
                common = loaded
            require(loaded == common and 'GameAssembly.dll' in loaded, 'Other dependencies changed')
            require(len(job['rows']) == repeat, 'Missing sample')
            for i, r in enumerate(job['rows']):
                require(r['warm'] == (i != 0) and r['standalone'] and r['worker_mask'] == 1024, 'Bad sample')
                require(r['updates'] == 7200 and r['accepted'] == 52 and r['frames_logged'] == 13, 'Bad run')
                require(r['metadata']['fast'] == (key != 'host'), 'Wrong observation plan')
                require(r['polling']['indexed'] > 0 and r['polling']['fallback'] == 0, 'Polling fallback')
                require(all(r[h] == reference[h] for h in HASHES), 'Mismatch with frozen R40')
                require(math.isfinite(r['total_ms']) and 0 < r['host_compute_ms'] <= r['observed_ms']
                        and r['gc_ms'] >= 0 and r['observed_ms'] + r['gc_ms'] == r['total_ms'], 'Invalid time')
                if i:
                    arms[key].append(r)
            processes.append((key, median(r['total_ms'] for r in job['rows'][1:])))
        sums = {}
        for key, rows in arms.items():
            times = [r['total_ms'] for r in rows]
            sums[key] = dict(n=len(times), median=median(times), minimum=min(times), maximum=max(times))
        require(sums == obj['warm_ms'], 'Summary mismatch')
        ctrl, test = ('host', 'both') if label == 'baseline' else ('both', 'r41')
        pairs = [dict(processes[i:i+2]) for i in range(0, len(processes), 2)]
        delta = [p[ctrl]-p[test] for p in pairs]
        stats[label] = dict(samples=sums, reduction_pct=100*(1-sums[test]['median']/sums[ctrl]['median']),
                            paired_savings_ms=delta, paired_wins=sum(d>0 for d in delta),
                            median_compute_ms={k: median(r['host_compute_ms'] for r in v) for k,v in arms.items()})
    return stats


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--results', type=Path)
    p.add_argument('--r40', type=Path)
    p.add_argument('--r41', type=Path)
    p.add_argument('--evidence', type=Path, default=EVIDENCE)
    args = p.parse_args()
    if args.results and not (args.r40 and args.r41):
        p.error('Pass --r40 and --r41 with --results')
    data = collect(args.results, args.r40, args.r41) if args.results else read(args.evidence)
    result = validate(data)
    if args.results:
        data['summary'] = result
        args.evidence.write_text(json.dumps(data, separators=(',', ':'), allow_nan=False)+'\n', encoding='utf-8')
    require(data['summary'] == result, 'Derived values changed')
    print(json.dumps(result, indent=2))
