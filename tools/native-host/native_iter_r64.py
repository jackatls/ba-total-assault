"""Reference-list fast paths restricted to the original standalone 480345 worker."""
import ctypes as C
import hashlib
import struct

from native_update import P, entry_trampoline, sha256, verify_native_image, write_code

# Full expected procedure, prologue unwind record and bounds in the pinned image.
METHODS=(
    (0x6dc88f0,63,'2cff60d119e525f1c5bff99de52e3ff4b8604ea2ffc881de3239835f08903fed',
     0xd4b80dc,'010603000642027001600000','56574883ec28','ba_item64'),
    (0x6dc99d0,54,'ea505d0c813660f75da04d95b7b6474cfec1285697c1a8806fe4bce3fec88425',
     0xd4b8428,'0105020005320160','564883ec20','ba_begin64'),
    (0x4dfd8c0,168,'f9631ebfbb747952a4ac166b136f37ae8506b6dde4e9cf368f3035ad42a8ebd9',
     0xd168314,'0105020005320160','564883ec20','ba_next64'),
)
SITES=tuple(row[0] for row in METHODS)
FIELDS=('reads','starts','moves','ends','fallback','checked','mismatches')


def check(c):
    if (c['checked']!=sum(c[k] for k in FIELDS[:4]) or c['mismatches'] or
            any(type(c[k]) is not int or c[k]<0 for k in FIELDS)):
        raise ValueError(f'R64 reference-list comparison failed {c}')
    return c


class Iter:
    def __init__(self,runtime,game,library):
        base=verify_native_image(runtime,game)
        window=getattr(runtime,'mark_window',None)
        if runtime.module_paths()['UnityPlayer.dll'] or not window or window.diagnostic or any(window.data):
            raise RuntimeError('R64 requires the idle standalone R55 window')
        self.lib=lib=C.CDLL(str(library.resolve(strict=True)))
        self.sha=sha256(library)
        edits=[]
        original=[]
        for site,size,digest,unwind,info,head,export in METHODS:
            addr=base+site
            info,head=map(bytes.fromhex,(info,head))
            data=C.string_at(addr,size)
            if (hashlib.sha256(data).hexdigest()!=digest or not data.startswith(head)
                    or C.string_at(base+unwind,len(info))!=info):
                raise RuntimeError(f'Unexpected reference-list implementation for {export}')
            dst=C.cast(getattr(lib,export),P).value
            # Refuse an out-of-range library before making any changes.
            edits.append((addr,b'\xe9'+struct.pack('<i',dst-addr-5)))
            original.append(entry_trampoline(addr,head,info))
        if hashlib.sha256(C.string_at(base+0x4dfd870,59)).hexdigest()!=(
                'd1375c97eab7e0ec6c807794647df0467d29a4515fcac6121c6eac4fe4e57aa2'):
            raise RuntimeError('Unexpected cursor constructor')
        self.trace=getattr(lib,'ba_iter_counts64',None)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        lib.ba_bind_iter64.argtypes,lib.ba_bind_iter64.restype=[P]*5,C.c_int
        if not lib.ba_bind_iter64(*original,base+0x461d50,C.addressof(window.data)):
            raise RuntimeError('R64 binding rejected')
        for addr,code in edits:
            write_code(addr,code)

    def report(self):
        info=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            values=(C.c_uint64*len(FIELDS))()
            self.trace(values)
            info['counts']=check(dict(zip(FIELDS,values,strict=True)))
        return info
