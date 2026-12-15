"""Run the native, fused and deliberately interrupted coroutine paths.
The instrumented library records the same cleanup boundaries in all arms.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/'benchmark-update-series.py'))
read=B['read']
ARMS=('handoff','base','fast')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(root,baseline):
    ref=read(baseline/'series.json')['jobs'][0]['rows'][0]
    results={}
    for group in ARMS:
        library=root/('handoff54.dll' if group=='handoff' else 'trace54.dll')
        rows=[]
        for i in range(1,4):
            p=root/('trace-'+group)/f'run-{i:03}'
            report=read(p/'report.json')
            assert report['completed'] and report['timing_is_diagnostic'] and report['worker_affinity_mask']==256
            assert report['updates']==7200 and report['accepted_steps']==52 and report['reused_data']==(i>1)
            assert not report['original_exe_loaded'] and not report['unity_player_loaded']
            assert report['query_r51']==ref['query_r51'] and report['borrowed_checkpoint']==ref['borrow']
            node=report['update_optimization']
            while node and node['name']!='native_coroutine_cleanup':
                node=node.get('other_optimizations')
            assert node and node['helper_sha256']==digest(library)
            assert report['steps_r54']==(None if group=='base' else dict(sha256=digest(library),diagnostic=True))
            trace=report['steps_trace_r54']
            with gzip.open(p/'checkpoints.jsonl.gz','rb') as stream:
                state=hashlib.file_digest(stream,'sha256').hexdigest()
            token=[state,digest(p/'inputs.jsonl'),hashlib.sha256(json.dumps(report['casts'],sort_keys=True).encode()).hexdigest()]
            assert token==[ref[k+'_sha256'] for k in ('checkpoints','inputs','casts')]
            file='coroutine-boundaries.bin'
            assert trace['digest']==digest(p/file) and (p/file).stat().st_size==8*trace['boundaries']
            assert (p/file).read_bytes()==(root/'trace-base'/p.name/file).read_bytes()
            rows.append(dict(warm=i>1,token=token,library=digest(library),report=digest(p/'report.json'),**trace))
        results[group]=rows
    return results


def main():
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--baseline',type=Path,required=True,help='R52 isolate2 directory, joint51 first')
    parser.add_argument('--audit-only',action='store_true')
    args=parser.parse_args()
    root=args.root.resolve(strict=True)
    assert read(args.baseline/'series.json')['order'][0]=='joint51'
    if not args.audit_only:
        B['pin'](8)
        for group in ARMS:
            cmd=read(args.baseline/'01-joint51.command.json')
            cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
            dll=root/('handoff54.dll' if group=='handoff' else 'trace54.dll')
            for key,value in [('--repeat',3),('--output',root/('trace-'+group)),('--experimental-coroutine-cleanup',dll)]:
                cmd[cmd.index(key)+1]=str(value)
            if group!='base': cmd+=['--experimental-steps-r54',str(dll)]
            subprocess.run(cmd,check=True)
    data=collect(root,args.baseline)
    B['save'](root/'traces.json',data)
    for group,rows in data.items():
        print(group,len(rows),rows[-1]['boundaries'],rows[-1]['steps'])


if __name__=='__main__':
    main()
