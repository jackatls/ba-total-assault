"""Audit offline small-block reservations and recompute all full-run medians."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import runpy
import statistics

from native_marks_r55 import check_report
from native_reserve_r57 import check_counts
from search_algorithm import random_program
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
R56=runpy.run_path(str(HERE/'summarize-r56.py'))
R55=R56['R55']
read,digest,signature,pack_samples,samples,stats=(R55[k] for k in
    ('read','digest','signature','pack_samples','samples','stats'))
REF=R55['EVIDENCE']
CENSUS=R56['EVIDENCE']
INDEX=R55['INDEX']
EVIDENCE=HERE/'evidence/r57-reserve.json'
T,J='reserve57','marks55'
ORDERS={'compare':[T,'both','both',T],'confirm':['both',T,T,'both'],
        'isolate':[J,T,T,J],'reverse':[T,J,J,T]}
ORDERS.update({name+'2':ORDERS[name] for name in ('isolate','reverse')})
SEEDS=R55['SEEDS']
TOKEN=R55['TOKEN']


def probes(root):
    groups={}
    trace=digest(root/'trace57.dll')
    timed=digest(root/'reserve57.dll')
    assert trace!=timed
    meta=read(root/'cpu/summary.json')
    assert meta['probe_sha256']==digest(root/'cpu/sample.dll') and meta['arm']==T
    assert meta['cpu']==8 and meta['diagnostic'] and len(meta['per_run'])==15
    for folder,n in (('count',3),('census',3),('cpu',15)):
        rows=[]
        base=root/folder
        if folder!='count': base=base/'diag'
        for i in range(n):
            run=base/f'run-{i+1:03}'
            row=R55['diagnostic'](run,True)
            r=read(run/'report.json')
            assert r['reused_data']==bool(i)
            row['reserve']=r['reserve_r57']
            if folder!='cpu': assert r['timing_is_diagnostic']
            if folder=='census':
                table=read(run/'frames56.json')
                raw=gzip.decompress((run/'events56.bin.gz').read_bytes())
                c=R56['analyze'](raw,table,read(run/'allocation.json'))
                row.update(classes=digest(run/'allocation.json'),sequence=c['sequence'],
                           frames=table['frames'],count=c['events']['total'],payload=c['bytes']['total'])
            if folder=='cpu':
                path=run/'cpu-paths.json'
                assert digest(path)==meta['per_run'][i]['paths_sha256']
                hits=Counter()
                for module,pc,stack,freq in read(path):
                    hits['samples']+=freq
                    native=bool(set(stack)&{'0x465f10','0x471490'})
                    reserved=module=='reserve57.dll'
                    if native: hits['native_small']+=freq
                    if reserved:
                        hits['reservation_module']+=freq
                        hits['helper_'+pc]+=freq
                    if native or reserved: hits['union']+=freq
                    if native and module=='ntdll.dll': hits['system_in_allocators']+=freq
                    if module=='ntdll.dll': hits['system']+=freq
                assert hits['samples']==meta['per_run'][i]['native']
                row.update(paths=digest(path),hits=hits)
            rows.append(row)
        groups[folder]=rows
    groups.update(trace=trace,timed=timed,edges=read(root/'edges.json'))
    return groups


def check_probes(p,token,step,query,lib):
    assert p['edges']==dict(objects=6000,refills=480,returned=1152,billed=616000,slow=22,windows=110)
    assert p['timed']==lib and p['trace']!=lib
    reference=read(CENSUS)
    cpu=Counter()
    warm=[]
    for name,n in (('count',3),('census',3),('cpu',15)):
        assert len(p[name])==n
        for i,row in enumerate(p[name]):
            assert row['token']==token and row['query']==query and row['steps']==step
            assert check_report(row['marks'],True)['batches']==148
            if name=='count':
                c=row['reserve']
                assert c['sha256']==p['trace'] and c['diagnostic'] and c['windows']==148
                counts=c['counts']
                check_counts(counts,148)
                assert min(counts[k] for k in ('typed','atomic','excluded','empty','returned','refills'))>0
                assert not counts['notifications']
                if i: warm.append(counts)
                continue
            assert row['reserve']==dict(sha256=lib,windows=148,diagnostic=False)
            if name=='census':
                ref=reference['runs'][J]['rows'][i]
                assert row['frames']==7200 and row['classes']==ref['class_sha256']
                assert row['sequence']==ref['sequence']
                seq=reference['sequences'][ref['sequence']]
                assert row['count']==seq['events']['total'] and row['payload']==seq['bytes']['total']
            elif i:
                cpu.update(row['hits'])
    assert sum(n for k,n in cpu.items() if k.startswith('helper_'))==cpu['reservation_module']
    assert 0<cpu['reservation_module']<=cpu['union']<=cpu['samples']
    return dict(cpu=dict(cpu),fast=[x['typed']+x['atomic'] for x in warm],
                fallbacks=[x['excluded']+x['empty'] for x in warm])


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','reserve'):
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
                            steps=report['steps_r54'],marks=report.get('marks_r55'),
                            reserve=report.get('reserve_r57')))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                valid=program['valid'],rejections=program['rejections'],unmatched=program['unmatchedNativeSkillUses'],
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def gather(root):
    data=dict(ref_sha256=digest(REF),census_sha256=digest(CENSUS),probes=probes(root),series={},search=[])
    data['pairs']=read(root/'pair/pairs.json')
    path=root/'eq'
    eq=read(path/'evidence.json')
    for case in eq['cases']:
        file=path/str(case['seed'])/'custom'/'report.json'
        assert digest(file)==case['candidate_raw_sha256']['report.json']
        r=read(file)
        assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
        assert r['marks_r55']==case['marks_r55'] and r['reserve_r57']==case['reserve_r57']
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
                assert r['marks_r55']==row['marks_r55'] and r['reserve_r57']==row['reserve_r57']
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
    assert d['ref_sha256']==digest(REF) and d['census_sha256']==digest(CENSUS)
    prev=read(REF)
    old=prev['eq']
    refs={x['seed']:x for x in old['cases']}
    eq=d['eq']
    lib=eq['helper_sha256']['--experimental-steps-r54']
    reserve=eq['helper_sha256']['--experimental-reserve-r57']
    assert eq['helper_sha256']=={**old['helper_sha256'],'--experimental-reserve-r57':reserve}
    def window(n):
        return dict(sha256=reserve,windows=n,diagnostic=False)
    step={'sha256':lib,'diagnostic':False}
    first=samples(prev['series']['compare']['jobs'][0])[0]
    query=first['query_r51']
    reader=first['borrow']['compiled']['sha256']
    token=[first[k] for k in TOKEN]
    out={}
    out['probes']=check_probes(d['probes'],token,step,query,reserve)
    assert refs[371]['states']==7201
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    assert not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
    for case in eq['cases']:
        ref=refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
        assert case['steps_r54']==step
        info=check_report(case['marks_r55'],ref['borrowed_checkpoint']['deferred'])
        assert info==ref['marks_r55'] and case['reserve_r57']==window(info['batches'])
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

    pairs=[]
    pair_warm={'A':[],'B':[]}
    for job,order in zip(d['pairs'],('A'+'ABBA'*4,'B'+'BAAB'*4),strict=True):
        assert job['order']==order
        arm_rows={'A':[],'B':[]}
        for i,(r,arm) in enumerate(zip(samples(job),order,strict=True)):
            validate(r,i,first['borrow'],query,step)
            assert r['arm']==arm and check_report(r['marks_r55'],True)['batches']==148
            assert r['reserve_r57']==(window(148) if arm=='B' else None)
            if i:
                arm_rows[arm].append(r)
                pair_warm[arm].append(r)
            else:
                cold=r['total_ms']
        pairs.append(dict(order=order,cold=round(cold,4),**{k:stats(v) for k,v in arm_rows.items()}))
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
            if name==T: expected={**expected,'reserve57.dll':reserve}
            assert libraries==expected
            values=samples(job)
            result['process_warm_medians'].append(round(statistics.median(r['total_ms'] for r in values[1:]),4))
            for i,r in enumerate(values):
                validate(r,i,first['borrow'] if name!='both' else None,
                         query if name!='both' else None,step if name!='both' else None)
                if name!='both': assert check_report(r['marks_r55'],True)['batches']==148
                else: assert r['marks_r55'] is None
                if name==T:
                    assert r['reserve_r57']==window(148)
                    if i: all_warm.append(r)
                else: assert r['reserve_r57'] is None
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
    rng=random.Random(5716)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
        assert a['marks'] is None and check_report(b['marks'],True)
        assert a['reserve'] is None and b['reserve']==window(b['marks']['batches'])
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
