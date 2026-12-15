"""Guarded coroutine lookup and pending-list handling in the standalone R71 worker."""
import ctypes as C
import hashlib
import struct

from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, write_code

REGIONS=((0x15e0cc0,0x529),(0x15eb800,0x114),(0x15eb930,0x8b2),(0x15ec420,0x772),
         (0x6dc95c0,0x30),(0x6dc95f0,0xdb),(0x6dc88f0,0x3f),(0x6dc8bb0,0x63),
         (0x792dce0,0x10e),(0x15ec320,0x4c),(0x15ec2c0,0x4c),(0x15ece40,0x5f),
         (0x792ddf0,15),(0x9eb0950,1))
EXPECTED='e1116c7c5b0e0f97ca44e46b53b7731be0e46af253f4ec424b72125e279eba84'
FIELDS=('calls','outside','init','invalid','capacity','duplicate','flagged','pending',
        'empty','added','hit','miss','read','avoided','checked','different','order','nested')
LANES=('start','stop','update','late')
WATCH=('first','depth','cancelled','finished')
SITES=((0x15e0d76,0x15e0dae,0x15e0f7f,0x15e11de,'ba_start72'),
       (0x15eb85b,0x15eb890,0x15eb904,0x15eb90e,'ba_stop72'),
       (0x15ec14a,0x15ec177,0x15ec18e,0x15ec1d7,'ba_empty72'),
       (0x15ecafa,0x15ecb27,0x15ecb3e,0x15ecb87,'ba_empty72'))
FIRST=0x15e0fec


def verify(lib,base,scope):
    if (not hasattr(lib,'ba_dots71') or not hasattr(lib,'ba_bind_rosters70')
            or hasattr(lib,'ba_due_counts71') or hasattr(lib,'ba_roster_counts70')
            or scope.diagnostic or any(scope.data)):
        raise RuntimeError('R72 requires R71 with idle R55 and no earlier counting modes')
    if hashlib.sha256(b''.join(C.string_at(base+r,n) for r,n in REGIONS)).hexdigest()!=EXPECTED:
        raise RuntimeError('Unexpected coroutine registration or dispatch')
    fn=getattr(lib,'ba_route_counts72',None)
    if bool(fn)!=hasattr(lib,'ba_watch72'): raise RuntimeError('R72 diagnostic mismatch')
    if fn: fn.argtypes,fn.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    return fn


def dispatch(i,base,target):
    site,end,done,null,_=SITES[i]
    b=bytearray()
    def emit(hexcode): b.extend(bytes.fromhex(hexcode))
    def branch(op,rva):
        emit(op)
        b.extend(struct.pack('<i',rva-site-len(b)-4))
    # The registration calls reserve 0x28 bytes. Update/LateUpdate each
    # have seven saved GPRs and use the now dead R54 result in home space.
    if i<2:
        emit('4889f9 4889f2' if i==0 else '4889f1 4889fa')
        emit('4c8d442420')
    else:
        emit('488b5e10 4889f1')
        emit('31d2' if i==2 else 'ba01000000')
        emit('4c8d442460')
    b.extend(relative_call(base+site+len(b),target))
    if not i:
        branch('4885c0 0f84',null)
        emit('807c242000 7408 4889c6')
        branch('e9',done)
        emit('4889c3 4c8d7010')  # Original closure and address of its iterator.
    else:
        branch('807c242000 0f85' if i==1 else '807c246000 0f85',done)
        branch('4885c0 0f84',null)
        emit('4889c3' if i==1 else '4889c7')
    if len(b)>end-site: raise RuntimeError('R72 registration window')
    return bytes(b).ljust(end-site,b'\x90')


def install(runtime,base):
    # R54 and the original cleanup installer check the full update bodies
    # before these four disjoint regions can change.
    filters=getattr(runtime,'filters58',None)
    if not filters or not hasattr(filters.lib,'ba_start72'): return
    if not getattr(runtime,'steps54_lib',None) or not getattr(runtime,'coroutine_cleanup',None):
        raise RuntimeError('R72 requires the R54 iterator and the original cleanup helper')
    edits=[]
    for i,(site,end,*_,name) in enumerate(SITES):
        if C.string_at(base+site,end-site)!=filters.original72[i]:
            raise RuntimeError('Overlapping coroutine experiment')
        addr=C.cast(getattr(filters.lib,name),P).value
        edits.append((base+site,dispatch(i,base,addr)))
    if filters.route:
        kernel=C.WinDLL('kernel32',use_last_error=True)
        page=allocate_near_image(kernel,base)
        # A leaf jump passes the original dispatch slot, iterator and entry
        # to the diagnostic wrapper. No stack adjustment or new saved GPR.
        code=bytes.fromhex('4889c1 4889fa 4989f0')+jump(C.cast(filters.lib.ba_watch72,P).value)
        C.memmove(page,code,len(code))
        protect=kernel.VirtualProtect
        protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)],C.c_int
        flush=kernel.FlushInstructionCache
        flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
        old=C.c_uint32()
        if not protect(page,0x1000,0x20,C.byref(old)) or not flush(P(-1),page,0x1000):
            raise C.WinError(C.get_last_error())
        edits.append((base+FIRST,relative_call(base+FIRST,page).ljust(9,b'\x90')))
    for site,data in edits: write_code(site,data)


def bind(filters,base,scope):
    filters.route=verify(filters.lib,base,scope)
    filters.original72=tuple(C.string_at(base+site,end-site) for site,end,*_ in SITES)


def check(row,lane,shadow):
    if set(row)!=set(FIELDS) or any(type(v) is not int or v<0 for v in row.values()):
        raise ValueError('R72 counter fields')
    allowed={'outside','init','invalid'}
    if lane=='start': allowed.update(('capacity','duplicate','flagged','added'))
    elif lane=='stop': allowed.update(('hit','miss'))
    elif lane in ('update','late'): allowed.update(('pending','empty'))
    else: raise ValueError(lane)
    if (row['calls']!=sum(row[k] for k in allowed) or row['different'] or row['invalid']
            or any(row[k] for k in set(FIELDS[1:12])-allowed)
            or row['nested']>row['calls'] or row['avoided']<row['added']
            or lane!='start' and row['avoided']):
        raise ValueError('R72 counter mismatch')
    checks=4*row['added']+3*row['hit']+2*row['miss']
    if not shadow:
        if row['checked']: raise ValueError('R72 unexpected shadow')
    elif (row['checked']<row['empty'] if lane in ('update','late') else row['checked']!=checks):
        raise ValueError('R72 shadow checks')
    return row


def report(fn):
    n=len(FIELDS)
    data=(C.c_uint64*(len(LANES)*n+len(WATCH)))()
    mode=fn(data,len(data))
    if mode not in (0,1): raise RuntimeError('R72 trace mode')
    result=dict(shadow=bool(mode),watch=dict(zip(WATCH,data[-len(WATCH):],strict=True)))
    for i,lane in enumerate(LANES):
        result[lane]=check(dict(zip(FIELDS,data[i*n:(i+1)*n],strict=True)),lane,bool(mode))
    return result
