"""Shared audit for control60 and profiles adding an isolated native helper."""
from dataclasses import dataclass
from collections import Counter
import json
from pathlib import Path
import random
import runpy
import statistics
from types import SimpleNamespace

from native_marks_r55 import check_report
from control_reads_r60 import check_report as check_control
from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
R59=runpy.run_path(str(HERE/'summarize-r59.py'))
R55=R59['R55']
read,digest,signature,pack_samples,samples,stats=(R55[k] for k in
    ('read','digest','signature','pack_samples','samples','stats'))
INDEX=R55['INDEX']
SEEDS=R55['SEEDS']
TOKEN=R55['TOKEN']
opening=R59['opening']


@dataclass(frozen=True)
class Experiment:
    reference: Path
    baseline: str
    candidate: str
    search_seed: int
    probes: object
    check_probes: object
    # For an additional native library, specify flag, report key and DLL.
    extra: tuple=()

    @property
    def orders(self):
        T,J=self.candidate,self.baseline
        orders={'compare':[T,'both','both',T],'confirm':['both',T,T,'both'],
                'isolate':[J,T,T,J],'reverse':[T,J,J,T]}
        orders.update({name+'2':orders[name] for name in ('isolate','reverse')})
        return orders

    def gather(self,root):
        return gather(self,root)

    def verify(self,data):
        return verify(self,data)


def search_pair(exp,root,index,seed,folders=None):
    reports=[]
    profiles=('native',exp.baseline,exp.candidate)
    if folders is None:
        folders=tuple(p.rstrip('0123456789') for p in profiles)
    for profile,arm in zip(profiles,folders,strict=True):
        directory=root/('search-'+arm)/f'candidate-{index:06}-seed-{seed}'
        report=read(directory/'report.json')
        req=read(directory/'request.json')
        assert req['seed']==seed and req['id']==index and req['checkpoint']==600
        assert req['objective']=='raid-progress' and req['update_profile']==profile
        assert report['completed'] and report['worker_affinity_mask']==1024
        assert not report['original_exe_loaded'] and not report['unity_player_loaded']
        if arm=='native': assert report['update_optimization'] is None and not report['borrowed_checkpoint']
        assert report['updates']==report['final']['battle']['CurrentFrame']
        assert len(report['casts'])==report['accepted_steps']
        assert not report.get("reserve_r57")
        program=report['search_program']
        events=[json.loads(line) for line in (directory/'program-events.jsonl').read_bytes().splitlines()]
        assert [e for e in events if e['kind']=='rejected']==[dict(kind='rejected',**x) for x in program['rejections']]
        score=score_native_result(report['final'],program['valid'],'raid-progress',program['nativeRaidMetrics'])
        assert score[0]==read(directory/'result.json')['fitness']
        checks=dict(events=digest(directory/'program-events.jsonl'),states=digest(directory/'checkpoints.jsonl'),
                    casts=signature(report['casts']),inputs=signature(report['inputs']),program=signature(program),
                    final=signature(report['final']))
        gc=read(directory/'native-gc.json')
        assert not report['timing_is_diagnostic']
        reports.append(dict(checks=checks,report=digest(directory/'report.json'),query=report['query_r51'],
                            profile=req['update_profile'],warm=report['reused_data'],
                            observed_ms=report['timings_ms']['battle_with_observation'],gc_ms=gc['maintenance_ms'],
                            released=report['native_roots']['released_observations'],
                            steps=report['steps_r54'],marks=report.get('marks_r55'),
                            filters=report.get('filters_r58'),pools=report.get('pools_r59'),
                            control=report.get('control_r60'),checkpoint=report.get('borrowed_checkpoint')))
        if exp.extra:
            reports[-1][exp.extra[1]]=report.get(exp.extra[1])
    assert reports[0]['checks']==reports[1]['checks']==reports[2]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def gather(exp,root):
    data=dict(ref_sha256=digest(exp.reference),probes=exp.probes(root),series={},search=[])
    path=root/'eq'
    data['pairs']=read(root/'pair/pairs.json')
    eq=read(path/'evidence.json')
    case371=next(c for c in read(path/'matrix.json')['cases'] if c['seed']==371)
    comparison=case371['comparisons']['custom']
    original=Path(comparison[comparison.index('--pair')+1])
    data['opening']=[opening(original),opening(path/'371/custom')]
    for case in eq['cases']:
        file=path/str(case['seed'])/'custom'/'report.json'
        assert digest(file)==case['candidate_raw_sha256']['report.json']
        r=read(file)
        assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
        assert r['marks_r55']==case['marks_r55'] and r['filters_r58']==case['filters_r58'] and not r.get('reserve_r57')
        assert r['pools_r59']==case['pools_r59'] and r['control_r60']==case['control_r60']
        if exp.extra: assert r[exp.extra[1]]==case[exp.extra[1]]
        case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
    data['eq']=eq
    benchmark=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    options=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    for name in exp.orders:
        folder=root/name
        batch=read(folder/'series.json')
        for idx,job in enumerate(batch['jobs'],1):
            for j,row in enumerate(job['rows'],1):
                f=folder/f"{idx:02}-{job['group']}"/f'run-{j:03}'/'report.json'
                assert digest(f)==row['report_sha256']
                assert benchmark['sample'](f.parent,options,j-1)==row
                r=read(f)
                gc=read(f.parent/'native-gc.json')
                row.update(after_gc=gc['private_bytes_after_collection'],cap=gc['private_memory_limit_bytes'],
                           load_ms=r['timings_ms']['load'],init_ms=r['timings_ms']['initialize'])
                assert r['query_r51']==row['query_r51'] and r['steps_r54']==row['steps_r54']
                assert r['marks_r55']==row['marks_r55'] and r['filters_r58']==row['filters_r58'] and not r.get('reserve_r57')
                assert r['pools_r59']==row['pools_r59']
                assert not r['timing_is_diagnostic'] and not r['steps_trace_r54'] and not r['templates_r52']
                for k in ('battle','summary'):
                    assert r['final'][k]==eq['cases'][0]['score_inputs'][k]
            pack_samples(job)
        data['series'][name]=batch
    for i in range(4):
        for seed in SEEDS:
            data['search'].append(search_pair(exp,root,i,seed))
    return data


def verify(exp,d):
    T,J,ORDERS=exp.candidate,exp.baseline,exp.orders
    assert d['ref_sha256']==digest(exp.reference)
    prev=read(exp.reference)
    old=prev['eq']
    refs={x['seed']:x for x in old['cases']}
    eq=d['eq']
    lib=eq['helper_sha256']['--experimental-steps-r54']
    filters=eq['helper_sha256']['--experimental-filters-r58']
    pool_sha=eq['helper_sha256']['--experimental-pools-r59']
    expected_helpers=dict(old['helper_sha256'])
    if exp.extra:
        flag,key,dll=exp.extra
        sha=eq['helper_sha256'][flag]
        assert flag not in expected_helpers and len(sha)==64
        expected_helpers[flag]=sha
        helper=dict(sha256=sha,diagnostic=False)
    assert eq['helper_sha256']==expected_helpers

    def check_variant(row,active):
        if exp.extra:
            assert row.get(exp.extra[1])==(helper if active else None)
    def pool(n):
        return dict(sha256=pool_sha,diagnostic=False,windows=n)
    enabled=dict(sha256=filters,diagnostic=False)
    step={'sha256':lib,'diagnostic':False}
    first=samples(prev['series']['compare']['jobs'][0])[0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    control=dict(sha256=reader,windows=148,reads=4701,getters=1805,regular=520,deferred=True)
    check_control(control,first['borrow'],148)
    baseline_control=first.get('control_r60')
    assert baseline_control==(None if J=='pools59' else control)
    out['probes']=exp.check_probes(d['probes'],token,step,query,enabled,pool(148),control,
                                  *([helper] if exp.extra else []))
    assert refs[371]['states']==7201
    before,after=d['opening']
    assert before==after==prev['opening'][0] and [r['frame'] for r in after]==[0,1]
    assert after[0]['hand']==[None]*3 and len(after[1]['hand'])==3 and all(after[1]['hand'])
    assert Counter(after[0]['deck'])==Counter(after[1]['hand']+after[1]['deck'])
    out['first_hand']=after[1]['hand']
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['steps_r54']==step
        info=check_report(case['marks_r55'],ref['borrowed_checkpoint']['deferred'])
        assert info==ref['marks_r55'] and case['filters_r58']==enabled
        assert case['pools_r59']==pool(info['batches'])
        check_control(case['control_r60'],case['borrowed_checkpoint'],info['batches'])
        check_variant(case,True)
        if baseline_control:
            assert case['control_r60']==ref['control_r60']
        if case['seed']==371: assert info['batches']==7200
        for key in ('stage','frames','casts','coverage','states','stride','accepted_casts_sha256',
                    'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                    'boss_final','fixture_sha256','borrowed_checkpoint','score_inputs'):
            assert case[key]==ref[key],key
        final=case['score_inputs']
        out[str(case['seed'])]=list(score_native_result(final,True,'raid-progress',final['boss']))

    def validate(r,i,borrow,q,steps):
        assert r['reserve_r57'] is None
        assert r['worker_mask']==1024 and r['standalone'] and r['warm']==(i>0)
        assert r['updates']==7200 and r['accepted']==52 and r['frames_logged']==13
        assert abs(r['total_ms']-r['gc_ms']-r['observed_ms'])<1e-6
        assert [r[k] for k in TOKEN]==token
        assert r['query_r51']==q and r['borrow']==borrow and r['steps_r54']==steps

    pairs=[]
    assert len(d['pairs'])==2
    pair_warm={'A':[],'B':[]}
    for job,order in zip(d['pairs'],('A'+'ABBA'*4,'B'+'BAAB'*4),strict=True):
        assert job['order']==order
        arm_rows={'A':[],'B':[]}
        for i,(r,arm) in enumerate(zip(samples(job),order,strict=True)):
            validate(r,i,first['borrow'],query,step)
            assert r['arm']==arm and check_report(r['marks_r55'],True)['batches']==148
            assert r['filters_r58']==enabled and r['pools_r59']==pool(148)
            assert r.get('control_r60')==(control if arm=='B' else baseline_control)
            check_variant(r,arm=='B')
            if i:
                arm_rows[arm].append(r)
                pair_warm[arm].append(r)
            else:
                cold=r['total_ms']
        differences=[round(a['total_ms']-b['total_ms'],4) for a,b in zip(arm_rows['A'],arm_rows['B'],strict=True)]
        pairs.append(dict(order=order,cold=round(cold,4),delta_ms=differences,
                          **{k:stats(v) for k,v in arm_rows.items()}))
    out['sensitivity']=dict(processes=pairs,pooled={k:stats(v) for k,v in pair_warm.items()})
    assert set(d['series'])==set(ORDERS)
    pooled={J:[],T:[]}
    all_warm=[]
    resources={name:[] for name in (T,J,'both')}
    for key,order in ORDERS.items():
        batch=d['series'][key]
        assert batch['cpu_index']==10 and batch['seed']==371 and batch['checkpoint']==600 and batch['repeat']==7
        assert batch['fixture_sha256']==refs[371]['fixture_sha256'] and batch['plan_sha256']==refs[371]['plan_sha256']
        assert batch['order']==[j['group'] for j in batch['jobs']]==order
        baseline=J if J in order else 'both'
        result={'cold_ms':[],'process_warm_medians':[]}
        warm={T:[],baseline:[]}
        for job in batch['jobs']:
            name=job['group']
            libraries=job['libraries']
            assert len(job['rows'])==7 and libraries.get('steps54.dll')==(lib if name!='both' else None)
            expected=prev['series']['compare']['jobs'][int(name=='both')]['libraries']
            if exp.extra and name==T: expected={**expected,dll:sha}
            assert libraries==expected
            values=samples(job)
            result['process_warm_medians'].append(round(statistics.median(r['total_ms'] for r in values[1:]),4))
            for i,r in enumerate(values):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,step if name!='both' else None)
                assert 0<r['after_gc']<r['cap'] and 0<r['peak_private_bytes']<=r['cap']
                assert min(r['load_ms'],r['init_ms'])>=0
                if i: resources[name].append(r)
                if name!='both': assert check_report(r['marks_r55'],True)['batches']==148
                else: assert r['marks_r55'] is None
                assert r['filters_r58']==(enabled if name!='both' else None)
                assert r['pools_r59']==(pool(148) if name!='both' else None)
                check_variant(r,name==T)
                assert r.get('control_r60')==(control if name==T else baseline_control if name==J else None)
                if name!='both':
                    saving=control['reads'] if name==T and not baseline_control else 0
                    assert r['released_roots']==first['released_roots']-(2 if i else 0)-saving
                if name==T and i: all_warm.append(r)
                if i: warm[name].append(r)
                else: result['cold_ms'].append(round(r['total_ms'],4))
        for name,rows in warm.items():
            assert len(rows)==12
            result[name]=stats(rows)
            assert abs(result[name]['total_ms']-batch['warm_ms'][name]['median'])<.000051
            if baseline==J: pooled[name].extend(rows)
        result['reduction_pct']=round(100*(1-result[T]['total_ms']/result[baseline]['total_ms']),3)
        out[key]=result
    out['paired_pool']={name:stats(rows) for name,rows in pooled.items()}
    out['direct_pct']=round(100*(1-out['paired_pool'][T]['total_ms']/out['paired_pool'][J]['total_ms']),3)
    cold_all=[r['total_ms'] for batch in d['series'].values() for job in batch['jobs']
              if job['group']==T for r in samples(job) if not r['warm']]
    assert len(cold_all)==12 and len(all_warm)==72 and all(len(rows)==48 for rows in pooled.values())
    out['cold_median']=round(statistics.median(cold_all),4)
    out['initial_pair']={name:stats(rows[:24]) for name,rows in pooled.items()}
    out['repeat_pair']={name:stats(rows[24:]) for name,rows in pooled.items()}
    out['all_warm']=stats(all_warm)
    out['n']=len(all_warm)
    noncompute=[r['total_ms']-r['host_compute_ms'] for r in all_warm]
    out['overhead']=dict(median=round(statistics.median(noncompute),4),
                         above_50=sum(n>50 for n in noncompute),
                         low=round(min(noncompute),4),high=round(max(noncompute),4))
    out['resources']={}
    for name,rows in resources.items():
        out['resources'][name]=dict(n=len(rows),peak_max=max(r['peak_private_bytes'] for r in rows),
            after_max=max(r['after_gc'] for r in rows),after_median=statistics.median(r['after_gc'] for r in rows),
            released=statistics.median(r['released_roots'] for r in rows),
            load_ms=round(statistics.median(r['load_ms'] for r in rows),4),
            init_ms=round(statistics.median(r['init_ms'] for r in rows),4),
            with_setup_ms=round(statistics.median(r['total_ms']+r['load_ms']+r['init_ms'] for r in rows),4))
    rng=random.Random(exp.search_seed)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    search_time={J:[],T:[]}
    rejected=Counter()
    for row in d['search']:
        a,j,b=row['reports']
        assert [r['profile'] for r in row['reports']]==['native',J,T]
        assert a['warm']==b['warm']==j['warm']
        assert j['control']==(b['control'] if baseline_control else None)
        for report in (a,j,b): check_variant(report,report is b)
        for k in ('checks','query','steps','marks','filters','pools','checkpoint'):
            assert b[k]==j[k]
        for r in (j,b):
            assert min(r['observed_ms'],r['gc_ms'])>0
            if r['warm']: search_time[r['profile']].append(r['observed_ms']+r['gc_ms'])
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
        assert a['marks'] is None and check_report(b['marks'],True)
        assert a['filters'] is None and b['filters']==enabled
        assert a['pools'] is None and b['pools']==pool(b['marks']['batches'])
        assert a['control'] is None and a['checkpoint'] is None
        check_control(b['control'],b['checkpoint'],b['marks']['batches'])
        assert b['control']['sha256']==reader
        assert not row['unmatched'] and row['valid']==(not row['rejections'])
        for x in row['rejections']:
            slots=row['axis']['slots']
            assert 0<=x['slot']<len(slots)
            delay=x['frame']-slots[x['slot']]['atFrame']
            # Mirror tick() and finish() in search_controller.py. Neither
            # outcome turns an unaccepted input into a successful cast.
            if x['reason']=='native_acceptance_deadline':
                assert delay>=30 and x['frame']<=row['frames']
            else:
                assert x['reason']=='battle_ended_before_acceptance'
                assert x['frame']==row['frames'] and 0<=delay<30
            rejected[x['reason']]+=1
        assert row['casts']+len(row['rejections'])==len(row['axis']['slots'])
        assert row['score']==list(
            score_native_result(row['final'],row['valid'],'raid-progress',row['boss']))
    assert len(search_time[J])==len(search_time[T])==11
    out['search_time']={k:round(statistics.median(v),4) for k,v in search_time.items()}
    out['search_time']['faster']=sum(b<a for a,b in zip(search_time[J],search_time[T],strict=True))
    out['rejected']=dict(rejected)
    out['valid']=sum(row['valid'] for row in d['search'])
    out['search_casts']=sum(row['casts'] for row in d['search'])
    return out
