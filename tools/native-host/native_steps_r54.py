"""R54 optional coroutine iteration for the checked offline runtime only."""
import ctypes as C
import hashlib
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

FUNCTIONS = (
    (0x15eb930,0x15ec1e2,0xcd61e30,0x15ebb52,'ba_update54',
     'fbfb7f913b5d480be301e52cbab24260c68637b7b6a01e380f9e121690393713'),
    (0x15ec420,0x15ecb92,0xcd61e80,0x15ec608,'ba_late54',
     '460da93184fddae72cfe6ec30e511bafdc99bbb8b022f4f67f0e557322c3ea74'))
UNWIND = bytes.fromhex('010f08000f320b300a70096008c006d004e002f0')
FIELDS = ('read','unhandled','other_phase','decrement','advanced','complete',
          'native_post','assigned','confirmed','wrong')
WINDOW = 27


def dispatch(address,target):
    # Both methods reserve 32 bytes plus seven saved GPRs. The incoming x64
    # home area at rsp+96 holds a 16-byte result. Nested calls use their own
    # frame. Neither the original unwind record nor the frame size changes.
    prefix = bytes.fromhex('488d4c2460 4889f2 4189f8')  # &result, manager, index
    # Reload the live descending index, entry and original continuation.
    suffix = bytes.fromhex('8b7c2460 4889c3 ff642468')
    code = prefix + relative_call(address+len(prefix),target) + suffix
    if len(code)>WINDOW: raise RuntimeError('R54 dispatch window')
    return code.ljust(WINDOW,b'\x90')


def install(runtime,game,path):
    base=verify_native_image(runtime,game)
    if runtime.module_paths()['UnityPlayer.dll']:
        raise RuntimeError('Standalone worker required')
    for start,end,unwind,site,_,expected in FUNCTIONS:
        if (hashlib.sha256(C.string_at(base+start,end-start)).hexdigest()!=expected or
                C.string_at(base+unwind,len(UNWIND))!=UNWIND or
                C.string_at(base+site+WINDOW-5,5)!=relative_call(site+WINDOW-5,0x6dc88f0)):
            raise RuntimeError('Unexpected coroutine loop, image or unwind metadata')
    lib=C.CDLL(str(path.resolve(strict=True)))
    if hasattr(lib,'ba_bind_timers69'):
        from native_timers_r69 import verify_bind
        verify_bind(lib,base)
    if hasattr(lib,'ba_bind_chains77'):
        from native_chains_r77 import bind_chains
        bind_chains(lib,runtime)
    bind=lib.ba_bind_steps54_v2
    bind.argtypes,bind.restype=[P,P,P],C.c_int
    if not bind(base,base+0x4a9000,base+0x4a9000+0xab8f295):
        raise RuntimeError('R54 binding failed')
    kernel=C.WinDLL('kernel32',use_last_error=True)
    page=allocate_near_image(kernel,base)
    edits=[]
    for i,(_,_,_,site,name,_) in enumerate(FUNCTIONS):
        target=page+i*32
        code=jump(C.cast(getattr(lib,name),P).value)
        C.memmove(target,code,len(code))
        edits.append((base+site,dispatch(base+site,target)))
    protect=kernel.VirtualProtect
    protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)], C.c_int
    flush=kernel.FlushInstructionCache
    flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
    previous=C.c_uint32()
    if not protect(page,0x1000,0x20,C.byref(previous)) or not flush(P(-1),page,0x1000):
        raise C.WinError(C.get_last_error())
    for site,code in edits: write_code(site,code)
    runtime.steps54_lib=lib
    runtime.steps54_report=dict(sha256=sha256(path),diagnostic=hasattr(lib,'ba_trace54'))


def trace(cleanup,output):
    read=getattr(cleanup,'ba_trace54',None)
    if not read: return None
    read.argtypes,read.restype=[C.POINTER(C.c_uint64),C.POINTER(C.c_uint64),C.c_uint],C.c_uint
    stats=(C.c_uint64*(len(FIELDS)*2))()
    events=(C.c_uint64*(4*7200+16))()
    count=read(stats,events,len(events))
    if count>len(events): raise RuntimeError('R54 trace capacity')
    rows={name:dict(zip(FIELDS,stats[i*len(FIELDS):(i+1)*len(FIELDS)],strict=True))
          for i,name in enumerate(('update','late'))}
    if any(r['wrong'] for r in rows.values()):
        raise RuntimeError('R54 getter disagreement')
    raw=bytes(events)[:8*count]
    (output/'coroutine-boundaries.bin').write_bytes(raw)
    moves=(C.c_uint64*(128*3))()
    get_moves=cleanup.ba_moves54
    get_moves.argtypes,get_moves.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_uint
    n=get_moves(moves,128)
    if n>128: raise RuntimeError('Too many MoveNext methods')
    grouped={hex(moves[3*i]):list(moves[3*i+1:3*i+3]) for i in range(n)}
    for i,name in enumerate(('update','late')):
        if sum(pair[i] for pair in grouped.values())!=rows[name]['advanced']:
            raise RuntimeError('Inconsistent MoveNext counts')
    return dict(steps=rows,boundaries=count,digest=hashlib.sha256(raw).hexdigest(),moves=grouped)
