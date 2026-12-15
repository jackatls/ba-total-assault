"""Measure R76 only inside the isolated R47 read-only allocation recorder."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE,read,digest

B=runpy.run_path(str(HERE/'benchmark-update-series.py'))


def run(root,zig):
    B['pin'](8)
    dest=root/'observer'
    dest.mkdir()
    # The special build requires both a live R55 window and an allocation
    # observer. R72 and R75 stay unchanged on both sides of this comparison.
    dll=dest/'observer.dll'
    subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                    '-target','x86_64-windows-gnu','-shared','-DBA_ROSTERS','-DBA_DUE71','-DBA_ROUTE72',
                    '-DBA_IFACE73','-DBA_CENTER74','-DBA_TARGET76','-DBA_CENSUS76',
                    HERE/'native-filters-r58.c',HERE/'native-passive-r75.c','-o',dll],check=True)
    cmd=read(root/'0-0-D.command.json')
    cmd[cmd.index('--experimental-filters-r58')+1]=str(dll)
    ref=read(root/'0-0-D/samples.json')[0]
    assert ref['filters_r58']['sha256']==digest(root/'live/filters58.dll')
    # This is a reference token for profile-allocation-r47, never a timing row.
    ref={k:v for k,v in ref.items() if not k.endswith('_ms')}
    ref['filters_r58']=dict(sha256=digest(dll),diagnostic=False)
    B['save'](dest/'series.json',dict(jobs=[dict(group='combined67',rows=[ref])],order=['combined67']))
    B['save'](dest/'01-combined67.command.json',cmd)
    subprocess.run([sys.executable,'-B',HERE/'profile-allocation-r47.py','--baseline',dest,
                    '--out',dest/'census','--arm','combined67','--zig',zig,'--frames'],check=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    if not __debug__: p.error('Assertions required')
    root=p.parse_args().root.resolve(strict=True)
    run(root,root.parent/'native-build-tools/ziglang/zig.exe')
