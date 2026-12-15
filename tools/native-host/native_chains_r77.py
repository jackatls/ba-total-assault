"""R77 checked, single-worker typed traversal inside the R55 window."""
import ctypes as C

FIELDS=('learn','regular','late','wait','first','second','end','chains','longest','checked','different','order')


def bind_chains(lib,runtime):
    marks=getattr(runtime,'mark_window',None)
    if not marks or marks.diagnostic or any(marks.data) or not hasattr(lib,'ba_bind_timers69'):
        raise RuntimeError('R77 requires R69 and an idle R55 window')
    if hasattr(lib,'ba_counts77')!=hasattr(lib,'ba_trace54'):
        raise RuntimeError('Inconsistent R77 diagnostic mode')
    fn=lib.ba_bind_chains77
    fn.argtypes,fn.restype=[C.c_void_p],C.c_int
    if not fn(C.addressof(marks.data)):
        raise RuntimeError('R77 bindings rejected')


def check(row):
    if set(row)!=set(FIELDS) or any(type(x) is not int or x<0 for x in row.values()):
        raise ValueError('Invalid R77 counter type')
    n=row['checked']
    if (row['different'] or row['first']+row['second']!=row['late']
            or n!=row['regular']+row['late']+row['wait']
            or not row['chains']<=n<=row['chains']*row['longest']
            or row['longest']>n or bool(n)!=bool(row['chains'])):
        raise ValueError('Traversal/count mismatch '+str(row))
    return row


def report(lib):
    fn=lib.ba_counts77
    fn.argtypes,fn.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    data=(C.c_uint64*len(FIELDS))()
    mode=fn(data,len(FIELDS))
    if mode not in (0,1): raise RuntimeError('Invalid chain observation mode')
    return dict(shadow=bool(mode),counts=check(dict(zip(FIELDS,data,strict=True))))
