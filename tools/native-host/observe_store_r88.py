"""Measure consecutive clock continuity even when the tree revision changed."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
from audit_control_series import HERE, read, digest

R=runpy.run_path(str(HERE/'run-store-r88.py'))


def verify(history,phases):
    assert set(history)=={'passive','item'}
    for kind,v in history.items():
        assert set(v)=={'first','seen','retained','rebound','duplicate','gap','overflow','changed'}
        assert all(type(n) is int and n>=0 for n in v.values())
        assert v['seen']==sum(row[kind] for row in phases[:9])
        assert v['seen']==sum(v[k] for k in ('first','duplicate','gap','retained','rebound','overflow'))
        assert v['changed']<=v['retained']+v['rebound'] and v['overflow']==0
    return history


def run(root,launch):
    R['B']['pin'](3)
    stage=root/'history'
    dll=root/'history88.dll'
    results=[]
    cmd=R['command'](root/'trace.command.json',stage,dll)
    if launch: R['execute'](cmd,stage)
    assert cmd==read(stage.with_suffix('.command.json'))
    for i in range(1,4):
        folder=stage/f'run-{i:03}'
        ref=root/'trace'/folder.name
        r=read(folder/'report.json')
        assert r['completed'] and r['updates']==7200 and r['timing_is_diagnostic']
        assert r['worker_affinity_mask']==8 and r['accepted_steps']==52
        a=r['store_r88']
        assert a['sha256']==digest(dll) and a['phases']==read(ref/'report.json')['store_r88']['phases']
        assert r['casts']==read(ref/'report.json')['casts'] and digest(folder/'inputs.jsonl')==digest(ref/'inputs.jsonl')
        with gzip.open(folder/'checkpoints.jsonl.gz') as f, gzip.open(ref/'checkpoints.jsonl.gz') as g:
            assert hashlib.file_digest(f,'sha256').digest()==hashlib.file_digest(g,'sha256').digest()
        results.append(dict(history=verify(a['history'],a['phases']),report=digest(folder/'report.json')))
    return dict(library=digest(dll),runs=results)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,required=True)
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.results.resolve(),not args.check),indent=1))
