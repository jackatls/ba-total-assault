"""Validate R91 ordered frame dispatch, fixed inputs, accepted casts and all individual timings."""
import argparse
from native_frame_r91 import COUNTS, STAGES
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
from native_static_r81 import signature as static
from native_reads_r82 import signature

R83=runpy.run_path(str(HERE/'summarize-r83.py'))
R82,R81,R80,R78,R67,R70=(R83[x] for x in ('R82','R81','R80','R78','R67','R70'))
RUN=runpy.run_path(str(HERE/'run-frame-r91.py'))
PAIR=dict(prepare=RUN['prepare'],CASES={'pair':(0,1)})
PREV=R83['EVIDENCE']
ORDERS=RUN['ORDERS']
MODES=('fast','trace')
LIB=RUN['library']
checked=R83['checked']


def gather(root):
    rev=91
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
            row=R83['pilot'](path,ref,lib[mode],'fast' if mode=='fast' else 'shadow',n)
            r=read(path/'report.json')
            rows.append(dict(row,frame=r['frame_r91'],batches=r['marks_r55']['batches']))
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,LIB(root))
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],frame=r['frame_r91']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['hash_r47'])==LIB(root)
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],frame=r['frame_r91']))
    data['pairs']={case:gather_pair(root/case,ref) for case in PAIR['CASES']}
    data['jobs']=gather_jobs(root,base,prev,ref)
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
        job['frame']=[]
        for n,row in enumerate(samples(job)):
            path=dest/'runs'/f'run-{n+1:03}'
            r=checked(path,ref['helpers']['C'],'full')
            modes.append(r['digest_r83'])
            job['frame'].append(r['frame_r91'])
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
            layers=[]
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
                events.append(r['digest_r83'])
                layers.append(r['frame_r91'])
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81'],events=events,layers=layers))
    return jobs


def active(lib,mode=1,frames=7200):
    return dict(mode=mode,sha256=lib,diagnostic=False,frames=frames if mode else 0)


def pilot(data,base,pinned):
    lib=data['lib']
    assert set(lib)==set(data['pilot'])==set(MODES) and len(set(lib.values()))==2
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    totals=[]
    for i in range(3):
        for mode in MODES:
            assert len(data['pilot'][mode])==3
            row=data['pilot'][mode][i]
            assert row['index']==i+1 and row['hash_r47']['sha256']==lib[mode]
            assert row['timing_is_diagnostic']==(mode!='fast') and row['batches']>0
            assert row['static_r81']==static('stack') and row['reads_r82']==signature('full')
            assert row['stats_r61']==dict(sha256=pinned['stats_r61'],diagnostic=False)
            R83['event'](row['digest_r83'],reference=base['eq'][0]['events'])
            t=row['frame']
            assert t['sha256']==lib[mode] and t['diagnostic']==(mode!='fast') and t['mode']==1
            if mode=='fast':
                assert t==active(lib['fast'])
                continue
            totals.append(partition(t,i))
    return totals


def partition(t,i):
    assert t['frames']==7200 and t['frequency']>0
    counts=t['counts']
    assert set(counts)==set(COUNTS) and set(t['ticks'])==set(STAGES)
    assert all(type(v) is int and v>=0 for v in counts.values())
    assert counts['progress']==counts['special']+counts['virtual']==t['frames']
    assert counts['party']==counts['actors']+counts['custom']>0
    assert 0<counts['suppressed']<=counts['actors']
    assert counts['decision_first']==counts['decision_second']>0
    assert counts['cold_dispatch']==int(not i)
    if i: assert counts['decision_first']==counts['party']
    cost=dict(t['ticks'])
    cost['party']=cost.pop('party_inside_entities')
    cost['entities']-=cost['party']
    assert all(type(v) is int and v>0 for v in cost.values())
    return {k:round(1000*v/t['frequency'],5) for k,v in cost.items()}


def verify(data):
    assert data['rev']==91 and data['reference']==digest(PREV)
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
    changed=dict(pinned,hash_r47=fast['sha256'])
    main=base['eq'][0]['events']
    for job in data['jobs']:
        old=job['arm']=='A'
        assert job['static']==(None if old else static('stack'))
        assert job['reads']==(None if old else signature('full'))
        assert len(job['events'])==7 and job['layers']==[fast if job['arm']=='D' else None]*7
        for e in job['events']:
            if old: assert e is None
            else: R83['event'](e,reference=main)
    result=R80['series'](dict(data,lib=fast['sha256']),prev,ref,pinned,timer,enabled,changed='hash_r47')
    result['coverage']=coverage
    result['pairs']={}
    assert set(data['pairs'])==set(PAIR['CASES'])
    for case,arms in PAIR['CASES'].items():
        for job in data['pairs'][case]:
            assert len(job['events'])==len(job['order'])
            assert job['frame']==[active(fast['sha256'],arms[int(k=='B')]) for k in job['order']]
            for e in job['events']: R83['event'](e,reference=main)
        result['pairs'][case]=R70['check_pairs'](data['pairs'][case],prev,changed,timer,enabled)
    for part in ('eq','search'):
        for row,baseline in zip(data[part],base[part],strict=True):
            assert row['steps_r54']==timer and row['frame']==active(fast['sha256'],frames=row['frames'])
            R83['event'](row['events'],reference=baseline['events'])
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),changed)
    assert scores==ref['computed']['scores']
    result['scores']=scores
    for row,case in zip(data['search'],ref['search'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                    'filters_r58','marks_r55','query_r51','control_r60'):
            assert row[key]==case[key],key
        R67['check_stack'](row,changed,case['pools_r59'])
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
            args.write.write_bytes((json.dumps(evidence,separators=(',',':'),allow_nan=False)+'\n').encode())
    else:
        evidence=read(HERE/'evidence/r91-frame.json')
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
