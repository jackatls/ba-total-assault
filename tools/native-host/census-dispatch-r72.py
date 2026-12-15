"""Measure R72 only inside the isolated R47 read-only allocation recorder."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

from audit_control_series import HERE,read,digest

B=runpy.run_path(str(HERE/'benchmark-update-series.py'))


def run(root,zig):
    B['pin'](8)
    dest=root/'observer'
    dest.mkdir()
    for name in ('native-filters-r58.c','native-rosters-r70.h','native-due-r71.h'):
        shutil.copyfile(HERE/name,dest/name)
    source=(HERE/'native-dispatch-r72.h').read_text(encoding='utf8')
    guard='return in71() && !(game[0xe1d5ca0]&0x80);'
    assert source.count(guard)==1
    # R47 enables the allocation bit only during a traced batch. Its observer
    # appends to a private array and cannot execute a gameplay callback.
    source=source.replace(guard,'return in71() && (game[0xe1d5ca0]&0x80);')
    source+='\nAPI int ba_only_census72(void) { return 1; }\n'
    (dest/'native-dispatch-r72.h').write_bytes(source.encode())
    dll=dest/'observer.dll'
    subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                    '-target','x86_64-windows-gnu','-shared','-DBA_ROSTERS','-DBA_DUE71','-DBA_ROUTE72',
                    dest/'native-filters-r58.c','-o',dll],check=True)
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
