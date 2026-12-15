"""Separate, untimed R74/R75 streams of passive loop starts and Boolean returns."""
import argparse
import ctypes as C
import gzip
import hashlib
from pathlib import Path
import struct

from audit_control_series import read,digest
import interface_trace_r73 as T

SITES=(0x12db316,0x15c571b)
EXPECTED=(bytes.fromhex('4889f1488b5518'),bytes.fromhex('8945ec8b45ec'))
LIMIT=1_000_000


def instrument(i,base,place,buffer,original):
    site,expected=SITES[i],EXPECTED[i]
    if not original.startswith(expected): raise RuntimeError('Passive return stream changed')
    # Both observation points follow calls. R10/R11 are volatile and dead.
    # Keep EAX intact, replay all displaced instructions before resuming.
    b=bytearray.fromhex('49bb')+struct.pack('<Q',buffer)
    b.extend(bytes.fromhex('458b13 4181fa')+struct.pack('<I',LIMIT))
    b.extend(bytes.fromhex('720a 41c7430401000000 eb00'))
    skip=len(b)-1
    b.extend(bytes.fromhex('41ff03'))
    b.extend(bytes.fromhex('43c644130802' if i==0 else '4388441308'))
    b[skip]=len(b)-skip-1
    b.extend(expected)
    b.extend(T.branch(place+len(b),base+site+len(expected)))
    assert len(b)<=T.STRIDE
    return T.branch(base+site,place).ljust(len(expected),b'\x90'),bytes(b)


class Recorder:
    def __init__(self,runtime):
        self.data=C.create_string_buffer(8+LIMIT)
        T.attach(runtime,self.data,SITES,instrument)

    def begin(self):
        C.memset(self.data,0,8)

    def finish(self,path):
        count,overflow=struct.unpack_from('<II',self.data)
        assert not overflow and count<=LIMIT
        raw=C.string_at(C.addressof(self.data)+8,count)
        assert set(raw)<={0,1,2}
        (path/'passive75.bin.gz').write_bytes(gzip.compress(raw,compresslevel=1,mtime=0))


def prepare(source):
    return T.prepare(source).replace('from interface_trace_r73 import Recorder',
                                     'from passive_trace_r75 import Recorder')


def gather(root,token):
    pairs=[]
    for sub in ('371/run-001','371/run-002','371/run-003','609','932','314159'):
        pair={}
        for label in ('reference','candidate'):
            folder=root/'trace75'/label/sub
            r=read(folder/'report.json')
            assert r['completed'] and r['worker_affinity_mask']==16 and r['timing_is_diagnostic']
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            raw=gzip.decompress((folder/'passive75.bin.gz').read_bytes())
            assert len(raw)<=LIMIT and set(raw)<={0,1,2}
            if label=='reference': before=raw
            else: assert raw==before
            pair[label]=dict(token=token(folder,r),library=r['filters_r58'],timer=r['steps_r54'],
                             frames=r['updates'],casts=r['accepted_steps'],warm=r['reused_data'],
                             report=digest(folder/'report.json'),sha256=hashlib.sha256(raw).hexdigest(),
                             counts=[raw.count(k) for k in range(3)])
        pairs.append(pair)
    return pairs


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--previous',type=Path)
    if not __debug__: p.error('Assertions required')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    T.run(root,args.previous or root.parent/'r74-center/live/filters58.dll',
          prior='r74-center',folder='trace75',prepare_worker=prepare)
