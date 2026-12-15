"""Independent, untimed R75/R76 list streams around every target sort."""
import argparse
import ctypes as C
import gzip
import hashlib
from pathlib import Path
import struct
import subprocess

from native_position_center import relative_call
from native_update import P,write_code

from audit_control_series import read,digest
import interface_trace_r73 as T

LIMIT=4_000_000
SITE=0x131e2e4


class Recorder:
    def __init__(self,runtime,library='recorder76.dll'):
        self.data=C.create_string_buffer(8+4*LIMIT)
        self.library=C.CDLL(str(Path(__file__).resolve().parent.parent/library))
        base=runtime.dll._handle
        original=getattr(runtime.filters58.lib,'ba_target76',None)
        address=C.cast(original,P).value if original else base+0x137b9e0
        assert C.string_at(base+SITE,5)==relative_call(base+SITE,address)
        setup=self.library.start_record76
        setup.argtypes,setup.restype=[P,P,C.c_size_t],C.c_int
        assert setup(address,C.addressof(self.data),LIMIT)
        code=relative_call(base+SITE,C.cast(self.library.record_target76,P).value)
        write_code(base+SITE,code)
        assert C.string_at(base+SITE,5)==code

    def begin(self):
        C.memset(self.data,0,8)

    def finish(self,path):
        count,overflow=struct.unpack_from('<II',self.data)
        assert not overflow and 0<count<=LIMIT
        raw=C.string_at(C.addressof(self.data)+8,count*4)
        (path/'target76.bin.gz').write_bytes(gzip.compress(raw,compresslevel=1,mtime=0))


def prepare(source):
    return T.prepare(source).replace('from interface_trace_r73 import Recorder',
                                     'from target_trace_r76 import Recorder')


def counts(raw):
    words=memoryview(raw).cast('I')
    i=calls=items=changes=0
    while i<len(words):
        n=words[i]
        j=i+2+n
        assert j+2+n<=len(words) and words[j]==n
        calls+=1
        items+=n
        changes+=int(words[i+2:j]!=words[j+2:j+2+n])
        i=j+2+n
    assert i==len(words)
    return [calls,items,changes]


def gather(root,token):
    pairs=[]
    for sub in ('371/run-001','371/run-002','371/run-003','609','932','314159'):
        pair={}
        for label in ('reference','candidate'):
            folder=root/'trace76'/label/sub
            r=read(folder/'report.json')
            assert r['completed'] and r['worker_affinity_mask']==16 and r['timing_is_diagnostic']
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            raw=gzip.decompress((folder/'target76.bin.gz').read_bytes())
            assert 0<len(raw)<=4*LIMIT
            if label=='reference': before=raw
            else: assert raw==before
            pair[label]=dict(token=token(folder,r),library=r['filters_r58'],timer=r['steps_r54'],
                             frames=r['updates'],casts=r['accepted_steps'],warm=r['reused_data'],
                             report=digest(folder/'report.json'),sha256=hashlib.sha256(raw).hexdigest(),
                             counts=counts(raw))
        pairs.append(pair)
    return pairs


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--previous',type=Path)
    if not __debug__: p.error('Assertions required')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    subprocess.run([root.parent/'native-build-tools/ziglang/zig.exe','cc','-O2','-Wall','-Wextra',
                    '-Werror','-target','x86_64-windows-gnu','-shared',T.HERE/'record-target-r76.c',
                    '-o',root/'recorder76.dll'],check=True)
    T.run(root,args.previous or root.parent/'r75-passive/live/filters58.dll',
          prior='r75-passive',folder='trace76',prepare_worker=prepare)
