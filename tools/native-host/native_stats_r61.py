"""Restrict live stat queries to the two verified standalone StatType calls."""
import ctypes as C
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

SITES=(0x12c73a7,0x12c7475)
METHOD=0x45febf0
FIELDS=('calls','cold','custom','layout','direct','hits','misses','links','sign_collisions','mismatches')


def check(c):
    if (c['calls']!=c['cold']+c['custom']+c['layout']+c['direct'] or
            c['direct']!=c['hits']+c['misses'] or c['sign_collisions']>c['links'] or c['mismatches']):
        raise ValueError('R61 live lookup disagrees with original or count imbalance')
    return c


class Stats:
    def __init__(self,runtime,game,library):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R61 requires the standalone R55 window')
        for site in SITES:
            if C.string_at(base+site,5)!=relative_call(site,METHOD):
                raise RuntimeError('Unexpected stat dictionary call')
        for rva,code in ((0x9e5a250,b'\x8b\x01\xc3'),(0x3994740,b'\x89\xc8\xc3'),
                         (0x386fd0,b'\x0f\xae\xf0\xc3')):
            if C.string_at(base+rva,len(code))!=code:
                raise RuntimeError('Unexpected key hash, enum cast or publication barrier')
        self.lib=lib=C.CDLL(str(library.resolve(strict=True)))
        self.sha=sha256(library)
        lib.ba_bind_stats61.argtypes,lib.ba_bind_stats61.restype=[P],C.c_int
        if not lib.ba_bind_stats61(base):
            raise RuntimeError('R61 binding rejected')
        self.trace=getattr(lib,'ba_stat_counts61',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        kernel=C.WinDLL('kernel32',use_last_error=True)
        page=allocate_near_image(kernel,base)
        self.reads82=None
        if hasattr(lib,'ba_lookup82'):
            from native_reads_r82 import ReadSites
            self.reads82=ReadSites(base,lib,runtime.mark_window)
            data=self.reads82.trampolines(page,lib)
        else:
            data=jump(C.cast(lib.ba_lookup61,P).value)
        C.memmove(page,data,len(data))
        protect=kernel.VirtualProtect
        protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)],C.c_int
        flush=kernel.FlushInstructionCache
        flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
        old=C.c_uint32()
        if not protect(page,4096,0x20,C.byref(old)) or not flush(P(-1),page,len(data)):
            raise C.WinError(C.get_last_error())
        if self.reads82:
            self.reads82.select('full')
        else:
            for site in SITES:
                write_code(base+site,relative_call(base+site,page))

    def report(self):
        info=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            values=(C.c_uint64*len(FIELDS))()
            self.trace(values)
            info['counts']=check(dict(zip(FIELDS,values,strict=True)))
        return info
