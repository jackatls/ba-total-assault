"""Audit persistent entity rows, actual call coverage, paired ablations and full battles."""
import argparse
from collections import Counter
from native_store_r88 import check
import observe_store_r88 as History
import profile_store_r88 as Profile
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
from native_static_r81 import signature as static
from native_reads_r82 import signature

R83=runpy.run_path(str(HERE/'summarize-r83.py'))
R82,R81,R80,R78,R67,R70=(R83[x] for x in ('R82','R81','R80','R78','R67','R70'))
RUN=runpy.run_path(str(HERE/'run-store-r88.py'))
PAIR=runpy.run_path(str(HERE/'pair-store-r88.py'))
PREV=R83['EVIDENCE']
ORDERS=RUN['ORDERS']
MODES=('fast','trace','shadow')
LIB=RUN['library']
checked=R83['checked']


def gather(root):
    rev=88
    prev,_=R67['reference']()
    ref=read(R78['EVIDENCE'])
    base=root.parent/'r83-events'
    assert LIB(root).name==f'fast{rev}.dll'
    lib={k:digest(LIB(root,k)) for k in MODES}
    data=dict(rev=rev,reference=digest(PREV),lib=lib,eq=[],search=[],pilot={},pairs={})
    for mode in MODES:
        rows=data['pilot'][mode]=[]
        for n in range(1,4):
            path=root/mode/f'run-{n:03}'
            row=R83['pilot'](path,ref,read(PREV)['lib']['fast'],'fast' if mode=='fast' else 'shadow',n)
            r=read(path/'report.json')
            rows.append(dict(row,store=r['store_r88'],batches=r['marks_r55']['batches']))
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,LIB(root))
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],store=r['store_r88']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['helpers'])==root/'helpers'
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],store=r['store_r88']))
    assert digest(root/'helpers/ba-entity-traversal.dll')==lib['fast']
    data['pairs']={case:gather_pair(root/case,ref) for case in PAIR['CASES']}
    data['jobs']=gather_jobs(root,base,prev,ref)
    data['history']=History.run(root,False)
    data['profiles']=dict(base=Profile.gather(base,'83'),new=Profile.gather(root,'88b',lib['fast']))
    return data


def gather_pair(pair,ref):
    jobs=read(pair/'pairs.json')
    for j,job in enumerate(jobs,1):
        dest=pair/f'pair-{j}'
        src=PAIR['prepare']((HERE/'run-battle.py').read_text('utf8'),job['order'],pair.name)
        a='                  filters_r58=filters.report() if filters else None,'
        expected=src.replace(a,a+' pair_mode70=mode70,')
        assert (dest/'run-battle.py').read_bytes()==expected.encode()
        assert digest(dest/'run-battle.py')==job['source_sha256']
        modes=[]
        job['store']=[]
        for n,row in enumerate(samples(job)):
            path=dest/'runs'/f'run-{n+1:03}'
            r=checked(path,ref['helpers']['C'],'full')
            modes.append(r['digest_r83'])
            job['store'].append(r['store_r88'])
            assert dict(RUN['B']['sample'](path,RUN['R67']['COMMON'],n),arm=r['pair_mode70'])==row
        job['events']=modes
    return jobs


def gather_jobs(root,base,prev,ref):
    jobs=[]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dest=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            assert read(dest.with_suffix('.command.json'))==RUN['command'](
                base/(src+'.command.json'),dest,LIB(root) if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            mode='full' if arm!='A' else None
            events=[]
            stores=[]
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
                events.append(r['digest_r83'])
                stores.append(r['store_r88'])
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81'],events=events,stores=stores))
    return jobs


def active(lib,mode=2):
    return dict(mode=mode,sha256=lib,diagnostic=False)


def pilot(data,base,pinned):
    lib=data['lib']
    assert set(lib)==set(data['pilot'])==set(MODES) and len(set(lib.values()))==3
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    totals=[]
    for i in range(3):
        for mode in MODES:
            assert len(data['pilot'][mode])==3
            row=data['pilot'][mode][i]
            assert row['index']==i+1 and row['hash_r47']['sha256']==pinned['hash_r47']
            assert row['timing_is_diagnostic']==(mode!='fast') and row['batches']>0
            assert row['static_r81']==static('stack') and row['reads_r82']==signature('full')
            assert row['stats_r61']==dict(sha256=pinned['stats_r61'],diagnostic=False)
            R83['event'](row['digest_r83'],reference=base['eq'][0]['events'])
            t=row['store']
            assert t['sha256']==lib[mode] and t['diagnostic']==(mode!='fast') and t['mode']==2
            if mode=='fast':
                assert t==active(lib['fast'])
                continue
            assert t['shadow']==(mode=='shadow') and len(t['phases'])==11
            for j,p in enumerate(t['phases']):
                check(p,j>=9)
                if j<9: assert p['calls']==7200
                else: assert not any(p[k] for k in ('hit','build','age','fallback','empty'))
        a,b=[data['pilot'][mode][i] for mode in ('shadow','trace')]
        assert a['batches']==b['batches']
        phases=a['store']['phases']
        assert phases==b['store']['phases']
        total=Counter()
        for phase in phases:
            total.update(phase)
        del total['order']
        assert all(total[k]>0 for k in ('hit','build','age','passive','item','aura','projectile'))
        assert phases[9]['character']>0
        totals.append(dict(total,batches=a['batches']))
    return totals


def verify(data):
    assert data['rev']==88 and data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    base=read(PREV)
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(R81['PREV'])['second']['lib']['fast']
    pinned['stats_r61']=read(R82['EVIDENCE'])['lib']['fast']
    pinned['hash_r47']=base['lib']['fast']
    timer=base['eq'][0]['steps_r54']
    enabled=base['eq'][0]['filters_r58']
    coverage=pilot(data,base,pinned)
    fast=active(data['lib']['fast'])
    main=base['eq'][0]['events']
    for job in data['jobs']:
        old=job['arm']=='A'
        assert job['static']==(None if old else static('stack'))
        assert job['reads']==(None if old else signature('full'))
        assert len(job['events'])==7 and job['stores']==[fast if job['arm']=='D' else None]*7
        for e in job['events']:
            if old: assert e is None
            else: R83['event'](e,reference=main)
    result=R80['series'](dict(data,lib=fast['sha256']),prev,ref,pinned,timer,enabled,changed='store_r88')
    result['coverage']=coverage
    result['profiles']=dict(base=Profile.verify(data['profiles']['base'],base['profiles']['current']),
                            new=Profile.verify(data['profiles']['new']))
    extra=data['history']
    assert len(bytes.fromhex(extra['library']))==32 and extra['library'] not in data['lib'].values()
    for hist,trace in zip(extra['runs'],data['pilot']['trace'],strict=True):
        assert len(bytes.fromhex(hist['report']))==32
        History.verify(hist['history'],trace['store']['phases'])
    result['pairs']={}
    assert set(data['pairs'])==set(PAIR['CASES'])
    for case,arms in PAIR['CASES'].items():
        for job in data['pairs'][case]:
            assert len(job['events'])==len(job['order'])
            assert job['store']==[active(fast['sha256'],arms[int(k=='B')]) for k in job['order']]
            for e in job['events']: R83['event'](e,reference=main)
        result['pairs'][case]=R70['check_pairs'](data['pairs'][case],prev,pinned,timer,enabled)
    for part in ('eq','search'):
        for row,baseline in zip(data[part],base[part],strict=True):
            assert row['steps_r54']==timer and row['store']==fast
            R83['event'](row['events'],reference=baseline['events'])
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),pinned)
    assert scores==ref['computed']['scores']
    result['scores']=scores
    for row,case in zip(data['search'],ref['search'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                    'filters_r58','marks_r55','query_r51','control_r60'):
            assert row[key]==case[key],key
        R67['check_stack'](row,pinned,case['pools_r59'])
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
        evidence=gather(args.results.resolve())
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(HERE/'evidence/r88-store.json')
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
