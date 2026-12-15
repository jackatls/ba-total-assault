"""R65. Isolate an optional pool cache hint with identical R60 controls."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json
import random
import runpy
import statistics
from types import SimpleNamespace

from audit_control_series import (HERE, TOKEN, SEEDS, R59, read, digest, opening, check_report,
    check_control, stats, samples, pack_samples, random_program, search_pair, score_native_result)

REFERENCE=HERE/'evidence/r60-control.json'
EVIDENCE=HERE/'evidence/r65-hint.json'
ORDERS=('ABCCBA','CBAABC')
PROFILES=dict(A='both',B='control60',C='control60')
POOL='--experimental-pools-r59'


def code_digest(path):
    """Hash the complete on-disk .text section, excluding non-code metadata."""
    blob=path.read_bytes()
    hdr=int.from_bytes(blob[60:64],'little')
    assert blob[hdr:hdr+4]==b'PE\0\0'
    n=int.from_bytes(blob[hdr+6:hdr+8],'little')
    start=hdr+24+int.from_bytes(blob[hdr+20:hdr+22],'little')
    section,=[blob[p:p+40] for p in range(start,start+n*40,40)
              if blob[p:p+8].rstrip(b'\0')==b'.text']
    length=int.from_bytes(section[16:20],'little')
    offset=int.from_bytes(section[20:24],'little')
    assert 0<offset<offset+length<=len(blob)
    return hashlib.sha256(blob[offset:offset+length]).hexdigest()


def gather(root):
    d=dict(reference=digest(REFERENCE),pool=digest(root/'hint/pools59.dll'),series=[],census=[])
    d['edges']=read(root/'edges.json')
    d['text']={k:code_digest(root/k/'pools59.dll') for k in ('base','hint')}
    d['text']['reference']=code_digest(root.parent/'r59-main/pools59.dll')
    path=root/'eq'
    eq=read(path/'evidence.json')
    d['eq']=eq
    case371=next(c for c in read(path/'matrix.json')['cases'] if c['seed']==371)
    comparison=case371['comparisons']['custom']
    original=Path(comparison[comparison.index('--pair')+1])
    d['opening']=[opening(original),opening(path/'371/custom')]
    for case in eq['cases']:
        file=path/str(case['seed'])/'custom'/'report.json'
        assert digest(file)==case['candidate_raw_sha256']['report.json']
        r=read(file)
        assert r['completed'] and r['accepted_steps']==case['casts'] and not r['timing_is_diagnostic']
        assert r['marks_r55']==case['marks_r55'] and r['filters_r58']==case['filters_r58']
        assert r['pools_r59']==case['pools_r59'] and r['control_r60']==case['control_r60']
        case['score_inputs']={k:r['final'][k] for k in ('battle','summary','boss')}
    bench=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    opts=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    for i,arm in enumerate(''.join(ORDERS),1):
        folder=root/f'{i:02}-{arm}'
        series=read(folder/'series.json')
        job,=series['jobs']
        for j,row in enumerate(job['rows']):
            run=folder/f'01-{PROFILES[arm]}'/f'run-{j+1:03}'
            assert bench['sample'](run,opts,j)==row
            report=read(run/'report.json')
            # The standard 600-frame timer emits battle and summary. Full
            # boss metrics are mandatory in the independent replay above.
            scoring=eq['cases'][0]['score_inputs']
            for key in ('battle','summary'):
                assert report['final'][key]==scoring[key]
            if 'boss' in report['final']:
                assert report['final']['boss']==scoring['boss']
            gc=read(run/'native-gc.json')
            assert 0<gc['private_bytes_after_collection']<=gc['private_memory_limit_bytes']
        pack_samples(job)
        d['series'].append(series)
    for j in range(3):
        run=root/f'census/diag/run-{j+1:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==bool(j)
        d['census'].append(dict(**R59['R55']['diagnostic'](run,True),
                                pools=r['pools_r59'],events=R59['census'](run)))
    exp=SimpleNamespace(extra=(),baseline='control60',candidate='control60')
    d['search']=[search_pair(exp,root,i,seed,('native','control','hint'))
                 for seed in SEEDS for i in range(4)]
    return d


def verify(d):
    assert d['reference']==digest(REFERENCE)
    assert d['edges']==dict(objects=6000,loads=218,restored=194,billed=616448,slow=22,windows=111,raw=14,joined=1)
    assert d['text']['base']==d['text']['reference']!=d['text']['hint']
    assert all(len(v)==64 for v in d['text'].values())
    prev=read(REFERENCE)
    old=prev['eq']
    original=old['helper_sha256'][POOL]
    hint=d['pool']
    assert len(hint)==64 and original!=hint
    eq=d['eq']
    assert eq['matched'] and not eq['failures'] and not eq['original_exe_loaded'] and not eq['unity_player_loaded']
    assert eq['helper_sha256']=={**old['helper_sha256'],POOL:hint}
    assert eq['reference_index_sha256']==old['reference_index_sha256']
    assert d['opening']==prev['opening'] and d['opening'][0]==d['opening'][1]
    out=dict(scores={},first_hand=d['opening'][1][1]['hand'])
    assert len(eq['cases'])==4 and eq['cases'][0]['states']==7201
    for case,ref in zip(eq['cases'],old['cases'],strict=True):
        assert case['matched'] and case['candidate_affinity_mask']==64
        for key in ('stage','seed','frames','casts','coverage','states','stride','accepted_casts_sha256',
                    'plan_sha256','runtime_tables_sha256','decompressed_sha256','native_raw_sha256',
                    'boss_final','fixture_sha256','borrowed_checkpoint','score_inputs','control_r60',
                    'marks_r55','filters_r58','steps_r54','query_r51'):
            assert case[key]==ref[key],key
        assert case['pools_r59']==dict(ref['pools_r59'],sha256=hint)
        final=case['score_inputs']
        out['scores'][str(case['seed'])]=list(score_native_result(final,True,'raid-progress',final['boss']))

    control,both=prev['series']['compare']['jobs'][:2]
    assert [control['group'],both['group']]==['control60','both']
    first=samples(control)[0]
    assert len(d['census'])==3
    for i,r in enumerate(d['census']):
        assert r['events']==prev['probes']['census'][i]['events']
        assert r['token']==[first[k] for k in TOKEN] and r['pools']==dict(first['pools_r59'],sha256=hint)
    out['allocation']=d['census'][1]['events']
    cold={k:[] for k in PROFILES}
    warm={k:[] for k in PROFILES}
    out['groups']=[]
    workers=[]
    both_orders=''.join(ORDERS)
    assert len(d['series'])==len(both_orders)
    for i,(arm,s) in enumerate(zip(both_orders,d['series'],strict=True)):
        ref=both if arm=='A' else control
        assert s['cpu_index']==10 and s['seed']==371 and s['checkpoint']==600 and s['repeat']==7
        assert s['fixture_sha256']==eq['cases'][0]['fixture_sha256']
        assert s['plan_sha256']==eq['cases'][0]['plan_sha256']
        job,=s['jobs']
        assert s['order']==[job['group']]==[PROFILES[arm]] and job['options']==ref['options']
        libs=ref['libraries'].copy()
        if arm=='C': libs['pools59.dll']=hint
        assert job['libraries']==libs
        rows=samples(job)
        assert len(rows)==7
        for j,r in enumerate(rows):
            expect=samples(ref)[int(j>0)]
            assert r['warm']==bool(j) and r['worker_mask']==1024 and r['standalone']
            assert r['updates']==7200 and r['frames_logged']==13 and r['accepted']==52
            assert all(r[key]==first[key] for key in TOKEN)
            for field in ('query_r51','borrow','control_r60','steps_r54','filters_r58','marks_r55','released_roots'):
                assert r.get(field)==expect.get(field),field
            assert r['pools_r59']==(dict(first['pools_r59'],sha256=hint) if arm=='C' else expect['pools_r59'])
            assert min(r['gc_ms'],r['host_compute_ms'])>0
            assert abs(r['total_ms']-r['gc_ms']-r['observed_ms'])<1e-6
        cold[arm].append(rows[0]['total_ms'])
        warm[arm].extend(rows[1:])
        workers.append((arm,stats(rows[1:])['total_ms']))
        assert abs(stats(rows[1:])['total_ms']-s['warm_ms'][PROFILES[arm]]['median'])<.000051
        if i%6==5:
            group={k:stats(v[-12:]) for k,v in warm.items()}
            out['groups'].append(group)
    # Compare B and C only within each three-worker block. All six warm
    # trials enter that worker's median, independent of thermal drift.
    out['process_deltas']=[]
    for start in range(0,len(workers),3):
        triad=dict(workers[start:start+3])
        out['process_deltas'].append(round(triad['B']-triad['C'],4))
    out['cold']={k:statistics.median(v) for k,v in cold.items()}
    out['warm']={k:stats(v) for k,v in warm.items()}
    out['direct_pct']=100*(1-out['warm']['C']['total_ms']/out['warm']['B']['total_ms'])
    out['overall_pct']=100*(1-out['warm']['C']['total_ms']/out['warm']['A']['total_ms'])
    rng=random.Random(6503)
    programs=[random_program(rng)for _ in range(4)]
    assert len(d['search'])==12
    assert {(row['id'],row['seed']) for row in d['search']}=={(i,s)for s in SEEDS for i in range(4)}
    J,T='control60','prefetch'
    search_time={J:[],T:[]}
    query,reader,step,enabled=first['query_r51'],first['borrow']['compiled']['sha256'],first['steps_r54'],first['filters_r58']
    rejected=Counter()
    for row in d['search']:
        a,j,b=row['reports']
        assert [r['profile'] for r in row['reports']]==['native',J,J]
        assert a['warm']==b['warm']==j['warm']
        assert j['control']==b['control']
        assert j['pools']==dict(sha256=original,diagnostic=False,windows=j['marks']['batches'])
        for k in ('checks','query','steps','marks','filters','checkpoint'):
            assert b[k]==j[k]
        for r in (j,b):
            assert min(r['observed_ms'],r['gc_ms'])>0
            if r['warm']: search_time[J if r is j else T].append(r['observed_ms']+r['gc_ms'])
        assert a['checks']==b['checks'] and not a['query'] and b['query']==query and row['reader']==reader
        assert row['genome']==programs[row['id']] and row['frames']==row['final']['battle']['CurrentFrame']
        assert a['steps'] is None and b['steps']==step
        assert a['marks'] is None and check_report(b['marks'],True)
        assert a['filters'] is None and b['filters']==enabled
        assert a['pools'] is None and b['pools']==dict(sha256=hint,diagnostic=False,windows=b['marks']['batches'])
        assert a['control'] is None and a['checkpoint'] is None
        check_control(b['control'],b['checkpoint'],b['marks']['batches'])
        assert b['control']['sha256']==reader
        assert not row['unmatched'] and row['valid']==(not row['rejections'])
        for x in row['rejections']:
            slots=row['axis']['slots']
            assert 0<=x['slot']<len(slots)
            delay=x['frame']-slots[x['slot']]['atFrame']
            # Mirror tick() and finish() in search_controller.py. Neither
            # outcome turns an unaccepted input into a successful cast.
            if x['reason']=='native_acceptance_deadline':
                assert delay>=30 and x['frame']<=row['frames']
            else:
                assert x['reason']=='battle_ended_before_acceptance'
                assert x['frame']==row['frames'] and 0<=delay<30
            rejected[x['reason']]+=1
        assert row['casts']+len(row['rejections'])==len(row['axis']['slots'])
        assert row['score']==list(
            score_native_result(row['final'],row['valid'],'raid-progress',row['boss']))
    assert len(search_time[J])==len(search_time[T])==11
    out['search_time']={k:round(statistics.median(v),4) for k,v in search_time.items()}
    out['search_time']['faster']=sum(b<a for a,b in zip(search_time[J],search_time[T],strict=True))
    out['rejected']=dict(rejected)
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
