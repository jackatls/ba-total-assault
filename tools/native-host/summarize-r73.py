"""R73 raw worker audit, interface call order, profiles and archive checks."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

from audit_control_series import HERE,read
import interface_trace_r73 as T
from native_interface_r73 import LANES,GROUP,SITES,check

R72=runpy.run_path(str(HERE/'summarize-r72.py'))
R70=R72['R70']
TRIAL=runpy.run_path(str(HERE/'run-interface-r73.py'))
EXTRA=runpy.run_path(str(HERE/'modes-r73.py'))
SOURCE=R72['EVIDENCE']
EVIDENCE=HERE/'evidence/r73-interfaces.json'


def classify(run,index):
    shadow,trace=(run[k]['filters_r58']['interface'] for k in ('shadow','trace'))
    if index<3: assert 'interface' not in run['fast']['filters_r58']
    TRIAL['same_counts'](shadow,trace)
    groups={k:Counter() for k in LANES}
    seen=[]
    for j,(a,b) in enumerate(zip(shadow['sites'],trace['sites'],strict=True)):
        check(a,True)
        check(b,False)
        assert a['checked']==a['calls']-a['outside']
        assert not a['hit'] or a['fill']
        if j!=len(SITES)-1: assert not a['alternate']
        if a['checked']: seen.append(j)
        groups[LANES[GROUP[j]]].update({k:v for k,v in a.items() if k!='order'})
    if index<3:
        assert all(g['hit']>0 for g in groups.values())
        assert groups['center']['variance'] and groups['count']['alternate']
    return dict(active=seen,checked=sum(r['checked'] for r in shadow['sites']),groups=groups)


def difference(before,after):
    count=size=0
    for a,b in zip(before,after,strict=True):
        assert a==b and 1<=a[0]<=7200
        count+=1
        size+=a[2]
    return dict(total=count,bytes=size)


def check_delta(delta,a,b,run):
    assert a['sequence']==b['sequence'] and a['frames']==b['frames']==7200
    assert delta['total']==a['total']==b['total'] and delta['bytes']==a['payload']==b['payload']
    assert run['checked']>0
    return delta


def verify_calls(data,previous,timer,site_count=len(SITES)):
    result=[]
    fast=dict(sha256=data['helpers']['fast'],diagnostic=False)
    for i,(row,diag) in enumerate(zip(data['post'],data['runs'],strict=True)):
        a,b=row['reference'],row['candidate']
        assert a['library']==previous and b['library']==fast
        for key in ('token','timer','frames','casts','warm','sha256','counts','methods'):
            assert a[key]==b[key],key
        assert a['token']==diag['shadow']['token'] and a['timer']==timer and a['warm']==(i in (1,2))
        ref=data['eq'][max(i-2,0)]
        assert a['frames']==ref['frames'] and a['casts']==ref['casts']
        assert len(bytes.fromhex(a['sha256']))==32
        sites=diag['shadow']['filters_r58']['interface']['sites']
        assert len(sites)==site_count and a['counts'][:site_count]==[s['calls'] for s in sites]
        tally=[0]*len(SITES)
        distinct=set()
        for lane,method,offset,n in a['methods']:
            assert 0<=lane<len(SITES) and type(n) is int and n>0 and 0<method<0xef5a000
            assert 0x138<=offset<0x100138 and offset%16==8
            tally[lane]+=n
            distinct.add((lane,method,offset))
        assert len(distinct)==len(a['methods']) and tally==a['counts']
        result.append(dict(calls=sum(tally),distinct=len(distinct),targets=len({r[1] for r in distinct})))
    assert result[1]==result[2]
    return result


# This selector consumes the exact profiles identified by each archive.
# A standalone repeat only needs its own paths and R72's committed counts.
SITE_STACKS=(0x126fbd0,0x137cc00,0x1335460,0x12cefe0,0x2cf4f60,0x41ca90)


def paths(root,profiles):
    result=[]
    for i,record in enumerate(profiles['cpu']['rows'],1):
        f=root/'cpu/diag'/f'run-{i:03}/cpu-paths.json'
        assert R70['digest'](f)==record['paths']
        row=Counter()
        for module,pc,stack,n in read(f):
            mask=sum(1<<j for j,key in enumerate(SITE_STACKS) if hex(key) in stack)
            if module=='filters58.dll': mask|=64
            row[str(mask)]+=n
        result.append(row)
    return result


def summarize_paths(data):
    hot=Counter()
    for i,(row,ref) in enumerate(zip(data['path_masks'],data['profiles']['cpu']['rows'],strict=True)):
        assert sum(row.values())==ref['native']
        for key,n in row.items():
            mask=int(key)
            assert str(mask)==key and 0<=mask<128 and type(n) is int and n>0
            if not i: continue
            hot['total']+=n
            if mask&31: hot['sites']+=n
            if mask&32: hot['resolver']+=n
            if mask&33==33: hot['center_resolver']+=n
            if mask&64: hot['helper']+=n
            if mask&95: hot['combined']+=n
            for j,lane in enumerate(LANES):
                if mask&(1<<j): hot[lane]+=n
    return {k:hot[k] for k in (*LANES,'sites','resolver','center_resolver','helper','combined','total')}


def verify(data):
    previous=dict(sha256=read(SOURCE)['helpers']['fast'],diagnostic=False)
    timer=dict(sha256=read(R70['R69']['EVIDENCE'])['helpers']['fast'],diagnostic=False)
    assert previous['sha256'] not in data['helpers'].values()
    result=R70['verify'](data,source=SOURCE,previous=previous,classify=classify,check_delta=check_delta)
    result['coverage']=R72['coverage'](data,result['profiles']['cpu']['total'])
    result['groups']=R72['check_groups'](data)
    result['prior_paths']=summarize_paths(dict(profiles=read(SOURCE)['profiles'],path_masks=data['prior_masks']))
    assert result['prior_paths']['helper']==read(SOURCE)['computed']['coverage']['filters58.dll'][0]
    result['paths']=summarize_paths(data)
    assert result['paths']['helper']==result['coverage']['filters58.dll'][0]
    result['calls']=verify_calls(data,previous,timer)
    split=runpy.run_path(str(HERE/'decompose-r73.py'))
    result['split']=split['verify'](data['split'],data)
    result['modes']=EXTRA['verify'](data['modes'],data['helpers'],timer)
    cases=result['runs']+list(result['modes'].values())
    seen=set().union(*(set(case['active']) for case in cases))
    result['untested']=sorted(set(range(len(SITES)))-seen)
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    parser.add_argument('--prior',type=Path,help='Original archived R72 CPU root, to rebuild prior masks')
    args=parser.parse_args()
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=difference)
        evidence['coverage']=R72['classify_stacks'](args.results,evidence['profiles'])
        evidence['groups']=R72['collect_groups'](args.results,evidence['profiles'])
        evidence['path_masks']=paths(args.results,evidence['profiles'])
        evidence['prior_masks']=(paths(args.prior,read(SOURCE)['profiles']) if args.prior
                                 else read(EVIDENCE)['prior_masks'])
        evidence['split']=read(args.results/'groups73/pairs.json')
        evidence['post']=T.gather(args.results,R70['R68']['token'])
        evidence['modes']=EXTRA['gather'](args.results)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
