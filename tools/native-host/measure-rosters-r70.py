"""Separate, non-timed diagnostics for R69 and R70 workers."""
import argparse
from pathlib import Path
import runpy
import sys
import subprocess

from audit_control_series import HERE, read, digest

B=runpy.run_path(str(HERE/'benchmark-update-series.py'))


def prepare(root):
    common=root/'profiles'
    common.mkdir()
    labels=['reference','rosters']
    for i,(arm,src) in enumerate(zip(labels,('2-0-C','0-0-D'),strict=True)):
        folder=common/arm
        folder.mkdir()
        cmd=read(root/(src+'.command.json'))
        dlls={Path(x).name:digest(Path(x)) for x in cmd if x.lower().endswith('.dll')}
        job=dict(group='combined67',rows=read(root/src/'samples.json'),libraries=dlls)
        B['save'](folder/'series.json',dict(jobs=[job],order=['combined67']))
        B['save'](folder/'01-combined67.command.json',cmd)
        B['save'](common/f'{i+1:02}-{arm}.command.json',cmd)
    B['save'](common/'series.json',dict(order=labels))


def run(root,part):
    common=root/'profiles'
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    def probe(script,src,dst,*flags):
        subprocess.run([sys.executable,'-B',HERE/script,'--baseline',src,'--out',dst,*flags],check=True)
    if part=='both':
        prepare(root)
    if part in ('both','reference','rosters'):
        for name in ('reference','rosters'):
            if part in ('both',name):
                probe('profile-allocation-r47.py',common/name,common/name/'census',
                      '--arm','combined67','--zig',zig,'--frames')
    if part in ('both','cpu'):
        probe('sample-cpu-r45.py',common/'rosters',root/'cpu','--zig',zig,'--repeat','15','--paths')
    if part in ('both','ticks'):
        probe('diagnose-control-r60.py',common,root/'ticks','--arms','reference','rosters')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--part',choices=('both','reference','rosters','cpu','ticks'),default='both')
    args=parser.parse_args()
    if not __debug__: parser.error('Run with assertions enabled')
    run(args.root.resolve(strict=True),args.part)
