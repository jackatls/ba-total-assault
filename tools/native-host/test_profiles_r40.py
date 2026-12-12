from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import update_profiles as previous
from update_r40 import options, series_flags


class TestUpdateArms(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = root = Path(folder.name)
        for key in (*previous.BASE, 'skill-miss', 'coroutine-cleanup', 'entity-batch'):
            (root / ('ba-' + key + '.dll')).touch()
        self.lib = root / 'experimental.dll'
        self.lib.write_bytes(b'ba_reference_passive_scan\0ba_passive_scan\0')
        self.args = SimpleNamespace(helpers=root, passive_r40=self.lib,
                                    entity_batch=root / 'ba-entity-batch.dll')

    def test_existing_flags(self):
        for name in previous.GROUPS:
            self.assertEqual(series_flags(name, self.args),
                             previous.profile(name, self.folder, self.args.entity_batch))

    def test_factorial(self):
        for name in ('observe', 'passive', 'both'):
            expected = previous.options('host', self.folder)
            if name in ('passive', 'both'):
                expected['experimental_passive_scan'] = self.lib.resolve()
            if name in ('observe', 'both'):
                expected['experimental_fast_observation'] = True
            self.assertEqual(options(name, self.folder, passive=str(self.lib)), expected)
            flags = series_flags(name, self.args)
            self.assertEqual(flags.count('--experimental-passive-scan'), 1)
            self.assertEqual('--experimental-fast-observation' in flags, name != 'passive')

    def test_diagnostic_and_missing(self):
        with self.assertRaises(ValueError):
            options('both', self.folder)
        self.lib.write_bytes(self.lib.read_bytes() + b'ba_passive_r40_counts')
        with self.assertRaises(ValueError):
            series_flags('both', self.args)
        self.lib.write_bytes(b'')
        with self.assertRaises(ValueError):
            series_flags('passive', self.args)
        self.assertNotIn('--experimental-passive-scan', series_flags('native', self.args))


if __name__ == '__main__':
    unittest.main()
