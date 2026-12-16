"""Rebuild and validate R86/R87 against frozen R83 and R77 data."""
import argparse
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
from native_static_r81 import signature as static
from native_reads_r82 import signature

R77=runpy.run_path(str(HERE/'summarize-r77.py'))
R83=runpy.run_path(str(HERE/'summarize-r83.py'))
R82,R81,R80,R78,R67,R70=(R83[x] for x in ('R82','R81','R80','R78','R67','R70'))
RUN=runpy.run_path(str(HERE/'run-marks-r86.py'))
PAIR=runpy.run_path(str(HERE/'pair-marks-r86.py'))
PREV=R83['EVIDENCE']
ORDERS=RUN['ORDERS']
MODES=('fast','trace','shadow')
LIB=RUN['library']
checked=R83['checked']


def gather(root,rev):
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
            if mode!='fast':
                assert r['steps_trace_r54']['digest']==digest(path/'coroutine-boundaries.bin')
            rows.append(dict(row,timer=r['steps_r54'],trace=r['steps_trace_r54']))
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,LIB(root))
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['steps_r54'])==LIB(root)
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83']))
    data['pairs']=gather_pair(root/'pair',ref)
    data['jobs']=gather_jobs(root,base,prev,ref)
    return data


def gather_pair(pair,ref):
    jobs=read(pair/'pairs.json')
    for j,job in enumerate(jobs,1):
        dest=pair/f'pair-{j}'
        src=PAIR['prepare']((HERE/'run-battle.py').read_text('utf8'),job['order'])
        a='                  filters_r58=filters.report() if filters else None,'
        expected=src.replace(a,a+' pair_mode70=mode70,')
        assert (dest/'run-battle.py').read_bytes()==expected.encode()
        assert digest(dest/'run-battle.py')==job['source_sha256']
        modes=[]
        for n,row in enumerate(samples(job)):
            path=dest/'runs'/f'run-{n+1:03}'
            r=checked(path,ref['helpers']['C'],'full')
            modes.append(r['digest_r83'])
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
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
                events.append(r['digest_r83'])
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81'],events=events))
    return jobs


def pilot(data,base,pinned):
    runs=read(R77['EVIDENCE'])['runs']
    lib=data['lib']
    assert set(lib)==set(data['pilot'])==set(MODES) and len(set(lib.values()))==3
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    assert base['eq'][0]['steps_r54']['sha256'] not in lib.values()
    for mode in MODES:
        assert len(data['pilot'][mode])==3
        for i,row in enumerate(data['pilot'][mode],1):
            assert row['index']==i and row['hash_r47']['sha256']==pinned['hash_r47']
            assert row['timing_is_diagnostic']==(mode!='fast')
            assert row['static_r81']==static('stack') and row['reads_r82']==signature('full')
            assert row['stats_r61']==dict(sha256=pinned['stats_r61'],diagnostic=False)
            R83['event'](row['digest_r83'],reference=base['eq'][0]['events'])
            t=row['timer']
            assert t['sha256']==lib[mode] and t['diagnostic']==(mode!='fast')
            if mode=='fast':
                assert row['trace'] is None
                continue
            assert row['trace']==runs[i-1]['shadow']['trace']
            c=R77['chains'](t,mode=='shadow')
            other=runs[i-1][mode]['steps_r54']
            assert c==other['chains']['counts'] and t['timers']==other['timers']
            v=t['chains']
            assert 0<v['repeated86']<=c['late']
            if data['rev']==87:
                tries,alias,terminal,blocks=v['columns87']
                assert min(tries,alias,terminal,blocks)>=0 and tries>=alias+terminal+blocks
                assert 0<blocks*4<=v['repeated86']
            else: assert 'columns87' not in v
    total=[]
    for a,b in zip(data['pilot']['shadow'],data['pilot']['trace'],strict=True):
        x,y=[row['timer']['chains'] for row in (a,b)]
        assert x==dict(y,shadow=True)
        total.append(dict(repeated=x['repeated86'],late=x['counts']['late'],
                          blocks=x.get('columns87'),boundaries=a['trace']['boundaries']))
    return total


def verify(data,rev):
    assert rev in (86,87) and data['rev']==rev and data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    base=read(PREV)
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(R81['PREV'])['second']['lib']['fast']
    pinned['stats_r61']=read(R82['EVIDENCE'])['lib']['fast']
    pinned['hash_r47']=base['lib']['fast']
    timer=base['eq'][0]['steps_r54']
    enabled=base['eq'][0]['filters_r58']
    coverage=pilot(data,base,pinned)
    fast=dict(sha256=data['lib']['fast'],diagnostic=False)
    main=base['eq'][0]['events']
    for job in data['jobs']:
        old=job['arm']=='A'
        assert job['static']==(None if old else static('stack'))
        assert job['reads']==(None if old else signature('full'))
        assert len(job['events'])==7
        for e in job['events']:
            if old: assert e is None
            else: R83['event'](e,reference=main)
    result=R80['series'](dict(data,lib=fast['sha256']),prev,ref,pinned,timer,enabled,changed='steps_r54')
    result['coverage']=coverage
    for job in data['pairs']:
        assert len(job['events'])==len(job['order'])
        for e in job['events']: R83['event'](e,reference=main)
    result['pairs']=R70['check_pairs'](data['pairs'],prev,pinned,fast,enabled)
    for part in ('eq','search'):
        for row,baseline in zip(data[part],base[part],strict=True):
            assert row['steps_r54']==fast
            R83['event'](row['events'],reference=baseline['events'])
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=fast,filters_r58=enabled),pinned)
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


def main(rev):
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=gather(args.results.resolve(),rev)
        evidence['computed']=verify(evidence,rev)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(HERE/f'evidence/r{rev}-timers.json')
        assert verify(evidence,rev)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
