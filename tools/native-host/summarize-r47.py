"""Audit R47 traces, allocation totals, standalone timing and secondary crossover."""
from pathlib import Path
import argparse
import json
import hashlib
import gzip
import statistics


HERE = Path(__file__).resolve().parent
INDEX = HERE/'evidence/r40-equivalence.json'
ORDERS = {'compare':['hash47','both','both','hash47'], 'confirm':['both','hash47','hash47','both']}
KEYS = ('checkpoints_sha256','inputs_sha256','casts_sha256')


def read(p):
    return json.loads(p.read_bytes())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def gather(root):
    shadow = []
    for i in (1,2):
        p = root/'shadow'/f'run-{i:03}'
        r = read(p/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask'] == 256
        with gzip.open(p/'checkpoints.jsonl.gz','rb') as f:
            trace = hashlib.file_digest(f,'sha256').hexdigest()
        shadow.append(dict(hash_r47=r['hash_r47'],checkpoints_sha256=trace,
                           inputs_sha256=digest(p/'inputs.jsonl'),
                           casts_sha256=hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()))
    alloc = {}
    for key,folder in [('both',root.parent/'r47-alloc'), ('hash47',root/'memo-alloc')]:
        rows = read(folder/'summary.json')
        for i,entry in enumerate(rows):
            src = folder/'diag'/f'run-{i+1:03}'/'allocation.json'
            assert digest(src) == entry['sha256']
            data = read(src)
            assert len(data)==entry['classes']
            assert sum(x['count'] for x in data)==entry['total']
            assert sum(x['bytes'] for x in data)==entry['payload']
            entry['selected'] = {x['label']: [x['count'],x['bytes']] for x in data
                                 if x['label'] in ('System.Byte[]','YYProject.XXHash.XXHash64')}
            del entry['groups'],entry['top']
        alloc[key]=rows
    return dict(series={k:read(root/k/'series.json')for k in ORDERS}, overloads=read(root/'overloads.json'),
                equivalence=read(root/'eq/evidence.json'),shadow=shadow,alloc=alloc,
                crossover=read(root/'crossover/summary.json'))


def verify(data):
    eq = data['equivalence']
    assert eq['matched'] and not eq['failures'] and eq['reference_index_sha256']==digest(INDEX)
    refs = {x['seed']:x for x in read(INDEX)['comparisons'] if x['group']=='custom'}
    assert len(eq['cases'])==4 and set(refs)=={x['seed'] for x in eq['cases']}
    lib = eq['helper_sha256']['--experimental-hash-r47']
    def check_memo(h,shadow=False):
        assert h['sha256']==lib and not h['mismatches'] and h['shadow']==shadow
        hits = h['text_hits']+h['bytes_hits']
        assert hits>0 and h['checked']==(hits if shadow else 0)
        return hits
    tests=data['overloads']
    assert (tests['strings'],tests['buffers'],tests['mutation_checks']) == (12,15,40)
    assert len(tests['passes'])==2
    for i,trial in enumerate(tests['passes']):
        check_memo(trial,shadow=i==0)
        assert trial['bytes_hits'] and trial['text_hits']
    for case in eq['cases']:
        ref = refs[case['seed']]
        assert case['matched'] and case['candidate_affinity_mask']==64
        for field in ('stage','frames','casts','states','coverage','decompressed_sha256','runtime_tables_sha256'):
            assert ref[field]==case[field]
        assert case['plan_sha256']==ref['plan_file_sha256']
        check_memo(case['hash_r47'])
    assert refs[371]['states']==7201
    results={}
    token = tuple(data['shadow'][0][k] for k in KEYS)
    def check_row(row,cold):
        assert row['warm']!=cold and row['updates']==7200 and row['accepted']==52
        assert row['standalone'] and row['worker_mask']==1024 and row['frames_logged']==13
        assert abs(row['observed_ms']+row['gc_ms']-row['total_ms'])<1e-6
        assert tuple(row[k] for k in KEYS)==token
    for label,order in ORDERS.items():
        batch=data['series'][label]
        assert batch['order']==order==[j['group'] for j in batch['jobs']]
        assert batch['cpu_index']==10 and batch['seed']==371 and batch['checkpoint']==600
        assert batch['plan_sha256']==refs[371]['plan_file_sha256']
        assert batch['fixture_sha256']==refs[371]['fixture_sha256']
        groups={'both':[], 'hash47':[]}
        for job in batch['jobs']:
            name=job['group']
            if name=='hash47':assert job['libraries']['hash47.dll']==lib
            assert job['libraries']['passive2.dll']==eq['helper_sha256']['--experimental-passive-scan']
            assert len(job['rows'])==batch['repeat']==6
            for i,x in enumerate(job['rows']):
                check_row(x,i==0)
                if name=='hash47':check_memo(x['hash_r47'])
                else:assert not x['hash_r47']
                if i:groups[name].append(x)
        result={}
        for name,rows in groups.items():
            result[name]={k:round(statistics.median(x[k]for x in rows),4)
                          for k in ('total_ms','host_compute_ms','gc_ms','peak_private_bytes')}
            assert abs(batch['warm_ms'][name]['median']-result[name]['total_ms'])<=.000051
        result['reduction_pct']=round(100*(1-result['hash47']['total_ms']/result['both']['total_ms']),3)
        results[label]=result
    assert len(data['shadow'])==2
    for row in data['shadow']:
        assert tuple(row[k] for k in KEYS)==token
        check_memo(row['hash_r47'],True)
    cross=data['crossover']
    assert cross['dispatcher_always_present'] and len(cross['rows'])==33
    square='ABDCBCADCDBADACB'
    assert cross['order']=='A'+square+square[::-1]
    for i,row in enumerate(cross['rows']):
        check_row(row,i==0)
        assert row['arm']==cross['order'][i]
        assert bool(row['borrow'])==(row['arm'] in 'BD')
        assert bool(row['hash_r47'])==(row['arm'] in 'CD')
        if row['hash_r47']:check_memo(row['hash_r47'])
    results['within']={}
    for arm in 'ABCD':
        group=[r for r in cross['rows'][1:]if r['arm']==arm]
        median=statistics.median(x['total_ms']for x in group)
        assert median==cross['median'][arm] and len(group)==8
        results['within'][arm]=round(median,3)
    for group,rows in data['alloc'].items():
        assert len(rows)==3 and rows[1]['sha256']==rows[2]['sha256']
        for i,r in enumerate(rows):
            assert r['warm']==(i>0) and r['diagnostic'] and r['updates']==7200 and r['trace']==token[0]
    pairs=[{row['arm']:row['total_ms']for row in cross['rows'][i:i+4]}for i in range(1,33,4)]
    assert all(len(p)==4 for p in pairs)
    results['combined_wins']=sum(p['D']<p['A']for p in pairs)
    results['combined_paired_median_ms']=round(statistics.median(p['A']-p['D'] for p in pairs),3)
    before=data['alloc']['both'][1]
    after=data['alloc']['hash47'][1]
    saved=[sum(before['selected'][k][i]-after['selected'][k][i] for k in before['selected']) for i in (0,1)]
    assert saved==[before['total']-after['total'],before['payload']-after['payload']]
    assert saved[0]==4*data['shadow'][1]['hash_r47']['checked']
    results['saved_objects'],results['saved_object_bytes']=saved
    return results


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        data=gather(args.results)
        data['computed']=verify(data)
        if args.write:args.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(HERE/'evidence/r47-hash.json')
        assert verify(data)==data['computed']
    print(json.dumps(data['computed'],indent=1))
