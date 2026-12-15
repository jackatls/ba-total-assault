"""R73 per-site metadata reuse. Standalone 480345, with R72 installed."""
import ctypes as C
import hashlib
import struct

from native_position_center import relative_call
from native_update import P,write_code

SITES=(
    (0x126fcd5,0x126fd10,0x126fd61,'head'),
    (0x126fd9d,0x126fdf0,0x126fdf0,'rsi'),
    (0x126fe0e,0x126fe60,0x126fe60,'rsi'),
    (0x126ff81,0x126ffde,0x126ffde,'rsi'),
    (0x137cccd,0x137cd2c,0x137cd2c,'spill'),
    (0x137cd5d,0x137cdb0,0x137cdb0,'r15'),
    (0x137cdce,0x137ce20,0x137ce20,'r15'),
    (0x137cf40,0x137cf9e,0x137cf9e,'rsi'),
    (0x1335564,0x13355bc,0x13355bc,'rsi'),
    (0x133563d,0x1335690,0x1335690,'rsi'),
    (0x13356e3,0x1335740,0x1335740,'rsi'),
    (0x1335790,0x13357e0,0x13357e0,'rdi'),
    (0x1335816,0x1335870,0x1335870,'rdi'),
    (0x13359f3,0x1335a4c,0x1335a4c,'rsi'),
    (0x1335d47,0x1335d9e,0x1335d9e,'rsi'),
    (0x1335eee,0x1335f3e,0x1335f3e,'rsi'),
    (0x12cf430,0x12cf480,0x12cf480,'rsi'),
    (0x12cf4a1,0x12cf500,0x12cf500,'rsi'),
    (0x12cf66e,0x12cf6bc,0x12cf6bc,'rsi'),
    (0x12cf700,0x12cf750,0x12cf750,'rsi'),
    (0x12cf771,0x12cf7d0,0x12cf7d0,'rsi'),
    (0x12cf978,0x12cf9ce,0x12cf9ce,'rsi'),
    (0x12cfa16,0x12cfa6c,0x12cfa6c,'rsi'),
    (0x12cfaa4,0x12cfafc,0x12cfafc,'rsi'),
    (0x12cfb40,0x12cfb90,0x12cfb90,'rsi'),
    (0x12cfbb1,0x12cfc10,0x12cfc10,'rsi'),
    (0x12cfdd2,0x12cfe2e,0x12cfe2e,'rsi'),
    (0x12d0658,0x12d06ae,0x12d06ae,'rsi'),
    (0x2cf4f88,0x2cf4fbf,0x2cf4fe4,'count'),
)
REGIONS=tuple((s,e-s) for s,e,_,_ in SITES)+(
    (0x126fd10,0x55),(0x2cf4f60,0x98),(0x41ca90,0x75),(0x41c7f0,0x296))
EXPECTED='1491c65404914cd05456789cff6a019faf57808867ce6163a6ff9f5cc60d0a9f'
FIELDS=('calls','outside','direct','variance','hit','fill','replace','checked',
        'different','order','alternate')
LANES=('center','projectile','target','entity','count')
GROUP=(0,)*4+(1,)*4+(2,)*8+(3,)*12+(4,)


def dispatch(base,i,original,target):
    site,end,resume,reg=SITES[i]
    # Preserve the RIP-relative interface load at the same address.
    # Count has already materialized the interface in RDX.
    if reg!='count' and original[:3]!=bytes.fromhex('488b15'):
        raise RuntimeError('R73 unexpected interface load')
    b=bytearray(original[:7] if reg!='count' else b'')
    prefix={'rsi':'4889f1','rdi':'4889f9','r15':'4c89f9','count':'4889f1','head':'',
            'spill':'48897528 4c89f9'}[reg]
    b.extend(bytes.fromhex(prefix))
    b.extend(b'\x41\xb8'+struct.pack('<I',i))
    b.extend(relative_call(base+site+len(b),target))
    if reg=='head': b.extend(bytes.fromhex('488b4dd8'))
    b.extend(b'\xe9'+struct.pack('<i',resume-site-len(b)-5))
    if len(b)>end-site or len(original)!=end-site: raise RuntimeError('R73 entry length')
    return bytes(b).ljust(end-site,b'\x90')


def select(lib):
    center=getattr(lib,'ba_center74',None)
    all_sites=getattr(lib,'ba_interface73',None)
    if (center is None)==(all_sites is None):
        raise RuntimeError('Expected one interface implementation')
    return (SITES,all_sites) if center is None else (SITES[:4],center)


def install(runtime,base):
    f=runtime.filters58
    sites,entry=select(f.lib)
    if (f.route or f.trace or f.rosters or f.due or not getattr(runtime,'position_center',None)
            or hasattr(f.lib,'ba_only_census72') or runtime.mark_window.diagnostic):
        raise RuntimeError('R73 requires the R72 stack and no earlier probes')
    if hashlib.sha256(b''.join(C.string_at(base+s,n) for s,n in REGIONS)).hexdigest()!=EXPECTED:
        raise RuntimeError('R73 interface sites or runtime changed')
    f.lib.ba_reset73.argtypes,f.lib.ba_reset73.restype=[],None
    f.interface=getattr(f.lib,'ba_counts73',None)
    if f.interface:
        f.interface.argtypes,f.interface.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    original=tuple(C.string_at(base+s,e-s) for s,e,_,_ in SITES)
    f.original73=original[:len(sites)]
    target=C.cast(entry,P).value
    edits=[(base+s,dispatch(base,i,f.original73[i],target)) for i,(s,*_) in enumerate(sites)]
    for addr,code in edits: write_code(addr,code)
    # Also check the untouched sites. Reject any accidental wider activation.
    for i,(s,e,_,_) in enumerate(SITES):
        expected=edits[i][1] if i<len(sites) else original[i]
        if C.string_at(base+s,e-s)!=expected:
            raise RuntimeError(f'Interface region {i} does not match selected variant')


def check(row,shadow):
    if set(row)!=set(FIELDS) or any(type(v) is not int or v<0 for v in row.values()):
        raise ValueError('R73 counter fields')
    lookups=row['direct']+row['variance']
    if (row['calls']!=row['outside']+lookups+row['hit'] or row['different']
            or row['fill']>lookups or row['replace']>row['fill'] or row['alternate']>row['hit']
            or row['checked']!=(row['hit']+row['fill'] if shadow else 0)):
        raise ValueError('R73 metadata lookup mismatch')
    return row


def report(fn,count=len(SITES)):
    if count not in (4,len(SITES)): raise ValueError('Unexpected interface site count')
    data=(C.c_uint64*(count*len(FIELDS)))()
    mode=fn(data,len(data))
    if mode not in (0,1): raise RuntimeError('R73 trace mode')
    sites=[]
    for i in range(0,len(data),len(FIELDS)):
        row=dict(zip(FIELDS,data[i:i+len(FIELDS)],strict=True))
        sites.append(check(row,bool(mode)))
    return dict(shadow=bool(mode),sites=sites)
