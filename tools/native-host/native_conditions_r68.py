"""Pinned integer predicate path for synchronous standalone battle conditions."""
import ctypes as C
import hashlib

from native_position_center import relative_call
from native_update import P, jump, entry_trampoline, sha256, verify_native_image, write_code

FIELDS=('calls','init','other','simple','logical','skipped','callbacks','actual',
        'checked','positive','mismatches','wide')
REGIONS=((0x15c5680,175),(0x122a7f0,4288),(0x122a650,227),(0x12362d0,1072),
         (0x12362a0,36),(0x1235390,48),(0x1237380,48),(0x123ab80,48),
         (0x15c6e10,3178),(0x122c100,31),(0x1235600,273),(0x12c73f0,389),
         (0x11cd3d0,103),(0x9d84380,250),(0xb07b170,144))
EXPECTED='f9fa1a8a24c1a5a25cfeed3f654001c57ccb33056208b1ba2933091a5f5e2baa'
SITE=0x15c56d1
HANDLER=0x15c6e10
HEAD=bytes.fromhex('41565657534881ec98000000660f29bc2480000000660f29742470')
UNWIND=bytes.fromhex('011b0a001b680700157808000c01130005300470036002e0')


def check(c):
    if (set(c)!=set(FIELDS) or any(type(n)!=int or n<0 for n in c.values())
            or c['calls']!=c['init']+c['other']+c['checked']
            or c['checked']!=c['simple']+c['logical'] or c['skipped']>c['logical']
            or c['callbacks']!=c['checked']+c['logical']-c['skipped']
            or c['callbacks']!=c['actual'] or c['positive']>c['checked']
            or c['wide']>c['callbacks'] or c['mismatches']):
        raise ValueError(f'R68 predicate mismatch {c}')
    return c


class Conditions:
    def __init__(self,runtime,game,library):
        base=verify_native_image(runtime,game)
        scope=getattr(runtime,'mark_window',None)
        if runtime.module_paths()['UnityPlayer.dll'] or not scope or scope.diagnostic or any(scope.data):
            raise RuntimeError('R68 requires the idle standalone R55 window')
        h=hashlib.sha256()
        for entry,n in REGIONS:
            h.update(C.string_at(base+entry,n))
        if (h.hexdigest()!=EXPECTED or C.string_at(base+HANDLER,len(HEAD))!=HEAD
                or C.string_at(base+0xcd5f90c,len(UNWIND))!=UNWIND
                or C.string_at(base+SITE,5)!=relative_call(base+SITE,base+0x122a7f0)):
            raise RuntimeError('Condition code changed or helper installed too late')
        corlib=runtime.api('get_corlib',P)()
        cls=runtime.api('class_from_name',P,P,C.c_char_p,C.c_char_p)
        small,large=(cls(corlib,b'System',name) for name in (b'Int32',b'Int64'))
        self.lib=lib=C.CDLL(str(library.resolve(strict=True)))
        self.sha=sha256(library)
        self.trace=getattr(lib,'ba_condition_counts68',None)
        original=base+HANDLER
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
            original=entry_trampoline(original,HEAD,UNWIND)
        lib.ba_bind_condition68.argtypes,lib.ba_bind_condition68.restype=[P]*5,C.c_int
        if not lib.ba_bind_condition68(base,C.addressof(scope.data),small,large,original):
            raise RuntimeError('Condition helper binding failed')
        dest=C.cast(lib.ba_condition68,P).value
        code=relative_call(base+SITE,dest)
        if self.trace:
            tap=jump(C.cast(lib.ba_condition_tap68,P).value)
            write_code(base+HANDLER,tap.ljust(len(HEAD),b'\x90'))
        write_code(base+SITE,code)

    def report(self):
        info=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            values=(C.c_uint64*len(FIELDS))()
            self.trace(values)
            info['counts']=check(dict(zip(FIELDS,values,strict=True)))
        return info
