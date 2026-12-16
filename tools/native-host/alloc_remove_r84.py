"""Count boxed entity ID enumerators while keeping unrelated observer effects separate."""
from collections import Counter
from pathlib import Path
import sys
from audit_control_series import read,digest
from alloc_digests_r83 import run, WORKERS

NAME='System.Collections.Generic.List.Enumerator<MX.Logic.BattleEntities.EntityId>'


def gather(root):
    records=[]
    for i in range(3):
        row={}
        diff=Counter()
        for arm,worker in WORKERS.items():
            folder=root/('alloc-'+arm)/'counts'
            path=folder/'diag'/f'run-{i+1:03}'
            ref=read(root/worker/'samples.json')[0]
            rec=read(folder/'summary.json')[i]
            report=read(path/'report.json')
            assert rec['sha256']==digest(path/'allocation.json')
            assert rec['trace']==ref['checkpoints_sha256'] and rec['cpu']==4 and rec['diagnostic']
            assert report['worker_affinity_mask']==16 and report['timing_is_diagnostic']
            assert report['hash_r47']==ref['hash_r47'] and report['reused_data']==(i>0)
            assert report['remove_r84']==(dict(mode='full',variant='fast') if arm=='current' else None)
            details=read(path/'allocation.json')
            assert sum(a['count'] for a in details)==rec['total']
            assert sum(a['bytes'] for a in details)==rec['payload']
            for a in details: diff[a['label']]+=a['count']*(1 if arm=='old' else -1)
            row[arm]=dict(hits=report['digest_r83']['hits'],boxes=sum(a['count'] for a in details if a['label']==NAME),
                          **{k:rec[k] for k in ('sha256','trace','warm','total','payload')})
        records.append(dict(row,delta={k:v for k,v in sorted(diff.items()) if v}))
    return records


def verify(rows,expected):
    result=[]
    assert len(rows)==3
    for i,row in enumerate(rows):
        a,b=row['old'],row['current']
        for arm in (a,b):
            assert arm['warm']==(i>0) and arm['trace']==expected and len(arm['sha256'])==64
            assert arm['total']>0 and arm['payload']>0
        assert a['boxes']==43200 and b['boxes']==int(i==0)
        assert a['total']-b['total']==sum(row['delta'].values())
        boxes=a['boxes']-b['boxes']
        # R83 direct-map collisions depend on process-local metadata placement.
        extra=b['hits']-a['hits']
        allowed={NAME:boxes,'System.Byte[]':3*extra,'System.String':extra,'YYProject.XXHash.XXHash32':extra}
        assert row['delta']=={k:v for k,v in allowed.items() if v}
        result.append(dict(boxes=boxes,objects=a['total']-b['total'],payload=a['payload']-b['payload']))
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    root=Path(sys.argv[1]).resolve()
    run(root)
    print(verify(gather(root),read(root/'0-0-D/samples.json')[0]['checkpoints_sha256']))
