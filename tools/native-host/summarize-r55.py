"""Verify scoped page marks, diagnostic profiles, replay, CPU-10 timing and searches."""
import argparse
from collections import Counter
import gzip

from native_marks_r55 import SITES, check_report
import runpy
import hashlib
import json
from pathlib import Path
import random
import statistics

from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
REF=HERE/'evidence/r54-steps.json'
INDEX=HERE/'evidence/r40-equivalence.json'
EVIDENCE=HERE/'evidence/r55-marks.json'
T="marks55"
J="steps54"
ORDERS={"compare":[T,"both","both",T],"confirm":["both",T,T,"both"],
        "isolate":[J,T,T,J],"reverse":[T,J,J,T]}
SEEDS=(1709,20261215,82703)
TOKEN=('checkpoints_sha256','inputs_sha256','casts_sha256')


R53=runpy.run_path(str(HERE/'summarize-r53.py'))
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
    for arm in ('native','marks'):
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
                            steps=report['steps_r54'],marks=report.get('marks_r55')))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def diagnostic(run,marked,counts=False):
    path=run/'report.json'
    r=read(path)
    assert r['completed'] and r['worker_affinity_mask']==256
    assert r['updates']==7200 and r['accepted_steps']==52
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    if counts:
        assert r['timing_is_diagnostic'] and r['marks_r55']['diagnostic']
    elif marked:
        check_report(r['marks_r55'],True)
    else:
        assert r.get('marks_r55') is None
    with gzip.open(run/'checkpoints.jsonl.gz','rb') as stream:
        state=hashlib.file_digest(stream,'sha256').hexdigest()
    return dict(report=digest(path),token=[state,digest(run/'inputs.jsonl'),signature(r['casts'])],
                query=r['query_r51'],steps=r['steps_r54'],marks=r.get('marks_r55'))


def probe_hash(path):
    image=path.read_bytes()
    def get(at,size=4):
        return int.from_bytes(image[at:at+size],'little')
    nt=get(0x3c)
    assert image[nt:nt+4]==b'PE\0\0'
    start=nt+24+get(nt+20,2)
    for i in range(get(nt+6,2)):
        offset=start+40*i
        if image[offset:offset+8].rstrip(b'\0')==b'.text':
            begin,size=get(offset+20),get(offset+16)
            assert size>0 and begin+size<=len(image)
            return hashlib.sha256(image[begin:begin+size]).hexdigest()
    raise ValueError('Missing PE code section')


def profiles(root):
    callers=read(R53['REF50'])['callers']
    result={}
    for name,suffix in ((J,''),(T,'55')):
        cpu,alloc=root/('cpu'+suffix),root/('alloc'+suffix)
        meta=read(cpu/'summary.json')
        assert meta['arm']==name and meta['cpu']==8 and meta['diagnostic']
        assert meta['probe_sha256']==digest(cpu/'sample.dll')
        rows=[]
        for i,ref in enumerate(meta['per_run'],1):
            run=cpu/'diag'/f'run-{i:03}'
            paths=run/'cpu-paths.json'
            assert digest(paths)==ref['paths_sha256']
            row=diagnostic(run,name==T)
            assert row['token']==[ref[k] for k in ('state','input_sha256','casts_sha256')]
            bins,shared=Counter(),Counter()
            for module,pc,stack,n in read(paths):
                bins[R53['classify'](stack,callers,module,pc)]+=n
                if set(stack)&{'0x465f10','0x471490'}:
                    shared['small_object_allocators']+=n
                    if module=='ntdll.dll': shared['system_in_allocators']+=n
                if module=='GameAssembly.dll' and pc in ('0x46e080','0x46e0c0'):
                    shared['mark_region']+=n
                if '0x4dfd8c0' in stack: shared['list_advance']+=n
            assert sum(bins.values())==ref['native']
            rows.append(dict(**row,bins=bins,shared=shared,paths=digest(paths),native=ref['native'],warm=ref['warm']))
        items=[]
        for i,ref in enumerate(read(alloc/'summary.json'),1):
            run=alloc/'diag'/f'run-{i:03}'
            row=diagnostic(run,name==T)
            f=run/'allocation.json'
            assert digest(f)==ref['sha256'] and ref['trace']==row['token'][0]
            classes=read(f)
            assert ref['classes']==len(classes) and ref['arm']==name
            assert ref['total']==sum(t['count'] for t in classes)
            assert ref['payload']==sum(t['bytes'] for t in classes)
            items.append(dict(**row,counts={k:ref[k] for k in ('classes','total','payload','sha256','warm')}))
        result[name]=dict(probe=meta['probe_sha256'],cpu=rows,alloc=items,
                          probe_text=probe_hash(cpu/'sample.dll'),alloc_text=probe_hash(alloc/'alloc.dll'))
    return result


def check_profiles(d,out,token,step,query):
    def check(row):
        assert row['token']==token and row['steps']==step and row['query']==query
    tests=d['tests']
    assert len(tests)==4
    for i,row in enumerate(tests):
        assert row['site']==hex(SITES[i//2][3]) and row['count']==bool(i%2)
        assert row['calls']==24060 and row['other_threads']==1024
        assert row['skipped']==(8021 if row['count'] else 0)
    assert len(d['counts'])==3
    out['repeated']=[]
    for row in d['counts']:
        check(row)
        info=row['marks']
        assert info['diagnostic'] and info['deferred'] and info['batches']==148
        assert info['sites']==[hex(site[3]) for site in SITES]
        assert len(info['duplicates'])==2 and all(n>0 for n in info['duplicates'])
        out['repeated'].append(info['duplicates'])
    out['profile']={}
    for arm in (J,T):
        p=d['profiles'][arm]
        assert len(p['cpu'])==15 and len(p['alloc'])==3
        bins,shared=Counter(),Counter()
        for group in ('cpu','alloc'):
            for i,row in enumerate(p[group]):
                check(row)
                if arm==T: assert check_report(row['marks'],True)['batches']==148
                else: assert row['marks'] is None
                if group=='cpu':
                    assert row['warm']==bool(i) and sum(row['bins'].values())==row['native']>0
                    if i:
                        bins.update(row['bins'])
                        shared.update(row['shared'])
                else:
                    assert row['counts']['warm']==bool(i)
                    assert row['counts']==d['profiles'][J]['alloc'][i]['counts']
        phases,counts=R53['totals'](bins)
        assert 0<shared['system_in_allocators']<=shared['small_object_allocators']<=counts['samples']
        out['profile'][arm]=dict(phases=phases,shared=shared,**{k:counts[k] for k in
            ('samples','target','memory','allocation_parent','dirty_bucket','target_memory',
             'all_coroutine','passive_update','expression_or_function','extra.tree','extra.spawn')})
    for key in ('probe_text','alloc_text'):
        assert d['profiles'][J][key]==d['profiles'][T][key]


def gather(root):
    data=dict(ref_sha256=digest(REF),profiles=profiles(root),tests=read(root/'tests.json'),
              counts=[diagnostic(root/'count'/f'run-{i:03}',True,True) for i in (1,2,3)],
              series={},search=[])
    path=root/'eq'
    eq=read(path/'evidence.json')
    for case in eq['cases']:
        file=path/str(case['seed'])/'custom'/'report.json'
        assert digest(file)==case['candidate_raw_sha256']['report.json']
        r=read(file)
        assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
        assert r['marks_r55']==case['marks_r55']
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
                assert r['marks_r55']==row['marks_r55']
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
    assert eq['helper_sha256']==old['helper_sha256']
    step={'sha256':lib,'diagnostic':False}
    first=samples(prev['series']['compare']['jobs'][0])[0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    check_profiles(d,out,token,step,query)
    assert refs[371]['states']==7201
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['steps_r54']==step
        info=check_report(case['marks_r55'],ref['borrowed_checkpoint']['deferred'])
        if case['seed']==371: assert info['batches']==7200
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
            assert libraries==expected
            values=samples(job)
            result['process_warm_medians'].append(round(statistics.median(r['total_ms'] for r in values[1:]),4))
            for i,r in enumerate(values):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,step if name!='both' else None)
                if name==T:
                    assert check_report(r['marks_r55'],True)['batches']==148
                    if i: all_warm.append(r)
                else: assert r['marks_r55'] is None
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
    out['all_warm']=stats(all_warm)
    out['n']=len(all_warm)
    rng=random.Random(5513)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
        assert a['marks'] is None and check_report(b['marks'],True)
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
