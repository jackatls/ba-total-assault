"""R75 passive temporary objects and scalar Boolean consumer on R74."""
import argparse
from pathlib import Path
import runpy
import subprocess

from audit_control_series import HERE, read, digest

R70=runpy.run_path(str(HERE/'run-rosters-r70.py'))
launch,B=R70['launch'],R70['B']


def pilot(root,zig,timer):
    B['pin'](8)
    stage=root/'pilot'
    stage.mkdir(parents=True)
    for mode in ('shadow','trace','fast'):
        dll=stage/(mode+'.dll')
        cc=['-DBA_ROSTERS','-DBA_DUE71','-DBA_ROUTE72','-DBA_IFACE73']
        cc+=['-DBA_CENTER74']
        if mode!='fast': cc+=['-DBA_PASSIVE_TRACE']
        if mode=='shadow': cc+=['-DBA_CONDITION_TRACE']
        subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                        '-target','x86_64-windows-gnu','-shared',*cc,HERE/'native-filters-r58.c',HERE/'native-passive-r75.c','-o',dll],
                       check=True)
        launch(root.parent/'r67-combined/0-0-C.command.json',stage/mode,timer,dll,3)
    check_pilot(root)


def same_counts(shadow,trace):
    assert shadow['shadow'] and not trace['shadow']
    assert dict(shadow['counts'],checked=0)==trace['counts']
    assert not shadow['counts']['different']


def check_pilot(root):
    import gzip
    stage=root/'pilot'
    for i in range(1,4):
        summaries=[]
        for mode in ('shadow','trace','fast'):
            folder=stage/mode/f'run-{i:03}'
            r=read(folder/'report.json')
            assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
            assert r['timing_is_diagnostic']==(mode!='fast')
            if mode!='fast':
                summaries.append(r['filters_r58']['passive'])
            with gzip.open(folder/'checkpoints.jsonl.gz','rb') as f: frames=f.read()
            data=(frames,r['casts'],digest(folder/'inputs.jsonl'))
            if mode=='shadow': control=data
            else: assert data==control
        same_counts(*summaries)
        print('checked pilot',i,summaries[0]['counts'],flush=True)


def run(root,timer,previous):
    assert digest(previous)==read(HERE/'evidence/r74-center.json')['helpers']['fast']
    check_pilot(root)
    R70['run'](root,timer,previous=previous)


def extra(root):
    B['pin'](8)
    folder=root/'extra'
    folder.mkdir()
    for case in read(R70['R67']['REF'])['eq']['cases']:
        if case['seed']==371: continue
        seed=str(case['seed'])
        for mode in ('shadow','trace'):
            target=folder/(seed+'-'+mode)
            launch(root.parent/'r67-combined'/(seed+'.command.json'),target,
                   root/'live/steps54.dll',root/'pilot'/(mode+'.dll'))
            r=read(target/'report.json')
            assert r['timing_is_diagnostic'] and r['accepted_steps']==case['casts']
            if mode=='shadow': original=r['filters_r58']['passive']
            else:
                same_counts(original,r['filters_r58']['passive'])
                print('checked',seed,original['counts']['checked'],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--timer',type=Path)
    parser.add_argument('--previous',type=Path)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--pilot',action='store_true')
    action.add_argument('--extra',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve()
    timer=args.timer or root.parent/'r69-probe/pilot/fast.dll'
    if args.pilot:
        pilot(root,root.parent/'native-build-tools/ziglang/zig.exe',timer)
    elif args.extra:
        extra(root)
    else:
        run(root,timer,args.previous or root.parent/'r74-center/live/filters58.dll')
