"""Exact-image, offline-only dirty-page experiment scoped to native batches."""
from pathlib import Path
import ctypes as C
import hashlib
from native_update import verify_native_image, sha256, jump, write_code

RVA = 0x46E090
CODE_SHA = '98d6b6db7aefd7f28f5fed4e9cf8dfed6bdf9114c9c0c28b91ead2401d47fbf2'


class DirtyWindow:
    def __init__(self, runtime, game, path):
        base = verify_native_image(runtime, game)
        if runtime.module_paths()['UnityPlayer.dll']:
            raise RuntimeError('Requires a standalone worker')
        entry = base + RVA
        if hashlib.sha256(C.string_at(entry, 81)).hexdigest() != CODE_SHA:
            raise RuntimeError('Unknown collector implementation')
        self.sha = sha256(Path(path))
        lib = self.lib = C.CDLL(str(path.resolve(strict=True)))
        self.disabled = runtime.api('gc_is_disabled', C.c_bool)
        self.disable = runtime.api('gc_disable', None)
        self.enable = runtime.api('gc_enable', None)
        lib.ba_dirty_bind.argtypes = [C.c_void_p] * 3
        lib.ba_dirty_bind.restype = None
        lib.ba_dirty_enter.argtypes, lib.ba_dirty_enter.restype = [], C.c_int
        lib.ba_dirty_leave.argtypes, lib.ba_dirty_leave.restype = [], None
        lib.ba_dirty_bind(base + 0xE4795F8, base + 0xE21D5B0, C.cast(self.disabled, C.c_void_p))
        write_code(entry, jump(C.cast(lib.ba_dirty_mark_r45, C.c_void_p).value))

    def advance(self, batch, count, deferred):
        if not deferred:
            if count > 600 or self.disabled():
                raise RuntimeError('Unexpected collector window')
            self.disable()
        try:
            if not self.lib.ba_dirty_enter():
                raise RuntimeError('Cannot enter collector window')
            try:
                return batch.advance(count)
            finally:
                self.lib.ba_dirty_leave()
        finally:
            if not deferred:
                self.enable()
