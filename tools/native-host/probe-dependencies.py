"""Identify native initialization dependencies in an isolated standalone host.

Addresses below are gated by Runtime's exact GameAssembly SHA256. No game
instructions are patched and no game state is synthesized.
"""
import ctypes as C
import importlib.util
import json
import os
from pathlib import Path
import sys

spec = importlib.util.spec_from_file_location('restore_setting', Path(__file__).with_name('restore-setting.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
P = C.c_void_p


def describe(runtime, klass):
    api = runtime.api
    name = api('class_get_name', C.c_char_p, P)(klass).decode()
    namespace = api('class_get_namespace', C.c_char_p, P)(klass).decode()
    iterator, fields = P(), []
    next_field = api('class_get_fields', P, P, C.POINTER(P))
    while field := next_field(klass, C.byref(iterator)):
        flags = api('field_get_flags', C.c_uint32, P)(field)
        field_type = api('field_get_type', P, P)(field)
        type_string = api('type_get_name', P, P)(field_type)
        typename = C.string_at(type_string).decode()
        api('free', None, P)(type_string)
        value = api('field_get_value_object', P, P, P)(field, None) if flags & 16 else None
        fields.append(dict(name=api('field_get_name', C.c_char_p, P)(field).decode(),
                           type=typename, static=bool(flags & 16), present=bool(value)))
    iterator, methods = P(), []
    next_method = api('class_get_methods', P, P, C.POINTER(P))
    while method := next_method(klass, C.byref(iterator)):
        address = P.from_address(method).value
        methods.append(dict(name=api('method_get_name', C.c_char_p, P)(method).decode(),
                            rva=hex(address-runtime.dll._handle) if address else None))
    parent = api('class_get_declaring_type', P, P)(klass)
    return dict(type=namespace+'.'+name, fields=fields, methods=methods,
                declaring_type=api('class_get_name', C.c_char_p, P)(parent).decode() if parent else None)


def main():
    C.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    runtime = module.Runtime(Path(sys.argv[1]).resolve())
    if '--trace' in sys.argv:
        module.emit(check='trace_ready', pid=os.getpid())
        if sys.stdin.readline().strip() != 'continue':
            raise RuntimeError('Trace handshake missing')
    setting = runtime.restore(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')))
    if '--data-dir' in sys.argv:
        data_dir=Path(sys.argv[sys.argv.index('--data-dir')+1])
        for path in sorted(data_dir.glob('*.json')):
            runtime.register_data_row(json.loads(path.read_text(encoding='utf-8')))
    wrapper_class = runtime.resolve('MX.Visual.Battles.O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56, BlueArchive')
    runtime.bootstrap_repository()
    wrapper = runtime.keep(runtime.object_new(wrapper_class))
    runtime.call(wrapper_class, '.ctor', wrapper)
    try:
        runtime.call(wrapper_class, 'Initialize', wrapper, [setting])
        module.emit(check='initialize', passed=True)
    except RuntimeError as error:
        module.emit(check='initialize', error=str(error))
        raise
    if '--metadata' not in sys.argv:
        return
    # This metadata slot is resolved by Battle::.ctor before the failure.
    singleton_class = P.from_address(runtime.dll._handle + 0xdd61dd8).value
    module.emit(check='coroutine_service_owner', **describe(runtime, singleton_class))
    method = P.from_address(runtime.dll._handle + 0xde35c50).value
    owner = runtime.api('method_get_class', P, P)(method)
    module.emit(check='data_service_getter', method=runtime.api('method_get_name', C.c_char_p, P)(method).decode(),
                **describe(runtime, owner))
    klass=runtime.resolve('TableService, BlueArchive')
    method=runtime.method(klass,b'LoadBytes',3)
    parameters=[]
    for i in range(3):
        typ=runtime.api('method_get_param',P,P,C.c_uint32)(method,i)
        name=runtime.api('type_get_name',P,P)(typ)
        parameters.append(C.string_at(name).decode())
        runtime.api('free',None,P)(name)
    module.emit(check='table_load_signature',parameters=parameters)
    metadata_class=P.from_address(runtime.dll._handle+0xdd4fd80).value
    module.emit(check='ground_obstacle_service_owner', **describe(runtime,metadata_class))


if __name__ == '__main__':
    main()
