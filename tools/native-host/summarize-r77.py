"""R77 timer chains, native moves, ordered boundaries and paired controls."""
import argparse
import json
from pathlib import Path
import runpy

import clock_chains_r77 as Clock

from audit_control_series import HERE,TOKEN,read
from native_chains_r77 import check
from native_timers_r69 import check as timer_counts

R76=runpy.run_path(str(HERE/'summarize-r76.py'))
R73,R72,R70,EXTRA=(R76[k] for k in ('R73','R72','R70','EXTRA'))
R69=R70['R69']
SOURCE=R76['EVIDENCE']
EVIDENCE=HERE/'evidence/r77-chains.json'


def chains(lib,shadow):
    assert lib['diagnostic'] and lib['chains']['shadow'] is shadow and lib['timers']['shadow'] is shadow
    t=timer_counts(lib['timers']['counts'])
    c=check(lib['chains']['counts'])
    assert c['first']<=t['first'] and c['second']<=t['second']
    assert c['learn']+c['late']<=t['advanced']
    assert c['end']<=t['terminal']
    return c


def diagnostic_check(data,prev,pinned,filters):
    cases=prev['eq']['cases']
    fixed=prev['series']['compare']['jobs'][0]['constants']
    original=read(R69['EVIDENCE'])['runs']
    counts=read(R72['EVIDENCE'])
    boundaries=R72['verify_boundaries'](data['boundaries'],counts['computed']['runs'],filters['sha256'])
    result=[]
    for i,(run,ref) in enumerate(zip(data['runs'],[cases[0]]*3+cases[1:],strict=True)):
        assert set(run)==set(R69['MODES'] if i<3 else R69['MODES'][:2])
        expected=fixed if i<3 else ref
        token=([fixed[k] for k in TOKEN] if i<3 else
               [ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],ref['accepted_casts_sha256']])
        for mode,row in run.items():
            assert not row['condition'] and row['warm']==(i in (1,2)) and row['token']==token
            for key in ('marks_r55','control_r60','query_r51'):
                assert row[key]==expected[key],key
            R70['R67']['check_stack'](row,pinned,expected['pools_r59'])
            assert row['filters_r58']==filters
            lib=row['steps_r54']
            assert lib['sha256']==data['helpers'][mode] and lib['diagnostic']==(mode!='fast')
            if mode=='fast':
                assert row['trace'] is None and set(lib)=={'sha256','diagnostic'}
                continue
            assert row['trace']==data['boundaries'][i]['trace']==counts['boundaries'][i]['trace']
            assert R69['counters'](row,mode=='shadow')==R69['counters'](original[i]['trace'],False)
        a=chains(run['shadow']['steps_r54'],True)
        b=chains(run['trace']['steps_r54'],False)
        assert a==b and a['order'] and a['regular'] and a['first'] and a['second']
        trace=run['shadow']['trace']
        assert a['regular']<=trace['steps']['update']['other_phase']
        assert a['wait']<=trace['steps']['late']['decrement']
        assert a['end'] and a['longest']>1
        assert trace['boundaries']==boundaries[i]['kept']
        result.append(dict(seed=ref['seed'],boundaries=trace['boundaries'],**a))
    assert result[1]==result[2]
    return result


def verify(data):
    study=read(SOURCE)
    previous=dict(sha256=study['helpers']['fast'],diagnostic=False)
    result=R70['verify'](data,source=SOURCE,previous=previous,timer_study=diagnostic_check,
                         check_delta=R73['check_delta'])
    control=dict(sha256=read(R69['EVIDENCE'])['helpers']['fast'],diagnostic=False)
    result['budget']=Clock.verify(data,previous,control)
    result['coverage']=R72['coverage'](data,result['profiles']['cpu']['total'])
    result['groups']=R72['check_groups'](data)
    result['modes']=EXTRA['verify'](data['modes'],data['helpers'],previous,
                                   check_probe=lambda lib: chains(lib,True),timer_probe=True)
    for stage,arms in data['modes'].items():
        assert arms['native']['info']==study['modes'][stage]['native']['info']
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=R73['difference'],
                              diagnostic=R69['diagnostic'])
        evidence['budget']=Clock.gather(args.results,R70['R68']['token'])
        evidence['coverage']=R72['classify_stacks'](args.results,evidence['profiles'])
        evidence['groups']=R72['collect_groups'](args.results,evidence['profiles'])
        evidence['boundaries']=R72['collect_boundaries'](args.results)
        evidence['modes']=EXTRA['gather'](args.results,timer_probe=True)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
