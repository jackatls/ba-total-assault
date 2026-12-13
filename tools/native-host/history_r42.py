"""Opt-in live primitive reads of skill history. No per-item or per-frame result cache."""
import ctypes as C
import struct
import time

P = C.c_void_p
# Only declared System primitives whose output can exactly match Observation.scalar.
FORMATS = {'Int16': 'h', 'UInt16': 'H', 'Int32': 'i', 'UInt32': 'I', 'Int64': 'q', 'UInt64': 'Q',
           'Byte': 'B', 'SByte': 'b', 'Single': 'f', 'Double': 'd', 'Boolean': '?'}


def make_plan(runtime, klass, fields):
    """Read instance offsets from the current runtime and reject unsupported layouts."""
    api = runtime.api
    field_type = api('field_get_type', P, P)
    to_class = api('class_from_type', P, P)
    flags = api('field_get_flags', C.c_int, P)
    offset = api('field_get_offset', C.c_size_t, P)
    name = api('class_get_name', C.c_char_p, P)
    space = api('class_get_namespace', C.c_char_p, P)
    byref = api('type_is_byref', C.c_bool, P)
    limit = api('class_instance_size', C.c_uint32, P)(klass)
    entries = []
    if not fields or not runtime.cache_api:
        return None
    for label, field in fields:
        if not field or flags(field) & 0x50:  # static or literal
            return None
        kind = field_type(field)
        if not kind or byref(kind):
            return None
        typ = to_class(kind)
        if not typ or not runtime.is_value(typ) or space(typ) != b'System':
            return None
        code = FORMATS.get(name(typ).decode())
        if not code:
            return None
        n = struct.calcsize('<'+code)
        at = offset(field)
        if runtime.value_size(typ, None) != n or at < 2*C.sizeof(P) or at+n > limit:
            return None
        entries.append((at, n, code, label))
    order = sorted(entries)
    begin = end = order[0][0]
    indices = {}
    layout = '<'
    for i, (at, n, code, label) in enumerate(order):
        if at < end or label in indices:
            return None
        indices[label] = i
        if at != end:
            layout += str(at-end)+'x'
        layout += code
        end = at+n
    unpack = struct.Struct(layout)
    if end-begin != unpack.size:
        return None
    labels = [(label, indices[label], code in ('q', 'Q')) for at, n, code, label in entries]

    def read(obj):
        # The caller already owns a rooted item. Read fresh bytes while it is alive.
        values = unpack.unpack(C.string_at(obj+begin, unpack.size))
        return {key: str(values[i]) if text else values[i] for key, i, text in labels}
    return read


def observer(base):
    class LiveHistory(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.history_plans = {}
            self.history = dict(fast=0, fallback=0, learned=0, checked=0, boxed_ns=0, direct_ns=0)
            self.history_shadow = False

        def metadata_report(self):
            return dict(super().metadata_report(), history=self.history, history_shadow=self.history_shadow)

        def skill_use(self, item):
            klass = self.r.object_class(item)
            if klass not in self.history_plans:
                row = super().skill_use(item)
                fields = self.skill_plans.get(klass)
                plan = make_plan(self.r, klass, fields) if fields else None
                # Only specialize after a successful ordinary read of this exact class.
                if plan and plan(item) != row:
                    plan = None
                self.history_plans[klass] = plan
                self.history['learned'] += 1
                return row
            plan = self.history_plans[klass]
            if plan is None:
                self.history['fallback'] += 1
                return super().skill_use(item)
            self.history['fast'] += 1
            if not self.history_shadow:
                return plan(item)
            start = time.perf_counter_ns()
            ref = super().skill_use(item)
            split = time.perf_counter_ns()
            result = plan(item)
            stop = time.perf_counter_ns()
            self.history['boxed_ns'] += split-start
            self.history['direct_ns'] += stop-split
            if ref != result or list(ref) != list(result):
                raise ValueError('Live history differs from the original boxed observation')
            self.history['checked'] += 1
            return ref
    return LiveHistory
