"""Two in-place dirty bitmap operations in the checked standalone 480345 worker.

The original address calculation, enable checks, allocator, entry/exit and
unwind ranges are unchanged. Only the current stack of a GC-deferred batch
may reuse a bit already observed set. There is no local copy of the bitmap.
"""
import ctypes as C
import hashlib
import struct

from native_position_center import allocate_near_image
from native_update import verify_native_image, write_code

BITMAP=0xe21d5b0
# Full enclosing method, digest, mark slice, original continuation.
SITES=(
    (0x46e090,81,'98d6b6db7aefd7f28f5fed4e9cf8dfed6bdf9114c9c0c28b91ead2401d47fbf2',
     0x46e0b3,45,0x46e0e0),
    (0x465f10,0x1f2,'f1df4b0a2f2a53d5310c507010f8fe5e8bc0fb8829a1261781329332b6428e4b',
     0x466082,48,0x4660f7),
)


def operation(start, size, exit_pc, bitmap, bounds, counter=None):
    # Both original sites provide the page word index in r8 and the bit in
    # rdx. No calls or stack changes. Flags do not survive the continuation.
    buf=bytearray()
    branches=[]
    labels={'done':exit_pc}

    def rip(op,address):
        buf.extend(bytes.fromhex(op))
        buf.extend(struct.pack('<i',address-start-len(buf)-4))

    def branch(op,name):
        buf.append(op)
        branches.append((len(buf),name))
        buf.append(0)

    rip('4c8d0d',bitmap)                    # lea r9,[bitmap]
    buf.extend(bytes.fromhex('4b8514c1'))   # test [r9+r8*8],rdx
    branch(0x74,'mark')                     # first write, always atomic
    rip('483b25',bounds)                    # cmp rsp,[low]
    branch(0x72,'mark')
    rip('483b25',bounds+8)                  # cmp rsp,[high]
    if counter is None:
        branch(0x72,'done')                 # low <= rsp < high
    else:
        branch(0x73,'mark')
        rip('48ff05',counter)               # diagnostic owner only
        branch(0xeb,'done')
    labels['mark']=start+len(buf)
    buf.extend(bytes.fromhex('f04b0914c1')) # lock or [r9+r8*8],rdx
    if exit_pc!=start+size:
        branch(0xeb,'done')
    if len(buf)>size:
        raise ValueError('Mark operation exceeds verified slice')
    for i,key in branches:
        buf[i:i+1]=struct.pack('<b',labels[key]-(start+i+1))
    return bytes(buf).ljust(size,b'\x90')


def stack_limits():
    kernel=C.WinDLL('kernel32',use_last_error=True)
    get=kernel.GetCurrentThreadStackLimits
    get.argtypes,get.restype=[C.POINTER(C.c_size_t)]*2,None
    lo,hi=C.c_size_t(),C.c_size_t()
    get(C.byref(lo),C.byref(hi))
    if not 0<lo.value<hi.value:
        raise RuntimeError('R55 requires disjoint Win64 stack limits')
    return lo.value,hi.value


def check_report(report,deferred):
    if (not report or report.get('sites')!=[hex(site[3]) for site in SITES]
            or report.get('batches',0)<=0 or report.get('deferred')!=deferred
            or report.get('diagnostic') is not False or 'duplicates' in report):
        raise ValueError('R55 inactive or diagnostic')
    return report


class MarkWindow:
    def __init__(self,runtime,game,diagnostic=False):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or C.sizeof(C.c_size_t)!=8:
            raise RuntimeError('Only standalone x64 workers supported')
        for start,n,digest,_,_,_ in SITES:
            if hashlib.sha256(C.string_at(base+start,n)).hexdigest()!=digest:
                raise RuntimeError('Unexpected dirty mark or allocation method')
        self.disabled=runtime.api('gc_is_disabled',C.c_bool)
        self.disable=runtime.api('gc_disable',None)
        self.enable=runtime.api('gc_enable',None)
        self.diagnostic=diagnostic
        # Separate data page, never executable. High=0 closes the interval.
        memory=allocate_near_image(C.WinDLL('kernel32',use_last_error=True),base)
        self.data=(C.c_uint64*4).from_address(memory)
        self.data[:]=[0,0,0,0]
        edits=[]
        for j,(_,_,_,site,size,tail) in enumerate(SITES):
            counter=memory+16+j*8 if diagnostic else None
            edits.append((base+site,operation(base+site,size,base+tail,base+BITMAP,memory,counter)))
        self.sites=[hex(r[3]) for r in SITES]
        self.low,self.high=stack_limits()
        self.thread=C.WinDLL('kernel32').GetCurrentThreadId
        self.thread.argtypes,self.thread.restype=[],C.c_uint32
        self.owner=self.thread()
        self.batches=0
        for address,code in edits:
            write_code(address,code)

    def advance(self,batch,count,deferred):
        if self.owner!=self.thread() or self.data[1] or count>600 or count<1:
            raise RuntimeError('Invalid R55 batch or owner')
        if not deferred:
            if self.disabled():
                raise RuntimeError('Already in deferred GC')
            self.disable()
        try:
            if not self.disabled():
                raise RuntimeError('R55 requires deferred GC')
            self.data[0]=self.low
            self.data[1]=self.high
            self.batches+=1
            reserve=getattr(self,'reserve',None)
            if reserve: return reserve.advance(batch,count)
            return batch.advance(count)
        finally:
            self.data[1]=0
            self.data[0]=0
            if store:=getattr(self,'store88',None):
                store.end()
            if audit:=getattr(self,'audit89',None):
                audit.flush()
            if not deferred:
                self.enable()

    def report(self,deferred):
        if any(self.data[:2]):
            raise RuntimeError('Leaked R55 scope')
        report=dict(sites=self.sites,batches=self.batches,diagnostic=self.diagnostic,deferred=deferred)
        if self.diagnostic:
            report['duplicates']=list(self.data[2:])
            self.data[2]=self.data[3]=0
        self.batches=0
        return report
