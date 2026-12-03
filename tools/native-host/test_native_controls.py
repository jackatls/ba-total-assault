"""Replay scheduling/validation contracts; native equivalence is tested separately."""
import copy
import ctypes as C
from pathlib import Path
import tempfile
import unittest

from native_controls import NativeControls


class Observation:
    def __init__(self):
        self.value = False
        self.calls = []

    def call(self, obj, name, args=None):
        if name in ('get_PlayerGroup', 'get_PlayerSkillCardManager'):
            return 1
        if name == 'get_IsBulletTime':
            return self.value
        self.value = C.c_bool.from_address(args[0]).value
        self.calls.append((name, self.value))

    def scalar(self, value):
        return value


class ControlsTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'controls.jsonl'
        self.obs = Observation()
        self.plan = {'steps': [{'atFrame': 20, 'sequence': 1, 'nativeInput': {}}], 'controls': [
            {'atFrame': 10, 'sequence': 0, 'method': 'SetBulletTime', 'value': True, 'before': False, 'after': True},
            {'atFrame': 20, 'sequence': 2, 'method': 'SetBulletTime', 'value': False, 'before': True, 'after': False}]}

    def test_control_after_input_waits_for_input_sequence(self):
        replay = NativeControls(self.obs, 1, self.plan, self.path)
        replay.apply(9)
        self.assertFalse(self.obs.value)
        replay.apply(10)
        replay.apply(20, before_sequence=1)
        self.assertTrue(self.obs.value)  # Native ReceiveInput sees selection active.
        replay.apply(20)
        self.assertFalse(self.obs.value)
        replay.finish()
        self.assertEqual(len(replay.applied), 2)

    def test_missed_frame_rejected(self):
        replay = NativeControls(self.obs, 1, self.plan, self.path)
        with self.assertRaisesRegex(RuntimeError, 'frame missed'):
            replay.apply(11)
        self.assertEqual(self.obs.calls, [])

    def test_precondition_failure_does_not_mutate(self):
        replay = NativeControls(self.obs, 1, self.plan, self.path)
        self.obs.value = True
        with self.assertRaisesRegex(RuntimeError, 'precondition'):
            replay.apply(10)
        self.assertEqual(self.obs.calls, [])

    def test_unapplied_controls_fail(self):
        with self.assertRaisesRegex(RuntimeError, 'unapplied'):
            NativeControls(self.obs, 1, self.plan, self.path).finish()

    def test_invalid_schedules(self):
        variants = []
        for field, value in [('method', 'SetAutoUse'), ('value', 1), ('atFrame', -1), ('sequence', 1), ('after', False)]:
            plan = copy.deepcopy(self.plan)
            plan['controls'][0][field] = value
            variants.append(plan)
        plan = copy.deepcopy(self.plan)
        plan['controls'][1]['atFrame'] = 19
        variants.append(plan)
        plan = copy.deepcopy(self.plan)
        del plan['steps'][0]['sequence']
        variants.append(plan)
        for plan in variants:
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                NativeControls(self.obs, 1, plan, self.path)


if __name__ == '__main__':
    unittest.main()
