"""Offline observer tests. Fake boxes exercise type safety, never used for timing."""
import ctypes as C
import unittest
from unittest.mock import patch
from enum_r43 import observer, reader


class Runtime:
    def api(self, name, *signature):
        return lambda x: 2

    def value_size(self, klass, align):
        return 8

    def unbox(self, obj):
        return C.addressof(obj)


class Base:
    def __init__(self):
        self.fields = {(1, 'value__'): 3}
        self.scalar_types = {2: ('UInt64', False)}
        self.r = Runtime()
        self.label = 'A'

    def enum_scalar(self, obj, klass):
        return dict(value=str(obj.value), label=self.label)

    def metadata_report(self):
        return {}


class EnumTest(unittest.TestCase):
    def test_live(self):
        obs = observer(Base, False)()
        v = C.c_uint64(2**63+2)
        first = obs.enum_scalar(v, 1)
        first['label'] = 'modified'
        self.assertEqual(obs.enum_scalar(v, 1), dict(value=str(v.value), label='A'))
        obs.label = 'B'
        v.value = 2
        self.assertEqual(obs.enum_scalar(v, 1), dict(value='2', label='B'))
        obs.label = 'C'
        self.assertEqual(obs.enum_scalar(v, 3), dict(value='2', label='C'))
        self.assertEqual(obs.enum_counts['hits'], 1)
        self.assertEqual(obs.enum_counts['fallback'], 1)

    def test_shadow(self):
        obs = observer(Base, True)()
        v = C.c_uint64(3)
        obs.enum_scalar(v, 1)
        obs.enum_scalar(v, 1)
        self.assertEqual(obs.metadata_report()['enums']['checked'], 1)
        obs.label = 'changed'
        with self.assertRaises(ValueError):
            obs.enum_scalar(v, 1)

    def test_width_and_type(self):
        obs = Base()
        for typ in [('Int32', False), ('Double', False), ('UInt64', True)]:
            self.assertIsNone(reader(obs.r, 1, obs.fields, {2: typ}))

    def test_unknown(self):
        obs = observer(Base, False)()
        with patch('enum_r43.reader', return_value=lambda obj: 'wrong'):
            self.assertEqual(obs.enum_scalar(C.c_uint64(4), 1)['value'], '4')
            self.assertEqual(obs.enum_scalar(C.c_uint64(5), 1)['value'], '5')
        self.assertEqual(obs.enum_counts['fallback'], 2)


if __name__ == '__main__':
    unittest.main()
