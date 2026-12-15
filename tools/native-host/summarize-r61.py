"""Recompute R61 timing and check both shadow decisions and the fast worker."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy

from native_stats_r61 import check
from audit_control_series import Experiment, HERE, read, digest, signature, samples, stats

R60=runpy.run_path(str(HERE/'summarize-r60.py'))
REF=R60['EVIDENCE']
EVIDENCE=HERE/'evidence/r61-stats.json'
T,J='stats61','control60'
KEY='stats_r61'


def shadow(run,key=KEY):
    r=read(run/'report.json')
    assert r['completed'] and r['worker_affinity_mask']==256 and r['timing_is_diagnostic']
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    with gzip.open(run/'checkpoints.jsonl.gz','rb') as f:
        states=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(report=digest(run/'report.json'),frames=r['updates'],accepted=r['accepted_steps'],
                warm=r['reused_data'],helper=r[key],
                token=[states,digest(run/'inputs.jsonl'),signature(r['casts'])])


# Count each sampled stack exactly once. A bit set means that path appeared
# anywhere on the stack, not that all time was exclusive to that method.
GROUPS={
    'target':{'0x1334a70','0x131dee0'},
    'effects':{'0x1431e40'},
    'passive':{'0x12db220'},
    'coroutine':{'0x15eb930','0x15ec420','0x15e0cc0'},
    'behavior':{'0x159dd80'},
    'projectile':{'0x137bcd0'},
    'center':{'0x126fbd0'},
    'entity_update':{'0x12aea40'},
    'support':{'0x156ef40'},
    'allocator':{'0x465f10','0x471490','0x3918b0','0x390fc0','0x390c30','0x3910f0'},
}


def budget(path):
    combos=Counter()
    for mod,pc,stack,n in read(path):
        hit=set(stack)
        key='+'.join(k for k,frames in GROUPS.items() if frames & hit or
                     (k=='allocator' and mod=='pools59.dll'))
        combos[key or 'other']+=n
    return dict(combos)


def budget_report(combos):
    rows={}
    for k in GROUPS:
        work={key:n for key,n in combos.items() if k in key.split('+')}
        rows[k]=dict(inclusive=sum(work.values()),alone=work.get(k,0),
                     allocation=sum(n for key,n in work.items() if 'allocator' in key.split('+')))
    return dict(groups=rows,other=combos['other'],
                named=sum(combos.values())-combos['other'],total=sum(combos.values()))


def hot(path):
    c=Counter()
    # Full native stack membership. The two callers also execute unrelated
    # code. Include only GetValue under those sites, or an actual helper PC.
    for mod,pc,stack,n in read(path):
        c['samples']+=n
        hit=set(stack)
        caller=bool(hit & {'0x12c7360','0x12c73f0'})
        if caller: c['callers']+=n
        shared='0x45febf0' in hit
        if shared: c['generic']+=n
        if shared and caller:
            c['specific']+=n
            c['repeat_caller' if '0x12c73f0' in hit else 'single_caller']+=n
        if mod=='stats61.dll': c['helper']+=n
        if (shared and caller) or mod=='stats61.dll': c['lookup']+=n
    return dict(c)


def allocations(run):
    path=run/'allocation-paths.json'
    names=run/'allocation.json'
    labels={x['tag']:x['label'] for x in read(names)}
    classes=Counter()
    paths=Counter()
    target=Counter()
    split=Counter()
    sites=Counter()
    for tag,stack in read(path):
        name=labels[tag]
        hit=set(stack)
        groups=[k for k,methods in GROUPS.items() if k!='allocator' and methods&hit]
        key='+'.join(groups) or 'other'
        paths[key]+=1
        if 'target' not in groups: continue
        # An aura can call the target finder. Record both in a single bin.
        split['both' if {'0x1334a70','0x131dee0'}<=hit else
              'aura' if '0x1334a70' in hit else 'finder']+=1
        target[name]+=1
        if 'DisplayClass' in name: family='closure'
        elif name.startswith(('System.Predicate<','System.Func<','System.Action<')): family='delegate'
        elif name.endswith('[]'): family='array'
        elif name.startswith('System.Collections.Generic.List<'): family='list'
        elif 'Enumerator' in name: family='enumerator'
        else: family='other'
        classes[family]+=1
        # First frame in the measured logic assembly interval. Some paths
        # contain only shared runtime code or cannot be unwound this far.
        first=next((f for f in stack if 0x11b0000<=int(f,16)<0x1600000),None)
        sites[(first or 'other')+' '+family]+=1
    return dict(paths=digest(path),classes=digest(names),tagged=dict(classes),groups=dict(paths),
                target=dict(target),split=dict(split),sites=dict(sites))


def allocation_report(rows,events,helper,token,key=KEY):
    counters={name:Counter() for name in ('groups','tagged','target','split','sites')}
    for i,row in enumerate(rows):
        assert row['token']==token and row[key]==helper
        assert row['classes']==events[i]['events']['class_hash']
        assert 0<sum(row['groups'].values())<16384
        n=sum(v for k,v in row['groups'].items() if 'target' in k.split('+'))
        assert all(sum(row[name].values())==n for name in counters if name!='groups')
        if i:
            for name,c in counters.items():
                c.update(row[name])
    return dict(samples=sum(counters['groups'].values()),target=sum(counters['target'].values()),
                classes=dict(counters['tagged']),split=dict(counters['split']),
                top=dict(counters['target'].most_common(14)),sites=dict(counters['sites'].most_common(14)))


def probes(root):
    g=R60['probes'](root,(J,T),KEY)
    g['edges']=read(root/'edges.json')
    g['alloc']=[]
    for i in range(1,4):
        run=root/f'calls/diag/run-{i:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        g['alloc'].append(dict(**R60['R55']['diagnostic'](run,True),stats_r61=r[KEY],**allocations(run)))
    g['trace_sha256']=digest(root/'live/trace61.dll')
    g['timed_sha256']=digest(root/'live/stats61.dll')
    g['shadow']=[shadow(root/f'pilot/run-{i:03}') for i in (1,2,3)]
    g['extra']={str(s):shadow(root/f'shadow/{s}') for s in (609,932,314159)}
    for i,r in enumerate(g['cpu'],1):
        path=f'cpu/diag/run-{i:03}/cpu-paths.json'
        before=root.parent/'r60-main'/path
        r.update(baseline=digest(before),previous=hot(before),current=hot(root/path),
                 budget=budget(root/path),prior_budget=budget(before))
    return g


def check_probes(p,token,step,query,filters,pools,control,helper):
    out=R60['check_probes'](p,token,step,query,filters,pools,control,(J,T),REF)
    prev=read(REF)
    assert len(p['alloc'])==3
    out['alloc']=allocation_report(p['alloc'],p['census'],helper,token)
    assert p['edges']==dict(trials=100000,hits=50000,links=2104367,sign_collisions=222314)
    assert p['timed_sha256']==helper['sha256']!=p['trace_sha256']
    for rows in (p['cpu'],p['census'],p['ticks'][T]):
        assert all(row[KEY]==helper for row in rows)
    assert all(row[KEY] is None for row in p['ticks'][J])
    refs={str(e['seed']):e for e in prev['eq']['cases']}
    assert len(p['shadow'])==3 and set(p['extra'])==set(refs)-{'371'}
    counts=Counter()
    for i,row in enumerate(p['shadow']+list(p['extra'].values())):
        assert row['warm']==(i in (1,2))
        lib=row['helper']
        assert lib['diagnostic'] and lib['sha256']==p['trace_sha256']
        c=check(lib['counts'])
        assert c['direct']>0 and c['hits']>0
        if i<3:
            assert row['frames']==7200 and row['accepted']==52 and row['token']==token
            assert c['cold']==int(i==0)
        counts.update(c)
    for seed,row in p['extra'].items():
        ref=refs[seed]
        assert row['frames']==ref['frames'] and row['accepted']==ref['casts']
        assert row['token']==[ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],
                              ref['accepted_casts_sha256']]
    out['decisions']=dict(counts)
    cpu={J:Counter(),T:Counter()}
    groups={J:Counter(),T:Counter()}
    for i,r in enumerate(p['cpu']):
        old=prev['probes']['cpu'][i]
        assert r['baseline']==old['paths'] and r['previous']['samples']==old['hits']['samples']
        assert r['current']['samples']==r['hits']['samples']
        for metrics,combos in ((r['previous'],r['prior_budget']),(r['current'],r['budget'])):
            assert sum(combos.values())==metrics['samples'] and all(n>0 for n in combos.values())
        if i:
            groups[J].update(r['prior_budget'])
            groups[T].update(r['budget'])
            cpu[J].update(r['previous'])
            cpu[T].update(r['current'])
    for k,c in cpu.items():
        assert c['specific']==c['repeat_caller']+c['single_caller']
        assert c['specific']<=min(c['callers'],c['generic']) and c['lookup']<=c['samples']
        assert c['lookup']<=c['specific']+c['helper']
    assert cpu[J]['helper']==0
    out['coverage']={k:budget_report(v) for k,v in groups.items()}
    for k,g in out['coverage'].items():
        assert g['total']==cpu[k]['samples']
        src=prev['computed']['probes'] if k==J else out
        assert g['groups']['allocator']['inclusive']==src['cpu']['union']
    out['lookup_cpu']={k:dict(c) for k,c in cpu.items()}
    return out


audit=Experiment(REF,J,T,6143,probes,check_probes,
                 ('--experimental-stats-r61',KEY,'stats61.dll'))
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
