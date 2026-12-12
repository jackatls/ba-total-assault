"""Unit tests for observer and profile selection. No combat timing claims."""
import ctypes
from pathlib import Path
import runpy
import tempfile
import unittest

from update_profiles import BASE, options, profile

Observation = runpy.run_path(str(Path(__file__).with_name('run-battle.py')))['Observation']


class PollTests(unittest.TestCase):
    def test_reacquire_and_read_only_new_item(self):
        obs = Observation(None)
        obs.indexed_uses = True
        reads, rows = [], [5, 7]
        obs.skill_history = lambda wrapper: rows
        obs.typename = lambda obj: 'System.Collections.Generic.List`1'
        obs.scalar = obs.skill_use = lambda value: value

        def call(obj, name, args=()):
            if name == 'get_Count':
                return len(obj)
            self.assertEqual(name, 'get_Item')
            index = ctypes.c_int32.from_address(args[0]).value
            reads.append(index)
            return obj[index]

        obs.call = call
        self.assertEqual(obs.poll_skills(None), (2, None))
        self.assertEqual(obs.poll_skills(None, 2), (2, None))
        rows = [4, 8, 10]
        self.assertEqual(obs.poll_skills(None, 2), (3, 10))
        self.assertEqual(obs.poll_skills(None, 1), (3, None))  # caller rejects two new entries
        self.assertEqual(reads, [2])
        self.assertEqual(obs.use_polls, dict(indexed=4, fallback=0))
        rows = range(100001)
        with self.assertRaises(RuntimeError):
            obs.poll_skills(None)

    def test_unknown_collection_falls_back(self):
        obs = Observation(None)
        obs.indexed_uses = True
        obs.skill_history = lambda wrapper: object()
        obs.typename = lambda obj: 'OtherCollection'
        obs.skill_uses = lambda wrapper: [4, 9]
        self.assertEqual(obs.poll_skills(None, 1), (2, 9))
        self.assertEqual(obs.use_polls, dict(indexed=0, fallback=1))

    def test_lookup_key_and_values(self):
        class Runtime:
            def __init__(self):
                self.lookups = []

            def method(self, cls, name, count):
                self.lookups.append((cls, name, count))
                return len(self.lookups)

            def api(self, *_):
                return lambda method: method

            def object_class(self, obj):
                return obj[0]

            def is_value(self, owner):
                return False

            def invoke_resolved(self, method, name, obj, args):
                return method, obj[1]

        obs = Observation(Runtime())
        obs.cache_metadata = True
        self.assertEqual(obs.call((3, 41), 'get_Item', [1]), (1, 41))
        self.assertEqual(obs.call((3, 42), 'get_Item', [1]), (1, 42))
        self.assertEqual(obs.call((3, 43), 'get_Item'), (2, 43))
        self.assertEqual(obs.call((4, 44), 'get_Item'), (3, 44))


class Profiles(unittest.TestCase):
    def test_explicit_flags_and_replacement(self):
        self.assertEqual(options('native'), {})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in (*BASE, 'coroutine-cleanup', 'skill-miss', 'entity-batch'):
                (root / ('ba-' + name + '.dll')).touch()
            batch = root / 'ba-entity-batch.dll'
            legacy = options('legacy', root)
            self.assertNotIn('experimental_coroutine_cleanup', legacy)
            flags = profile('batch', root, batch)
            self.assertEqual(flags.count('--experimental-entity-traversal'), 1)
            self.assertIn(str(batch.resolve()), flags)
            for key in ('coroutine-cleanup', 'skill-miss', 'indexed-uses', 'observation-metadata'):
                self.assertIn('--experimental-' + key, flags)
            with self.assertRaises(ValueError):
                options('batch', root)
            batch.unlink()
            with self.assertRaises(FileNotFoundError):
                options('batch', root, batch)


if __name__ == '__main__':
    unittest.main()
