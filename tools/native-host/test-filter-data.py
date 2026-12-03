"""Filtering guards and retained-graph integrity; these are not battle simulations."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('filter_data', Path(__file__).with_name('filter-data.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'source'
        self.source.mkdir()
        self.output = self.root / 'output'
        self.rules = self.root / 'rules.json'
        self.rules.write_text(json.dumps({'format': 'ba-native-cache-filter-v1', 'rules': [
            {'file': 'cache.json', 'drop_key_prefixes': ['Unused'], 'expected_removed_rows': 1}]}))
        self.rows = [dict(selection={'key': {'root': {'kind': 'string', 'value': name}, 'nodes': []}},
                          root={'$ref': 7}, nodes=[{'id': 7, 'data': 'unchanged', 'alias': {'$ref': 7}}])
                     for name in ('Keep', 'Unused')]
        self.table = self.source / 'cache.json'
        self.table.write_text(json.dumps({'format': 'ba-managed-data-field-v1', 'rows': self.rows}))
        (self.source / 'unchanged.json').write_bytes(b'{"format":"ba-managed-data-row-v1", "root":null}\n')

    def build(self):
        return module.build(self.source, self.rules, self.output)

    def test_retained_graph_and_unrelated_bytes_are_unchanged(self):
        original = self.table.read_bytes()
        result = self.build()
        self.assertEqual(json.loads((self.output / 'cache.json').read_bytes())['rows'], self.rows[:1])
        self.assertEqual((self.source / 'unchanged.json').read_bytes(), (self.output / 'unchanged.json').read_bytes())
        self.assertEqual(original, self.table.read_bytes())
        self.assertEqual(result['removed_rows'], 1)
        self.assertFalse(result['equivalence_verified'])
        self.assertFalse(result['minimality_verified'])

    def test_stale_count_is_rejected_before_output(self):
        rules = json.loads(self.rules.read_bytes())
        rules['rules'][0]['expected_removed_rows'] = 2
        self.rules.write_text(json.dumps(rules))
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.output.exists())

    def test_output_cannot_overwrite_source_or_existing_directory(self):
        for output in (self.source, self.source / 'nested', self.root):
            with self.assertRaises(ValueError):
                module.build(self.source, self.rules, output)
        self.assertFalse((self.source / 'nested').exists())

    def test_arbitrary_object_is_not_treated_as_tuple(self):
        row = {'selection': {'key': {'root': {'$ref': 2}, 'nodes': [
            {'id': 2, 'type': 'Unexpected', 'valueType': True,
             'fields': [{'name': 'Item1', 'value': {'kind': 'string', 'value': 'Unused'}}]}]}}}
        with self.assertRaises(ValueError):
            module.string_key(row)

    def test_tuple_key_uses_node_id_and_preserves_other_components(self):
        key = {'root': {'$ref': 7}, 'nodes': [{'id': 7, 'type': 'System.ValueTuple`2[[System.String],[System.Int32]]',
               'valueType': True, 'fields': [{'name': 'Item1', 'value': {'kind': 'string', 'value': 'Keep'}},
                                           {'name': 'Item2', 'value': {'kind': 'value', 'hex': '05000000'}}]}]}
        original = json.dumps(key)
        self.assertEqual(module.string_key({'selection': {'key': key}}), 'Keep')
        self.assertEqual(json.dumps(key), original)


if __name__ == '__main__':
    unittest.main()
