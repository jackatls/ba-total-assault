"""Rebuild R67 from raw files or recompute the checked archive without a runtime."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics

from audit_control_series import (HERE, TOKEN, digest, pack_samples, read, samples,
                                  score_native_result, signature, stats)

TRIAL=runpy.run_path(str(HERE/'run-combined-r67.py'))
REF=TRIAL['REF']
ORDERS=TRIAL['ORDERS']
EVIDENCE=HERE/'evidence/r67-combined.json'
PROFILES=('stats_r61','aura_r62','layout_r63','keys_r66')
FIELDS=(*PROFILES,'hash_r47','pools_r59','control_r60','marks_r55','query_r51','steps_r54','filters_r58')


def reference():
    prior=read(REF)
    pinned={}
    for name,key in zip(('r61-stats','r62-aura','r63-layout','r66-keys'),PROFILES,strict=True):
        flag='--experimental-'+key.replace('_','-')
        pinned[key]=read(HERE/f'evidence/{name}.json')['eq']['helper_sha256'][flag]
    pinned['pools_r59']=read(HERE/'evidence/r65-hint.json')['pool']
    pinned['hash_r47']=read(HERE/'evidence/r47-hash.json')['equivalence']['helper_sha256']['--experimental-hash-r47']
    return prior,pinned


def check_stack(row,pinned,pool):
    for name in PROFILES:
        assert row[name]==dict(sha256=pinned[name],diagnostic=False)
    assert row['pools_r59']==dict(pool,sha256=pinned['pools_r59'])
    h=row['hash_r47']
    assert h['sha256']==pinned['hash_r47'] and not h['shadow']
    assert not h['mismatches'] and not h['checked']
    assert all(type(h[k]) is int and h[k]>=0 for k in
               ('text_hits','text_miss','text_bypass','bytes_hits','bytes_miss','bytes_bypass'))


def report_fields(folder,mask):
    r=read(folder/'report.json')
    assert r['completed'] and r['worker_affinity_mask']==mask and not r['timing_is_diagnostic']
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['updates']==r['final']['battle']['CurrentFrame']
    assert r['accepted_steps']==len(r['casts'])
    fields={k:r[k] for k in FIELDS}
    fields.update(frames=r['updates'],casts=r['accepted_steps'],mask=mask,
                  report=digest(folder/'report.json'),warm=r['reused_data'])
    return r,fields


def gather_trace(folder,ref):
    r,fields=report_fields(folder,64)
    TRIAL['trace'](folder,ref)
    with gzip.open(folder/'checkpoints.jsonl.gz','rb') as f:
        trace=hashlib.sha256()
        frames=[]
        for line in f:
            trace.update(line)
            frames.append(json.loads(line)['battle']['CurrentFrame'])
    assert frames==[*range(0,ref['frames'],ref['stride']),ref['frames']]
    fields.update(seed=ref['seed'],states=len(frames),trace=trace.hexdigest(),
                  inputs=digest(folder/'inputs.jsonl'),stride=ref['stride'],
                  accepted=hashlib.sha256(json.dumps(r['casts'],sort_keys=True,allow_nan=False).encode()).hexdigest(),
                  final={k:r['final'][k] for k in ('battle','summary','boss')})
    return fields


def gather_search(folder,ref,profile='combined67'):
    r,fields=report_fields(folder,1024)
    req=read(folder/'request.json')
    assert req['seed']==ref['seed'] and req['id']==ref['id'] and req['checkpoint']==600
    assert req['objective']=='raid-progress' and req['update_profile']==profile
    prog=r['search_program']
    checks=dict(events=digest(folder/'program-events.jsonl'),states=digest(folder/'checkpoints.jsonl'),
                casts=signature(r['casts']),inputs=signature(r['inputs']),program=signature(prog),
                final=signature(r['final']))
    assert prog['genome']==ref['genome'] and prog['expandedAxis']==ref['axis']
    # R66 keeps the full final-state digest and only two scoring fields inline.
    assert checks==ref['reports'][0]['checks']
    assert prog['nativeRaidMetrics']==ref['boss']
    assert {k:r['final'][k] for k in ('battle','summary')}==ref['final']
    fields.update(id=req['id'],seed=req['seed'],checks=checks,valid=prog['valid'],
                  rejections=prog['rejections'],fitness=read(folder/'result.json')['fitness'],
                  observed=r['timings_ms']['battle_with_observation'],
                  gc=read(folder/'native-gc.json')['maintenance_ms'])
    return fields


def gather_job(root,i,j,arm,first):
    folder=root/f'{i}-{j}-{arm}'
    rows=read(folder/'samples.json')
    assert len(rows)==7
    pid=None
    for n,row in enumerate(rows):
        d=folder/f'run-{n+1:03}'
        assert TRIAL['B']['sample'](d,TRIAL['COMMON'],n)==row
        report=read(d/'report.json')
        if not n: pid=report['worker_pid']
        assert pid==report['worker_pid']
        assert all(report['final'][k]==first[k] for k in ('battle','summary'))
        if 'boss' in report['final']: assert report['final']['boss']==first['boss']
    job=dict(arm=arm,block=i,position=j,rows=rows)
    pack_samples(job)
    return job


def gather(root):
    prev,pinned=reference()
    cases=prev['eq']['cases']
    data=dict(reference=digest(REF),libraries=pinned,
              eq=[gather_trace(root/str(ref['seed']),ref) for ref in cases],
              jobs=[],search=[])
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            data['jobs'].append(gather_job(root,i,j,arm,cases[0]['score_inputs']))
    for ref in prev['search']:
        folder=root/'search-combined'/f"candidate-{ref['id']:06}-seed-{ref['seed']}"
        data['search'].append(gather_search(folder,ref))
    return data


def validate_trace(row,ref,pinned):
    assert row['mask']==64 and not row['warm']
    for key in ('seed','states','stride','frames','casts','marks_r55','steps_r54',
                'control_r60','query_r51','filters_r58'):
        assert row[key]==ref[key],key
    assert row['trace']==ref['decompressed_sha256'] and row['final']==ref['score_inputs']
    assert row['inputs']==ref['native_raw_sha256']['inputs.jsonl']
    assert row['accepted']==ref['accepted_casts_sha256']
    check_stack(row,pinned,ref['pools_r59'])
    return list(score_native_result(row['final'],True,'raid-progress',row['final']['boss']))


def validate_job(job,i,j,arm,prev,pinned,*,steps=None,filters=None):
    assert (i,j,arm)==(job['block'],job['position'],job['arm'])
    rows=samples(job)
    assert len(rows)==7
    base=prev['series']['compare']['jobs'][1] if arm=='A' else prev['series']['isolate']['jobs'][0]
    baseline=samples(base)
    for idx,r in enumerate(rows):
        ref=baseline[idx]
        assert r['worker_mask']==1024 and r['standalone'] and r['warm']==bool(idx)
        assert r['updates']==7200 and r['frames_logged']==13 and r['accepted']==52
        assert r.get('steps_r54')==(ref.get('steps_r54') if steps is None else steps)
        assert r.get('filters_r58')==(ref.get('filters_r58') if filters is None else filters)
        for k in (*TOKEN,'query_r51','borrow','control_r60','marks_r55','released_roots'):
            assert r.get(k)==ref.get(k),k
        if arm in ('C','D'):
            check_stack(r,pinned,ref['pools_r59'])
            assert r['hash_r47']['text_hits']>0
        else:
            assert r['pools_r59']==ref['pools_r59']
            assert all(r.get(k) is None for k in (*PROFILES,'hash_r47'))
        assert min(r['gc_ms'],r['host_compute_ms'])>0 and r['observed_ms']>=r['host_compute_ms']
        assert abs(r['total_ms']-r['observed_ms']-r['gc_ms'])<1e-6
    return rows


def verify(data):
    prev,pinned=reference()
    assert data['reference']==digest(REF) and data['libraries']==pinned
    result=dict(scores={},processes=[],blocks=[])
    for row,ref in zip(data['eq'],prev['eq']['cases'],strict=True):
        score=validate_trace(row,ref,pinned)
        assert score==prev['computed'][str(row['seed'])]
        result['scores'][str(row['seed'])]=score
    assert len(data['jobs'])==16
    warm=defaultdict(list)
    cold=defaultdict(list)
    direct=[]
    for i,order in enumerate(ORDERS):
        group=defaultdict(list)
        for j,arm in enumerate(order):
            rows=validate_job(data['jobs'][i*4+j],i,j,arm,prev,pinned)
            cold[arm].append(rows[0]['total_ms'])
            warm[arm].extend(rows[1:])
            group[arm].extend(rows[1:])
            if 'B' in order and arm=='C': direct.extend(rows[1:])
            result['processes'].append([arm,round(rows[0]['total_ms'],4),stats(rows[1:])['total_ms']])
        assert all(len(v)==12 for v in group.values())
        result['blocks'].append({k:stats(v)['total_ms'] for k,v in group.items()})
    assert [len(warm[k]) for k in 'ABC']==[24,24,48] and len(direct)==24
    result['direct']=stats(direct)
    result['warm']={key:stats(v) for key,v in warm.items()}
    result['cold']={key:round(statistics.median(v),4) for key,v in cold.items()}
    result['delta_pct']=round(100*(1-result['direct']['total_ms']/result['warm']['B']['total_ms']),3)
    result['overhead']=round(statistics.median(r['total_ms']-r['host_compute_ms'] for r in warm['C']),4)
    assert len(data['search'])==12
    for row,ref in zip(data['search'],prev['search'],strict=True):
        orig,control,old=ref['reports']
        assert row['mask']==1024 and row['warm']==orig['warm']
        assert row['checks']==orig['checks']==control['checks']==old['checks']
        for key in ('id','seed','frames','casts','valid','rejections'): assert row[key]==ref[key]
        for key,src in (('marks_r55','marks'),('steps_r54','steps'),('query_r51','query'),
                        ('filters_r58','filters'),('control_r60','control')):
            assert row[key]==old[src]
        assert row['fitness']==ref['score'][0]
        assert ref['score']==list(score_native_result(ref['final'],ref['valid'],'raid-progress',ref['boss']))
        check_stack(row,pinned,old['pools'])
        assert min(row['observed'],row['gc'])>0
    result['valid']=sum(r['valid'] for r in data['search'])
    result['casts']=sum(r['casts'] for r in data['search'])
    return result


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
