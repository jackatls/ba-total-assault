"""R88 persistent entity store and mutable lifecycles in the R83 worker."""
import argparse
import gzip
import shutil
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


def library(root,mode='fast'):
    return root/(mode+'88.dll')


def command(src,folder,fast=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    cmd[cmd.index('--output')+1]=str(folder)
    if fast is not None:
        cmd[cmd.index('--experimental-entity-traversal')+1]=str(fast)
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
    first=read(base/'0-0-D/samples.json')[0]
    for mode in ('shadow','trace','fast'):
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
            assert r['store_r88']['sha256']==digest(lib)
            assert check(r['digest_r83'])['trace']==read(base/'0-0-D/run-001/report.json')['digest_r83']['trace']
            if mode!='fast':
                current=r['store_r88']
                if mode=='trace':
                    ref=read(root/'shadow'/path.name/'report.json')['store_r88']
                    assert ref['shadow'] and not current['shadow']
                    assert current['phases']==ref['phases']
                print(mode,i,sum(row['rows'] for row in current['phases']),flush=True)
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']


def search(root,base):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    index=cmd.index('--helpers')+1
    src=Path(cmd[index])
    helpers=root/'helpers'
    helpers.mkdir()
    for dll in src.glob('ba-*.dll'):
        name=dll.name
        source=library(root) if name=='ba-entity-traversal.dll' else dll
        shutil.copyfile(source,helpers/name)
        assert digest(helpers/name)==digest(source)
    assert digest(helpers/'ba-entity-traversal.dll')==digest(library(root))
    cmd[index]=str(helpers)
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
                    assert report['store_r88']['sha256']==digest(library(root))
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
    p.add_argument('part',choices=['pilot','series','replay','search'])
    args=p.parse_args()
    root=args.root.resolve()
    base=root.parent/'r83-events'
    if args.part=='pilot':
        pilot(root,base)
    else:
        {'series':series,'replay':replay,'search':search}[args.part](root,base)
