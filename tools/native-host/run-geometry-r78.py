"""R78 on R77. Keep original R77 command files and alter only passive scan and destination."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def passive(report):
    opt=report['update_optimization']
    while opt:
        if opt['name']=='direct_native_passive_entry_scan':
            return opt['helper_sha256']
        opt=opt.get('other_optimizations')
    raise AssertionError('Passive scan missing')


def command(src,folder,fast=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    cmd[cmd.index('--output')+1]=str(folder)
    if fast is not None:
        cmd[cmd.index('--experimental-passive-scan')+1]=str(fast)
    return cmd


def launch(src,folder,fast=None):
    cmd=command(src,folder,fast)
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def search(root,base):
    B['pin'](10)
    cmd=read(base/'search-rosters.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--passive-r40')+1]=str(root/'fast.dll')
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
    p.add_argument('part',choices=['series','replay','search'])
    args=p.parse_args()
    root=args.root.resolve()
    action={'series':series,'replay':replay,'search':search}[args.part]
    action(root,root.parent/'r77-timer')
