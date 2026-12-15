"""Verify the standalone combined R48 arm and attribute diagnostic allocations."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
REF=HERE/'evidence/r40-equivalence.json'
PREV=HERE/'evidence/r47-hash.json'
ORDERS={'compare':['combined48','both','both','combined48'],
        'confirm':['both','combined48','combined48','both']}
FIELDS=('checkpoints_sha256','inputs_sha256','casts_sha256')
PHASES={'entity':('0x1403010',),'passive':('0x1579980','0x156f7e0','0x12f4430'),
        'effects':('0x13feec0','0x1431530'),'coroutine':('0x15eb930','0x15ec420'),
        'character':('0x14012c0',),'summary':('0x14016e0','0x1595800','0x1594a60')}
PATHS={'aura':'0x1334a70','projectile':'0x137bcd0','find_targets':'0x131dee0',
       'passive_update':'0x12db220','expression':'0x122a7f0','function':'0x12362d0',
       'content_hash':'0x11bdd10','battle':'0x1400270'}


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def gather(root):
    source=root/'paths'
    runs=read(source/'summary.json')
    for i,row in enumerate(runs):
        folder=source/'diag'/f'run-{i+1:03}'
        assert row['sha256']==digest(folder/'allocation.json')
        labels={r['tag']:r['label']for r in read(folder/'allocation.json')}
        samples=read(folder/'allocation-paths.json')
        phases=Counter()
        patterns=Counter()
        types={p:Counter()for p in PATHS}
        for tag,stack in samples:
            # Choose the outermost named group for an exclusive partition.
            phase=next((k for addr in reversed(stack) for k,addrs in PHASES.items() if addr in addrs),'other')
            phases[phase]+=1
            for key,addr in PATHS.items():
                if addr in stack:
                    patterns[key]+=1
                    types[key][labels[tag]]+=1
        row.update(samples=len(samples),sample_hash=digest(folder/'allocation-paths.json'),
                   phases=dict(phases),inclusive=dict(patterns),seed=0x48711604+i,
                   expression_types=types['expression'].most_common(8))
        del row['groups'],row['top']
    return dict(equivalence=read(root/'eq/evidence.json'),allocations=runs,
                series={k:read(root/k/'series.json')for k in ORDERS})


def verify(data):
    eq=data['equivalence']
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(REF)
    refs={x['seed']:x for x in read(REF)['comparisons'] if x['group']=='custom'}
    assert len(eq['cases'])==4 and set(refs)=={x['seed']for x in eq['cases']}
    lib=eq['helper_sha256']['--experimental-hash-r47']
    prev=read(PREV)
    assert lib==prev['equivalence']['helper_sha256']['--experimental-hash-r47']
    def validate(row,n):
        h=row['hash_r47']
        assert h['sha256']==lib and not h['mismatches'] and not h['shadow'] and not h['checked']
        assert h['text_hits']+h['bytes_hits']>0
        b=row.get('borrowed_checkpoint')or row['borrow']
        assert b['checkpoints']==n and b['borrowed']>0
    for c in eq['cases']:
        r=refs[c['seed']]
        assert c['matched'] and c['candidate_affinity_mask']==64
        for field in ('stage','frames','casts','states','coverage','decompressed_sha256','runtime_tables_sha256'):
            assert r[field]==c[field]
        assert c['plan_sha256']==r['plan_file_sha256']
        validate(c,c['states'])
    token=tuple(prev['shadow'][0][k]for k in FIELDS)
    result={}
    for name,order in ORDERS.items():
        b=data['series'][name]
        assert b['order']==order==[j['group']for j in b['jobs']]
        assert b['seed']==371 and b['cpu_index']==10 and b['checkpoint']==600
        assert b['plan_sha256']==refs[371]['plan_file_sha256'] and b['fixture_sha256']==refs[371]['fixture_sha256']
        groups={arm:[]for arm in order}
        for job in b['jobs']:
            arm=job['group']
            assert len(job['rows'])==b['repeat']==8
            assert job['libraries']['passive2.dll']==eq['helper_sha256']['--experimental-passive-scan']
            if arm=='combined48':assert job['libraries']['hash47.dll']==lib
            for i,x in enumerate(job['rows']):
                assert tuple(x[k] for k in FIELDS)==token
                assert x['warm']==(i>0) and x['updates']==7200 and x['accepted']==52
                assert x['standalone'] and x['worker_mask']==1024 and x['frames_logged']==13
                assert abs(x['observed_ms']+x['gc_ms']-x['total_ms'])<1e-6
                if arm=='combined48':validate(x,13)
                else:assert not x['borrow'] and not x['hash_r47']
                if i:groups[arm].append(x)
        totals={}
        for arm,rows in groups.items():
            ms=statistics.median(x['total_ms']for x in rows)
            assert len(rows)==14 and abs(ms-b['warm_ms'][arm]['median'])<1e-6
            totals[arm]=dict(ms=round(ms,4),compute=round(statistics.median(x['host_compute_ms']for x in rows),4),
                  maintenance=round(statistics.median(x['gc_ms']for x in rows),4),
                  overhead=round(statistics.median(x['observed_ms']-x['host_compute_ms']for x in rows),4))
        totals['reduction_pct']=round(100*(1-totals['combined48']['ms']/totals['both']['ms']),3)
        result[name]=totals
    dist,inc=Counter(),Counter()
    assert len(data['allocations'])==3
    for i,row in enumerate(data['allocations']):
        assert row['warm']==(i>0) and row['trace']==token[0] and row['diagnostic']
        assert row['total']==prev['alloc']['both'][i]['total'] and row['payload']==prev['alloc']['both'][i]['payload']
        assert sum(row['phases'].values())==row['samples'] and row['samples']>0
        if i:
            dist.update(row['phases'])
            inc.update(row['inclusive'])
    n=sum(dist.values())
    result['path_samples']=n
    result['phase_pct']={k:round(100*v/n,2)for k,v in dist.most_common()}
    result['inclusive_pct']={k:round(100*v/n,2)for k,v in inc.most_common()}
    return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.results:
        data=gather(args.results)
        data['computed']=verify(data)
        if args.write:args.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(HERE/'evidence/r48-combined.json')
        assert verify(data)==data['computed']
    print(json.dumps(data['computed'],indent=1))
