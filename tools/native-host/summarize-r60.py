"""Audit short-lived control reads and recompute all full-run medians."""
import argparse
from collections import Counter
import json
from pathlib import Path
import statistics

from native_marks_r55 import check_report
from audit_control_series import (Experiment, HERE, R59, R55, read, digest, signature,
                                  pack_samples, samples, stats, INDEX, SEEDS, TOKEN, opening)
from audit_control_series import search_pair as _search_pair

REF=R59['EVIDENCE']
EVIDENCE=HERE/'evidence/r60-control.json'
T,J='control60','pools59'


def families(path):
    # Remove overlaps between the hot paths before choosing the next candidate.
    # The allocation bin uses exactly the R59 definition. No PC in the host
    # control scope is sampled by this probe.
    tags=R59['R58']['R53']
    result=Counter()
    for module,pc,stack,n in read(path):
        hit=set(stack)
        if module=='pools59.dll' or hit & {'0x465f10','0x471490','0x3918b0','0x390fc0','0x390c30','0x3910f0'}:
            key='allocator'
        else:
            groups={'target':{tags['PATHS']['aura'],tags['PATHS']['find_targets']},
                    'passive':{tags['PATHS']['passive_update']},
                    'routine':set(tags['PHASES']['coroutine']) | tags['EXTRA']['start'],
                    'behavior':tags['EXTRA']['tree'],
                    'projectile':{tags['PATHS']['projectile']},
                    'center':tags['EXTRA']['center']}
            key='+'.join(name for name,values in groups.items() if values & hit) or 'other'
        result[key]+=n
    return dict(result)


def probes(root,arms=(J,T),extra=None):
    J,T=arms
    meta=read(root/'cpu/summary.json')
    assert meta['probe_sha256']==digest(root/'cpu/sample.dll') and meta['arm']==T
    assert meta['cpu']==8 and meta['diagnostic'] and len(meta['per_run'])==15
    g={'ticks':{},'diagnostic_host_sha256':digest(root/'ticks/run-battle.py')}
    for name,n in (('census',3),('cpu',15),(J,5),(T,5)):
        timer=name in (J,T)
        base=root/'ticks'/name if timer else root/name/'diag'
        rows=[]
        for i in range(n):
            run=base/f'run-{i+1:03}'
            row=R55['diagnostic'](run,True)
            r=read(run/'report.json')
            assert r['reused_data']==bool(i) and not r.get('reserve_r57')
            row.update(pools=r['pools_r59'],filters=r['filters_r58'],control=r['control_r60'])
            if extra:
                row[extra]=r.get(extra)
            if name!='cpu':
                assert r['timing_is_diagnostic']
            if name=='census':
                row['events']=R59['census'](run)
            elif name=='cpu':
                path=run/'cpu-paths.json'
                assert digest(path)==meta['per_run'][i]['paths_sha256']
                row.update(paths=digest(path),hits=R59['stack_counts'](path,None),families=families(path))
                assert row['hits']['samples']==meta['per_run'][i]['native']
            else:
                assert r['loop']=='native-profile'
                row.update(ticks=r['profile_tsc_buckets'],phases=r['host_phase_ns'],
                           released=r['native_roots']['released_observations'],
                           timing=r['timings_ms'],gc=read(run/'native-gc.json')['maintenance_ms'])
            rows.append(row)
        (g['ticks'] if timer else g)[name]=rows
    return g


def check_probes(p,token,step,query,filters,pools,control,arms=(J,T),reference=REF,check_events=None):
    J,T=arms
    prev=read(reference)['probes']
    cpu=Counter()
    groups=Counter()
    phases={}
    events=[]
    for name,n in (('census',3),('cpu',15),(J,5),(T,5)):
        timer=name in (J,T)
        rows=(p['ticks'] if timer else p)[name]
        assert len(rows)==n
        timings=[]
        for i,row in enumerate(rows):
            assert row['token']==token and row['steps']==step and row['query']==query
            assert row['filters']==filters and check_report(row['marks'],True)['batches']==148
            assert row['pools']==pools and row['control']==(None if name=='pools59' else control)
            if name=='census':
                e=row['events']
                baseline=prev['census'][i]['events']
                assert e['frames']==7200
                if check_events is None:
                    assert e==baseline
                else:
                    check_events(i,baseline,e)
                events.append(e)
            elif name=='cpu':
                c=row['hits']
                assert c['union']+sum(v for k,v in c.items() if k.startswith('outside.'))==c['samples']
                assert sum(row['families'].values())==c['samples'] and row['families'].get('allocator',0)==c.get('union',0)
                if i:
                    cpu.update(c)
                    groups.update(row['families'])
            else:
                raw=row['ticks']
                assert set(raw)=={'state_ticks','update_ticks','pop_ticks'} and min(raw.values())>0
                assert row['released']==(4805 if name=='pools59' else 104)+(0 if i else 2)
                counts={k:v[0] for k,v in row['phases'].items()}
                assert counts==dict(submit=52,poll=137,update=148,checkpoint=13,release=13,
                                    encode=13,input_log=52,memory=12,teardown=1)
                t={k:v[1]/1e6 for k,v in row['phases'].items()}
                assert min(t.values())>0 and row['gc']>0
                t['gc']=row['gc']
                t['update_pct']=raw['update_ticks']*100/sum(raw.values())
                compute=row['timing']['compute_with_host_calls']
                t['control']=compute-t['update']
                t['other_control']=t['control']-t['submit']-t['poll']-t['input_log']
                t['other_observe']=row['timing']['battle_with_observation']-compute-sum(
                    t[k] for k in ('checkpoint','release','encode','memory','teardown'))
                assert t['other_control']>=0 and t['other_observe']>=0
                if i: timings.append(t)
        if timer:
            phases[name]={k:round(statistics.median(t[k] for t in timings),4) for k in timings[0]}
    assert events[0]!=events[1]==events[2]
    return dict(cpu=dict(cpu),families=dict(groups),phase_medians=phases,cold=events[0],warm=events[1])


audit=Experiment(REF,J,T,6037,probes,check_probes)
ORDERS=audit.orders
gather=audit.gather
verify=audit.verify


def search_pair(root,index,seed):
    return _search_pair(audit,root,index,seed)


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
