"""Audit the explicit R69 late timer build against the original native runs."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics

from audit_control_series import HERE, TOKEN, read, stats, digest, score_native_result
from native_timers_r69 import check

R67=runpy.run_path(str(HERE/'summarize-r67.py'))
R68=runpy.run_path(str(HERE/'summarize-r68.py'))
TRIAL=runpy.run_path(str(HERE/'run-timers-r69.py'))
ORDERS=TRIAL['ORDERS']
EVIDENCE=HERE/'evidence/r69-timers.json'
MODES=('shadow','trace','fast')


def diagnostic(run,mode,ref):
    r=read(run/'report.json')
    assert r['completed'] and r['updates']==ref['frames'] and r['accepted_steps']==ref['casts']
    assert r['worker_affinity_mask']==256 and r['timing_is_diagnostic']==(mode!='fast')
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    with gzip.open(run/'checkpoints.jsonl.gz','rb') as f:
        states=hashlib.file_digest(f,'sha256').hexdigest()
    casts=hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()
    data=dict(token=[states,digest(run/'inputs.jsonl'),casts],report=digest(run/'report.json'),
              warm=r['reused_data'],condition=r.get('conditions_r68'),trace=r['steps_trace_r54'])
    for k in R67['FIELDS']: data[k]=r[k]
    if mode!='fast':
        path=run/'coroutine-boundaries.bin'
        assert digest(path)==data['trace']['digest'] and path.stat().st_size==data['trace']['boundaries']*8
    return data


def measure_cpu(root):
    base=root/'cpu'
    info=read(base/'summary.json')
    assert info['probe_sha256']==digest(base/'sample.dll')
    assert info['cpu']==8 and info['diagnostic'] and len(info['per_run'])==15
    rows=[]
    for i,item in enumerate(info['per_run']):
        d=base/'diag'/f'run-{i+1:03}'
        path=d/'cpu-paths.json'
        row=R68['details'](d,True)
        row.update(paths=digest(path),phase=R68['R66']['phase_counts'](path),
                   native=item['native'],host=item['host'])
        assert row['paths']==item['paths_sha256']
        rows.append(row)
    return dict(probe=info['probe_sha256'],previous=digest(R68['EVIDENCE']),rows=rows)


def check_cpu(data,prev,pinned,enabled):
    from collections import Counter
    assert data['previous']==digest(R68['EVIDENCE']) and len(data['probe'])==64
    fixed=prev['series']['compare']['jobs'][0]['constants']
    assert len(data['rows'])==15
    phases=Counter()
    for i,row in enumerate(data['rows']):
        assert row['warm']==bool(i) and row['profile'] and not row['condition']
        assert row['steps_r54']==enabled and row['token']==[fixed[k] for k in TOKEN]
        for key in ('marks_r55','control_r60','query_r51','filters_r58'):
            assert row[key]==fixed[key]
        R67['check_stack'](row,pinned,fixed['pools_r59'])
        assert len(row['paths'])==64 and sum(row['phase'].values())==row['native']>0
        assert all(type(n) is int and n>0 for n in row['phase'].values())
        if i: phases.update(row['phase'])
    old=read(R68['EVIDENCE'])['computed']['probes']['cpu']['cpu/diag']['phase']
    # Keys include the allocation intersection used by the R66 classifier.
    return dict(old=sum(v[0] for v in old.values()),late_old=old['late'][0],
                total=sum(phases.values()),late=sum(v for k,v in phases.items() if k.split('+')[0]=='late'),
                phases=dict(phases))


def gather(root):
    prev,pinned=R67['reference']()
    cases=prev['eq']['cases']
    data=dict(reference=digest(R67['EVIDENCE']),libraries=pinned,
              helpers={m:digest(root/'pilot'/(m+'.dll')) for m in MODES},
              eq=[],jobs=[],runs=[],search=[],cpu=measure_cpu(root))
    for ref in cases:
        seed=str(ref['seed'])
        d=root/'replay'/seed
        assert not read(d/'report.json').get('conditions_r68')
        data['eq'].append(R67['gather_trace'](d,ref))
        if seed=='371':
            for n in range(1,4):
                data['runs'].append({m:diagnostic(root/'pilot'/m/f'run-{n:03}',m,ref) for m in MODES})
        else:
            data['runs'].append({m:diagnostic(root/'extra'/(seed+'-'+m),m,ref) for m in MODES[:2]})
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            job=R67['gather_job'](root,i,j,arm,cases[0]['score_inputs'])
            for n in range(1,8):
                assert not read(root/f'{i}-{j}-{arm}/run-{n:03}/report.json').get('conditions_r68')
            data['jobs'].append(job)
    for ref in prev['search']:
        folder=root/'search-timers'/f"candidate-{ref['id']:06}-seed-{ref['seed']}"
        assert not read(folder/'report.json').get('conditions_r68')
        data['search'].append(R67['gather_search'](folder,ref))
    return data


def counters(row,shadow):
    trace=row['trace']
    info=row['steps_r54']['timers']
    assert info['shadow']==shadow
    c=check(info['counts'])
    for i,k in enumerate(('update','late')):
        phase=trace['steps'][k]
        assert all(type(v) is int and v>=0 for v in phase.values())
        assert not phase['wrong'] and sum(pair[i] for pair in trace['moves'].values())==phase['advanced']
    assert c['attempts']==trace['steps']['late']['advanced']
    assert c['first']<=trace['moves'].get('0x995ad60',[0,0])[1]
    assert c['second']<=trace['moves'].get('0x995af60',[0,0])[1]
    assert trace['boundaries']>0 and len(trace['digest'])==64
    return c


def diagnostic_check(data,prev,pinned):
    runs=data['runs']
    cases=prev['eq']['cases']
    fixed=prev['series']['compare']['jobs'][0]['constants']
    result=[]
    for i,(run,ref) in enumerate(zip(runs,[cases[0]]*3+cases[1:],strict=True)):
        assert set(run)==set(MODES if i<3 else MODES[:2])
        expected=fixed if i<3 else ref
        token=([fixed[k] for k in TOKEN] if i<3 else
               [ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],ref['accepted_casts_sha256']])
        for mode,row in run.items():
            assert not row['condition'] and row['warm']==(i in (1,2)) and row['token']==token
            for key in ('marks_r55','control_r60','query_r51','filters_r58'):
                assert row[key]==expected[key],key
            R67['check_stack'](row,pinned,expected['pools_r59'])
            lib=row['steps_r54']
            assert lib['sha256']==data['helpers'][mode] and lib['diagnostic']==(mode!='fast')
            if mode=='fast': assert row['trace'] is None and 'timers' not in lib
        old=run['shadow']
        new=run['trace']
        assert old['trace']==new['trace']
        c=counters(old,True)
        assert c==counters(new,False)
        if i<3:
            assert min(c['first'],c['second'],c['fallback'],c['terminal'])>0
            assert new['trace']['boundaries']==28802
        result.append(dict(seed=ref['seed'],boundaries=new['trace']['boundaries'],**c))
    assert result[1]==result[2]
    return result


def verify(data):
    prev,pinned=R67['reference']()
    assert data['reference']==digest(R67['EVIDENCE']) and data['libraries']==pinned
    helpers=data['helpers']
    assert set(helpers)==set(MODES) and len(set(helpers.values()))==3
    assert all(len(v)==64 for v in helpers.values())
    enabled=dict(sha256=helpers['fast'],diagnostic=False)
    result=dict(scores={},processes=[],blocks=[],runs=diagnostic_check(data,prev,pinned),
                cpu=check_cpu(data['cpu'],prev,pinned,enabled))
    for row,ref in zip(data['eq'],prev['eq']['cases'],strict=True):
        score=R67['validate_trace'](row,dict(ref,steps_r54=enabled),pinned)
        assert score==prev['computed'][str(row['seed'])]
        result['scores'][str(row['seed'])]=score
    assert len(data['jobs'])==16
    warm=defaultdict(list)
    cold=defaultdict(list)
    direct=[]
    for i,order in enumerate(ORDERS):
        group=defaultdict(list)
        for j,arm in enumerate(order):
            job=data['jobs'][i*4+j]
            steps=enabled if arm=='D' else None
            rows=R67['validate_job'](job,i,j,arm,prev,pinned,steps=steps)
            cold[arm].append(rows[0]['total_ms'])
            warm[arm].extend(rows[1:])
            group[arm].extend(rows[1:])
            if 'C' in order and arm=='D': direct.extend(rows[1:])
            result['processes'].append([arm,round(rows[0]['total_ms'],4),stats(rows[1:])['total_ms']])
        assert all(len(v)==12 for v in group.values())
        result['blocks'].append({k:stats(v)['total_ms'] for k,v in group.items()})
    assert [len(warm[k]) for k in 'ACD']==[24,24,48] and len(direct)==24
    result['direct']=stats(direct)
    result['warm']={key:stats(v) for key,v in warm.items()}
    result['cold']={key:round(statistics.median(v),4) for key,v in cold.items()}
    result['delta_pct']=round(100*(1-result['direct']['total_ms']/result['warm']['C']['total_ms']),3)
    result['overhead']=round(statistics.median(r['total_ms']-r['host_compute_ms'] for r in warm['D']),4)
    assert len(data['search'])==12
    for row,ref in zip(data['search'],prev['search'],strict=True):
        assert row['steps_r54']==enabled
        orig,control,old=ref['reports']
        assert row['mask']==1024 and row['warm']==orig['warm']
        assert row['checks']==orig['checks']==control['checks']==old['checks']
        for key in ('id','seed','frames','casts','valid','rejections'): assert row[key]==ref[key]
        for key,src in (('marks_r55','marks'),('query_r51','query'),
                        ('filters_r58','filters'),('control_r60','control')):
            assert row[key]==old[src]
        assert row['fitness']==ref['score'][0]
        assert ref['score']==list(score_native_result(ref['final'],ref['valid'],'raid-progress',ref['boss']))
        R67['check_stack'](row,pinned,old['pools'])
        assert min(row['observed'],row['gc'])>0
    result['valid']=sum(r['valid'] for r in data['search'])
    result['casts']=sum(r['casts'] for r in data['search'])
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=gather(args.results)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
