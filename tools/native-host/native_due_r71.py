"""R71. A read-only no-op check for two expiry passes in the standalone R70 worker."""
import ctypes as C
import hashlib

from native_entity_traversal import relative_branch
from native_position_center import relative_call

REGIONS=((0x12f25f0,0x67d),(0x12fc930,0x39),(0x12fc970,0x1d),(0x6dc8460,0x2a0),
         (0x6dca6d0,0x1e5),(0x6dc99d0,0x36),(0x4dfd870,0x3b),(0x4dfd8b0,1),
         (0x4dfd8c0,0xa8),(0x1302c30,0x989))
EXPECTED='a2bb14520d7c57d32f5b75daff423ace327bc0ae45a8172cbf8e8b7ce8c26708'
FIELDS=('calls','quiet','init','scope','bad','active','callback','other',
        'items','read','empty','checked','different','order')
LANES=('dots','effects')


def setup(lib,base,scope):
    if scope.diagnostic or any(scope.data) or not hasattr(lib,'ba_bind_rosters70'):
        raise RuntimeError('R71 requires the R70 worker and idle R55 scope')
    if hasattr(lib,'ba_roster_counts70') or not hasattr(lib,'ba_first71'):
        raise RuntimeError('R71 requires two methods and the non-counting R70 path')
    if hashlib.sha256(b''.join(C.string_at(base+r,n) for r,n in REGIONS)).hexdigest()!=EXPECTED:
        raise RuntimeError('Unexpected expiry methods')
    fun=getattr(lib,'ba_due_counts71',None)
    if fun:
        fun.argtypes,fun.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    return fun


def library(runtime):
    lib=getattr(getattr(runtime,'filters58',None),'lib',None)
    return lib if hasattr(lib,'ba_dots71') else None


def capture71(site,resume,base,target,capture):
    # Keep the deferred capture in its original stack local. Jump only past
    # the first loop. Owner checks, pending set, RemoveAll and final action
    # retain their native ordering and independent reads of the current list.
    b=bytearray(capture)
    b.extend(bytes.fromhex('4889f9'))  # rcx=processor (rdi)
    b.extend(relative_call(site+len(b),target))
    b.extend(bytes.fromhex('85c0'))
    b.extend(relative_branch(b'\x0f\x84',site+len(b),resume))
    # [rbp+18] and r14 hold the processor. No new pending action in r15.
    # The normal enumerator has completed with no exception pending.
    b.extend(bytes.fromhex('48897d18 4989fe 4531ff be0a000000 4c897d00 4c897d08 31ff'))
    b.extend(relative_branch(b'\xe9',site+len(b),base+0x1303048))
    if len(b)>resume-site: raise RuntimeError('R71 capture region')
    return bytes(b)


def check(d,shadow):
    if set(d)!=set(FIELDS) or any(type(v) is not int or v<0 for v in d.values()):
        raise ValueError('Invalid expiry counters')
    if (d['calls']!=sum(d[k] for k in FIELDS[2:8])+d['quiet']
            or d['quiet']!=d['items']+d['empty'] or d['items']>d['read']
            or d['different'] or d['bad'] or (d['checked']<d['quiet'] if shadow else d['checked'])):
        raise ValueError('R71 expiry discrepancy')
    return d


def report(fun):
    n=len(FIELDS)
    data=(C.c_uint64*(n*2))()
    flag=fun(data,n*2)
    if flag not in (0,1): raise RuntimeError('R71 trace mode')
    result={'shadow':bool(flag)}
    for i,lane in enumerate(LANES):
        result[lane]=check(dict(zip(FIELDS,data[i*n:i*n+n],strict=True)),flag)
    return result
