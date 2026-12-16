"""R79 primitive membership. Rebuild results from raw runs, or verify an archive."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics

import clock_sets_r79 as Clock
import profile_sets_r79 as Profile

from audit_control_series import HERE, read, digest, stats, samples
from native_sets_r79 import check

R78=runpy.run_path(str(HERE/'summarize-r78.py'))
R67,R70=R78['R67'],R78['R70']
RUN=runpy.run_path(str(HERE/'run-sets-r79.py'))
PAIR=runpy.run_path(str(HERE/'pair-sets-r79.py'))
PREV=R78['EVIDENCE']
EVIDENCE=HERE/'evidence/r79-sets.json'
ORDERS=RUN['ORDERS']
MODES=('fast','shadow','trace')
PASSIVE=R78['passive']


def pilot(path,mode,index,lib,ref):
    r=PASSIVE(path,ref['helpers']['C'])
    cfg=read(path/'configuration.json')
    assert cfg['initial']==dict(StageId='1122107',RandomSeed=371,BattleDurationInFrame=7200)
    assert cfg['checkpoint_frames']==600 and r['reused_data']==(index>1)
    assert r['worker_affinity_mask']==256 and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['timing_is_diagnostic']==(mode!='fast') and r['completed'] and r['updates']==7200
    assert r['accepted_steps']==r['submitted_steps']==r['planned_steps']==52
    base=ref['jobs'][0]['constants']
    assert digest(path/'inputs.jsonl')==base['inputs_sha256']
    assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==base['casts_sha256']
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==base['checkpoints_sha256']
    for k in ('steps_r54','filters_r58','control_r60','query_r51','pools_r59','marks_r55'):
        assert r[k]==base[k]
    assert r['keys_r66']['sha256']==lib[mode]
    return dict(index=index,report=digest(path/'report.json'),**r['keys_r66'])


def gather_variant(root,folder,prev,ref):
    base=root.parent/'r78-passive'
    lib={k:digest(folder/(k+'.dll')) for k in MODES}
    data=dict(lib=lib,eq=[],search=[],pilot={})
    for mode in MODES:
        data['pilot'][mode]=[pilot(folder/mode/f'run-{n:03}',mode,n,lib,ref) for n in range(1,4)]
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=folder/'replay'/seed
        PASSIVE(path,ref['helpers']['C'])
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,folder/'fast.dll')
        data['eq'].append(R67['gather_trace'](path,case))
    for case in prev['search']:
        path=folder/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        PASSIVE(path,ref['helpers']['C'])
        data['search'].append(R67['gather_search'](path,case))
    data['pairs']=gather_pair(folder/'pair',ref)
    data['jobs']=gather_jobs(folder,base,prev,ref)
    return data


def gather_pair(pair,ref,alt=None):
    jobs=read(pair/'pairs.json')
    for j,job in enumerate(jobs,1):
        dest=pair/f'pair-{j}'
        src=PAIR['make_worker']((HERE/'run-battle.py').read_text('utf8'),job['order'],alt)
        a='                  filters_r58=filters.report() if filters else None,'
        expected=src.replace(a,a+' pair_mode70=mode70,')
        assert (dest/'run-battle.py').read_bytes()==expected.encode()
        assert digest(dest/'run-battle.py')==job['source_sha256']
        for n,row in enumerate(samples(job)):
            path=dest/'runs'/f'run-{n+1:03}'
            r=PASSIVE(path,ref['helpers']['C'])
            assert dict(RUN['B']['sample'](path,RUN['R67']['COMMON'],n),arm=r['pair_mode70'])==row
    return jobs


def gather_jobs(root,base,prev,ref):
    jobs=[]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dest=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            assert read(dest.with_suffix('.command.json'))==RUN['command'](
                base/(src+'.command.json'),dest,root/'fast.dll' if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            for n in range(1,8):
                PASSIVE(dest/f'run-{n:03}',helper)
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper))
    return jobs


def gather(root):
    prev,_=R67['reference']()
    ref=read(PREV)
    data=dict(reference=digest(PREV))
    data['main']=gather_variant(root,root,prev,ref)
    data['second']=gather_variant(root,root/'second',prev,ref)
    data['bridge']=gather_pair(root/'pair-second',ref,root/'second/fast.dll')
    data['clock']=Clock.gather(root)
    data['profile']=Profile.gather(root)
    return data


def audit_pilot(variant):
    rows=variant['pilot']
    assert set(rows)==set(MODES)
    for mode,items in rows.items():
        assert len(items)==3
        for n,item in enumerate(items,1):
            assert item['index']==n and item['sha256']==variant['lib'][mode]
            assert item['diagnostic']==(mode!='fast')
            if mode=='fast':
                assert 'sets' not in item
                continue
            assert item['sets']['shadow']==(mode=='shadow')
            check(item['sets']['counts'],mode=='shadow')
    checks=[]
    for a,b in zip(rows['shadow'],rows['trace'],strict=True):
        x,y=a['sets']['counts'],b['sets']['counts']
        for k in x:
            assert dict(x[k],checks=0)==y[k]
            assert x[k]['checks']>0 and x[k]['total'] and x[k]['order']
        checks.append(sum(v['checks'] for v in x.values()))
    return checks


def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(PREV)
    prev,pinned=R67['reference']()
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    assert data['clock']['first']==data['main']['lib']['fast']
    assert data['clock']['second']==data['second']['lib']['fast']
    result=dict(pairs={},checks={},clock=Clock.verify(data['clock']),profile=Profile.verify(data['profile']))
    result['pairs']['bridge']=R70['check_pairs'](data['bridge'],prev,
        dict(pinned,keys_r66=data['main']['lib']['fast']),timer,enabled)
    for part in ('main','second'):
        variant=data[part]
        lib=variant['lib']
        assert set(lib)==set(MODES) and all(len(bytes.fromhex(h))==32 for h in lib.values())
        result['checks'][part]=audit_pilot(variant)
        result['pairs'][part]=R70['check_pairs'](variant['pairs'],prev,
            dict(pinned,keys_r66=lib['fast']),timer,enabled)
        result[part]=series(variant,prev,ref,pinned,timer,enabled)
        actual=dict(pinned,keys_r66=lib['fast'])
        scores={}
        for row,case in zip(variant['eq'],prev['eq']['cases'],strict=True):
            scores[str(row['seed'])]=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),actual)
        assert scores==ref['computed']['scores']
        result['scores']=scores
        for row,case in zip(variant['search'],ref['search'],strict=True):
            for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                        'steps_r54','filters_r58','marks_r55','query_r51','control_r60'):
                assert row[key]==case[key],key
            R67['check_stack'](row,actual,case['pools_r59'])
            assert min(row['observed'],row['gc'])>0
    assert len({pinned['keys_r66'],*data['main']['lib'].values(),*data['second']['lib'].values()})==7
    assert len(data['main']['search'])==12
    result['valid']=sum(r['valid'] for r in data['main']['search'])
    result['casts']=sum(r['casts'] for r in data['main']['search'])
    return result


def series(data,prev,ref,pinned,timer,enabled):
    result=dict(processes=[],blocks=[])
    assert len(data['jobs'])==16
    warm=defaultdict(list)
    cold=defaultdict(list)
    direct=[]
    for i,order in enumerate(ORDERS):
        group=defaultdict(list)
        for j,arm in enumerate(order):
            job=data['jobs'][i*4+j]
            assert job['passive']==ref['helpers']['A' if arm=='A' else 'C']
            steps=None if arm=='A' else timer
            filters=None if arm=='A' else enabled
            active=dict(pinned,keys_r66=data['lib']['fast']) if arm=='D' else pinned
            rows=R67['validate_job'](job,i,j,arm,prev,active,steps=steps,filters=filters)
            cold[arm].append(rows[0]['total_ms'])
            warm[arm].extend(rows[1:])
            group[arm].extend(rows[1:])
            if 'C' in order and arm=='D': direct.extend(rows[1:])
            result['processes'].append([arm,round(rows[0]['total_ms'],4),stats(rows[1:])['total_ms']])
        assert all(len(v)==12 for v in group.values())
        result['blocks'].append({k:stats(v)['total_ms'] for k,v in group.items()})
    assert [len(warm[k]) for k in 'ACD']==[24,24,48] and len(direct)==24
    result['direct']=stats(direct)
    result['warm']={key:stats(v) for key,v in warm.items()}
    result['cold']={key:round(statistics.median(v),4) for key,v in cold.items()}
    result['delta_pct']=round(100*(1-result['direct']['total_ms']/result['warm']['C']['total_ms']),3)
    result['overhead']=round(statistics.median(r['total_ms']-r['host_compute_ms'] for r in warm['D']),4)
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
