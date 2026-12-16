"""Partition real native stacks by outer subsystem; do not sum nested percentages."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from audit_control_series import HERE, digest, read, samples
import profile_sets_r79 as profile

BASE=HERE/'evidence/r83-events.json'
ARCHIVE=HERE/'evidence/r87-architecture.json'
STAGES={
    '0x1403010':'entity', '0x13feec0':'effects', '0x14012c0':'character',
    '0x15796c0':'group_15796c0','0x1579980':'passive','0x156f7e0':'passive',
    '0x156f5e0':'group_156f5e0','0x15ec420':'late','0x15eb930':'regular',
    '0x14016e0':'summary','0x14018c0':'remove'
}
ENTITY={row['rva']:row['name'] for row in read(HERE/'phase-probes-r40.json')['B']['profile']['methods']
        if row['rva']!='0x1403010'}
CROSS={'0x131dee0':'target','0x12db220':'passive_scan','0x159dd80':'behaviour'}


def classify(stack):
    stages=[(i,STAGES[pc]) for i,pc in enumerate(stack) if pc in STAGES]
    if not stages:
        return ('progress' if '0x1400440' in stack else 'update' if '0x1400270' in stack else 'outside_or_unresolved')
    i,stage=stages[-1]
    if stage=='entity':
        kind=next((ENTITY[p] for p in reversed(stack[:i]) if p in ENTITY),'other')
        stage+='.'+kind
    return stage


def collect(root,label,steps):
    records=profile.gather(root,work=root,label=label)
    profile.verify(records)
    out=[]
    for i,r in enumerate(records,1):
        path=root/('cpu'+label)/'diag'/f'run-{i:03}'
        report=read(path/'report.json')
        assert report['timing_is_diagnostic'] and report['worker_affinity_mask']==256
        assert report['steps_r54']==dict(sha256=steps,diagnostic=False)
        groups=Counter()
        for mod,pc,stack,n in read(path/'cpu-paths.json'):
            stage=classify(stack)
            family=next((CROSS[p] for p in reversed(stack) if p in CROSS),'other')
            own=mod=='steps54.dll'
            groups[stage,family,own]+=n
        out.append(dict(paths=r['paths'],total=r['counts']['total'],
                        counts=[[*k,v] for k,v in sorted(groups.items())]))
    return out


def aggregate(rows):
    assert len(rows)==15
    stages=Counter()
    shared=Counter()
    helper=Counter()
    total=0
    for i,row in enumerate(rows):
        assert len(bytes.fromhex(row['paths']))==32 and row['total']>0
        assert len(set(tuple(r[:3]) for r in row['counts']))==len(row['counts'])
        assert sum(r[3] for r in row['counts'])==row['total']
        for stage,family,own,n in row['counts']:
            assert type(own) is bool and type(n) is int and n>0
            if not i: continue
            stages[stage]+=n
            shared[family]+=n
            if own: helper[stage]+=n
            total+=n
    assert total==sum(stages.values())==sum(shared.values())
    entities=sum(n for k,n in stages.items() if k.startswith('entity.'))
    timers=stages['regular']+stages['late']
    assert 0<sum(helper.values())<=total and 0<entities<total and 0<timers<total
    return dict(total=total,entities=entities,timers=timers,stages=dict(stages),
                cross_cutting=dict(shared),steps=dict(helper))


def budget(data,arm):
    hot=[r for job in data['jobs'] if job['arm']==arm for r in samples(job) if r['warm']]
    assert len(hot)==(24 if arm=='C' else 48)
    extra=median(r['total_ms']-r['host_compute_ms'] for r in hot)
    compute=median(r['host_compute_ms'] for r in hot)
    return dict(n=len(hot),overhead_ms=round(extra,4),compute_ms=round(compute,4),
                left_ms=round(50-extra,4),required_compute_ratio=round(compute/(50-extra),3) if extra<50 else None)


def verify(data,timing):
    assert timing['rev']==87 and data['base']==digest(BASE)
    for row,prev in zip(data['r83'],read(BASE)['profiles']['current'],strict=True):
        assert row['paths']==prev['paths'] and row['total']==prev['counts']['total']
    return dict(r83=aggregate(data['r83']),r87=aggregate(data['r87']),
                r83_budget=budget(timing,'C'),r87_budget=budget(timing,'D'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--sample',type=Path)
    mode.add_argument('--results',type=Path)
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.sample:
        root=args.sample.resolve(strict=True)
        profile.run(root,work=root,label='87b',aliases=(('steps-r54','steps54.dll'),))
        return
    if args.results:
        root=args.results.resolve(strict=True)
        timing=read(root/'r87-timers.json')
        raw=dict(base=digest(BASE),
                 r83=collect(root.parent/'r83-events','83',read(BASE)['eq'][0]['steps_r54']['sha256']),
                 r87=collect(root,'87b',timing['lib']['fast']))
        raw['computed']=verify(raw,timing)
        if args.write: args.write.write_bytes((json.dumps(raw,indent=1,allow_nan=False)+'\n').encode())
    else:
        raw=read(ARCHIVE)
        assert verify(raw,read(HERE/'evidence/r87-timers.json'))==raw['computed']
    print(json.dumps(raw['computed'],indent=1))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
