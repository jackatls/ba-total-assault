"""Dispatch verified native entity traversal sites through the offline helper."""
import ctypes as C
import struct

from native_position_center import allocate_near_image, relative_call
from native_update import P, jump, sha256, verify_native_image, write_code

GET_VALUES = 0x806F120
RAISE_NULL = 0x14048FA
VERSION_CHECK = 0x8090210
RESTORE_RDI = bytes.fromhex('488b7d20')
RESTORE_RBX = bytes.fromhex('488b5d20')
# The original continuation after foreach disposal, including both pending
# entity-list writes that straddle the last three dictionaries.
SITES = (
    (0x14032C9, 0x14034F4, RESTORE_RDI),
    (0x1403527, 0x1403754, RESTORE_RDI),
    (0x1403787, 0x14039A4, RESTORE_RDI),
    (0x14039D7, 0x1403C04, RESTORE_RDI),
    (0x1403C37, 0x1403E54, RESTORE_RDI),
    (0x1403E87, 0x14040B4, RESTORE_RDI),
    (0x14040EE, 0x1404322, RESTORE_RBX),
    (0x140448D, 0x14046B4, RESTORE_RBX),
    (0x14046E7, 0x14048EC, b''),
)


def relative_branch(opcode, address, destination):
    return opcode + struct.pack('<i', destination - address - len(opcode) - 4)


def install_entity_traversal(runtime, game, library):
    base = verify_native_image(runtime, game)
    for call, _, _ in SITES:
        expected = (relative_call(call, GET_VALUES) + b'\x48\x85\xc0'
                    + relative_branch(b'\x0f\x84', call + 8, RAISE_NULL))
        if C.string_at(base + call, len(expected)) != expected:
            raise RuntimeError(f'Unexpected entity traversal call or branch at {call:#x}')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_entity_traversal
    bind.argtypes, bind.restype = [P], None
    bind(base)
    if hasattr(helper,'ba_bind88'):
        from native_store_r88 import Store
        runtime.store88=Store(helper,runtime,base,sha256(library))
    kernel = C.WinDLL('kernel32', use_last_error=True)
    page = allocate_near_image(kernel, base)
    dispatch = jump(C.cast(helper.ba_entity_values, P).value)
    C.memmove(page, dispatch, len(dispatch))
    dispatches = [page] * len(SITES)
    name = 'empty_sorted_native_entity_traversals'
    if live_values := getattr(helper, 'ba_live_entity_values', None):
        if C.string_at(base + VERSION_CHECK, 1) != b'\xc3':
            raise RuntimeError('Unexpected TreeSet version-check body')
        target = C.cast(live_values, P).value
        for index in range(len(SITES)):
            address = page + 0x100 + index * 0x20
            # Pass the caller's battle pointer and native update phase.
            code = bytes.fromhex('4c8b4520 41b9') + struct.pack('<I', index) + jump(target)
            C.memmove(address, code, len(code))
            dispatches[index] = address
        name = ('versioned_native_entity_batches' if getattr(helper, 'ba_reset_entity_batch', None)
                else 'live_sorted_native_entity_traversals')

    for index, (_, resume, restore) in enumerate(SITES, 1):
        address = page + index * 16
        code = restore + relative_branch(b'\xe9', address + len(restore), base + resume)
        C.memmove(address, code, len(code))

    edits=[]
    if hasattr(helper,'ba_bind88'):
        from native_store_r88 import relays
        edits=relays(helper,base,page)
    protect = kernel.VirtualProtect
    protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
    flush = kernel.FlushInstructionCache
    flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
    old = C.c_uint32()
    if not protect(page, 0x1000, 0x20, C.byref(old)) or not flush(P(-1), page, 0x1000):
        raise C.WinError(C.get_last_error())

    for index, (rva, _, _) in enumerate(SITES, 1):
        address = base + rva
        branch = relative_branch(b'\x0f\x84', address + 8, page + index * 16)
        write_code(address, relative_call(address, dispatches[index - 1]) + b'\x48\x85\xc0' + branch)
    if hasattr(helper,'ba_bind88'):
        for addr,code in edits:
            write_code(addr,code)
        name='ordered_entity_store_r88'
    runtime.entity_traversal = helper
    return {'name': name, 'helper_sha256': sha256(library)}
