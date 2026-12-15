"""Within-worker R60 sensitivity check. Separate from independent-process timing.
The previous worker uses the same libraries. Only its control scope varies.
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


def run(root,baseline,collect=False):
    if not collect:
        B['pin'](10)
        root.mkdir()
    elif not root.is_dir() or (root/'pairs.json').exists():
        raise ValueError('Collect requires complete raw workers and no existing summary')
    series=B['read'](baseline/'series.json')
    ref=series['jobs'][0]
    assert ref['group']=='control60' and series['cpu_index']==10
    cmd=B['read'](baseline/'01-control60.command.json')
    common=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    jobs=[]
    for j,order in enumerate(ORDERS):
        folder=root/f'pair-{j+1}'
        if not collect:
            folder.mkdir()
            for f in HERE.glob('*.py'):
                shutil.copyfile(f,folder/f.name)
        script=folder/'run-battle.py'
        source=(HERE/'run-battle.py').read_text('utf8')
        anchor='            runtime = worker(args, runtime)'
        assert source.count(anchor)==1
        source=source.replace(anchor,f"            args.experimental_control_r60={order!r}[index]=='B'\n"+anchor)
        if not collect:
            script.write_bytes(source.encode())
        assert script.read_bytes()==source.encode()
        command=cmd[:]
        command[:3]=[sys.executable,'-B',str(script)]
        for key,val in (('--output',str(folder/'runs')),('--repeat',str(len(order)))):
            command[command.index(key)+1]=val
        if not collect:
            subprocess.run(command,check=True)
        assert len(list((folder/'runs').glob('run-*/report.json')))==len(order)
        rows=[]
        pid=None
        for i,arm in enumerate(order):
            path=folder/'runs'/f'run-{i+1:03}'
            report=B['read'](path/'report.json')
            if pid is None: pid=report['worker_pid']
            assert report['worker_pid']==pid and bool(report['control_r60'])==(arm=='B')
            row=B['sample'](path,common,i)
            for k in ('checkpoints_sha256','inputs_sha256','casts_sha256','marks_r55','steps_r54','query_r51','borrow','filters_r58','pools_r59'):
                assert ref['rows'][0][k]==row[k]
            assert row.get('control_r60')==(ref['rows'][0]['control_r60'] if arm=='B' else None)
            # A has no control_r60 key in the version-neutral benchmark.
            # Keep the paired row schema identical in both starting orders.
            rows.append(dict(row,arm=arm,control_r60=row.get('control_r60')))
        job=dict(order=order,rows=rows,source_sha256=B['digest'](script.read_bytes()))
        S['pack_samples'](job)
        jobs.append(job)
        print(order,[round(r['total_ms'],2) for r in rows],flush=True)
    B['save'](root/'pairs.json',jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    run(args.out.resolve(),args.baseline.resolve(),args.collect)
