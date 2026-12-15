"""Exercise both emitted operations on a private bitmap, never on a battle heap."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as C
import hashlib
import json
import os
from pathlib import Path
import random
import threading

from native_marks_r55 import SITES, operation, stack_limits

U=C.c_uint64
P=C.c_void_p
D=C.c_uint32
WORDS=32768


def check(base):
    data=(U*3).from_address(base+4096)
    bitmap=(U*WORDS).from_address(base+8192)
    lo,hi=stack_limits()
    results=[]
    for index,(_,_,_,site,size,exit_pc) in enumerate(SITES):
        for count in (False,True):
            addr=base+256*(index*2+int(count))
            end=addr+exit_pc-site
            code=operation(addr,size,end,base+8192,base+4096,base+4112 if count else None)
            assert addr+len(code)<=end<addr+256
            C.memmove(addr,code,len(code))
            C.c_ubyte.from_address(end).value=0xc3
            results.append(dict(site=hex(site),count=count,sha256=hashlib.sha256(code).hexdigest()))
    kernel=C.WinDLL('kernel32',use_last_error=True)
    kernel.VirtualProtect.argtypes=[P,C.c_size_t,D,C.POINTER(D)]
    kernel.FlushInstructionCache.argtypes=[P,P,C.c_size_t]
    if not kernel.VirtualProtect(base,4096,0x20,C.byref(D())) or not kernel.FlushInstructionCache(-1,base,4096):
        raise C.WinError(C.get_last_error())
    for i,row in enumerate(results):
        # Win64 entry: RDX = bit, R8 = word index. RCX is unused.
        run=C.CFUNCTYPE(None,U,U,U)(base+256*i)
        rng=random.Random(5513)
        calls=duplicates=0
        expected=[0]*WORDS
        data[:]=[0,0,0]
        C.memset(base+8192,0,C.sizeof(bitmap))
        for active in (False,True,False,True):
            data[:2]=(lo,hi) if active else (0,0)
            for page in [0,63,64,65,2**21-1]+[rng.randrange(2**21) for _ in range(2000)]:
                for alias in (page,page+2**21,page):
                    bit=1<<(alias&63)
                    word=(alias>>6)&(WORDS-1)
                    if row['count'] and active and expected[word]&bit: duplicates+=1
                    run(0,bit,word)
                    calls+=1
                    expected[word]|=bit
                    assert bitmap[word]==expected[word] and data[2]==duplicates
            assert list(bitmap)==expected
            # Clearing between scopes must be observed even at the same address.
            data[:2]=(0,0)
            C.memset(base+8192,0,C.sizeof(bitmap))
            expected=[0]*WORDS
        data[:2]=(lo,hi)
        sync=threading.Barrier(4,timeout=30)

        def foreign(worker):
            low,high=stack_limits()
            assert high<=lo or low>=hi
            sync.wait()
            for _ in range(16):
                for j in range(worker,64,4):
                    run(0,1<<j,0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(foreign,range(4)))
        assert bitmap[0]==2**64-1 and sum(bitmap[1:])==0 and data[2]==duplicates
        data[:2]=(0,0)
        row.update(calls=calls,skipped=duplicates,other_threads=4*16*16)
    return results


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if not __debug__ or os.name!='nt' or C.sizeof(P)!=8 or os.environ.get('PROCESSOR_ARCHITECTURE')!='AMD64':
        p.error('Run with assertions on x64 Windows')
    k=C.WinDLL('kernel32',use_last_error=True)
    k.VirtualAlloc.argtypes,k.VirtualAlloc.restype=[P,C.c_size_t,D,D],P
    k.VirtualFree.argtypes=[P,C.c_size_t,D]
    base=k.VirtualAlloc(None,8192+8*WORDS,0x3000,4)
    if not base: raise C.WinError(C.get_last_error())
    try:
        results=check(base)
    finally:
        if not k.VirtualFree(base,0,0x8000): raise C.WinError(C.get_last_error())
    args.output.write_bytes((json.dumps(results,indent=1)+'\n').encode())
    print(results)


if __name__=='__main__':
    main()
