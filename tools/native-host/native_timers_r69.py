"""Guard and audit the optional R69 late timer specialization."""
import ctypes as C
import hashlib
from native_update import P

REGIONS=((0x995ad60,349),(0x995af60,349),(0x56c07a0,64),(0x56c3620,64),
         (0x56be1e0,20),(0x56c0830,23),(0x461d50,5))
DIGEST='d51bedd099f7d5a25e49f04ebe86d9b627a608177c0e4ddcb4876a946b7a8d5c'
KEYS=('attempts','first','second','advanced','terminal','fallback','different')


def verify_bind(lib,base):
    block=b''.join(C.string_at(base+start,size) for start,size in REGIONS)
    if hashlib.sha256(block).hexdigest()!=DIGEST:
        raise RuntimeError('R69 timer image mismatch')
    if hasattr(lib,'ba_read_timers69')!=hasattr(lib,'ba_trace54'):
        raise RuntimeError('Mixed R69 timing and diagnostic builds')
    bind=lib.ba_bind_timers69
    bind.argtypes,bind.restype=[P],C.c_int
    if not bind(base):
        raise RuntimeError('R69 timer binding rejected')


def check(counts):
    if (set(counts)!=set(KEYS) or any(type(v) is not int or v<0 for v in counts.values())
            or counts['different'] or counts['advanced']!=counts['first']+counts['second']
            or counts['attempts']!=counts['advanced']+counts['terminal']+counts['fallback']):
        raise ValueError('R69 transition disagreement')
    return counts


def report(lib):
    read=lib.ba_read_timers69
    read.argtypes,read.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    buf=(C.c_uint64*len(KEYS))()
    shadow=read(buf,len(KEYS))
    if shadow not in (0,1): raise RuntimeError('R69 trace mode')
    return dict(shadow=bool(shadow),counts=check(dict(zip(KEYS,buf,strict=True))))
