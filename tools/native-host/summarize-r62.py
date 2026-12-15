"""Recompute R62 timing and check both shadow decisions and the fast worker."""
import argparse
from collections import Counter
import gzip
import struct
import json
from pathlib import Path
import runpy

from native_aura_r62 import check
from audit_control_series import Experiment, HERE, read, digest, stats

R61=runpy.run_path(str(HERE/'summarize-r61.py'))
R60=R61['R60']
shadow=R61['shadow']
budget=R61['budget']
GROUPS=R61['GROUPS']
budget_report=R61['budget_report']
allocations=R61['allocations']
allocation_report=R61['allocation_report']
REF=R60['EVIDENCE']
EVIDENCE=HERE/'evidence/r62-aura.json'
T,J='aura62','control60'
KEY='aura_r62'


EVENT=struct.Struct('<HHI')
BLOCK=(('MX.Logic.BattleEntities.Aura.<>c__DisplayClass93_0',32),
       ('System.Collections.Generic.List.Enumerator<MX.Logic.Data.LogicEffectValue>',40),
       ('MX.Logic.BattleEntities.Aura.<>c__DisplayClass93_1',32),
       ('System.Predicate<MX.Logic.Skills.LogicEffects.LogicEffect>',128))


def stream(run):
    labels={row['tag']:row['label'] for row in read(run/'allocation.json')}
    slots={int(k):labels[tag] for k,tag in read(run/'frames56.json')['slots'].items()}
    with gzip.open(run/'events56.bin.gz','rb') as f:
        for frame,slot,size in EVENT.iter_unpack(f.read()):
            yield frame,slots[slot],size


def deleted(before,after):
    # Greedy subsequence check. Ambiguous repeats of identical blocks in the
    # same frame need no identity inference. Require exact retained order.
    after=iter(after)
    before=iter(before)
    target=next(after,None)
    removed=Counter()
    for event in before:
        if event==target:
            target=next(after,None)
            continue
        frame=event[0]
        assert event[1:]==BLOCK[0]
        for name,size in BLOCK[1:]:
            assert next(before,None)==(frame,name,size)
        removed[frame]+=1
    assert target is None
    return sorted([k,v] for k,v in removed.items())


def changes(removed):
    # Lossless compact event counts for every frame, including zero gaps.
    lookup=dict(removed)
    last=0
    transitions=[]
    for frame in range(1,7201):
        value=lookup.get(frame,0)
        if value!=last:
            transitions.append([frame,value])
        last=value
    return transitions


def expand(transitions):
    result=[]
    lookup=dict(transitions)
    value=0
    for frame in range(1,7201):
        value=lookup.get(frame,value)
        if value:
            result.append([frame,value])
    assert changes(result)==transitions
    return result


def validate_diff(old,new,removed,c):
    assert removed==sorted(removed) and len({f for f,n in removed})==len(removed)
    assert all(1<=f<=7200 and n>0 for f,n in removed)
    n=sum(v for _,v in removed)
    assert c['fast']==n==c['removed_items']
    assert old['total']-new['total']==len(BLOCK)*n
    assert old['payload']-new['payload']==sum(size for _,size in BLOCK)*n
    assert old['frames']==new['frames']==7200
    assert old['sequence']!=new['sequence'] and old['class_hash']!=new['class_hash']
    return dict(frames=len(removed),calls=n,objects=len(BLOCK)*n,bytes=old['payload']-new['payload'])


# Attribute each stack once to the immediate callee of the outermost
# Battle.UpdateInProgress, then partition entity work at its dispatch.
# No proportional assignment for incomplete stacks, even when a deeper
# method could suggest a phase. This is separate from inclusive coverage.
PHASES={'0x13feec0':'effects','0x14012c0':'character','0x1579980':'passive',
        '0x15796c0':'team','0x15ec420':'late','0x15eb930':'coroutine'}
ENTITIES={'0x1334a70':'aura','0x12aea40':'actor','0x137bcd0':'projectile',
          '0x12cca20':'entity12cca20','0x1350d80':'entity1350d80'}


def phase(stack):
    if '0x1400440' not in stack:
        return 'outside'
    entry=len(stack)-1-stack[::-1].index('0x1400440')
    if entry==0:
        return 'driver'
    callee=stack[entry-1]
    if callee!='0x14452a0':
        return PHASES.get(callee,'other')
    if '0x1403010' not in stack[:entry]:
        return 'dispatch'
    entity=entry-1-stack[:entry][::-1].index('0x1403010')
    return ENTITIES.get(stack[entity-1],'entity_other') if entity else 'dispatch'


def phase_counts(path):
    histogram=Counter()
    for mod,pc,stack,n in read(path):
        name=phase(tuple(stack))
        alloc=mod=='pools59.dll' or GROUPS['allocator'].intersection(stack)
        histogram[name+('+alloc' if alloc else '')]+=n
    return dict(histogram)


def phase_report(histogram,coverage):
    total=sum(histogram.values())
    assert total==coverage['total']
    assert sum(n for k,n in histogram.items() if k.endswith('+alloc'))==coverage['groups']['allocator']['inclusive']
    keys={k.split('+')[0] for k in histogram}
    return {k:[histogram[k]+histogram[k+'+alloc'],histogram[k+'+alloc']] for k in sorted(keys)}


def hot(path):
    c=Counter()
    for mod,pc,stack,n in read(path):
        c['samples']+=n
        hit=set(stack)
        aura='0x1334a70' in hit
        native='0x1336570' in hit
        helper=mod=='aura62.dll'
        if aura: c['aura']+=n
        if native: c['apply']+=n
        if helper: c['helper']+=n
        if native or helper:
            c['apply_or_helper']+=n
            if phase(stack)=='outside': c['apply_outside']+=n
        # Include the full ancestor too, for calls into the predicate.
        if aura or native or helper: c['union']+=n
    return dict(c)


def probes(root):
    g=R60['probes'](root,(J,T),KEY)
    g['edges']=read(root/'edges.json')
    g['removed']=[]
    baseline=read(REF)['probes']['census']
    for i in (1,2,3):
        rel=f'census/diag/run-{i:03}'
        old=root.parent/'r60-main'/rel
        assert R60['R59']['census'](old)==baseline[i-1]['events']
        diff=deleted(stream(old),stream(root/rel))
        transitions=changes(diff)
        assert expand(transitions)==diff
        g['removed'].append(transitions)
    g['alloc']=[]
    for i in range(1,4):
        run=root/f'calls/diag/run-{i:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        g['alloc'].append(dict(**R60['R55']['diagnostic'](run,True),aura_r62=r[KEY],**allocations(run)))
    g['trace_sha256']=digest(root/'live/trace62.dll')
    g['timed_sha256']=digest(root/'live/aura62.dll')
    g['shadow']=[shadow(root/f'pilot/run-{i:03}',KEY) for i in (1,2,3)]
    g['extra']={str(s):shadow(root/f'shadow/{s}',KEY) for s in (609,932,314159)}
    for i,r in enumerate(g['cpu'],1):
        path=f'cpu/diag/run-{i:03}/cpu-paths.json'
        before=root.parent/'r60-main'/path
        r.update(baseline=digest(before),previous=hot(before),current=hot(root/path),
                 budget=budget(root/path),prior_budget=budget(before),
                 phase=phase_counts(root/path),prior_phase=phase_counts(before))
    return g


def check_probes(p,token,step,query,filters,pools,control,helper):
    assert p['edges']==dict(list_checks=True,shadow_sequences=8)
    delta=[]
    assert len(p['removed'])==3
    def check_events(i,old,new):
        c=p['shadow'][i]['helper']['counts']
        delta.append(validate_diff(old,new,expand(p['removed'][i]),c))
    out=R60['check_probes'](p,token,step,query,filters,pools,control,(J,T),REF,check_events)
    assert p['removed'][0]==p['removed'][1]==p['removed'][2]
    out['elided']=delta[1]
    prev=read(REF)
    assert len(p['alloc'])==3
    out['alloc']=allocation_report(p['alloc'],p['census'],helper,token,KEY)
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
        if i<3:
            assert row['frames']==7200 and row['accepted']==52 and row['token']==token
            assert c['cold']==int(i==0) and c['fast']>0 and c['misses']>0
        counts.update(c)
    for seed,row in p['extra'].items():
        ref=refs[seed]
        assert row['frames']==ref['frames'] and row['accepted']==ref['casts']
        assert row['token']==[ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],
                              ref['accepted_casts_sha256']]
    out['decisions']=dict(counts)
    cpu={J:Counter(),T:Counter()}
    groups={J:Counter(),T:Counter()}
    phases={J:Counter(),T:Counter()}
    for i,r in enumerate(p['cpu']):
        old=prev['probes']['cpu'][i]
        assert r['baseline']==old['paths'] and r['previous']['samples']==old['hits']['samples']
        assert r['current']['samples']==r['hits']['samples']
        for metrics,combos in ((r['previous'],r['prior_budget']),(r['current'],r['budget'])):
            assert sum(combos.values())==metrics['samples'] and all(n>0 for n in combos.values())
        for arm,key in (('previous','prior_phase'),('current','phase')):
            assert sum(r[key].values())==r[arm]['samples'] and all(n>0 for n in r[key].values())
        if i:
            phases[J].update(r['prior_phase'])
            phases[T].update(r['phase'])
            groups[J].update(r['prior_budget'])
            groups[T].update(r['budget'])
            cpu[J].update(r['previous'])
            cpu[T].update(r['current'])
    for metrics in cpu.values():
        assert metrics['apply']<=metrics['apply_or_helper']<=metrics['union']<=metrics['samples']
    assert cpu[J]['helper']==0
    out['coverage']={k:budget_report(v) for k,v in groups.items()}
    for k,g in out['coverage'].items():
        assert g['total']==cpu[k]['samples']
        src=prev['computed']['probes'] if k==J else out
        assert g['groups']['allocator']['inclusive']==src['cpu']['union']
    out['phase_counts']={k:phase_report(phases[k],out['coverage'][k]) for k in (J,T)}
    for k,metrics in cpu.items():
        assert metrics['apply_outside']<=min(metrics['apply_or_helper'],out['phase_counts'][k]['outside'][0])
    out['aura_cpu']={k:dict(c) for k,c in cpu.items()}
    return out


audit=Experiment(REF,J,T,6251,probes,check_probes,
                 ('--experimental-aura-r62',KEY,'aura62.dll'))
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
