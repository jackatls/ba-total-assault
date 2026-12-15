"""Replay a measured filters58 worker with batch-local free list counters on CPU 8."""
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
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--trace',type=Path)
    mode.add_argument('--ticks',action='store_true',help='Measure state, Update and PopSnapshot separately')
    args=p.parse_args()
    if not __debug__ or args.out.exists():
        p.error('Assertions and a fresh output are required')
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    order=b['read'](args.baseline/'series.json')['order']
    b['pin'](8)
    if args.ticks:
        args.out.mkdir()
        for arm in ('filters58','pools59'):
            index=order.index(arm)+1
            cmd=b['read'](args.baseline/f'{index:02}-{arm}.command.json')
            cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
            dst=args.out.resolve()/arm
            for flag,val in [('--engine','native-profile'),('--repeat','5'),('--output',str(dst))]:
                cmd[cmd.index(flag)+1]=val
            subprocess.run(cmd,check=True)
            for i in range(1,6):
                r=b['read'](dst/f'run-{i:03}/report.json')
                assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
                assert r['marks_r55']['batches']==148 and r['completed'] and r['updates']==7200
                print(arm,i,json.dumps(r['profile_tsc_buckets']))
        return
    index=order.index('filters58')+1
    cmd=b['read'](args.baseline/f'{index:02}-filters58.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    for flag,val in [('--repeat','3'),('--output',str(args.out.resolve()))]:
        cmd[cmd.index(flag)+1]=val
    cmd+=['--experimental-pools-r59',str(args.trace.resolve(strict=True))]
    subprocess.run(cmd,check=True)
    for i in range(1,4):
        r=b['read'](args.out/f'run-{i:03}/report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
        assert r['pools_r59']['diagnostic'] and r['marks_r55']['batches']==148
        print(i,json.dumps(r['pools_r59']))


if __name__=='__main__':
    main()
