"""R71 independent full-battle and per-allocation verification."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import struct
import zlib

from audit_control_series import HERE, read
from native_due_r71 import LANES, check

R70=runpy.run_path(str(HERE/'summarize-r70.py'))
TRIAL=runpy.run_path(str(HERE/'run-due-r71.py'))
SOURCE=R70['EVIDENCE']
EVIDENCE=HERE/'evidence/r71-due.json'
ITEM='MX.Logic.BattleEntities.ExpirableObjectHolder<MX.Logic.BattleEntities.DotAbility>'
LIST='System.Collections.Generic.List<'+ITEM+'>'
ARRAY=ITEM+'[]'


def classify(run,index):
    shadow,trace=(run[k]['filters_r58']['due'] for k in ('shadow','trace'))
    if index<3:
        assert 'due' not in run['fast']['filters_r58']
    TRIAL['same_counts'](shadow,trace)
    for lane in LANES:
        counters=check(shadow[lane],True)
        check(trace[lane],False)
        visits,remainder=divmod(counters['checked']-counters['quiet'],3 if lane=='dots' else 2)
        assert not remainder and counters['items']<=visits<=counters['read']
        if not counters['items']: assert not visits
        if lane=='effects':
            assert not counters['other'] and not counters['init']
        if index<3:
            assert min(counters[k] for k in ('checked','items','active','callback','empty','order'))>0
            assert not counters['scope']
    return {k:shadow[k] for k in LANES}


def difference(before,after):
    """Keep the entire remaining sequence. Never match across frame boundaries."""
    it=iter(after)
    target=next(it,None)
    frames=[[0,0,0] for _ in range(7200)]
    for event in before:
        if event==target:
            target=next(it,None)
            continue
        frame,name,size=event
        assert 1<=frame<=7200
        counts=frames[frame-1]
        if name==LIST:
            assert size==40
            counts[0]+=1
        else:
            assert name==ARRAY and size>=40 and size%8==0,(event,target)
            counts[1]+=1
            counts[2]+=(size-32)//8
    assert target is None
    assert all(a==b and c>=b and (a or not c) for a,b,c in frames)
    raw=b''.join(struct.pack('<HI',a,c) for a,_,c in frames)
    return dict(labels=[LIST,ARRAY],sha256=hashlib.sha256(raw).hexdigest(),
                encoded=base64.b64encode(zlib.compress(raw,9)).decode('ascii'))


def check_delta(delta,a,b,run):
    raw=zlib.decompress(base64.b64decode(delta['encoded'],validate=True))
    assert len(raw)==43200 and hashlib.sha256(raw).hexdigest()==delta['sha256']
    assert delta['labels']==[LIST,ARRAY]
    frames=list(struct.iter_unpack('<HI',raw))
    assert all(n<=c and (n or not c) for n,c in frames)
    lists=sum(n for n,c in frames)
    slots=sum(c for n,c in frames)
    dots=run['dots']
    assert lists==dots['items'] and dots['checked']==dots['quiet']+3*slots
    assert a['frames']==b['frames']==7200 and a['total']-b['total']==2*lists
    size=72*lists+8*slots
    assert a['payload']-b['payload']==size
    return dict(total=2*lists,bytes=size,frames=sum(n>0 for n,c in frames),slots=slots)


# Stack sets overlap. Save disjoint mask counts within each original phase
# so overlap, allocation involvement and attribution stay independently auditable.
STACKS=(
    ('dots',{'0x12f25f0'}),
    ('effects',{'0x1302c30'}),
    ('start',{'0x15e0cc0'}),
    ('regular',{'0x15eb930'}),
    ('late',{'0x15ec420'}),
    ('collections',{'0x6dc95c0','0x6dc93c0','0x6dca6d0','0x6dc99d0','0x4dfd8c0',
                    '0x6dc88f0','0x6dc9a10','0x6dc8bb0','0x5aaf2f0'}),
)
AUX=('filters58.dll','steps54.dll')
GROUPS=[name for name,_ in STACKS]+list(AUX)


def classify_stacks(root,profiles):
    phase=R70['R66']['R62']['phase']
    alloc=R70['R66']['R62']['GROUPS']['allocator']
    coverage=[]
    for i,record in enumerate(profiles['cpu']['rows'],1):
        path=root/'cpu/diag'/f'run-{i:03}/cpu-paths.json'
        assert hashlib.sha256(path.read_bytes()).hexdigest()==record['paths']
        table={}
        for module,pc,stack,n in read(path):
            name=phase(tuple(stack))
            if module=='pools59.dll' or alloc.intersection(stack): name+='+alloc'
            mask=sum(1<<j for j,(_,entries) in enumerate(STACKS) if entries.intersection(stack))
            if module in AUX: mask|=1<<(len(STACKS)+AUX.index(module))
            row=table.setdefault(name,{})
            row[str(mask)]=row.get(str(mask),0)+n
        coverage.append(table)
    return coverage


def coverage(data,total):
    stats={name:[0,0] for name in GROUPS+['timers','timers_lists','expiry','union']}
    seen=0
    for i,(table,record) in enumerate(zip(data['coverage'],data['profiles']['cpu']['rows'],strict=True)):
        assert {k:sum(v.values()) for k,v in table.items()}==record['phase']
        for phase,values in table.items():
            for text,n in values.items():
                mask=int(text)
                assert str(mask)==text and 0<=mask<1<<len(GROUPS)
                assert not (mask>>len(STACKS))==3 and type(n) is int and n>0
                if not i: continue
                seen+=n
                names={name for j,name in enumerate(GROUPS) if mask&(1<<j)}
                if names.intersection(('dots','effects')): names.add('expiry')
                if names.intersection(('start','regular','late','steps54.dll')):
                    names.add('timers')
                    if 'collections' in names: names.add('timers_lists')
                if names: names.add('union')
                for name in names:
                    stats[name][0]+=n
                    if phase.endswith('+alloc'): stats[name][1]+=n
    assert seen==total
    return stats


def verify(data):
    baseline=read(SOURCE)
    previous=dict(sha256=baseline['helpers']['fast'],diagnostic=False)
    assert previous['sha256'] not in data['helpers'].values()
    result=R70['verify'](data,source=SOURCE,previous=previous,classify=classify,check_delta=check_delta)
    result['coverage']=coverage(data,result['profiles']['cpu']['total'])
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=difference)
        evidence['coverage']=classify_stacks(args.results,evidence['profiles'])
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
