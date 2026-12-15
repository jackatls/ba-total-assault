"""Worker-local free lists for GC-deferred offline 480345 updates."""
import ctypes as C
import hashlib
from native_update import P, jump, sha256, verify_native_image, write_code
from native_reserve_r57 import ENTRY, ORIGINAL, METHODS, LAYOUT as BASE

LAYOUT=(*BASE,0xe18da70,0x471490)
EXTRA=(
    (0x46e0f0,bytes.fromhex('31d2e999330000cccccccccccccccccc'),'ba_atomic59'),
    (0x46deb0,bytes.fromhex('ba01000000e9d6350000cccccccccccc'),'ba_scanned59'),
)
FIELDS=('windows','loads','empty','flushes','taken','billed','bytes','typed','atomic','excluded',
        'plain','scanned','skipped','marks','notifications','restored','joined')


def check_counts(c,windows):
    if not (c['windows']==windows and c['typed']+c['atomic']+c['plain']+c['scanned']==c['taken']
            and c['billed']==c['bytes'] and 16*c['taken']<=c['bytes']<=496*c['taken']
            and c['joined']<=c['restored']<=c['loads']<=c['taken']
            and c['flushes']<=c['taken'] and c['marks']==c['typed']
            and c['notifications']<=c['typed']+c['atomic']):
        raise ValueError('Unbalanced R59 diagnostics')


class Pools:
    def __init__(self,runtime,game,path):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R59 requires the standalone R55 worker')
        if C.string_at(base+ENTRY,len(ORIGINAL))!=ORIGINAL:
            raise RuntimeError('Unexpected small object entry')
        for start,size,expected in METHODS:
            if hashlib.sha256(C.string_at(base+start,size)).hexdigest()!=expected:
                raise RuntimeError('Unexpected small object allocator')
        self.lib=lib=C.CDLL(str(path.resolve(strict=True)))
        self.sha=sha256(path)
        self.trace=getattr(lib,'ba_trace59',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        self.windows=0
        self.open,self.close=lib.ba_open59,lib.ba_close59
        for f in (self.open,self.close):
            f.argtypes,f.restype=[],C.c_int
        lib.ba_bind_pools59.argtypes,lib.ba_bind_pools59.restype=[P],C.c_int
        if not lib.ba_bind_pools59((P*len(LAYOUT))(*(base+x for x in LAYOUT))):
            raise RuntimeError('Cannot bind locked allocation tables')
        for offset,expected,name in EXTRA:
            if C.string_at(base+offset,len(expected))!=expected:
                raise RuntimeError('Unexpected raw entry for '+name)
        for offset,_,name in EXTRA:
            write_code(base+offset,jump(C.cast(getattr(lib,name),P).value))
        write_code(base+ENTRY,jump(C.cast(lib.ba_object59,P).value))

    def advance(self,batch,count):
        if not self.open(): raise RuntimeError('Invalid R59 activation')
        try:
            self.windows+=1
            return batch.advance(count)
        finally:
            if not self.close(): raise RuntimeError('R59 pool accounting failed')

    def report(self):
        out=dict(sha256=self.sha,diagnostic=bool(self.trace),windows=self.windows)
        if self.trace:
            data=(C.c_uint64*len(FIELDS))()
            self.trace(data)
            out['counts']=dict(zip(FIELDS,data))
            check_counts(out['counts'],self.windows)
        self.windows=0
        return out
