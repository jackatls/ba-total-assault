"""Use typed effect cleanup and an optional stack snapshot for support effects."""
import ctypes as C

from native_entity_traversal import relative_branch
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


REMOVE_ALL = 0x6DCA6D0
COMPACTION = (0x130344A, 0x12F288D, 0x12F2BD0, 0x1555C4B)
CLONE = 0x12F2797
CLONE_RETURN = 0x12F279C
CLONE_CONTINUE = 0x12F27A8
SNAPSHOT_CONTINUE = 0x12F2A42
CLONE_ERROR = 0x12F2C03
ORIGINAL_RETURN = bytes.fromhex('4885c0 0f845e040000 4889c6')


def install_effect_compaction(runtime, game, library, support_snapshot):
    base = verify_native_image(runtime, game)
    for site in COMPACTION:
        if C.string_at(base + site, 5) != relative_call(site, REMOVE_ALL):
            raise RuntimeError(f'Unexpected effect compaction call at {site:#x}')
    if C.string_at(base + 0x792DDF0, 15) != bytes.fromhex('488b41184c8b4128488b494048ffe0'):
        raise RuntimeError('Unexpected native predicate invocation')
    if support_snapshot and (C.string_at(base + CLONE, 5) != relative_call(CLONE, 0x461FC0)
                             or C.string_at(base + CLONE_RETURN, len(ORIGINAL_RETURN)) != ORIGINAL_RETURN):
        raise RuntimeError('Unexpected native support effect snapshot')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_effect_compaction
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    dispatch = jump(C.cast(helper.ba_effect_compaction, P).value)
    C.memmove(page, dispatch, len(dispatch))

    if support_snapshot:
        # Original RCX holds the closed List type, RDI its source, R12 the battle.
        entry = bytes.fromhex('4889ca 4889f9 4d89e0') + jump(C.cast(helper.ba_support_effect_snapshot, P).value)
        C.memmove(page + 0x40, entry, len(entry))
        resume = page + 0x80
        # Sentinel 1 means the helper consumed the snapshot. A normal pointer
        # runs the untouched List constructor and original foreach.
        branch = bytes.fromhex('4883f801 750d 4c896510 4c897de8')
        branch += relative_branch(b'\xe9', resume + len(branch), base + SNAPSHOT_CONTINUE)
        branch += bytes.fromhex('4885c0')
        branch += relative_branch(b'\x0f\x84', resume + len(branch), base + CLONE_ERROR)
        branch += bytes.fromhex('4889c6')
        branch += relative_branch(b'\xe9', resume + len(branch), base + CLONE_CONTINUE)
        C.memmove(resume, branch, len(branch))

    protect = kernel.VirtualProtect
    protect.argtypes = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)]
    protect.restype = C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    previous = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(previous)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())
    for site in COMPACTION:
        address = base + site
        write_code(address, relative_call(address, page))
    if support_snapshot:
        write_code(base + CLONE, relative_call(base + CLONE, page + 0x40))
        redirect = relative_branch(b'\xe9', base + CLONE_RETURN, page + 0x80)
        write_code(base + CLONE_RETURN, redirect.ljust(len(ORIGINAL_RETURN), b'\x90'))
    runtime.effect_compaction = helper
    return {'name': 'native_effect_compaction', 'support_snapshot': support_snapshot,
            'helper_sha256': sha256(library)}
