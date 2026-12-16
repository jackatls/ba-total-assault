"""Measure the union of whole subsystems without adding overlapping CPU stacks."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import statistics

from audit_control_series import HERE, read, digest, samples
from native_lists_r89 import BODIES
import profile_sets_r79 as profile

# These are rewrite boundaries, not claims that all their work disappears.
# The first 12 are gameplay paths. The last four are shared consumers/services.
AREAS={
    'character': (0x12aea40,),
    'aura': (0x1334a70,),
    'projectile': (0x137bcd0,),
    'battle_item': (0x12cca20,),
    'spawner': (0x1350d80,),
    'effects': (0x13feec0,0x1431e40),
    'decisions': (0x14012c0,),
    'passive': (0x156f7e0,0x12db220),
    'world': (0x156f5e0,),
    'timers': (0x15eb930,0x15ec420),
    'cleanup': (0x14016e0,),
    'frame_end': (0x14018c0,),
    'targets': (0x131dee0,0x131dd90,0x1321170),
    'conditions': (0x1273d50,),
    'lists': tuple(row[0] for row in BODIES),
    'pools': (),
}
EXTRA={'root':(0x1400270,), 'progress':(0x1400440,), 'entity':(0x1403010,),
       'two_queries':(0x12fc070,0x1303c80)}
PREV=HERE/'evidence/r83-events.json'
PATH=HERE/'evidence/r90-coverage.json'
BENCH=HERE/'evidence/r89-lists.json'
INDEX={k:{hex(a) for a in v} for k,v in (AREAS|EXTRA).items()}


def measure(samples):
    result=Counter()
    extra=Counter()
    for module,_,stack,n in samples:
        assert type(n) is int and n>0
        s=set(stack)
        mask=sum(1<<i for i,k in enumerate(AREAS)
                 if s&INDEX[k] or (k=='pools' and module=='pools59.dll'))
        for name in EXTRA:
            if INDEX[name]&s:
                extra[name]+=n
        result[mask]+=n
    return sorted([m,n] for m,n in result.items()),dict(extra)


def best(counts,n):
    """Exact maximum weighted union with k areas, all k. One bit per area.
    A stack is uncovered iff its mask is contained in the unselected set.
    Subset sums compute all complementary weights in O(n*2**n) time.
    Empty stacks and unmatched masks remain uncovered for every selection.
    """
    if not 0<n<=20: raise ValueError('Invalid mask width')
    limit=1<<n
    z=[0]*limit
    for mask,w in counts.items():
        if type(mask)!=int or not 0<=mask<limit or type(w)!=int or w<=0:
            raise ValueError('Invalid stack mask or count')
        z[mask]=w
    for i in range(n):
        bit=1<<i
        for j in range(limit):
            if j&bit: z[j]+=z[j^bit]
    picks=[(-1,0)]*(n+1)
    for m in range(limit):
        k=m.bit_count()
        total=z[-1]-z[(limit-1)^m]
        if total>picks[k][0]: picks[k]=(total,m)
    return picks


def gather(root):
    base=root.parent/'r83-events'
    data=dict(schema={k:list(map(hex,v)) for k,v in AREAS.items()},
              reference=digest(PREV),bench=digest(BENCH),runs=[])
    for origin,src,label in (('old',base,'83'),('new',root,'90')):
        raw=profile.gather(src,work=base,label=label)
        profile.verify(raw)
        for i,r in enumerate(raw,1):
            folder=src/('cpu'+label)/'diag'/f'run-{i:03}'
            report=read(folder/'report.json')
            assert report['timing_is_diagnostic'] and report['worker_affinity_mask']==256
            assert report['hash_r47']['sha256']==read(PREV)['lib']['fast']
            assert report['completed'] and report['updates']==7200 and report['accepted_steps']==52
            assert not report['original_exe_loaded'] and not report['unity_player_loaded']
            assert not report.get('lists_r89') and not report.get('store_r88')
            masks,extra=measure(read(folder/'cpu-paths.json'))
            data['runs'].append(dict(source=origin,index=i,sha=r['paths'],total=r['counts']['total'],
                                     extra=extra,masks=masks))
    return data

def verify(data):
    assert data['schema']=={k:list(map(hex,v)) for k,v in AREAS.items()} and data['reference']==digest(PREV)
    base=read(PREV)['profiles']['current']
    assert data['bench']==digest(BENCH)
    hot=[r for job in read(BENCH)['jobs'] if job['arm']=='C' for r in samples(job)[1:]]
    assert len(hot)==24
    other=[r['total_ms']-r['host_compute_ms'] for r in hot]
    fraction=[(50-y)/r['host_compute_ms'] for r,y in zip(hot,other,strict=True)]
    wall=dict(median=round(statistics.median(r['total_ms'] for r in hot),4),
              overhead_ms=round(statistics.median(other),4),
              overhead_range_ms=[round(min(other),4),round(max(other),4)],
              available_fraction=round(statistics.median(fraction),7))
    assert len(data['runs'])==30
    old,new=Counter(),Counter()
    # The first seven warm rounds select the group; the other seven check
    # sampling stability on the same scenario, not on a new seed or boss.
    a,b=Counter(),Counter()
    coverage=Counter()
    for j,r in enumerate(data['runs']):
        i=j%15
        orig=j<15
        assert r['source']==('old' if orig else 'new') and r['index']==i+1 and r['total']>0
        assert len(bytes.fromhex(r['sha']))==32
        if orig:
            assert r['sha']==base[i]['paths'] and r['total']==base[i]['counts']['total']
        masks=dict(r['masks'])
        assert r['masks']==sorted([m,w] for m,w in masks.items())
        assert all(type(m)==type(w)==int and 0<=m<(1<<len(AREAS)) and w>0 for m,w in masks.items())
        assert sum(masks.values())==r['total'] and set(r['extra'])<=set(EXTRA)
        assert all(type(w)==int and 0<w<=r['total'] for w in r['extra'].values())
        if i:
            (old if orig else new).update(masks)
            if not orig: (a if i<=7 else b).update(masks)
            coverage.update({r['source']+'_'+k:w for k,w in r['extra'].items()})
    tables=dict(old=sum(old.values()),new=sum(new.values()),early=sum(a.values()),late=sum(b.values()))
    tables.update(coverage)
    def weight(rows,mask):
        return sum(w for m,w in rows.items() if m&mask)
    def keys(m):
        return [k for i,k in enumerate(AREAS) if (1<<i)&m]
    single={k:weight(new,1<<i) for i,k in enumerate(AREAS)}
    plan=[]
    for k,((w,m),(e,g)) in enumerate(zip(best(new,len(AREAS)),best(a,len(AREAS)),strict=True)):
        assert m.bit_count()==g.bit_count()==k and weight(new,m)==w and weight(a,g)==e
        plan.append(dict(k=k,all=keys(m),covered=w,early=keys(g),fit=e,late=weight(b,g)))
    # Split by number of subsystems, not by an invented engineering cost.
    # Retain overlap so future changes can be re-evaluated by subset.
    assert plan[-1]['covered']+new[0]==tables['new']
    def group(*labels):
        return weight(new,sum(1<<list(AREAS).index(k) for k in labels))
    return dict(samples=tables,wall=wall,single=single,plan=plan,unmatched=new[0],
                aura_items_targets=group('aura','battle_item','targets'),
                physical=group('character','aura','projectile','battle_item','spawner'),
                frame=group(*list(AREAS)[:12]))


def launch(root):
    root.mkdir()
    work=root/'commands'
    (work/'0-0-D').mkdir(parents=True)
    for file in ('0-0-D.command.json','0-0-D/samples.json'):
        src=root.parent/'r83-events'/file
        shutil.copyfile(src,work/file)
        assert digest(work/file)==digest(src)
    profile.B['pin'](8)
    profile.run(root,work=work,label='90')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path)
    p.add_argument('--launch',action='store_true')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.launch:
        if not args.root: p.error('Need a new directory under the private run root')
        launch(args.root.resolve())
    if args.root:
        data=gather(args.root.resolve())
        data['computed']=verify(data)
        if args.write:
            args.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(PATH)
        assert verify(data)==data['computed']
    out=data['computed']
    print(out['samples'],out['single'])
    print(out['unmatched'],out['aura_items_targets'],out['physical'],out['frame'])
    for plan in out['plan']:
        print(plan['k'],plan['covered'],plan['late'],plan['all'])
