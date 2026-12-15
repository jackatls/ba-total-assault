"""Audit native predicate checks and recompute all full-run medians."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import random
import runpy
import statistics

from native_marks_r55 import check_report
from native_filters_r58 import FIELDS, check_counts
from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
R55=runpy.run_path(str(HERE/'summarize-r55.py'))
read,digest,signature,pack_samples,samples,stats=(R55[k] for k in
    ('read','digest','signature','pack_samples','samples','stats'))
REF=R55['EVIDENCE']
INDEX=R55['INDEX']
EVIDENCE=HERE/'evidence/r58-filters.json'
T,J='filters58','marks55'
ORDERS={'compare':[T,'both','both',T],'confirm':['both',T,T,'both'],
        'isolate':[J,T,T,J],'reverse':[T,J,J,T]}
ORDERS.update({name+'2':ORDERS[name] for name in ('isolate','reverse')})
SEEDS=R55['SEEDS']
TOKEN=R55['TOKEN']


AREAS={'predicate':'0x1321660','find_method':'0x1321170','first':'0x13226e0','aura':'0x131dee0',
       'selector':'0x1334a70','personality':'0x1322f30','tag':'0x1323580'}
TYPES={k:f'MX.Logic.Data.{k}Constraint.<>c__DisplayClass4_0' for k in ('PersonalityId','Tag')}


R53=R55['R53']


def path_counts(path):
    counter=Counter()
    for module,pc,stack,n in read(path):
        counter['samples']+=n
        for name,entry in AREAS.items():
            if entry in stack: counter[name]+=n
        if module=='filters58.dll': counter['helper']+=n
        if module=='filters58.dll' or AREAS['predicate'] in stack: counter['combined']+=n
    return counter


def counts(path):
    classes=read(path)
    return dict(total=sum(r['count']for r in classes),payload=sum(r['bytes']for r in classes),
                classes=len(classes),sha256=digest(path),
                **{name:sum(r['count'] for r in classes if r['label']==label) for name,label in TYPES.items()})


def probes(root,baseline):
    groups={}
    trace=digest(root/'live/trace58.dll')
    timed=digest(root/'live/filters58.dll')
    assert trace!=timed
    meta=read(root/'cpu/summary.json')
    assert meta['probe_sha256']==digest(root/'cpu/sample.dll') and meta['arm']==T
    assert meta['cpu']==8 and meta['diagnostic'] and len(meta['per_run'])==15
    callers=read(R53['REF50'])['callers']
    bins=Counter()
    alloc=read(root/'alloc/summary.json')
    assert len(alloc)==3
    for folder,n in (('count',3),('alloc',3),('cpu',15)):
        rows=[]
        base=root/'live/count' if folder=='count' else root/folder/'diag'
        for i in range(n):
            run=base/f'run-{i+1:03}'
            row=R55['diagnostic'](run,True)
            r=read(run/'report.json')
            assert r['reused_data']==bool(i) and not r.get('reserve_r57')
            row['filters']=r['filters_r58']
            if folder!='cpu': assert r['timing_is_diagnostic']
            if folder=='alloc':
                row['counts']=counts(run/'allocation.json')
                assert alloc[i]['sha256']==row['counts']['sha256'] and alloc[i]['arm']==T
                row['reference']=counts(baseline/f'alloc55/diag/run-{i+1:03}/allocation.json')
            if folder=='cpu':
                path=run/'cpu-paths.json'
                old=baseline/f'cpu55/diag/run-{i+1:03}/cpu-paths.json'
                assert digest(path)==meta['per_run'][i]['paths_sha256']
                row.update(paths=digest(path),hits=path_counts(path),ref_paths=digest(old),reference=path_counts(old))
                assert row['hits']['samples']==meta['per_run'][i]['native']
                if i:
                    for module,pc,stack,freq in read(path):
                        bins[R53['classify'](stack,callers,module,pc)]+=freq
            rows.append(row)
        groups[folder]=rows
    groups.update(trace=trace,timed=timed,edges=read(root/'edges.json'),bins=bins)
    return groups


def check_probes(p,token,step,query,lib):
    assert p['edges']==dict(masks=2048,calls=13328,initializers=1)
    assert p['timed']==lib and p['trace']!=lib
    reference=read(REF)['profiles'][J]
    cpu={J:Counter(),T:Counter()}
    shadow=[]
    saved=[]
    for name,n in (('count',3),('alloc',3),('cpu',15)):
        assert len(p[name])==n
        for i,row in enumerate(p[name]):
            assert row['token']==token and row['query']==query and row['steps']==step
            assert check_report(row['marks'],True)['batches']==148
            c=row['filters']
            if name=='count':
                assert c['sha256']==p['trace'] and c['diagnostic']
                checks=c['checks']
                check_counts(checks)
                totals={k:sum(x[k] for x in checks) for k in FIELDS if k!='lookup'}
                assert totals['first']==(0 if i else 11)
                assert totals['reject'] and totals['guard'] and totals['native'] and totals['nonempty']
                shadow.append(totals)
                continue
            assert c==dict(sha256=lib,diagnostic=False)
            ref=reference[name][i]
            if name=='alloc':
                assert all(row['reference'][k]==v for k,v in ref['counts'].items() if k!='warm')
                delta={k:row['reference'][k]-row['counts'][k] for k in ('total','payload',*TYPES)}
                saved.append(delta)
            else:
                assert row['ref_paths']==ref['paths'] and row['reference']['samples']==ref['native']
                if i:
                    cpu[J].update(row['reference'])
                    cpu[T].update(row['hits'])
    assert shadow[1]==shadow[2] and saved[1]==saved[2]
    assert 0<cpu[T]['helper']<=cpu[T]['combined']<=cpu[T]['samples']
    old=Counter()
    for r in reference['cpu'][1:]:
        old.update(r['bins'])
    for arm,bins in ((J,old),(T,p['bins'])):
        phases,hits=R53['totals'](bins)
        assert sum(phases.values())==hits['samples']==cpu[arm]['samples']
        keys=('target','memory','target_memory','all_coroutine','passive_update',
              'expression_or_function','extra.tree','extra.spawn')
        assert not set(cpu[arm]).intersection(keys)
        cpu[arm].update({k:hits[k] for k in keys})
        cpu[arm]['phases']=dict(phases)
    return dict(cpu={k:dict(c) for k,c in cpu.items()},shadow=shadow,saved=saved)


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','filters'):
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
                            filters=report.get('filters_r58')))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def opening(run):
    values=[]
    with gzip.open(run/'checkpoints.jsonl.gz','rb') as stream:
        for frame in range(2):
            d=json.loads(next(stream))
            cards=d['cards']
            assert d['battle']['CurrentFrame']==frame
            hand=[(r['card'] or {}).get('CharacterId') for r in cards['hand']]
            deck=[r['CharacterId'] for r in cards['deck']]
            values.append(dict(frame=frame,hand=hand,deck=deck,cards=signature(cards)))
    return values


def gather(root,baseline):
    data=dict(ref_sha256=digest(REF),probes=probes(root,baseline),series={},search=[])
    path=root/'eq'
    data['extra']={}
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
        case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
        if case['seed']==371: continue
        run=root/'extra'/str(case['seed'])
        extra=read(run/'report.json')
        assert extra['timing_is_diagnostic'] and extra['worker_affinity_mask']==256
        assert extra['completed'] and not extra['original_exe_loaded'] and not extra['unity_player_loaded']
        for k in ('final','casts','inputs','updates','accepted_steps','marks_r55','steps_r54','query_r51'):
            assert extra[k]==r[k],k
        with gzip.open(run/'checkpoints.jsonl.gz','rb') as stream:
            states=hashlib.file_digest(stream,'sha256').hexdigest()
        data['extra'][str(case['seed'])]=dict(report=digest(run/'report.json'),states=states,
              inputs=digest(run/'inputs.jsonl'),filters=extra['filters_r58'])
    data['eq']=eq
    for name in ORDERS:
        folder=root/name
        batch=read(folder/'series.json')
        for idx,job in enumerate(batch['jobs'],1):
            for j,row in enumerate(job['rows'],1):
                f=folder/f"{idx:02}-{job['group']}"/f'run-{j:03}'/'report.json'
                assert digest(f)==row['report_sha256']
                r=read(f)
                assert r['query_r51']==row['query_r51'] and r['steps_r54']==row['steps_r54']
                assert r['marks_r55']==row['marks_r55'] and r['filters_r58']==row['filters_r58'] and not r.get('reserve_r57')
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
    assert eq['helper_sha256']=={**old['helper_sha256'],'--experimental-filters-r58':filters}
    enabled=dict(sha256=filters,diagnostic=False)
    step={'sha256':lib,'diagnostic':False}
    first=samples(prev['series']['compare']['jobs'][0])[0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    out['probes']=check_probes(d['probes'],token,step,query,filters)
    assert refs[371]['states']==7201
    before,after=d['opening']
    assert before==after and [r['frame'] for r in after]==[0,1]
    assert after[0]['hand']==[None]*3 and len(after[1]['hand'])==3 and all(after[1]['hand'])
    assert Counter(after[0]['deck'])==Counter(after[1]['hand']+after[1]['deck'])
    out['first_hand']=after[1]['hand']
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    assert set(d['extra'])=={str(s) for s in refs if s!=371}
    out['extra']={}
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['steps_r54']==step
        info=check_report(case['marks_r55'],ref['borrowed_checkpoint']['deferred'])
        assert info==ref['marks_r55'] and case['filters_r58']==enabled
        if case['seed']==371: assert info['batches']==7200
        for key in ('stage','frames','casts','coverage','states','stride','accepted_casts_sha256',
                    'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                    'boss_final','fixture_sha256','borrowed_checkpoint','score_inputs'):
            assert case[key]==ref[key],key
        if case['seed']!=371:
            x=d['extra'][str(case['seed'])]
            assert x['states']==ref['decompressed_sha256'] and x['inputs']==ref['native_raw_sha256']['inputs.jsonl']
            assert x['filters']['diagnostic'] and x['filters']['sha256']==d['probes']['trace']
            checks=x['filters']['checks']
            check_counts(checks)
            out['extra'][str(case['seed'])]={k:sum(r[k] for r in checks) for k in FIELDS if k!='lookup'}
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
            assert r['filters_r58']==(enabled if arm=='B' else None)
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
            if name==T: expected={**expected,'filters58.dll':filters}
            assert libraries==expected
            values=samples(job)
            result['process_warm_medians'].append(round(statistics.median(r['total_ms'] for r in values[1:]),4))
            for i,r in enumerate(values):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,step if name!='both' else None)
                if name!='both': assert check_report(r['marks_r55'],True)['batches']==148
                else: assert r['marks_r55'] is None
                if name==T:
                    assert r['filters_r58']==enabled
                    if i: all_warm.append(r)
                else: assert r['filters_r58'] is None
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
    rng=random.Random(5811)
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
    parser.add_argument('--baseline',type=Path,help='Original R55 profile directory')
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
