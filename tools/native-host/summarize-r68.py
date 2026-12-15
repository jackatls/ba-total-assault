"""Rebuild the combined R68 experiment, including raw trace and allocation comparisons."""
import argparse
import base64
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics
import struct
import zlib

from audit_control_series import HERE, TOKEN, read, samples, stats, digest, score_native_result
from native_conditions_r68 import check

R67=runpy.run_path(str(HERE/'summarize-r67.py'))
R66=runpy.run_path(str(HERE/'summarize-r66.py'))
TRIAL=runpy.run_path(str(HERE/'run-conditions-r68.py'))
ORDERS=TRIAL['ORDERS']
EVIDENCE=HERE/'evidence/r68-conditions.json'
LAYERS=(('MX.Core.Expressions.Domain.EvaluationVisitor',56),
        ('MX.Core.Expressions.FunctionArgs',40),
        ('MX.Core.Expressions.Expression[]',32),
        ('System.Boolean',17))
FRAME=struct.Struct('<4H')


def deleted(before,after):
    # Match the retained stream by frame, class and exact payload. No attempt
    # to distinguish equal repeated objects by their heap addresses.
    after=iter(after)
    target=next(after,None)
    removed=Counter()
    for event in before:
        if event==target:
            target=next(after,None)
        else:
            assert 1<=event[0]<=7200 and event[1:] in LAYERS,event
            removed[event[0],LAYERS.index(event[1:])]+=1
    assert target is None
    raw=b''.join(FRAME.pack(*(removed[f,i] for i in range(4))) for f in range(1,7201))
    return dict(encoded=base64.b64encode(zlib.compress(raw,9)).decode('ascii'),
                sha256=hashlib.sha256(raw).hexdigest())


def difference(data,old,new,c):
    raw=zlib.decompress(base64.b64decode(data['encoded'],validate=True))
    assert len(raw)==7200*FRAME.size and hashlib.sha256(raw).hexdigest()==data['sha256']
    rows=list(FRAME.iter_unpack(raw))
    totals=list(map(sum,zip(*rows)))
    # One visitor per root, one argument object and two arrays per function,
    # Boolean boxes only for child comparisons actually evaluated.
    assert totals==[c['checked'],c['callbacks'],2*c['callbacks'],c['callbacks']-c['simple']],totals
    assert all(a<=b<=2*a and d==2*b and 0<=e<=b for a,b,d,e in rows)
    n=sum(totals)
    payload=sum(x*size for x,(_,size) in zip(totals,LAYERS,strict=True))
    assert old['frames']==new['frames']==7200
    assert old['total']-new['total']==n and old['payload']-new['payload']==payload
    return dict(count=n,bytes=payload,types=totals,frames=sum(any(r) for r in rows))


def token(run,r):
    with gzip.open(run/'checkpoints.jsonl.gz','rb') as f:
        states=hashlib.file_digest(f,'sha256').hexdigest()
    casts=hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()
    return [states,digest(run/'inputs.jsonl'),casts]


def details(run,diagnostic):
    r=read(run/'report.json')
    assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52
    assert r['worker_affinity_mask']==256 and r['timing_is_diagnostic']==diagnostic
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    data=dict(token=token(run,r),report=digest(run/'report.json'),warm=r['reused_data'],
              condition=r.get('conditions_r68'),profile=diagnostic)
    for k in R67['FIELDS']: data[k]=r[k]
    return data


def covered(path):
    # Sampling can miss the parent when a helper is not unwindable. Include
    # its own leaf once, never charge unrelated descendants on speculation.
    count=Counter()
    for mod,pc,stack,n in read(path):
        count['samples']+=n
        hit=set(stack)
        caller='0x15c5680' in hit
        handler='0x15c6e10' in hit
        if caller: count['caller']+=n
        if handler: count['handler']+=n
        if '0x122a7f0' in hit: count['eval']+=n
        if '0x12362d0' in hit: count['function']+=n
        if mod=='conditions68.dll': count['helper']+=n
        if caller or handler or mod=='conditions68.dll': count['union']+=n
    return dict(count)


def gather_probes(root):
    out=dict(elided=[],runs={},tools={},edges=read(root/'edges.json'))
    variant=root/'candidate'
    groups=[(root/'shadow',3),(root/'fast',3),(root/'calls/diag',3)]
    for base,arms in [(root,('control60','combined67')),(variant,('combined67','conditions68'))]:
        for arm in arms: groups.append((base/'ticks'/arm,5))
        for name,count in [('cpu',15),('census',3)]:
            groups.append((base/name/'diag',count))
            file=base/name/('sample.dll' if name=='cpu' else 'alloc.dll')
            out['tools'][file.relative_to(root).as_posix()]=digest(file)
    for folder,count in groups:
        key=folder.relative_to(root).as_posix()
        rows=[]
        for i in range(count):
            run=folder/f'run-{i+1:03}'
            r=read(run/'report.json')
            row=details(run,key!='fast')
            if 'ticks/' in key:
                row.update(ticks=r['profile_tsc_buckets'],phases=r['host_phase_ns'],
                           gc=read(run/'native-gc.json')['maintenance_ms'])
            if key.endswith('cpu/diag'):
                path=run/'cpu-paths.json'
                row.update(paths=digest(path),cost=R66['cost_split'](path,True),hits=covered(path),
                           phase=R66['phase_counts'](path),coverage=R66['budget'](path))
                meta=read(folder.parent/'summary.json')['per_run'][i]
                assert row['paths']==meta['paths_sha256'] and sum(row['cost'].values())==meta['native']
            if key=='calls/diag':
                path=run/'allocation-paths.json'
                row.update(paths=digest(path),cost=R66['cost_split'](path,False),
                           classes=R66['allocations'](run)['classes'])
            if key.endswith('census/diag'):
                row['events']=R66['R60']['R59']['census'](run)
            rows.append(row)
        out['runs'][key]=rows
    for i in (1,2,3):
        rel=f'census/diag/run-{i:03}'
        out['elided'].append(deleted(R66['stream'](root/rel),R66['stream'](variant/rel)))
    out['extra']={str(seed):R66['shadow'](root/'extra'/str(seed),'conditions_r68')
                  for seed in (609,932,314159)}
    return out


def gather(root):
    prev,pinned=R67['reference']()
    data=dict(reference=digest(R67['EVIDENCE']),libraries=pinned,
              timed=digest(root/'live/conditions68.dll'),trace=digest(root/'live/trace68.dll'),
              eq=[],jobs=[],search=[],probes=gather_probes(root))
    for ref in prev['eq']['cases']:
        d=root/'replay'/str(ref['seed'])
        row=R67['gather_trace'](d,ref)
        row['condition']=read(d/'report.json')['conditions_r68']
        data['eq'].append(row)
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            for n in range(7):
                r=read(root/f'{i}-{j}-{arm}/run-{n+1:03}/report.json')
                if n==0: job['condition']=r['conditions_r68']
                assert r['conditions_r68']==job['condition']
            data['jobs'].append(job)
    for ref in prev['search']:
        run=root/f"search-conditions/candidate-{ref['id']:06}-seed-{ref['seed']}"
        row=R67['gather_search'](run,ref,'conditions68')
        row['condition']=read(run/'report.json')['conditions_r68']
        data['search'].append(row)
    return data


def verify_probes(probes,prev,pinned,enabled,trace):
    runs=probes['runs']
    assert probes['edges']==dict(comparisons=18,calls=6,rejections=6)
    assert len(probes['tools'])==4 and all(len(h)==64 for h in probes['tools'].values())
    expected=prev['series']['compare']['jobs'][0]['constants']
    control=prev['series']['isolate']['jobs'][0]['constants']
    keys={'shadow':3,'fast':3,'calls/diag':3,'ticks/control60':5,
          'ticks/combined67':5,'candidate/ticks/combined67':5,'candidate/ticks/conditions68':5,
          'cpu/diag':15,'candidate/cpu/diag':15,'census/diag':3,'candidate/census/diag':3}
    assert set(runs)==set(keys)
    out=dict(times={},cpu={},work=[],deletions=[])
    for name,rows in runs.items():
        assert len(rows)==keys[name]
        use_new=name=='fast' or (name.startswith('candidate/') and not name.endswith('combined67'))
        times=defaultdict(list)
        cost=Counter()
        phases=Counter()
        hits=Counter()
        families=Counter()
        for i,row in enumerate(rows):
            assert row['warm']==bool(i) and row['profile']==(name!='fast')
            assert row['token']==[expected[k] for k in TOKEN]
            for key in ('marks_r55','control_r60','steps_r54','filters_r58','query_r51'):
                assert row[key]==expected[key],key
            if name=='ticks/control60':
                assert row['pools_r59']==control['pools_r59']
                assert not any(row[k] for k in (*R67['PROFILES'],'hash_r47'))
            else:
                R67['check_stack'](row,pinned,expected['pools_r59'])
            if name=='shadow':
                helper=row['condition']
                assert helper['diagnostic'] and helper['sha256']==trace
                c=check(helper['counts'])
                assert min(c['simple'],c['logical'],c['skipped'],c['positive'])>0
                out['work'].append(c)
            else:
                assert row['condition']==(enabled if use_new else None)
            if 'ticks/' in name:
                counts={k:v[0] for k,v in row['phases'].items()}
                assert counts==dict(submit=52,poll=137,update=148,checkpoint=13,release=13,
                                    encode=13,input_log=52,memory=12,teardown=1)
                measured={k:v[1]/1e6 for k,v in row['phases'].items()}
                ticks=row['ticks']
                assert set(ticks)=={'state_ticks','update_ticks','pop_ticks'} and min(ticks.values())>0
                measured.update(gc=row['gc'],update_pct=100*ticks['update_ticks']/sum(ticks.values()))
                assert min(measured.values())>0
                if i:
                    for key,v in measured.items(): times[key].append(v)
            if name.endswith('cpu/diag'):
                total=sum(row['phase'].values())
                assert total==sum(row['coverage'].values()) and total>0
                R66['audit_split'](row['cost'],total)
                assert row['hits']['samples']==total
                assert all(0<=n<=total for n in row['hits'].values())
                assert row['hits'].get('caller',0)<=row['hits'].get('union',0)
                if i:
                    cost.update(row['cost'])
                    phases.update(row['phase'])
                    hits.update(row['hits'])
                    families.update(row['coverage'])
            if name=='calls/diag':
                assert row['classes']==runs['census/diag'][i]['events']['class_hash']
                n=sum(row['cost'].values())
                assert 0<n<16384
                R66['audit_split'](row['cost'],n)
                if i: cost.update(row['cost'])
        if times:
            out['times'][name]={k:round(statistics.median(v),4) for k,v in times.items()}
        if phases:
            cover=R66['R61']['budget_report'](families)
            out['cpu'][name]=dict(cost=dict(cost),coverage=cover,hits=dict(hits),
                                  phase=R66['R62']['phase_report'](phases,cover))
        if name=='calls/diag': out['alloc_cost']=dict(cost)
    assert out['work'][1]==out['work'][2] and len(probes['elided'])==3
    refs={str(r['seed']):r for r in prev['eq']['cases'] if r['seed']!=371}
    assert set(probes['extra'])==set(refs)
    out['extra']={}
    for key,row in probes['extra'].items():
        ref=refs[key]
        assert not row['warm'] and row['frames']==ref['frames'] and row['accepted']==ref['casts']
        assert row['token']==[ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],
                              ref['accepted_casts_sha256']]
        assert row['helper']['diagnostic'] and row['helper']['sha256']==trace
        out['extra'][key]=check(row['helper']['counts'])
    for i,s in enumerate(probes['elided']):
        a=runs['census/diag'][i]['events']
        b=runs['candidate/census/diag'][i]['events']
        out['deletions'].append(difference(s,a,b,out['work'][i]))
    assert probes['elided'][1]==probes['elided'][2]
    for key in ('census/diag','candidate/census/diag'):
        assert runs[key][1]['events']==runs[key][2]['events']
    return out


def verify(data):
    prev,pinned=R67['reference']()
    assert data['reference']==digest(R67['EVIDENCE']) and data['libraries']==pinned
    assert len(data['timed'])==len(data['trace'])==64 and data['timed']!=data['trace']
    enabled=dict(sha256=data['timed'],diagnostic=False)
    result=dict(scores={},processes=[],blocks=[])
    result['probes']=verify_probes(data['probes'],prev,pinned,enabled,data['trace'])
    for row,ref in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['condition']==enabled
        score=R67['validate_trace'](row,ref,pinned)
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
            assert job['condition']==(enabled if arm=='D' else None)
            rows=R67['validate_job'](job,i,j,arm,prev,pinned)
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
        assert row['condition']==enabled
        orig,control,old=ref['reports']
        assert row['mask']==1024 and row['warm']==orig['warm']
        assert row['checks']==orig['checks']==control['checks']==old['checks']
        for key in ('id','seed','frames','casts','valid','rejections'): assert row[key]==ref[key]
        for key,src in (('marks_r55','marks'),('steps_r54','steps'),('query_r51','query'),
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
