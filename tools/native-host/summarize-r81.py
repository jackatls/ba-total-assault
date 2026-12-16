"""Verify generic reads, caller counts, independent R81 processes and two paired controls."""
import argparse
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
import count_static_r81 as Count
import profile_sets_r79 as Profile
from native_static_r81 import GETTERS, signature

R80=runpy.run_path(str(HERE/'summarize-r80.py'))
R78,R67,R70=R80['R78'],R80['R67'],R80['R70']
RUN=runpy.run_path(str(HERE/'run-static-r81.py'))
PAIR=runpy.run_path(str(HERE/'pair-static-r81.py'))
PREV=R80['PREV']
EVIDENCE=HERE/'evidence/r81-static.json'
ORDERS=RUN['ORDERS']
PASSIVE=R78['passive']
MODES=('inline','stack')
GROUPS=dict(Profile.GROUPS,getters={hex(x) for x in GETTERS})


def checked(path,helper,mode):
    r=PASSIVE(path,helper)
    assert r['static_r81']==(signature(mode) if mode else None)
    return r


def profiles(root,base):
    old=Profile.gather(base.parent,groups=GROUPS)
    current=Profile.gather(root,work=root,label='81',groups=GROUPS)
    for j in range(1,16):
        report=read(root/'cpu81/diag'/f'run-{j:03}'/'report.json')
        assert report['static_r81']==signature('stack') and report['timing_is_diagnostic']
    return dict(old=old,current=current)


def gather(root):
    prev,pinned=R67['reference']()
    ref=read(R78['EVIDENCE'])
    base=root.parent/'r79-locality/second'
    keys=read(PREV)['second']['lib']['fast']
    data=dict(reference=digest(PREV),eq=[],search=[],counts=Count.gather(root),
              profiles=profiles(root,base),pilot={},pairs={})
    for mode in MODES:
        rows=[]
        for n in range(1,4):
            path=root/mode/f'run-{n:03}'
            r=checked(path,ref['helpers']['C'],mode)
            row=R80['pilot'](path,n,pinned['pools_r59'],ref,keys)
            rows.append(dict(row,static=r['static_r81']))
        data['pilot'][mode]=rows
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'stack')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,'stack')
        data['eq'].append(dict(R67['gather_trace'](path,case),static=r['static_r81']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'stack')
        assert read(path/'request.json')['static_r81']=='stack'
        data['search'].append(dict(R67['gather_search'](path,case),static=r['static_r81']))
    for folder,control in [('pair','original'),('inline-pair','inline')]:
        data['pairs'][control]=gather_pair(root/folder,ref,control)
    data['jobs']=gather_jobs(root,base,prev,ref)
    return data


def gather_pair(pair,ref,control):
    jobs=read(pair/'pairs.json')
    for j,job in enumerate(jobs,1):
        dest=pair/f'pair-{j}'
        src=PAIR['prepare']((HERE/'run-battle.py').read_text('utf8'),job['order'],control)
        a='                  filters_r58=filters.report() if filters else None,'
        expected=src.replace(a,a+' pair_mode70=mode70,')
        assert (dest/'run-battle.py').read_bytes()==expected.encode()
        assert digest(dest/'run-battle.py')==job['source_sha256']
        modes=[]
        for n,row in enumerate(samples(job)):
            path=dest/'runs'/f'run-{n+1:03}'
            r=checked(path,ref['helpers']['C'],'stack' if row['arm']=='B' else control)
            modes.append(r['static_r81']['mode'])
            assert dict(RUN['B']['sample'](path,RUN['R67']['COMMON'],n),arm=r['pair_mode70'])==row
        job['modes']=modes
    return jobs


def gather_jobs(root,base,prev,ref):
    jobs=[]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dest=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            assert read(dest.with_suffix('.command.json'))==RUN['command'](
                base/(src+'.command.json'),dest,'stack' if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            mode='stack' if arm=='D' else None
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode)
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,static=r['static_r81']))
    return jobs


def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    assert digest(R78['EVIDENCE'])==read(PREV)['reference']
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(PREV)['second']['lib']['fast']
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    active=pinned
    assert set(data['pilot'])==set(MODES) and set(data['pairs'])=={'inline','original'}
    for mode in MODES:
        rows=data['pilot'][mode]
        assert len(rows)==3
        for i,row in enumerate(rows,1):
            assert row['index']==i and row['sha256']==active['pools_r59'] and not row['diagnostic']
            assert row['static']==signature(mode) and row['windows']==148
    for job in data['jobs']:
        assert job['static']==(signature('stack') if job['arm']=='D' else None)
    result=R80['series'](dict(data,lib=active['pools_r59']),prev,ref,active,timer,enabled)
    result['counts']=Count.verify(data['counts'])
    result['profiles']={k:Profile.verify(v) for k,v in data['profiles'].items()}
    original=read(PREV)['profile']
    for row,record in zip(data['profiles']['old'],original,strict=True):
        assert row['paths']==record['paths']
        assert {k:v for k,v in row['counts'].items() if k!='getters'}==record['counts']
    for k in ('old','current'):
        assert result['profiles'][k]['getters']>0
    result['pairs']={}
    for control,pairs in data['pairs'].items():
        for item in pairs:
            assert item['modes']==['stack' if x=='B' else control for x in item['order']]
        result['pairs'][control]=R70['check_pairs'](pairs,prev,active,timer,enabled)
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==signature('stack')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),active)
    assert scores==ref['computed']['scores']
    result['scores']=scores
    for row,case in zip(data['search'],ref['search'],strict=True):
        assert row['static']==signature('stack')
        for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                    'steps_r54','filters_r58','marks_r55','query_r51','control_r60'):
            assert row[key]==case[key],key
        R67['check_stack'](row,active,case['pools_r59'])
        assert min(row['observed'],row['gc'])>0
    assert len(data['search'])==12
    result['valid']=sum(r['valid'] for r in data['search'])
    result['casts']=sum(r['casts'] for r in data['search'])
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
