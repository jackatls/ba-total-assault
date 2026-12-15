"""R78 archive. Recompute from raw R77/R78 workers or check the committed subset."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics

from audit_control_series import HERE, TOKEN, read, digest, stats, samples

R70=runpy.run_path(str(HERE/'summarize-r70.py'))
R67=R70['R67']
RUN=runpy.run_path(str(HERE/'run-geometry-r78.py'))
PROBE=runpy.run_path(str(HERE/'probe-passive-r78.py'))
PREV=HERE/'evidence/r77-chains.json'
EVIDENCE=HERE/'evidence/r78-geometry.json'
ORDERS=RUN['ORDERS']
PAIR={'prev41':'B','current':'C'}


def passive(path,expected):
    r=read(path/'report.json')
    assert RUN['passive'](r)==expected
    return r


def diagnostic(path,index,lib,base):
    r=passive(path,lib)
    cfg=read(path/'configuration.json')
    assert cfg['initial']==dict(StageId='1122107',RandomSeed=371,BattleDurationInFrame=7200)
    assert cfg['checkpoint_frames']==600 and r['reused_data']==(index>1)
    assert r['worker_affinity_mask']==256 and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['timing_is_diagnostic'] and r['completed'] and r['updates']==7200
    assert r['accepted_steps']==r['submitted_steps']==r['planned_steps']==52
    assert digest(path/'inputs.jsonl')==base['inputs_sha256']
    assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==base['casts_sha256']
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==base['checkpoints_sha256']
    for k in ('steps_r54','filters_r58','control_r60','query_r51','pools_r59','marks_r55'):
        assert r[k]==base[k]
    return dict(arm=r['arm78'],index=index,report=digest(path/'report.json'),**r['passive78'])


def gather(root):
    prev,_=R67['reference']()
    ref=read(PREV)
    base=root.parent/'r77-timer'
    diag=root/'diag'
    lib={k:digest(Path(p)) for k,p in read(diag/'libs.json').items()}
    assert lib['C']==digest(root/'fast.dll')
    for name in ('shadow','trace','clock','switch'):
        lib[name]=digest((root if name=='switch' else diag)/(name+'.dll'))
    data=dict(reference=digest(PREV),helpers=lib,eq=[],jobs=[],pairs={},diag={},search=[])
    for mode in ('shadow','trace','clock'):
        count=len(PROBE['ORDER']) if mode=='clock' else 2
        data['diag'][mode]=[diagnostic(diag/mode/f'run-{i:03}',i,lib[mode],ref['jobs'][0]['constants'])
                            for i in range(1,count+1)]
    for name,arm in PAIR.items():
        stage=root/name
        assert read(stage/'helpers.json')==dict(A=lib['A'],B=lib[arm],switch=lib['switch'])
        group=read(stage/'paired/pairs.json')
        for j,job in enumerate(group,1):
            dest=stage/'paired'/f'pair-{j}'
            assert digest(dest/'run-battle.py')==job['source_sha256']
            for n,row in enumerate(samples(job)):
                path=dest/'runs'/f'run-{n+1:03}'
                r=passive(path,lib['switch'])
                assert dict(RUN['B']['sample'](path,RUN['R67']['COMMON'],n),arm=r['pair_mode70'])==row
        data['pairs'][name]=group
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        passive(path,lib['C'])
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,root/'fast.dll')
        data['eq'].append(R67['gather_trace'](path,case))
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dest=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            assert read(dest.with_suffix('.command.json'))==RUN['command'](
                base/(src+'.command.json'),dest,root/'fast.dll' if arm=='D' else None)
            helper=lib['C' if arm=='D' else 'A']
            for n in range(1,8):
                passive(dest/f'run-{n:03}',helper)
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            data['jobs'].append(dict(job,passive=helper))
    for case in prev['search']:
        folder=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        passive(folder,lib['C'])
        data['search'].append(R67['gather_search'](folder,case))
    return data


def audit_diag(diag):
    checks=[]
    for i,(left,right) in enumerate(zip(diag['shadow'],diag['trace'],strict=True),1):
        assert left['index']==right['index']==i
        assert left['arm']=='shadow' and right['arm']=='trace' and right['verification'] is None
        for k in ('counts','routes','geometry'):
            assert left[k]==right[k] and all(type(v) is int and v>=0 for v in left[k].values())
        v,c,g,r=left['verification'],left['counts'],left['geometry'],left['routes']
        assert c['handlers']==v['original_calls']==v['compared']+c['fallback']
        assert v['compared']==c['empty']+c['disarmed']+c['advanced']
        assert c['advanced']==sum(r[k] for k in PROBE['D']['ROUTES'][1:])
        assert c['support']+r['direct_queries']==c['builds']+c['reuse']==g['hit']+g['miss']
        assert 0<g['hit']<=c['reuse'] and g['miss']>=c['builds']>0
        assert all(v[k]==r[k]>0 for k in PROBE['D']['ROUTES'][1:])
        for k in PROBE['D']['SHADOW'][2:8]+['bad_target']:
            assert v[k]==0
        checks.append([v['compared'],c['handlers'],g['hit'],g['miss']])
    assert len(checks)==2 and all(b>a for a,b in zip(*checks))
    clock=defaultdict(list)
    calls=set()
    for i,(row,arm) in enumerate(zip(diag['clock'],PROBE['ORDER'],strict=True),1):
        assert row['arm']==arm and row['index']==i and row['calls']>0 and row['ms']>0
        calls.add(row['calls'])
        if i>3: clock[arm].append(row['ms'])
    assert len(calls)==1 and all(len(x)==6 for x in clock.values())
    return dict(checks=checks,calls=calls.pop(),ms={k:round(statistics.median(v),4) for k,v in clock.items()})

def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(PREV)
    prev,pinned=R67['reference']()
    lib=data['helpers']
    assert set(lib)=={'A','B','C','switch','shadow','trace','clock'} and len(set(lib.values()))==7
    assert all(len(v)==64 and len(bytes.fromhex(v))==32 for v in lib.values())
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    result=dict(scores={},processes=[],blocks=[],diag=audit_diag(data['diag']))
    assert set(data['pairs'])==set(PAIR)
    result['pairs']={k:R70['check_pairs'](jobs,prev,pinned,timer,enabled)
                     for k,jobs in data['pairs'].items()}
    for row,case in zip(data['eq'],prev['eq']['cases'],strict=True):
        score=R67['validate_trace'](row,dict(case,steps_r54=timer,filters_r58=enabled),pinned)
        result['scores'][str(row['seed'])]=score
    assert result['scores']==ref['computed']['scores']
    assert len(data['jobs'])==16
    warm=defaultdict(list)
    cold=defaultdict(list)
    direct=[]
    for i,order in enumerate(ORDERS):
        group=defaultdict(list)
        for j,arm in enumerate(order):
            job=data['jobs'][i*4+j]
            assert job['passive']==lib['C' if arm=='D' else 'A']
            steps=None if arm=='A' else timer
            filters=None if arm=='A' else enabled
            rows=R67['validate_job'](job,i,j,arm,prev,pinned,steps=steps,filters=filters)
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
    assert len(data['search'])==12
    for row,case in zip(data['search'],ref['search'],strict=True):
        for key in ('id','seed','mask','warm','frames','casts','checks','fitness','valid','rejections',
                    'steps_r54','filters_r58','marks_r55','query_r51','control_r60'):
            assert row[key]==case[key],key
        R67['check_stack'](row,pinned,case['pools_r59'])
        assert min(row['observed'],row['gc'])>0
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
