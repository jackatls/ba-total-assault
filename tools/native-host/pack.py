"""Create, verify, and run a local-only portable native battle scenario pack.

Packages an already captured scenario closure. Windows x64 is required;
an optional local CPython bundle removes the separate Python installation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import subprocess
import sys

ASSEMBLY_SHA256 = 'acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9'
METADATA_SHA256 = 'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0'
FORMAT = 'ba-native-scenario-pack-v5'
CONTROL_FORMAT = 'ba-native-scenario-pack-v4'
GROUND_VISUAL_FORMAT = 'ba-native-scenario-pack-v3'
RAW_INPUT_FORMAT = 'ba-native-scenario-pack-v2'
LEGACY_FORMAT = 'ba-native-scenario-pack-v1'
LEGACY_HOST_FILES = ('run-battle.py', 'restore-setting.py', 'managed_effects.py', 'native-loop.c')
RAW_INPUT_HOST_FILES = (*LEGACY_HOST_FILES, 'native_input.py')
GROUND_VISUAL_HOST_FILES = (*RAW_INPUT_HOST_FILES, 'ground_visual.py')
CONTROL_HOST_FILES = (*GROUND_VISUAL_HOST_FILES, 'native_controls.py')
HOST_FILES = (*CONTROL_HOST_FILES, 'search-native.py', 'search_controller.py', 'search_algorithm.py', 'search_objective.py')
NATIVE_HELPERS = (
    ('status_query', (), 'native-update.c', 'ba-status-query.dll'),
    ('position_center', ('native_position_center.py',), 'native-position-center.c', 'ba-position-center.dll'),
    ('passive_schedule', ('native_passive_schedule.py',), 'native-passive-schedule.c', 'ba-passive-schedule.dll'),
    ('expiry', ('native_expiry.py', 'native_position_center.py'), 'native-expiry.c', 'ba-expiry.dll'),
    ('binary_expression', ('native_binary_expression.py',), 'native-binary-expression.c', 'ba-binary-expression.dll'),
    ('entity_traversal', ('native_entity_traversal.py', 'native_position_center.py'),
     'native-entity-traversal.c', 'ba-entity-traversal.dll'),
    ('passive_scan', ('native_passive_scan.py', 'native_entity_traversal.py', 'native_position_center.py'),
     'native-passive-scan.c', 'ba-passive-scan.dll'),
    ('aura_effect_scan', ('native_aura_effect_scan.py', 'native_position_center.py'),
     'native-aura-effect-scan.c', 'ba-aura-effect-scan.dll'),
    ('effect_constraints', ('native_effect_constraints.py', 'native_position_center.py'),
     'native-effect-constraints.c', 'ba-effect-constraints.dll'),
    ('late_expiry', ('native_late_expiry.py', 'native_entity_traversal.py', 'native_position_center.py'),
     'native-late-expiry.c', 'ba-late-expiry.dll'),
    ('skill_miss', ('native_skill_miss.py', 'native_entity_traversal.py', 'native_position_center.py'),
     'native-skill-miss.c', 'ba-skill-miss.dll'),
    ('coroutine_cleanup', ('native_coroutine_cleanup.py', 'native_position_center.py'),
     'native-coroutine-cleanup.c', 'ba-coroutine-cleanup.dll'),
    ('effect_compaction', ('native_effect_compaction.py', 'native_entity_traversal.py', 'native_position_center.py'),
     'native-effect-compaction.c', 'ba-effect-compaction.dll'),
)
COROUTINE_UPDATE_FILES = ('host/native_update.py', 'host/native_coroutines.py')
RUN_FLAGS = ('buffs', 'internals', 'support', 'queues', 'world', 'boss_state', 'compress_checkpoints',
             'release_observation_roots', 'release_battle_roots', 'ground_visual_directions', 'defer_native_gc',
             'experimental_support_effect_snapshot')
DATA_FORMATS = {'ba-managed-data-row-v1', 'ba-managed-data-field-v1', 'ba-native-excel-cache-v1'}
BUNDLED_PYTHON_FILES = ('python.exe', 'python313.dll', 'python3.dll', 'vcruntime140.dll', 'vcruntime140_1.dll', 'LICENSE.txt')


def python_bundle():
    if os.name != 'nt' or sys.version_info[:2] != (3, 13) or struct.calcsize('P') != 8:
        raise ValueError('Bundling requires an installed Windows x64 CPython 3.13')
    home = Path(sys.base_prefix)
    paths = [home / name for name in BUNDLED_PYTHON_FILES]
    for folder in ('Lib', 'DLLs'):
        for path in sorted((home / folder).rglob('*')):
            relative = path.relative_to(home)
            if path.is_file() and not {'__pycache__', 'site-packages', 'test', 'tests'}.intersection(relative.parts):
                paths.append(path)
    if home / 'Lib/os.py' not in paths or home / 'DLLs/_ctypes.pyd' not in paths:
        raise ValueError('CPython standard library or ctypes extension missing')
    return [(path, 'python/' + path.relative_to(home).as_posix()) for path in paths]


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def confined(root, name):
    relative = PurePosixPath(name)
    if '\\' in name or ':' in name or relative.is_absolute() or '..' in relative.parts or not relative.parts:
        raise ValueError('Invalid pack relative path: ' + name)
    result = root.joinpath(*relative.parts)
    if not result.resolve().is_relative_to(root.resolve()):
        raise ValueError('Pack path escapes its directory: ' + name)
    return result


def verify(directory):
    directory = directory.resolve()
    manifest = read(directory / 'pack.json')
    if manifest.get('format') not in (FORMAT, CONTROL_FORMAT, GROUND_VISUAL_FORMAT, RAW_INPUT_FORMAT, LEGACY_FORMAT):
        raise ValueError('Unsupported scenario pack format')
    names = set()
    for entry in manifest['files']:
        name = entry['path']
        if name in names:
            raise ValueError('Duplicate pack file: ' + name)
        names.add(name)
        path = confined(directory, name)
        if not path.is_file() or path.stat().st_size != entry['bytes'] or digest(path) != entry['sha256']:
            raise ValueError('Pack file integrity mismatch: ' + name)
    host_files = {FORMAT: HOST_FILES, CONTROL_FORMAT: CONTROL_HOST_FILES,
                  GROUND_VISUAL_FORMAT: GROUND_VISUAL_HOST_FILES, RAW_INPUT_FORMAT: RAW_INPUT_HOST_FILES,
                  LEGACY_FORMAT: LEGACY_HOST_FILES}[manifest['format']]
    required = {'runtime/GameAssembly.dll', 'runtime/baselib.dll', 'runtime/ba-loop.dll',
                'runtime/BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat',
                'scenario/fixture.json', 'scenario/plan.json', 'pack.py', *('host/' + name for name in host_files)}
    if manifest.get('bundled_python'):
        required.update({'run.cmd', 'python/python313._pth', 'python/Lib/os.py', 'python/DLLs/_ctypes.pyd',
                         *('python/' + name for name in BUNDLED_PYTHON_FILES)})
        if manifest['format'] == FORMAT:
            required.add('search.cmd')
    if not required.issubset(names) or not any(name.startswith('data/') for name in names):
        raise ValueError('Required pack dependencies missing')
    for option, host_sources, c_source, binary in NATIVE_HELPERS:
        if helper_build := manifest.get(option + '_build'):
            source_path = 'host/' + c_source
            runtime_path = 'runtime/' + binary
            required = {'host/native_update.py', source_path, runtime_path, *('host/' + name for name in host_sources)}
            if (not required.issubset(names)
                    or helper_build['source_sha256'] != digest(directory / source_path)
                    or helper_build['library_sha256'] != digest(directory / runtime_path)):
                raise ValueError(f'{option} source or library does not match its recorded build')
    if manifest.get('coroutine_optimization') and not set(COROUTINE_UPDATE_FILES).issubset(names):
        raise ValueError('Coroutine optimization sources missing')
    allowed = names | {'pack.json', '.gitignore', 'LOCAL-ONLY.txt'}
    for path in directory.rglob('*'):
        if path.is_symlink() or path.is_junction():
            raise ValueError('Scenario packs do not accept linked files or directories')
        relative = path.relative_to(directory).as_posix()
        if path.is_file() and relative not in allowed and not relative.startswith('host/__pycache__/'):
            raise ValueError('Untracked file in pack: ' + relative)
    if digest(directory / 'runtime/GameAssembly.dll') != ASSEMBLY_SHA256:
        raise ValueError('Unsupported native assembly')
    if digest(directory / 'runtime/BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat') != METADATA_SHA256:
        raise ValueError('Unsupported original metadata')
    return manifest


def create(args):
    directory = args.output.resolve()
    if directory.exists():
        raise ValueError('Pack output must be a new directory')
    sources = [args.runtime.resolve(), args.data_dir.resolve(), args.fixture.resolve(), args.plan.resolve()]
    if any(directory.is_relative_to(source) for source in sources):
        raise ValueError('Pack output cannot be inside an input directory')
    fixture = read(args.fixture)
    if fixture.get('format') != 'ba-managed-initial-setting-v1' or not fixture['coverage']['managedSettingComplete']:
        raise ValueError('Complete original initial setting required')
    plan = read(args.plan)
    if not isinstance(plan.get('steps'), list):
        raise ValueError('Native input timeline required')
    pairs = [(args.fixture, 'scenario/fixture.json'), (args.plan, 'scenario/plan.json'),
             (Path(__file__), 'pack.py')]
    pairs += [(Path(__file__).with_name(name), 'host/' + name) for name in HOST_FILES]
    pairs += [(Path(__file__).with_name(Path(name).name), name) for name in COROUTINE_UPDATE_FILES]
    helper_builds = {}
    for option, host_sources, c_source, binary in NATIVE_HELPERS:
        if library := getattr(args, option):
            helper_build = read(library.with_suffix('.build.json'))
            source = Path(__file__).with_name(c_source)
            if helper_build['source_sha256'] != digest(source) or helper_build['library_sha256'] != digest(library):
                raise ValueError(f'{option} library build does not match current source')
            pairs += [(Path(__file__).with_name(name), 'host/' + name) for name in (*host_sources, c_source)]
            pairs.append((library, 'runtime/' + binary))
            helper_builds[option + '_build'] = {key: helper_build[key] for key in
                                                ('compiler', 'version', 'source_sha256', 'library_sha256')}
    for name in ('GameAssembly.dll', 'baselib.dll', 'ba-loop.dll', 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat'):
        pairs.append((args.runtime / name, 'runtime/' + name))
    assets = args.runtime / 'BlueArchive_Data/_MX/AddressableAsset'
    for path in sorted(assets.rglob('*')):
        if path.is_file():
            if path.suffix not in ('.bytes', '.json', '.bin'):
                raise ValueError('Unexpected captured asset: ' + path.name)
            pairs.append((path, 'runtime/' + path.relative_to(args.runtime).as_posix()))
    for path in sorted(args.data_dir.glob('*.json')):
        if read(path).get('format') not in DATA_FORMATS:
            raise ValueError('Unexpected data file format: ' + path.name)
        pairs.append((path, 'data/' + path.name))
    if args.bundle_python:
        pairs += python_bundle()
    pairs = list(dict.fromkeys(pairs))
    for source, _ in pairs:
        if not source.is_file() or source.is_symlink():
            raise ValueError('Missing regular source file: ' + str(source))
    if digest(args.runtime / 'GameAssembly.dll') != ASSEMBLY_SHA256:
        raise ValueError('Unsupported native assembly')
    build = read(args.runtime / 'ba-loop.build.json')
    if build['source_sha256'] != digest(Path(__file__).with_name('native-loop.c')) or build['library_sha256'] != digest(args.runtime / 'ba-loop.dll'):
        raise ValueError('Batching library build does not match current source')
    directory.mkdir(parents=True)
    (directory / '.gitignore').write_text('*\n', encoding='utf-8')
    (directory / 'LOCAL-ONLY.txt').write_text('Contains local original game binaries and captured assets. Keep this pack out of the source repository.\n', encoding='utf-8')
    entries = []
    def add_entry(target, name):
        entries.append(dict(path=name, bytes=target.stat().st_size, sha256=digest(target)))

    for source, name in pairs:
        target = confined(directory, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        if args.link_local_inputs and name.startswith(('runtime/', 'data/')):
            os.link(source.resolve(), target)
        else:
            shutil.copyfile(source, target)
        add_entry(target, name)
    if args.bundle_python:
        generated = {
            'python/python313._pth': 'Lib\nDLLs\n../host\n..\n',
            'run.cmd': '@echo off\n' + r'"%~dp0python\python.exe" -B "%~dp0pack.py" run --pack "%~dp0." %*' + '\nexit /b %ERRORLEVEL%\n',
            'search.cmd': '\n'.join((
                '@echo off',
                r'"%~dp0python\python.exe" -B "%~dp0pack.py" verify --pack "%~dp0."',
                'if errorlevel 1 exit /b 1',
                r'"%~dp0python\python.exe" -B "%~dp0host\search-native.py" --game "%~dp0runtime" --data "%~dp0data" --fixture "%~dp0scenario\fixture.json" %*',
                'exit /b %ERRORLEVEL%', '',
            )),
        }
        for name, contents in generated.items():
            target = confined(directory, name)
            target.write_text(contents, encoding='ascii')
            add_entry(target, name)
    manifest = dict(format=FORMAT, files=entries, platform='Windows x64', python='3.13 (tested 3.13.17)',
                    bundled_python=args.bundle_python, local_input_links=args.link_local_inputs,
                    coroutine_optimization=True,
                    native_loop_build={key: build[key] for key in ('compiler', 'version', 'source_sha256', 'library_sha256')},
                    provenance='Already captured local scenario closure; file content hashes identify exact inputs and host code',
                    external_runtime_dependencies=([] if args.bundle_python else ['Python x64']) + ['Windows system libraries'],
                    game_application_required=False, unity_player_required=False, server_required=False,
                    minimality_verified=False, complete_world_equivalence_verified=False,
                    scenario_or_seed_changes_require_validation=True)
    manifest.update(helper_builds)
    (directory / 'pack.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    verify(directory)
    print(json.dumps(dict(pack=str(directory), files=len(entries), bytes=sum(row['bytes'] for row in entries), verified=True)))


def run(args):
    directory = args.pack.resolve()
    manifest = verify(directory)
    if args.ground_visual_directions and manifest['format'] not in (FORMAT, CONTROL_FORMAT, GROUND_VISUAL_FORMAT):
        raise ValueError('Ground visual direction adapter requires a v3 or newer scenario pack')
    if read(directory / 'scenario/plan.json').get('controls') and manifest['format'] not in (FORMAT, CONTROL_FORMAT):
        raise ValueError('Native UI control replay requires a v4 or newer scenario pack')
    output = args.output.resolve()
    if output.exists() or output.is_relative_to(directory):
        raise ValueError('Run output must be new and outside the immutable scenario pack')
    interpreter = str(directory / 'python/python.exe') if manifest.get('bundled_python') else sys.executable
    command = [interpreter, '-B', str(directory / 'host/run-battle.py'), '--game', str(directory / 'runtime'),
               '--fixture', str(directory / 'scenario/fixture.json'), '--data-dir', str(directory / 'data'),
               '--plan', str(directory / 'scenario/plan.json'), '--output', str(output), '--engine', args.engine,
               '--repeat', str(args.repeat), '--checkpoint-frames', str(args.checkpoint_frames),
               '--timeout-seconds', str(args.timeout_seconds)]
    if args.seed is not None:
        command += ['--seed', str(args.seed)]
    if args.max_updates is not None:
        command += ['--max-updates', str(args.max_updates)]
    if not args.api_cache:
        command.append('--no-api-cache')
    for option, _, _, binary in NATIVE_HELPERS:
        if getattr(args, 'experimental_' + option):
            if not manifest.get(option + '_build'):
                raise ValueError(f'The verified pack does not include the {option} helper')
            command += ['--experimental-' + option.replace('_', '-'), str(directory / 'runtime' / binary)]
    if args.experimental_coroutine_closures:
        if not manifest.get('coroutine_optimization'):
            raise ValueError('The verified pack does not include coroutine optimization')
        command.append('--experimental-coroutine-closures')
    for name in RUN_FLAGS:
        if getattr(args, name):
            command.append('--' + name.replace('_', '-'))
    environment = os.environ.copy()
    for name in list(environment):
        if name.upper().startswith('BA_') or name.upper() in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'PYTHONPATH', 'PYTHONHOME'):
            del environment[name]
    result = subprocess.run(command, cwd=directory, env=environment)
    if output.is_dir():
        (output / 'pack-provenance.json').write_text(json.dumps(dict(pack=str(directory), manifest_sha256=digest(directory / 'pack.json'),
            command=command, process_returncode=result.returncode, verified_before_run=True), indent=2), encoding='utf-8')
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    build = commands.add_parser('create')
    for name in ('runtime', 'data-dir', 'fixture', 'plan', 'output'):
        build.add_argument('--' + name, type=Path, required=True)
    build.add_argument('--bundle-python', action='store_true', help='Copy the local CPython 3.13 runtime and standard library')
    build.add_argument('--link-local-inputs', action='store_true', help='Hard-link game inputs on the same local volume')
    for option, _, _, _ in NATIVE_HELPERS:
        build.add_argument('--' + option.replace('_', '-'), type=Path, help='Include the helper and its adjacent build manifest')
    check = commands.add_parser('verify')
    check.add_argument('--pack', type=Path, default=Path(__file__).parent)
    execute = commands.add_parser('run')
    execute.add_argument('--pack', type=Path, default=Path(__file__).parent)
    execute.add_argument('--output', type=Path, required=True)
    execute.add_argument('--engine', choices=('python', 'native-batch', 'native-direct'), default='native-direct')
    execute.add_argument('--repeat', type=int, default=1)
    execute.add_argument('--checkpoint-frames', type=int, default=300)
    execute.add_argument('--timeout-seconds', type=int, default=60)
    execute.add_argument('--seed', type=int)
    execute.add_argument('--max-updates', type=int)
    execute.add_argument('--api-cache', action=argparse.BooleanOptionalAction, default=True)
    for option, _, _, _ in NATIVE_HELPERS:
        execute.add_argument('--experimental-' + option.replace('_', '-'), action='store_true',
                             help=f'Enable the packaged {option.replace("_", " ")} helper')
    execute.add_argument('--experimental-coroutine-closures', action='store_true',
                         help='Enable the packaged native coroutine optimization')
    for name in RUN_FLAGS:
        execute.add_argument('--' + name.replace('_', '-'), action='store_true')
    args = parser.parse_args()
    if args.action == 'create':
        create(args)
    elif args.action == 'verify':
        manifest = verify(args.pack)
        print(json.dumps(dict(verified=True, files=len(manifest['files']), manifest_sha256=digest(args.pack / 'pack.json'))))
    else:
        return run(args)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
