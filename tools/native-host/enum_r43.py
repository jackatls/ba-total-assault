"""Round-local enum names for the offline observer. Every value comes from the current box."""
import ctypes as C

INTEGRAL = dict(Byte=C.c_uint8, SByte=C.c_int8, Int16=C.c_int16, UInt16=C.c_uint16,
                Int32=C.c_int32, UInt32=C.c_uint32, Int64=C.c_int64, UInt64=C.c_uint64)


def reader(runtime, klass, fields, types):
    # Both metadata caches were filled by the ordinary scalar read.
    field = fields.get((klass, 'value__'))
    if not field:
        return None
    pointer = C.c_void_p
    kind = runtime.api('field_get_type', pointer, pointer)(field)
    underlying = runtime.api('class_from_type', pointer, pointer)(kind) if kind else None
    name, enum = types.get(underlying, (None, False))
    primitive = INTEGRAL.get(name)
    if enum or not primitive or runtime.value_size(klass, None) != C.sizeof(primitive):
        return None
    as_text = name in ('Int64', 'UInt64')

    def current(obj):
        value = primitive.from_address(runtime.unbox(obj)).value
        return str(value) if as_text else value
    return current


def observer(base, shadow):
    class EnumObserver(base):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.enum_reader = {}
            self.enum_names = {}
            self.enum_counts = dict(shadow=shadow, hits=0, misses=0, checked=0, fallback=0)

        def metadata_report(self):
            return dict(super().metadata_report(), enums=self.enum_counts)

        def enum_scalar(self, obj, klass):
            read = self.enum_reader.get(klass)
            if read is None:
                result = super().enum_scalar(obj, klass)
                read = reader(self.r, klass, self.fields, self.scalar_types)
                if not read or read(obj) != result['value']:
                    self.enum_reader[klass] = False
                    self.enum_counts['fallback'] += 1
                    return result
                self.enum_reader[klass] = read
                self.enum_names[klass, result['value']] = result['label']
                self.enum_counts['misses'] += 1
                return result
            if read is False:
                self.enum_counts['fallback'] += 1
                return super().enum_scalar(obj, klass)
            value = read(obj)
            key = klass, value
            if key not in self.enum_names:
                result = super().enum_scalar(obj, klass)
                if value != result['value']:
                    raise ValueError('Enum underlying value mismatch')
                # Bound storage even for flags or unknown values.
                if len(self.enum_names) < 4096:
                    self.enum_names[key] = result['label']
                self.enum_counts['misses'] += 1
                return result
            self.enum_counts['hits'] += 1
            result = {'value': value, 'label': self.enum_names[key]}
            if shadow:
                ref = super().enum_scalar(obj, klass)
                if result != ref:
                    raise ValueError('Enum name or value mismatch')
                self.enum_counts['checked'] += 1
                return ref
            return result
    return EnumObserver
