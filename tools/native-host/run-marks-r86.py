"""R86 writes and R87 data-oriented timer blocks in the R83 worker."""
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


def library(root,mode='fast'):
    result,=[root/(mode+rev+'.dll') for rev in ('86','87') if (root/('fast'+rev+'.dll')).is_file()]
    return result


def command(src,folder,fast=None):
    cmd=read(src)
    cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
    cmd[cmd.index('--output')+1]=str(folder)
    if fast is not None:
        cmd[cmd.index('--experimental-steps-r54')+1]=str(fast)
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
        if mode!='fast':
            cmd[cmd.index('--experimental-coroutine-cleanup')+1]=str(lib)
        execute(cmd,dst)
        for i in range(1,4):
            path=dst/f'run-{i:03}'
            r=read(path/'report.json')
            assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
            assert r['timing_is_diagnostic']==(mode!='fast')
            assert r['steps_r54']['sha256']==digest(lib)
            assert check(r['digest_r83'])['trace']==read(base/'0-0-D/run-001/report.json')['digest_r83']['trace']
            if mode!='fast':
                c=r['steps_r54']['chains']
                print(mode,c,flush=True)
                assert 0<c['repeated86']<=c['counts']['late']
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
                assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']
    check_modes=runpy.run_path(str(HERE/'run-chains-r77.py'))['check_modes']
    for n in range(1,4):
        check_modes(root/'shadow'/f'run-{n:03}',root/'trace'/f'run-{n:03}')


def search(root,base):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--steps-r54')+1]=str(library(root))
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
                    assert report['steps_r54']['sha256']==digest(library(root))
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
