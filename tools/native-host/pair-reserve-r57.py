"""Within-worker R57 sensitivity check. Separate from independent-process timing.
The control uses the installed reservation entry with its owner window closed.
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
    assert ref['group']=='reserve57' and series['cpu_index']==10
    cmd=B['read'](baseline/'01-reserve57.command.json')
    common=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    jobs=[]
    for j,order in enumerate(ORDERS):
        folder=root/f'pair-{j+1}'
        folder.mkdir()
        for f in HERE.glob('*.py'):
            shutil.copyfile(f,folder/f.name)
        script=folder/'run-battle.py'
        source=script.read_text('utf8')
        anchor='        reserve = marks.reserve'
        assert source.count(anchor)==1
        source=source.replace(anchor,f"""        if not reuse_data:
            runtime.reservation_pair = marks.reserve
            runtime.reservation_order = iter({order!r})
        mode57 = next(runtime.reservation_order)
        marks.reserve = runtime.reservation_pair if mode57=='B' else None
        reserve = marks.reserve""")
        tag='                  reserve_r57=reserve.report() if reserve else None,'
        assert source.count(tag)==1
        source=source.replace(tag,tag+'\n                  reserve_pair=mode57,')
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
            assert report['worker_pid']==pid and report['reserve_pair']==arm
            row=B['sample'](path,common,i)
            for k in ('checkpoints_sha256','inputs_sha256','casts_sha256','marks_r55','steps_r54','query_r51','borrow'):
                assert ref['rows'][0][k]==row[k]
            assert row['reserve_r57']==(ref['rows'][0]['reserve_r57'] if arm=='B' else None)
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
