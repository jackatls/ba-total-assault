"""R73 and the isolated R74 center variant. Reuse the R70 trials with a pinned prior filter for the C arm."""
import argparse
from pathlib import Path
import runpy
import subprocess

from audit_control_series import HERE, read, digest

R70=runpy.run_path(str(HERE/'run-rosters-r70.py'))
launch,B=R70['launch'],R70['B']


def pilot(root,zig,timer,center=False):
    B['pin'](8)
    stage=root/'pilot'
    stage.mkdir(parents=True)
    for mode in ('shadow','trace','fast'):
        dll=stage/(mode+'.dll')
        cc=['-DBA_ROSTERS','-DBA_DUE71','-DBA_ROUTE72','-DBA_IFACE73']
        if center: cc+=['-DBA_CENTER74']
        if mode!='fast': cc+=['-DBA_IFACE_TRACE']
        if mode=='shadow': cc+=['-DBA_IFACE_SHADOW']
        subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                        '-target','x86_64-windows-gnu','-shared',*cc,HERE/'native-filters-r58.c','-o',dll],
                       check=True)
        launch(root.parent/'r67-combined/0-0-C.command.json',stage/mode,timer,dll,3)
    check_pilot(root,center)


def same_counts(shadow,trace,center=False):
    assert shadow['shadow'] and not trace['shadow']
    assert len(shadow['sites'])==(4 if center else 29)
    for a,b in zip(shadow['sites'],trace['sites'],strict=True):
        assert dict(a,checked=0)==b and not a['different']


def check_pilot(root,center=False):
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
                summaries.append(r['filters_r58']['interface'])
            with gzip.open(folder/'checkpoints.jsonl.gz','rb') as f: frames=f.read()
            data=(frames,r['casts'],digest(folder/'inputs.jsonl'))
            if mode=='shadow': control=data
            else: assert data==control
        same_counts(*summaries,center=center)


def run(root,timer,previous,center=False):
    assert digest(previous)==read(HERE/'evidence/r72-dispatch.json')['helpers']['fast']
    check_pilot(root,center)
    R70['run'](root,timer,previous=previous)


def extra(root,center=False):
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
            if mode=='shadow': original=r['filters_r58']['interface']
            else:
                same_counts(original,r['filters_r58']['interface'],center)
                print('checked',seed,sum(r['checked'] for r in original['sites']),flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--timer',type=Path)
    parser.add_argument('--previous',type=Path)
    parser.add_argument('--center',action='store_true',help='Build or check only the four R74 sites')
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--pilot',action='store_true')
    action.add_argument('--extra',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve()
    timer=args.timer or root.parent/'r69-probe/pilot/fast.dll'
    if args.pilot:
        pilot(root,root.parent/'native-build-tools/ziglang/zig.exe',timer,args.center)
    elif args.extra:
        extra(root,args.center)
    else:
        run(root,timer,args.previous or root.parent/'r72-dispatch/live/filters58.dll',args.center)
