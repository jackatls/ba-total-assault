"""Bulk initialization of fixed native tables for the standalone 480345 worker.

This replaces only contiguous constant setup between the original prologue
and the first dynamic instruction. Both the scratch area and the full table
are rewritten on every call. No allocation or per-battle state in the plan.
"""
import ctypes as C
import hashlib
import json
from pathlib import Path
import struct

from native_position_center import allocate_near_image
from native_update import verify_native_image, write_code

TIMED='8ae4b2d4e4e14815909810170ec0eab94902b97bb20734b66f92ba85e8bc11a8'
TRACE='b5d16e03537be5d985573bce5d6b0b5a339ff6b85574231712b560f3419b757f'
GPRS='rax rcx rdx rbx rsp rbp rsi rdi r8 r9 r10 r11 r12 r13 r14 r15'.split()


def read_plan(path,timed=False):
    raw=Path(path).read_bytes() if path else b''
    sha=hashlib.sha256(raw).hexdigest()
    if sha!=TIMED and (timed or sha!=TRACE):
        raise ValueError('R63 requires the pinned 480345 layout plan, with counters off for timing')
    return sha,json.loads(raw)['blocks']


def emit(b,base,counter=0):
    # The seven approved prologues save rsi and rdi, reserve the entire
    # scratch area and establish a Win64 frame before this block. DF is
    # clear by ABI. The sequence uses no calls or flag-changing arithmetic.
    code=bytearray()
    pc=base+b['start']
    end=base+b['end']
    n=len(b['values'])
    # Leave the literal data after an unconditional jump, within the
    # original block, with distinct stack and table permutations.
    pool=(end-n*16)&-64
    offset=b['offset']
    def disp(prefix,d):
        code.extend(prefix+struct.pack('<i',d))
    def rip(prefix,address):
        disp(prefix,address-(pc+len(code)+len(prefix)+4))
    def constant(name,value):
        reg=GPRS.index(name)
        if value==1:
            if reg>=8: code.append(0x41)
            code.extend(bytes([0xb8+(reg&7)])+struct.pack('<I',value))
        else:
            rip(bytes([0x48+(4 if reg>=8 else 0),0x8d,5+((reg&7)<<3)]),base+value)
    def copy(source,length):
        rip(b'\x48\x8d\x35',source)
        code.extend(b'\xb9'+struct.pack('<I',length)+b'\xf3\x48\xa5')
    # The first two stack outputs double as spill space only when the
    # original left these registers live. Restore them before those stores.
    saved=[]
    for i,name in enumerate(('rsi','rdi')):
        if name not in b['regs']:
            disp(bytes([0x48,0x89,0xb4+i*8,0x24]),offset+i*8)
            saved.append(i)
    disp(b'\x48\x8d\xbc\x24',offset+16)
    copy(pool+16,n-2)
    rip(b'\x48\x8d\x3d',base+b['table'])
    copy(pool+n*8,n)
    for i in saved:
        disp(bytes([0x48,0x8b,0xb4+i*8,0x24]),offset+i*8)
    for i in (0,1):
        constant('rax',b['stack'][i])
        disp(b'\x48\x89\x84\x24',offset+i*8)
    if counter:
        rip(b'\x48\x8b\x05',counter)
        code.extend(b'\x48\x8d\x40\x01')
        rip(b'\x48\x89\x05',counter)
    for name,value in sorted(b['regs'].items()):
        constant(name,value)
    rip(b'\xe9',end)
    if pc+len(code)>pool:
        raise ValueError('R63 constants overlap code')
    code.extend(bytes(pool-pc-len(code)))
    for value in b['stack']+b['values']:
        code.extend(struct.pack('<Q',value if value==1 else base+value))
    return bytes(code).ljust(end-pc,b'\0')


def inspect(base,blocks):
    regions=[]
    for b in blocks:
        orig=C.string_at(base+b['start'],b['end']-b['start'])
        if hashlib.sha256(orig).hexdigest()!=b['sha']:
            raise ValueError('Unexpected native constant setup')
        regions.append((base+b['start'],orig))
    return regions


class Layout:
    def __init__(self,runtime,game,path):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R63 requires the standalone R55 worker')
        self.sha,blocks=read_plan(path)
        self.trace=self.sha==TRACE
        self.blocks=blocks
        original=inspect(base,blocks)
        if self.trace:
            page=allocate_near_image(C.WinDLL('kernel32',use_last_error=True),base)
            self.counts=(C.c_uint64*len(blocks)).from_address(page)
        payloads=[emit(b,base,page+i*8 if self.trace else 0) for i,b in enumerate(blocks)]
        for (address,old),new in zip(original,payloads,strict=True):
            if len(old)!=len(new):
                raise ValueError('R63 block length')
            write_code(address,new)
            if C.string_at(address,len(new))!=new:
                raise RuntimeError('R63 setup verification failed')

    def report(self):
        info=dict(sha256=self.sha,diagnostic=self.trace)
        if self.trace:
            info['counts']={hex(b['entry']):n for b,n in zip(self.blocks,self.counts,strict=True)}
            C.memset(C.addressof(self.counts),0,C.sizeof(self.counts))
        return info
