"""Inventory contracts only; native callback behavior requires real battle tests."""
import unittest

from ground_visual import GroundVisualDirections


class Runtime:
    def object_class(self, obj):
        return 7

    def api(self, name, *args):
        if name != 'class_get_name':
            raise AssertionError('No delegates should be constructed for this inventory')
        return lambda klass: b'GroundCommandSpawnEntity'


class Observation:
    r = Runtime()

    def __init__(self, commands):
        self.commands = commands

    def call(self, obj, name):
        return {'get_Ground': 1, 'get_Stage': 2}[name]

    def field(self, obj, name):
        return {'Global': 3, 'GroundEvents': [4], 'Sections': [], 'Commands': self.commands}[name]

    def items(self, obj):
        return obj


class InventoryTest(unittest.TestCase):
    def test_empty_inventory_is_not_treated_as_not_applicable(self):
        with self.assertRaisesRegex(RuntimeError, 'inventory is empty'):
            GroundVisualDirections(Observation([]), 9, None)

    def test_nonempty_inventory_without_supported_command_is_explicit(self):
        adapter = GroundVisualDirections(Observation([5]), 9, None)
        adapter.close()
        report = adapter.report()
        self.assertFalse(report['applicable'])
        self.assertFalse(report['nativeSetterUsed'])
        self.assertFalse(report['allVisualSideEffectsVerified'])
        self.assertEqual(report['commandTypes'], {'GroundCommandSpawnEntity': 1})
        self.assertEqual(report['boundCommands'], 0)


if __name__ == '__main__':
    unittest.main()
