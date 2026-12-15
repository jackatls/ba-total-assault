"""Recompute CPU-10 R54 tests, queue handoffs, full replay and search scores."""
import argparse
import runpy
import hashlib
import json
from pathlib import Path
import random
import statistics

from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
REF=HERE/'evidence/r51-queries.json'
INDEX=HERE/'evidence/r40-equivalence.json'
EVIDENCE=HERE/'evidence/r54-steps.json'
T="steps54"
J="joint51"
ORDERS={"compare":[T,"both","both",T],"confirm":["both",T,T,"both"],
        "isolate":[J,T,T,J],"reverse":[T,J,J,T]}
ORDERS.update({k+"2":ORDERS[k] for k in ("isolate","reverse")})
SEEDS=(1709,20261215,82703)
TOKEN=('checkpoints_sha256','inputs_sha256','casts_sha256')


R52=runpy.run_path(str(HERE/'summarize-r52.py'))
pack_samples, samples, stats = (R52[x] for x in ('pack_samples','samples','stats'))


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','steps'):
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
        program=report['search_program']
        score=score_native_result(report['final'],program['valid'],'raid-progress',program['nativeRaidMetrics'])
        assert score[0]==read(directory/'result.json')['fitness']
        checks=dict(events=digest(directory/'program-events.jsonl'),states=digest(directory/'checkpoints.jsonl'),
                    casts=signature(report['casts']),inputs=signature(report['inputs']),program=signature(program),
                    final=signature(report['final']))
        reports.append(dict(checks=checks,report=digest(directory/'report.json'),query=report['query_r51'],
                            steps=report['steps_r54']))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def cpu_context(previous,method):
    """Count the same MoveNext inside the pinned older CPU paths only."""
    old=read(HERE/'evidence/r53-paths.json')
    result=[]
    for i,r in enumerate(old['batches'][J]['per_run'][1:],2):
        f=previous/J/'diag'/f'run-{i:03}'/'cpu-paths.json'
        assert digest(f)==r['paths_sha256']
        hits=sum(n for _,_,stack,n in read(f) if method in stack)
        result.append(dict(sha256=digest(f),hits=hits))
    return dict(method=method,rows=result)


def gather(root,previous=None):
    data=dict(ref_sha256=digest(REF),traces=read(root/'probe'/'traces.json'),edges=read(root/'edges.json'),
              series={},search=[])
    if previous:
        moves=data['traces']['fast'][-1]['moves']
        data['cpu_context']=cpu_context(previous,max(moves,key=lambda k:sum(moves[k])))
    path=root/'eq'
    eq=read(path/'evidence.json')
    for case in eq['cases']:
        file=path/str(case['seed'])/'custom'/'report.json'
        assert digest(file)==case['candidate_raw_sha256']['report.json']
        r=read(file)
        assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
        case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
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
    old=prev['eq'][J]
    refs={x['seed']:x for x in old['cases']}
    eq=d['eq']
    lib=eq['helper_sha256']['--experimental-steps-r54']
    assert eq['helper_sha256']=={**old['helper_sha256'],'--experimental-steps-r54':lib}
    step={'sha256':lib,'diagnostic':False}
    first=prev['series']['compare-joint']['jobs'][0]['rows'][0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    edges=d['edges']
    assert edges['library']==lib and edges['cleanup']==old['helper_sha256']['--experimental-coroutine-cleanup']
    assert edges['digests']['native']==edges['digests'][T]==hashlib.sha256(json.dumps(edges['cases']).encode()).hexdigest()
    assert set(edges['cases'])=={'empty','finished','pre_countdown','late_countdown','wait_dependency',
                                  'cancelled','mixed','negative'}
    assert all(not cases[-1]['active'] for cases in edges['cases'].values())
    assert edges['cases']['wait_dependency'][3]['active']==[[1,0]]
    out['edge_calls']=sum(len(cases)-1 for cases in edges['cases'].values())
    trace=d['traces']
    assert set(trace)=={'base','fast','handoff'} and all(len(rows)==3 for rows in trace.values())
    for i in range(3):
        base,fast,handoff=[trace[name][i] for name in ('base','fast','handoff')]
        assert base['library']==fast['library'] and len({lib,base['library'],handoff['library']})==3
        assert all(not x for group in base['steps'].values() for x in group.values())
        for row in (base,fast,handoff):
            assert row['token']==token and row['digest']==base['digest'] and row['warm']==(i>0)
            assert row['boundaries']==28802 and set(row['steps'])=={'update','late'}
            for j,phase in enumerate(('update','late')):
                assert sum(x[j] for x in row['moves'].values())==row['steps'][phase]['advanced']
        for phase in ('update','late'):
            a,b=[r['steps'][phase] for r in (fast,handoff)]
            assert a['read']==b['read']>0 and not a['unhandled'] and not a['native_post']
            assert b['unhandled']==b['read']//7 and 0<b['native_post']<=b['advanced']//5
            for c in (a,b):
                assert c['read']==c['other_phase']+c['advanced']+c['decrement']+c['unhandled']
                assert 0<c['complete']<c['advanced'] and not c['wrong']
                assert c['confirmed']==c['read']-c['unhandled']+c['advanced']-c['complete']-c['native_post']
    out['checks']={name:sum(x[name] for x in fast['steps'].values()) for name in ('read','advanced','confirmed')}
    out['forced']={name:sum(x[name] for x in handoff['steps'].values()) for name in ('unhandled','native_post')}
    assert all(row['moves']==fast['moves'] for row in trace['fast'])
    if 'cpu_context' in d:
        prev_samples=read(HERE/'evidence/r53-paths.json')['batches'][J]['per_run'][1:]
        context=d['cpu_context']
        assert context['method']==max(fast['moves'],key=lambda k:sum(fast['moves'][k]))
        for row,record in zip(context['rows'],prev_samples,strict=True):
            assert row['sha256']==record['paths_sha256'] and 0<=row['hits']<=record['native']
        out['joint51_context']=dict(hits=sum(r['hits'] for r in context['rows']),
                                    samples=sum(r['native'] for r in prev_samples))
    assert refs[371]['states']==7201
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['steps_r54']==step
        for key in ('stage','frames','casts','coverage','states','stride','accepted_casts_sha256',
                    'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                    'boss_final','fixture_sha256','borrowed_checkpoint','score_inputs'):
            assert case[key]==ref[key],key
        final=case['score_inputs']
        out[str(case['seed'])]=list(score_native_result(final,True,'raid-progress',final['boss']))


    def validate(r,i,borrow,q,steps):
        assert r['worker_mask']==1024 and r['standalone'] and r['warm']==(i>0)
        assert r['updates']==7200 and r['accepted']==52 and r['frames_logged']==13
        assert abs(r['total_ms']-r['gc_ms']-r['observed_ms'])<1e-6
        assert [r[k] for k in TOKEN]==token
        assert r['query_r51']==q and r['borrow']==borrow and r['steps_r54']==steps

    assert set(d['series'])==set(ORDERS)
    pooled={J:[],T:[]}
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
            assert len(job['rows'])==7 and libraries.get('steps54.dll')==(lib if name==T else None)
            expected=prev['series']['compare-joint']['jobs'][int(name=='both')]['libraries']
            assert {k:v for k,v in libraries.items() if k!='steps54.dll'}==expected
            values=samples(job)
            result['process_warm_medians'].append(round(statistics.median(r['total_ms'] for r in values[1:]),4))
            for i,r in enumerate(values):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,step if name==T else None)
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
    rng=random.Random(5409)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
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
    parser.add_argument('--r53',type=Path,help='Optional R53 native sample root')
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=gather(args.results,args.r53)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
