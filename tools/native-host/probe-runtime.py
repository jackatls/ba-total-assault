"""Isolated IL2CPP bootstrap experiment, never a battle/equivalence benchmark.

Uses the locally installed DLLs and metadata; does not launch BlueArchive.exe.
Native failure is confined to a child process and recorded by the parent.
"""
import argparse
import ctypes
import json
import os
import pathlib
import re
import subprocess
import sys
import time


def emit(**row):
    print(json.dumps(row), flush=True)


def worker(game, stage):
    with os.add_dll_directory(str(game)):
        assembly = ctypes.WinDLL(str(game / 'GameAssembly.dll'))
        emit(check='load_library', passed=True)
        module = ctypes.windll.kernel32.GetModuleHandleW
        module.argtypes, module.restype = [ctypes.c_wchar_p], ctypes.c_void_p
        emit(check='loaded_modules', unity_player_loaded=bool(module('UnityPlayer.dll')),
             blue_archive_exe_loaded=bool(module('BlueArchive.exe')))
        if stage == 'load':
            return
        setter = assembly.il2cpp_set_data_dir
        setter.argtypes = [ctypes.c_char_p]
        setter.restype = None
        setter(str(game / 'BlueArchive_Data' / 'il2cpp_data').encode('utf-8'))
        emit(check='set_data_dir', passed=True)
        init = assembly.il2cpp_init
        init.argtypes = [ctypes.c_char_p]
        init.restype = ctypes.c_int
        emit(check='init', state='entering')
        result = init(b'BAStandaloneProbe')
        emit(check='init', result=result)
        domain = assembly.il2cpp_domain_get
        domain.argtypes = []
        domain.restype = ctypes.c_void_p
        emit(check='domain', present=bool(domain()))
        if stage == 'init':
            return
        def api(name, result, *arguments):
            function = getattr(assembly, 'il2cpp_' + name)
            function.restype, function.argtypes = result, list(arguments)
            return function
        pointer, size = ctypes.c_void_p, ctypes.c_size_t
        get_assemblies = api('domain_get_assemblies', ctypes.POINTER(pointer), pointer, ctypes.POINTER(size))
        get_image = api('assembly_get_image', pointer, pointer)
        image_name = api('image_get_name', ctypes.c_char_p, pointer)
        class_count = api('image_get_class_count', size, pointer)
        get_class = api('image_get_class', pointer, pointer, size)
        class_name = api('class_get_name', ctypes.c_char_p, pointer)
        class_namespace = api('class_get_namespace', ctypes.c_char_p, pointer)
        methods = api('class_get_methods', pointer, pointer, ctypes.POINTER(pointer))
        method_name = api('method_get_name', ctypes.c_char_p, pointer)
        parameter_count = api('method_get_param_count', ctypes.c_uint32, pointer)
        parameter_type = api('method_get_param', pointer, pointer, ctypes.c_uint32)
        type_name = api('type_get_name', pointer, pointer)
        free = api('free', None, pointer)
        def typename(value):
            text = type_name(value)
            try:
                return ctypes.string_at(text).decode()
            finally:
                free(text)
        count = size()
        assemblies = get_assemblies(domain(), ctypes.byref(count))
        selected = []
        wrapper = None
        setting_class = None
        pattern = re.compile(r'BattleSetting|^Battle$|BattleWrapper|ExcelTable|SkillData|Skill.*Database|Resource.*Manager|O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56')
        images = []
        for index in range(count.value):
            image = get_image(assemblies[index])
            name = image_name(image).decode()
            images.append(name)
            for ordinal in range(class_count(image)):
                klass = get_class(image, ordinal)
                name = class_name(klass).decode()
                if not pattern.search(name):
                    continue
                namespace = class_namespace(klass).decode()
                iterator, member_list = pointer(), []
                while True:
                    method = methods(klass, ctypes.byref(iterator))
                    if not method:
                        break
                    member_list.append({'name': method_name(method).decode(), 'parameters': parameter_count(method),
                                        'parameter_types': [typename(parameter_type(method, p)) for p in range(parameter_count(method))]})
                selected.append({'namespace': namespace, 'name': name, 'methods': member_list})
                if name == 'O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56':
                    wrapper = klass
                if name == 'BattleSetting' and namespace == 'MX.Logic.Data':
                    setting_class = klass
        emit(check='catalog', images=images, classes=selected)
        if stage in ('construct', 'initialize-empty'):
            if not wrapper:
                raise RuntimeError('Native simulation wrapper not found')
            create = api('object_new', pointer, pointer)
            get_method = api('class_get_method_from_name', pointer, pointer, ctypes.c_char_p, ctypes.c_int)
            invoke = api('runtime_invoke', pointer, pointer, pointer, pointer, ctypes.POINTER(pointer))
            emit(check='wrapper_constructor', state='entering')
            obj = create(wrapper)
            keep = api('gchandle_new', ctypes.c_uint32, pointer, ctypes.c_bool)
            handles = [keep(obj, False)]
            exception = pointer()
            invoke(get_method(wrapper, b'.ctor', 0), obj, None, ctypes.byref(exception))
            emit(check='wrapper_constructor', object_present=bool(obj), managed_exception=bool(exception.value))
            if exception.value:
                return
            if stage == 'initialize-empty':
                # Intentionally incomplete input: diagnose dependencies, never score this as a battle.
                setting = create(setting_class)
                handles.append(keep(setting, False))
                invoke(get_method(setting_class, b'.ctor', 0), setting, None, ctypes.byref(exception))
                emit(check='empty_setting_constructor', managed_exception=bool(exception.value))
                if exception.value:
                    return
                args = (pointer * 1)(setting)
                emit(check='initialize_empty_setting', state='entering', valid_battle_fixture=False)
                invoke(get_method(wrapper, b'Initialize', 1), obj, args, ctypes.byref(exception))
                error = None
                stack = None
                if exception.value:
                    formatter = api('format_exception', None, pointer, pointer, ctypes.c_int)
                    buffer = ctypes.create_string_buffer(4096)
                    formatter(exception, buffer, len(buffer))
                    error = buffer.value.decode('utf-8', errors='replace')
                    stack_formatter = api('format_stack_trace', None, pointer, pointer, ctypes.c_int)
                    stack_formatter(exception, buffer, len(buffer))
                    stack = buffer.value.decode('utf-8', errors='replace')
                emit(check='initialize_empty_setting', managed_exception=bool(exception.value), error=error,
                     stack=stack, valid_battle_fixture=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--game', type=pathlib.Path, required=True)
    parser.add_argument('--stage', choices=['load', 'init', 'catalog', 'construct', 'initialize-empty'], default='load')
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--timeout', type=float, default=20)
    args = parser.parse_args()
    if args.worker:
        # Suppress OS crash dialogs in this disposable process only.
        ctypes.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
        worker(args.game.resolve(), args.stage)
    else:
        command = [sys.executable, str(pathlib.Path(__file__).resolve()),
                   '--worker', '--game', str(args.game.resolve()), '--stage', args.stage]
        start = time.perf_counter()
        try:
            run = subprocess.run(command, capture_output=True, timeout=args.timeout)
            report = {'exit_code': run.returncode, 'exit_hex': hex(run.returncode & 0xffffffff),
                      'stdout': run.stdout.decode('utf-8', errors='replace'),
                      'stderr': run.stderr.decode('utf-8', errors='replace')}
        except subprocess.TimeoutExpired as error:
            report = {'timeout': True, 'stdout': (error.stdout or b'').decode('utf-8', errors='replace'),
                      'stderr': (error.stderr or b'').decode('utf-8', errors='replace')}
        emit(stage=args.stage, elapsed_ms=(time.perf_counter() - start) * 1000,
             battle_executed=False, equivalent_verified=False, **report)
