"""Standalone audit of pinned R40 latency and independent search replay."""
import argparse
import hashlib
import json
import statistics as stats
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDIES = ('base', 'factorial', 'confirm', 'final-cli')
MATCH = ('checkpoints_sha256', 'inputs_sha256', 'casts_sha256')


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def fingerprint(value):
    return digest(json.dumps(value, sort_keys=True, allow_nan=False).encode())


def passive_hash(r):
    node = r['update_optimization']
    while isinstance(node, dict):
        if node.get('name') == 'direct_native_passive_entry_scan':
            return node['helper_sha256']
        node = node.get('other_optimizations')
    raise ValueError('Missing passive scan in worker report')


def attach_reports(base, groups):
    for study, series in groups.items():
        for number, job in enumerate(series['jobs'], 1):
            root = base / study / ('%02d-%s' % (number, job['group']))
            for i, row in enumerate(job['rows'], 1):
                raw = (root / ('run-%03d' % i) / 'report.json').read_bytes()
                check(digest(raw) == row['report_sha256'], 'Wrong worker report')
                r = json.loads(raw)
                check(r['observation_metadata'] == row['metadata'], 'Wrong observation metadata')
                check(r['timings_ms']['battle_with_observation'] == row['observed_ms'], 'Wrong measured time')
                row['passive_sha256'] = passive_hash(r)


def search_pairs(base):
    result = []
    workers = {}
    for i in range(2):
        reports, traces, scores, requests = [], [], [], []
        for name in ('native', 'both'):
            folder = base / ('search-' + name) / ('candidate-%06d' % i)
            r = read(folder / 'report.json')
            check(r['completed'] and r['battle_executed'] and not r['original_exe_loaded']
                  and not r['unity_player_loaded'], 'Unexpected search backend')
            check(r['reused_data'] == (i > 0) and r['worker_pid'] == workers.setdefault(name, r['worker_pid']),
                  'Search worker changed')
            check(r['observation_metadata']['fast'] == (name == 'both'), 'Search arm mismatch')
            check((r['update_optimization'] is None) == (name == 'native'), 'Unexpected Update path')
            req = read(folder / 'request.json')
            check(req['update_profile'] == name, 'Wrong search request')
            requests.append({k: req[k] for k in ('seed', 'objective', 'genome', 'checkpoint', 'engine')})
            score = read(folder / 'result.json')
            scores.append({k: v for k, v in score.items() if k not in ('output', 'pid', 'interval_ns', 'wall_seconds')})
            reports.append(r)
            traces.append({f: digest((folder / (f + '.jsonl')).read_bytes())
                           for f in ('checkpoints', 'program-events')})
        check(traces[0] == traces[1], 'Different program or state log')
        a, b = reports
        for field in ('updates', 'inputs', 'casts', 'native_controls', 'final', 'search_program'):
            check(a[field] == b[field], 'Different ' + field)
        check(requests[0] == requests[1] and scores[0] == scores[1], 'Different request or result')
        result.append(dict(seed=requests[0]['seed'], updates=a['updates'], objective=requests[0]['objective'],
                           score=scores[0], passive_sha256=passive_hash(b),
                           input_sha256=fingerprint(a['inputs']), final_sha256=fingerprint(a['final']),
                           logs=traces[0], casts=a['casts'], program=a['search_program']))
    return result


def compare(data):
    reference = None
    output = {}
    expected = {'base': (4, 4), 'factorial': (16, 4), 'confirm': (8, 5), 'final-cli': (2, 2)}
    for study in STUDIES:
        series = data[study]
        check((len(series['jobs']), series['repeat']) == expected[study], 'Incomplete experiment')
        check(series['seed'] == 371 and series['checkpoint'] == 600 and not series['rich'], 'Bad scenario')
        check(series['order'] == [job['group'] for job in series['jobs']], 'Order mismatch')
        groups = {}
        for job in series['jobs']:
            arm = job['group']
            flags = job['options']
            library = flags[flags.index('--experimental-passive-scan') + 1]
            check(arm in ('host', 'observe', 'both', 'passive', 'legacy'), 'Unknown arm')
            rows = job['rows']
            check(len(rows) == series['repeat'], 'Bad repeat count')
            for i, row in enumerate(rows):
                check(job['libraries'][library] == row['passive_sha256'], 'Report/manifest mismatch')
                check(row['worker_mask'] == 1 << series['cpu_index'] == 1024, 'Not pinned to CPU 10')
                check(row['standalone'] and row['warm'] == bool(i), 'Runtime or classification mismatch')
                check((row['updates'], row['accepted'], row['frames_logged']) == (7200, 52, 13), 'Bad round')
                check(row['metadata'].get('fast', False) == (arm in ('observe', 'both')), 'Wrong observations')
                check(row['observed_ms'] + row['gc_ms'] == row['total_ms'], 'Missing maintenance time')
                identity = (series['plan_sha256'], series['fixture_sha256'], *(row[k] for k in MATCH))
                if reference is None:
                    reference = identity
                check(reference == identity, 'Observation, input, casts, fixture or plan changed')
            groups.setdefault(arm, []).extend(rows[1:])
        report = {}
        for arm, rows in groups.items():
            samples = [r['total_ms'] for r in rows]
            total = stats.median(samples)
            check(total == series['warm_ms'][arm]['median'], 'Median drift')
            report[arm] = dict(n=len(rows), median_ms=total, minimum_ms=min(samples), maximum_ms=max(samples),
                               compute_with_controls_ms=stats.median(r['host_compute_ms'] for r in rows),
                               remaining_ms=stats.median(r['total_ms'] - r['host_compute_ms'] for r in rows),
                               target_factor=total / 50)
        if study in ('factorial', 'confirm'):
            count = 4 if study == 'factorial' else 2
            savings = []
            for i in range(0, len(series['jobs']), count):
                block = series['jobs'][i:i + count]
                values = {j['group']: stats.median(r['total_ms'] for r in j['rows'][1:]) for j in block}
                check(set(values) == set(groups) and len(values) == count, 'Incomplete comparison block')
                savings.append(values['host'] - values['both'])
            report['comparison'] = dict(host_minus_both_by_block_ms=savings, positive_blocks=sum(x > 0 for x in savings),
                pct_reduction=100 * (1 - report['both']['median_ms'] / report['host']['median_ms']))
        output[study] = report
    return output


def validate(data):
    check(compare(data['timing']) == data['summary'], 'Summary mismatch')
    signatures = {}
    for series in data['timing'].values():
        for job in series['jobs']:
            accelerated = job['group'] in ('passive', 'both')
            for row in job['rows']:
                check(signatures.setdefault(accelerated, row['passive_sha256']) == row['passive_sha256'],
                      'Passive library changed within an arm')
    check(signatures[True] != signatures[False], 'Passive ablation was not applied')
    check(len(data['search']) == 2, 'Expected two search programs')
    for i, trial in enumerate(data['search']):
        score = trial['score']
        check(trial['passive_sha256'] == signatures[True], 'Wrong search helper')
        check(trial['objective'] == 'raid-progress' and trial['seed'] == score['seed'] == 609
              and trial['program']['valid'] and score['valid'] and score['id'] == i, 'Invalid search run')
        check(trial['program']['genome'] == score['genome'] and trial['updates'] == score['frame']
              and trial['program']['expandedAxis'] == score['expandedAxis'], 'Search score mismatch')
        check(len(trial['casts']) == score['casts'] == len(score['expandedAxis']['slots']), 'Incomplete axis')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results', type=Path, help='Rebuild evidence from base, factorial, confirm, final-cli and search-*')
    p.add_argument('--evidence', type=Path, default=HERE / 'evidence/r40-series.json')
    a = p.parse_args()
    if a.results:
        groups = {s: read(a.results / s / 'series.json') for s in STUDIES}
        attach_reports(a.results, groups)
        data = dict(timing=groups, summary=compare(groups), search=search_pairs(a.results))
        validate(data)
        with a.evidence.open('x', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.write('\n')
    data = read(a.evidence)
    validate(data)
    print(json.dumps(data['summary'], indent=2))


if __name__ == '__main__':
    main()
