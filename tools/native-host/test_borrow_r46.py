"""Lifetime and failure tests for the ephemeral checkpoint reader."""
from types import SimpleNamespace
import unittest

from borrow_r46 import BorrowedCheckpoint


class BorrowTest(unittest.TestCase):
    def setup_reader(self, outer, action=None):
        self.state = outer
        self.events = []

        def switch(active):
            self.events.append(active)
            self.state = active

        def api(name, *_):
            return {'gc_disable': lambda: switch(True), 'gc_enable': lambda: switch(False),
                    'gc_is_disabled': lambda: self.state}[name]

        self.runtime = SimpleNamespace(api=api, keep=lambda _: self.fail('used real root'))
        self.obs = SimpleNamespace(r=self.runtime)
        reader = BorrowedCheckpoint(self.obs, outer)

        def read(w, b):
            self.assertIsNot(self.obs.r, self.runtime)
            self.assertTrue(self.state)
            if action:
                return action(reader)
            return [self.obs.r.keep(w), self.obs.r.keep(b), self.obs.r.keep(None)]

        self.obs.state = read
        return reader

    def test_bounded(self):
        for outer in [False, True]:
            reader = self.setup_reader(outer)
            self.assertEqual(reader.state(2, 3), [2, 3, None])
            self.assertEqual(self.events, [] if outer else [True, False])
            self.assertIs(self.obs.r, self.runtime)
            self.assertEqual(reader.report(), dict(borrowed=2, checkpoints=1, deferred=outer))
            self.assertRaises(RuntimeError, reader.reader.keep, 7)

    def test_failure(self):
        def fail(_):
            raise LookupError
        reader = self.setup_reader(False, fail)
        self.assertRaises(LookupError, reader.state, 2, 3)
        self.assertIs(self.obs.r, self.runtime)
        self.assertFalse(self.state)
        self.assertFalse(reader.active)

    def test_nested(self):
        reader = self.setup_reader(False, lambda r: r.state(1, 2))
        self.assertRaises(RuntimeError, reader.state, 3, 4)
        self.assertEqual(self.events, [True, False])

    def test_unexpected_gc_state(self):
        reader = self.setup_reader(True)
        self.state = False
        self.assertRaises(RuntimeError, reader.state, 1, 1)
        self.assertEqual(self.events, [])


if __name__ == '__main__':
    unittest.main()
