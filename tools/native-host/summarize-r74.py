"""R74 audit. Four center sites active, all 29 calls independently compared."""
import argparse
from collections import Counter
import json
from pathlib import Path
import runpy

from audit_control_series import HERE,read
import interface_trace_r73 as T
import shared_reads_r74 as G
from native_interface_r73 import GROUP,check

R73=runpy.run_path(str(HERE/'summarize-r73.py'))
R72,R70,TRIAL,EXTRA,SOURCE=(R73[k] for k in ('R72','R70','TRIAL','EXTRA','SOURCE'))
EVIDENCE=HERE/'evidence/r74-center.json'
COUNT=4


def classify(run,index):
    shadow,trace=(run[k]['filters_r58']['interface'] for k in ('shadow','trace'))
    if index<3: assert 'interface' not in run['fast']['filters_r58']
    TRIAL['same_counts'](shadow,trace,True)
    group=Counter()
    seen=[]
    for j,(a,b) in enumerate(zip(shadow['sites'],trace['sites'],strict=True)):
        check(a,True)
        check(b,False)
        assert a['checked']==a['calls']-a['outside']
        assert not a['hit'] or a['fill']
        assert not a['alternate'] and GROUP[j]==0
        if a['checked']: seen.append(j)
        if index<3: assert a['hit'] and a['fill']
        group.update({k:v for k,v in a.items() if k!='order'})
    return dict(active=seen,checked=group['checked'],groups=dict(center=group))


def compare_study(data,study):
    # Comparing both probes to the archived study also protects the 25
    # unmodified sites against a correlated change in today's two workers.
    assert data['study']==R70['digest'](R73['EVIDENCE'])
    assert data['helpers']['fast']!=study['helpers']['fast']
    for run,old in zip(data['runs'],study['runs'],strict=True):
        for key in ('shadow','trace'):
            now=run[key]['filters_r58']['interface']['sites']
            assert now==old[key]['filters_r58']['interface']['sites'][:COUNT]
    for row,old in zip(data['post'],study['post'],strict=True):
        for key in ('sha256','counts','methods'):
            assert row['reference'][key]==old['reference'][key]
    for stage,arms in data['modes'].items():
        prior=study['modes'][stage]
        assert arms['native']['info']==prior['native']['info']
        assert (arms['shadow']['lib']['interface']['sites']
                ==prior['shadow']['lib']['interface']['sites'][:COUNT])


def verify(data):
    study=read(R73['EVIDENCE'])
    previous=dict(sha256=read(SOURCE)['helpers']['fast'],diagnostic=False)
    timer=dict(sha256=read(R70['R69']['EVIDENCE'])['helpers']['fast'],diagnostic=False)
    assert previous['sha256'] not in data['helpers'].values()
    result=R70['verify'](data,source=SOURCE,previous=previous,classify=classify,check_delta=R73['check_delta'])
    result['coverage']=R72['coverage'](data,result['profiles']['cpu']['total'])
    result['groups']=R72['check_groups'](data)
    result['prior_paths']=R73['summarize_paths'](dict(profiles=read(SOURCE)['profiles'],
                                                    path_masks=study['prior_masks']))
    assert result['prior_paths']['helper']==read(SOURCE)['computed']['coverage']['filters58.dll'][0]
    result['paths']=R73['summarize_paths'](data)
    assert result['paths']['helper']==result['coverage']['filters58.dll'][0]
    result['calls']=R73['verify_calls'](data,previous,timer,COUNT)
    result['modes']=EXTRA['verify'](data['modes'],data['helpers'],timer,COUNT)
    result['reads']=G.verify(data)
    compare_study(data,study)
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=R70['gather'](args.results,source=SOURCE,compare=R73['difference'])
        evidence['coverage']=R72['classify_stacks'](args.results,evidence['profiles'])
        evidence['groups']=R72['collect_groups'](args.results,evidence['profiles'])
        evidence['path_masks']=R73['paths'](args.results,evidence['profiles'])
        evidence['study']=R70['digest'](R73['EVIDENCE'])
        evidence['post']=T.gather(args.results,R70['R68']['token'])
        evidence['modes']=EXTRA['gather'](args.results)
        evidence['reads']=G.gather(args.results,R70['R68']['token'],evidence['profiles'],
                                   R70['R66']['R62']['phase'])
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
