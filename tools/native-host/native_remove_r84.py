"""Six ProcessRemove IList<EntityId> loops in the verified offline Windows build."""
import ctypes as C
import gzip
import hashlib
import struct
import threading

from native_update import P,jump,write_code
from native_position_center import relative_call

OPEN=(0x14019fc,0x1401c77,0x1401f07,0x1402197,0x1402427,0x14026a7)
CLEAR=(0x1401bf4,0x1401e84,0x1402114,0x14023a4,0x1402624,0x14028b4)
NEXT=(0x1401c67,0x1401ef7,0x1402187,0x1402417,0x1402697,0x1402927)
REMOVE=(0x1401b66,0x1401de6,0x1402076,0x1402306,0x1402596,0x1402816)
ENUM=0xdd41488
BODIES=(
    (0x14018c0,4956,'d1adc2b0fc4ecf9185c86b9cb63b4bfacb305a2ac64b4ea13acf032ed5a47207'),
    (0x4daf510,159,'13a0c773b4499981646c6f337174083a01564c22db15ef00c74065b971246ac9'),
    (0x4daf4c0,58,'ba4ddd41a82b2f7bd25b640463effeadc23ef41d5567739f60d9640df5606308'),
    (0x69ac7b0,54,'43ce46bbfcde65a48960798082d008ecf1b6d82ceb9e00b2e7900cf6097d5de3'),
    (0x69ac7f0,128,'5778426c98f88e2113bf43aba770a829bf7161480ab1f28234f14ab090653ee5'),
    (0x806f620,113,'9fc803fb72af4142380de2250112b41ad38bdb2802099ab624dbe213ddf3e830'),
)


def load_interface(pc,slot):
    return b'\x48\x8b\x15'+struct.pack('<i',slot-pc-7)+b'\x48\x8b\x06'


def validate(read):
    for pc,n,d in BODIES:
        if hashlib.sha256(read(pc,n)).hexdigest()!=d: raise ValueError('Unexpected ProcessRemove method')
    if read(0x4daf500,1)!=b'\xc3' or read(0x69abe40,11)!=bytes.fromhex('ff411cc7411800000000c3'):
        raise ValueError('Unexpected Dispose or Clear')
    for a,b,c in zip(OPEN,NEXT,REMOVE,strict=True):
        if (read(a,10)!=load_interface(a,ENUM) or read(b-9,9)!=bytes.fromhex('488b50084889f1ff10')
                or read(c,5)!=relative_call(c,0x806f620)):
            raise ValueError('ProcessRemove call site')


def rel(pc,dest,op=b'\xe9'):
    return op+struct.pack('<i',dest-pc-len(op)-4)


def gate(base,i,at,fn):
    # Leaf relay. The existing caller owns the call frame and unwind metadata.
    # Tail transfer to the C worker. On return, route to the exact continuation.
    call=bytes.fromhex('4889f9 4889f2 41b8')+struct.pack('<I',i)+jump(fn)
    code=bytearray(call.ljust(32,b'\x90'))
    if i==0: code+=bytes.fromhex('48897dd8')  # original saved Battle for subsequent lists
    for result,target in ((2,NEXT[i]),(1,CLEAR[i])):
        code+=bytes((0x83,0xf8,result))
        code+=rel(at+len(code),base+target,b'\x0f\x84')
    code+=load_interface(at+len(code),base+ENUM)
    code+=rel(at+len(code),base+OPEN[i]+10)
    if len(code)>96: raise ValueError('Relay space')
    pc=base+OPEN[i]
    return bytes(code),relative_call(pc,at)+rel(pc+5,at+32)


class RemovalWindow:
    def __init__(self,base,lib,page):
        validate(lambda a,n:C.string_at(base+a,n))
        self.thread=threading.get_ident()
        self.active=False
        self.mode='classic'
        self.lib=lib
        lib.ba_bind84.argtypes=[P]
        kind=lib.ba_bind84(base)
        if kind not in (0,1,2): raise ValueError('Invalid removal binding')
        self.diagnostic=bool(kind)
        self.variant=('fast','trace','control')[kind]
        self.edits=[]
        if self.diagnostic: lib.ba_log84.argtypes=[C.POINTER(P),C.POINTER(C.c_uint)]
        for i,pc in enumerate(OPEN):
            addr=page+128+160*i
            code,site=gate(base,i,addr,C.cast(lib.ba_queue84,P).value)
            C.memmove(addr,code,len(code))
            self.edits.append((base+pc,load_interface(pc,ENUM),site))
            if self.diagnostic:
                # The original Remove arguments remain in rcx, edx and r8.
                stub=bytes.fromhex('41b9')+struct.pack('<I',i)+jump(C.cast(lib.ba_delete84,P).value)
                C.memmove(addr+96,stub,len(stub))
                pos=base+REMOVE[i]
                self.edits.append((pos,relative_call(pos,base+0x806f620),relative_call(pos,addr+96)))
                stub=bytes.fromhex('4889f1 4889c2 41b8')+struct.pack('<I',i)+jump(C.cast(lib.ba_clear84,P).value)
                C.memmove(addr+128,stub,len(stub))
                pos=base+NEXT[i]-9
                self.edits.append((pos,bytes.fromhex('488b50084889f1ff10'),relative_call(pos,addr+128).ljust(9,b'\x90')))

    def idle(self):
        if self.active or self.thread!=threading.get_ident():
            raise RuntimeError('Removal window busy or foreign')
        for pos,old,new in self.edits:
            if C.string_at(pos,len(old))!=(new if self.mode=='full' else old):
                raise RuntimeError('Unexpected removal code')

    def select(self,mode):
        self.idle()
        if mode not in ('classic','full') or (self.diagnostic and mode!='full'):
            raise ValueError('Invalid removal mode')
        if mode!=self.mode:
            for pos,old,new in self.edits: write_code(pos,new if mode=='full' else old)
            self.mode=mode
        self.idle()

    def begin(self):
        self.idle()
        self.active=True

    def finish(self,path):
        if not self.active: raise RuntimeError('Inactive removal worker')
        self.active=False
        self.idle()
        result=dict(mode=self.mode,variant=self.variant)
        if self.diagnostic:
            ptr=P()
            walked=C.c_uint()
            n=self.lib.ba_log84(C.byref(ptr),C.byref(walked))
            if n<0: raise RuntimeError('Removal transcript overflow')
            raw=C.string_at(ptr,16*n)
            with gzip.open(path/'queues84.bin.gz','xb',compresslevel=1) as f: f.write(raw)
            result.update(walked=walked.value,records=n,sha256=hashlib.sha256(raw).hexdigest())
        return result
