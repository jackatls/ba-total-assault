"""Isolate three groups of native interface sites on balanced, reversed workers."""
import argparse
from collections import defaultdict
from pathlib import Path
import runpy
import statistics

from audit_control_series import HERE,TOKEN,stats

PAIR=runpy.run_path(str(HERE/'pair-interface-r73.py'))
R67=runpy.run_path(str(HERE/'summarize-r67.py'))
ARMS='ABCDE'
# Each option occupies each position exactly once per process.
ORDER=''.join(ARMS[i:]+ARMS[:i] for i in range(5))
ORDERS=('A'+ORDER,'B'+ORDER[::-1])


def prepare(source,order):
    source=PAIR['prepare'](source,order)
    anchor='    modes,regions,variants=runtime.pair73'
    assert source.count(anchor)==1
    return source.replace(anchor,"""        from native_interface_r73 import GROUP
        banks=runtime.pair73[2]
        for mode,groups in [('C',(0,)),('D',(4,)),('E',(1,2,3))]:
            banks[mode]=tuple(fast if group in groups else normal
                              for group,normal,fast in zip(GROUP,before,after,strict=True))
"""+anchor)


def verify(data,trial):
    orders=ORDERS
    prev,pinned=R67['reference']()
    timer=trial['jobs'][0]['constants']['steps_r54']
    enabled=dict(sha256=trial['helpers']['fast'],diagnostic=False)
    baseline=R67['samples'](prev['series']['compare']['jobs'][0])
    assert not baseline[0]['warm'] and all(r['warm'] for r in baseline[1:])
    assert len({r['released_roots'] for r in baseline[1:]})==1
    warm=defaultdict(list)
    blocks=[]
    cold=[]
    for job,order in zip(data,orders,strict=True):
        assert len(job['source_sha256'])==64 and order==job['order']
        rows=R67['samples'](job)
        for i,(row,arm) in enumerate(zip(rows,order,strict=True)):
            assert row['arm']==arm and row['worker_mask']==1024 and row['standalone']
            assert row['warm']==bool(i) and row['updates']==7200
            assert row['frames_logged']==13 and row['accepted']==52
            assert row['steps_r54']==timer and row['filters_r58']==enabled
            # Released observation roots are per run and differ on first use.
            expected=baseline[int(bool(i))]
            for k in (*TOKEN,'query_r51','borrow','control_r60','marks_r55','released_roots'):
                assert row[k]==expected[k],k
            R67['check_stack'](row,pinned,expected['pools_r59'])
            assert min(row['gc_ms'],row['host_compute_ms'])>0
            assert row['observed_ms']>=row['host_compute_ms']
            assert abs(row['total_ms']-row['gc_ms']-row['observed_ms'])<1e-6
            if i: warm[arm].append(row)
            else: cold.append([arm,round(row['total_ms'],4)])
        for i in range(1,len(order),5):
            block={row['arm']:row['total_ms'] for row in rows[i:i+5]}
            assert set(block)==set(ARMS)
            blocks.append({k:round(block['A']-ms,4) for k,ms in block.items()})
    assert len(blocks)==10 and all(len(warm[k])==10 for k in ARMS)
    effects={}
    for k in ARMS:
        delta=[row[k] for row in blocks]
        effects[k]=dict(median=round(statistics.median(delta),4),wins=sum(v>0 for v in delta),
                        forward=statistics.median(delta[:5]),reverse=statistics.median(delta[5:]))
    return dict(warm={k:stats(v) for k,v in warm.items()},cold=cold,blocks=blocks,effects=effects)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--collect',action='store_true')
    if not __debug__: p.error('Assertions required')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    # runpy gives this isolated process its own copy of the R70 harness.
    run=PAIR['P']['run']
    run.__globals__['ORDERS']=ORDERS
    run(root/'groups73',root,args.collect,prepare=prepare)
