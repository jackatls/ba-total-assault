"""Within-worker R59 sensitivity check. Separate from independent-process timing.
The control restores the original method body before battle construction.
"""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/'benchmark-update-series.py'))
S=runpy.run_path(str(HERE/'summarize-r52.py'))
ORDERS=('A'+'ABBA'*4,'B'+'BAAB'*4)


def run(root,baseline):
    B['pin'](10)
    root.mkdir()
    series=B['read'](baseline/'series.json')
    ref=series['jobs'][0]
    assert ref['group']=='pools59' and series['cpu_index']==10
    cmd=B['read'](baseline/'01-pools59.command.json')
    common=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    jobs=[]
    for j,order in enumerate(ORDERS):
        folder=root/f'pair-{j+1}'
        folder.mkdir()
        for f in HERE.glob('*.py'):
            shutil.copyfile(f,folder/f.name)
        script=folder/'run-battle.py'
        source=script.read_text('utf8')
        anchor="""            from native_pools_r59 import Pools
            marks.reserve = Pools(runtime, args.game, pools_path)
        pools = marks.reserve"""
        assert source.count(anchor)==1
        source=source.replace(anchor,f"""            from native_pools_r59 import Pools, ENTRY, EXTRA
            addresses=[runtime.dll._handle+x for x in [ENTRY]+[r[0] for r in EXTRA]]
            before=[C.string_at(a,14) for a in addresses]
            worker=Pools(runtime, args.game, pools_path)
            after=[C.string_at(a,14) for a in addresses]
            assert all(a!=b for a,b in zip(before,after,strict=True)) and not worker.trace
            runtime.pool_pair=iter({order!r}),addresses,{{'A':before,'B':after}},worker
        from native_update import write_code
        modes,addresses,versions,worker=runtime.pool_pair
        mode59=next(modes)
        for address,code in zip(addresses,versions[mode59],strict=True):
            write_code(address,code)
            assert C.string_at(address,len(code))==code
        marks.reserve=worker if mode59=='B' else None
        pools=marks.reserve""")
        tag='                  pools_r59=pools.report() if pools else None,'
        assert source.count(tag)==1
        source=source.replace(tag,tag+'\n                  pools_pair=mode59,')
        script.write_bytes(source.encode())
        command=cmd[:]
        command[:3]=[sys.executable,'-B',str(script)]
        for key,val in (('--output',str(folder/'runs')),('--repeat',str(len(order)))):
            command[command.index(key)+1]=val
        subprocess.run(command,check=True)
        rows=[]
        pid=None
        for i,arm in enumerate(order):
            path=folder/'runs'/f'run-{i+1:03}'
            report=B['read'](path/'report.json')
            if pid is None: pid=report['worker_pid']
            assert report['worker_pid']==pid and report['pools_pair']==arm
            row=B['sample'](path,common,i)
            for k in ('checkpoints_sha256','inputs_sha256','casts_sha256','marks_r55','steps_r54','query_r51','borrow','filters_r58'):
                assert ref['rows'][0][k]==row[k]
            assert row['pools_r59']==(ref['rows'][0]['pools_r59'] if arm=='B' else None)
            rows.append(dict(row,arm=arm))
        job=dict(order=order,rows=rows,source_sha256=B['digest'](script.read_bytes()))
        S['pack_samples'](job)
        jobs.append(job)
        print(order,[round(r['total_ms'],2) for r in rows],flush=True)
    B['save'](root/'pairs.json',jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    run(args.out.resolve(),args.baseline.resolve())
