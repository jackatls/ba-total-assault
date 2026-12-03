"""Restore a locally exported initial setting in standalone IL2CPP.

This is a dependency experiment, not an equivalent battle simulator yet.
Fixture contents may include local raid codes: never print field values.
"""
import argparse
import ctypes as C
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time

P = C.c_void_p


def emit(**row):
    print(json.dumps(row), flush=True)


class Runtime:
    def __init__(self, directory):
        self.search = os.add_dll_directory(str(directory))
        image = directory / 'GameAssembly.dll'
        if hashlib.sha256(image.read_bytes()).hexdigest() != 'acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9':
            raise ValueError('Unsupported native assembly')
        self.dll = C.WinDLL(str(image))
        self.handles, self.types, self.services = [], {}, {}
        self.api('set_data_dir', None, C.c_char_p)(str(directory / 'BlueArchive_Data/il2cpp_data').encode())
        if not self.api('init', C.c_int, C.c_char_p)(b'BAInitialSettingHost'):
            raise RuntimeError('IL2CPP init failed')
        self.object_new = self.api('object_new', P, P)
        self.unbox = self.api('object_unbox', P, P)
        self.is_value = self.api('class_is_valuetype', C.c_bool, P)
        self.object_class = self.api('object_get_class', P, P)
        self.value_size = self.api('class_value_size', C.c_int, P, P)
        self.field = self.api('class_get_field_from_name', P, P, C.c_char_p)
        self.field_set = self.api('field_set_value', None, P, P, P)
        self.field_set_object = self.api('field_set_value_object', None, P, P, P)
        self.array_new = self.api('array_new_specific', P, P, C.c_size_t)
        self.element_size = self.api('array_element_size', C.c_int, P)
        self.element_class = self.api('class_get_element_class', P, P)
        self.barrier = self.api('gc_wbarrier_set_field', None, P, P, P)
        self.method = self.api('class_get_method_from_name', P, P, C.c_char_p, C.c_int)
        self.invoke = self.api('runtime_invoke', P, P, P, P, C.POINTER(P))
        corlib = self.api('get_corlib', P)()
        self.type_class = self.api('class_from_name', P, P, C.c_char_p, C.c_char_p)(corlib, b'System', b'Type')
        # Host environment query only. Battle math, clock, RNG and skills still
        # execute their original implementations. Keep the callback alive.
        data_path = self.string(str(directory / 'BlueArchive_Data'))
        self.environment_callbacks = [C.CFUNCTYPE(P)(lambda: data_path)]
        self.api('add_internal_call', None, C.c_char_p, P)(
            b'UnityEngine.Application::get_dataPath()', C.cast(self.environment_callbacks[0], P))

    def api(self, name, result, *args):
        function = getattr(self.dll, 'il2cpp_' + name)
        function.restype, function.argtypes = result, list(args)
        return function

    def keep(self, obj):
        if obj:
            self.handles.append(self.api('gchandle_new', C.c_uint32, P, C.c_bool)(obj, False))
        return obj

    def string(self, value):
        return self.keep(self.api('string_new', P, C.c_char_p)(value.encode('utf-8')))

    def call(self, klass, name, obj, args=()):
        method = self.method(klass, name.encode(), len(args))
        if not method:
            raise RuntimeError('Method not found: ' + name)
        exception = P()
        result = self.invoke(method, obj, (P * len(args))(*args) if args else None, C.byref(exception))
        if exception.value:
            # Exception messages may include configuration: log type only.
            cls = self.object_class(exception)
            typename = self.api('class_get_name', C.c_char_p, P)(cls).decode()
            if typename in ('MissingMethodException','KeyNotFoundException','IndexOutOfRangeException'):
                message_field = self.field(cls, b'_message')
                if message_field:
                    message = self.api('field_get_value_object', P, P, P)(message_field, exception)
                    if message:
                        length = self.api('string_length', C.c_int, P)(message)
                        chars = self.api('string_chars', P, P)(message)
                        value = C.wstring_at(chars, min(length, 1000))
                        if typename!='MissingMethodException' and not re.search(r'secret|password|token|credential|ticket',value,re.I):
                            emit(check='native_data_exception',type=typename,message=value)
                        match = re.search(r'UnityEngine\.[A-Za-z0-9_:.(),\[\]& ]+', value)
                        if match:
                            emit(check='missing_unity_method', method=match.group(0))
            raise RuntimeError(name + ': ' + typename)
        return self.keep(result)

    def resolve(self, name):
        if name not in self.types:
            obj = self.call(self.type_class, 'GetType', None, [self.string(name)])
            if not obj:
                raise RuntimeError('Type unavailable: ' + name)
            self.types[name] = self.api('class_from_system_type', P, P)(obj)
        return self.types[name]

    def restore(self, fixture):
        if fixture['format'] not in ('ba-managed-initial-setting-v1', 'ba-managed-data-row-v1') or not fixture['coverage']['managedSettingComplete']:
            raise ValueError('Complete initial setting fixture required')
        nodes = fixture['nodes']
        for descriptor in fixture.get('tableKeys',[]):
            if not descriptor.get('liveBytesMatched') or not descriptor['type'].startswith('FlatData.'):
                raise ValueError('Unverified table key recipe')
            service=self.resolve('MX.Data.TableEncryptionService, BlueArchive')
            key=self.call(service,'CreateKey',None,[self.string(descriptor['seed'])])
            table=self.resolve(descriptor['type'])
            self.api('runtime_class_init',None,P)(table)
            field=self.field(table,b'TableKey')
            # IL2CPP reference setters take the managed object itself, unlike
            # scalar setters which take an address containing the scalar.
            self.api('field_static_set_value',None,P,P)(field,key)
            actual=self.api('field_get_value_object',P,P,P)(field,None)
            if actual!=key:
                raise RuntimeError('Static table key reference readback failed')
            emit(check='native_table_key_initialized', table=descriptor['type'].split(',')[0],length=self.api('array_length',C.c_size_t,P)(key))
        objects, status = {}, {}
        for node in nodes:
            klass = self.resolve(node['type'])
            obj = self.array_new(klass, node['length'] if node['kind'] == 'rawArray' else len(node['items'])) if node['kind'] in ('array','rawArray') else self.object_new(klass)
            if not obj:
                raise RuntimeError('Allocation failed')
            objects[node['id']] = self.keep(obj)

        def materialize(value):
            if value is None:
                return None
            if value.get('kind') == 'string':
                return self.string(value['value'])
            if value.get('kind') == 'value':
                klass = self.resolve(value['type'])
                raw = bytes.fromhex(value['hex'])
                if self.value_size(klass, None) != len(raw):
                    raise ValueError('Scalar width mismatch')
                buffer = C.create_string_buffer(raw)
                return self.keep(self.api('value_box', P, P, P)(klass, buffer))
            index = value['$ref']
            obj = objects[index]
            if status.get(index):
                return obj
            status[index] = 'filling'
            node = nodes[index]
            if node['id'] != index:
                raise ValueError('Noncanonical node IDs')
            if node['kind'] == 'rawArray':
                raw = bytes.fromhex(node['hex'])
                if len(raw) != node['length'] or self.element_size(self.resolve(node['type'])) != 1:
                    raise ValueError('Raw byte array length mismatch')
                C.memmove(obj + 32, raw, len(raw))
            elif node['kind'] == 'array':
                klass = self.resolve(node['type'])
                size, element = self.element_size(klass), self.element_class(klass)
                for i, item in enumerate(node['items']):
                    member, address = materialize(item), obj + 32 + i * size
                    if self.is_value(element):
                        if not member:
                            raise ValueError('Null value array element')
                        C.memmove(address, self.unbox(member), size)
                    else:
                        self.barrier(obj, address, member)
            else:
                for field in node['fields']:
                    definition = self.field(self.resolve(field['owner']), field['name'].encode())
                    if not definition:
                        raise RuntimeError('Field not found: ' + field['name'])
                    member = materialize(field['value'])
                    if member and self.is_value(self.object_class(member)):
                        self.field_set(obj, definition, self.unbox(member))
                    else:
                        self.field_set_object(obj, definition, member)
            status[index] = 'complete'
            return obj

        result = materialize(fixture['root'])
        emit(check='setting_restored', nodes=len(nodes), populated_nodes=len(status), types=len(self.types))
        # Read back every reachable serialized field. Value-type fields are
        # boxed copies, so compare their contents; reference types must also
        # preserve aliasing. Do not include any field values in failures/logs.
        seen, checked = set(), {'fields':0, 'scalars':0, 'arrays':0}
        field_object = self.api('field_get_value_object', P, P, P)
        def verify(value, actual):
            if value is None:
                if actual: raise ValueError('Restored null mismatch')
                return
            if not actual: raise ValueError('Restored object missing')
            if value.get('kind') == 'string':
                length=self.api('string_length', C.c_int, P)(actual)
                address=self.api('string_chars', P, P)(actual)
                if C.wstring_at(address,length)!=value['value']: raise ValueError('Restored string mismatch')
                checked['scalars']+=1
                return
            if value.get('kind') == 'value':
                expected=bytes.fromhex(value['hex'])
                if C.string_at(self.unbox(actual),len(expected))!=expected: raise ValueError('Restored scalar mismatch')
                checked['scalars']+=1
                return
            index=value['$ref'];node=nodes[index]
            klass=self.resolve(node['type'])
            if self.object_class(actual)!=klass: raise ValueError('Restored runtime type mismatch')
            if not self.is_value(klass) and actual!=objects[index]: raise ValueError('Restored reference identity mismatch')
            identity=(index,actual)
            if identity in seen: return
            seen.add(identity)
            if node['kind']=='rawArray':
                expected=bytes.fromhex(node['hex'])
                if C.string_at(actual+32,len(expected))!=expected: raise ValueError('Restored bytes mismatch')
                checked['arrays']+=1
            elif node['kind']=='array':
                size,element=self.element_size(klass),self.element_class(klass)
                for i,item in enumerate(node['items']):
                    address=actual+32+i*size
                    member=self.keep(self.api('value_box',P,P,P)(element,address)) if self.is_value(element) else P.from_address(address).value
                    verify(item,member)
                checked['arrays']+=1
            else:
                for item in node['fields']:
                    definition=self.field(self.resolve(item['owner']),item['name'].encode())
                    verify(item['value'],self.keep(field_object(definition,actual)))
                    checked['fields']+=1
        verify(fixture['root'],result)
        emit(check='managed_graph_readback', passed=True, **checked)
        return result

    def register_data_row(self, fixture):
        if fixture['format']=='ba-managed-data-field-v1':
            for row in fixture['rows']:
                self.register_data_row(row)
            return
        selection = fixture['selection']
        service_name = selection['service']
        if service_name not in self.services:
            klass = self.resolve(service_name + ', BlueArchive')
            service = self.keep(self.object_new(klass))
            self.call(klass, '.ctor', service)
            manager = self.resolve('MX.Data.DataManager, BlueArchive')
            self.api('runtime_class_init', None, P)(manager)
            registry = self.keep(self.api('field_get_value_object', P, P, P)(self.field(manager, b'dataDic'), None))
            key = self.keep(self.api('type_get_object', P, P)(self.api('class_get_type', P, P)(klass)))
            self.call(self.object_class(registry), 'Add', registry, [key, service])
            self.services[service_name] = service
        service = self.services[service_name]
        if selection.get('kind')=='field':
            value=self.restore(fixture)
            definition=self.field(self.object_class(service),selection['field'].encode())
            if value and self.is_value(self.object_class(value)):
                self.field_set(service,definition,self.unbox(value))
            else:
                self.field_set_object(service,definition,value)
            emit(check='data_field_registered',service=service_name,field=selection['field'])
            return
        dictionary = self.keep(self.api('field_get_value_object', P, P, P)(self.field(self.object_class(service), selection['field'].encode()), service))
        key = self.restore(selection['key'])
        value = self.restore(fixture)
        def argument(obj):
            return self.unbox(obj) if self.is_value(self.object_class(obj)) else obj
        self.call(self.object_class(dictionary), 'Add', dictionary, [argument(key), argument(value)])
        module_type = self.object_class(value)
        module_name = self.api('class_get_name', C.c_char_p, P)(module_type).decode()
        emit(check='data_row_registered', service=service_name, field=selection['field'], value_type=module_name)

    def bootstrap_repository(self):
        klass=self.resolve('MX.AppData.Repository.AppRepository, BlueArchive')
        repository=self.keep(self.object_new(klass))
        self.call(klass,'.ctor',repository)
        manager=self.resolve('MX.Data.DataManager, BlueArchive')
        self.call(manager,'set_Repository',None,[repository])
        emit(check='native_repository_constructed', type='MX.AppData.Repository.AppRepository')
        # A constructed but unloaded reader silently returns misses. Invoke its
        # original loader and require completion before any battle execution.
        get_field=self.api('field_get_value_object',P,P,P)
        file_repository=self.keep(get_field(self.field(klass,b'_memoryPackFileRepository'),repository))
        readers=self.keep(get_field(self.field(self.object_class(file_repository),b'_dictionary'),file_repository))
        values=self.call(self.object_class(readers),'get_Values',readers)
        iterator=self.call(self.object_class(values),'GetEnumerator',values)
        iterator_class=self.object_class(iterator)
        # Runtime invoke on a boxed value-type expects its unboxed data pointer.
        instance=self.unbox(iterator) if self.is_value(iterator_class) else iterator
        while C.c_bool.from_address(self.unbox(self.call(iterator_class,'MoveNext',instance))).value:
            reader=self.call(iterator_class,'get_Current',instance)
            reader_class=self.object_class(reader)
            self.call(reader_class,'Load',reader)
            complete=self.call(reader_class,'get_LoadComplete',reader)
            if not C.c_bool.from_address(self.unbox(complete)).value:
                raise RuntimeError('Native file repository load incomplete')
            emit(check='native_file_reader_loaded',type=self.api('class_get_name',C.c_char_p,P)(reader_class).decode())


def worker(args):
    C.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    runtime = Runtime(args.game.resolve())
    emit(check='runtime_initialized', original_exe_launched=False)
    fixture = json.loads(args.fixture.read_text(encoding='utf-8'))
    setting = runtime.restore(fixture)
    if args.stage=='inspect':
        klass=runtime.object_class(setting)
        instance=runtime.unbox(setting) if runtime.is_value(klass) else setting
        values={}
        for name in ('Id','DevName','CostumeGroupId','CharacterAIId','ExternalBTId','PersonalityId','CharacterSkillListGroupId','ModelPrefabName'):
            method=runtime.method(klass,('get_'+name).encode(),0)
            if not method: continue
            value=runtime.call(klass,'get_'+name,instance)
            if not value: values[name]=None;continue
            typ=runtime.api('class_get_name',C.c_char_p,P)(runtime.object_class(value)).decode()
            if typ=='String':
                values[name]=C.wstring_at(runtime.api('string_chars',P,P)(value),runtime.api('string_length',C.c_int,P)(value))
            elif typ in ('Int64','UInt64'):
                values[name]=(C.c_int64 if typ=='Int64' else C.c_uint64).from_address(runtime.unbox(value)).value
            elif typ in ('Int32','UInt32'):
                values[name]=(C.c_int32 if typ=='Int32' else C.c_uint32).from_address(runtime.unbox(value)).value
        emit(check='data_row_properties',**values)
        return
    if args.data_dir:
        for path in sorted(args.data_dir.glob('*.json')):
            runtime.register_data_row(json.loads(path.read_text(encoding='utf-8')))
    klass = runtime.object_class(setting)
    observations = {}
    for name in ('RandomSeed', 'BattleDurationInFrame'):
        value = runtime.call(klass, 'get_' + name, setting)
        observations[name] = C.c_int32.from_address(runtime.unbox(value)).value
    emit(check='initial_properties', **observations)
    if args.stage == 'initialize':
        runtime.bootstrap_repository()
        wrapper_class = runtime.resolve('MX.Visual.Battles.O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56, BlueArchive')
        wrapper = runtime.keep(runtime.object_new(wrapper_class))
        runtime.call(wrapper_class, '.ctor', wrapper)
        emit(check='initialize_real_setting', state='entering')
        runtime.call(wrapper_class, 'Initialize', wrapper, [setting])
        emit(check='initialize_real_setting', passed=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', required=True, type=Path)
    parser.add_argument('--fixture', required=True, type=Path)
    parser.add_argument('--stage', choices=['restore', 'initialize','inspect'], default='restore')
    parser.add_argument('--data-dir', type=Path)
    parser.add_argument('--worker', action='store_true')
    args = parser.parse_args()
    if args.worker:
        worker(args)
    else:
        start = time.perf_counter()
        command = [sys.executable, str(Path(__file__).resolve()), '--worker', '--game', str(args.game.resolve()),
                   '--fixture', str(args.fixture.resolve()), '--stage', args.stage]
        if args.data_dir:
            command.extend(['--data-dir', str(args.data_dir.resolve())])
        try:
            run = subprocess.run(command, capture_output=True, timeout=30)
            emit(stage=args.stage, wall_ms=(time.perf_counter()-start)*1000, exit_hex=hex(run.returncode & 0xffffffff),
                 stdout=run.stdout.decode('utf-8', errors='replace'), stderr=run.stderr.decode('utf-8', errors='replace'),
                 battle_executed=False, equivalent_verified=False)
        except subprocess.TimeoutExpired:
            emit(stage=args.stage, timeout=True, battle_executed=False, equivalent_verified=False)
