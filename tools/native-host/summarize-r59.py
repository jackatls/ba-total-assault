"""Audit worker-local free lists and recompute all full-run medians."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import runpy
import statistics
from types import SimpleNamespace

from native_marks_r55 import check_report
from native_pools_r59 import check_counts
from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
R58=runpy.run_path(str(HERE/'summarize-r58.py'))
R56=runpy.run_path(str(HERE/'summarize-r56.py'))
R55=R58['R55']
read,digest,signature,pack_samples,samples,stats=(R55[k] for k in
    ('read','digest','signature','pack_samples','samples','stats'))
REF=R58['EVIDENCE']
INDEX=R55['INDEX']
EVIDENCE=HERE/'evidence/r59-pools.json'
T,J='pools59','filters58'
ORDERS={'compare':[T,'both','both',T],'confirm':['both',T,T,'both'],
        'isolate':[J,T,T,J],'reverse':[T,J,J,T]}
ORDERS.update({name+'2':ORDERS[name] for name in ('isolate','reverse')})
SEEDS=R55['SEEDS']
TOKEN=R55['TOKEN']


def stack_counts(path,rank):
    # One union per sample. A pool frame can still call a native fallback.
    c=Counter()
    for mod,pc,stack,n in read(path):
        c['samples']+=n
        hit=set(stack)
        if rank is not None:
            rank[mod,pc]+=n
        # Keep allocation work separate even when called inside an entity.
        phase=next((k for f in reversed(stack) for k,addr in R58['R53']['PHASES'].items()
                    if f in addr),'unassigned')
        orig=bool(hit & {'0x465f10','0x471490'})
        helper=mod=='pools59.dll'
        entry=bool(hit & {'0x3918b0','0x390fc0','0x390c30','0x3910f0'})
        if orig: c['original']+=n
        if orig and mod=='ntdll.dll': c['system_in_original']+=n
        if helper: c['pool_code']+=n
        if mod=='ntdll.dll': c['system']+=n
        if orig or helper or entry:
            c['union']+=n
        else:
            c['outside.'+phase]+=n
        if '0x466cb0' in hit: c['refill']+=n
    return dict(c)


def census(run):
    table=read(run/'frames56.json')
    path=run/'events56.bin.gz'
    classes=run/'allocation.json'
    x=R56['analyze'](gzip.decompress(path.read_bytes()),table,read(classes))
    return dict(frames=table['frames'],sequence=x['sequence'],class_hash=digest(classes),
                payload=x['bytes']['total'],total=x['events']['total'])


def probes(root,baseline):
    meta=read(root/'cpu/summary.json')
    assert meta['probe_sha256']==digest(root/'cpu/sample.dll') and meta['arm']==T
    assert meta['cpu']==8 and meta['diagnostic'] and len(meta['per_run'])==15
    g=dict(edges=read(root/'edges.json'),trace=digest(root/'trace59.dll'),timed=digest(root/'pools59.dll'))
    rank={k:Counter() for k in (J,T)}
    for name,n in (('count',3),('reference',3),('census',3),('cpu',15)):
        base=root/name
        if name!='count': base=base/'diag'
        rows=[]
        for i in range(n):
            run=base/f'run-{i+1:03}'
            row=R55['diagnostic'](run,True)
            report=read(run/'report.json')
            assert report['reused_data']==bool(i) and not report.get('reserve_r57')
            if name!='cpu': assert report['timing_is_diagnostic']
            row.update(pools=report['pools_r59'],filters=report['filters_r58'])
            if name in ('census','reference'):
                row['events']=census(run)
            if name=='cpu':
                path=run/'cpu-paths.json'
                old=baseline/f'cpu/diag/run-{i+1:03}/cpu-paths.json'
                assert digest(path)==meta['per_run'][i]['paths_sha256']
                row.update(paths=digest(path),hits=stack_counts(path,rank[T] if i else None),
                           ref_hash=digest(old),previous=stack_counts(old,rank[J] if i else None))
                assert row['hits']['samples']==meta['per_run'][i]['native']
            rows.append(row)
        g[name]=rows
    # A histogram of exclusive module+address bucket frequencies suffices for
    # the concentration curve, irrespective of cross-process load addresses.
    g['histograms']={k:sorted(Counter(r.values()).items(),reverse=True) for k,r in rank.items()}
    g['ticks']={}
    for arm in (J,T):
        rows=[]
        for i in range(5):
            run=root/f'ticks/{arm}/run-{i+1:03}'
            r=read(run/'report.json')
            assert r['loop']=='native-profile' and r['timing_is_diagnostic'] and r['reused_data']==bool(i)
            assert not r['reserve_r57']
            rows.append(dict(**R55['diagnostic'](run,True),filters=r['filters_r58'],
                             pools=r['pools_r59'],ticks=r['profile_tsc_buckets']))
        g['ticks'][arm]=rows
    return g


def check_probes(p,token,step,query,filters,pools):
    assert p['edges']==dict(objects=6000,loads=218,restored=194,billed=616448,slow=22,
                            windows=111,raw=14,joined=1)
    assert p['trace']!=p['timed']==pools['sha256']
    prev=read(REF)['probes']
    warm=[]
    alloc=[]
    cpu={J:Counter(),T:Counter()}
    for name,n in (('count',3),('reference',3),('census',3),('cpu',15)):
        assert len(p[name])==n
        for i,row in enumerate(p[name]):
            assert row['token']==token and row['steps']==step and row['query']==query
            assert row['filters']==filters and check_report(row['marks'],True)['batches']==148
            lib=row['pools']
            if name=='count':
                assert lib['diagnostic'] and lib['sha256']==p['trace'] and lib['windows']==148
                counts=lib['counts']
                check_counts(counts,148)
                assert all(counts[k]>0 for k in ('loads','empty','typed','atomic','plain','scanned','restored'))
                if i: warm.append(counts['taken'])
                continue
            assert lib==(None if name=='reference' else pools)
            if name=='census':
                events=row['events']
                assert events==p['reference'][i]['events'] and events['frames']==7200
                saved=prev['alloc'][i]['counts']
                assert events['class_hash']==saved['sha256'] and events['payload']==saved['payload']
                assert events['total']==saved['total']
                alloc.append(events)
            if name=='cpu':
                ref=prev['cpu'][i]
                assert row['ref_hash']==ref['paths'] and row['previous']['samples']==ref['hits']['samples']
                if i:
                    cpu[J].update(row['previous'])
                    cpu[T].update(row['hits'])
    assert len(set(r['sequence'] for r in alloc[1:]))==1 and alloc[0]!=alloc[1]
    for arm,c in cpu.items():
        assert 0<c['system_in_original']<=c['original']<=c['union']<=c['samples']
        assert c['union']+sum(v for k,v in c.items()if k.startswith('outside.'))==c['samples']
        frequencies=[]
        for n,count in p['histograms'][arm]:
            assert min(n,count)>0 and (not frequencies or n<frequencies[-1])
            frequencies.extend([n]*count)
        assert sum(frequencies)==c['samples']
        c['buckets']=len(frequencies)
        subtotal=0
        for i,n in enumerate(frequencies,1):
            subtotal+=n
            for pct in (50,80,95):
                if subtotal*100>=pct*c['samples']:
                    c.setdefault('top'+str(pct),i)
    assert cpu[J]['pool_code']==0 and 0<cpu[T]['pool_code']<=cpu[T]['union']
    profile={}
    for arm in (J,T):
        values=[]
        assert len(p['ticks'][arm])==5
        for i,r in enumerate(p['ticks'][arm]):
            assert r['filters']==filters and r['pools']==(pools if arm==T else None)
            assert r['token']==token and r['query']==query and r['steps']==step
            assert check_report(r['marks'],True)['batches']==148
            raw=r['ticks']
            assert set(raw)=={'state_ticks','update_ticks','pop_ticks'} and min(raw.values())>0
            if i: values.append(raw['update_ticks']*100/sum(raw.values()))
        profile[arm]=round(statistics.median(values),4)
    return dict(cpu={k:dict(c) for k,c in cpu.items()},fast=warm,cold=alloc[0],warm=alloc[1],
                update_share=profile)


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','pools'):
        directory=root/('search-'+arm)/f'candidate-{index:06}-seed-{seed}'
        report=read(directory/'report.json')
        req=read(directory/'request.json')
        assert req['seed']==seed and req['id']==index and req['checkpoint']==600
        assert req['objective']=='raid-progress' and req['update_profile']==('native' if arm=='native' else T)
        assert report['completed'] and report['worker_affinity_mask']==1024
        assert not report['original_exe_loaded'] and not report['unity_player_loaded']
        if arm=='native': assert report['update_optimization'] is None and not report['borrowed_checkpoint']
        assert report['updates']==report['final']['battle']['CurrentFrame']
        assert len(report['casts'])==report['accepted_steps']
        assert not report.get("reserve_r57")
        program=report['search_program']
        score=score_native_result(report['final'],program['valid'],'raid-progress',program['nativeRaidMetrics'])
        assert score[0]==read(directory/'result.json')['fitness']
        checks=dict(events=digest(directory/'program-events.jsonl'),states=digest(directory/'checkpoints.jsonl'),
                    casts=signature(report['casts']),inputs=signature(report['inputs']),program=signature(program),
                    final=signature(report['final']))
        reports.append(dict(checks=checks,report=digest(directory/'report.json'),query=report['query_r51'],
                            steps=report['steps_r54'],marks=report.get('marks_r55'),
                            filters=report.get('filters_r58'),pools=report.get('pools_r59')))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


opening=R58['opening']


def gather(root,baseline):
    data=dict(ref_sha256=digest(REF),probes=probes(root,baseline),series={},search=[])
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
        assert r['pools_r59']==case['pools_r59']
        case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
    data['eq']=eq
    benchmark=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    options=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    for name in ORDERS:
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
            data['search'].append(search_pair(root,i,seed))
    return data


def verify(d):
    assert d['ref_sha256']==digest(REF)
    prev=read(REF)
    old=prev['eq']
    refs={x['seed']:x for x in old['cases']}
    eq=d['eq']
    lib=eq['helper_sha256']['--experimental-steps-r54']
    filters=eq['helper_sha256']['--experimental-filters-r58']
    pool_sha=eq['helper_sha256']['--experimental-pools-r59']
    assert eq['helper_sha256']=={**old['helper_sha256'],'--experimental-pools-r59':pool_sha}
    def pool(n):
        return dict(sha256=pool_sha,diagnostic=False,windows=n)
    enabled=dict(sha256=filters,diagnostic=False)
    step={'sha256':lib,'diagnostic':False}
    first=samples(prev['series']['compare']['jobs'][0])[0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    out['probes']=check_probes(d['probes'],token,step,query,enabled,pool(148))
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
            assert r['filters_r58']==enabled and r['pools_r59']==(pool(148) if arm=='B' else None)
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
            if name==T: expected={**expected,'pools59.dll':pool_sha}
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
                assert r['pools_r59']==(pool(148) if name==T else None)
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
            load_ms=round(statistics.median(r['load_ms'] for r in rows),4),
            init_ms=round(statistics.median(r['init_ms'] for r in rows),4),
            with_setup_ms=round(statistics.median(r['total_ms']+r['load_ms']+r['init_ms'] for r in rows),4))
    rng=random.Random(5933)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
        assert a['marks'] is None and check_report(b['marks'],True)
        assert a['filters'] is None and b['filters']==enabled
        assert a['pools'] is None and b['pools']==pool(b['marks']['batches'])
        assert not row['unmatched'] and row['valid']==(not row['rejections'])
        assert all(x['reason']=='native_acceptance_deadline' for x in row['rejections'])
        assert row['casts']+len(row['rejections'])==len(row['axis']['slots'])
        assert row['score']==list(
            score_native_result(row['final'],row['valid'],'raid-progress',row['boss']))
    out['valid']=sum(row['valid'] for row in d['search'])
    out['search_casts']=sum(row['casts'] for row in d['search'])
    return out


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--baseline',type=Path,help='Original R58 profile directory')
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        if not args.baseline: parser.error('--baseline required with --results')
        evidence=gather(args.results,args.baseline)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
