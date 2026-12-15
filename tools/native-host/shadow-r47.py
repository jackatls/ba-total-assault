"""Run a diagnostic that recomputes all R47 lookup hits through the original."""
from pathlib import Path
import argparse
import runpy
import subprocess
import sys


HERE = Path(__file__).resolve().parent
B = runpy.run_path(str(HERE / 'benchmark-update-series.py'))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True)
    args=p.parse_args()
    root=args.root.resolve()
    cmd=B['read'](root/'compare/01-hash47.command.json')
    cmd[cmd.index('--output')+1]=str(root/'shadow')
    cmd[cmd.index('--repeat')+1]='2'
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    B['pin'](8)
    subprocess.run(cmd+['--experimental-hash-shadow'],check=True)
    for i in [1,2]:
        r=B['read'](root/'shadow'/('run-%03d'%i)/'report.json')
        memo=r['hash_r47']
        assert r['timing_is_diagnostic'] and memo['shadow'] and memo['checked']>0 and not memo['mismatches']
        print(i,memo)


if __name__=='__main__':
    main()
