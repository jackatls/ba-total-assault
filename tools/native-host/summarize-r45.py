"""Recompute interleaved latency, CPU sample attribution and recorded state equivalence."""
import argparse
from pathlib import Path
import json
import statistics
import hashlib

HERE=Path(__file__).resolve().parent
EVIDENCE=HERE/'evidence/r45-dirty.json'
ORDERS={'baseline':['both','host','host','both'], 'compare':['dirty45','both','both','dirty45'],
        'confirm':['both','dirty45','dirty45','both']}
def read(p):
    return json.loads(p.read_bytes())
def verify(e):
    eq=e['equivalence']
    assert eq['matched'] and not eq['failures']
    assert eq['reference_index_sha256']==hashlib.sha256((HERE/'evidence/r40-equivalence.json').read_bytes()).hexdigest()
    ref=read(HERE/'evidence/r40-equivalence.json')
    native={r['seed']:r for r in ref['comparisons'] if r['group']=='custom'}
    assert len(eq['cases'])==4 and {c['seed']for c in eq['cases']}==set(native)
    for c in eq['cases']:
        r=native[c['seed']]
        assert c['matched'] and c['candidate_affinity_mask']==64
        for field in ('stage','frames','casts','states','coverage','decompressed_sha256','runtime_tables_sha256'):
            assert c[field]==r[field], field
        assert c['plan_sha256']==r['plan_file_sha256']
        mark=c['dirty_r45']
        assert mark['batches']>0 and mark['deferred']==c['deferred_gc']
        assert mark['sha256']==eq['helper_sha256']['--experimental-dirty-r45']
    assert native[371]['states']==7201
    token=None
    results={}
    for label,order in ORDERS.items():
        batch=e['series'][label];groups={}
        assert batch['order']==order==[j['group'] for j in batch['jobs']]
        assert batch['cpu_index']==10 and batch['seed']==371 and batch['checkpoint']==600
        assert batch['plan_sha256']==native[371]['plan_file_sha256']
        assert batch['fixture_sha256']==native[371]['fixture_sha256']
        assert batch['repeat']==(4 if label=='baseline' else 6)
        for job in batch['jobs']:
            name=job['group']
            if name=='dirty45':
                assert job['libraries']['dirty45.dll']==eq['helper_sha256']['--experimental-dirty-r45']
            if name!='host':
                assert job['libraries']['passive2.dll']==eq['helper_sha256']['--experimental-passive-scan']
            assert len(job['rows'])==batch['repeat']
            for i,x in enumerate(job['rows']):
                assert x['warm']==(i>0) and x['updates']==7200 and x['accepted']==52
                assert x['standalone'] and x['worker_mask']==1024 and x['frames_logged']==13
                assert abs(x['observed_ms']+x['gc_ms']-x['total_ms'])<1e-6
                signature=tuple(x[k] for k in ['checkpoints_sha256','inputs_sha256','casts_sha256'])
                if token is None:token=signature
                assert token==signature
                if i:groups.setdefault(name,[]).append(x)
        out={}
        for name,rows in groups.items():
            out[name]={'n':len(rows)}
            for key in ['total_ms','host_compute_ms','gc_ms']:
                out[name][key]=round(statistics.median(r[key]for r in rows),4)
            out[name]['other_ms']=round(statistics.median(r['observed_ms']-r['host_compute_ms'] for r in rows),4)
            assert abs(batch['warm_ms'][name]['median']-out[name]['total_ms'])<=.000051
        if 'dirty45' in groups:
            out['reduction_pct']=round(100*(1-out['dirty45']['total_ms']/out['both']['total_ms']),3)
        results[label]=out
    phase=e['diagnostic']
    assert phase['diagnostic'] and phase['cpu']==8
    assert len(phase['per_run'])==7
    for i,r in enumerate(phase['per_run']):
        assert r['warm']==(i>0) and r['state']==token[0]
    for area in ('host','native'):
        assert sum(r[area] for r in phase['per_run'] if r['warm'])==phase[area]['count']
    hit,=[n for lib,pc,n in phase['native']['functions'] if lib=='GameAssembly.dll' and pc=='0x46e0c0']
    assert 0<hit<=phase['native']['count']
    results['dirty_pc_sample_pct']=round(100*hit/phase['native']['count'],3)
    return results

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.results:
        root=args.results
        data=dict(series={k:read(root/k/'series.json')for k in ORDERS},equivalence=read(root/'eq/evidence.json'),
                  diagnostic=read(root/'sample/summary.json'))
        data['computed']=verify(data)
        if args.write:
            args.write.write_bytes((json.dumps(data,ensure_ascii=False,allow_nan=False,indent=1)+'\n').encode())
    else:
        data=read(EVIDENCE)
        assert verify(data)==data['computed']
    print(json.dumps(data['computed'],indent=1))
