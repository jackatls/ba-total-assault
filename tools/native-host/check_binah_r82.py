"""R82 extra equivalence only. Two independent Binah fixtures, no scheduled EX."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

from audit_control_series import read, digest, score_native_result
from audit_reads_r82 import RUN, counts
from native_reads_r82 import signature
from native_static_r81 import signature as static

STAGES=('1007','8')
ARMS=('native','shadow','fast')


def command(root,stage,arm):
    base=root.parent/'r81-static/replay/314159.command.json'
    source=root.parent/'all-raid-highest-reference-03'/stage
    data=root.parent/'all-raid-highest-background-suite-01'/(stage+'-data')
    assert read(source/'plan.json')['steps']==[]
    folder=root/'binah'/(stage+'-'+arm)
    cmd=RUN['command'](base,folder,None if arm=='native' else root/(arm+'.dll'))
    if arm=='native':
        cmd=cmd[:cmd.index('--experimental-coroutine-closures')]
        assert not any(x.startswith('--experimental') for x in cmd)
    for flag,value in (('--data-dir',data),('--fixture',source/'fixture.json'),
                       ('--plan',source/'plan.json'),('--seed','371')):
        cmd[cmd.index(flag)+1]=str(value)
    assert cmd[cmd.index('--checkpoint-frames')+1]=='30'
    return folder,cmd


def gather(root):
    cases=[]
    for stage in STAGES:
        rows=[]
        for arm in ARMS:
            path,cmd=command(root,stage,arm)
            assert read(path.with_suffix('.command.json'))==cmd
            r=read(path/'report.json')
            assert r['worker_affinity_mask']==256 and not r['original_exe_loaded'] and not r['unity_player_loaded']
            assert r['completed'] and not r['reused_data'] and r['accepted_steps']==0 and r['casts']==[]
            cfg=read(path/'configuration.json')
            assert cfg['initial']['StageId']==stage and cfg['initial']['RandomSeed']==371
            assert r['updates']==r['final']['battle']['CurrentFrame']>0
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                h=hashlib.sha256()
                frames=[]
                for line in f:
                    h.update(line)
                    frames.append(json.loads(line)['battle']['CurrentFrame'])
            assert frames==[*range(0,r['updates'],30),r['updates']]
            summary={k:r['final'][k] for k in ('battle','summary','boss')}
            rows.append(dict(arm=arm,report=digest(path/'report.json'),states=len(frames),trace=h.hexdigest(),
                final=summary,fixture=digest(Path(cmd[cmd.index('--fixture')+1])),
                **{k:r[k] for k in ('stats_r61','reads_r82','static_r81','timing_is_diagnostic')}))
        cases.append(dict(stage=stage,seed=371,casts=0,rows=rows))
    return cases


def verify(cases,lib):
    result={}
    for stage,case in zip(STAGES,cases,strict=True):
        assert case['stage']==stage and case['seed']==371 and case['casts']==0
        base=case['rows'][0]
        for arm,row in zip(ARMS,case['rows'],strict=True):
            assert row['arm']==arm and row['timing_is_diagnostic']==(arm=='shadow')
            for field in ('fixture','trace','states','final'):
                assert row[field]==base[field]
            if arm=='native':
                assert row['stats_r61'] is row['reads_r82'] is row['static_r81'] is None
            else:
                assert row['stats_r61']['sha256']==lib[arm] and row['static_r81']==static('stack')
                if arm=='fast': assert row['reads_r82']==signature('full')
        final=base['final']
        n=final['battle']['CurrentFrame']
        assert final['battle']['StageId']==stage and n>0 and base['states']==(n+29)//30+1
        score=score_native_result(final,True,'raid-progress',final['boss'])
        result[stage]=dict(frames=n,states=base['states'],score=list(score),coverage=counts(case['rows'][1]))
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    RUN['B']['pin'](8)
    root=Path(sys.argv[1]).resolve()
    (root/'binah').mkdir()
    for stage in STAGES:
        for arm in ARMS:
            path,cmd=command(root,stage,arm)
            RUN['execute'](cmd,path)
            print(stage,arm,read(path/'report.json')['updates'],flush=True)
    print(verify(gather(root),{k:digest(root/(k+'.dll')) for k in ARMS[1:]}))
