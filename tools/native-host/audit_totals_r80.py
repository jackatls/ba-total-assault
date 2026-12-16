"""Count immediate and batched writes in a separate, non-timing R80 worker."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess

from audit_control_series import HERE, read, digest

RUN=runpy.run_path(str(HERE/'run-totals-r80.py'))
PAIR=runpy.run_path(str(HERE/'pair-totals-r80.py'))
ORDER='AABBA'+'BAAB'


def sources():
    src=PAIR['prepare']((HERE/'run-battle.py').read_text('utf8'),ORDER)
    binding=(HERE/'native_pools_r59.py').read_text('utf8').replace('ba_bind_pools59','ba_bind_compare80')
    anchor='        pools = marks.reserve'
    end="    report = dict(engine='original GameAssembly in standalone Python process', loop=args.engine,"
    timing="                  timing_is_diagnostic=args.engine == 'native-profile'"
    assert all(src.count(x)==1 for x in (anchor,end,timing))
    src=src.replace(anchor,anchor+"""
        from native_reserve_r57 import LAYOUT as offsets80
        total80=C.c_uint64.from_address(runtime.dll._handle+offsets80[6])
        start80=total80.value""")
    src=src.replace(end,"""    delta80=total80.value-start80
    counters80=(C.c_uint64*5)()
    audit80=pools.lib.ba_audit80
    audit80.argtypes,audit80.restype=[C.POINTER(C.c_uint64)],C.c_int
    if not audit80(counters80): raise RuntimeError('Unsettled R80 counts')
"""+end+"""
                  objects80=[mode70,delta80,*counters80],""")
    return {'native_pools_r59.py':binding,'run-battle.py':src.replace(timing,'                  timing_is_diagnostic=bool(counters80)')}


def gather(root):
    work=root/'audit'
    for name,s in sources().items():
        assert (work/name).read_bytes()==s.encode()
    lib=digest(work/'counts.dll')
    rows=[]
    pid=None
    for i,mode in enumerate(ORDER):
        d=work/'runs'/f'run-{i+1:03}'
        r=read(d/'report.json')
        if not i: pid=r['worker_pid']
        assert r['worker_pid']==pid and r['worker_affinity_mask']==256 and r['reused_data']==bool(i)
        assert r['completed'] and r['timing_is_diagnostic'] and r['updates']==7200
        assert r['accepted_steps']==52 and r['pools_r59']['sha256']==lib
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        rows.append(dict(counts=r['objects80'],report=digest(d/'report.json'),windows=r['pools_r59']['windows']))
    return dict(lib=lib,rows=rows)


def launch(root):
    RUN['B']['pin'](8)
    folder=root/'audit'
    folder.mkdir()
    lib=folder/'counts.dll'
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                    '-target','x86_64-windows-gnu','-shared','-DBA_TOTALS_R80','-DBA_PREFETCH_R65',
                    '-DBA_COUNT_R80','-Dba_bind_pools59=ba_bind_compare80',HERE/'native-pools-r59.c','-o',lib],check=True)
    for file in HERE.glob('*.py'):
        shutil.copyfile(file,folder/file.name)
    for name,s in sources().items():
        (folder/name).write_bytes(s.encode())
    cmd=RUN['command'](root/'0-0-D.command.json',folder/'runs',lib)
    cmd[2]=str(folder/'run-battle.py')
    cmd[cmd.index('--repeat')+1]=str(len(ORDER))
    RUN['execute'](cmd,folder/'runs')
    print([r['counts'] for r in gather(root)['rows']])


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    launch(p.parse_args().root.resolve())
