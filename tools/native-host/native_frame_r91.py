"""Opt-in R91 stage driver. Only the pinned standalone numerical worker."""
import ctypes as C
import hashlib
import struct
import threading

from native_layout_r63 import TIMED, emit
from native_position_center import relative_call
from native_update import P, jump, verify_native_image, write_code
from native_due_r71 import library

BODIES=(
    (0x1400a3a,0x140123f,'b94358fa44eeb9042faf1af7716861774fe60da904358792c1c6a69d263d1226'),
    (0x14031ee,0x1403292,'c20f5d72281ba6e14143b3f76a237028234fce346ad433d4bccc0cb73cabf2dd'),
    (0x14012c0,0x14014ec,'e315b5137b58bda81aac1eb51d84c5a8b2b7c3bc224113cca3752b64cbbb32b5'),
    (0x12ae4c0,0x12ae4f9,'86247200d45e8dd621cdda69c93afa278c139a108938476edc78bb65cd23bdb4'),
    (0x14452a0,0x14452d1,'fe5db7996142b27b8fcd39684c6b2523bb9b8ce3e73b10028dcb2c0862920497'),
    (0x1579980,0x15799c2,'75855ba5e5d94499575f992d0ec6b1feb4e66ec14e9584c8eaa49ccccae79783'),
    (0x15796c0,0x1579739,'573a75b1a6b47d300d3ed8438c9823bc88f6e79dcf6dbcb4219adf60302b156a'),
    (0x12aea40,0x12aeaf4,'806570839e9b687e9358d5f9f215c8364660d66aee19da899f23b5448a75746f'),
    (0x12aec00,0x12aec93,'2597eab4e4ff19267fe12d99a08aa1dbed3cfffc9eee03e2ff8df7a5113e841e'))
# Both sites start after native metadata/stack setup. Preserve the published
# table and tail in the first, and the rbp+20 battle home in the second.
SITES=((0x1400a3a,0x14011bc,'4889f1','ba_progress91'),
       (0x14031ee,0x1403292,'48894d20','ba_party91'))
COUNTS=('progress','decision_first','decision_second','party','actors','custom','suppressed',
        'cold_dispatch','special','pre_team','post_team','virtual')
STAGES=('enter','early_timers','before','decisions','pre_teams','entities','effects',
        'post_teams','events','late_timers','finish','party_inside_entities')


def bridge(start,stop,prefix,target):
    code=bytes.fromhex(prefix)
    code+=relative_call(start+len(code),target)
    code+=b'\xe9'+struct.pack('<i',stop-start-len(code)-5)
    if len(code)>14: raise ValueError('R91 site overrun')
    return code.ljust(14,b'\x90')


def validate(at,dots):
    for begin,end,sha in BODIES:
        code=at(begin,end-begin)
        if begin==0x12aec00:
            rel=struct.unpack_from('<i',code,0x5d)[0]
            expected=jump(dots)
            if code[0x5c]!=0xe8 or at(begin+0x61+rel,len(expected))!=expected:
                raise ValueError('R91 expected the R71 dot update')
            code=code[:0x5c]+bytes.fromhex('e88f390400')+code[0x61:]
        if hashlib.sha256(code).hexdigest()!=sha:
            raise ValueError(f'R91 unexpected body at {begin:#x}')
    if at(0x4dfd8b0,1)!=b'\xc3':
        raise ValueError('R91 iterator disposal must be empty')


class Frame:
    def __init__(self,runtime,game,memo):
        base=verify_native_image(runtime,game)
        w=self.window=runtime.mark_window
        layout=runtime.layout63
        if (runtime.module_paths()['UnityPlayer.dll'] or not memo.events or memo.events.shadow
                or w.diagnostic or any(w.data) or not runtime.static81 or C.sizeof(P)!=8
                or layout.sha!=TIMED or not runtime.entity_traversal):
            raise RuntimeError('R91 needs the pinned standalone R83 worker')
        dots=C.cast(library(runtime).ba_dots71,P).value
        validate(lambda p,n:C.string_at(base+p,n),dots)
        block,=[v for v in layout.blocks if v['entry']==0x1400440]
        if (block['end']!=SITES[0][0] or
            C.string_at(base+block['start'],block['end']-block['start'])!=emit(block,base,0)):
            raise ValueError('R91 unexpected table setup')
        self.owner=threading.get_ident()
        self.sha=memo.sha
        self.lib=lib=memo.lib
        self.sites=[]
        for rva,stop,prefix,name in SITES:
            pc=base+rva
            code=bridge(pc,base+stop,prefix,C.cast(getattr(lib,name),P).value)
            self.sites.append((pc,C.string_at(pc,len(code)),code))
        lib.ba_bind91.argtypes,lib.ba_bind91.restype=[P,P,P],C.c_int
        if not lib.ba_bind91(base,C.addressof(w.data),dots): raise RuntimeError('R91 bind')
        lib.ba_read91.argtypes,lib.ba_read91.restype=[C.POINTER(C.c_uint64),C.c_size_t],C.c_int
        self.trace,self.counts,_=self.read()
        self.mode=0
        self.select(1)

    def idle(self):
        if self.owner!=threading.get_ident() or any(self.window.data[:2]):
            raise RuntimeError('R91 active or wrong owner')
        for pc,old,new in self.sites:
            if C.string_at(pc,len(old))!=(new if self.mode else old):
                raise RuntimeError('R91 site changed')

    def select(self,mode):
        if mode not in (0,1): raise ValueError('R91 mode')
        self.idle()
        if mode!=self.mode:
            for pc,old,new in self.sites:
                write_code(pc,new if mode else old)
            self.mode=mode
            self.idle()

    def read(self):
        n=len(COUNTS)
        buf=(C.c_uint64*(n+len(STAGES)+1))()
        trace=self.lib.ba_read91(buf,len(buf))
        if trace not in (0,1) or bool(trace)!=bool(buf[-1]): raise RuntimeError('R91 trace')
        return bool(trace),dict(zip(COUNTS,buf[:n],strict=True)),list(buf[n:])

    def report(self):
        self.idle()
        trace,data,time=self.read()
        if trace!=self.trace or (not self.mode and any(data.values())): raise RuntimeError('R91 state')
        info=dict(sha256=self.sha,diagnostic=trace,mode=self.mode,frames=data['progress'])
        if trace:
            info.update(counts=data,ticks=dict(zip(STAGES,time[:-1],strict=True)),frequency=time[-1])
        return info
