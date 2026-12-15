"""Skip duplicate-only Aura.ApplyAbility calls in the standalone worker."""
import ctypes as C
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

SITES=(0x133593c,0x1335d28)
METHOD=0x1336570
QUERY=0x1336b49
FIELDS=('calls','cold','other','unsafe','fast','misses','removed_items','checked','mismatches')


def check(c):
    if (c['calls']!=sum(c[k] for k in ('cold','other','unsafe','fast','misses')) or
            c['fast']>c['removed_items'] or c['checked']<c['removed_items']+c['misses'] or c['mismatches']):
        raise ValueError(f'R62 duplicate checks disagree with R40 or count imbalance {c}')
    return c


class Aura:
    def __init__(self,runtime,game,library):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R62 requires the standalone R55 window')
        for site in SITES:
            if C.string_at(base+site,5)!=relative_call(site,METHOD):
                raise RuntimeError('Unexpected Aura.ApplyAbility call')
        for site in (0x4dfd8b0,0x9eb0950):
            if C.string_at(base+site,1)!=b'\xc3':
                raise RuntimeError('Unexpected disposal or base constructor')
        scan=C.cast(runtime.aura_effect_scan.ba_aura_effect_scan,P).value
        code=C.string_at(base+QUERY,6)
        page40=base+QUERY+6+int.from_bytes(code[2:],'little',signed=True)
        if (code[:2]!=b'\x90\xe8' or not base<=page40<base+2**31 or
                C.string_at(page40,len(jump(scan)))!=jump(scan)):
            raise RuntimeError('Expected the R40 aura query helper')
        self.lib=lib=C.CDLL(str(library.resolve(strict=True)))
        self.sha=sha256(library)
        lib.ba_bind_aura62.argtypes,lib.ba_bind_aura62.restype=[P,P],C.c_int
        if not lib.ba_bind_aura62(base,scan):
            raise RuntimeError('R62 binding rejected')
        self.trace=getattr(lib,'ba_aura_counts62',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        kernel=C.WinDLL('kernel32',use_last_error=True)
        page=allocate_near_image(kernel,base)
        data=jump(C.cast(lib.ba_apply62,P).value)
        if self.trace:
            data+=bytes(32-len(data))+jump(C.cast(lib.ba_observe62,P).value)
        C.memmove(page,data,len(data))
        protect=kernel.VirtualProtect
        protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)],C.c_int
        flush=kernel.FlushInstructionCache
        flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
        old=C.c_uint32()
        if not protect(page,4096,0x20,C.byref(old)) or not flush(P(-1),page,len(data)):
            raise C.WinError(C.get_last_error())
        for site in SITES:
            write_code(base+site,relative_call(base+site,page))

        if self.trace:
            write_code(base+QUERY+1,relative_call(base+QUERY+1,page+32))

    def report(self):
        info=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            values=(C.c_uint64*len(FIELDS))()
            self.trace(values)
            info['counts']=check(dict(zip(FIELDS,values,strict=True)))
        return info
