"""Reconstruct R83 from raw offline data or independently validate the portable archive."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
from native_digest_r83 import check
from native_static_r81 import signature as static
from native_reads_r82 import signature
import audit_digests_r83 as Audit
import alloc_digests_r83 as Alloc
import audit_search_r83 as Search
import profile_sets_r79 as Profile

R82=runpy.run_path(str(HERE/'summarize-r82.py'))
R81,R80,R78,R67,R70=(R82[x] for x in ('R81','R80','R78','R67','R70'))
RUN=Audit.RUN
PAIR=runpy.run_path(str(HERE/'pair-digests-r83.py'))
PREV=Audit.PREV
EVIDENCE=HERE/'evidence/r83-events.json'
ORDERS=RUN['ORDERS']
MODES=('fast','shadow')


def checked(path,helper,mode,*,old=False):
    r=R82['checked'](path,helper,None if old else 'full',old=old)
    if mode:
        e=check(r['digest_r83'])
        assert e['mode']==mode and not e['shadow']
    else:
        assert r['digest_r83'] is None
    return r


def pilot(path,ref,lib,mode,n):
    r=R81['checked'](path,ref['helpers']['C'],'stack')
    cfg=read(path/'configuration.json')
    assert cfg['initial']==dict(StageId='1122107',RandomSeed=371,BattleDurationInFrame=7200)
    assert cfg['checkpoint_frames']==600 and r['reused_data']==(n>1)
    assert r['worker_affinity_mask']==256 and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['timing_is_diagnostic']==(mode=='shadow') and r['completed'] and r['updates']==7200
    assert r['accepted_steps']==r['submitted_steps']==r['planned_steps']==52
    base=ref['jobs'][0]['constants']
    assert digest(path/'inputs.jsonl')==base['inputs_sha256']
    assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==base['casts_sha256']
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==base['checkpoints_sha256']
    assert r['hash_r47']['sha256']==lib
    return dict(index=n,report=digest(path/'report.json'),
                **{k:r[k] for k in ('hash_r47','stats_r61','reads_r82','digest_r83','timing_is_diagnostic','static_r81')})


def profile(folder,label,lib,stats):
    rows=Profile.gather(folder,work=folder,label=label,groups=R81['GROUPS'])
    for i,row in enumerate(rows,1):
        path=folder/('cpu'+label)/'diag'/f'run-{i:03}'
        r=read(path/'report.json')
        assert r['static_r81']==static('stack') and r['timing_is_diagnostic']
        assert r['stats_r61']==dict(sha256=stats,diagnostic=False) and r['reads_r82']==signature('full')
        assert r['hash_r47']['sha256']==lib
        if label=='83': assert check(r['digest_r83'])['hits']>0
        else: assert not r.get('digest_r83')
        c=row['counts']
        for field in ('event','digest','reflect','helper','lookup'): c[field]=0
        for mod,pc,stack,n in read(path/'cpu-paths.json'):
            if '0x1418100' in stack:
                c['event']+=n
                if '0x11bdbb0' in stack: c['digest']+=n
                if '0x41d940' in stack: c['reflect']+=n
            if mod in ('fast83.dll','hash47.dll'): c['helper']+=n
            if mod=='fast.dll' or '0x45febf0' in stack: c['lookup']+=n
    return rows


def gather(root):
    prev,pinned=R67['reference']()
    ref=read(R78['EVIDENCE'])
    base=root.parent/'r82-lookups'
    lib={k:digest(root/(k+'83.dll')) for k in MODES}
    data=dict(reference=digest(PREV),lib=lib,eq=[],search=[],extra=Audit.gather(root),pilot={},pairs={})
    stats=read(PREV)['lib']['fast']
    data['profiles']=dict(old=profile(base,'82',pinned['hash_r47'],stats),
                          current=profile(root,'83',lib['fast'],stats))
    for mode in MODES:
        data['pilot'][mode]=[pilot(root/mode/f'run-{n:03}',ref,lib[mode],mode,n) for n in range(1,4)]
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,root/'fast83.dll')
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['hash_r47'])==root/'fast83.dll'
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83']))
    data['allocations']=Alloc.gather(root)
    data['checked_search']=Search.gather(root)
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
            r=checked(path,ref['helpers']['C'],'full' if row['arm']=='B' else 'classic')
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
                base/(src+'.command.json'),dest,root/'fast83.dll' if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            mode='full' if arm=='D' else None
            events=[]
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
                events.append(r['digest_r83'])
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81'],events=events))
    return jobs


def event(e,mode='full',reference=None,shadow=False):
    assert check(e)['mode']==mode and e['shadow']==shadow
    if mode=='full':
        assert e['hits']>0 and e['trace']>0
        if reference:
            assert (e['calls'],e['trace'])==(reference['calls'],reference['trace'])
    return e


def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    base=read(PREV)
    assert base['reference']==digest(R82['PREV'])
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(R81['PREV'])['second']['lib']['fast']
    pinned['stats_r61']=base['lib']['fast']
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    lib=data['lib']
    assert set(lib)==set(MODES) and len(set(lib.values()))==2
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    assert pinned['hash_r47'] not in lib.values()
    active=dict(pinned,hash_r47=lib['fast'])
    assert set(data['pilot'])==set(MODES)
    main=event(data['pilot']['shadow'][0]['digest_r83'],shadow=True)
    for mode in MODES:
        assert len(data['pilot'][mode])==3
        for i,row in enumerate(data['pilot'][mode],1):
            assert row['index']==i and row['hash_r47']['sha256']==lib[mode]
            assert row['timing_is_diagnostic']==(mode=='shadow')
            assert row['static_r81']==static('stack') and row['reads_r82']==signature('full')
            assert row['stats_r61']==dict(sha256=pinned['stats_r61'],diagnostic=False)
            event(row['digest_r83'],reference=main,shadow=mode=='shadow')
    for job in data['jobs']:
        assert job['static']==(None if job['arm']=='A' else static('stack'))
        assert job['reads']==(None if job['arm']=='A' else signature('full'))
        assert len(job['events'])==7
        for e in job['events']:
            if job['arm']=='D': event(e,reference=main)
            else: assert e is None
    result=R80['series'](dict(data,lib=lib['fast']),prev,ref,pinned,timer,enabled,changed='hash_r47')
    assert set(data['profiles'])=={'old','current'}
    result['allocations']=Alloc.verify(data['allocations'],ref['jobs'][0]['constants']['checkpoints_sha256'])
    result['profiles']={k:Profile.verify(v) for k,v in data['profiles'].items()}
    for row,record in zip(data['profiles']['old'],base['profiles']['current'],strict=True):
        assert row['paths']==record['paths']
        assert {k:v for k,v in row['counts'].items() if k not in ('event','digest','reflect','helper')}==record['counts']
    for item in data['pairs']:
        for arm,e in zip(item['order'],item['events'],strict=True):
            event(e,'full' if arm=='B' else 'classic',main)
    result['pairs']=R70['check_pairs'](data['pairs'],prev,active,timer,enabled)
    eq={str(r['seed']):event(r['events']) for r in data['eq']}
    event(eq['371'],reference=main)
    extra=Audit.verify(data['extra'],lib,eq,base)
    pilots=[r['digest_r83'] for r in data['pilot']['shadow']]
    covered=pilots+[e for e in extra.values() if e['shadow']]
    result['coverage']={k:sum(e[k] for e in covered) for k in ('calls','hits','fills','bypass','checked','mismatches')}
    result['coverage'].update(extra=extra,main=main)
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),active)
    assert scores==ref['computed']['scores']
    result['scores']=scores
    for row,case in zip(data['search'],ref['search'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        event(row['events'])
        for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                    'steps_r54','filters_r58','marks_r55','query_r51','control_r60'):
            assert row[key]==case[key],key
        R67['check_stack'](row,active,case['pools_r59'])
        assert min(row['observed'],row['gc'])>0
    assert len(data['search'])==12
    result['search_checked']=Search.verify(data['checked_search'],data['search'],lib['shadow'])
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
