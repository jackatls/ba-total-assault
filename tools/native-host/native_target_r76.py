"""Two guarded call sites in the offline R75 worker, before R61 starts."""
import ctypes as C
import hashlib

from native_position_center import relative_call
from native_update import P,verify_native_image,write_code

SITES=((0x137bc55,0x43a7b60),(0x131e2e4,0x137b9e0))
REGIONS=((0x131e288,0x66),(0x9eb0950,1),(0x137b9e0,672),(0x43a7b60,272),
         (0x6dcac30,158),(0x1391460,561),(0x13916a0,561),(0x95ce200,321),
         (0x95cf580,464),(0x95cde40,356),(0x95ce3d0,281),(0x95ce4f0,1614))
SHA='04515aa2ab1f7ff9661fa055c5066d16943e19dc6fb958fb597d44dd1d930aae'
FIELDS=('calls','outside','other','cold','one','many','checked','different','order','items')


def validate(row,shadow):
    if set(row)!=set(FIELDS) or any(type(n)!=int or n<0 for n in row.values()):
        raise ValueError('R76 counter type')
    fast=row['one']+row['many']
    if (row['calls']!=row['outside']+row['other']+row['cold']+fast or row['different']
            or row['checked']!=(fast if shadow else 0)
            or not row['one']+2*row['many']<=row['items']<=row['one']+16*row['many']):
        raise ValueError('R76 target counts or shadow mismatch '+str(row))
    return row


def report(fn):
    vals=(C.c_uint64*len(FIELDS))()
    mode=fn(vals,len(vals))
    if mode not in (0,1): raise RuntimeError('R76 diagnostic mode')
    return dict(shadow=bool(mode),counts=validate(dict(zip(FIELDS,vals,strict=True)),bool(mode)))


def install(runtime,game):
    filters=runtime.filters58
    lib=filters.lib
    if (not getattr(filters,'original75',None) or filters.passive or filters.interface
            or not hasattr(lib,'ba_center74')):
        raise ValueError('R76 requires the R75 production traversal')
    filters.target=getattr(lib,'ba_counts76',None)
    if filters.target:
        filters.target.argtypes,filters.target.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    base=verify_native_image(runtime,game)
    scope=getattr(runtime,'mark_window',None)
    if runtime.module_paths()['UnityPlayer.dll'] or not scope or scope.diagnostic or any(scope.data):
        raise RuntimeError('R76 requires the idle standalone R55 window')
    if hashlib.sha256(b''.join(C.string_at(base+p,n) for p,n in REGIONS)).hexdigest()!=SHA:
        raise RuntimeError('R76 unexpected target sort code')
    filters.original76=tuple(C.string_at(base+s,5) for s,_ in SITES)
    if filters.original76!=tuple(relative_call(base+s,base+t) for s,t in SITES):
        raise RuntimeError('R76 target call changed')
    functions=(lib.ba_bound76,lib.ba_target76)
    edits=[(base+s,relative_call(base+s,C.cast(fn,P).value))
           for (s,_),fn in zip(SITES,functions,strict=True)]
    for addr,code in edits:
        write_code(addr,code)
        if C.string_at(addr,5)!=code: raise RuntimeError('R76 code readback')
