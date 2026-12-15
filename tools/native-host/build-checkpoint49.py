"""Build a CPython extension outside the checkout. Requires Cython 3.1.6 on PYTHONPATH."""
import argparse
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--zig',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    if sys.platform!='win32' or sys.version_info[:2]!=(3,13) or sys.maxsize!=2**63-1:
        p.error('Use Windows CPython 3.13 x64')
    base=Path(sys.base_prefix)
    source=Path(__file__).with_name('checkpoint49.pyx')
    a.out.mkdir(parents=True,exist_ok=True)
    c=a.out/'checkpoint49.c'
    subprocess.run([sys.executable,'-B','-m','cython','-3',source,'-o',c],check=True)
    subprocess.run([a.zig,'cc','-target','x86_64-windows-gnu','-O3','-shared',
                    '-I',base/'include',c,base/'libs/python313.lib','-o',a.out/'checkpoint49.dll'],check=True)
