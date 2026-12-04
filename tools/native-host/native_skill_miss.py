"""Reject absent native skill slots before creating their managed keys."""
import ctypes as C

from native_entity_traversal import relative_branch
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


CHARACTER_LOOKUP = 0x129DF49
SUPPORT_LOOKUP = 0x12F1C7B
NEXT_SUPPORT_SLOT = 0x12F1C70
ORIGINAL_CHARACTER = bytes.fromhex(
    '4c8bb678020000 488b06 488b90300f0000 4889f1 ff90280f0000 4d85f6 0f84aa070000'
    '4c89f1 4489fa 4989c0 4531c9 e8b3b90400')
ORIGINAL_SUPPORT = bytes.fromhex('488b06 4c8bbe48010000 488b9080090000 4889f1 ff9078090000')


def install_skill_miss(runtime, game, library):
    base = verify_native_image(runtime, game)
    character, support = base + CHARACTER_LOOKUP, base + SUPPORT_LOOKUP
    if (C.string_at(character, len(ORIGINAL_CHARACTER)) != ORIGINAL_CHARACTER
            or C.string_at(support, len(ORIGINAL_SUPPORT)) != ORIGINAL_SUPPORT):
        raise RuntimeError('Unexpected native skill lookup instructions')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_skill_miss
    bind.argtypes, bind.restype = [P], None
    bind(base)

    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    for offset, method in enumerate((helper.ba_character_skill_query, helper.ba_support_skill_key)):
        thunk = jump(C.cast(method, P).value)
        C.memmove(page + 32 * offset, thunk, len(thunk))
    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    old = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(old)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())

    # Pass actor, slot, and repository. Resume with the native lookup result.
    first = ORIGINAL_CHARACTER[:7] + bytes.fromhex('4889f1 4489fa 4d89f0')
    first += relative_call(character + len(first), page)
    first += relative_branch(b'\xe9', character + len(first), character + len(ORIGINAL_CHARACTER))

    # The support site expects the key. The sentinel goes to its original miss continuation.
    second = ORIGINAL_SUPPORT[3:10] + bytes.fromhex('4889f1 89fa 4d89f8')
    second += relative_call(support + len(second), page + 32)
    second += bytes.fromhex('4883f8ff')
    miss = base + NEXT_SUPPORT_SLOT
    second += b'\x74' + (miss - (support + len(second) + 2)).to_bytes(1, 'little', signed=True)
    if len(first) > len(ORIGINAL_CHARACTER) or len(second) != len(ORIGINAL_SUPPORT):
        raise RuntimeError('Unexpected native skill lookup patch size')
    write_code(character, first.ljust(len(ORIGINAL_CHARACTER), b'\x90'))
    write_code(support, second)
    runtime.skill_miss = helper
    return {'name': 'native_absent_skill_slots', 'helper_sha256': sha256(library)}
