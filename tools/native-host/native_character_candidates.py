"""Use the original list and callback order without a boxed foreach iterator."""
import ctypes as C

from native_entity_traversal import relative_branch
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


GET = 0x132132A
RETURN = 0x1321333
EPILOGUE = 0x13215B0
ORIGINAL_GET = bytes.fromhex('488b5008 4c89e1 ff10')
SAVE_ENUMERATOR = bytes.fromhex('4989c5 48898590000000')


def install_character_candidates(runtime, game, library):
    base = verify_native_image(runtime, game)
    for address, code in ((GET, ORIGINAL_GET), (RETURN, SAVE_ENUMERATOR), (0x1150, b'\xc3')):
        if C.string_at(base + address, len(code)) != code:
            raise RuntimeError(f'Unexpected character candidate instruction at {address:#x}')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_character_candidates
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    # The original CALL owns the Windows unwind address and shadow space.
    dispatch = bytes.fromhex(
        '4c89e1 4c89c2 4989d8 4989f9 4889742428 '
        '4c8b9518010000 4c89542430 4c8b9520010000 4c89542438 '
        '448b9510010000 4489542440'
    ) + jump(C.cast(helper.ba_character_candidates, P).value)
    C.memmove(page, dispatch, len(dispatch))
    resume = page + 0x80
    # An ordinary pointer enters the untouched foreach. Sentinel 1 indicates
    # the helper already performed the scan and appended matching candidates.
    branch = b'\x48\x83\xf8\x01' + relative_branch(b'\x0f\x84', resume + 4, base + EPILOGUE)
    branch += SAVE_ENUMERATOR
    branch += relative_branch(b'\xe9', resume + len(branch), base + RETURN + len(SAVE_ENUMERATOR))
    C.memmove(resume, branch, len(branch))

    protect = kernel.VirtualProtect
    protect.argtypes = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]
    protect.restype = C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    bridge = b'\x49\x89\xc0' + relative_call(base + GET + 3, page)
    write_code(base + GET, bridge.ljust(len(ORIGINAL_GET), b'\x90'))
    redirect = relative_branch(b'\xe9', base + RETURN, resume)
    write_code(base + RETURN, redirect.ljust(len(SAVE_ENUMERATOR), b'\x90'))
    runtime.character_candidates = helper
    return {'name': 'native_character_candidate_list', 'helper_sha256': sha256(library)}
