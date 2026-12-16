"""Checked primitive Contains call sites for the offline R66 key helper."""
import ctypes as C
import hashlib

from native_keys_r66 import edge

SITES=((0x1396131,0x5a92e80,True,'ba_contains64'),
       (0x12c945d,0x5a9ec50,True,'ba_contains32'),
       (0x129df40,0x5a9ec50,False,'ba_contains32'))
REGIONS=((0x5a92e80,516),(0x5a96420,172),(0x59babd0,102),(0x59bac40,94),
         (0x11bdee0,7),(0x11bdf00,8),(0x9e84a50,13),(0x5a9ec50,516),
         (0x5aa21f0,171),(0x4c05b20,66),(0x4c05b70,45),(0x9e5a250,3),(0x2d2d830,14),(0x3994740,3))
EXPECTED='f45b0d3c73c6af60b40d213c4b428473c1f03ff69158e642bfe270076ffe716e'
FIELDS='total outside first other fast yes visits collisions checks differences order'.split()


def verify(base,keys):
    if keys.trace: raise ValueError('Use separate R66 and R79 diagnostic runs')
    if hashlib.sha256(b''.join(C.string_at(base+s,n) for s,n in REGIONS)).hexdigest()!=EXPECTED:
        raise RuntimeError('Unexpected primitive set methods')
    lib=keys.lib
    keys.begin79=lib.ba_begin79
    keys.begin79.argtypes,keys.begin79.restype=[],C.c_int
    keys.set_trace=getattr(lib,'ba_counts79',None)
    if keys.set_trace:
        keys.set_trace.argtypes=[C.POINTER(C.c_uint64),C.c_uint]
        keys.set_trace.restype=C.c_int
    keys.original79=tuple(edge(s,t,tail) for s,t,tail,_ in SITES)
    return SITES


def check(rows,shadow):
    if set(rows)!={'u32','u64'}: raise ValueError('R79 widths')
    for v in rows.values():
        if (set(v)!=set(FIELDS) or any(type(x)!=int or x<0 for x in v.values())
                or v['differences'] or v['checks']!=(v['fast'] if shadow else 0)
                or v['total']!=v['outside']+v['other']+v['first']+v['fast']
                or v['yes']>v['fast'] or v['visits']!=v['yes']+v['collisions']):
            raise ValueError(f'R79 diagnostic mismatch {v}')
    return rows


def report(fn):
    n=len(FIELDS)
    values=(C.c_uint64*(2*n))()
    mode=fn(values,len(values))
    if mode not in (0,1): raise RuntimeError('R79 trace mode')
    rows={k:dict(zip(FIELDS,values[i*n:(i+1)*n],strict=True)) for i,k in enumerate(('u32','u64'))}
    return dict(counts=check(rows,bool(mode)),shadow=bool(mode))
