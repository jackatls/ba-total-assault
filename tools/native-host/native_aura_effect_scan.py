"""Use the standalone helper at the Aura.ApplyAbility effect-query call site."""
import ctypes as C

from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


def install_aura_effect_scan(runtime, game, library):
    base = verify_native_image(runtime, game)
    site = base + 0x1336B49
    if C.string_at(site, 6) != bytes.fromhex('ff90a8040000'):
        raise RuntimeError('Unexpected Aura.ApplyAbility effect query')
    if C.string_at(base + 0x4DFD8B0, 1) != b'\xc3':
        raise RuntimeError('Unexpected List enumerator disposal')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_aura_effect_scan
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    dispatch = jump(C.cast(helper.ba_aura_effect_scan, P).value)
    C.memmove(page, dispatch, len(dispatch))

    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    write_code(site, b'\x90' + relative_call(site + 1, page))
    runtime.aura_effect_scan = helper
    return {'name': 'direct_native_aura_effect_scan', 'helper_sha256': sha256(library)}
