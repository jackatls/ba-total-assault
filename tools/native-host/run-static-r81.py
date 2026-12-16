"""R81 inline generic static read barriers on R79b."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read
from native_static_r81 import signature

R67=runpy.run_path(str(HERE/'run-combined-r67.py'))
B=R67['B']
ORDERS=('DAAD','ADDA','CDDC','DCCD')


R80=runpy.run_path(str(HERE/'run-totals-r80.py'))


def command(src,folder,mode=None):
    cmd=R80['command'](src,folder)
    if mode:
        cmd.extend(['--experimental-static-r81',mode])
    return cmd


def launch(src,folder,mode=None):
    R80['execute'](command(src,folder,mode),folder)


def pilot(root,base,mode):
    B['pin'](8)
    root.mkdir(exist_ok=True)
    first=read(base/'0-0-D/samples.json')[0]
    dst=root/mode
    cmd=command(base/'0-0-D.command.json',dst,mode)
    cmd[cmd.index('--repeat')+1]='3'
    R80['execute'](cmd,dst)
    for i in range(1,4):
        path=dst/f'run-{i:03}'
        r=read(path/'report.json')
        assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
        assert not r['timing_is_diagnostic'] and r['static_r81']==signature(mode)
        with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==first['checkpoints_sha256']
    print(mode,r['static_r81'],flush=True)


def search(root,base,mode):
    B['pin'](10)
    cmd=read(base/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    dest=root/'search'
    cmd[cmd.index('--output')+1]=str(dest)
    cmd.extend(['--static-r81',mode])
    assert not dest.exists()
    B['save'](root/'search.command.json',cmd)
    with (root/'search.log').open('xb') as f:
        subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)


def replay(root,base,mode):
    B['pin'](6)
    dest=root/'replay'
    dest.mkdir()
    for case in read(R67['REF'])['eq']['cases']:
        seed=str(case['seed'])
        launch(base/'replay'/(seed+'.command.json'),dest/seed,mode)
        R67['trace'](dest/seed,case)


def series(root,base,mode):
    B['pin'](10)
    first=read(base/'0-0-D/samples.json')[0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            worker=root/f'{i}-{j}-{arm}'
            src='0-1-A' if arm=='A' else '0-0-D'
            launch(base/(src+'.command.json'),worker,mode if arm=='D' else None)
            rows=[]
            for n in range(7):
                d=worker/f'run-{n+1:03}'
                report=read(d/'report.json')
                assert report['static_r81']==(signature(mode) if arm=='D' else None)
                sample=B['sample'](d,R67['COMMON'],n)
                assert all(sample[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                rows.append(sample)
            B['save'](worker/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('part',choices=['pilot','series','replay','search'])
    p.add_argument('--mode',choices=['inline','stack'],default='stack')
    args=p.parse_args()
    root=args.root.resolve()
    base=root.parent/'r79-locality/second'
    {'pilot':pilot,'series':series,'replay':replay,'search':search}[args.part](root,base,args.mode)
