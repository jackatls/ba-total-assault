"""Replay the R66 random programs with the R67 combined worker on CPU 10."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, SEEDS, read


def run(root):
    trial=runpy.run_path(str(HERE/'run-combined-r67.py'))
    local=root.parent
    if not (root/'3-3-C/samples.json').exists():
        raise ValueError('Complete the independent timing series first')
    trial['B']['pin'](10)
    command=read(local/'r66-keys/compare/01-keys66.command.json')
    def source(option):
        return command[command.index(option)+1]
    args=[sys.executable,'-B',str(HERE/'search-native.py'),'--game',source('--game'),
          '--data',source('--data-dir'),'--fixture',source('--fixture'),'--workers','1',
          '--seeds',*map(str,SEEDS),'--count','4','--checkpoint','600','--objective','raid-progress',
          '--method','batch','--search-seed','6629','--defer-native-gc','--update-profile','combined67',
          '--helpers',str(Path(source('--experimental-position-center')).parent),
          '--passive-r40',source('--experimental-passive-scan'),'--query-r51',source('--experimental-status-query'),
          '--pools-r59',str(local/trial['HINT']),'--output',str(root/'search-combined')]
    for flag in ('reader-r49','steps-r54','filters-r58','keys-r66'):
        args.extend(('--'+flag,source('--experimental-'+flag)))
    for name,path in trial['ADD'].items():
        args.extend((name.replace('experimental-',''),str(local/path)))
    assert not (root/'search-combined').exists()
    trial['B']['save'](root/'search.command.json',args)
    subprocess.run(args,check=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    run(p.parse_args().root.resolve(strict=True))
