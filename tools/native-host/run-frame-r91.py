"""R91 whole battle scheduler. Reuse the pinned R83 inputs and worker runner."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest
from native_digest_r83 import check

R89=runpy.run_path(str(HERE/'run-lists-r89.py'))
B,R67,command,execute,launch,ORDERS=(R89[k] for k in ('B','R67','command','execute','launch','ORDERS'))


def library(root,mode='fast'):
    return root/(mode+'91.dll')


def prepare(source,order,case='pair'):
    if case!='pair': raise ValueError('Unknown R91 pair')
    anchor='        frame91.idle()'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
    if not hasattr(runtime,'pair91'): runtime.pair91=iter({order!r})
    mode70=next(runtime.pair91)
    frame91.select(int(mode70=='B'))""")


def pair(root,base):
    P=runpy.run_path(str(HERE/'pair-rosters-r70.py'))
    P['run'](root/'pair',root,False,prepare=prepare)


def pilot(root,base):
    B['pin'](8)
    first=read(base/'0-0-D/samples.json')[0]
    for mode in ('trace','fast'):
        lib=library(root,mode)
        dst=root/mode
        cmd=command(base/'0-0-D.command.json',dst,lib)
        cmd[cmd.index('--repeat')+1]='3'
        execute(cmd,dst)
        for i in range(1,4):
            path=dst/f'run-{i:03}'
            r=read(path/'report.json')
            assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
            assert r['timing_is_diagnostic']==(mode!='fast')
            assert r['frame_r91']['sha256']==digest(lib)
            assert check(r['digest_r83'])['trace']==read(base/'0-0-D/run-001/report.json')['digest_r83']['trace']
            assert r['frame_r91']['frames']==7200
            print(mode,i,r['frame_r91']['frames'],flush=True)
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']


def search(root,base):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--hash-r47')+1]=str(root/'fast91.dll')
    assert not dest.exists()
    B['save'](root/'search.command.json',cmd)
    with (root/'search.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def replay(root,base):
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in read(R67['REF'])['eq']['cases']:
        seed=str(case['seed'])
        launch(base/'replay'/(seed+'.command.json'),dest/seed,library(root))
        R67['trace'](dest/seed,case)


def series(root,base):
    B['pin'](10)
    first=read(base/'0-0-D/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            cmd=command(base/(src+'.command.json'),worker,library(root) if arm=='D' else None)
            if worker.exists():
                assert read(worker.with_suffix('.command.json'))==cmd
                assert len(list(worker.glob('run-*/report.json')))==7
            else:
                execute(cmd,worker)
            rows=[]
            for n in range(7):
                d=worker/f'run-{n+1:03}'
                report=read(d/'report.json')
                if arm=='D':
                    assert report['frame_r91']['sha256']==digest(library(root))
                    assert check(report['digest_r83'])['hits']>0 and not report['timing_is_diagnostic']
                elif arm=='C':
                    assert report['keys_r85'] is None and check(report['digest_r83'])['hits']>0
                else:
                    assert report['keys_r85'] is report['digest_r83'] is None
                sample=B['sample'](d,R67['COMMON'],n)
                assert all(sample[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                rows.append(sample)
            if (worker/'samples.json').exists():
                assert read(worker/'samples.json')==rows
            else:
                B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('part',choices=['pilot','series','replay','search','pair'])
    args=p.parse_args()
    root=args.root.resolve()
    base=root.parent/'r83-events'
    if args.part=='pilot':
        pilot(root,base)
    else:
        {'pair':pair,'series':series,'replay':replay,'search':search}[args.part](root,base)
