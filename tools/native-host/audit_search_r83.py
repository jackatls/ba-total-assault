"""Reexecute the same candidate and seed schedule with all digest hits audited."""
from pathlib import Path
import subprocess
import sys

from audit_control_series import HERE, digest, read
from audit_digests_r83 import RUN
from native_digest_r83 import check


def command(root):
    cmd=read(root/'search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    cmd[cmd.index('--output')+1]=str(root/'checked-search')
    cmd[cmd.index('--hash-r47')+1]=str(root/'shadow83.dll')
    return cmd


def gather(root):
    assert command(root)==read(root/'checked-search.command.json')
    rows=[]
    for case in read(RUN['R67']['REF'])['search']:
        key=f"candidate-{case['id']:06}-seed-{case['seed']}"
        path=root/'checked-search'/key
        actual=read(path/'report.json')
        fast=read(root/'search'/key/'report.json')
        assert actual['hash_r47']['sha256']==digest(root/'shadow83.dll')
        assert actual['timing_is_diagnostic'] and actual['worker_affinity_mask']==1024
        assert not actual['original_exe_loaded'] and not actual['unity_player_loaded'] and actual['completed']
        for field in ('casts','inputs','search_program','updates','final','static_r81','reads_r82','stats_r61'):
            assert actual[field]==fast[field],field
        checks={k:digest(path/f) for k,f in [('events','program-events.jsonl'),('states','checkpoints.jsonl')]}
        rows.append(dict(seed=case['seed'],id=case['id'],checks=checks,report=digest(path/'report.json'),
                         sha=actual['hash_r47']['sha256'],events=check(actual['digest_r83'])))
    return rows


def verify(rows,search,sha):
    checked=0
    for a,b in zip(rows,search,strict=True):
        assert a['sha']==sha and a['id']==b['id'] and a['seed']==b['seed']
        assert a['checks']=={k:b['checks'][k] for k in ('events','states')}
        e=check(a['events'])
        assert e['shadow'] and e['mode']=='full' and e['checked']>0
        assert all(e[k]==b['events'][k] for k in ('calls','trace'))
        checked+=e['checked']
    return checked


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    RUN['B']['pin'](10)
    root=Path(sys.argv[1]).resolve()
    RUN['execute'](command(root),root/'checked-search')
    print(sum(row['events']['checked'] for row in gather(root)))
