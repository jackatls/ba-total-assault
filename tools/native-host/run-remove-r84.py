"""R84 native value enumeration in the R83 worker."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest
from native_digest_r83 import check

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


def command(src,folder,fast=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    cmd[cmd.index('--output')+1]=str(folder)
    if fast is not None:
        cmd[cmd.index('--experimental-hash-r47')+1]=str(fast)
    return cmd


def launch(src,folder,fast=None):
    cmd=command(src,folder,fast)
    execute(cmd,folder)


def execute(cmd,folder):
    assert not folder.exists()
    B['save'](folder.with_suffix('.command.json'),cmd)
    with folder.with_suffix('.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def pilot(root,base):
    B['pin'](8)
    root.mkdir(exist_ok=True)
    first=read(base/'0-0-D/samples.json')[0]
    for mode in ('trace','control','fast'):
        lib=root/(mode+'84.dll')
        dst=root/mode
        cmd=command(base/'0-0-D.command.json',dst,lib)
        cmd[cmd.index('--repeat')+1]='3'
        execute(cmd,dst)
        for i in range(1,4):
            path=dst/f'run-{i:03}'
            r=read(path/'report.json')
            assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
            assert r['timing_is_diagnostic']==(mode!='fast')
            assert r['hash_r47']['sha256']==digest(lib)
            v=r['remove_r84']
            print(mode,v,flush=True)
            assert v['variant']==mode and v['mode']=='full'
            assert check(r['digest_r83'])['trace']==read(base/'0-0-D/run-001/report.json')['digest_r83']['trace']
            if mode=='trace': assert v['walked']>=43199
            if mode=='control':
                assert v['walked']==0
                with gzip.open(root/'trace'/path.name/'queues84.bin.gz') as f: expected=f.read()
                with gzip.open(path/'queues84.bin.gz') as f: assert f.read()==expected
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']



def search(root,base):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--hash-r47')+1]=str(root/'fast84.dll')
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
        launch(base/'replay'/(seed+'.command.json'),dest/seed,root/'fast84.dll')
        R67['trace'](dest/seed,case)


def series(root,base):
    B['pin'](10)
    first=read(base/'0-0-D/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            cmd=command(base/(src+'.command.json'),worker,root/'fast84.dll' if arm=='D' else None)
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
                    assert report['remove_r84']==dict(mode='full',variant='fast')
                    assert check(report['digest_r83'])['hits']>0 and not report['timing_is_diagnostic']
                elif arm=='C':
                    assert report['remove_r84'] is None and check(report['digest_r83'])['hits']>0
                else:
                    assert report['remove_r84'] is report['digest_r83'] is None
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
    p.add_argument('part',choices=['pilot','series','replay','search'])
    args=p.parse_args()
    root=args.root.resolve()
    base=root.parent/'r83-events'
    if args.part=='pilot':
        pilot(root,base)
    else:
        {'series':series,'replay':replay,'search':search}[args.part](root,base)
