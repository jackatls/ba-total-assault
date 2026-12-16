"""Optional R83 allocation diagnostic. Invoke after alloc_digests_r83.py."""
from collections import Counter
from pathlib import Path
import argparse
import json
import subprocess
import sys

from audit_control_series import HERE, read, digest
from audit_digests_r83 import RUN


def run(out):
    local=out.parent
    B=RUN['B']
    B['pin'](4)
    zig=local/'native-build-tools/ziglang/zig.exe'
    dest=out/'census75'
    dest.mkdir()
    dll=dest/'observer.dll'
    subprocess.run([zig,'cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing',
                    '-target','x86_64-windows-gnu','-shared','-DBA_ROSTERS','-DBA_DUE71','-DBA_ROUTE72',
                    '-DBA_IFACE73','-DBA_CENTER74','-DBA_TARGET76','-DBA_CENSUS75',
                    HERE/'native-filters-r58.c',HERE/'native-passive-r75.c','-o',dll],check=True)
    cmd=read(out/'0-0-D.command.json')
    cmd[cmd.index('--experimental-filters-r58')+1]=str(dll)
    ref=read(out/'0-0-D/samples.json')[0]
    ref={k:v for k,v in ref.items() if not k.endswith('_ms')}
    ref['filters_r58']=dict(sha256=digest(dll),diagnostic=False)
    B['save'](dest/'series.json',dict(jobs=[dict(group='combined67',rows=[ref])],order=['combined67']))
    B['save'](dest/'01-combined67.command.json',cmd)
    subprocess.run([sys.executable,'-B',HERE/'profile-allocation-r47.py','--baseline',dest,
                    '--out',dest/'census','--arm','combined67','--zig',zig,'--cpu','4'],check=True)


def measurements(path,i):
    ref=read(path/'summary.json')[i]
    run=path/'diag'/f'run-{i+1:03}'
    r=read(run/'report.json')
    assert ref['diagnostic'] and r['timing_is_diagnostic'] and ref['cpu']==4
    assert r['worker_affinity_mask']==16 and ref['warm']==(i>0)
    assert ref['updates']==7200 and r['accepted_steps']==52
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['hash_r47']['sha256']==digest(path.parent.parent/'fast83.dll')
    assert digest(run/'allocation.json')==ref['sha256']
    counts=Counter()
    for row in read(run/'allocation.json'):
        counts[row['label']]+=row['count']
    assert sum(counts.values())==ref['total']
    return dict(total=ref['total'],trace=ref['trace'],sha256=ref['sha256'],
                stopwatch=counts['System.Diagnostics.Stopwatch'],events=r['digest_r83'],
                filters=r['filters_r58']['sha256'])


def gather(out):
    return [dict(warm=i>0,normal=measurements(out/'alloc-current/counts',i),
                 census=measurements(out/'census75/census',i)) for i in range(3)]


def verify(rows,archive):
    base=read(archive)
    assert len(rows)==3
    for i,row in enumerate(rows):
        a,b=row['normal'],row['census']
        ref=base['allocations'][i]['current']
        assert row['warm']==ref['warm'] and a['total']==ref['total'] and a['sha256']==ref['sha256']
        assert a['filters']==base['eq'][0]['filters_r58']['sha256'] and a['filters']!=b['filters']
        assert a['trace']==b['trace']==ref['trace']
        assert a['events']['trace']==b['events']['trace']==base['eq'][0]['events']['trace']
        assert a['events']['calls']==b['events']['calls']==base['eq'][0]['events']['calls']
        assert a['stopwatch']>0 and b['stopwatch']==int(i==0)
        print(i,a['stopwatch'],b['stopwatch'],a['total']-b['total'])


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--run',action='store_true')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.results:
        root=args.results.resolve(strict=True)
        if args.run: run(root)
        records=gather(root)
        archive=root/'r83-events.json'
        verify(records,archive if archive.exists() else HERE/'evidence/r83-events.json')
        if args.write: args.write.write_bytes((json.dumps(records,indent=1)+'\n').encode())
    else:
        if args.run or args.write: p.error('Supply --results for a new audit')
        verify(read(HERE/'evidence/r83-observer.json'),HERE/'evidence/r83-events.json')
