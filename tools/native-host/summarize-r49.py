"""Recompute interleaved latency, temporary handle counts and recorded state equivalence."""
import argparse
from pathlib import Path
import json
import statistics
import hashlib
from search_objective import score_native_result

HERE=Path(__file__).resolve().parent
EVIDENCE=HERE/'evidence/r49-reader.json'
ORDERS={'frequent':['both','reader49','reader49','both'], 'compare':['reader49','both','both','reader49'],
        'confirm':['both','reader49','reader49','both']}
def read(p):
    return json.loads(p.read_bytes())
def verify(e):
    eq=e['equivalence']
    assert eq['matched'] and not eq['failures']
    assert eq['reference_index_sha256']==hashlib.sha256((HERE/'evidence/r40-equivalence.json').read_bytes()).hexdigest()
    ref=read(HERE/'evidence/r40-equivalence.json')
    native={r['seed']:r for r in ref['comparisons'] if r['group']=='custom'}
    assert len(eq['cases'])==4 and {c['seed']for c in eq['cases']}==set(native)
    lib=eq['helper_sha256']['--experimental-reader-r49']
    prior=read(HERE/'evidence/r46-checkpoints.json')
    history={r['seed']:r for r in prior['equivalence']['cases']}
    for c in eq['cases']:
        r=native[c['seed']]
        assert c['matched'] and c['candidate_affinity_mask']==64
        for field in ('stage','frames','casts','states','coverage','decompressed_sha256','runtime_tables_sha256'):
            assert c[field]==r[field], field
        assert c['plan_sha256']==r['plan_file_sha256']
        borrow=c['borrowed_checkpoint']
        assert borrow['checkpoints']==c['states'] and borrow['deferred']==c['deferred_gc']
        assert borrow['borrowed']==history[c['seed']]['borrowed_checkpoint']['borrowed']
        assert borrow['compiled']['sha256']==lib and 0<borrow['compiled']['reads']<=borrow['borrowed']
        assert c['boss_final']==r['boss_final'] and c['accepted_casts_sha256']==history[c['seed']]['accepted_casts_sha256']
        proof=e['diagnostic'][str(c['seed'])]
        assert c['candidate_raw_sha256']['report.json']==proof['report_sha256']
        assert c['native_raw_sha256']['report.json']==proof['original_sha256']
        assert proof['original']==proof['candidate'] and proof['original']['boss']==r['boss_final']
        final=proof['candidate']
        assert proof['progress']==list(score_native_result(final,True,'raid-progress',final['boss']))
    assert native[371]['states']==7201
    token={b['checkpoint']:tuple(b['jobs'][0]['rows'][0][k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
           for b in prior['series'].values()}
    results={}
    for label,order in ORDERS.items():
        batch=e['series'][label];groups={}
        assert batch['order']==order==[j['group'] for j in batch['jobs']]
        assert batch['cpu_index']==10 and batch['seed']==371 and batch['checkpoint']==(30 if label=='frequent' else 600)
        assert batch['plan_sha256']==native[371]['plan_file_sha256']
        assert batch['fixture_sha256']==native[371]['fixture_sha256']
        assert batch['repeat']==(4 if label=='frequent' else 6)
        for job in batch['jobs']:
            name=job['group']
            if name!='host':
                assert job['libraries']['passive2.dll']==eq['helper_sha256']['--experimental-passive-scan']
            assert len(job['rows'])==batch['repeat']
            for i,x in enumerate(job['rows']):
                assert x['warm']==(i>0) and x['updates']==7200 and x['accepted']==52
                assert x['standalone'] and x['worker_mask']==1024 and x['frames_logged']==(241 if label=='frequent' else 13)
                assert abs(x['observed_ms']+x['gc_ms']-x['total_ms'])<1e-6
                signature=tuple(x[k] for k in ['checkpoints_sha256','inputs_sha256','casts_sha256'])
                assert token.setdefault(batch['checkpoint'],signature)==signature
                if name=='reader49':
                    assert x['borrow']['checkpoints']==x['frames_logged'] and x['borrow']['deferred']
                    assert x['borrow']['compiled']['sha256']==job['libraries']['checkpoint49.dll']==lib
                    assert x['borrow']['compiled']['reads']==x['borrow']['borrowed']>0
                else:
                    assert x['borrow'] is None
                if i:groups.setdefault(name,[]).append(x)
        out={}
        for name,rows in groups.items():
            out[name]={'n':len(rows),'released':statistics.median(x['released_roots'] for x in rows),
                       'borrowed':statistics.median((x['borrow'] or {}).get('borrowed',0) for x in rows)}
            for key in ['total_ms','host_compute_ms','gc_ms']:
                out[name][key]=round(statistics.median(r[key]for r in rows),4)
            out[name]['other_ms']=round(statistics.median(r['observed_ms']-r['host_compute_ms'] for r in rows),4)
            assert abs(batch['warm_ms'][name]['median']-out[name]['total_ms'])<=.000051
        if 'reader49' in groups:
            assert out['both']['released']==out['reader49']['released']+out['reader49']['borrowed']
            out['reduction_pct']=round(100*(1-out['reader49']['total_ms']/out['both']['total_ms']),3)
        for name,rows in groups.items():
            out[name]['cold_ms']=[round(job['rows'][0]['total_ms'],4) for job in batch['jobs'] if job['group']==name]
            out[name]['non_compute_ms']=round(statistics.median(r['total_ms']-r['host_compute_ms'] for r in rows),4)
            out[name]['warm_range_ms']=[round(f(r['total_ms'] for r in rows),4) for f in (min,max)]
        results[label]=out
    return results

if __name__=='__main__':
    if not __debug__:
        raise RuntimeError('Verification requires assertions')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--native-root',type=Path,help='Original r40-eq directory')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.results:
        root=args.results
        data=dict(series={k:read(root/k/'series.json')for k in ORDERS},equivalence=read(root/'eq/evidence.json'))
        data['diagnostic']={}
        for c in data['equivalence']['cases']:
            key=str(c['seed'])
            report=root/'eq'/key/'custom'/'report.json'
            baseline=args.native_root or root.parent/'r40-eq'
            original=baseline/('full-02' if key=='371' else 'baseline-01')/key/'native'/'report.json'
            def extract(path):
                r=read(path)
                assert r['completed'] and r['accepted_steps']==r['planned_steps']==c['casts']
                return {k:r['final'][k] for k in ('summary','battle','boss')}
            final=extract(report)
            data['diagnostic'][key]=dict(report_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
                                         original_sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
                                         original=extract(original),candidate=final,
                                         progress=list(score_native_result(final,True,'raid-progress',final['boss'])),
                                         timings_ms=read(report)['timings_ms'])
        data['computed']=verify(data)
        if args.write:
            args.write.write_bytes((json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n').encode())
    else:
        data=read(EVIDENCE)
        assert verify(data)==data['computed']
    print(json.dumps(data['computed'],indent=1))
