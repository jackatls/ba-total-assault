"""Independent R68 native replays followed by R40 and R67 crossover blocks."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def launch(src,folder,lib=None,repeat=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    if lib: cmd+=['--experimental-conditions-r68',str(lib)]
    cmd[cmd.index('--output')+1]=str(folder)
    if repeat is not None: cmd[cmd.index('--repeat')+1]=str(repeat)
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def pilot(root):
    B['pin'](8)
    for name,lib in [('shadow','trace68.dll'),('fast','conditions68.dll')]:
        launch(root/'01-combined67.command.json',root/name,root/'live'/lib,3)


def run(root):
    base=root.parent/'r67-combined'
    library=root/'live/conditions68.dll'
    ref=read(R67['REF'])
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in ref['eq']['cases']:
        seed=str(case['seed'])
        launch(base/(seed+'.command.json'),dest/seed,library)
        R67['trace'](dest/seed,case)
    B['pin'](10)
    first=read(root/'series.json')['jobs'][0]['rows'][0]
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
                helper=read(d/'report.json')['conditions_r68']
                assert bool(helper)==(arm=='D') and not (helper and helper['diagnostic'])
                rows.append(sample)
            B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--pilot',action='store_true')
    args=p.parse_args()
    (pilot if args.pilot else run)(args.root.resolve(strict=True))
