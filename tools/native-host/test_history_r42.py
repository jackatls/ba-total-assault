import ctypes as C
import struct
import unittest

from history_r42 import make_plan, observer


class Runtime:
    def __init__(self):
        self.cache_api = True
        self.spec = {1: ('Int64', 32, 8), 2: ('Double', 16, 8), 3: ('Int32', 24, 4)}
        self.static = False
        self.byref = False

    def api(self, name, *args):
        return {'field_get_type': lambda i: i, 'class_from_type': lambda i: i,
                'field_get_flags': lambda i: 0x10 if self.static else 0,
                'field_get_offset': lambda i: self.spec[i][1],
                'class_get_name': lambda i: self.spec[i][0].encode('ascii'),
                'class_get_namespace': lambda i: b'System',
                'type_is_byref': lambda i: self.byref, 'class_instance_size': lambda cls: 40}[name]

    def is_value(self, t):
        return True

    def value_size(self, t, align):
        return self.spec[t][2]

    def object_class(self, ptr):
        return 5


class Original:
    def __init__(self):
        self.r = Runtime()
        self.skill_plans = {5: [('level', 3)]}
        self.change = False

    def skill_use(self, item):
        return {'level': C.c_int32.from_address(item+24).value + int(self.change)}

    def metadata_report(self):
        return {}


class History(unittest.TestCase):
    def test_order_gaps_and_mutations(self):
        data = C.create_string_buffer(40)
        struct.pack_into('<di4xq', data, 16, 3.25, 5, -2177483649)
        fn = make_plan(Runtime(), 5, [('frame', 1), ('cost', 2), ('level', 3)])
        result = fn(C.addressof(data))
        self.assertEqual(list(result.items()), [('frame', '-2177483649'), ('cost', 3.25), ('level', 5)])
        struct.pack_into('<d', data, 16, 0.375)
        self.assertEqual(fn(C.addressof(data))['cost'], .375)

    def test_invalid_layout(self):
        for spec in [('Double', 12, 8), ('Double', 33, 8), ('Int16', 20, 4), ('Other', 20, 8)]:
            r = Runtime()
            r.spec[2] = spec
            self.assertIsNone(make_plan(r, 5, [('key', 2)]))
        self.assertIsNone(make_plan(Runtime(), 5, [('a', 1), ('b', 1)]))
        for key in ('static', 'byref'):
            r = Runtime()
            setattr(r, key, True)
            self.assertIsNone(make_plan(r, 5, [('x', 1)]))

    def test_shadow_and_fallback(self):
        data = C.create_string_buffer(40)
        p = C.addressof(data)
        o = observer(Original)()
        o.history_shadow = True
        self.assertEqual(o.skill_use(p), {'level': 0})
        struct.pack_into('<i', data, 24, 42)
        self.assertEqual(o.skill_use(p), {'level': 42})
        self.assertEqual(o.metadata_report()['history']['checked'], 1)
        o.change = True
        with self.assertRaises(ValueError):
            o.skill_use(p)
        o = observer(Original)()
        o.r.static = True
        o.skill_use(p)
        self.assertEqual(o.skill_use(p), {'level': 42})
        self.assertEqual(o.history['fallback'], 1)


if __name__ == '__main__':
    unittest.main()
