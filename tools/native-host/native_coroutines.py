"""Sink native coroutine wait-closure creation to the branch that consumes it."""
from dataclasses import dataclass
import ctypes as C
import hashlib
import struct

from native_update import verify_native_image, write_code

ALLOCATE_OBJECT = 0x461FC0
OBJECT_CTOR = 0x9EB0950
WRITE_BARRIER = 0x461D50
WAIT_FOR_COROUTINE_TYPE = 0xDD5F8E8


@dataclass(frozen=True)
class WaitSite:
    allocation: int
    current_result: int
    use_closure: int
    continue_iteration: int
    null_error: int
    closure_type: int
    allocation_sha256: str
    dispatch_sha256: str


# Update has two sites. LateUpdate has one. The IL2CPP type slots each describe
# an Object subclass with one captured reference at offset 0x10 and no cctor.
WAIT_SITES = (
    WaitSite(0x15EBB2D, 0x15EBBE9, 0x15EBC93, 0x15EBCE8, 0x15EC1D7, 0xDD61DA8,
             '93c34d8bfdcf409819ec84faf3f5e1fe1ed6461912dcd3028f01fb7acdbc1a80',
             '0ec87102889c042eb8968963bb31be8ffffb3e86ab5ecc6eb298bd3ae3219ffd'),
    WaitSite(0x15EBE09, 0x15EBF11, 0x15EBFA1, 0x15EBFF6, 0x15EC1D7, 0xDD61DB0,
             'c882c91313a04c28448d220e46a88ba4952587466e1d6928dd715109c4de90f9',
             'b5c8e619b7aebbca93953e5bb675e93cdfcc3132705e6effa5ae00f900433ca5'),
    WaitSite(0x15EC7B9, 0x15EC8C1, 0x15EC951, 0x15EC9A6, 0x15ECB87, 0xDD61DB8,
             '8756eead1b6f6ff7ad30ab781b4f354aab66225baffee12eb4c81161a2bd8568',
             '90f236c73ce9870a16a050a98a0f32afafdd9c190c6cf63380b097c530360c70'),
)
ALLOCATION_BLOCK_SIZE = 37


def wait_dispatch(site):
    """Inline within the existing native frame and its unwind range."""
    code = bytearray()

    def emit(instructions):
        code.extend(bytes.fromhex(instructions))

    def relative(instruction, target):
        emit(instruction)
        code.extend(struct.pack('<i', target - (site.current_result + len(code) + 4)))

    # GetCurrent already ran in the original code. Keep its exact subtype
    # test, which was previously computed twice around a fresh closure store.
    emit('4885c0')                                   # test rax, rax
    relative('0f84', site.continue_iteration)          # je if null
    relative('488b0d', WAIT_FOR_COROUTINE_TYPE)         # mov rcx, [rip+type]
    emit('488b10 440fb68a2c010000 440fb6812c010000')    # load object type and both depths
    emit('4539c1')                                   # cmp r9d, r8d
    relative('0f8c', site.continue_iteration)          # jl if shallower
    emit('488b92c8000000 4a394cc2f8')                  # compare the ancestor to the target
    relative('0f85', site.continue_iteration)          # jne if different

    # Live across allocation in a nonvolatile register scanned by the GC.
    # Allocate the original class and store the captured reference as before.
    # The original constructor calls the checked no-op Object constructor.
    emit('4989c7')                                   # mov r15, rax
    relative('488b0d', site.closure_type)              # mov rcx, [rip+closure_type]
    relative('e8', ALLOCATE_OBJECT)
    emit('4885c0')                                   # test rax, rax
    relative('0f84', site.null_error)
    emit('4989c6 488d4810 4c8939 4c89fa')              # closure to r14, store r15, barrier args
    relative('e8', WRITE_BARRIER)
    relative('e9', site.use_closure)                  # original delegate and search
    return bytes(code)


def install_coroutine_closures(runtime, game):
    base = verify_native_image(runtime, game)
    if C.string_at(base + OBJECT_CTOR, 1) != b'\xc3':
        raise RuntimeError('Unexpected original Object constructor')

    patches = []
    for site in WAIT_SITES:
        # Skip only the eager allocation block. Iterator calls, exceptions,
        # type initialization and collection modifications keep their order.
        skip_allocation = b'\xe9' + struct.pack('<i', ALLOCATION_BLOCK_SIZE - 5)
        dispatch = wait_dispatch(site)
        for rva, size, fingerprint, code in (
                (site.allocation, ALLOCATION_BLOCK_SIZE, site.allocation_sha256, skip_allocation),
                (site.current_result, site.use_closure - site.current_result, site.dispatch_sha256, dispatch)):
            original = C.string_at(base + rva, size)
            if hashlib.sha256(original).hexdigest() != fingerprint or len(code) > size:
                raise RuntimeError(f'Unexpected coroutine instruction window at {rva:#x}')
            patches.append((base + rva, code.ljust(size, b'\x90')))

    for address, code in patches:
        write_code(address, code)
    return {'name': 'deferred_coroutine_closures', 'sites': [hex(site.allocation) for site in WAIT_SITES]}
