"""Limit empty removal optimization to verified standalone call sites."""
import ctypes as C

from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

CALLS = (
    (0x12AD36E, 'e84d8f0500', 'ba_apply_immune_remove'),
    (0x12ADAD8, 'e833cc0600', 'ba_apply_status_remove'),
    (0x12AEC5C, 'e88f390400', 'ba_remove_expired_dots'),
    (0x12F19EA, 'e8010c0000', 'ba_remove_expired_dots'),
    (0x130ED39, 'e8b238feff', 'ba_remove_expired_dots'),
)


def install_expiry(runtime, game, library):
    base = verify_native_image(runtime, game)
    for rva, encoded, _ in CALLS:
        expected = bytes.fromhex(encoded)
        if C.string_at(base + rva, len(expected)) != expected:
            raise RuntimeError(f'Unexpected expiry call at {rva:#x}')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_expiry
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    from native_due_r71 import library as due_library
    due=due_library(runtime)
    stubs = {}
    # These leaf jumps preserve the original return address. The helper
    # DLL supplies unwind information for its own stack frames.
    for _, _, name in CALLS:
        if name not in stubs:
            stub = page + len(stubs) * 16
            target = due.ba_dots71 if due and name=='ba_remove_expired_dots' else getattr(helper,name)
            code = jump(C.cast(target, P).value)
            C.memmove(stub, code, len(code))
            stubs[name] = stub

    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    old = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(old)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    for rva, _, name in CALLS:
        address = base + rva
        write_code(address, relative_call(address, stubs[name]))
    runtime.expiry = helper
    return {'name': 'empty_native_expiry_operations', 'helper_sha256': sha256(library)}
