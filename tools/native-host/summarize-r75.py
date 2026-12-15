"""R75 passive paths, call order, worker equivalence and matched controls."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import struct
import zlib

from audit_control_series import HERE,read,digest
import passive_trace_r75 as T
from native_passive_r75 import validate

R74=runpy.run_path(str(HERE/'summarize-r74.py'))
R73,R72,R70,EXTRA=(R74[k] for k in ('R73','R72','R70','EXTRA'))
TRIAL=runpy.run_path(str(HERE/'run-passive-r75.py'))
SPLIT=runpy.run_path(str(HERE/'decompose-r73.py'))
SOURCE=R74['EVIDENCE']
EVIDENCE=HERE/'evidence/r75-passive.json'
R68=R70['R68']
LAYERS=R68['LAYERS']+(('System.Diagnostics.Stopwatch',40),)
FRAME=struct.Struct('<5H')


def shadow(lib):
    record=lib['passive']
    assert record['shadow'] is True
    return validate(record['counts'],True)


def classify(run,index):
    a=shadow(run['shadow']['filters_r58'])
    trace=run['trace']['filters_r58']['passive']
    validate(trace['counts'],False)
    TRIAL['same_counts'](run['shadow']['filters_r58']['passive'],trace)
    if index<3:
        assert 'passive' not in run['fast']['filters_r58']
        assert all(a[k]>0 for k in ('single','logical','skipped','positive','local','other'))
    return a


def check_legacy(runs):
    # Check the traversed subset, including a scene where it is empty.
    old=read(R68['EVIDENCE'])['computed']['probes']
    for i,r in enumerate(runs):
        ref=old['work'][i] if i<3 else old['extra'][str(r['seed'])]
        for key in ('calls','logical','skipped','positive','checked'):
            assert r[key]==ref[key]
        assert r['single']==ref['simple'] and r['reads']==ref['callbacks']
        assert r['other']==ref['init']+ref['other']


def deleted(before,after):
    stream=iter(after)
    target=next(stream,None)
    diff=[[0]*len(LAYERS) for _ in range(7200)]
    for item in before:
        if item==target:
            target=next(stream,None)
            continue
        assert 1<=item[0]<=7200 and item[1:] in LAYERS,(item,target)
        diff[item[0]-1][LAYERS.index(item[1:])]+=1
    assert target is None
    raw=b''.join(FRAME.pack(*r) for r in diff)
    return dict(encoded=base64.b64encode(zlib.compress(raw,9)).decode('ascii'),
                sha256=hashlib.sha256(raw).hexdigest())


def check_delta(delta,old,new,run):
    raw=zlib.decompress(base64.b64decode(delta['encoded'],validate=True))
    assert len(raw)==FRAME.size*7200 and hashlib.sha256(raw).hexdigest()==delta['sha256']
    rows=list(FRAME.iter_unpack(raw))
    removed=list(map(sum,zip(*rows)))
    # One outer result for every recognized root, and only evaluated
    # comparisons inside a Boolean connective produce additional boxes.
    n=run['checked']
    q=run['reads']
    assert removed==[n,q,2*q,q-run['single']+n,run['local']],removed
    assert all(a<=b<=2*a and d==2*b and a<=e<=3*a for a,b,d,e,_ in rows)
    count=sum(removed)
    size=sum(n*amount for n,(_,amount) in zip(removed,LAYERS,strict=True))
    assert old['frames']==new['frames']==7200
    assert old['total']-new['total']==count and old['payload']-new['payload']==size
    return dict(count=count,bytes=size,types=removed,frames=sum(any(row) for row in rows))


def verify_post(data,previous,timer,runs):
    fast=dict(sha256=data['helpers']['fast'],diagnostic=False)
    result=[]
    for i,(pair,row,work) in enumerate(zip(data['post'],data['runs'],runs,strict=True)):
        a,b=pair['reference'],pair['candidate']
        assert a['library']==previous and b['library']==fast
        for key in ('token','timer','frames','casts','warm','sha256','counts'):
            assert a[key]==b[key],key
        assert a['token']==row['shadow']['token'] and a['timer']==timer and a['warm']==(i in (1,2))
        ref=data['eq'][max(i-2,0)]
        assert a['frames']==ref['frames'] and a['casts']==ref['casts']
        assert len(bytes.fromhex(a['sha256']))==32
        false,true,watch=a['counts']
        assert all(type(n) is int and n>=0 for n in a['counts'])
        # The six fixed replays have no calls outside the recorded windows.
        assert work['watch']==watch and work['positive']<=true
        assert work['calls']==false+true and work['checked']-work['positive']<=false
        result.append(dict(total=sum(a['counts']),watch=watch,positive=true,negative=false,
                           outside=watch+true+false-work['watch']-work['calls']))
    assert result[1]==result[2]
    assert data['post'][1]['reference']['sha256']==data['post'][2]['reference']['sha256']
    return result


def verify(data):
    study=read(SOURCE)
    previous=dict(sha256=study['helpers']['fast'],diagnostic=False)
    timer=dict(sha256=read(R70['R69']['EVIDENCE'])['helpers']['fast'],diagnostic=False)
    assert previous['sha256'] not in data['helpers'].values()
    result=R70['verify'](data,source=SOURCE,previous=previous,classify=classify,check_delta=R73['check_delta'])
    runs=result['runs']
    check_legacy(runs)
    result['observer']=R72['verify_observer'](data,runs,check_delta)
    result['coverage']=R72['coverage'](data,result['profiles']['cpu']['total'])
    result['groups']=R72['check_groups'](data)
    result['post']=verify_post(data,previous,timer,runs)
    result['split']=SPLIT['verify'](data['split'],data)
    prev,pinned=R70['R67']['reference']()
    separate=[j['source_sha256'] for key in ('pairs','legacy','split') for j in data[key]]
    assert len(set(separate))==6
    fast=dict(sha256=data['helpers']['fast'],diagnostic=False)
    result['legacy']=R70['check_pairs'](data['legacy'],prev,pinned,timer,fast)
    result['modes']=EXTRA['verify'](data['modes'],data['helpers'],timer,check_probe=shadow)
    for stage,arms in data['modes'].items():
        assert arms['native']['info']==study['modes'][stage]['native']['info']
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=R73['difference'])
        evidence['coverage']=R72['classify_stacks'](args.results,evidence['profiles'])
        evidence['groups']=R72['collect_groups'](args.results,evidence['profiles'])
        evidence['observer']=R72['observer'](args.results,deleted)
        evidence['split']=read(args.results/'split/pairs.json')
        evidence['legacy']=read(args.results/'legacy/pairs.json')
        evidence['post']=T.gather(args.results,R70['R68']['token'])
        evidence['modes']=EXTRA['gather'](args.results)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
