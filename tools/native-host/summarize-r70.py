"""Check R70 using independent raw workers or recompute the archived evidence."""
import argparse
from collections import Counter, defaultdict
import base64
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics
import struct
import zlib

from audit_control_series import HERE, TOKEN, read, stats, digest, score_native_result
from native_rosters_r70 import check

R69=runpy.run_path(str(HERE/'summarize-r69.py'))
R67,R68=R69['R67'],R69['R68']
R66=R68['R66']
TRIAL=runpy.run_path(str(HERE/'run-rosters-r70.py'))
ORDERS=TRIAL['ORDERS']
EVIDENCE=HERE/'evidence/r70-rosters.json'
MODES=('shadow','trace','fast')
LANES=('candidates','conditions')
ARMS=('reference','rosters')
BOX='System.Collections.Generic.List.Enumerator<'


def difference(before,after):
    after=iter(after)
    target=next(after,None)
    labels=Counter()
    frames=[0]*7200
    for event in before:
        if event==target:
            target=next(after,None)
            continue
        frame,label,size=event
        assert 1<=frame<=7200 and label.startswith(BOX) and size==40,(event,target)
        labels[label]+=1
        frames[frame-1]+=1
    assert target is None
    raw=struct.pack('<7200H',*frames)
    return dict(labels=dict(labels),sha256=hashlib.sha256(raw).hexdigest(),
                encoded=base64.b64encode(zlib.compress(raw,9)).decode('ascii'))


def verify_difference(d,a,b,run):
    raw=zlib.decompress(base64.b64decode(d['encoded'],validate=True))
    assert len(raw)==14400 and hashlib.sha256(raw).hexdigest()==d['sha256']
    frames=struct.unpack('<7200H',raw)
    total=sum(frames)
    labels=d['labels']
    assert all(k.startswith(BOX) and type(v) is int and v>0 for k,v in labels.items())
    assert total==sum(labels.values())==sum(run[k]['opened'] for k in LANES)
    assert a['frames']==b['frames']==7200
    assert a['total']-b['total']==total and a['payload']-b['payload']==40*total
    return dict(total=total,bytes=40*total,frames=sum(bool(n) for n in frames))


def collect_profiles(root,*,compare=difference):
    out=dict(elided=[],census={},stages={},cpu=R69['measure_cpu'](root))
    for name in ARMS:
        events=[]
        for i in range(1,4):
            run=root/'profiles'/name/'census/diag'/f'run-{i:03}'
            row=R68['details'](run,True)
            row['events']=R66['R60']['R59']['census'](run)
            events.append(row)
        out['census'][name]=events
        stages=[]
        for i in range(1,6):
            run=root/'ticks'/name/f'run-{i:03}'
            row=R68['details'](run,True)
            r=read(run/'report.json')
            row.update(phases=r['host_phase_ns'],ticks=r['profile_tsc_buckets'],
                       gc=read(run/'native-gc.json')['maintenance_ms'])
            stages.append(row)
        out['stages'][name]=stages
    for i in range(1,4):
        runs=[root/'profiles'/name/'census/diag'/f'run-{i:03}' for name in ARMS]
        out['elided'].append(compare(*(R66['stream'](path) for path in runs)))
    return out


def check_profiles(data,prev,pinned,timer,enabled,work,previous,check_delta,control_timer=None):
    fixed=prev['series']['compare']['jobs'][0]['constants']
    def check_row(i,row,name):
        assert row['warm']==bool(i) and row['profile'] and not row['condition']
        selected=control_timer if name=='reference' and control_timer else timer
        assert row['steps_r54']==selected and row['token']==[fixed[k] for k in TOKEN]
        for key in ('marks_r55','control_r60','query_r51'):
            assert row[key]==fixed[key]
        assert row['filters_r58']==(enabled if name=='rosters' else previous or fixed['filters_r58'])
        R67['check_stack'](row,pinned,fixed['pools_r59'])

    result=dict(times={},differences=[])
    for name in ARMS:
        rows=data['census'][name]
        assert len(rows)==3 and rows[1]['events']==rows[2]['events']
        for i,row in enumerate(rows): check_row(i,row,name)
        stages=data['stages'][name]
        assert len(stages)==5
        values=defaultdict(list)
        for i,row in enumerate(stages):
            check_row(i,row,name)
            counts={k:v[0] for k,v in row['phases'].items()}
            assert counts==dict(submit=52,poll=137,update=148,checkpoint=13,release=13,
                                encode=13,input_log=52,memory=12,teardown=1)
            ticks=row['ticks']
            assert set(ticks)=={'state_ticks','update_ticks','pop_ticks'} and min(ticks.values())>0
            numbers={k:v[1]/1e6 for k,v in row['phases'].items()}
            numbers.update(gc=row['gc'],update_pct=100*ticks['update_ticks']/sum(ticks.values()))
            assert min(numbers.values())>0
            if i:
                for k,v in numbers.items(): values[k].append(v)
        result['times'][name]={k:round(statistics.median(v),4) for k,v in values.items()}
    assert len(data['elided'])==3 and data['elided'][1]==data['elided'][2]
    for i,d in enumerate(data['elided']):
        a,b=(data['census'][name][i]['events'] for name in ARMS)
        result['differences'].append(check_delta(d,a,b,work[i]))

    cpu=data['cpu']
    assert cpu['previous']==digest(R68['EVIDENCE']) and len(cpu['probe'])==64
    assert len(cpu['rows'])==15
    phases=Counter()
    for i,row in enumerate(cpu['rows']):
        check_row(i,row,'rosters')
        assert len(row['paths'])==64 and sum(row['phase'].values())==row['native']>0
        assert all(type(n) is int and n>0 for n in row['phase'].values())
        if i: phases.update(row['phase'])
    result['cpu']=dict(total=sum(phases.values()),phases=dict(phases))
    return result


def diagnostic(run,mode,ref):
    r=read(run/'report.json')
    assert r['completed'] and r['updates']==ref['frames'] and r['accepted_steps']==ref['casts']
    assert r['worker_affinity_mask']==256 and r['timing_is_diagnostic']==(mode!='fast')
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    row=dict(token=R68['token'](run,r),report=digest(run/'report.json'),warm=r['reused_data'],
             condition=r.get('conditions_r68'))
    for k in R67['FIELDS']: row[k]=r[k]
    return row


def check_counts(row,mode):
    result=row['filters_r58']['rosters']
    assert result['shadow']==(mode=='shadow')
    for lane in LANES:
        r=check(result[lane],result['shadow'])
        n=r['opened']+r['seen']*2+r['end']
        if lane=='candidates':
            assert not r['early']
            n+=r['tested']
        else:
            assert r['tested']==r['passed']+r['early']
        assert r['checked']==(n if mode=='shadow' else 0)
    return result


def gather(root,*,source=R69['EVIDENCE'],compare=difference,diagnostic=diagnostic):
    prev,pinned=R67['reference']()
    cases=prev['eq']['cases']
    data=dict(reference=digest(source),libraries=pinned,
              helpers={m:digest(root/'pilot'/(m+'.dll')) for m in MODES},
              eq=[],jobs=[],runs=[],search=[],profiles=collect_profiles(root,compare=compare),
              pairs=read(root/'pair/pairs.json'))
    for ref in cases:
        seed=str(ref['seed'])
        d=root/'replay'/seed
        assert not read(d/'report.json').get('conditions_r68')
        data['eq'].append(R67['gather_trace'](d,ref))
        if seed=='371':
            for n in range(1,4):
                data['runs'].append({m:diagnostic(root/'pilot'/m/f'run-{n:03}',m,ref) for m in MODES})
        else:
            data['runs'].append({m:diagnostic(root/'extra'/(seed+'-'+m),m,ref) for m in MODES[:2]})
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            job=R67['gather_job'](root,i,j,arm,cases[0]['score_inputs'])
            for n in range(1,8):
                assert not read(root/f'{i}-{j}-{arm}/run-{n:03}/report.json').get('conditions_r68')
            data['jobs'].append(job)
    for ref in prev['search']:
        folder=root/'search-rosters'/f"candidate-{ref['id']:06}-seed-{ref['seed']}"
        assert not read(folder/'report.json').get('conditions_r68')
        data['search'].append(R67['gather_search'](folder,ref))
    return data


def diagnostic_check(data,prev,pinned,timer,classify):
    runs=data['runs']
    cases=prev['eq']['cases']
    fixed=prev['series']['compare']['jobs'][0]['constants']
    result=[]
    for i,(run,ref) in enumerate(zip(runs,[cases[0]]*3+cases[1:],strict=True)):
        assert set(run)==set(MODES if i<3 else MODES[:2])
        expected=fixed if i<3 else ref
        token=([fixed[k] for k in TOKEN] if i<3 else
               [ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],ref['accepted_casts_sha256']])
        for mode,row in run.items():
            assert not row['condition'] and row['warm']==(i in (1,2)) and row['token']==token
            for key in ('marks_r55','control_r60','query_r51'):
                assert row[key]==expected[key],key
            R67['check_stack'](row,pinned,expected['pools_r59'])
            assert row['steps_r54']==timer
            lib=row['filters_r58']
            assert lib['sha256']==data['helpers'][mode] and lib['diagnostic']==(mode!='fast')
            if mode=='fast': assert 'rosters' not in lib
        if classify:
            result.append(dict(seed=ref['seed'],**classify(run,i)))
            continue
        shadow=check_counts(run['shadow'],'shadow')
        trace=check_counts(run['trace'],'trace')
        TRIAL['same_counts'](shadow,trace)
        if i<3:
            assert shadow['conditions']['early']>0 and shadow['candidates']['skip']>0
            assert min(shadow[lane]['checked'] for lane in LANES)>0
        result.append(dict(seed=ref['seed'],**{lane:shadow[lane] for lane in LANES}))
    assert result[1]==result[2]
    return result


def check_pairs(data,prev,pinned,timer,enabled):
    orders=runpy.run_path(str(HERE/'pair-rosters-r70.py'))['ORDERS']
    baseline=R67['samples'](prev['series']['compare']['jobs'][0])
    assert not baseline[0]['warm'] and all(r['warm'] for r in baseline[1:])
    assert len({r['released_roots'] for r in baseline[1:]})==1
    warm=defaultdict(list)
    pairs=[]
    cold=[]
    for job,order in zip(data,orders,strict=True):
        assert len(job['source_sha256'])==64 and order==job['order']
        rows=R67['samples'](job)
        for i,(row,arm) in enumerate(zip(rows,order,strict=True)):
            assert row['arm']==arm and row['worker_mask']==1024 and row['standalone']
            assert row['warm']==bool(i) and row['updates']==7200
            assert row['frames_logged']==13 and row['accepted']==52
            assert row['steps_r54']==timer and row['filters_r58']==enabled
            # Released observation roots are per run and differ on first use.
            expected=baseline[int(bool(i))]
            for k in (*TOKEN,'query_r51','borrow','control_r60','marks_r55','released_roots'):
                assert row[k]==expected[k],k
            R67['check_stack'](row,pinned,expected['pools_r59'])
            assert min(row['gc_ms'],row['host_compute_ms'])>0
            assert row['observed_ms']>=row['host_compute_ms']
            assert abs(row['total_ms']-row['gc_ms']-row['observed_ms'])<1e-6
            if i: warm[arm].append(row)
            else: cold.append([arm,round(row['total_ms'],4)])
        for i in range(1,len(order),2):
            adjacent={row['arm']:row['total_ms'] for row in rows[i:i+2]}
            pairs.append(round(adjacent['A']-adjacent['B'],4))
    assert len(pairs)==16 and len(warm['A'])==len(warm['B'])==16
    return dict(warm={k:stats(v) for k,v in warm.items()},cold=cold,deltas=pairs,
                median=round(statistics.median(pairs),4),wins=sum(v>0 for v in pairs))


def verify(data,*,source=R69['EVIDENCE'],previous=None,classify=None,
           check_delta=verify_difference,timer_study=None):
    prev,pinned=R67['reference']()
    assert data['reference']==digest(source) and data['libraries']==pinned
    helpers=data['helpers']
    assert set(helpers)==set(MODES) and len(set(helpers.values()))==3
    assert all(len(v)==64 for v in helpers.values())
    enabled=dict(sha256=helpers['fast'],diagnostic=False)
    timer=dict(sha256=read(R69['EVIDENCE'])['helpers']['fast'],diagnostic=False)
    assert timer['sha256'] not in helpers.values()
    control_timer=timer
    if timer_study:
        # The filter stays fixed while the step library varies.
        assert previous and previous['sha256'] not in helpers.values()
        timer,enabled=enabled,previous
        work=timer_study(data,prev,pinned,enabled)
    else:
        work=diagnostic_check(data,prev,pinned,timer,classify)
    result=dict(scores={},processes=[],blocks=[],runs=work,
                pairs=check_pairs(data['pairs'],prev,pinned,timer,enabled),
                profiles=check_profiles(data['profiles'],prev,pinned,timer,enabled,work,previous,
                                        check_delta,control_timer))
    for row,ref in zip(data['eq'],prev['eq']['cases'],strict=True):
        score=R67['validate_trace'](row,dict(ref,steps_r54=timer,filters_r58=enabled),pinned)
        assert score==prev['computed'][str(row['seed'])]
        result['scores'][str(row['seed'])]=score
    assert len(data['jobs'])==16
    warm=defaultdict(list)
    cold=defaultdict(list)
    direct=[]
    for i,order in enumerate(ORDERS):
        group=defaultdict(list)
        for j,arm in enumerate(order):
            job=data['jobs'][i*4+j]
            steps=timer if arm=='D' else control_timer if arm=='C' else None
            filters=enabled if arm=='D' else previous if arm=='C' else None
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
    for row,ref in zip(data['search'],prev['search'],strict=True):
        assert row['steps_r54']==timer and row['filters_r58']==enabled
        orig,control,old=ref['reports']
        assert row['mask']==1024 and row['warm']==orig['warm']
        assert row['checks']==orig['checks']==control['checks']==old['checks']
        for key in ('id','seed','frames','casts','valid','rejections'): assert row[key]==ref[key]
        for key,src in (('marks_r55','marks'),('query_r51','query'),
                        ('control_r60','control')):
            assert row[key]==old[src]
        assert row['fitness']==ref['score'][0]
        assert ref['score']==list(score_native_result(ref['final'],ref['valid'],'raid-progress',ref['boss']))
        R67['check_stack'](row,pinned,old['pools'])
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
