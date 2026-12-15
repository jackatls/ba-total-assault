"""Recompute standalone R64 timing, replay, allocation and exact-PC evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

from audit_control_series import Experiment, HERE, read, digest, stats
from native_iter_r64 import FIELDS, METHODS, check

R63=runpy.run_path(str(HERE/'summarize-r63.py'))
R62=R63['R62']
R61=R62['R61']
R60=R61['R60']
REF=R60['EVIDENCE']
EVIDENCE=HERE/'evidence/r64-iter.json'
T,J='iter64','control60'
KEY='iter_r64'
# PC identity is only meaningful for the exact previously shipped R59 helper.
POOL_SHA='fbaacc5fca9b3e46fbd0c046ca06a729d7a4b73df316bcd122c979f55c1c2c78'
# Charge all direct samples in the new DLL, including eligibility checks.
# The ctor is counted separately: boxed and interface cursors can still use it.
RANGES={name:range(start,start+size) for start,size,_,_,_,_,name in METHODS}
RANGES['ctor']=range(0x4dfd870,0x4dfd8ab)


def pc_group(mod,pc,path):
    if mod=='iter64.dll':
        return 'helper'
    if mod=='GameAssembly.dll':
        for key,span in RANGES.items():
            if int(pc,16) in span:
                return key
    return R63['list_bucket'](mod,pc,path)


def interrupted_pc(folder):
    # Preserve every completed diagnostic in an interrupted worker separately.
    d=folder/'diag'
    process=read(d/'process.json')
    assert process['exit_hex']!='0x0' and not process['timeout']
    rows=[]
    for i,run in enumerate(sorted(d.glob('run-*'))):
        if not (run/'report.json').exists():
            break
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==bool(i)
        assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52
        traces=read(run/'cpu-paths.json')
        rows.append(dict(**R60['R55']['diagnostic'](run,True),helper=r[KEY],
                         warm=bool(i),total=sum(n for mod,pc,path,n in traces),
                         trace=digest(run/'cpu-paths.json')))
    failed=d/f'run-{len(rows)+1:03}'
    assert failed.is_dir() and not (failed/'report.json').is_file()
    tail=json.loads((d/'stdout.jsonl').read_bytes().splitlines()[-1])
    assert tail['check']=='native_checkpoint'
    return dict(process=process,completed=rows,failed=len(rows)+1,last_checkpoint=tail['frame'],
                log=digest(d/'stdout.jsonl'),probe=digest(folder/'sample.dll'),
                files={f.name:digest(f) for f in failed.iterdir() if f.is_file()})


def record_pc(root,arm):
    folder=root/('pc-'+arm)
    if arm==T and (root/('pc-'+arm+'-retry')).exists():
        assert not (folder/'summary.json').exists()
        folder=root/('pc-'+arm+'-retry')
    meta=read(folder/'summary.json')
    assert meta['probe_sha256']==digest(folder/'sample.dll') and meta['arm']==arm
    assert meta['diagnostic'] and meta['cpu']==8 and meta['pc']=='instruction'
    rows=[]
    for i,sample in enumerate(meta['per_run'],1):
        run=folder/f'diag/run-{i:03}'
        trace=run/'cpu-paths.json'
        r=read(run/'report.json')
        assert digest(trace)==sample['paths_sha256']
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        groups=Counter()
        nested=Counter()
        pool=Counter()
        for mod,pc,path,n in read(trace):
            key=pc_group(mod,pc,path)
            groups[key]+=n
            if key in ('nested_allocation','nested_other'):
                # Leaf to root. Attribute each stack to the nearest known list entry.
                entry=next(k for k in path if k in R63['LIST_ENTRIES'])
                nested[entry+'+'+key]+=n
            if mod=='pools59.dll':
                assert r['pools_r59']['sha256']==POOL_SHA
                pool[pc]+=n
        rows.append(dict(**R60['R55']['diagnostic'](run,True),helper=r.get(KEY),
                         total=sample['native'],groups=dict(groups),trace=digest(trace),
                         nested=dict(nested),pool=dict(pool)))
    return dict(rows=rows,probe=meta['probe_sha256'])


def pc_report(group,token,helper):
    rows=group['rows']
    assert len(rows)==15 and len(group['probe'])==64
    counts=Counter()
    nested=Counter()
    pool=Counter()
    keys=set(R63['LISTS'])|set(RANGES)|{'nested_allocation','nested_other','outside','helper'}
    for i,row in enumerate(rows):
        assert row['token']==token and row['helper']==helper and len(row['trace'])==64
        assert set(row['groups'])<=keys and all(n>0 for n in row['groups'].values())
        assert sum(row['groups'].values())==row['total']
        classified=Counter()
        for k,n in row['nested'].items():
            entry,key=k.split('+')
            assert entry in R63['LIST_ENTRIES'] and key in ('nested_allocation','nested_other') and n>0
            classified[key]+=n
        for key in ('nested_allocation','nested_other'):
            assert classified[key]==row['groups'].get(key,0)
        assert all(int(pc,16)>0 and n>0 for pc,n in row['pool'].items())
        assert sum(row['pool'].values())<=sum(row['groups'].get(k,0) for k in ('outside','nested_allocation'))
        if i:
            counts.update(row['groups'])
            nested.update(row['nested'])
            pool.update(row['pool'])
    assert bool(counts['helper'])==bool(helper)
    tracked=counts['helper']+sum(counts[k] for k in RANGES)
    return dict(total=sum(counts.values()),tracked=tracked,groups=dict(counts),
                pool_samples=sum(pool.values()),pool_top=dict(pool.most_common(10)),nested=dict(nested),
                direct=tracked+sum(counts[k] for k in R63['LISTS']))


def probes(root):
    g=R60['probes'](root,(J,T),KEY)
    g['edges']=read(root/'edges.json')
    g['timed']=digest(root/'live/iter64.dll')
    g['trace']=digest(root/'live/trace64.dll')
    g['offsets']={arm:record_pc(root,arm) for arm in (J,T)}
    g['interrupted']=interrupted_pc(root/('pc-'+T)) if (root/('pc-'+T+'-retry')).exists() else None
    g['alloc']=[]
    for i in range(1,4):
        run=root/f'calls/diag/run-{i:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        g['alloc'].append(dict(**R60['R55']['diagnostic'](run,True),iter_r64=r[KEY],**R61['allocations'](run)))
    g['shadow']=[R61['shadow'](root/f'pilot/run-{i:03}',KEY) for i in (1,2,3)]
    g['extra']={str(s):R61['shadow'](root/f'shadow/{s}',KEY) for s in (609,932,314159)}
    for i,r in enumerate(g['cpu'],1):
        path=f'cpu/diag/run-{i:03}/cpu-paths.json'
        before=root.parent/'r60-main'/path
        r.update(baseline=digest(before),budget=R61['budget'](root/path),prior_budget=R61['budget'](before),
                 phase=R62['phase_counts'](root/path),prior_phase=R62['phase_counts'](before))
    return g


def check_probes(p,token,step,query,filters,pools,control,helper):
    out=R60['check_probes'](p,token,step,query,filters,pools,control,(J,T),REF)
    prev=read(REF)
    assert len(p['alloc'])==3
    out['alloc']=R61['allocation_report'](p['alloc'],p['census'],helper,token,KEY)
    assert p['timed']==helper['sha256'] and p['trace']!=p['timed'] and len(p['trace'])==64
    assert p['edges']==dict(fallback=14,barriers=3)
    if bad:=p['interrupted']:
        assert bad['failed']==len(bad['completed'])+1<=15
        assert bad['process']['exit_hex']!='0x0' and not bad['process']['timeout']
        assert bad['last_checkpoint'] in range(0,7201,600) and 'report.json' not in bad['files']
        assert len(bad['probe'])==len(bad['log'])==64
        for i,row in enumerate(bad['completed']):
            assert row['token']==token and row['helper']==helper and row['warm']==bool(i)
            assert row['total']>0 and len(row['trace'])==len(row['report'])==64
        out['interrupted']=dict(run=bad['failed'],exit=bad['process']['exit_hex'],
                                last_checkpoint=bad['last_checkpoint'])
    out['pc']={k:pc_report(p['offsets'][k],token,helper if k==T else None) for k in (J,T)}
    for rows in (p['cpu'],p['census'],p['ticks'][T]):
        assert all(row[KEY]==helper for row in rows)
    assert all(row[KEY] is None for row in p['ticks'][J])
    refs={str(e['seed']):e for e in prev['eq']['cases']}
    assert len(p['shadow'])==3 and set(p['extra'])==set(refs)-{'371'}
    def workload(row):
        lib=row['helper']
        assert lib['diagnostic'] and lib['sha256']==p['trace']
        assert set(lib['counts'])==set(FIELDS)
        c=check(lib['counts'])
        assert min(c[k] for k in FIELDS[:4])>0
        return c
    out['work']={}
    for i,row in enumerate(p['shadow']):
        assert row['warm']==bool(i) and row['frames']==7200 and row['accepted']==52 and row['token']==token
        out['work'][f'371-{i}']=workload(row)
    assert out['work']['371-1']==out['work']['371-2']
    for seed,row in p['extra'].items():
        assert not row['warm']
        ref=refs[seed]
        assert row['frames']==ref['frames'] and row['accepted']==ref['casts']
        assert row['token']==[ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],
                              ref['accepted_casts_sha256']]
        out['work'][seed]=workload(row)
    out['decisions']=dict(sum((Counter(c) for c in out['work'].values()), Counter()))
    out['coverage']={}
    out['phase_counts']={}
    for k,prefix in ((J,'prior_'),(T,'')):
        groups=Counter()
        phases=Counter()
        for i,r in enumerate(p['cpu']):
            old=prev['probes']['cpu'][i]
            assert r['baseline']==old['paths']
            n=(old if k==J else r)['hits']['samples']
            for dest,field in ((groups,'budget'),(phases,'phase')):
                v=r[prefix+field]
                assert sum(v.values())==n and all(x>0 for x in v.values())
                if i: dest.update(v)
        g=R61['budget_report'](groups)
        src=prev['computed']['probes'] if k==J else out
        assert g['groups']['allocator']['inclusive']==src['cpu']['union']
        out['coverage'][k]=g
        out['phase_counts'][k]=R62['phase_report'](phases,g)
    return out


audit=Experiment(REF,J,T,6413,probes,check_probes,
                 ('--experimental-iter-r64',KEY,'iter64.dll'))
ORDERS=audit.orders
gather=audit.gather
verify=audit.verify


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
