"""R69 guarded timer pilot, standalone replays, crossovers and live searches."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def launch(src,folder,lib=None,repeat=None,cleanup=False,search=False):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/('search-native.py' if search else 'run-battle.py'))]
    if lib:
        key='--steps-r54' if search else '--experimental-steps-r54'
        cmd[cmd.index(key)+1]=str(lib)
    if cleanup: cmd[cmd.index('--experimental-coroutine-cleanup')+1]=str(lib)
    cmd[cmd.index('--output')+1]=str(folder)
    if repeat is not None: cmd[cmd.index('--repeat')+1]=str(repeat)
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def pilot(root,zig):
    B['pin'](8)
    stage=root/'pilot'
    stage.mkdir(parents=True)
    for mode in ('shadow','trace','fast'):
        dll=stage/(mode+'.dll')
        cc=['-DBA_STEP_TIMERS']
        if mode!='fast': cc+=['-DBA_STEP_TRACE']
        if mode=='shadow': cc+=['-DBA_TIMER_SHADOW']
        subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                        '-target','x86_64-windows-gnu','-shared',*cc,HERE/'native-steps-r54.c','-o',dll],
                       check=True)
        launch(root.parent/'r67-combined/0-0-C.command.json',stage/mode,dll,3,mode!='fast')
    check_pilot(root)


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
                summaries.append(r['steps_trace_r54'])
                assert r['steps_r54']['timers']['shadow']==(mode=='shadow')
            with gzip.open(folder/'checkpoints.jsonl.gz','rb') as f: frames=f.read()
            data=(frames,r['casts'],digest(folder/'inputs.jsonl'))
            if mode=='shadow': control=data
            else: assert data==control
        assert summaries[0] and summaries[0]==summaries[1]


def run(root):
    check_pilot(root)
    base=root.parent/'r67-combined'
    library=root/'pilot/fast.dll'
    ref=read(R67['REF'])
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in ref['eq']['cases']:
        seed=str(case['seed'])
        launch(base/(seed+'.command.json'),dest/seed,library)
        R67['trace'](dest/seed,case)
    B['pin'](10)
    first=read(base/'0-0-C/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-C'
            launch(base/(src+'.command.json'),worker,library if arm=='D' else None)
            rows=[]
            for n in range(7):
                d=worker/f'run-{n+1:03}'
                sample=B['sample'](d,R67['COMMON'],n)
                assert all(sample[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                if arm=='D':
                    assert sample['steps_r54']==dict(diagnostic=False,sha256=digest(library))
                rows.append(sample)
            B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)
    launch(base/'search.command.json',root/'search-timers',library,search=True)


def cpu(root):
    import shutil
    folder=root/'profile'
    folder.mkdir()
    cmd=read(root/'0-0-D.command.json')
    dll=folder/'steps54.dll'
    shutil.copyfile(root/'pilot/fast.dll',dll)
    assert digest(dll)==digest(root/'pilot/fast.dll')
    cmd[cmd.index('--experimental-steps-r54')+1]=str(dll)
    libs={Path(x).name:digest(Path(x)) for x in cmd if x.lower().endswith('.dll')}
    job=dict(group='combined67',rows=read(root/'0-0-D/samples.json'),libraries=libs)
    B['save'](folder/'series.json',dict(jobs=[job],order=[job['group']]))
    B['save'](folder/'01-combined67.command.json',cmd)
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    subprocess.run([sys.executable,'-B',HERE/'sample-cpu-r45.py','--baseline',folder,
                    '--out',root/'cpu','--zig',zig,'--paths','--repeat','15'],check=True)


def diagnostics(root):
    B['pin'](8)
    folder=root/'extra'
    folder.mkdir()
    for case in read(R67['REF'])['eq']['cases']:
        if case['seed']==371: continue
        seed=str(case['seed'])
        for mode in ('shadow','trace'):
            target=folder/(seed+'-'+mode)
            launch(root.parent/'r67-combined'/(seed+'.command.json'),target,
                   root/'pilot'/(mode+'.dll'),cleanup=True)
            r=read(target/'report.json')
            assert r['timing_is_diagnostic'] and r['accepted_steps']==case['casts']
            if mode=='shadow':
                original=r['steps_trace_r54']
            else:
                assert original and r['steps_trace_r54']==original
                print('same boundaries',seed,original['boundaries'],r['steps_r54']['timers'],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    action=parser.add_mutually_exclusive_group()
    action.add_argument('--pilot',action='store_true')
    action.add_argument('--diagnostics',action='store_true')
    action.add_argument('--cpu',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve()
    if args.cpu:
        cpu(root)
    elif args.diagnostics:
        diagnostics(root)
    elif args.pilot:
        pilot(root,root.parent/'native-build-tools/ziglang/zig.exe')
    else:
        run(root)
