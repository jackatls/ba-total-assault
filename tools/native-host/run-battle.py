"""Run the original battle in an isolated process; equivalence is not assumed.

All data and observations stay in the explicitly selected local output folder.
No gameplay methods, random numbers, time steps, or missing data are replaced.
"""
import argparse
import ctypes as C
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import time

spec = importlib.util.spec_from_file_location('restore_setting', Path(__file__).with_name('restore-setting.py'))
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)
P = C.c_void_p
STATE = 'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604'
WRAPPER = 'MX.Visual.Battles.O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56, BlueArchive'


class Observation:
    def __init__(self, runtime):
        self.r = runtime

    def call(self, obj, name, args=()):
        klass = self.r.object_class(obj)
        method = self.r.method(klass, name.encode(), len(args))
        owner = self.r.api('method_get_class', P, P)(method) if method else klass
        return self.r.call(klass, name, self.r.unbox(obj) if self.r.is_value(owner) else obj, args)

    def field(self, obj, name):
        definition = self.r.field(self.r.object_class(obj), name.encode())
        if not definition:
            raise RuntimeError('Observation field missing: ' + name)
        return self.r.keep(self.r.api('field_get_value_object', P, P, P)(definition, obj))

    def scalar(self, obj):
        if not obj:
            return None
        r = self.r
        klass = r.object_class(obj)
        name = r.api('class_get_name', C.c_char_p, P)(klass).decode()
        if name == 'String':
            return C.wstring_at(r.api('string_chars', P, P)(obj), r.api('string_length', C.c_int, P)(obj))
        if r.api('class_is_enum', C.c_bool, P)(klass):
            return {'value': self.scalar(self.field(obj, 'value__')), 'label': self.scalar(self.call(obj, 'ToString'))}
        primitives = {'Boolean': C.c_bool, 'Byte': C.c_uint8, 'SByte': C.c_int8,
                      'Int16': C.c_int16, 'UInt16': C.c_uint16, 'Int32': C.c_int32,
                      'UInt32': C.c_uint32, 'Int64': C.c_int64, 'UInt64': C.c_uint64,
                      'Single': C.c_float, 'Double': C.c_double}
        if name in primitives:
            value = primitives[name].from_address(r.unbox(obj)).value
            return str(value) if name in ('Int64', 'UInt64') else value
        if name == 'EntityId':
            return C.c_int32.from_address(r.unbox(obj)).value
        if name in ('Vector2', 'Vector3'):
            return {axis: self.scalar(self.field(obj, axis)) for axis in ('x', 'y', 'z')[:int(name[-1])]}
        raise RuntimeError('Unsupported observation scalar: ' + name)

    def props(self, obj, names):
        return {name: self.scalar(self.call(obj, 'get_' + name)) for name in names}

    def items(self, obj):
        if not obj:
            return []
        iterator = self.call(obj, 'GetEnumerator')
        values = []
        while self.scalar(self.call(iterator, 'MoveNext')):
            values.append(self.call(iterator, 'get_Current'))
            if len(values) > 100000:
                raise RuntimeError('Observation collection limit')
        return values

    def state(self, wrapper, battle):
        summary = self.call(wrapper, 'get_Summary')
        return {
            'battle': self.props(battle, ['CurrentFrame', 'CurrentGameTimeFrame', 'RemainGameTimeFrame', 'IsPlayerWin', 'StageId']),
            'logicState': self.scalar(self.call(battle, STATE)),
            'entities': [self.props(entity, ['EntityId', 'Name', 'Alive', 'HitPoint', 'MaxHitPoint',
                                           'Position2D', 'Direction', 'CurrentBehavior', 'CurrentActionState'])
                         for entity in self.items(self.call(battle, 'get_AllActiveCharacters'))],
            'summary': self.props(summary, ['EndType', 'EndFrame', 'Winner']),
            'stats': [{'EntityId': self.scalar(self.call(entity, 'get_EntityId')),
                       'Name': self.scalar(self.call(entity, 'get_Name')),
                       'stats': {self.scalar(self.call(pair, 'get_Key'))['label']: self.scalar(self.call(pair, 'get_Value'))
                                 for pair in self.items(self.field(self.call(entity, 'get_CurrentStat'), 'valueTable'))}}
                      for entity in self.items(self.call(battle, 'get_AllActiveCharacters'))],
        }


def worker(args):
    C.windll.kernel32.SetErrorMode(0x0001 | 0x0002 | 0x8000)
    started = time.perf_counter()
    runtime = host.Runtime(args.game.resolve())
    if args.trace:
        host.emit(check='trace_ready', pid=os.getpid())
        if sys.stdin.readline().strip() != 'continue':
            raise RuntimeError('Trace handshake missing')
    setting = runtime.restore(json.loads(args.fixture.read_text(encoding='utf-8')))
    for path in sorted(args.data_dir.glob('*.json')):
        runtime.register_data_row(json.loads(path.read_text(encoding='utf-8')))
    runtime.bootstrap_repository()
    loaded = time.perf_counter()
    obs = Observation(runtime)
    klass = runtime.resolve(WRAPPER)
    wrapper = runtime.keep(runtime.object_new(klass))
    runtime.call(klass, '.ctor', wrapper)
    runtime.call(klass, 'Initialize', wrapper, [setting])
    host.emit(check='native_initialize', passed=True)
    battle = obs.call(wrapper, 'get_Battle')
    obs.call(battle, 'Prepare')
    host.emit(check='native_prepare', passed=True)
    obs.call(battle, 'Begin')
    host.emit(check='native_begin', passed=True)
    ready = time.perf_counter()
    updates, compute_seconds = 0, 0.0
    with (args.output / 'checkpoints.jsonl').open('x', encoding='utf-8') as log:
        state = obs.state(wrapper, battle)
        log.write(json.dumps(state) + '\n')
        log.flush()
        while state['logicState']['value'] != 3 and updates < args.max_updates:
            batch_start = time.perf_counter()
            for _ in range(min(args.checkpoint_frames, args.max_updates - updates)):
                if obs.scalar(obs.call(battle, STATE))['value'] == 3:
                    break
                obs.call(battle, 'Update')
                obs.call(battle, 'PopSnapshot')
                updates += 1
            compute_seconds += time.perf_counter() - batch_start
            state = obs.state(wrapper, battle)
            log.write(json.dumps(state) + '\n')
            log.flush()
            host.emit(check='native_checkpoint', frame=state['battle']['CurrentFrame'], updates=updates)
    report = dict(engine='original GameAssembly in standalone Python process',
                  original_exe_launched=False, unity_player_loaded=False,
                  battle_executed=updates > 0, completed=state['logicState']['value'] == 3,
                  equivalence_verified=False, updates=updates, final=state,
                  timings_ms=dict(load=(loaded-started)*1000, initialize=(ready-loaded)*1000,
                                  compute_with_host_calls=compute_seconds*1000,
                                  battle_with_observation=(time.perf_counter()-ready)*1000))
    (args.output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    host.emit(check='native_battle_result', **{k:v for k,v in report.items() if k != 'final'})
    if not report['completed']:
        raise RuntimeError('Battle did not finish within update budget')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--max-updates', type=int, default=6000)
    parser.add_argument('--checkpoint-frames', type=int, default=300)
    parser.add_argument('--worker', action='store_true')
    parser.add_argument('--trace', action='store_true')
    args = parser.parse_args()
    if args.max_updates < 1 or args.checkpoint_frames < 1:
        parser.error('Positive update/checkpoint budgets required')
    if args.worker:
        worker(args)
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        command = [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:], '--worker']
        with (args.output / 'stdout.jsonl').open('xb') as stdout, (args.output / 'stderr.log').open('xb') as stderr:
            try:
                process = subprocess.run(command, stdout=stdout, stderr=stderr, timeout=60)
                result = dict(exit_hex=hex(process.returncode & 0xffffffff), timeout=False)
            except subprocess.TimeoutExpired:
                result = dict(exit_hex=None, timeout=True)
        (args.output / 'process.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        print(json.dumps(result))
        sys.exit(0 if result['exit_hex'] == '0x0' else 1)
