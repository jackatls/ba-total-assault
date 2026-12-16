"""Verify R85 skill query shadows, timing, allocation and independent replays."""
import argparse
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
from native_static_r81 import signature as static
from native_reads_r82 import signature
import audit_keys_r85 as Audit
import alloc_keys_r85 as Alloc
import profile_sets_r79 as Profile

R83=runpy.run_path(str(HERE/'summarize-r83.py'))
R82,R81,R80,R78,R67,R70=(R83[x] for x in ('R82','R81','R80','R78','R67','R70'))
RUN=Audit.RUN
PAIR=runpy.run_path(str(HERE/'pair-keys-r85.py'))
PREV=Audit.PREV
EVIDENCE=HERE/'evidence/r85-keys.json'
ORDERS=RUN['ORDERS']
MODES=Audit.ARMS


def checked(path,helper,mode,*,old=False):
    r=R83['checked'](path,helper,None if old else 'full',old=old)
    assert r['remove_r84'] is None
    assert r['keys_r85']==(dict(mode=mode,variant='fast') if mode else None)
    return r


def pilot(path,ref,lib,mode,n):
    row=R83['pilot'](path,ref,lib,'fast' if mode=='fast' else 'shadow',n)
    return dict(row,query=read(path/'report.json')['keys_r85'])


def profile(folder,label,lib,stats):
    if label=='83': rows=R83['profile'](folder,label,lib,stats)
    else: rows=Profile.gather(folder,work=folder,label=label,groups=R81['GROUPS'])
    for i,row in enumerate(rows,1):
        path=folder/('cpu'+label)/'diag'/f'run-{i:03}'
        r=read(path/'report.json')
        assert r['static_r81']==static('stack') and r['timing_is_diagnostic']
        assert r['stats_r61']==dict(sha256=stats,diagnostic=False) and r['reads_r82']==signature('full')
        assert r['hash_r47']['sha256']==lib
        assert r.get('keys_r85')==(dict(mode='full',variant='fast') if label=='85' else None)
        c=row['counts']
        for field in ('skill_dict','skill_key','query_helper'): c[field]=0
        for mod,pc,stack,n in read(path/'cpu-paths.json'):
            if '0x449aba0' in stack: c['skill_dict']+=n
            if '0x12a6dd0' in stack: c['skill_key']+=n
            if mod=='fast85.dll' and set(stack).intersection(
                    ('0x129c470','0x129c5e0','0x12a1ad0','0x12bba40','0x129c120')):
                c['query_helper']+=n
    return rows


def gather(root):
    prev,pinned=R67['reference']()
    ref=read(R78['EVIDENCE'])
    base=root.parent/'r83-events'
    lib={k:digest(root/(k+'85.dll')) for k in MODES}
    data=dict(reference=digest(PREV),lib=lib,eq=[],search=[],extra=Audit.gather(root),pilot={},pairs={})
    stats=read(Audit.OLDER)['lib']['fast']
    data['profiles']=dict(old=profile(base,'83',read(PREV)['lib']['fast'],stats),
                          current=profile(root,'85',lib['fast'],stats))
    for mode in MODES:
        data['pilot'][mode]=[pilot(root/mode/f'run-{n:03}',ref,lib[mode],mode,n) for n in range(1,4)]
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,root/'fast85.dll')
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],query=r['keys_r85']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['hash_r47'])==root/'fast85.dll'
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81'],events=r['digest_r83'],query=r['keys_r85']))
    data['allocations']=Alloc.gather(root)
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
            modes.append(r['keys_r85'])
            assert dict(RUN['B']['sample'](path,RUN['R67']['COMMON'],n),arm=r['pair_mode70'])==row
        job['queries']=modes
    return jobs


def gather_jobs(root,base,prev,ref):
    jobs=[]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dest=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            assert read(dest.with_suffix('.command.json'))==RUN['command'](
                base/(src+'.command.json'),dest,root/'fast85.dll' if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            mode='full' if arm=='D' else None
            events=[]
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
                events.append(r['keys_r85'])
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81'],queries=events))
    return jobs


def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    base=read(PREV)
    assert base['reference']==digest(Audit.OLDER)
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(R81['PREV'])['second']['lib']['fast']
    pinned['stats_r61']=read(Audit.OLDER)['lib']['fast']
    pinned['hash_r47']=base['lib']['fast']
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    lib=data['lib']
    assert set(lib)==set(MODES) and len(set(lib.values()))==2
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    assert pinned['hash_r47'] not in lib.values()
    active=dict(pinned,hash_r47=lib['fast'])
    assert set(data['pilot'])==set(MODES)
    fast=dict(mode='full',variant='fast')
    for mode in MODES:
        assert len(data['pilot'][mode])==3
        for i,row in enumerate(data['pilot'][mode],1):
            assert row['index']==i and row['hash_r47']['sha256']==lib[mode]
            assert row['timing_is_diagnostic']==(mode!='fast')
            assert row['static_r81']==static('stack') and row['reads_r82']==signature('full')
            assert row['stats_r61']==dict(sha256=pinned['stats_r61'],diagnostic=False)
            R83['event'](row['digest_r83'],reference=base['eq'][0]['events'])
            if mode=='fast':
                assert row['query']==fast
            else:
                q=data['extra']['pilots'][i-1]
                assert q==dict(row['query'],lib=lib[mode],report=row['report'])
    for job in data['jobs']:
        assert job['static']==(None if job['arm']=='A' else static('stack'))
        assert job['reads']==(None if job['arm']=='A' else signature('full'))
        assert job['queries']==[fast if job['arm']=='D' else None]*7
    result=R80['series'](dict(data,lib=lib['fast']),prev,ref,pinned,timer,enabled,changed='hash_r47')
    assert set(data['profiles'])=={'old','current'}
    result['allocations']=Alloc.verify(data['allocations'],ref['jobs'][0]['constants']['checkpoints_sha256'])
    for row,sample in zip(data['allocations'],data['extra']['pilots'],strict=True):
        assert row['old']['keys']-row['current']['keys']==sample['checked']
    result['profiles']={k:Profile.verify(v) for k,v in data['profiles'].items()}
    for row,record in zip(data['profiles']['old'],base['profiles']['current'],strict=True):
        assert row['paths']==record['paths']
        assert {k:v for k,v in row['counts'].items() if k not in ('skill_dict','skill_key','query_helper')}==record['counts']
    for item in data['pairs']:
        for arm,q in zip(item['order'],item['queries'],strict=True):
            assert q==(fast if arm=='B' else dict(mode='classic',variant='fast'))
    result['pairs']=R70['check_pairs'](data['pairs'],prev,active,timer,enabled)
    result['coverage']=Audit.verify(data['extra'],lib,data['search'])
    for part in ('eq','search'):
        for row,baseline in zip(data[part],base[part],strict=True):
            assert row['query']==fast
            R83['event'](row['events'],reference=baseline['events'])
    scores={}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
        scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),active)
    assert scores==ref['computed']['scores']
    result['scores']=scores
    for row,case in zip(data['search'],ref['search'],strict=True):
        assert row['static']==static('stack') and row['reads']==signature('full')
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
