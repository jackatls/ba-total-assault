"""Verify R66 timing, replay, callback audits and per-frame allocation savings."""
import argparse
import base64
from collections import Counter
import json
from pathlib import Path
import runpy
import struct
import zlib

from audit_control_series import Experiment, HERE, read, digest, samples, stats
from native_keys_r66 import KINDS, PRODUCERS, SCANS, check

R62=runpy.run_path(str(HERE/'summarize-r62.py'))
R61=R62['R61']
R60=R61['R60']
REF=R60['EVIDENCE']
EVIDENCE=HERE/'evidence/r66-keys.json'
T,J='keys66','control60'
KEY='keys_r66'
stream=R62['stream']
phase_counts=R62['phase_counts']
shadow=R61['shadow']
budget=R61['budget']
allocations=R61['allocations']
allocation_report=R61['allocation_report']

ENT='MX.Logic.BattleEntities.'
EFFECT='MX.Logic.Skills.LogicEffects.'
PAIRS={
    'stat':('?.<>c__DisplayClass42_0',EFFECT+'StatChangeEffect'),
    'dot':('DotProcessor.<>c__DisplayClass41_0',ENT+'DotAbility'),
    'status':('StatusProcessor.<>c__DisplayClass46_0',ENT+'StatusResult'),
    'immune':('ImmuneProcessor.<>c__DisplayClass24_0',EFFECT+'ImmuneEffect'),
}
BY_LABEL={(ENT+label,24):(kind,'System.Predicate<'+item+'>') for kind,(label,item) in PAIRS.items()}
FRAME=struct.Struct('<4H')


def deleted(before,after):
    # Retain the exact order, sizes, types and frames of everything except
    # complete adjacent pairs. Equal adjacent pairs have no distinct identity.
    after=iter(after)
    before=iter(before)
    target=next(after,None)
    removed={k:Counter() for k in KINDS}
    for event in before:
        if event==target:
            target=next(after,None)
            continue
        assert event[1:] in BY_LABEL
        kind,predicate=BY_LABEL[event[1:]]
        frame=event[0]
        assert 1<=frame<=7200 and next(before,None)==(frame,predicate,128)
        removed[kind][frame]+=1
    assert target is None
    return removed


def encode(removed):
    raw=b''.join(FRAME.pack(*(removed[k][frame] for k in KINDS)) for frame in range(1,7201))
    return base64.b64encode(zlib.compress(raw,9)).decode('ascii')


def decode(s):
    raw=zlib.decompress(base64.b64decode(s,validate=True))
    assert len(raw)==FRAME.size*7200
    counts={k:Counter() for k in KINDS}
    for frame,row in enumerate(FRAME.iter_unpack(raw),1):
        for kind,n in zip(KINDS,row,strict=True):
            if n: counts[kind][frame]=n
    return counts


def validate_diff(old,new,removed,counts):
    totals={k:sum(removed[k].values()) for k in KINDS}
    assert totals=={k:v['fast'] for k,v in check(counts).items()}
    n=sum(totals.values())
    assert old['total']-new['total']==2*n and old['payload']-new['payload']==152*n
    assert old['frames']==new['frames']==7200
    assert old['sequence']!=new['sequence'] and old['class_hash']!=new['class_hash']
    return dict(frames=len(set().union(*removed.values())),calls=n,objects=2*n,bytes=152*n,kinds=totals)


# Inclusive stack presence. A tail call may hide its producer and an
# unmapped helper may hide its callers. These counts are not cycle savings.
LOOKUP={kind:{hex(producer),hex(scan),hex(cb)} for kind,producer,scan,cb in
        zip(KINDS,PRODUCERS,SCANS,(0x13057d0,0x12fc990,0x131bd60,0x13078f0),strict=True)}


def hot(path):
    c=Counter()
    for mod,pc,stack,n in read(path):
        c['samples']+=n
        hit=set(stack)
        helper=mod=='keys66.dll'
        if helper: c['helper']+=n
        seen=helper
        for k,entries in LOOKUP.items():
            if hit & entries:
                c[k]+=n
                seen=True
        if seen: c['union']+=n
        if '0x12c9340' in hit: c['caller']+=n
        if '0x1321660' in hit: c['outer']+=n
    return dict(c)


# Compare the costs of crossing a passive/effect boundary with the work
# behind it. Keep nested scopes distinct and apply identical anchors to both
# sampling methods. Classify by the deepest recorded operation, never by
# object label or the outer scope when a stack is incomplete.
SCOPES={'0x12db220':'passive','0x1431e40':'effects'}
OPERATIONS={'0x11bdbb0':'hash32','0x11bdd10':'hash64','0x12362d0':'function',
            '0x122a7f0':'expression','0x12db550':'prepare','0x1418100':'1418100',
            '0x12c7990':'12c7990','0x142e3b0':'142e3b0'}


def stage_key(stack,mod=None):
    scope='+'.join(sorted({SCOPES[x] for x in stack if x in SCOPES})) or 'outside'
    if mod=='passive2.dll':
        op='scan'
    else:
        op=next((OPERATIONS[x] for x in stack if x in OPERATIONS),'other')
    return scope+'/'+op


def cost_split(path,cpu):
    counts=Counter()
    for row in read(path):
        if cpu:
            mod,pc,stack,n=row
            counts[stage_key(stack,mod)]+=n
        else:
            tag,stack=row
            counts[stage_key(stack)]+=1
    return dict(counts)


def audit_split(parts,n):
    assert sum(parts.values())==n and all(type(x) is int and x>0 for x in parts.values())
    for key in parts:
        scope,op=key.split('/')
        assert scope in ('passive','effects','effects+passive','outside')
        assert op in {'scan','other',*OPERATIONS.values()}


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
        transitions=encode(diff)
        assert decode(transitions)==diff
        g['removed'].append(transitions)
    g['alloc']=[]
    for i in range(1,4):
        run=root/f'calls/diag/run-{i:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        g['alloc'].append(dict(**R60['R55']['diagnostic'](run,True),keys_r66=r[KEY],
                               cost=cost_split(run/'allocation-paths.json',False),**allocations(run)))
    g['trace_sha256']=digest(root/'live/trace66.dll')
    g['timed_sha256']=digest(root/'live/keys66.dll')
    g['shadow']=[shadow(root/f'pilot/run-{i:03}',KEY) for i in (1,2,3)]
    g['extra']={str(s):shadow(root/f'shadow/{s}',KEY) for s in (609,932,314159)}
    for i,r in enumerate(g['cpu'],1):
        path=f'cpu/diag/run-{i:03}/cpu-paths.json'
        before=root.parent/'r60-main'/path
        r.update(baseline=digest(before),previous=hot(before),current=hot(root/path),
                 budget=budget(root/path),prior_budget=budget(before),
                 cost=cost_split(root/path,True),prior_cost=cost_split(before,True),
                 phase=phase_counts(root/path),prior_phase=phase_counts(before))
    return g


def check_probes(p,token,step,query,filters,pools,control,helper):
    assert p['edges']==dict(families=4,forwarded=20,detected=20)
    delta=[]
    assert len(p['removed'])==3
    def check_events(i,old,new):
        c=p['shadow'][i]['helper']['counts']
        delta.append(validate_diff(old,new,decode(p['removed'][i]),c))
    out=R60['check_probes'](p,token,step,query,filters,pools,control,(J,T),REF,check_events)
    assert p['removed'][1]==p['removed'][2]
    out['elided']=delta
    prev=read(REF)
    assert len(p['alloc'])==3
    out['alloc']=allocation_report(p['alloc'],p['census'],helper,token,KEY)
    assert p['timed_sha256']==helper['sha256']!=p['trace_sha256']
    for rows in (p['cpu'],p['census'],p['ticks'][T]):
        assert all(row[KEY]==helper for row in rows)
    assert all(row[KEY] is None for row in p['ticks'][J])
    refs={str(e['seed']):e for e in prev['eq']['cases']}
    assert len(p['shadow'])==3 and set(p['extra'])==set(refs)-{'371'}
    def workload(row):
        lib=row['helper']
        assert lib['diagnostic'] and lib['sha256']==p['trace_sha256']
        c=check(lib['counts'])
        assert sum(row['fast'] for row in c.values())>0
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
    out['decisions']=dict(sum((Counter(v) for c in out['work'].values() for v in c.values()),Counter()))
    costs=Counter()
    for i,row in enumerate(p['alloc']):
        audit_split(row['cost'],sum(row['groups'].values()))
        if i: costs.update(row['cost'])
    assert sum(costs.values())==out['alloc']['samples']
    out['split']={'allocation':dict(costs)}
    out['hot']={}
    for k,label in ((J,'previous'),(T,'current')):
        totals=Counter()
        costs=Counter()
        for i,row in enumerate(p['cpu']):
            data=row[label]
            src=(prev['probes']['cpu'][i] if k==J else row)
            assert data['samples']==src['hits']['samples']
            assert all(0<=n<=data['samples'] for n in data.values())
            assert max(data.get(g,0) for g in KINDS)<=data.get('union',0)
            split=row['prior_cost' if k==J else 'cost']
            audit_split(split,data['samples'])
            if i:
                totals.update(data)
                costs.update(split)
        out['split'][k]=dict(costs)
        out['hot'][k]=dict(totals)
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


audit=Experiment(REF,J,T,6629,probes,check_probes,
                 ('--experimental-keys-r66',KEY,'keys66.dll'))
ORDERS=audit.orders
gather=audit.gather


def verify(evidence):
    result=audit.verify(evidence)
    # Delete a whole ABBA or BAAB block, keeping all other observations.
    # A sensitivity diagnostic, not a claim of independent sample pairs.
    direct=[key for key,order in ORDERS.items() if J in order]
    assert len(direct)==4
    result['without_block']={}
    for omitted in direct:
        medians={}
        for arm in (J,T):
            rows=[r for k in direct if k!=omitted for job in evidence['series'][k]['jobs']
                  if job['group']==arm for r in samples(job) if r['warm']]
            assert len(rows)==36
            medians[arm]=stats(rows)['total_ms']
        result['without_block'][omitted]=round(medians[J]-medians[T],4)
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
