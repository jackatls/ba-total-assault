"""The closed StatType to Int64 calls on the standalone R81 build."""
import ctypes as C
import hashlib
import struct
import threading

from native_position_center import relative_call
from native_update import P, jump, write_code

SITES=(0x12c6df3,0x12c6ed9,0x12c6fe2,0x12c70b0,0x12c714d,0x12c722c,0x12c7319,
       0x12c73a7,0x12c7475,0x12c74f2,0x12c75dd,0x12c8f36,0x12d747f,0x12e0c8f,0x12e0d6b)
OLD=(0x12c73a7,0x12c7475)
EXPECTED='b7c90e5300790a62ecbf001d542af90850e58c70baa80f366bc09f904b4731ed'
METHOD=0x45febf0
SLOT=0xdda2240


def validate(read):
    chunks=[read(pc-17,22) for pc in SITES]
    if hashlib.sha256(b''.join(chunks)).hexdigest()!=EXPECTED:
        raise RuntimeError('Unexpected stat argument setup')
    for pc,chunk in zip(SITES,chunks,strict=True):
        i=chunk.index(b'\x4c\x8b\x0d')
        if (pc-17+i+7+struct.unpack_from('<i',chunk,i+3)[0]!=SLOT or
                chunk[17:]!=relative_call(pc,METHOD)):
            raise RuntimeError('Different closed stat method')


def signature(mode):
    if mode not in ('classic','narrow','full'):
        raise ValueError('Invalid R82 variant')
    return dict(mode=mode,sites=len(SITES if mode=='full' else OLD),
                stack=mode!='classic',source=EXPECTED)


class ReadSites:
    def __init__(self,base,lib,window):
        self.base=base
        self.window=window
        self.owner=threading.get_ident()
        self.mode=None
        self.counts=getattr(lib,'ba_counts82',None)
        if self.counts:
            self.counts.argtypes,self.counts.restype=[C.POINTER(C.c_uint64)],None
        validate(lambda p,n:C.string_at(base+p,n))

    def code(self,mode):
        def edges(pc):
            if mode is None or (mode!='full' and pc not in OLD):
                return relative_call(pc,METHOD)
            target=self.page+(16 if mode=='classic' else 0)
            return relative_call(self.base+pc,target)
        return tuple(edges(pc) for pc in SITES)

    def check(self):
        if (threading.get_ident()!=self.owner or any(self.window.data[:2]) or
                tuple(C.string_at(self.base+s,5) for s in SITES)!=self.code(self.mode)):
            raise RuntimeError('Unexpected or active R82 worker')

    def trampolines(self,page,lib):
        self.page=page
        a=jump(C.cast(lib.ba_lookup82,P).value)
        b=jump(C.cast(lib.ba_lookup61,P).value)
        if len(a)>16: raise ValueError('Stat bridge exceeds slot')
        return a.ljust(16,b'\x90')+b

    def select(self,mode):
        signature(mode)
        self.check()
        for pc,a,b in zip(SITES,self.code(self.mode),self.code(mode),strict=True):
            if a!=b: write_code(self.base+pc,b)
        self.mode=mode
        self.check()

    def report(self):
        self.check()
        result=signature(self.mode)
        if self.counts:
            buf=(C.c_uint64*64)()
            self.counts(buf)
            rows=[list(buf[j:j+4]) for j in range(0,64,4) if buf[j]]
            if any(pc not in SITES for pc,*_ in rows):
                raise RuntimeError('Unrecognized stat caller')
            result['reads']=sorted(rows)
        return result
