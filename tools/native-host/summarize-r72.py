"""R72 independent full-battle and per-allocation verification."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import runpy
import struct
import zlib

from audit_control_series import HERE, read
from native_dispatch_r72 import LANES, WATCH, check

R71=runpy.run_path(str(HERE/'summarize-r71.py'))
R70=R71['R70']
TRIAL=runpy.run_path(str(HERE/'run-dispatch-r72.py'))
SOURCE=R71['EVIDENCE']
EVIDENCE=HERE/'evidence/r72-dispatch.json'
classify_stacks=R71['classify_stacks']
coverage=R71['coverage']
MANAGER='MX.Logic.Coroutine.BattleCoroutineManager.'
LABELS=[MANAGER+'<>c__DisplayClass14_0',MANAGER+'<>c__DisplayClass15_0',
        'System.Predicate<'+MANAGER+'CoroutineInfo>']


def classify(run,index):
    shadow,trace=(run[k]['filters_r58']['dispatch'] for k in ('shadow','trace'))
    if index<3:
        assert 'dispatch' not in run['fast']['filters_r58']
    TRIAL['same_counts'](shadow,trace)
    for lane in LANES:
        c=check(shadow[lane],lane,True)
        check(trace[lane],lane,False)
        if index<3:
            assert c['calls'] and c['order']
            if lane=='start': assert c['added']
            elif lane=='stop': assert c['hit'] and c['miss']
            else: assert c['empty'] and c['pending']
    w=shadow['watch']
    assert set(w)==set(WATCH) and all(type(v) is int and v>=0 for v in w.values())
    assert shadow['start']['added']<=w['first']<=shadow['start']['calls']
    assert bool(w['depth'])==bool(w['first']) and max(w.values())<=w['first']
    if w['depth']>1: assert shadow['start']['nested']
    return {k:shadow[k] for k in (*LANES,'watch')}


def difference(before,after):
    """Account for every omitted closure or delegate, in its original frame."""
    it=iter(after)
    target=next(it,None)
    frames=[[0,0,0] for _ in range(7200)]
    for event in before:
        if event==target:
            target=next(it,None)
            continue
        frame,name,size=event
        assert 1<=frame<=7200 and name in LABELS,(event,target)
        index=LABELS.index(name)
        assert size==(24,24,128)[index],event
        frames[frame-1][index]+=1
    assert target is None
    assert all(0<=p-2*s-t<=2 for s,t,p in frames)
    raw=b''.join(struct.pack('<HHH',*r) for r in frames)
    return dict(labels=LABELS,sha256=hashlib.sha256(raw).hexdigest(),
                encoded=base64.b64encode(zlib.compress(raw,9)).decode('ascii'))


def check_delta(delta,a,b,run):
    raw=zlib.decompress(base64.b64decode(delta['encoded'],validate=True))
    assert len(raw)==43200 and hashlib.sha256(raw).hexdigest()==delta['sha256']
    assert delta['labels']==LABELS
    frames=list(struct.iter_unpack('<HHH',raw))
    assert all(0<=p-2*s-t<=2 for s,t,p in frames)
    starts,stops,predicates=map(sum,zip(*frames))
    assert starts==run['start']['added'] and stops==run['stop']['hit']+run['stop']['miss']
    assert predicates==2*starts+stops+run['update']['empty']+run['late']['empty']
    total=starts+stops+predicates
    size=24*(starts+stops)+128*predicates
    assert a['frames']==b['frames']==7200 and a['total']-b['total']==total
    assert a['payload']-b['payload']==size
    return dict(total=total,bytes=size,frames=sum(any(row) for row in frames),
                starts=starts,stops=stops,predicates=predicates)


def boundaries(root):
    """Rerun the original R69 boundary tracer with only the R72 fast filter changed."""
    TRIAL['B']['pin'](8)
    dest=root/'boundary'
    dest.mkdir()
    src=root.parent/'r69-probe'
    timer=src/'pilot/trace.dll'
    assert R70['digest'](timer)==read(R70['R69']['EVIDENCE'])['helpers']['trace']
    for sub in ('pilot/trace','extra/609-trace','extra/932-trace','extra/314159-trace'):
        cmd=src/(sub+'.command.json')
        template=read(cmd)
        assert Path(template[template.index('--experimental-coroutine-cleanup')+1])==timer
        folder=dest/sub
        folder.parent.mkdir(exist_ok=True)
        TRIAL['launch'](cmd,folder,timer,root/'live/filters58.dll')


def retained(before,after):
    """One compulsory flagged pass and one optional pending pass per traversal."""
    assert len(before)%16==0 and len(after)%8==0
    j=0
    omitted=[0,0]
    for i in range(0,len(before),16):
        assert before[i:i+8]==after[j:j+8],i
        j+=8
        if before[i+8:i+16]==after[j:j+8]:
            j+=8
        else:
            # The first regular traversal is initialization, outside R55.
            # The remaining pairs alternate regular and late for each frame.
            assert i>0
            omitted[(i//16-1)%2]+=1
    assert j==len(after)
    return omitted


def collect_boundaries(root):
    r=R70['R69']
    ctrl=read(r['EVIDENCE'])
    cases=R70['R67']['reference']()[0]['eq']['cases']
    rows=[]
    for i,(ref,source) in enumerate(zip([cases[0]]*3+cases[1:],ctrl['runs'],strict=True)):
        sub=f'pilot/trace/run-{i+1:03}' if i<3 else f"extra/{ref['seed']}-trace"
        folder=root/'boundary'/sub
        data=r['diagnostic'](folder,'trace',ref)
        path=root.parent/'r69-probe'/sub/'coroutine-boundaries.bin'
        assert R70['digest'](path)==source['trace']['trace']['digest']
        data['omitted']=retained(path.read_bytes(),(folder/path.name).read_bytes())
        rows.append(data)
    return rows


def verify_boundaries(rows,work,fast):
    ctrl=read(R70['R69']['EVIDENCE'])
    result=[]
    for row,run,source in zip(rows,work,ctrl['runs'],strict=True):
        ref=source['trace']
        for k in ('token','warm','steps_r54','condition'):
            assert row[k]==ref[k],k
        assert row['filters_r58']==dict(sha256=fast,diagnostic=False)
        trace=row['trace']
        expected=ref['trace']
        assert trace['steps']==expected['steps'] and trace['moves']==expected['moves']
        assert len(bytes.fromhex(trace['digest']))==32
        omitted=row['omitted']
        assert omitted==[run['update']['empty'],run['late']['empty']]
        assert run['update']['calls']==run['late']['calls']+1
        assert expected['boundaries']==2*(run['update']['calls']+run['late']['calls'])
        assert trace['boundaries']+sum(omitted)==expected['boundaries']
        result.append(dict(original=expected['boundaries'],kept=trace['boundaries'],
                           skipped=sum(omitted)))
    return result


# Trace how often large caller groups intersect. Do not sum inclusive times.
GROUPS=R70['R66']['R62']['GROUPS']
PATHS={
    'entities':{'0x1403010'},'effects':GROUPS['effects'],'targets':GROUPS['target'],
    'passive':GROUPS['passive'],'evaluator':{'0x12362d0','0x122a7f0'},
    'timers':GROUPS['coroutine'],'allocator':GROUPS['allocator'],
}


def collect_groups(root,profiles):
    rows=[]
    for i,record in enumerate(profiles['cpu']['rows'],1):
        path=root/'cpu/diag'/f'run-{i:03}/cpu-paths.json'
        assert R70['digest'](path)==record['paths']
        groups={}
        for module,_,stack,n in read(path):
            mask=sum(1<<j for j,sites in enumerate(PATHS.values()) if sites.intersection(stack))
            if module=='steps54.dll': mask|=1<<5
            if module=='pools59.dll': mask|=1<<6
            groups[str(mask)]=groups.get(str(mask),0)+n
        rows.append(groups)
    return rows


def check_groups(data):
    stats={k:[0,0] for k in (*PATHS,'union','intersection','evaluation_passive')}
    for i,(row,cpu) in enumerate(zip(data['groups'],data['profiles']['cpu']['rows'],strict=True)):
        assert sum(row.values())==sum(cpu['phase'].values())
        assert sum(n for k,n in row.items() if int(k)&64)==sum(
            n for k,n in cpu['phase'].items() if k.endswith('+alloc'))
        for key,n in row.items():
            bits=int(key)
            assert str(bits)==key and 0<=bits<1<<len(PATHS) and type(n) is int and n>0
            if not i: continue
            hit={k for j,k in enumerate(PATHS) if bits&(1<<j)}
            if len(hit)>1: hit.add('intersection')
            if hit: hit.add('union')
            if {'evaluator','passive'}<=hit: hit.add('evaluation_passive')
            for k in hit:
                stats[k][0]+=n
                if 'allocator' in hit: stats[k][1]+=n
    return stats


def guarded(delta,a,b,run):
    # The general R47 counter turns on the callback bit. The production
    # helper must stay in the conservative path for the entire census.
    assert delta==difference([],[])
    for k in ('sequence','frames','payload','total'):
        assert a[k]==b[k],k
    return dict(total=0,bytes=0,frames=0)


def observer(root,compare=difference):
    helper=R70['digest'](root/'observer/observer.dll')
    rows=[]
    for i in range(1,4):
        rel=f'census/diag/run-{i:03}'
        before=root/'profiles/reference'/rel
        after=root/'observer'/rel
        row=R70['R68']['details'](after,True)
        row['events']=R70['R66']['R60']['R59']['census'](after)
        row['delta']=compare(*(R70['R66']['stream'](p) for p in (before,after)))
        rows.append(row)
    return dict(sha256=helper,rows=rows)


def verify_observer(data,runs,check=check_delta):
    info=data['observer']
    assert len(bytes.fromhex(info['sha256']))==32 and info['sha256'] not in data['helpers'].values()
    expected=data['profiles']['census']['reference']
    rows=info['rows']
    assert len(rows)==3 and rows[1]['delta']==rows[2]['delta'] and rows[1]['events']==rows[2]['events']
    measured=[]
    for i,(row,ref) in enumerate(zip(rows,expected,strict=True)):
        assert row['filters_r58']==dict(sha256=info['sha256'],diagnostic=False)
        assert set(row)==set(ref)|{'delta'} and row['profile']
        for k in set(ref)-{'events','report','filters_r58'}:
            assert row[k]==ref[k],k
        measured.append(check(row['delta'],ref['events'],row['events'],runs[i]))
    return measured


def verify(data):
    baseline=read(SOURCE)
    previous=dict(sha256=baseline['helpers']['fast'],diagnostic=False)
    assert previous['sha256'] not in data['helpers'].values()
    result=R70['verify'](data,source=SOURCE,previous=previous,classify=classify,check_delta=guarded)
    result['observed']=verify_observer(data,result['runs'])
    result['coverage']=coverage(data,result['profiles']['cpu']['total'])
    result['groups']=check_groups(data)
    result['boundaries']=verify_boundaries(data['boundaries'],result['runs'],data['helpers']['fast'])
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    parser.add_argument('--boundaries',type=Path,help='Run the independent R69 coroutine trace')
    args=parser.parse_args()
    if args.boundaries:
        boundaries(args.boundaries.resolve())
        raise SystemExit(0)
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=difference)
        evidence['coverage']=classify_stacks(args.results,evidence['profiles'])
        evidence['boundaries']=collect_boundaries(args.results)
        evidence['groups']=collect_groups(args.results,evidence['profiles'])
        evidence['observer']=observer(args.results)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
