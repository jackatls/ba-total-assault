"""Find repeated visits in complete records and retain the raw site table."""
import argparse
from collections import Counter
import ctypes as C
from pathlib import Path
import runpy

from audit_control_series import HERE, read, digest
from native_lists_r89 import OPS, check

COLUMNS='calls sizes empty single outside different equal equal_size same_nonempty'.split()
READS=('open','box','move','item')


def collect(fn,result):
    width=len(COLUMNS)+1
    data=(C.c_uint64*(4096*width))()
    fn.argtypes,fn.restype=[C.POINTER(C.c_uint64),C.c_size_t],C.c_int
    if fn(data,len(data))!=1: raise ValueError('Cannot read R89 source table')
    rows=[]
    for i in range(0,len(data),width):
        key=data[i]
        if not key: continue
        assert 0<key>>32<=len(OPS)
        rows.append([OPS[(key>>32)-1],hex(key&0xffffffff),*data[i+1:i+width]])
    rows.sort()
    verify(rows,result)
    return rows


def verify(rows,result):
    check(result)
    unique=set()
    sums={op:Counter() for op in OPS}
    for op,pc,*values in rows:
        assert op in sums and 0<=int(pc,16)<0xef5a000 and pc==hex(int(pc,16))
        assert (op,pc) not in unique
        unique.add((op,pc))
        assert all(type(x) is int and 0<=x<2**64 for x in values)
        calls,size,empty,one,outside,diff,equal,total,same=values
        assert calls>0 and empty+one<=calls and size>=one+2*(calls-empty-one)
        assert outside+diff+equal<=calls and same<=equal and equal-same<=empty
        assert same<=total<=min(size,32*same)
        if op not in READS: assert not any(values[4:])
        sums[op].update(dict(zip(COLUMNS,values,strict=True)))
    for op,c in sums.items():
        assert c['calls']==result['counts'][op]['started'] and c['sizes']==result['counts'][op]['sizes']
    return dict(sums)


def run(root,launch):
    runner=runpy.run_path(str(HERE/'run-lists-r89.py'))
    lib=root/'sources89.dll'
    folder=root/'sources'
    cmd=runner['command'](root.parent/'r83-events/0-0-D.command.json',folder,lib)
    cmd[cmd.index('--repeat')+1]='3'
    if launch:
        runner['B']['pin'](8)
        runner['execute'](cmd,folder)
    assert read(folder.with_suffix('.command.json'))==cmd
    runs=[]
    for i in range(1,4):
        d=folder/f'run-{i:03}'
        r=read(d/'report.json')
        assert r['completed'] and r['updates']==7200 and r['worker_affinity_mask']==256
        assert r['timing_is_diagnostic'] and r['lists_r89']['sha256']==digest(lib)
        assert r['hash_r47']['sha256']==digest(lib)
        t=read(root/'trace'/d.name/'report.json')
        assert t['casts']==r['casts'] and t['digest_r83']==r['digest_r83']
        assert digest(d/'inputs.jsonl')==digest(root/'trace'/d.name/'inputs.jsonl')
        import gzip,hashlib
        with gzip.open(d/'checkpoints.jsonl.gz','rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==read(root.parent/'r83-events/0-0-D/samples.json')[0]['checkpoints_sha256']
        check_data=r['lists_r89']
        sites=check_data.pop('sites')
        assert dict(check_data,sha256=t['lists_r89']['sha256'])==t['lists_r89']
        verify(sites,check_data)
        runs.append(dict(report=digest(d/'report.json'),sites=sites))
    return dict(library=digest(lib),runs=runs)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    result=run(p.parse_args().root.resolve(),True)
    for op in OPS:
        rows=[r for r in result['runs'][-1]['sites'] if r[0]==op]
        print(op,len(rows),sorted(rows,key=lambda r:-r[2])[:3])
