"""Live status list and side mask queries in the offline 480345 worker."""
import ctypes as C
import hashlib
from native_update import P, entry_trampoline, jump, write_code, STATUS_CONTAINS_RVA, sha256

SIDE = 0x15744A0
PROLOGUE = bytes.fromhex('565755534883ec284489c689d74889cb')
UNWIND = bytes.fromhex('01080500084204300350027001600000')
COUNTERS = ('list_fallback', 'list_checks', 'list_found', 'list_wrong',
            'side_fallback', 'side_checks', 'side_found', 'side_wrong')


def check_types(runtime):
    tag = 'MX.Logic.Battles.GroupTag'
    hero = 'MX.Logic.BattleEntities.HeroStatus'
    mapping = f'System.Collections.Generic.Dictionary<{tag},{tag}>'
    api = runtime.api
    for name in (tag, hero):
        k = runtime.resolve(name + ', BlueArchive')
        align = C.c_uint32()
        if not api('class_is_enum', C.c_bool, P)(k) or api(
                'class_value_size', C.c_int, P, P)(k, C.byref(align)) != 4:
            raise RuntimeError('R51 requires two 32-bit enum types')
    for name, required in (
            ('MX.Logic.Battles.CharacterGroupTargetSideMapping', {16:mapping, 24:mapping}),
            ('MX.Logic.BattleEntities.StatusProcessor',
             {40:f'System.Collections.Generic.List<{hero}>'})):
        k = runtime.resolve(name + ', BlueArchive')
        iterator = P()
        while f := api('class_get_fields', P, P, P)(k, C.byref(iterator)):
            offset = api('field_get_offset', C.c_size_t, P)(f)
            if offset in required:
                t = api('field_get_type', P, P)(f)
                text = api('type_get_name', P, P)(t)
                try:
                    if C.string_at(text).decode() != required.pop(offset):
                        raise RuntimeError('R51 field type mismatch')
                finally:
                    api('free', None, P)(text)
        if required:
            raise RuntimeError('R51 field missing')


class LiveQueries:
    def __init__(self, runtime, base, helper, path):
        if runtime.module_paths()['UnityPlayer.dll']:
            raise RuntimeError('R51 requires the independent worker')
        check_types(runtime)
        for address, size, expected in (
                (SIDE, 239, 'd42adbf3ad4435e5a85fe33ede9166bd9dcebd0ef2e219fb12f82275613c7978'),
                (STATUS_CONTAINS_RVA, 50, '47ba7f4cdffe4aa40cfe885bb7939a0ce73b6c9a388ed4cc5ea0409593cb57eb')):
            if hashlib.sha256(C.string_at(base+address, size)).hexdigest() != expected:
                raise RuntimeError('Unknown live query implementation')
        if (C.string_at(base+SIDE, len(PROLOGUE))!=PROLOGUE or
                C.string_at(base+0xCD57FA8, len(UNWIND))!=UNWIND or
                C.string_at(base+0x9E5A250, 3)!=bytes.fromhex('8b01c3')):
            raise RuntimeError('Unexpected standalone method, hash or unwind info')
        self.sha = sha256(path)
        self.snapshot = getattr(helper, 'ba_query_shadow51', None)
        if self.snapshot:
            self.snapshot.argtypes, self.snapshot.restype = [C.POINTER(C.c_uint64)], None
        bind = helper.ba_bind_query51
        bind.argtypes, bind.restype = [P,P], C.c_int
        target = C.cast(helper.ba_live_side51, P).value
        fallback = entry_trampoline(base+SIDE, PROLOGUE, UNWIND)
        if not bind(fallback, base+0xE1A2832):
            raise RuntimeError('Live query binding rejected')
        write_code(base+SIDE, jump(target).ljust(len(PROLOGUE), b'\x90'))

    def report(self):
        out = dict(sha256=self.sha, shadow=bool(self.snapshot))
        if self.snapshot:
            values = (C.c_uint64*len(COUNTERS))()
            self.snapshot(values)
            out.update(zip(COUNTERS, values))
            if out['list_wrong'] or out['side_wrong']:
                raise RuntimeError('R51 query mismatch: ' + str(out))
        return out
