"""Short-lived key arguments for four synchronous offline effect scans."""
import ctypes as C
import hashlib
import struct
from native_update import P, sha256, verify_native_image, write_code

KINDS=('stat','dot','status','immune')
FIELDS=('calls','cold','guard','fast','empty','visited','expired','callbacks','hits',
        'checked','shortcuts','mismatches')
PRODUCERS=(0x13040e0,0x12f5010,0x1315b30,0x1306ba0)
SCANS=(0x1303c80,0x12fc070,0x1314c50,0x1306c60)
SITES=(0x12a4a4f,0x12a4a6d,0x12a4a8b,0x12a4aba,0x12f4faf,0x12f4fca,0x12f4ff9)
GROUPS=(0,1,2,3,0,1,3)
REGIONS=((0x12a4a30,149),(0x12f4f90,116),*((p,173) for p in PRODUCERS),
         (0x1303c80,457),(0x12fc070,457),(0x1314c50,810),(0x1306c60,457),
         (0x13057d0,100),(0x12fc990,37),(0x131bd60,89),(0x13078f0,100),
         (0x13960f0,76),(0x11bdf90,7),(0x131bd50,7),(0x9eb0950,1))
EXPECTED='fcbd6c54e737b991e64dbbb1152ad4f726fc57df9a012988ad69969a2525c16c'


def check(rows):
    if set(rows)!=set(KINDS):
        raise ValueError('Missing key-query type')
    for g,c in rows.items():
        if (set(c)!=set(FIELDS) or any(type(n) is not int or n<0 for n in c.values())
                or c['calls']!=c['cold']+c['guard']+c['fast'] or c['cold']>1
                or c['fast']!=c['checked'] or c['empty']+c['hits']>c['fast']
                or c['visited']!=c['expired']+c['callbacks'] or c['hits']>c['callbacks']
                or c['mismatches']):
            raise ValueError(f'R66 {g} checks failed {c}')
    return rows


def edge(src,dst,tail):
    return (b'\xe9' if tail else b'\xe8')+struct.pack('<i',dst-src-5)


class Keys:
    def __init__(self,runtime,game,library):
        base=verify_native_image(runtime,game)
        window=getattr(runtime,'mark_window',None)
        if runtime.module_paths()['UnityPlayer.dll'] or not window or window.diagnostic or any(window.data):
            raise RuntimeError('R66 requires the idle standalone R55 window')
        h=hashlib.sha256()
        for start,n in REGIONS:
            h.update(C.string_at(base+start,n))
        if h.hexdigest()!=EXPECTED:
            raise RuntimeError('Unexpected effect-key code or callback')
        self.lib=lib=C.CDLL(str(library.resolve(strict=True)))
        self.sha=sha256(library)
        self.trace=getattr(lib,'ba_keys_counts66',None)
        entries=[(src,PRODUCERS[g],g==3,'ba_keys_'+KINDS[g]) for src,g in zip(SITES,GROUPS,strict=True)]
        self.begin79=self.set_trace=None
        if hasattr(lib,'ba_begin79'):
            from native_sets_r79 import verify
            entries.extend(verify(base,self))
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
            entries.extend((p+0xa2,scan,True,'ba_seen_'+k)
                           for p,scan,k in zip(PRODUCERS,SCANS,KINDS,strict=True))
        edits=[]
        for src,dst,tail,export in entries:
            if C.string_at(base+src,5)!=edge(src,dst,tail):
                raise RuntimeError(f'Unexpected effect-key site {src:x}')
            addr=C.cast(getattr(lib,export),P).value
            edits.append((base+src,edge(base+src,addr,tail)))
        lib.ba_bind_keys66.argtypes,lib.ba_bind_keys66.restype=[P,P],C.c_int
        if not lib.ba_bind_keys66(base,C.addressof(window.data)):
            raise RuntimeError('R66 binding rejected')
        for addr,code in edits:
            write_code(addr,code)

    def report(self):
        info=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.set_trace:
            from native_sets_r79 import report
            info.update(diagnostic=True,sets=report(self.set_trace))
        if self.trace:
            n=len(FIELDS)
            values=(C.c_uint64*(len(KINDS)*n))()
            self.trace(values)
            info['counts']=check({k:dict(zip(FIELDS,values[i*n:i*n+n],strict=True))
                                  for i,k in enumerate(KINDS)})
        return info
