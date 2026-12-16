"""Preserve the full read barrier in nine generic static getters on offline 480345."""
import ctypes as C
import hashlib
import struct
import threading

from native_update import write_code

GETTERS=(0x53a6e00,0x5327970,0x5326cc0,0x50c6530,0x5328620,0x42c69c0,0x5296b40,0x531cbf0,0x50c4b50)
SIZE=298
OFFSET=0x43
THUNK=0x461e20
FENCE=0x386fd0
EXPECTED='d1b3c9337b5a77bb6ce2e9603c152ae327e534763d3c69e5cb74b052b3c583f1'
# Each getter reserves 40 bytes after saving rsi and rdi. [rsp] is
# the aligned first word of its own unused outgoing argument area.
# The following test rdi,rdi overwrites the condition flags.
INLINE={'inline':bytes.fromhex('0faef06690'),        # mfence, two-byte nop
        'stack':bytes.fromhex('f0830c2400')}         # lock or dword ptr [rsp],0


def edge(site):
    return b'\xe8'+struct.pack('<i',THUNK-site-5)


def version(mode):
    if mode not in ('original',*INLINE):
        raise ValueError('Unknown static read barrier')
    return tuple(edge(p+OFFSET) if mode=='original' else INLINE[mode] for p in GETTERS)


def signature(mode):
    return dict(mode=mode,sites=len(GETTERS),source=EXPECTED,
                installed=hashlib.sha256(b''.join(version(mode))).hexdigest())


def validate(read):
    bodies=[read(p,SIZE) for p in GETTERS]
    if hashlib.sha256(b''.join(bodies)+read(THUNK,5)+read(FENCE,4)).hexdigest()!=EXPECTED:
        raise RuntimeError('Unexpected getter, calling convention or barrier')
    if any(b[OFFSET:OFFSET+5]!=e for b,e in zip(bodies,version('original'),strict=True)):
        raise RuntimeError('Unexpected getter barrier call')


class StaticReads:
    def __init__(self,runtime,keys,mode):
        # Keys has checked the image, metadata and idle R55 worker before this point.
        if (not keys.begin79 or keys.set_trace or keys.trace or runtime.module_paths()['UnityPlayer.dll']
                or runtime.module_paths()['BlueArchive.exe']):
            raise RuntimeError('R81 requires the standalone R79 worker without counters')
        self.base=runtime.dll._handle
        self.window=runtime.mark_window
        self.thread=threading.get_ident()
        self.mode='original'
        validate(lambda p,n:C.string_at(self.base+p,n))
        self.select(mode)

    def current(self):
        return tuple(C.string_at(self.base+p+OFFSET,5) for p in GETTERS)

    def select(self,mode):
        if threading.get_ident()!=self.thread or any(self.window.data[:2]) or self.current()!=version(self.mode):
            raise RuntimeError('R81 requires an idle matching worker')
        codes=version(mode)
        if self.mode!=mode:
            for p,code in zip(GETTERS,codes,strict=True):
                write_code(self.base+p+OFFSET,code)
        if self.current()!=codes:
            raise RuntimeError('Incomplete R81 installation')
        self.mode=mode

    def report(self):
        if self.current()!=version(self.mode) or any(self.window.data[:2]):
            raise RuntimeError('R81 state changed during battle')
        return signature(self.mode)
