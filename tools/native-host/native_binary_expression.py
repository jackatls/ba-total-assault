"""Replace only the exact-build binary expression visitor in the offline worker."""
import ctypes as C

from native_update import P, entry_trampoline, jump, sha256, verify_native_image, write_code

VISITOR = 0x1235860
VISITOR_UNWIND = 0xCD27224
PROLOGUE = bytes.fromhex('41565657534883ec284889d74889ce')
UNWIND_INFO = bytes.fromhex('01090500094205300470036002e00000')


def install_binary_expression(runtime, game, library):
    base = verify_native_image(runtime, game)
    entry = base + VISITOR
    if (C.string_at(entry, len(PROLOGUE)) != PROLOGUE
            or C.string_at(base + VISITOR_UNWIND, len(UNWIND_INFO)) != UNWIND_INFO):
        raise RuntimeError('Unexpected binary expression visitor or Win64 unwind data')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_binary_expression
    bind.argtypes, bind.restype = [P, P], None
    target = C.cast(helper.ba_visit_binary_expression, P).value
    bind(base, entry_trampoline(entry, PROLOGUE, UNWIND_INFO))
    write_code(entry, jump(target).ljust(len(PROLOGUE), b'\x90'))
    runtime.binary_expression = helper
    return {'name': 'direct_native_binary_expression_operands', 'helper_sha256': sha256(library)}
