"""Use invocation-local List enumerator storage in CalcPositionCenter."""
import ctypes as C
import struct

from native_update import P, jump, sha256, verify_native_image, write_code

CALC_CENTER = 0x126FBD0
CALC_CENTER_UNWIND = 0xCD2C7DC
GET_ENUMERATOR = 0x126FD65
LIST_GET_ENUMERATOR = 0x6DC9A10
INITIALIZE_LIST_ENUMERATOR = 0x4DFD870
IMAGE_END = 0xEF5A000
PROLOGUE = bytes.fromhex('555657534881ec88000000488dac2480000000')
UNWIND_INFO = bytes.fromhex('1913078513030b01110004300370026001500000')
GET_ENUMERATOR_CALL = bytes.fromhex('488b5008ff10')

WRAPPER_OFFSET = 0
TRAMPOLINE_OFFSET = 0x40
DISPATCH_OFFSET = 0x80
WRAPPER_UNWIND_OFFSET = 0x100
TRAMPOLINE_UNWIND_OFFSET = 0x110
FUNCTION_TABLE_OFFSET = 0x130
PAGE_SIZE = 0x1000
RESERVE_GRANULARITY = 0x10000


def relative_call(address, target):
    return b'\xe8' + struct.pack('<i', target - address - 5)


def allocate_near_image(kernel, base):
    allocate = kernel.VirtualAlloc
    allocate.argtypes, allocate.restype = [P, C.c_size_t, C.c_uint32, C.c_uint32], P
    first = (base + IMAGE_END + RESERVE_GRANULARITY - 1) & -RESERVE_GRANULARITY
    for address in range(first, first + 0x04000000, RESERVE_GRANULARITY):
        if page := allocate(address, PAGE_SIZE, 0x3000, 0x04):
            return page
    raise OSError('Unable to reserve a nearby native position-center code page')


def install_position_center(runtime, game, library):
    base = verify_native_image(runtime, game)
    for rva, expected in ((CALC_CENTER, PROLOGUE), (CALC_CENTER_UNWIND, UNWIND_INFO),
                          (GET_ENUMERATOR, GET_ENUMERATOR_CALL)):
        if C.string_at(base + rva, len(expected)) != expected:
            raise RuntimeError(f'Unexpected position-center instruction or unwind data at {rva:#x}')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_position_enumerator
    bind.argtypes, bind.restype = [P, P], None
    bind(base + LIST_GET_ENUMERATOR, base + INITIALIZE_LIST_ENUMERATOR)

    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)

    # The wrapper reserves outgoing Win64 argument space, followed by 40
    # bytes for the boxed enumerator layout. The original prologue places
    # that temporary storage at rbp+0x50, beyond its incoming home space.
    wrapper = (b'\x48\x83\xec\x58'
               + relative_call(WRAPPER_OFFSET + 4, TRAMPOLINE_OFFSET)
               + b'\x48\x83\xc4\x58\xc3')
    trampoline = PROLOGUE + jump(base + CALC_CENTER + len(PROLOGUE))
    # Native arguments: original instance in rcx, original MethodInfo in rdx,
    # original virtual target in r8, wrapper-local storage in r9.
    dispatch = (bytes.fromhex('488b5008 4c8b00 4c8d4d50')
                + jump(C.cast(helper.ba_position_enumerator, P).value))

    # UNWIND_INFO for the wrapper's sub rsp,0x58. The trampoline copies all
    # original unwind codes and lets the original runtime entry handle its EH
    # scopes after resuming at the end of the prologue. Dispatch is a leaf.
    wrapper_unwind = bytes.fromhex('0104010004a20000')
    trampoline_unwind = b'\x01' + UNWIND_INFO[1:]
    function_table = struct.pack('<IIIIII',
                                 WRAPPER_OFFSET, WRAPPER_OFFSET + len(wrapper), WRAPPER_UNWIND_OFFSET,
                                 TRAMPOLINE_OFFSET, TRAMPOLINE_OFFSET + len(trampoline), TRAMPOLINE_UNWIND_OFFSET)
    for offset, code in ((WRAPPER_OFFSET, wrapper), (TRAMPOLINE_OFFSET, trampoline),
                         (DISPATCH_OFFSET, dispatch), (WRAPPER_UNWIND_OFFSET, wrapper_unwind),
                         (TRAMPOLINE_UNWIND_OFFSET, trampoline_unwind), (FUNCTION_TABLE_OFFSET, function_table)):
        C.memmove(page + offset, code, len(code))

    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    previous = C.c_uint32()
    if not protect(page, PAGE_SIZE, 0x20, C.byref(previous)):
        raise C.WinError(C.get_last_error())
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    if not flush(P(-1), page, PAGE_SIZE):
        raise C.WinError(C.get_last_error())

    ntdll = C.WinDLL('ntdll')
    register = ntdll.RtlAddFunctionTable
    register.argtypes, register.restype = [P, C.c_uint32, C.c_uint64], C.c_ubyte
    if not register(page + FUNCTION_TABLE_OFFSET, 2, page):
        raise RuntimeError('Unable to register position-center code unwind information')

    entry = base + CALC_CENTER
    dispatch_call = base + GET_ENUMERATOR
    write_code(entry, jump(page + WRAPPER_OFFSET).ljust(len(PROLOGUE), b'\x90'))
    write_code(dispatch_call, b'\x90' + relative_call(dispatch_call + 1, page + DISPATCH_OFFSET))
    runtime.position_center = helper
    return {'name': 'position_center_list_enumerator', 'helper_sha256': sha256(library)}
