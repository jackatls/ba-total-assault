"""Replay a measured marks55 worker with block reservation counters on CPU 8."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--trace',type=Path,required=True)
    args=p.parse_args()
    if not __debug__ or args.out.exists():
        p.error('Assertions and a fresh output are required')
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    order=b['read'](args.baseline/'series.json')['order']
    index=order.index('marks55')+1
    cmd=b['read'](args.baseline/f'{index:02}-marks55.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    for flag,val in [('--repeat','3'),('--output',str(args.out.resolve()))]:
        cmd[cmd.index(flag)+1]=val
    cmd+=['--experimental-reserve-r57',str(args.trace.resolve(strict=True))]
    b['pin'](8)
    subprocess.run(cmd,check=True)
    for i in range(1,4):
        r=b['read'](args.out/f'run-{i:03}/report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
        assert r['reserve_r57']['diagnostic'] and r['marks_r55']['batches']==148
        print(i,json.dumps(r['reserve_r57']))


if __name__=='__main__':
    main()
