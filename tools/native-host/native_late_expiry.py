"""Create the native expiration action only once LateUpdate reaches its use."""
import ctypes as C

from native_entity_traversal import relative_branch
from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code


CAPTURE = 0x1302DD4
CAPTURE_RESUME = 0x1302E11
CREATE = 0x1303454
CREATE_RESUME = 0x130347E
RAISE_NULL = 0x13034D1
OBJECT_CTOR = 0x9EB0950
ORIGINAL_CAPTURE = bytes.fromhex(
    '488b0d45b9a60c e8e0f115ff 4885c0 0f84e8060000 4889c3 4889c1 31d2 e85adbba08'
    '4889d9 4883c110 48895da0 48897310 48894de8 4889f2 e83fef15ff')
ORIGINAL_CREATE = bytes.fromhex(
    '488b0da515a30c e860eb15ff 4885c0 746c 4889c6 4c8b05e106b80c 4889c1 488b55a0 4531c9 e842e7d204')


def install_late_expiry(runtime, game, library):
    base = verify_native_image(runtime, game)
    capture_site, create_site = base + CAPTURE, base + CREATE
    if (C.string_at(capture_site, CAPTURE_RESUME - CAPTURE) != ORIGINAL_CAPTURE
            or C.string_at(create_site, CREATE_RESUME - CREATE) != ORIGINAL_CREATE
            or C.string_at(base + OBJECT_CTOR, 1) != b'\xc3'):
        raise RuntimeError('Unexpected EffectProcessor.LateUpdate instructions')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_late_handler
    bind.argtypes, bind.restype = [P], None
    bind(base)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    dispatch = jump(C.cast(helper.ba_create_late_handler, P).value)
    C.memmove(page, dispatch, len(dispatch))
    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    old = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(old)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())

    # Preserve the original address local and capture the same reference on the stack.
    capture = bytes.fromhex('488975a0 488d45a0 488945e8')
    from native_due_r71 import library as due_library, capture71
    due=due_library(runtime)
    if due:
        capture=capture71(capture_site,base+CAPTURE_RESUME,base,C.cast(due.ba_first71,P).value,capture)
    else:
        capture += relative_branch(b'\xe9', capture_site + len(capture), base + CAPTURE_RESUME)
    create = b'\x48\x8b\x4d\xa0' + relative_call(create_site + 4, page) + b'\x48\x85\xc0'
    create += relative_branch(b'\x0f\x84', create_site + len(create), base + RAISE_NULL)
    create += b'\x48\x89\xc6'
    create += relative_branch(b'\xe9', create_site + len(create), base + CREATE_RESUME)
    write_code(capture_site, capture.ljust(len(ORIGINAL_CAPTURE), b'\x90'))
    write_code(create_site, create.ljust(len(ORIGINAL_CREATE), b'\x90'))
    runtime.late_expiry = helper
    return {'name': 'deferred_native_late_expiration_action', 'helper_sha256': sha256(library)}
