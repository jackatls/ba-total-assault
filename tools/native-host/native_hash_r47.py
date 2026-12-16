"""Bounded, opt-in content memoization for the two pure offline hash overloads."""
import ctypes as C
import hashlib
import struct

from native_update import P, jump, entry_trampoline, write_code, verify_native_image, sha256
from native_position_center import allocate_near_image, PAGE_SIZE


SITES = (
    (0x11bdd10, 208, 0xcd1e75c, 'cf225aa41834bd09ff223394facc082679d43fd1b0d7792a49b9b6135c31e08d'),
    (0x11bdde0, 144, 0xcd1e768, '2acb6cebaedadd5e81104b14891f54c6e81f4bbbe3e33916c7ea4f70a1a0bce8'),
)
PROLOGUE = bytes.fromhex('56574883ec28')
UNWIND = bytes.fromhex('010603000642027001600000')
NAMES = ('text_hits', 'bytes_hits', 'text_miss', 'bytes_miss', 'text_bypass', 'bytes_bypass',
         'checked', 'mismatches')


class HashWindow:
    def __init__(self, runtime, game, path):
        base = verify_native_image(runtime, game)
        for rva, length, unwind, digest in SITES:
            body = C.string_at(base + rva, length)
            if (not body.startswith(PROLOGUE) or hashlib.sha256(body).hexdigest() != digest
                    or C.string_at(base + unwind, len(UNWIND)) != UNWIND):
                raise RuntimeError('Unrecognized offline hash service')
        self.events = self.event_report = None
        self.sha = sha256(path)
        lib = self.lib = C.CDLL(str(path.resolve(strict=True)))
        if hasattr(lib, 'ba_digest_bind83'):
            from native_digest_r83 import EventDigests
            self.events = EventDigests(base, lib)
        lib.ba_hash_bind47.argtypes, lib.ba_hash_bind47.restype = [P, P], None
        lib.ba_hash_begin47.argtypes, lib.ba_hash_begin47.restype = [C.c_int], C.c_int
        lib.ba_hash_end47.argtypes, lib.ba_hash_end47.restype = [C.POINTER(C.c_uint64)], None
        lib.ba_hash_bind47(*(entry_trampoline(base + rva, PROLOGUE, UNWIND)
                             for rva, _, _, _ in SITES))
        kernel = C.WinDLL('kernel32', use_last_error=True)
        page = allocate_near_image(kernel, base)
        self.queries = self.queues = None
        if hasattr(lib, 'ba_bind85'):
            from native_keys_r85 import QueryWindow
            self.queries = QueryWindow(base, lib, page)
        if hasattr(lib, 'ba_bind84'):
            from native_remove_r84 import RemovalWindow
            self.queues = RemovalWindow(base, lib, page)
        changes = []
        for i, fn in enumerate((lib.ba_hash_text47, lib.ba_hash_bytes47)):
            dest = page + 32 * i
            C.memmove(dest, jump(C.cast(fn, P).value), 14)
            src = base + SITES[i][0]
            changes.append((src, b'\xe9' + struct.pack('<i', dest - src - 5) + b'\x90'))
        protect = kernel.VirtualProtect
        protect.argtypes, protect.restype = [P, C.c_size_t, C.c_uint32, C.POINTER(C.c_uint32)], C.c_int
        flush = kernel.FlushInstructionCache
        flush.argtypes, flush.restype = [P, P, C.c_size_t], C.c_int
        previous = C.c_uint32()
        if not protect(page, PAGE_SIZE, 0x20, C.byref(previous)) or not flush(P(-1), page, PAGE_SIZE):
            raise C.WinError(C.get_last_error())
        for src, code in changes:
            write_code(src, code)
        if self.queues:
            self.queues.select('full')
        if self.queries:
            self.queries.select('full')

    def begin(self, shadow):
        if self.events:
            self.events.begin()
        if self.queues:
            self.queues.begin()
        if self.queries:
            self.queries.begin()
        self.shadow = shadow
        if not self.lib.ba_hash_begin47(int(shadow)):
            raise RuntimeError('Overlapping hash scopes')

    def end(self):
        values = (C.c_uint64 * len(NAMES))()
        self.lib.ba_hash_end47(values)
        if self.events:
            self.event_report = self.events.end()
        result = dict(zip(NAMES, values))
        if result['mismatches'] or (self.shadow and
                result['checked'] != result['text_hits'] + result['bytes_hits']):
            raise RuntimeError('Native service hash disagreement')
        return dict(sha256=self.sha, shadow=self.shadow, **result)
