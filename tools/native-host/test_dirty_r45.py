"""Tests of the bounded GC window. No model of a battle and no game inputs."""
from types import SimpleNamespace
import unittest

from native_dirty_r45 import DirtyWindow


class WindowGuard(unittest.TestCase):
    def setUp(self):
        self.window = DirtyWindow.__new__(DirtyWindow)
        self.events = []
        self.window.disabled = lambda: False
        self.window.disable = lambda: self.events.append('disable')
        self.window.enable = lambda: self.events.append('enable')
        self.window.lib = SimpleNamespace(
            ba_dirty_enter=lambda: self.events.append('enter') or 1,
            ba_dirty_leave=lambda: self.events.append('leave'))
        self.batch = SimpleNamespace(advance=lambda count: self.events.append(count) or count)

    def test_outer_deferral(self):
        self.assertEqual(self.window.advance(self.batch, 371, True), 371)
        self.assertEqual(self.events, ['enter', 371, 'leave'])

    def test_no_nested_disable(self):
        self.window.disabled = lambda: True
        with self.assertRaises(RuntimeError):
            self.window.advance(self.batch, 10, False)
        self.assertEqual(self.events, [])

    def test_guard_fail(self):
        self.window.lib.ba_dirty_enter = lambda: 0
        with self.assertRaises(RuntimeError):
            self.window.advance(self.batch, 1, False)
        self.assertEqual(self.events, ['disable', 'enable'])

    def test_exception_restores_collector(self):
        def fail(count):
            raise ValueError('failed batch')
        self.batch.advance = fail
        with self.assertRaises(ValueError):
            self.window.advance(self.batch, 1, False)
        self.assertEqual(self.events, ['disable', 'enter', 'leave', 'enable'])

    def test_batch_bound(self):
        with self.assertRaises(RuntimeError):
            self.window.advance(self.batch, 601, False)
        self.assertEqual(self.events, [])


if __name__ == '__main__':
    unittest.main()
