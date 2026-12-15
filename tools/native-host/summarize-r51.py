"""Audit the two query variants, managed-container checks, native replay and search."""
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
REF=HERE/'evidence/r49-reader.json'
INDEX=HERE/'evidence/r40-equivalence.json'
EVIDENCE=HERE/'evidence/r51-queries.json'
ARMS={'query51':'','joint51':'-joint'}
SEEDS=(1709,20261215)
TOKEN=('checkpoints_sha256','inputs_sha256','casts_sha256')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def signature(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def search_pair(root,index,seed):
    reports=[]
    for arm in ('native','joint'):
        directory=root/('search-'+arm)/f'candidate-{index:06}-seed-{seed}'
        report=read(directory/'report.json')
        req=read(directory/'request.json')
        assert req['seed']==seed and req['id']==index and req['checkpoint']==600
        assert req['objective']=='raid-progress' and req['update_profile']==('native' if arm=='native' else 'joint51')
        assert report['completed'] and report['worker_affinity_mask']==1024
        assert not report['original_exe_loaded'] and not report['unity_player_loaded']
        if arm=='native': assert report['update_optimization'] is None and not report['borrowed_checkpoint']
        assert report['search_program']['valid'] and report['updates']==report['final']['battle']['CurrentFrame']
        assert len(report['casts'])==report['accepted_steps']
        program=report['search_program']
        score=score_native_result(report['final'],True,'raid-progress',program['nativeRaidMetrics'])
        assert score[0]==read(directory/'result.json')['fitness']
        checks=dict(events=digest(directory/'program-events.jsonl'),states=digest(directory/'checkpoints.jsonl'),
                    casts=signature(report['casts']),inputs=signature(report['inputs']),program=signature(program),
                    final=signature(report['final']))
        reports.append(dict(checks=checks,report=digest(directory/'report.json'),query=report['query_r51']))
    assert reports[0]['checks']==reports[1]['checks']
    return dict(id=index,seed=seed,frames=report['updates'],casts=len(report['casts']),
                genome=program['genome'],axis=program['expandedAxis'],score=list(score),
                final={k:report['final'][k] for k in ('battle','summary')},boss=program['nativeRaidMetrics'],
                reader=report['borrowed_checkpoint']['compiled']['sha256'],reports=reports)


def gather(root):
    data=dict(ref_sha256=digest(REF),cases=read(root/'cases.json'),shadow=[],series={},eq={},search=[])
    for j in range(3):
        folder=root/'shadow'/f'run-{j+1:03}'
        r=read(folder/'report.json')
        assert r['completed'] and r['timing_is_diagnostic'] and r['updates']==7200
        assert r['worker_affinity_mask']==256 and r['accepted_steps']==52
        with gzip.open(folder/'checkpoints.jsonl.gz','rb') as stream:
            h=hashlib.file_digest(stream,'sha256').hexdigest()
        data['shadow'].append(dict(query=r['query_r51'],report=digest(folder/'report.json'),
                                   token=[h,digest(folder/'inputs.jsonl'),signature(r['casts'])]))
    for arm,suffix in ARMS.items():
        path=root/('eq'+suffix)
        eq=read(path/'evidence.json')
        for case in eq['cases']:
            file=path/str(case['seed'])/'custom'/'report.json'
            assert digest(file)==case['candidate_raw_sha256']['report.json']
            r=read(file)
            assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
            case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
        data['eq'][arm]=eq
        for name in ('compare','confirm'):
            folder=root/(name+suffix)
            batch=read(folder/'series.json')
            for idx,job in enumerate(batch['jobs'],1):
                for j,row in enumerate(job['rows'],1):
                    f=folder/f"{idx:02}-{job['group']}"/f'run-{j:03}'/'report.json'
                    assert digest(f)==row['report_sha256']
                    assert read(f)['query_r51']==row['query_r51']
            data['series'][name+suffix]=batch
    for i in range(4):
        for seed in SEEDS:
            data['search'].append(search_pair(root,i,seed))
    return data


def verify(d):
    assert d['ref_sha256']==digest(REF)
    prev=read(REF)
    old=prev['equivalence']
    refs={x['seed']:x for x in old['cases']}
    lib=d['eq']['query51']['helper_sha256']['--experimental-status-query']
    reader=old['helper_sha256']['--experimental-reader-r49']
    query={'sha256':lib,'shadow':False}
    first=prev['series']['compare']['jobs'][0]['rows'][0]
    token=[first[k] for k in TOKEN]
    out={}
    cases=d['cases']
    native=cases['native']
    assert len(native['statuses'])==208 and set(native['statuses'])=={True,False}
    assert len(native['sides'])==1700 and set(native['sides'])=={6,8,14,16}
    for name,case in cases['comparisons'].items():
        raw=json.dumps(dict(native,query=case['query'])).encode()
        assert hashlib.sha256(raw).hexdigest()==case['sha256']
    assert cases['comparisons']['query51']['query']==query
    q=cases['comparisons']['check51']['query']
    assert q['shadow'] and not q['list_wrong'] and not q['side_wrong']
    assert 0<q['list_found']<q['list_checks'] and 0<q['side_found']<q['side_checks']
    assert len(d['shadow'])==3
    for row in d['shadow']:
        c=row['query']
        assert row['token']==token and c['sha256']==q['sha256'] and c['shadow']
        assert not c['list_wrong'] and not c['side_wrong']
        assert c['list_checks']+c['list_fallback']==304544 and c['list_checks']>0
        assert c['side_checks']+c['side_fallback']==154563 and c['side_checks']>0
    assert refs[371]['states']==7201
    for arm,suffix in ARMS.items():
        eq=d['eq'][arm]
        assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
        assert eq['helper_sha256']['--experimental-status-query']==lib
        assert len(eq['cases'])==4 and {x['seed'] for x in eq['cases']}==set(refs)
        for case in eq['cases']:
            ref=refs[case['seed']]
            assert case['matched'] and case['candidate_affinity_mask']==64 and case['query_r51']==query
            for key in ('stage','frames','casts','coverage','states','stride','accepted_casts_sha256',
                        'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                        'boss_final','fixture_sha256'):
                assert case[key]==ref[key],key
            assert case.get('borrowed_checkpoint')==(ref['borrowed_checkpoint'] if suffix else None)
            final=case['score_inputs']
            proof=prev['diagnostic'][str(case['seed'])]
            assert final==proof['original']
            assert list(score_native_result(final,True,'raid-progress',final['boss']))==proof['progress']
        for order in ('compare','confirm'):
            key=order+suffix
            b=d['series'][key]
            assert b['cpu_index']==10 and b['seed']==371 and b['checkpoint']==600 and b['repeat']==7
            assert b['fixture_sha256']==refs[371]['fixture_sha256'] and b['plan_sha256']==refs[371]['plan_sha256']
            assert b['order']==[j['group']for j in b['jobs']]==(
                [arm,'both','both',arm] if order=='compare' else ['both',arm,arm,'both'])
            rows={arm:[],'both':[]}
            result={'cold_ms':[]}
            for job in b['jobs']:
                name=job['group']
                assert job['libraries']['passive2.dll']==old['helper_sha256']['--experimental-passive-scan']
                assert len(job['rows'])==7
                if name==arm:
                    assert job['libraries']['query51.dll']==lib
                    if suffix: assert job['libraries']['checkpoint49.dll']==reader
                else:
                    assert job['libraries']['ba-status-query.dll']==old['helper_sha256']['--experimental-status-query']
                for i,r in enumerate(job['rows']):
                    assert r['worker_mask']==1024 and r['standalone'] and r['warm']==(i>0)
                    assert r['updates']==7200 and r['accepted']==52 and r['frames_logged']==13
                    assert abs(r['total_ms']-r['gc_ms']-r['observed_ms'])<1e-6
                    assert [r[k] for k in TOKEN]==token
                    assert r['query_r51']==(query if name==arm else None)
                    assert r['borrow']==(first['borrow'] if name=='joint51' else None)
                    if i: rows[name].append(r)
                    else: result['cold_ms'].append(round(r['total_ms'],4))
            for name,values in rows.items():
                assert len(values)==12
                med={k:round(statistics.median(r[k]for r in values),4)
                     for k in ('total_ms','host_compute_ms','gc_ms')}
                med['other_ms']=round(statistics.median(r['observed_ms']-r['host_compute_ms']for r in values),4)
                med['range_ms']=[round(fn(r['total_ms']for r in values),4) for fn in (min,max)]
                assert abs(med['total_ms']-b['warm_ms'][name]['median'])<.000051
                result[name]=med
            result['reduction_pct']=round(100*(1-result[arm]['total_ms']/result['both']['total_ms']),3)
            out[key]=result
    rng=random.Random(20261215)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==8
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    for row in d['search']:
        a,b=row['reports']
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert row['casts']==len(row['axis']['slots']) and row['score']==list(
            score_native_result(row['final'],True,'raid-progress',row['boss']))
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
