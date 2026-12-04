"""Install guarded standalone rewrites of native effect constraint predicates."""
import ctypes as C
import struct

from native_position_center import allocate_near_image
from native_update import P, entry_trampoline, jump, sha256, verify_native_image, write_code


SITES = (0x13C3EA0, 0x13C4090, 0x13C4270, 0x13C4420, 0x13C4600, 0x13C47D0)
PROLOGUES = tuple(bytes.fromhex(code) for code in (
    '4156565755534883ec204889d74889ce',
    '4156565755534883ec204889d74889ce',
    '41565657534883ec284889d74889ce',
    '41565657534883ec284889d74889ce',
    '41565657534883ec284889d74889ce',
    '41565657534883ec284889d74889ce',
))
UNWIND = (bytes.fromhex('010a06000a32063005500470036002e0'),
          bytes.fromhex('01090500094205300470036002e00000'))


def install_effect_constraints(runtime, game, library):
    base = verify_native_image(runtime, game)
    for index, (rva, prologue) in enumerate(zip(SITES, PROLOGUES, strict=True)):
        unwind = UNWIND[index >= 2]
        if (C.string_at(base + rva, len(prologue)) != prologue
                or C.string_at(base + 0xCD43E10 + index * 16, len(unwind)) != unwind):
            raise RuntimeError(f'Unexpected effect constraint prologue or unwind at {rva:#x}')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_effect_constraints
    bind.argtypes, bind.restype = [P, C.POINTER(P)], None
    fallbacks = (P * len(SITES))(*(entry_trampoline(base + rva, p, UNWIND[i >= 2])
                                  for i, (rva, p) in enumerate(zip(SITES, PROLOGUES, strict=True))))
    bind(base, fallbacks)
    dispatch = jump(C.cast(helper.ba_check_effect_constraint, P).value)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    for index in range(len(SITES)):
        code = b'\x41\xb9' + struct.pack('<I', index) + dispatch
        C.memmove(page + index * 32, code, len(code))

    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    for index, (rva, prologue) in enumerate(zip(SITES, PROLOGUES, strict=True)):
        write_code(base + rva, jump(page + index * 32).ljust(len(prologue), b'\x90'))
    runtime.effect_constraints = helper
    return {'name': 'direct_native_effect_constraint_scan', 'helper_sha256': sha256(library)}
