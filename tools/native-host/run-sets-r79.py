"""R79 primitive set queries on R78."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def command(src,folder,fast=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    cmd[cmd.index('--output')+1]=str(folder)
    if fast is not None:
        cmd[cmd.index('--experimental-keys-r66')+1]=str(fast)
    return cmd


def launch(src,folder,fast=None):
    cmd=command(src,folder,fast)
    execute(cmd,folder)


def execute(cmd,folder):
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def pilot(root,base,zig,second=False):
    B['pin'](8)
    root.mkdir(exist_ok=True)
    first=read(base/'0-0-D/samples.json')[0]
    for mode in ('fast','shadow','trace'):
        lib=root/(mode+'.dll')
        flags=['-DBA_SETS79']+(['-DBA_SET_SECOND'] if second else [])
        if mode!='fast': flags.append('-DBA_SET_TRACE')
        if mode=='shadow': flags.append('-DBA_SET_SHADOW')
        subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                        '-target','x86_64-windows-gnu','-shared',*flags,HERE/'native-keys-r66.c','-o',lib],check=True)
        dst=root/mode
        cmd=command(base/'0-0-D.command.json',dst,lib)
        cmd[cmd.index('--repeat')+1]='3'
        execute(cmd,dst)
        for i in range(1,4):
            path=dst/f'run-{i:03}'
            r=read(path/'report.json')
            assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
            assert r['timing_is_diagnostic']==(mode!='fast')
            assert r['keys_r66']['sha256']==digest(lib)
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']
        print(mode,r['keys_r66'],flush=True)


def search(root,base):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--keys-r66')+1]=str(root/'fast.dll')
    assert not dest.exists()
    B['save'](root/'search.command.json',cmd)
    with (root/'search.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def replay(root,base):
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in read(R67['REF'])['eq']['cases']:
        seed=str(case['seed'])
        launch(base/'replay'/(seed+'.command.json'),dest/seed,root/'fast.dll')
        R67['trace'](dest/seed,case)


def series(root,base):
    B['pin'](10)
    first=read(base/'0-0-D/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            launch(base/(src+'.command.json'),worker,root/'fast.dll' if arm=='D' else None)
            rows=[]
            for n in range(7):
                d=worker/f'run-{n+1:03}'
                sample=B['sample'](d,R67['COMMON'],n)
                assert all(sample[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                rows.append(sample)
            B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('part',choices=['pilot','second','series','replay','search'])
    p.add_argument('--variant-second',action='store_true',help='Use second/fast.dll for replays, timing and search')
    args=p.parse_args()
    if args.variant_second and args.part in ('pilot','second'):
        p.error('Use the second command to build the second variant')
    root=args.root.resolve()
    action={'series':series,'replay':replay,'search':search}.get(args.part)
    base=root.parent/'r78-passive'
    if args.part=='pilot': pilot(root,base,root.parent/'native-build-tools/ziglang/zig.exe')
    elif args.part=='second':
        pilot(root/'second',base,root.parent/'native-build-tools/ziglang/zig.exe',True)
    else: action(root/'second' if args.variant_second else root,base)
