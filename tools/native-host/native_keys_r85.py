"""Five guarded dictionary reads on the verified offline x64 build."""
import ctypes as C
import hashlib
import threading

from native_position_center import relative_call
from native_update import P,jump
from native_remove_r84 import RemovalWindow,rel

NAMES=('actions','packs','found','miss','resolution','other_key','fallback','checked','mismatches')
BODIES=(
    (0x129c470,354,'a9df4dd2c6264442a2486550706a4f42cb1b0de59240edf38cbd6667dcde089e'),
    (0x129c5e0,354,'4db2076ff242a50b1f20892e530553cc1e3783a781e587ef373bc750e6de3c26'),
    (0x12a1ad0,353,'5f5c875ab8fc8751c116a2d55406f3cfc0ecc310b901604ea66299424ca5579b'),
    (0x12bba40,600,'ef8707fb9dbd0a8ba5c8f8b6b9cb9ab8f4966d45ac15296ff55b1c4861b13d03'),
    (0x129c120,837,'7148a01c90f0ad73c71dcb37e36c3bcf9d2bfceb35c673a7f805b7607177a65c'),
    (0x12a6dd0,102,'57fc6f04c6375810e10109a1e61a55fc1dc7f0f436e608f06c9e78cc6a47b8ee'),
    (0x1a60510,119,'76e1d5292d152558ed7d74fef91ec7240f3f99f7405c5dbb7c845279a4ab1a64'),
    (0x12e9d00,174,'f64cee2a15e36ce6112642ae535c9195e18cc77056d44f318d5c6e540f870d97'),
    (0x9e85e20,103,'e43b92d37e3080d927d5d112b52ba91060fcb96c2bd3c691477e664af9a5fc58'),
    (0x1a60670,37,'da1ee5ba09cce0c156b29473bc66a41f25a2c90d1153ac119b380183ab4dd443'),
    (0x4499750,866,'3eb1a154ef1d9419f01b3e704bc5f0f45be5f5b59b1c3f3de35b28efe5615a25'),
    (0x449aba0,120,'63e5815cc8f0fcc07171e22e9ecef581b3aed5ed8188ba27e9278413dbefa5be'),
    (0x8511e70,75,'757ca5814c6f26594721cc989113edb05d523536bf947bd410f4bbf3268196c3'),
    (0x1a60590,66,'07c44b96f8fef94c889f9062b659f5f55a16702af5c0eeb69e0029067b994ac7'),
)
OPEN=(0x129c4c5,0x129c635,0x12a1b25,0x12bba84,0x129c17c)
RETURN=(0x129c57f,0x129c6ef,0x12a1bdf,0x12bbb3f,0x129c1a8)
HEAD=tuple(bytes.fromhex('488b'+x+'488b90300f0000') for x in ('01','01','01','06','03'))


def validate(read):
    for pc,n,expected in BODIES:
        if hashlib.sha256(read(pc,n)).hexdigest()!=expected:
            raise ValueError(f'Unexpected query body at {pc:x}')
    for pc,body in zip(OPEN,HEAD,strict=True):
        if read(pc,len(body))!=body: raise ValueError('Unexpected query entry')
    for pc,code in ((0x9eb0950,'c3'),(0x9e5a250,'8b01c3'),(0x9e5b270,'488b094889c848c1e82031c8c3')):
        data=bytes.fromhex(code)
        if read(pc,len(data))!=data: raise ValueError('Unexpected scalar key operation')


def gate(base,i,at,fn):
    # Owner frame stays in the original function. Its call returns to a
    # five-byte branch. Both relays are leaf code, with no stack adjustment.
    if i<3: args='89fa 4989f0'                 # rcx, edi, rsi
    elif i==3: args='4889f1 89da 4989f8'       # rsi, ebx, rdi
    else: args='4889d9 89fa 4d89f0'           # rbx, edi, r14
    call=bytes.fromhex(args+(' 4c8d4c2430' if i<4 else ''))+jump(fn)
    if len(call)>32: raise ValueError('Oversized key relay')
    code=bytearray(call.ljust(32,b'\x90'))
    if i<4:
        code+=bytes.fromhex('4883f801')
        code+=rel(at+len(code),base+RETURN[i],b'\x0f\x86')
        if i<3: code+=bytes.fromhex('4889c1')
    else:
        code+=bytes.fromhex('4883f8ff')
        code+=rel(at+len(code),base+RETURN[i],b'\x0f\x85')
    code+=HEAD[i]
    code+=rel(at+len(code),base+OPEN[i]+len(HEAD[i]))
    if len(code)>64: raise ValueError('Oversized key continuation')
    start=base+OPEN[i]
    return bytes(code),relative_call(start,at)+rel(start+5,at+32)


class QueryWindow(RemovalWindow):
    """Share the idle-only switch protocol. No R84 code sites are installed."""
    def __init__(self,base,lib,page):
        validate(lambda a,n:C.string_at(base+a,n))
        self.thread=threading.get_ident()
        self.active=False
        self.mode='classic'
        self.lib=lib
        lib.ba_bind85.argtypes=[P]
        kind=lib.ba_bind85(base)
        if kind not in (0,1): raise ValueError('Invalid query binding')
        self.diagnostic=bool(kind)
        self.variant=('fast','shadow')[kind]
        self.edits=[]
        if self.diagnostic: lib.ba_report85.argtypes=[C.POINTER(C.c_uint64)]
        for i,pc in enumerate(OPEN):
            addr=page+128+64*i
            fn=lib.ba_action85 if i<4 else lib.ba_pack85
            code,site=gate(base,i,addr,C.cast(fn,P).value)
            C.memmove(addr,code,len(code))
            self.edits.append((base+pc,HEAD[i],site))

    def finish(self):
        if not self.active: raise RuntimeError('Inactive query worker')
        self.active=False
        self.idle()
        result=dict(mode=self.mode,variant=self.variant)
        if self.diagnostic:
            raw=(C.c_uint64*len(NAMES))()
            if not self.lib.ba_report85(raw): raise RuntimeError('Query worker still active')
            result.update(zip(NAMES,raw,strict=True))
            if result['mismatches']: raise RuntimeError(f'Native query disagreement {result}')
        return result
