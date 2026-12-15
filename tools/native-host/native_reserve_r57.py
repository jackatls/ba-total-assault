"""Scoped native small-block reservations for one 480345 offline worker."""
import ctypes as C
import hashlib
from native_update import P, jump, sha256, verify_native_image, write_code

FIELDS=('requests','typed','atomic','excluded','empty','refills','reserved','returned',
        'byte_reserve','byte_return','byte_used','marks','notifications','windows')
ENTRY=0x3915b0
ORIGINAL=bytes.fromhex('e9fb020000cccccccccccccccccccccc')
METHODS=(
    (0x3918b0,0x154,'ae6b9775623089b5162ccf7ff55294c03b3d801a58c6353bdd5d5e1a9b0a6afb'),
    (0x471490,0x10d,'431482c0802219d2821539189c6010acfffcb3710544a500c50eab1cece29fdf'),
)
# The typed allocator and dirty map have already been checked by MarkWindow.
LAYOUT=(0xe4795d0,0xe4795c8,0xe1d81a0,0xe4795c0,0xe18da50,0xe1d7310,
        0xe1d6d88,0xe1d5ca0,0x3918b0,0x46e090,0x3a5cb0)


def check_counts(c,windows):
    used=c['typed']+c['atomic']
    if not (c['requests']==used+c['excluded']+c['empty'] and c['windows']==windows
            and c['reserved']==used+c['returned'] and c['refills']<=used<=c['refills']*16
            and c['byte_reserve']==c['byte_return']+c['byte_used'] and c['marks']==c['typed']
            and c['notifications']<=used and c['byte_used']>=16*used):
        raise ValueError('Unbalanced block reservation diagnostics')


class Reservation:
    def __init__(self,runtime,game,path):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R57 requires the standalone R55 worker')
        if C.string_at(base+ENTRY,len(ORIGINAL))!=ORIGINAL:
            raise RuntimeError('Unexpected small object entry')
        for start,size,expected in METHODS:
            if hashlib.sha256(C.string_at(base+start,size)).hexdigest()!=expected:
                raise RuntimeError('Unexpected small object allocator')
        self.lib=lib=C.CDLL(str(path.resolve(strict=True)))
        self.sha=sha256(path)
        self.trace=getattr(lib,'ba_trace57',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        self.windows=0
        self.open,self.close=lib.ba_open57,lib.ba_close57
        for f in (self.open,self.close):
            f.argtypes,f.restype=[],C.c_int
        lib.ba_bind_reserve57.argtypes,lib.ba_bind_reserve57.restype=[P],C.c_int
        if not lib.ba_bind_reserve57((P*len(LAYOUT))(*(base+x for x in LAYOUT))):
            raise RuntimeError('Cannot bind locked allocation tables')
        write_code(base+ENTRY,jump(C.cast(lib.ba_object57,P).value))

    def advance(self,batch,count):
        if not self.open(): raise RuntimeError('Invalid R57 activation')
        try:
            self.windows+=1
            return batch.advance(count)
        finally:
            if not self.close(): raise RuntimeError('R57 free list accounting failed')

    def report(self):
        out=dict(sha256=self.sha,diagnostic=bool(self.trace),windows=self.windows)
        if self.trace:
            data=(C.c_uint64*len(FIELDS))()
            self.trace(data)
            out['counts']=dict(zip(FIELDS,data))
            check_counts(out['counts'],self.windows)
        self.windows=0
        return out
