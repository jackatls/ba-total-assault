"""Install a guarded, process-local optimization in the standalone worker."""
import ctypes as C
import hashlib
from pathlib import Path
import struct

P = C.c_void_p
ASSEMBLY_SHA256 = 'acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9'
METADATA_SHA256 = 'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0'
HAS_STATUS_RVA = 0x1316FB0
HAS_STATUS_UNWIND_RVA = 0xCD38FB4
HAS_STATUS_INITIALIZED_RVA = 0xE19E2E2
MATCHES_ANY_INITIALIZED_RVA = 0xE19E2D8
STATUS_CONTAINS_RVA = 0x6B792F0
STATUS_CONTAINS_METHOD_SLOT_RVA = 0xDDD00B8
RAISE_NULL_RVA = 0x461FF0
RAISE_ARRAY_BOUNDS_RVA = 0x462000
# Complete instructions through "mov ebp,edx"; no RIP-relative instructions.
HAS_STATUS_PROLOGUE = bytes.fromhex('4156565755534883ec204489c389d5')
HAS_STATUS_UNWIND = bytes.fromhex('010a06000a32063005500470036002e0')


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def jump(address):
    # RIP-relative indirect jump with the destination at the next instruction.
    return b'\xff\x25\0\0\0\0' + struct.pack('<Q', address)


def verify_native_image(runtime, game):
    game = game.resolve()
    if sha256(game / 'GameAssembly.dll') != ASSEMBLY_SHA256:
        raise ValueError('Update optimization requires the recorded GameAssembly build')
    metadata = game / 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat'
    if sha256(metadata) != METADATA_SHA256:
        raise ValueError('Update optimization requires the recorded metadata build')
    if runtime.module_paths()['BlueArchive.exe']:
        raise RuntimeError('Update optimization is restricted to the standalone worker')
    return runtime.dll._handle


def write_code(address, code):
    kernel = C.WinDLL('kernel32', use_last_error=True)
    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    protection = C.c_uint32()
    if not protect(address, len(code), 0x40, C.byref(protection)):
        raise C.WinError(C.get_last_error())
    C.memmove(address, code, len(code))
    previous = protection.value
    if not protect(address, len(code), previous, C.byref(protection)):
        raise C.WinError(C.get_last_error())
    if not flush(P(-1), address, len(code)):
        raise C.WinError(C.get_last_error())


def entry_trampoline(entry, prologue, unwind):
    """Copy an entry without relative instructions and register its Win64 unwind codes."""
    if unwind[0] != 1:
        raise ValueError('Trampoline unwind data must have version 1 and no handler')
    code = prologue + jump(entry + len(prologue))
    unwind_offset = (len(code) + 3) & ~3
    table_offset = (unwind_offset + len(unwind) + 3) & ~3
    function_table = struct.pack('<III', 0, len(code), unwind_offset)
    contents = (code.ljust(unwind_offset, b'\0') + unwind).ljust(table_offset, b'\0') + function_table

    kernel = C.WinDLL('kernel32', use_last_error=True)
    allocate = kernel.VirtualAlloc
    allocate.argtypes, allocate.restype = [P, C.c_size_t, C.c_uint32, C.c_uint32], P
    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    page = allocate(None, len(contents), 0x3000, 0x04)
    if not page:
        raise C.WinError(C.get_last_error())
    C.memmove(page, contents, len(contents))
    previous = C.c_uint32()
    if not protect(page, len(contents), 0x20, C.byref(previous)):
        raise C.WinError(C.get_last_error())
    if not flush(P(-1), page, len(contents)):
        raise C.WinError(C.get_last_error())
    register = C.WinDLL('ntdll').RtlAddFunctionTable
    register.argtypes, register.restype = [P, C.c_uint32, C.c_uint64], C.c_ubyte
    if not register(page + table_offset, 1, page):
        raise RuntimeError('Unable to register trampoline unwind information')
    return page


def install_status_query(runtime, game, library):
    base = verify_native_image(runtime, game)
    entry = base + HAS_STATUS_RVA
    if (C.string_at(entry, len(HAS_STATUS_PROLOGUE)) != HAS_STATUS_PROLOGUE
            or C.string_at(base + HAS_STATUS_UNWIND_RVA, len(HAS_STATUS_UNWIND)) != HAS_STATUS_UNWIND):
        raise RuntimeError('Unexpected StatusProcessor.HasStatus prologue or unwind data')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_status_query
    bind.argtypes, bind.restype = [P, P, P], None
    target = C.cast(helper.ba_has_status, P).value

    trampoline = entry_trampoline(entry, HAS_STATUS_PROLOGUE, HAS_STATUS_UNWIND)
    bind(trampoline, base + HAS_STATUS_INITIALIZED_RVA, base + MATCHES_ANY_INITIALIZED_RVA)
    name = 'empty_status_query'
    if bind_contains := getattr(helper, 'ba_bind_status_contains', None):
        bind_contains.argtypes, bind_contains.restype = [P, P, P, P], None
        bind_contains(base + STATUS_CONTAINS_RVA, base + STATUS_CONTAINS_METHOD_SLOT_RVA,
                      base + RAISE_NULL_RVA, base + RAISE_ARRAY_BOUNDS_RVA)
        name = 'direct_status_query'
        if hasattr(helper, 'ba_bind_query51'):
            from native_query_r51 import LiveQueries
            runtime.live_queries = LiveQueries(runtime, base, helper, Path(library))
            name = 'live_status_and_side_queries'

    write_code(entry, jump(target).ljust(len(HAS_STATUS_PROLOGUE), b'\x90'))

    # The isolated worker and its loaded GameAssembly outlive each fresh round.
    runtime.status_query = helper
    return {'name': name, 'helper_sha256': sha256(Path(library))}
