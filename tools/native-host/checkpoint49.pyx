# cython: language_level=3
"""IL2CPP public API reader. Only for synchronous, GC-paused state() scopes."""
from libc.stdint cimport uintptr_t as Ptr, uint8_t, int8_t, int16_t, uint16_t, int32_t, uint32_t, int64_t, uint64_t
from libc.stddef cimport wchar_t
from cpython.unicode cimport PyUnicode_FromWideChar
import ctypes

ctypedef Ptr (*One)(Ptr) noexcept
ctypedef Ptr (*Two)(Ptr,Ptr) noexcept
ctypedef Ptr (*Field)(Ptr,const char*) noexcept
ctypedef Ptr (*Method)(Ptr,const char*,int) noexcept
ctypedef Ptr (*Invoke)(Ptr,Ptr,Ptr*,Ptr*) noexcept
ctypedef uint8_t (*Check)(Ptr) noexcept
ctypedef const char* (*Name)(Ptr) noexcept
ctypedef int32_t (*Length)(Ptr) noexcept

cdef class Reader:
    cdef One cls, unbox, owner, chars
    cdef Field lookup
    cdef Two get_value
    cdef Method method
    cdef Invoke invoke
    cdef Name name
    cdef Length length
    cdef Check is_enum, value_type
    cdef object scope
    cdef dict types, methods, fields
    cdef public unsigned long long reads

    def __init__(self, scope):
        def api(key):
            return ctypes.cast(scope.runtime.dll['il2cpp_' + key], ctypes.c_void_p).value
        self.scope = scope
        self.types, self.methods, self.fields = {}, {}, {}
        self.cls = <One><Ptr>api('object_get_class')
        self.unbox = <One><Ptr>api('object_unbox')
        self.owner = <One><Ptr>api('method_get_class')
        self.chars = <One><Ptr>api('string_chars')
        self.lookup = <Field><Ptr>api('class_get_field_from_name')
        self.get_value = <Two><Ptr>api('field_get_value_object')
        self.method = <Method><Ptr>api('class_get_method_from_name')
        self.invoke = <Invoke><Ptr>api('runtime_invoke')
        self.name = <Name><Ptr>api('class_get_name')
        self.length = <Length><Ptr>api('string_length')
        self.is_enum = <Check><Ptr>api('class_is_enum')
        self.value_type = <Check><Ptr>api('class_is_valuetype')

    cdef void guard(self) except *:
        if not self.scope.active:
            raise RuntimeError('R49 outside checkpoint')

    cdef Ptr read_field(self, Ptr obj, str key) except? 0:
        if not obj:
            raise ValueError('Missing field owner')
        cdef Ptr klass = self.cls(obj)
        cdef Ptr f = self.fields.get((klass,key),0)
        if not f:
            f = self.lookup(klass, key.encode())
            if not f:
                raise RuntimeError('Observation field missing: ' + key)
            self.fields[klass,key] = f
        cdef Ptr value = self.get_value(f, obj)
        self.reads += (value != 0)
        return value

    cdef Ptr run(self, Ptr obj, str key, object args=None) except? 0:
        if not obj:
            raise ValueError('Missing method owner')
        cdef Ptr klass = self.cls(obj)
        cdef int n = len(args) if args else 0
        cdef Ptr exc = 0, result, method, arg = 0
        cdef Ptr *argv = NULL
        cdef bint unbox
        if n:
            if n != 1:
                raise ValueError('Unexpected checkpoint arity')
            arg = args[0]
            argv = &arg
        plan = self.methods.get((klass,key,n))
        if plan is None:
            method = self.method(klass,key.encode(),n)
            if not method:
                raise RuntimeError('Method not found: ' + key)
            unbox = self.value_type(self.owner(method))
            self.methods[klass,key,n] = (method,unbox)
        else:
            method,unbox = plan
        result = self.invoke(method,self.unbox(obj) if unbox else obj,argv,&exc)
        if exc:
            raise RuntimeError('Exception in ' + key + ': ' + self.name(self.cls(exc)).decode())
        self.reads += (result != 0)
        return result

    cdef object decode(self, Ptr obj):
        if not obj:
            return None
        cdef Ptr klass = self.cls(obj)
        cdef Ptr addr
        cdef bytes kind = self.types.get(klass)
        if kind is None:
            kind = self.name(klass)
            if kind != b'String' and self.is_enum(klass):
                kind = b'#enum'
            self.types[klass] = kind
        if kind == b'String':
            return PyUnicode_FromWideChar(<wchar_t*>self.chars(obj), self.length(obj))
        if kind == b'#enum':
            return {'value':self.decode(self.read_field(obj,'value__')),
                    'label':self.decode(self.run(obj,'ToString'))}
        if kind in (b'Vector2',b'Vector3'):
            return {k:self.decode(self.read_field(obj,k))
                    for k in (('x','y') if kind == b'Vector2' else ('x','y','z'))}
        if kind not in (b'Boolean',b'Byte',b'SByte',b'Int16',b'UInt16',b'Int32',b'UInt32',
                        b'Int64',b'UInt64',b'EntityId',b'BasisPoint',b'Single',b'Double'):
            raise RuntimeError('Unsupported observation scalar: ' + kind.decode())
        addr = self.unbox(obj)
        if not addr:
            raise ValueError('Unbox failed')
        if kind == b'Int32' or kind == b'EntityId': return (<int32_t*>addr)[0]
        if kind == b'Boolean': return bool((<uint8_t*>addr)[0])
        if kind == b'Int64': return str((<int64_t*>addr)[0])
        if kind == b'UInt64': return str((<uint64_t*>addr)[0])
        if kind == b'BasisPoint': return {'raw':str((<int64_t*>addr)[0]),'scale':10000}
        if kind == b'Byte': return (<uint8_t*>addr)[0]
        if kind == b'SByte': return (<int8_t*>addr)[0]
        if kind == b'Int16': return (<int16_t*>addr)[0]
        if kind == b'UInt16': return (<uint16_t*>addr)[0]
        if kind == b'UInt32': return (<uint32_t*>addr)[0]
        if kind == b'Single': return (<float*>addr)[0]
        return (<double*>addr)[0]

    def call(self, Ptr obj, str key, args=()):
        self.guard()
        return self.run(obj,key,args) or None

    def field(self, Ptr obj, str key):
        self.guard()
        return self.read_field(obj,key) or None

    def scalar(self, obj):
        self.guard()
        return self.decode(obj or 0)

    def props(self, Ptr obj, names):
        self.guard()
        return {key:self.decode(self.run(obj,'get_' + key)) for key in names}

    def items(self, obj):
        self.guard()
        if not obj:
            return []
        cdef Ptr it = self.run(obj,'GetEnumerator')
        values = []
        while self.decode(self.run(it,'MoveNext')):
            values.append(self.run(it,'get_Current') or None)
            if len(values)>100000:
                raise RuntimeError('Observation collection limit')
        return values

    def skill_use(self, Ptr item):
        self.guard()
        return {key:self.decode(self.read_field(item,'<' + name + '>k__BackingField'))
                for key,name in self.scope.obs._skill_fields}
