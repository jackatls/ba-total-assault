"""Guarded no-match fast path for the standalone native passive spawn schedule."""
import ctypes as C

from native_update import P, entry_trampoline, jump, sha256, verify_native_image, write_code

SPAWN_SKILL = 0x134FA70
SPAWN_SKILL_INITIALIZED = 0xE19E41C
SPAWN_SKILL_UNWIND = 0xCD3D084
PROLOGUE = bytes.fromhex('4156565755534883ec504489c64889d7')
UNWIND_INFO = bytes.fromhex('010a06000a92063005500470036002e0')


def install_passive_schedule(runtime, game, library):
    base = verify_native_image(runtime, game)
    entry = base + SPAWN_SKILL
    if (C.string_at(entry, len(PROLOGUE)) != PROLOGUE
            or C.string_at(base + SPAWN_SKILL_UNWIND, len(UNWIND_INFO)) != UNWIND_INFO):
        raise RuntimeError('Unexpected native SpawnSkillEntity prologue or unwind data')

    helper = C.CDLL(str(library.resolve(strict=True)))
    bind = helper.ba_bind_passive_schedule
    bind.argtypes, bind.restype = [P, P], None
    bind(entry_trampoline(entry, PROLOGUE, UNWIND_INFO), base + SPAWN_SKILL_INITIALIZED)
    write_code(entry, jump(C.cast(helper.ba_passive_schedule, P).value).ljust(len(PROLOGUE), b'\x90'))
    runtime.passive_schedule = helper
    return {'name': 'passive_schedule_no_match', 'helper_sha256': sha256(library)}
