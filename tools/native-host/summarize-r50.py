"""Join offline CPU samples to the first observed caller of each allocation callback.
No timing is inferred from allocation count or from overlapping call chains.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
R48 = runpy.run_path(str(HERE / 'summarize-r48.py'))
REF48 = HERE / 'evidence/r48-combined.json'
REF49 = HERE / 'evidence/r49-reader.json'
FILES = {'both': 'both', 'reader49': 'recheck'}
PHASES = R48['PHASES']
PATHS = R48['PATHS']
read = R48['read']
digest = R48['digest']


def parents(path):
    keys = Counter()
    for i,record in enumerate(read(REF48)['allocations'][1:],2):
        p = path / 'paths' / 'diag' / f'run-{i:03}' / 'allocation-paths.json'
        assert digest(p) == record['sample_hash']
        for _, stack in read(p):
            assert len(stack) >= 2 and stack[0] == '0x3a5cb0'
            keys[stack[1]] += 1
    return keys


def count(rows, alloc_keys):
    c = Counter()
    for module, pc, stack, n in rows:
        assert n > 0 and len(stack) <= 56
        hit = set(stack)
        c['samples'] += n
        if not stack:
            c['empty'] += n
        if PATHS['battle'] in hit:
            assert stack[-1] == PATHS['battle']
        outer = next((key for f in reversed(stack) for key,addrs in PHASES.items()
                      if f in addrs), 'unassigned')
        c['phase.'+outer] += n
        groups = [k for k,v in PATHS.items() if v in hit]
        for key in groups:
            c['path.'+key] += n
        if 'aura' in groups and 'find_targets' in groups:
            c['aura_and_find'] += n
        # The R45 bucket is sampled independently of function table coverage.
        dirty = module=='GameAssembly.dll' and pc=='0x46e0c0'
        if dirty:
            c['dirty_bucket'] += n
        if hit.intersection(alloc_keys):
            c['allocation_parent'] += n
            if dirty:
                c['dirty_in_parent'] += n
            c['allocation.'+outer] += n
            for key in groups:
                c['within.'+key] += n
    return c


def gather(root, old):
    callers = parents(old)
    result = dict(callers=callers, batches={}, refs=[digest(REF48),digest(REF49)])
    for arm, folder in FILES.items():
        p = root / folder
        batch = read(p / 'summary.json')
        assert batch['arm'] == arm and batch['diagnostic'] and batch['cpu'] == 8
        assert batch['probe_sha256'] == digest(p / 'sample.dll')
        for i,r in enumerate(batch['per_run'],1):
            run = p / 'diag' / f'run-{i:03}'
            path = run / 'cpu-paths.json'
            assert r['paths_sha256'] == digest(path)
            report = read(run / 'report.json')
            assert report['completed'] and report['timing_is_diagnostic']
            assert report['worker_affinity_mask'] == 256
            assert not report['original_exe_loaded'] and not report['unity_player_loaded']
            r['report_sha256'] = digest(run / 'report.json')
            r['counters'] = count(read(path), callers)
        result['batches'][arm] = batch
    return result


def check(data):
    assert data['refs'] == [digest(REF48),digest(REF49)]
    assert len(data['callers']) == 5 and sum(data['callers'].values()) == 21088
    ref = read(REF49)['series']['confirm']['jobs'][0]['rows'][0]
    assert set(data['batches']) == set(FILES)
    summary = {}
    for arm,b in data['batches'].items():
        assert b['arm']==arm and b['diagnostic'] and b['cpu']==8
        assert len(b['per_run'])==15
        counts=Counter()
        for i,r in enumerate(b['per_run']):
            assert r['warm']==(i>0)
            assert r['state']==ref['checkpoints_sha256'] and r['input_sha256']==ref['inputs_sha256']
            assert r['casts_sha256']==ref['casts_sha256']
            c=Counter(r['counters'])
            assert c['samples']==r['native']>0
            assert sum(n for k,n in c.items() if k.startswith('phase.'))==r['native']
            assert sum(n for k,n in c.items() if k.startswith('allocation.'))==c['allocation_parent']
            assert 0<=c['dirty_in_parent']<=min(c['dirty_bucket'],c['allocation_parent'])
            assert 0<=c['aura_and_find']<=min(c['path.aura'],c['path.find_targets'])
            for k in PATHS:
                assert 0<=c['within.'+k]<=min(c['path.'+k],c['allocation_parent'])
            if i:
                counts.update(c)
        n=counts['samples']
        assert n==b['native']['count']
        counts['aura_or_find']=counts['path.aura']+counts['path.find_targets']-counts['aura_and_find']
        counts['allocation_or_dirty']=counts['allocation_parent']+counts['dirty_bucket']-counts['dirty_in_parent']
        assert counts['aura_or_find']<=n and counts['allocation_or_dirty']<=n
        percentage={k:round(100*v/n,3) for k,v in counts.items()}
        summary[arm]=dict(counts=dict(counts),pct=percentage)
    return summary


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--r48',type=Path)
    p.add_argument('--write',type=Path)
    a=p.parse_args()
    if a.results:
        data=gather(a.results, a.r48 or a.results.parent/'r48-main')
        data['computed']=check(data)
        if a.write:
            a.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(HERE/'evidence/r50-cpu.json')
        assert data['computed']==check(data)
    for arm,row in data['computed'].items():
        print(arm,row['counts']['samples'],json.dumps(row['pct'],sort_keys=True))
