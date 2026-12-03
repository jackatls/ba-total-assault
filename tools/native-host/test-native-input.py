import copy
import unittest
from native_input import validate_native_input


def sample():
    return dict(InputPosition=dict(x=0, y=0, z=0), GuidePosition=dict(x=1.5, y=-2, z=3),
                GuideDirection=dict(x=0.125, y=0, z=-0.25), AutoTargeting=False,
                IsAutoUse=False, IsIgnoreCoolTime=False, IsEmpty=False, SelectTargets=None)


class NativeInputContract(unittest.TestCase):
    def test_negative_zero_survives_json_as_an_explicit_marker(self):
        value = sample()
        value['GuideDirection']['y'] = -0.0
        result = validate_native_input(value)
        self.assertEqual(result['GuideDirection']['y'], '-0')
        self.assertEqual(validate_native_input(result), result)

    def test_null_empty_order_and_duplicates_are_preserved(self):
        value = sample()
        self.assertIsNone(validate_native_input(value)['SelectTargets'])
        value['SelectTargets'] = []
        self.assertEqual(validate_native_input(value)['SelectTargets'], [])
        targets = [dict(EntityId=i, Name='target'+str(i), GroupTag=dict(value=1, label='Group01')) for i in (4, 3, 4)]
        value['SelectTargets'] = targets
        before = copy.deepcopy(value)
        validate_native_input(value)
        self.assertEqual(value, before)

    def test_requires_complete_raw_fields_without_guessing(self):
        for name in sample():
            value = sample()
            del value[name]
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_native_input(value)
        value = sample()
        value['target'] = {'self': True}
        with self.assertRaises(ValueError):
            validate_native_input(value)

    def test_refuses_non_finite_or_silently_rounded_coordinates(self):
        for value in (float('nan'), float('inf'), 1e50, 0.1, True, '0'):
            raw = sample()
            raw['GuideDirection']['x'] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_native_input(raw)

    def test_cooldown_bypass_and_non_boolean_flags_fail(self):
        for name, value in [('IsIgnoreCoolTime', True), ('IsAutoUse', 1), ('AutoTargeting', None)]:
            raw = sample()
            raw[name] = value
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_native_input(raw)

    def test_target_ids_require_identity_checks(self):
        raw = sample()
        for target in ({'EntityId': 5}, dict(EntityId=True, Name='x', GroupTag=dict(value=1, label='Group01'))):
            raw['SelectTargets'] = [target]
            with self.assertRaises(ValueError):
                validate_native_input(raw)


if __name__ == '__main__':
    unittest.main()
