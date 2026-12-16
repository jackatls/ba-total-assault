"""Outer entity path costs in the R83 and R88 workers. Nested methods overlap."""
from collections import Counter
import argparse
from pathlib import Path
import profile_sets_r79 as profile
from audit_control_series import read

# Use the same outer native boundary on both sides, including the new helper.
# Do not use Character.Update as the root: R88 no longer enters that method.
GROUPS88={
    'entity':{'0x1403010'},
    'effect':{'0x13feec0'},
    'character':{'0x14012c0'},
    'target':{'0x131dee0','0x131dd90'},
    'aura':{'0x1334a70'},
    'projectile':{'0x137bcd0'},
    'item_work':{'0x12ce590','0x12cefe0'},
    'spawn':{'0x134fa70','0x13506b0','0x134ff10','0x134f440'},
    'behaviour':{'0x159dd80'},
    'passive':{'0x12db220'},
    'status':{'0x1302c30'},
}


def gather(root,label,lib=None):
    rows=profile.gather(root,work=root,label=label)
    profile.verify(rows)
    for j,row in enumerate(rows,1):
        folder=root/('cpu'+label)/'diag'/f'run-{j:03}'
        r=read(folder/'report.json')
        assert r['worker_affinity_mask']==256 and r['timing_is_diagnostic']
        if lib:
            assert r['store_r88']==dict(mode=2,diagnostic=False,sha256=lib)
        else: assert not r.get('store_r88')
        c=Counter()
        for mod,pc,stack,n in read(folder/'cpu-paths.json'):
            c['total']+=n
            group=set(stack)
            entity='0x1403010' in group
            if mod=='ba-entity-traversal.dll': c['helper']+=n
            for k,methods in GROUPS88.items():
                if methods&group:
                    c[k]+=n
                    if entity and k!='entity': c['inside_'+k]+=n
        assert c['total']==row['counts']['total']
        row['counts']=dict(c)
    return rows


def verify(rows,previous=None):
    assert len(rows)==15
    merged=Counter()
    for j,r in enumerate(rows):
        c=r['counts']
        assert len(bytes.fromhex(r['paths']))==32
        assert 0<c['entity']<=c['total']
        if previous:
            prev=previous[j]
            assert prev['paths']==r['paths'] and prev['counts']['total']==c['total']
            assert prev['counts']['entities']==c['entity']
        for key,v in c.items():
            assert type(v) is int and 0<=v<=c['total']
            if key.startswith('inside_'):
                assert v<=min(c['entity'],c[key[7:]])
        if j: merged.update(c)
    assert merged['helper'] and merged['entity'] and merged['inside_target']
    return dict(merged)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    root=p.parse_args().root.resolve(strict=True)
    # The R50 unwinder pre-indexes this exact filename. Verify the alias
    # against the original bytes before loading the worker.
    profile.run(root,work=root,label='88b',aliases=(('entity-traversal','ba-entity-traversal.dll'),))
