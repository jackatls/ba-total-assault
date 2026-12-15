"""R70 native target collections, fixed native replay, timings and search."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

from audit_control_series import HERE, read, digest

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def launch(src,folder,steps=None,filters=None,repeat=None,search=False):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/('search-native.py' if search else 'run-battle.py'))]
    for opt,value in [('steps-r54',steps),('filters-r58',filters)]:
        if value:
            key=('--' if search else '--experimental-')+opt
            cmd[cmd.index(key)+1]=str(value)
    cmd[cmd.index('--output')+1]=str(folder)
    if repeat is not None: cmd[cmd.index('--repeat')+1]=str(repeat)
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def pilot(root,zig,timer):
    B['pin'](8)
    stage=root/'pilot'
    stage.mkdir(parents=True)
    for mode in ('shadow','trace','fast'):
        dll=stage/(mode+'.dll')
        cc=['-DBA_ROSTERS']
        if mode!='fast': cc+=['-DBA_ROSTER_TRACE']
        if mode=='shadow': cc+=['-DBA_ROSTER_SHADOW']
        subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                        '-target','x86_64-windows-gnu','-shared',*cc,HERE/'native-filters-r58.c','-o',dll],
                       check=True)
        launch(root.parent/'r67-combined/0-0-C.command.json',stage/mode,timer,dll,3)
    check_pilot(root)


def same_counts(shadow,trace):
    assert shadow['shadow'] and not trace['shadow']
    for name in ('candidates','conditions'):
        a,b=shadow[name],trace[name]
        assert dict(a,checked=0)==b and not a['different'] and not a['mutation']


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
                summaries.append(r['filters_r58']['rosters'])
            with gzip.open(folder/'checkpoints.jsonl.gz','rb') as f: frames=f.read()
            data=(frames,r['casts'],digest(folder/'inputs.jsonl'))
            if mode=='shadow': control=data
            else: assert data==control
        same_counts(*summaries)


def run(root,timer,*,previous=None):
    if previous is None: check_pilot(root)
    base=root.parent/'r67-combined'
    dest=root/'live'
    dest.mkdir()
    steps=dest/'steps54.dll'
    library=dest/'filters58.dll'
    shutil.copyfile(timer,steps)
    shutil.copyfile(root/'pilot/fast.dll',library)
    check=read(HERE/'evidence/r69-timers.json')
    assert digest(steps)==check['helpers']['fast'] and digest(library)==digest(root/'pilot/fast.dll')
    ref=read(R67['REF'])
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in ref['eq']['cases']:
        seed=str(case['seed'])
        launch(base/(seed+'.command.json'),dest/seed,steps,library)
        R67['trace'](dest/seed,case)
    B['pin'](10)
    first=read(base/'0-0-C/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-C'
            launch(base/(src+'.command.json'),worker,steps if arm!='A' else None,
                   library if arm=='D' else previous if arm=='C' else None)
            rows=[]
            for n in range(7):
                d=worker/f'run-{n+1:03}'
                sample=B['sample'](d,R67['COMMON'],n)
                assert all(sample[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                if arm!='A':
                    assert sample['steps_r54']==dict(diagnostic=False,sha256=digest(steps))
                if arm=='D' or (arm=='C' and previous is not None):
                    expected=library if arm=='D' else previous
                    assert sample['filters_r58']==dict(diagnostic=False,sha256=digest(expected))
                rows.append(sample)
            B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)
    launch(base/'search.command.json',root/'search-rosters',steps,library,search=True)


def extra(root):
    B['pin'](8)
    folder=root/'extra'
    folder.mkdir()
    for case in read(R67['REF'])['eq']['cases']:
        if case['seed']==371: continue
        seed=str(case['seed'])
        for mode in ('shadow','trace'):
            target=folder/(seed+'-'+mode)
            launch(root.parent/'r67-combined'/(seed+'.command.json'),target,
                   root/'live/steps54.dll',root/'pilot'/(mode+'.dll'))
            r=read(target/'report.json')
            assert r['timing_is_diagnostic'] and r['accepted_steps']==case['casts']
            if mode=='shadow': original=r['filters_r58']['rosters']
            else:
                same_counts(original,r['filters_r58']['rosters'])
                print('checked',seed,original,flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--timer',type=Path)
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
        run(root,timer)
