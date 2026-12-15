"""Checkpoint lifetime tests. No game data or compiled module required."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase, mock

from compiled_r49 import CompiledCheckpoint, load_reader
from update_r40 import series_flags


class MockReader:
    def __init__(self, scope):
        self.scope, self.reads = scope, 0

    def scalar(self, value):
        if not self.scope.active:
            raise RuntimeError('scope expired')
        self.reads += 1
        return value

    call = props = items = field = skill_use = scalar


class CompiledTest(TestCase):
    def make(self, outer):
        self.disabled = outer
        def api(key, *_):
            return {'gc_is_disabled':lambda:self.disabled,
                    'gc_enable':lambda:setattr(self,'disabled',False),
                    'gc_disable':lambda:setattr(self,'disabled',True)}[key]
        self.runtime = SimpleNamespace(api=api)
        self.obs = SimpleNamespace(r=self.runtime)
        with mock.patch('compiled_r49.load_reader',return_value=MockReader):
            return CompiledCheckpoint(self.obs, outer, Path(__file__))

    def test_checkpoint(self):
        for outer in (False, True):
            reader = self.make(outer)
            def state(w,b):
                self.assertTrue(self.disabled)
                self.assertIsNot(self.obs.r,self.runtime)
                self.assertRaises(RuntimeError, reader.state, w,b)
                return self.obs.scalar(w), self.obs.r.keep(b)
            self.obs.state = state
            for i in range(2):
                self.assertEqual(reader.state(i,1),(i,1))
                self.assertFalse(hasattr(self.obs,'scalar'))
                self.assertIs(self.obs.r,self.runtime)
                self.assertEqual(self.disabled,outer)
                self.assertRaises(RuntimeError,reader.bridge.scalar,42)
            self.assertEqual(reader.report()['borrowed'],4)
            self.assertEqual(reader.report()['compiled']['reads'],2)

    def test_throw_cleanup(self):
        reader = self.make(False)
        self.obs.state = mock.Mock(side_effect=LookupError)
        self.assertRaises(LookupError,reader.state,1,2)
        self.assertFalse(self.disabled)
        self.assertIs(self.obs.r,self.runtime)
        self.assertFalse(hasattr(self.obs,'items'))
        self.assertEqual(reader.report()['checkpoints'],0)

    def test_conflict(self):
        reader = self.make(True)
        self.obs.scalar = 123
        self.assertRaises(RuntimeError,reader.state,1,2)
        self.assertEqual(self.obs.scalar,123)

    def test_wrong_binary(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'checkpoint49.dll'
            p.write_bytes(b'unrelated')
            self.assertRaises(ValueError,load_reader,p,'0'*64)
            self.assertRaises(ValueError,series_flags,'reader49',
                              SimpleNamespace(reader_r49=p,passive_r40=None))
