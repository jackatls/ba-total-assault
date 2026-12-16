"""R88 lifecycle layout, batch lifetime and same-process control."""
import ctypes as C
import hashlib

METHODS=(
    (0x1350d80,110,'06580f4168062cd5150ce936f54288098cbfda7652c32f820106c62c971771ed'),
    (0x1375ba0,17,'9f8568486e515e10fb67481c3e5e0fd562da7e81ac398f50c4ceca7d6b9b18c6'),
    (0x12cca20,213,'ac78adae1eef93edddc7345a8c8428aecaa3084186c74992265105dc5f8829e9'),
    (0x12aea40,180,'806570839e9b687e9358d5f9f215c8364660d66aee19da899f23b5448a75746f'),
    (0x12aec00,147,'2597eab4e4ff19267fe12d99a08aa1dbed3cfffc9eee03e2ff8df7a5113e841e'))
FIELDS=('calls','empty','build','hit','rows','replace','mutation','age','resync','zero','flag',
        'passive','item','character','aura','projectile','other','fallback','different','order')


def relays(lib,base,page):
    from native_position_center import relative_call
    from native_update import jump
    sites=((0x140327a,'488b074c8b80300400004889f9488b5520ff9028040000','ba_party88'),
           (0x14043ea,'488b074c8b80700200004889f94889daff9068020000','ba_pending88'))
    edits=[]
    for i,(site,code,name) in enumerate(sites):
        signature=bytes.fromhex(code)
        target=base+site
        if C.string_at(target+6-len(signature),len(signature))!=signature:
            raise RuntimeError(f'Unexpected list dispatch at {site:#x}')
        address=page+0x400+i*0x20
        stub=jump(C.cast(getattr(lib,name),C.c_void_p).value)
        C.memmove(address,stub,len(stub))
        edits.append((target,relative_call(target,address)+b'\x90'))
    return edits


def check(row,direct=False):
    if set(row)!=set(FIELDS) or any(type(x) is not int or x<0 for x in row.values()):
        raise ValueError('Invalid R88 observations')
    if (row['different'] or row['mutation']
            or row['calls']!=(row['rows'] if direct else row['empty']+row['build']+row['hit']+row['fallback'])
            or row['rows']!=sum(row[k] for k in FIELDS[11:17])
            or row['rows']<row['hit']+row['build']
            or row['resync']>row['age'] or row['age']>row['passive']+row['item']):
        raise ValueError('Entity history mismatch '+str(row))
    return row


class Store:
    def __init__(self,lib,runtime,base,sha):
        marks=getattr(runtime,'mark_window',None)
        if (not marks or marks.diagnostic or any(marks.data)
                or runtime.module_paths()['UnityPlayer.dll'] or C.sizeof(C.c_void_p)!=8):
            raise RuntimeError('R88 requires standalone x64 with R55')
        from native_due_r71 import library
        from native_update import jump
        due=library(runtime)
        if not due or not getattr(runtime,'expiry',None):
            raise RuntimeError('R88 requires the checked R71 expiry path')
        dot=C.cast(due.ba_dots71,C.c_void_p).value
        for pos,n,expected in METHODS:
            code=C.string_at(base+pos,n)
            if pos==0x12aec00:
                site=0x5c
                call=code[site:site+5]
                stub=base+pos+site+5+int.from_bytes(call[1:],'little',signed=True)
                if call[0]!=0xe8 or C.string_at(stub,len(jump(dot)))!=jump(dot):
                    raise RuntimeError('R88 expected the exact R71 dot relay')
                code=code[:site]+bytes.fromhex('e88f390400')+code[site+5:]
            if hashlib.sha256(code).hexdigest()!=expected:
                raise RuntimeError(f'Unexpected lifecycle implementation at {pos:#x}')
        lib.ba_bind88.argtypes,lib.ba_bind88.restype=[C.c_void_p,C.c_void_p],C.c_int
        if not lib.ba_bind88(C.addressof(marks.data),dot): raise RuntimeError('R88 bind failed')
        self.end=lib.ba_end88
        self.end.argtypes,self.end.restype=[],None
        self.switch=lib.ba_mode88
        self.switch.argtypes,self.switch.restype=[C.c_int],C.c_int
        self.trace=getattr(lib,'ba_trace88',None)
        self.history=getattr(lib,'ba_history88',None)
        self.sha=sha
        self.mode=2
        marks.store88=self

    def select(self,mode):
        if mode not in (0,1,2) or self.switch(mode)!=mode:
            raise RuntimeError('Cannot switch R88 inside a batch')
        self.mode=mode

    def report(self):
        result=dict(mode=self.mode,sha256=self.sha,diagnostic=bool(self.trace))
        if self.trace:
            self.trace.argtypes=[C.POINTER(C.c_uint64),C.c_uint]
            self.trace.restype=C.c_int
            data=(C.c_uint64*(11*len(FIELDS)))()
            mode=self.trace(data,len(data))
            if mode not in (0,1): raise RuntimeError('Invalid R88 trace interval')
            result.update(shadow=bool(mode),phases=[
                check(dict(zip(FIELDS,data[i:i+len(FIELDS)],strict=True)),i>=9*len(FIELDS))
                for i in range(0,len(data),len(FIELDS))])
        if self.history:
            self.history.argtypes=[C.POINTER(C.c_uint64),C.c_uint]
            self.history.restype=C.c_int
            data=(C.c_uint64*16)()
            if not self.history(data,len(data)): raise RuntimeError('R88 history failed')
            fields=('seen','first','duplicate','gap','retained','rebound','changed','overflow')
            result['history']={key:dict(zip(fields,data[j:j+8],strict=True))
                               for j,key in ((0,'passive'),(8,'item'))}
        return result
