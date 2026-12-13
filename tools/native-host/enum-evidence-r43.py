"""Compact proof and timing rows, without absolute paths or client assets."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def collect(root):
    p = root / 'proof.json'
    proof = read(p)
    case, = proof['cases']
    assert proof['matched'] and not proof['errors'] and case['matched']
    assert case['scope'] == 'every_frame' and case['matched_pairs'] == 7201 and case['stride'] == 1
    for key in ('baseline', 'candidate'):
        case[key].pop('path')
        assert case[key]['seed'] == 371
    shadow = []
    for i in (1, 2):
        sample = root / 'diagnose' / f'run-{i:03}' / 'report.json'
        e = read(sample)['observation_metadata']['enums']
        assert e['shadow'] and e['hits'] == e['checked'] > 0 and not e['fallback']
        shadow.append(dict(counts=e, sha256=digest(sample)))
    eq = read(root / 'eq' / 'report.json')['observation_metadata']['enums']
    assert eq['hits'] > 0 and not eq['fallback'] and not eq['shadow']
    data = dict(equivalence=case, proof=digest(p), full_counts=eq, shadow=shadow, batches={}, totals={})
    for stride, baseline in ((600, 'both'), (30, 'history')):
        groups = defaultdict(list)
        identities = set()
        for tag in ('hot', 'confirm'):
            name = tag + str(stride)
            src = root / name / 'series.json'
            s = read(src)
            assert s['seed'] == 371 and s['cpu_index'] == 10 and s['checkpoint'] == stride
            assert sorted(s['order']) == sorted([baseline, 'enums'] * 2)
            assert len(s['jobs']) == 4
            out = dict(sha256=digest(src), order=s['order'], plan=s['plan_sha256'], fixture=s['fixture_sha256'],
                       warm_ms=s['warm_ms'], jobs=[])
            for job, group in zip(s['jobs'], s['order']):
                assert job['group'] == group
                batch = []
                for i, r in enumerate(job['rows']):
                    assert r['warm'] == (i > 0) and r['worker_mask'] == 1024 and r['standalone']
                    assert r['updates'] == 7200 and r['accepted'] == 52 and r['frames_logged'] == 1+7200//stride
                    identities.add(tuple(r[k+'_sha256'] for k in ('casts','checkpoints','inputs')) + (out['plan'],out['fixture']))
                    counts = r['metadata'].get('enums')
                    if group == 'enums':
                        assert counts['hits'] and not counts['shadow'] and not counts['fallback']
                    else:
                        assert not counts
                    if i:
                        groups[group].append(r)
                    batch.append(dict(warm=r['warm'], report=r['report_sha256'], enums=counts,
                                      **{k:r[k] for k in ('host_compute_ms','observed_ms','gc_ms','total_ms')}))
                out['jobs'].append(dict(group=group, rows=batch))
            data['batches'][name] = out
        assert len(identities) == 1
        rollup = {g:dict(n=len(rows), **{k:round(median(r[k] for r in rows),3)
                  for k in ('total_ms','observed_ms','host_compute_ms','gc_ms')}) for g, rows in groups.items()}
        data['totals'][str(stride)] = dict(medians=rollup, hashes=dict(zip(('casts','checkpoints','inputs','plan','fixture'), identities.pop())))
        print(stride, rollup)
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('results', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    answer = collect(args.results)
    args.output.write_text(json.dumps(answer, indent=2, ensure_ascii=False) + '\n', encoding='utf8')
