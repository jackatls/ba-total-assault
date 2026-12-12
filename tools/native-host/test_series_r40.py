import importlib.util
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('audit', HERE / 'summarize-r40.py')
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)


class TestEvidence(unittest.TestCase):
    def setUp(self):
        self.data = audit.read(HERE / 'evidence/r40-series.json')

    def test_replay(self):
        audit.validate(self.data)

    def test_empty_search(self):
        self.data['search'].clear()
        with self.assertRaises(ValueError):
            audit.validate(self.data)

    def test_wrong_helper(self):
        self.data['timing']['confirm']['jobs'][0]['rows'][0]['passive_sha256'] = 'unexpected'
        with self.assertRaises(ValueError):
            audit.validate(self.data)

    def test_seed_drift(self):
        self.data['search'][1]['score']['seed'] += 1
        with self.assertRaises(ValueError):
            audit.validate(self.data)

    def test_removed_slow_sample(self):
        self.data['timing']['factorial']['jobs'][-1]['rows'].pop()
        with self.assertRaises(ValueError):
            audit.validate(self.data)

    def test_changed_casts(self):
        self.data['timing']['base']['jobs'][0]['rows'][0]['casts_sha256'] = 'other'
        with self.assertRaises(ValueError):
            audit.validate(self.data)


if __name__ == '__main__':
    unittest.main()
