"""R75. Only enable in a pinned R74 standalone worker before R61 binds."""
import ctypes as C
import hashlib
import struct

from native_conditions_r68 import HEAD,UNWIND,SITE,HANDLER,REGIONS,EXPECTED
from native_position_center import relative_call
from native_update import P,jump,entry_trampoline,verify_native_image,write_code

MORE=((0x12db220,605),(0xa606590,7),(0x9eb0950,1),(0x9dbfe10,85))
SHA='c679d7117dbe24bedd75414bfd028c02ea2ed1076b73f7b2a206ea0f9fb24c28'
FIELDS=('watch','keep','local','calls','other','single','logical','skipped',
        'reads','positive','checked','different','order')
WATCH=0x12db2fe
SITES=((WATCH,0x12db316),(SITE,0x15c571b))


def dispatch(base,index,target):
    start,end=SITES[index]
    code=relative_call(base+start,target)
    if index==0:
        code+=bytes.fromhex('85c0 0f84')+struct.pack('<i',0x12db44f-start-13)
    code+=b'\xe9'+struct.pack('<i',end-start-len(code)-5)
    if len(code)>end-start: raise RuntimeError('Passive region too short')
    return code.ljust(end-start,b'\x90')


def validate(row,shadow):
    if set(row)!=set(FIELDS) or any(type(n)!=int or n<0 for n in row.values()):
        raise ValueError('R75 counter type')
    fast=row['single']+row['logical']
    if (row['watch']!=row['keep']+row['local'] or row['different']
            or row['calls']!=row['other']+fast or row['positive']>fast
            or row['checked']!=(fast if shadow else 0) or row['skipped']>row['logical']
            or row['reads']!=fast+row['logical']-row['skipped']):
        raise ValueError('R75 passive counters or shadow mismatch')
    return row


def report(fn):
    vals=(C.c_uint64*len(FIELDS))()
    mode=fn(vals,len(vals))
    if mode not in (0,1): raise RuntimeError('R75 diagnostic mode')
    return dict(shadow=bool(mode),counts=validate(dict(zip(FIELDS,vals,strict=True)),bool(mode)))


def install(runtime,game):
    filters=runtime.filters58
    lib=filters.lib
    if not hasattr(lib,'ba_center74') or hasattr(lib,'ba_counts73'):
        raise ValueError('R75 requires the R74 production traversal')
    shadow=hasattr(lib,'ba_condition_counts68')
    filters.passive=getattr(lib,'ba_counts75',None)
    if filters.passive:
        filters.passive.argtypes,filters.passive.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    elif shadow:
        raise ValueError('Shadow without instrumentation')
    base=verify_native_image(runtime,game)
    scope=getattr(runtime,'mark_window',None)
    if runtime.module_paths()['UnityPlayer.dll'] or not scope or scope.diagnostic or any(scope.data):
        raise RuntimeError('R68 requires the idle standalone R55 window')
    h=hashlib.sha256()
    for entry,n in REGIONS:
        h.update(C.string_at(base+entry,n))
    if (h.hexdigest()!=EXPECTED or C.string_at(base+HANDLER,len(HEAD))!=HEAD
            or C.string_at(base+0xcd5f90c,len(UNWIND))!=UNWIND
            or C.string_at(base+SITE,5)!=relative_call(base+SITE,base+0x122a7f0)):
        raise RuntimeError('Condition code changed or helper installed too late')
    corlib=runtime.api('get_corlib',P)()
    cls=runtime.api('class_from_name',P,P,C.c_char_p,C.c_char_p)
    small,large=(cls(corlib,b'System',name) for name in (b'Int32',b'Int64'))
    if hashlib.sha256(b''.join(C.string_at(base+p,n) for p,n in MORE)).hexdigest()!=SHA:
        raise RuntimeError('R75 unexpected passive constructor or provider')
    original=base+HANDLER
    if shadow:
        original=entry_trampoline(original,HEAD,UNWIND)
    lib.ba_bind_condition68.argtypes,lib.ba_bind_condition68.restype=[P]*5,C.c_int
    if not lib.ba_bind_condition68(base,C.addressof(scope.data),small,large,original):
        raise RuntimeError('Condition helper binding failed')
    filters.original75=tuple(C.string_at(base+s,e-s) for s,e in SITES)
    edits=[dispatch(base,i,C.cast(fn,P).value) for i,fn in enumerate((lib.ba_watch75,lib.ba_predicate75))]
    if shadow:
        tap=jump(C.cast(lib.ba_condition_tap68,P).value)
        write_code(base+HANDLER,tap.ljust(len(HEAD),b'\x90'))
    for (s,e),code in zip(SITES,edits,strict=True):
        write_code(base+s,code)
        if C.string_at(base+s,e-s)!=code: raise RuntimeError('R75 passive code readback')
