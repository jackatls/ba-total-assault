"""Audit R82 stat lookup coverage, full replay, search and timing on R81."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest, samples
import audit_reads_r82 as Audit
import check_binah_r82 as Binah
import profile_sets_r79 as Profile
from native_static_r81 import signature as static
from native_reads_r82 import SITES, signature

R81=runpy.run_path(str(HERE/'summarize-r81.py'))
R80,R78,R67,R70=(R81[x] for x in ('R80','R78','R67','R70'))
RUN=Audit.RUN
PAIR=runpy.run_path(str(HERE/'pair-reads-r82.py'))
PREV=R81['EVIDENCE']
EVIDENCE=HERE/'evidence/r82-lookups.json'
ORDERS=RUN['ORDERS']
MODES=('fast','shadow')


def checked(path,helper,mode,*,old=False):
    r=R81['checked'](path,helper,None if old else 'stack')
    assert r['reads_r82']==(signature(mode) if mode else None)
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
    assert r['stats_r61']['sha256']==lib
    return dict(index=n,report=digest(path/'report.json'),
                **{k:r[k] for k in ('stats_r61','reads_r82','timing_is_diagnostic','static_r81')})


def profile(folder,label,dll,sha):
    records=Profile.gather(folder,work=folder,label=label,groups=R81['GROUPS'])
    for j,row in enumerate(records,1):
        path=folder/('cpu'+label)/'diag'/f'run-{j:03}'
        r=read(path/'report.json')
        assert r['static_r81']==static('stack') and r['timing_is_diagnostic']
        assert r['stats_r61']==dict(sha256=sha,diagnostic=False)
        assert r.get('reads_r82')==(signature('full') if label=='82' else None)
        count=0
        for mod,pc,stack,n in read(path/'cpu-paths.json'):
            if mod==dll or '0x45febf0' in stack:
                count+=n
        row['counts']['lookup']=count
    return records


def gather(root):
    prev,pinned=R67['reference']()
    ref=read(R78['EVIDENCE'])
    base=root.parent/'r81-static'
    lib={k:digest(root/(k+'.dll')) for k in MODES}
    data=dict(reference=digest(PREV),lib=lib,eq=[],search=[],extra=Audit.gather(root),pilot={},pairs={})
    data['profiles']=dict(old=profile(base,'81','stats61.dll',pinned['stats_r61']),
                          current=profile(root,'82','fast.dll',lib['fast']))
    for mode in MODES:
        data['pilot'][mode]=[pilot(root/mode/f'run-{n:03}',ref,lib[mode],mode,n) for n in range(1,4)]
    cand=ref['helpers']['C']
    for case in prev['eq']['cases']:
        seed=str(case['seed'])
        path=root/'replay'/seed
        r=checked(path,cand,'full')
        assert read(path.with_suffix('.command.json'))==RUN['command'](
            base/'replay'/(seed+'.command.json'),path,root/'fast.dll')
        data['eq'].append(dict(R67['gather_trace'](path,case),reads=r['reads_r82'],static=r['static_r81']))
    for case in prev['search']:
        path=root/'search'/f"candidate-{case['id']:06}-seed-{case['seed']}"
        r=checked(path,cand,'full')
        req=read(path/'request.json')
        assert req['static_r81']=='stack' and Path(req['stats_r61'])==root/'fast.dll'
        data['search'].append(dict(R67['gather_search'](path,case),reads=r['reads_r82'],static=r['static_r81']))
    for folder,control in [('pair','classic'),('narrow-pair','narrow')]:
        data['pairs'][control]=gather_pair(root/folder,ref,control)
    data['jobs']=gather_jobs(root,base,prev,ref)
    data['binah']=Binah.gather(root)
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
            r=checked(path,ref['helpers']['C'],'full' if row['arm']=='B' else control)
            modes.append(r['reads_r82']['mode'])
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
                base/(src+'.command.json'),dest,root/'fast.dll' if arm=='D' else None)
            helper=ref['helpers']['A' if arm=='A' else 'C']
            mode='full' if arm=='D' else None
            for n in range(1,8):
                r=checked(dest/f'run-{n:03}',helper,mode,old=arm=='A')
            job=R67['gather_job'](root,i,j,arm,prev['eq']['cases'][0]['score_inputs'])
            jobs.append(dict(job,passive=helper,reads=r['reads_r82'],static=r['static_r81']))
    return jobs


def audit(data,prev):
    lib=data['lib']
    assert set(lib)==set(MODES) and len(set(lib.values()))==2
    assert all(len(bytes.fromhex(d))==32 for d in lib.values())
    assert set(data['pilot'])==set(MODES)
    for mode in MODES:
        assert len(data['pilot'][mode])==3
        for i,row in enumerate(data['pilot'][mode],1):
            assert row['index']==i and row['stats_r61']['sha256']==lib[mode]
            assert row['timing_is_diagnostic']==row['stats_r61']['diagnostic']==(mode=='shadow')
            assert row['static_r81']==static('stack')
            if mode=='fast':
                assert row['reads_r82']==signature('full')
                assert 'counts' not in row['stats_r61']
    checked=data['pilot']['shadow']
    runs=[Audit.counts(r) for r in checked]
    assert checked[1]['reads_r82']==checked[2]['reads_r82'] and runs[1]==runs[2]
    assert runs[1]['other']==0 and 0<runs[1]['added']<runs[1]['total']
    extra={}
    for row,case in zip(data['extra'],prev['eq']['cases'][1:],strict=True):
        assert row['seed']==case['seed'] and row['trace']==case['decompressed_sha256']
        assert row['stats_r61']['sha256']==lib['shadow'] and row['static_r81']==static('stack')
        extra[str(row['seed'])]=Audit.counts(row)
    used={x[0] for row in checked+data['extra'] for x in row['reads_r82']['reads']}
    return dict(pilot=runs,extra=extra,missing=sorted(map(hex,set(SITES)-used)),
                total=sum(x['total'] for x in runs+list(extra.values())))


def verify(data):
    assert data['reference']==digest(PREV)
    ref=read(R78['EVIDENCE'])
    base=read(PREV)
    assert base['reference']==digest(R81['PREV'])
    prev,pinned=R67['reference']()
    pinned['keys_r66']=read(R81['PREV'])['second']['lib']['fast']
    timer=ref['eq'][0]['steps_r54']
    enabled=ref['eq'][0]['filters_r58']
    assert pinned['stats_r61'] not in data['lib'].values()
    active=dict(pinned,stats_r61=data['lib']['fast'])
    for job in data['jobs']:
        assert job['static']==(None if job['arm']=='A' else static('stack'))
        assert job['reads']==(signature('full') if job['arm']=='D' else None)
    result=R80['series'](dict(data,lib=active['stats_r61']),prev,ref,pinned,timer,enabled,changed='stats_r61')
    result['coverage']=audit(data,prev)
    result['binah']=Binah.verify(data['binah'],data['lib'])
    extra_sites={pc for case in data['binah'] for pc,*_ in case['rows'][1]['reads_r82']['reads']}
    result['missing']=sorted(set(result['coverage']['missing'])-set(map(hex,extra_sites)))
    assert set(data['profiles'])=={'old','current'}
    result['profiles']={k:Profile.verify(v) for k,v in data['profiles'].items()}
    for row,record in zip(data['profiles']['old'],base['profiles']['current'],strict=True):
        assert row['paths']==record['paths']
        assert {k:v for k,v in row['counts'].items() if k!='lookup'}==record['counts']
    assert all(x['lookup']>0 for x in result['profiles'].values())
    assert set(data['pairs'])=={'narrow','classic'}
    result['pairs']={}
    for control,pairs in data['pairs'].items():
        for item in pairs:
            assert item['modes']==['full' if x=='B' else control for x in item['order']]
        result['pairs'][control]=R70['check_pairs'](pairs,prev,active,timer,enabled)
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
