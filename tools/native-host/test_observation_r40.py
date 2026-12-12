"""Exercise read-plan and input log semantics without loading a battle runtime."""
import ctypes as C
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

spec = importlib.util.spec_from_file_location('battle_runner', Path(__file__).with_name('run-battle.py'))
battle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(battle)


class Runtime:
    """Record native calls and root sequence independently of metadata lookups."""
    cache_api = True

    def __init__(self):
        self.trace = []
        self.classes = 0

    def object_class(self, obj):
        self.classes += 1
        return obj['type'] if isinstance(obj, dict) else {C.c_int32: 'Int32', C.c_int64: 'Int64'}[type(obj)]

    def api(self, name, *signature):
        return {'class_get_name': lambda klass: klass.encode(),
                'class_get_namespace': lambda klass: b'Example',
                'class_is_enum': lambda klass: False,
                'method_get_class': lambda method: method[0],
                'field_get_value_object': self.read_field}[name]

    def keep(self, obj):
        self.trace.append(('keep', self.object_class(obj)))
        return obj

    def is_value(self, klass):
        return klass == 'ValueIterator'

    def unbox(self, obj):
        if isinstance(obj, dict):
            self.trace.append(('unbox', obj['type']))
            return obj['value']
        return C.addressof(obj)

    def method(self, klass, name, arity):
        return klass, name.decode(), arity

    def field(self, klass, name):
        return klass, name.decode()

    def read_field(self, field, obj):
        self.trace.append(('field', field))
        if field[0] != obj['type']:
            raise ValueError('field metadata leaked across classes')
        return obj[field[1]]

    def invoke_resolved(self, method, name, obj, args):
        self.trace.append(('invoke', method))
        if method != (obj['type'], name, len(args)):
            raise ValueError('wrong method plan')
        if name == 'GetEnumerator':
            return self.keep(obj['iterator'])
        if name == 'MoveNext':
            obj['position'] += 1
            return self.keep(C.c_int32(obj['position'] < len(obj['values'])))
        if name == 'get_Current':
            return self.keep(obj['values'][obj['position']])
        if name == 'get_Fail':
            raise RuntimeError('getter error')
        return self.keep(obj[name])


def exercise(cls, cache_api):
    runtime = Runtime()
    runtime.cache_api = cache_api
    reader = cls(runtime)
    reader.cache_metadata = True
    results = []
    for n, kind in enumerate(['A', 'A', 'B', 'A']):
        obj = dict(type=kind, get_Cost=C.c_int32(n), get_Actor=C.c_int64(1 << 40))
        results.append(reader.typename(obj))
        results.append(reader.props(obj, ['Cost', 'Actor']))
        obj['get_Cost'].value += 1
        results.append(reader.props(obj, ['Actor', 'Cost']))
        for label, field in reader._skill_fields:
            obj['<' + field + '>k__BackingField'] = obj['get_Actor' if label == 'characterId' else 'get_Cost']
        results.append(reader.skill_use(obj))
    for kind in ['ValueIterator', 'ReferenceIterator']:
        for values in [[], [1], [42, -6], []]:
            state = dict(type=kind, position=-1, values=list(map(C.c_int32, values)))
            iterator = dict(type=kind, value=state) if runtime.is_value(kind) else state
            results.append([v.value for v in reader.items(dict(type='List', iterator=iterator))])
    return json.dumps(results), runtime.trace, runtime.classes


class ObservationTests(unittest.TestCase):
    def test_worker_arguments_and_metadata_report(self):
        runtime = Runtime()
        args = SimpleNamespace(stats=False, buffs=False, internals=False, support=False, queues=False, world=False)
        legacy = battle.make_observation(runtime, args)
        self.assertEqual(legacy.metadata_report(),
                         dict(enabled=False, fast=False, methods=0, fields=0, scalar_types=0))
        for fast in (False, True):
            for metadata in (False, True):
                args.experimental_fast_observation = fast
                args.experimental_observation_metadata = metadata
                args.experimental_indexed_uses = True
                obs = battle.make_observation(runtime, args)
                self.assertEqual(obs.metadata_report()['fast'], fast)
                self.assertEqual(obs.metadata_report()['enabled'], fast or metadata)
                self.assertEqual(isinstance(obs, battle.FastObservation), fast)
                self.assertTrue(obs.indexed_uses)

    def test_live_getters_fields_and_roots(self):
        for cache_api in [True, False]:
            expected = exercise(battle.Observation, cache_api)
            actual = exercise(battle.FastObservation, cache_api)
            self.assertEqual(expected[:2], actual[:2])
            self.assertLess(actual[2], expected[2])

    def test_failed_getter_keeps_order_and_does_not_publish_plan(self):
        obs = battle.FastObservation(Runtime())
        with self.assertRaisesRegex(RuntimeError, 'getter error'):
            obs.props(dict(type='A', get_Cost=C.c_int32(7)), ['Cost', 'Fail', 'Never'])
        self.assertEqual([m[1] for kind, m in obs.r.trace if kind == 'invoke'], ['get_Cost', 'get_Fail'])
        self.assertEqual(obs.property_plans, {})

    def test_round_scope(self):
        a = battle.FastObservation(Runtime())
        a.props(dict(type='A', get_Cost=C.c_int32(7)), ['Cost'])
        self.assertTrue(a.property_plans)
        self.assertFalse(battle.FastObservation(Runtime()).property_plans)

    def test_log_open_flush_bytes_and_close_on_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            for reuse in (False, True):
                path = Path(directory) / f'{reuse}.jsonl'
                with self.assertRaisesRegex(RuntimeError, 'late'):
                    with battle.InputLog(path, reuse) as log:
                        self.assertFalse(path.exists())
                        for n in range(3):
                            log.append({'sequence': n, 'skill': '投', 'value': -0.0})
                            self.assertEqual(len(path.read_bytes().splitlines()), n + 1)
                        raise RuntimeError('late')
                if reuse:
                    self.assertTrue(log.stream.closed)
            self.assertEqual((Path(directory) / 'False.jsonl').read_bytes(),
                             (Path(directory) / 'True.jsonl').read_bytes())


if __name__ == '__main__':
    unittest.main()
