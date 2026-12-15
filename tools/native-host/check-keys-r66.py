"""Replay a measured control60 worker with native effect-key cross-checks on CPU 8."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--baseline',type=Path)
    mode.add_argument('--replay',type=Path,help='Local R66 replay directory with a completed matrix')
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--trace',type=Path,required=True)
    args=p.parse_args()
    if not __debug__ or args.out.exists():
        p.error('Assertions and a fresh output are required')
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](8)
    if args.replay:
        assert b['read'](args.replay/'evidence.json')['matched']
        args.out.mkdir()
        for case in b['read'](args.replay/'matrix.json')['cases']:
            seed=case['seed']
            if seed==371: continue  # cold and warm cross-checks in --baseline
            cmd=case['commands']['custom']
            cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
            dst=args.out.resolve()/str(seed)
            cmd[cmd.index('--output')+1]=str(dst)
            cmd[cmd.index('--experimental-keys-r66')+1]=str(args.trace.resolve(strict=True))
            subprocess.run(cmd,check=True)
            c=b['read'](dst/'report.json')['keys_r66']
            assert c['diagnostic']
            print(seed,'checks',sum(row['checked'] for row in c['counts'].values()))
        return
    order=b['read'](args.baseline/'series.json')['order']
    index=order.index('control60')+1
    cmd=b['read'](args.baseline/f'{index:02}-control60.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    for flag,val in [('--repeat','3'),('--output',str(args.out.resolve()))]:
        cmd[cmd.index(flag)+1]=val
    cmd+=['--experimental-keys-r66',str(args.trace.resolve(strict=True))]
    subprocess.run(cmd,check=True)
    for i in range(1,4):
        r=b['read'](args.out/f'run-{i:03}/report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
        assert r['keys_r66']['diagnostic'] and r['marks_r55']['batches']==148
        print(i,json.dumps(r['keys_r66']))


if __name__=='__main__':
    main()
