"""Dispatch the four checked coroutine compaction sites to a typed scan."""
import ctypes as C

from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


REMOVE_ALL = 0x6DCA6D0
CLEANUP_SITES = (0x15EBAEF, 0x15EC189, 0x15EC5C7, 0x15ECB39)


def install_coroutine_cleanup(runtime, game, library):
    base = verify_native_image(runtime, game)
    for site in CLEANUP_SITES:
        if C.string_at(base + site, 5) != relative_call(site, REMOVE_ALL):
            raise RuntimeError(f'Unexpected coroutine cleanup call at {site:#x}')
    if C.string_at(base + 0x792DDF0, 15) != bytes.fromhex('488b41184c8b4128488b494048ffe0'):
        raise RuntimeError('Unexpected native predicate dispatch')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_coroutine_cleanup
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    dispatch = jump(C.cast(helper.ba_coroutine_cleanup, P).value)
    C.memmove(page, dispatch, len(dispatch))

    protect = kernel.VirtualProtect
    protect.argtypes = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]
    protect.restype = C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    for site in CLEANUP_SITES:
        address = base + site
        write_code(address, relative_call(address, page))

    runtime.coroutine_cleanup = helper
    return {'name': 'native_coroutine_cleanup', 'helper_sha256': sha256(library)}
