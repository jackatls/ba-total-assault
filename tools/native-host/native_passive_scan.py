"""Install the passive entry scan in the exact-build standalone worker."""
import ctypes as C

from native_entity_traversal import relative_branch
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

ENTRY = 0x12DB322
LOOP = 0x12DB33D
EXIT = 0x12DB46D
NULL_LIST = 0x12DB44F
METHOD_SLOT = 0xDDA1838
DISPOSALS = (0x4F54420, 0x4DFD8B0)
ORIGINAL = bytes.fromhex('488b56184885d20f84200100004c8b050265ac0c488d75a04889f1')


def install_passive_scan(runtime, game, library):
    base = verify_native_image(runtime, game)
    entry = base + ENTRY
    if C.string_at(entry, len(ORIGINAL)) != ORIGINAL:
        raise RuntimeError('Unexpected passive update enumeration setup')
    if any(C.string_at(base + rva, 1) != b'\xc3' for rva in DISPOSALS):
        raise RuntimeError('Unexpected passive iterator disposal')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_passive_scan
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    caller = jump(C.cast(helper.ba_passive_scan, P).value)
    C.memmove(page, caller, len(caller))

    # Restore the original argument setup for the native iterator fallback.
    fallback = page + 0x20
    setup = ORIGINAL[:7] + relative_branch(b'\x0f\x84', fallback + 7, base + NULL_LIST)
    setup += relative_branch(b'\x4c\x8b\x05', fallback + 13, base + METHOD_SLOT)
    setup += ORIGINAL[20:]
    setup += relative_branch(b'\xe9', fallback + len(setup), base + LOOP)
    C.memmove(fallback, setup, len(setup))

    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())

    code = bytes.fromhex('4889f1 488b5518') + relative_call(entry + 7, page) + b'\x84\xc0'
    code += relative_branch(b'\x0f\x85', entry + len(code), base + EXIT)
    code += relative_branch(b'\xe9', entry + len(code), fallback)
    write_code(entry, code.ljust(len(ORIGINAL), b'\x90'))
    runtime.passive_scan = helper
    return {'name': 'direct_native_passive_entry_scan', 'helper_sha256': sha256(library)}
