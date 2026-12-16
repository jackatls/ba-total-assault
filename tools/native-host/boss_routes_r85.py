"""One highest available fixture per mode and boss. Nonempty EX regression only."""
import argparse
import math
import json
from pathlib import Path
import runpy
import subprocess

from audit_control_series import HERE,read,digest

RUN=runpy.run_path(str(HERE/'run-keys-r85.py'))
B=RUN['B']
INDEX=HERE/'evidence/20261204-highest-background-after-dependencies.json'
MODES=('raid','eliminate','multifloor')
SEED=371


def cases():
    ref=read(INDEX)
    assert ref['seed']==SEED
    items={}
    for mode in MODES:
        for row in ref[mode]['results']:
            boss=row['group'].split('_')[0]
            group=(mode,boss)
            items.setdefault(group,[])
            if row.get('evidenceDirectory'): items[group].append(row)
    def priority(row):
        d=row['difficulty']
        return (row['backgroundStatus']=='observed_match',d['value'] if isinstance(d,dict) else d,
                row.get('referenceEndFrame') or 0)
    return [(mode,boss,max(options,key=priority)) for (mode,boss),options in items.items()]


def inputs(local,row):
    manifest=read(local/Path(row['evidenceDirectory']).relative_to('.local')/'manifest.json')
    def file(name):
        f,=[f for f in manifest if Path(f['path']).name==name]
        dest=local/Path(f['path'].split('.local\\',1)[1])
        assert dest.resolve().is_relative_to(local) and digest(dest)==f['sha256']
        return dest
    return file('fixture.json'),file('bullet-armor-factors.json').parent


def smoke(local,row):
    # A smoke input only. Mine is the original fixture's opening EX.
    # The 3.6-cost timing is shared with a recording, NOT a reproduction
    # of its Mari action. No reference checkpoint is passed to either worker.
    marker=3.6
    prev=None
    with (local/Path(row['evidenceDirectory']).relative_to('.local')/'checkpoints.jsonl').open() as f:
        for line in f:
            obs=json.loads(line)
            fee=list(obs['cards']['costFields'].values())[-1]
            frame=obs['battle']['CurrentFrame']
            if fee>=marker:
                a,b=prev
                submit=a+math.ceil((frame-a)*(marker-b)/(fee-b))
                break
            prev=frame,fee
        else: raise ValueError('Missing cost bracket')
    axis=read(HERE/'examples/geburah-torment-best-axis.json')
    step=axis['steps'][0]
    assert step['card']['characterId']=='16016' and step['nativeInput']['AutoTargeting']
    return dict(axis,stageId=row['stageId'],steps=[dict(step,atFrame=submit,latestFrame=submit+60)])


def command(root,row,plan,arm):
    local=root.parent
    fixture,data=inputs(local,row)
    src=local/'r83-events/binah/1007-fast.command.json'
    dst=plan.parent/arm
    cmd=RUN['command'](src,dst,root/'fast85.dll')
    if arm=='native': cmd=cmd[:cmd.index('--experimental-coroutine-closures')]
    for option,value in [('--data-dir',data),('--fixture',fixture),('--plan',plan)]:
        cmd[cmd.index(option)+1]=str(value)
    if data.name.startswith('all-mode-'):
        cmd[cmd.index('--game')+1]=str(local/'all-mode-runtime-01')
        cmd.extend(['--data-overlay',str(fixture.parent.parent/(row['stageId']+'-dependencies'))])
    return cmd,dst


def run(root,folder,selected,cpu,prefix=None):
    B['pin'](cpu)
    for mode,boss,row in selected:
        stage=row['stageId']
        target=folder/stage
        target.mkdir(parents=True,exist_ok=True)
        plan=target/'plan.json'
        if not plan.exists(): B['save'](plan,smoke(root.parent,row))
        assert read(plan)==smoke(root.parent,row)
        for arm in ('native','fast'):
            cmd,dst=command(root,row,plan,arm)
            if prefix: cmd+=['--max-updates',str(prefix)]
            if not dst.exists():
                try:
                    RUN['execute'](cmd,dst)
                except subprocess.CalledProcessError:
                    log=dst/'stderr.log'
                    if not (prefix and log.exists() and 'Battle did not finish within update budget' in log.read_text()):
                        print(mode,boss,stage,arm,'failed',flush=True)
                        break
            assert read(dst.with_suffix('.command.json'))==cmd
            if not (dst/'report.json').exists(): break
            r=read(dst/'report.json')
            print(mode,boss,stage,arm,r['accepted_steps'],r['updates'],flush=True)
            if prefix: assert not r['completed'] and r['updates']==prefix
            elif not r['completed'] or r['accepted_steps']!=len(read(plan)['steps']): break


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--cpu',type=int,default=2)
    p.add_argument('--stage',nargs='+')
    p.add_argument('--prefix',type=int,help='Partial trace only. Never counted as a completed case.')
    args=p.parse_args()
    root=args.root.resolve()
    selected=[c for c in cases() if not args.stage or c[2]['stageId'] in args.stage]
    if args.stage and len(selected)!=len(set(args.stage)): p.error('Unknown stage')
    run(root,root/(f'partial-{args.prefix}' if args.prefix else 'opening'),selected,args.cpu,args.prefix)
