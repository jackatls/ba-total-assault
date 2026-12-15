"""Extra no-EX standalone baselines for Eliminate Raid and MultiFloor."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE,read,digest
from native_interface_r73 import check

CASES={'10124':('all-multifloor-highest-reference-02','all-mode-observed-data-09'),
       '2021107':('all-eliminate-highest-reference-01','all-mode-observed-data-05')}
ARMS=('native','shadow','fast')


def command(root,stage,arm,dest,*,timer_probe=False):
    local=root.parent
    source,data=CASES[stage]
    case=local/source/stage
    cmd=read(local/'r67-combined/314159.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    if arm=='native':
        cmd=cmd[:3]+['--game','','--data-dir','','--fixture','','--plan','','--seed','',
                   '--engine','native-batch','--compress-checkpoints','--checkpoint-frames','30',
                   '--timeout-seconds','1200','--output','','--internals','--buffs','--support',
                   '--queues','--boss-state']
    else:
        cmd.remove('--ground-visual-directions')
        if timer_probe:
            dll=str(root/'pilot'/(arm+'.dll'))
            cmd[cmd.index('--experimental-filters-r58')+1]=str(root/'live/filters58.dll')
            cmd[cmd.index('--experimental-steps-r54')+1]=dll
            if arm=='shadow': cmd[cmd.index('--experimental-coroutine-cleanup')+1]=dll
        else:
            cmd[cmd.index('--experimental-filters-r58')+1]=str(root/'pilot'/(arm+'.dll'))
            cmd[cmd.index('--experimental-steps-r54')+1]=str(root/'live/steps54.dll')
    for key,val in [('game',local/'all-mode-runtime-01'),('data-dir',local/data),
                    ('fixture',case/'fixture.json'),('plan',case/'plan.json'),
                    ('seed',371),('output',dest)]:
        cmd[cmd.index('--'+key)+1]=str(val)
    cmd+=['--data-overlay',str(local/source/(stage+'-dependencies'))]
    return cmd


def run(root,stages,*,timer_probe=False):
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](8)
    for stage in stages:
        directory=root/'modes'/stage
        directory.mkdir(parents=True,exist_ok=True)
        for arm in ARMS:
            dest=directory/arm
            cmd=command(root,stage,arm,dest,timer_probe=timer_probe)
            if dest.exists():
                assert read(dest.with_suffix('.command.json'))==cmd and read(dest/'report.json')['completed']
                continue
            b['save'](dest.with_suffix('.command.json'),cmd)
            with dest.with_suffix('.log').open('xb') as f:
                subprocess.run(cmd,check=True,stdout=f,stderr=subprocess.STDOUT)
            print(stage,arm,read(dest/'report.json')['updates'],flush=True)


def gather(root,*,timer_probe=False):
    rows={}
    for stage in CASES:
        rows[stage]={}
        for arm in ARMS:
            path=root/'modes'/stage/arm
            cmd=read(path.with_suffix('.command.json'))
            assert cmd[3:]==command(root,stage,arm,path,timer_probe=timer_probe)[3:]
            r=read(path/'report.json')
            assert r['worker_affinity_mask']==256 and r['completed'] and r['updates']>0
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            assert r['inputs']==r['casts']==[] and not r['accepted_steps'] and not r['planned_steps']
            log=path/'inputs.jsonl'
            if log.exists(): assert log.read_bytes()==b''
            assert r['timing_is_diagnostic']==(arm=='shadow')
            cfg=read(path/'configuration.json')
            assert str(cfg['initial']['StageId'])==stage and cfg['initial']['RandomSeed']==371
            assert cfg['checkpoint_frames']==30 and not cfg['plan']['steps']
            states=gzip.decompress((path/'checkpoints.jsonl.gz').read_bytes())
            frames=[json.loads(line)['battle']['CurrentFrame'] for line in states.splitlines()]
            assert frames==[*range(0,r['updates'],30),r['updates']]
            if arm=='native': reference=(states,r['final'])
            else: assert (states,r['final'])==reference
            snap=dict(frames=r['updates'],points=len(states.splitlines()),initial=cfg['initial'],
                      digest=hashlib.sha256(states).hexdigest(),inputs=r['inputs'],casts=r['casts'],
                      fixture=digest(Path(cmd[cmd.index('--fixture')+1])),
                      plan=digest(Path(cmd[cmd.index('--plan')+1])),
                      final=hashlib.sha256(json.dumps(r['final'],sort_keys=True).encode()).hexdigest())
            rows[stage][arm]=dict(info=snap,report=digest(path/'report.json'),
                                  lib=r['filters_r58'],timer=r['steps_r54'])
    return rows


def verify(rows,helpers,timer,site_count=29,*,check_probe=None,timer_probe=False):
    assert set(rows)==set(CASES)
    results={}
    for stage,arms in rows.items():
        assert set(arms)==set(ARMS)
        ref=arms['native']['info']
        assert all(r['info']==ref for r in arms.values())
        assert ref['inputs']==ref['casts']==[]
        assert all(len(bytes.fromhex(ref[k]))==32 for k in ('digest','fixture','plan','final'))
        assert str(ref['initial']['StageId'])==stage and ref['initial']['RandomSeed']==371
        assert ref['points']==1+(ref['frames']+29)//30
        assert arms['native']['lib'] is None and arms['native']['timer'] is None
        fixed,test=('lib','timer') if timer_probe else ('timer','lib')
        for arm in ARMS[1:]:
            row=arms[arm]
            assert row[fixed]==timer and row[test]['sha256']==helpers[arm]
            assert row[test]['diagnostic']==(arm=='shadow')
        if check_probe:
            results[stage]=dict(points=ref['points'],frames=ref['frames'],
                                **check_probe(arms['shadow'][test]))
            continue
        probe=arms['shadow']['lib']['interface']
        assert probe['shadow'] and len(probe['sites'])==site_count
        sites=[check(s,True) for s in probe['sites']]
        results[stage]=dict(points=ref['points'],frames=ref['frames'],
                            checked=sum(r['checked'] for r in sites),
                            active=[j for j,s in enumerate(sites) if s['checked']])
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--stage',choices=tuple(CASES))
    p.add_argument('--timer-probe',action='store_true')
    if not __debug__: p.error('Assertions required')
    args=p.parse_args()
    run(args.root.resolve(strict=True),[args.stage] if args.stage else CASES,timer_probe=args.timer_probe)
