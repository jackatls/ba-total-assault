"""Compare allocation probe records for the two timed constructor variants."""
from collections import Counter
from pathlib import Path
import subprocess
import sys
from audit_control_series import HERE, read, digest
from audit_digests_r83 import RUN

WORKERS={'old':'2-0-C','current':'0-0-D'}


def run(root):
    B=RUN['B']
    B['pin'](4)
    for label,worker in WORKERS.items():
        folder=root/('alloc-'+label)
        folder.mkdir()
        cmd=read(root/(worker+'.command.json'))
        group='combined67'
        B['save'](folder/'01-combined67.command.json',cmd)
        B['save'](folder/'series.json',dict(jobs=[dict(group=group,rows=read(root/worker/'samples.json'))],
                                           order=[group]))
        subprocess.run([sys.executable,'-B',HERE/'profile-allocation-r47.py','--zig',
                        root.parent/'native-build-tools/ziglang/zig.exe','--arm',group,'--cpu','4',
                        '--baseline',folder,'--out',folder/'counts'],check=True)


def gather(root):
    result=[]
    for i in range(3):
        diff=Counter()
        row={}
        for label,worker in WORKERS.items():
            location=root/('alloc-'+label)/'counts'
            entry=read(location/'summary.json')[i]
            path=location/'diag'/f'run-{i+1:03}'
            r=read(path/'report.json')
            base=read(root/worker/'samples.json')[0]
            assert entry['sha256']==digest(path/'allocation.json')
            assert entry['trace']==base['checkpoints_sha256'] and entry['cpu']==4 and entry['diagnostic']
            assert r['worker_affinity_mask']==16 and r['timing_is_diagnostic']
            assert r['hash_r47']==base['hash_r47'] and r['reused_data']==(i>0)
            e=r['digest_r83']
            if label=='current':
                assert e['mode']=='full' and not e['shadow']
                row['hits']=e['hits']
            else: assert e is None
            details=read(path/'allocation.json')
            assert sum(a['count'] for a in details)==entry['total']
            assert sum(a['bytes'] for a in details)==entry['payload']
            for a in details: diff[a['label']]+=a['count']*(1 if label=='old' else -1)
            row[label]={k:entry[k] for k in ('sha256','trace','warm','total','payload')}
        result.append(dict(row,delta={k:v for k,v in sorted(diff.items()) if v}))
    return result


def verify(records,expected):
    result=[]
    assert len(records)==3
    for i,row in enumerate(records):
        a,b=row['old'],row['current']
        for arm in (a,b):
            assert arm['warm']==(i>0) and arm['trace']==expected and len(arm['sha256'])==64
            assert arm['total']>0 and arm['payload']>0
        n=row['hits']
        assert n>0 and a['total']-b['total']==sum(row['delta'].values())
        assert row['delta']=={'System.Byte[]':3*n,'System.String':n,'YYProject.XXHash.XXHash32':n}
        result.append(dict(objects=a['total']-b['total'],payload=a['payload']-b['payload']))
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    root=Path(sys.argv[1]).resolve()
    run(root)
    print(verify(gather(root),read(root/'0-0-D/samples.json')[0]['checkpoints_sha256']))
