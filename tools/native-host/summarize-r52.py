"""Audit R52 original-vs-direct predicate checks, replays and all timer samples."""
import argparse
import gzip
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
EVIDENCE=HERE/'evidence/r52-templates.json'
T="templates52"
J="joint51"
ORDERS={"compare":[T,"both","both",T],"confirm":["both",T,T,"both"],
        "isolate":[J,T,T,J],"reverse":[T,J,J,T]}
ORDERS.update({k+"2":ORDERS[k] for k in ("isolate","reverse")})
SEEDS=(1709,20261215,82703)
TOKEN=('checkpoints_sha256','inputs_sha256','casts_sha256')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','templates'):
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
                            templates=report['templates_r52']))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def pack_samples(job):
    """Store invariant fields once only if they match in every round."""
    rows=job['rows']
    common={k:v for k,v in rows[0].items() if k not in ('warm','arm','report_sha256')
            and not k.endswith('_ms') and all(row[k]==v for row in rows)}
    job['constants']=common
    job['rows']=[{k:v for k,v in row.items() if k not in common} for row in rows]


def samples(job):
    for row in job['rows']:
        assert not set(row).intersection(job['constants'])
    return [{**job['constants'],**row} for row in job['rows']]


def allocation_changes(root,idx,alloc):
    jobs=[]
    for arm,name in ((J,'alloc51'),(T,'alloc52')):
        f=root/name/'diag'/f'run-{idx+1:03}'/'allocation.json'
        sample=alloc[arm][idx]
        assert digest(f)==sample['sha256']
        rows=read(f)
        by_tag={r['tag']:r for r in rows}
        assert len(by_tag)==len(rows)==sample['classes']
        assert sum(x['count'] for x in rows)==sample['total']
        assert sum(x['bytes'] for x in rows)==sample['payload']
        jobs.append(by_tag)
    before,after=jobs
    changes=[]
    for key in sorted(set(before)|set(after)):
        if before.get(key)==after.get(key): continue
        a,b=before.get(key,{}),after.get(key,{})
        assert not a or not b or a['label']==b['label']
        changes.append(dict(tag=key,label=(a or b)['label'],
                            count=a.get('count',0)-b.get('count',0),
                            bytes=a.get('bytes',0)-b.get('bytes',0)))
    return changes


def gather(root):
    data=dict(ref_sha256=digest(REF),cases=read(root/'cases.json'),shadow=[],series={},alloc={},search=[])
    for j in range(3):
        folder=root/'shadow'/f'run-{j+1:03}'
        r=read(folder/'report.json')
        assert r['completed'] and r['timing_is_diagnostic'] and r['updates']==7200
        assert r['worker_affinity_mask']==256 and r['accepted_steps']==52
        with gzip.open(folder/'checkpoints.jsonl.gz','rb') as stream:
            h=hashlib.file_digest(stream,'sha256').hexdigest()
        data['shadow'].append(dict(query=r['query_r51'],templates=r['templates_r52'],
                                   report=digest(folder/'report.json'),
                                   token=[h,digest(folder/'inputs.jsonl'),signature(r['casts'])]))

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
                assert r['query_r51']==row['query_r51'] and r['templates_r52']==row['templates_r52']
                for k in ('battle','summary'):
                    assert r['final'][k]==eq['cases'][0]['score_inputs'][k]
            pack_samples(job)
        data['series'][name]=batch
    path=root/'crossover'
    cross=read(path/'summary.json')
    assert digest(path/'run-battle.py')==cross['driver']
    for idx,row in enumerate(cross['rows'],1):
        f=path/'data'/f'run-{idx:03}'/'report.json'
        assert digest(f)==row['report_sha256']
        assert row['arm']==read(f)['crossover_r52']
    pack_samples(cross)
    data['cross']=cross
    for arm,directory in ((J,'alloc51'),(T,'alloc52')):
        rows=read(root/directory/'summary.json')
        data['alloc'][arm]=[{k:x for k,x in r.items() if k not in ('groups','top')} for r in rows]
    data['warm_changes']=allocation_changes(root,1,data['alloc'])
    assert data['warm_changes']==allocation_changes(root,2,data['alloc'])
    for i in range(4):
        for seed in SEEDS:
            data['search'].append(search_pair(root,i,seed))
    return data


def stats(rows):
    med={k:round(statistics.median(r[k] for r in rows),4)
         for k in ('total_ms','host_compute_ms','gc_ms')}
    med['other_ms']=round(statistics.median(r['observed_ms']-r['host_compute_ms'] for r in rows),4)
    med['range_ms']=[round(fn(r['total_ms']for r in rows),4) for fn in (min,max)]
    return med


def verify(d):
    assert d['ref_sha256']==digest(REF)
    prev=read(REF)
    old=prev['eq'][J]
    refs={x['seed']:x for x in old['cases']}
    eq=d['eq']
    lib=eq['helper_sha256']['--experimental-templates-r52']
    assert eq['helper_sha256']=={**old['helper_sha256'],'--experimental-templates-r52':lib}
    template={'sha256':lib,'shadow':False}
    first=prev['series']['compare-joint']['jobs'][0]['rows'][0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    cases=d['cases']
    assert set(cases['cases'])=={'dot','stat','status','immune'}
    assert all(len(group)==19 for group in cases['cases'].values())
    assert set(cases['comparisons'])=={'native','check52',T}
    for name,row in cases['comparisons'].items():
        assert hashlib.sha256(json.dumps(dict(cases=cases['cases'],templates=row['templates'])).encode()).hexdigest()==row['sha256']
    assert cases['comparisons'][T]['templates']==template
    assert cases['comparisons']['native']['templates'] is None
    check=cases['comparisons']['check52']['templates']
    assert check['shadow'] and check['sha256']!=lib
    for q in check['queries'].values():
        assert min(q['hit'],q['miss'],q['excluded'],q['empty'])>0 and q['wrong']==0
    assert len(d['shadow'])==3
    for i,row in enumerate(d['shadow']):
        c=row['templates']
        assert row['token']==token and row['query']==query and c['sha256']==check['sha256'] and c['shadow']
        assert set(c['queries'])==set(cases['cases'])
        for name,total in dict(stat=30836,dot=30836,status=20632,immune=20700).items():
            q=c['queries'][name]
            assert q['wrong']==0 and q['bypass']==(0 if i else 2)
            assert q['checked']==q['hit']+q['miss']==total-q['bypass']
    assert refs[371]['states']==7201
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['templates_r52']==template
        for key in ('stage','frames','casts','coverage','states','stride','accepted_casts_sha256',
                    'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                    'boss_final','fixture_sha256','borrowed_checkpoint','score_inputs'):
            assert case[key]==ref[key],key
        final=case['score_inputs']
        out[str(case['seed'])]=list(score_native_result(final,True,'raid-progress',final['boss']))


    def validate(r,i,borrow,q,templates):
        assert r['worker_mask']==1024 and r['standalone'] and r['warm']==(i>0)
        assert r['updates']==7200 and r['accepted']==52 and r['frames_logged']==13
        assert abs(r['total_ms']-r['gc_ms']-r['observed_ms'])<1e-6
        assert [r[k] for k in TOKEN]==token
        assert r['query_r51']==q and r['borrow']==borrow and r['templates_r52']==templates

    assert set(d['series'])==set(ORDERS)
    pooled={J:[],T:[]}
    for key,order in ORDERS.items():
        batch=d['series'][key]
        assert batch['cpu_index']==10 and batch['seed']==371 and batch['checkpoint']==600 and batch['repeat']==7
        assert batch['fixture_sha256']==refs[371]['fixture_sha256'] and batch['plan_sha256']==refs[371]['plan_sha256']
        assert batch['order']==[j['group'] for j in batch['jobs']]==order
        baseline=J if J in order else 'both'
        result={'cold_ms':[]}
        warm={T:[],baseline:[]}
        for job in batch['jobs']:
            name=job['group']
            libraries=job['libraries']
            assert len(job['rows'])==7 and libraries.get('templates52.dll')==(lib if name==T else None)
            expected=prev['series']['compare-joint']['jobs'][int(name=='both')]['libraries']
            assert {k:v for k,v in libraries.items() if k!='templates52.dll'}==expected
            for i,r in enumerate(samples(job)):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,template if name==T else None)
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
    cross=d['cross']
    order='A'+('ABBABAAB'*6)
    assert cross['dispatcher_always_present'] and cross['order']==order and len(cross['rows'])==len(order)
    turns=samples(cross)
    alternate=turns[0]['templates_r52']
    assert not alternate['shadow'] and alternate['sha256'] not in (lib,check['sha256'])
    for i,r in enumerate(turns):
        validate(r,i,first['borrow'],query,alternate)
        assert r['arm']==order[i]
    warm=turns[1:]
    diag={a:stats([r for r in warm if r['arm']==a]) for a in 'AB'}
    for a in 'AB': assert abs(diag[a]['total_ms']-cross['median'][a])<.000051
    diag['cold_ms']=round(turns[0]['total_ms'],4)
    diag['mean_A_minus_B_ms']=[round(sum(x['total_ms']*(1 if x['arm']=='A' else -1)
                                        for x in warm[i:i+4])/2,4) for i in range(0,48,4)]
    out['diagnostic']=diag
    for arm,rows in d['alloc'].items():
        assert len(rows)==3
        for i,r in enumerate(rows):
            assert r['warm']==(i>0) and r['diagnostic'] and r['cpu']==8 and r['updates']==7200
            assert r['trace']==token[0] and r['query']==query and r['arm']==arm
            assert r['templates']==(template if arm==T else None) and r['reader']==first['borrow']['compiled']
    for i in (1,2):
        a,b=[d['alloc'][k][i] for k in (J,T)]
        delta=[a[k]-b[k] for k in ('total','payload')]
        assert delta==[206008,15656608]
    changes=d['warm_changes']
    assert len(changes)==8 and [sum(x[k] for x in changes) for k in ('count','bytes')]==delta
    for label,size in [('DisplayClass',24),('System.Predicate',128)]:
        items=[x for x in changes if label in x['label']]
        assert sorted(x['count'] for x in items)==[20632,20700,30836,30836]
        assert all(x['bytes']==size*x['count'] for x in items)
    out['saved_count_and_bytes']=delta
    rng=random.Random(5271)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['templates'] is None and b['templates']==template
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
