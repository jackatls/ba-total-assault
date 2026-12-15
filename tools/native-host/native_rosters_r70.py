"""Guarded traversal of target candidates and synchronous conditions."""
import ctypes as C
import hashlib
import struct

from native_position_center import relative_call
from native_update import P, write_code

REGIONS=((0x1321170,0x45a),(0x1273d50,0x33d),(0x6dc9a10,0x80),(0x4dfd870,0xf8),
         (0xfa650,9),(0x3ea0,5),(0x1150,1),(0x5aaf2f0,25),(0x461d50,5),
         (0x6dc8bb0,0xd7),(0x1321660,0x33b))
EXPECTED='412b0ebf61b8bc2c4dd5f7d8de0e58a655287015096c2590c2053a970b3ee23f'
FIELDS=('calls','opened','fallback','seen','end','early','skip','tested',
        'passed','mutation','checked','different','order')
SITES=((0x13212c0,0x13212ff,0x132131c,0x13215b0,'ba_collect70'),
       (0x1273df7,0x1273e2f,0x1273e4c,0x127406b,'ba_every70'))


def dispatch(base,row,target):
    start,slow,slot,done,name=row
    # Both sites hold untouched nonvolatile registers for the receiver,
    # battle parameters and source collection. The first passes its RBP
    # as an extra argument so no battle-specific state lives outside the call.
    b=bytearray.fromhex('4889d9 4889fa 4989f0')
    if name=='ba_collect70':
        b.extend(bytes.fromhex('4d89e1 48896c2420'))  # r9=r12, [rsp+32]=rbp
    else:
        b.extend(bytes.fromhex('4d89f1'))             # r9=r14
    b.extend(relative_call(base+start+len(b),target))
    # Cases 0, 1, 2 and a real method slot. No matching slot goes to the
    # original interface fallback. A known slot can still use the old loop.
    def branch(op,addr):
        b.extend(bytes.fromhex(op))
        b.extend(struct.pack('<i',addr-(start+len(b)+4)))
    iface=0xdd41be0 if name=='ba_collect70' else 0xdd40e08
    b.extend(b'\x48\x8b\x15'+struct.pack('<i',iface-start-len(b)-7))
    branch('4885c0 0f84',slow)
    branch('4883f802 0f87',slot)
    if name=='ba_every70':
        b.extend(bytes.fromhex('2401'))  # 1 -> true, 2 -> false
    branch('e9',done)
    if len(b)>slow-start: raise RuntimeError('R70 dispatch size')
    return bytes(b).ljust(slow-start,b'\x90')


def bind_sites(lib,base):
    edits=[]
    for site in SITES:
        dest=C.cast(getattr(lib,site[-1]),P).value
        edits.append((base+site[0],dispatch(base,site,dest)))
    for address,data in edits:
        write_code(address,data)


def install(lib,base,scope):
    if scope.diagnostic or any(scope.data) or hasattr(lib,'ba_trace58'):
        raise RuntimeError('R70 requires a clean R55 scope and the non-counting R58 path')
    if hashlib.sha256(b''.join(C.string_at(base+r,n) for r,n in REGIONS)).hexdigest()!=EXPECTED:
        raise RuntimeError('R70 traversal code does not match the standalone build')
    bind=lib.ba_bind_rosters70
    bind.argtypes,bind.restype=[P,P],C.c_int
    if not bind(base,C.addressof(scope.data)): raise RuntimeError('R70 bind')
    bind_sites(lib,base)
    fn=getattr(lib,'ba_roster_counts70',None)
    if fn:
        fn.argtypes,fn.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
    return fn


def check(row,shadow):
    if set(row)!=set(FIELDS) or any(type(x) is not int or x<0 for x in row.values()):
        raise ValueError('Invalid R70 counters')
    if (row['calls']!=row['opened']+row['fallback'] or row['opened']!=row['end']+row['early']
            or row['seen']!=row['skip']+row['tested'] or row['tested']<row['passed']
            or row['mutation'] or row['different']
            or not shadow and row['checked']):
        raise ValueError('R70 iteration discrepancy')
    return row


def report(fn):
    n=len(FIELDS)
    data=(C.c_uint64*(n*2))()
    mode=fn(data,n*2)
    if mode not in (0,1): raise RuntimeError('R70 trace mode')
    results={'shadow':bool(mode)}
    for index,name in enumerate(('candidates','conditions')):
        r=check(dict(zip(FIELDS,data[index*n:(index+1)*n],strict=True)),mode)
        expected=r['opened']+2*r['seen']+r['end']+(r['tested'] if not index else 0)
        if r['checked']!=(expected if mode else 0):
            raise RuntimeError('R70 check count mismatch')
        results[name]=r
    return results
