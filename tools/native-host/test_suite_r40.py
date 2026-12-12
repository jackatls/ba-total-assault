"""Pure command and audit tests. No game runtime, worker or DLL is loaded."""
import contextlib
import io
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
with patch.object(sys, 'path', [str(HERE), *sys.path]):
    suite = runpy.run_path(str(HERE / 'run-suite-r40.py'))


def parse(*argv):
    return suite['parse'](['--output', 'unused', '--cpu', '6', *argv])


class SuiteTest(unittest.TestCase):
    def test_switches_are_isolated(self):
        args = parse('--experimental-fast-observation', '--experimental-passive-scan', 'custom.dll')
        with patch.object(Path, 'is_file', return_value=True):
            groups = suite['profiles'](args)
        self.assertEqual(groups['native'], {})
        self.assertTrue(groups['custom']['experimental_fast_observation'])
        self.assertEqual(groups['custom']['experimental_passive_scan'], Path('custom.dll').resolve())
        self.assertNotIn('experimental_fast_observation', groups['host'])
        self.assertEqual(groups['host']['experimental_passive_scan'].name, 'ba-passive-scan.dll')
        self.assertEqual({k for k in groups['custom'] if groups['custom'][k] != groups['host'].get(k)},
                         {'experimental_fast_observation', 'experimental_passive_scan'})

    def test_custom_base_matches_host(self):
        with patch.object(Path, 'is_file', return_value=True):
            groups = suite['profiles'](parse('--experimental-fast-observation'))
        self.assertTrue(groups['custom'].pop('experimental_fast_observation'))
        self.assertEqual(groups['custom'], groups['host'])

    def test_rejects_ambiguous_or_incomplete_options(self):
        for flags in [('--candidate', 'host', '--experimental-fast-observation'),
                      ('--candidate', 'custom'), ('--seeds', '371', '371'),
                      ('--experimental-fast-observation', '--experimental-support-effect-snapshot')]:
            with self.subTest(flags=flags), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse(*flags)

    def test_coverage_and_commands_without_launch(self):
        args = parse('--experimental-fast-observation', '--experimental-effect-compaction', 'custom.dll',
                     '--experimental-support-effect-snapshot')
        build = suite['build']
        def axis(path):
            stage, _, count, _, _ = next(v for v in suite['SCENARIOS'].values() if path.name == Path(v[-1]).name)
            return dict(stageId=stage, steps=[dict(nativeInput={})] * count)
        with patch.object(Path, 'is_file', return_value=True), patch.object(Path, 'glob', return_value=[Path('data')]), \
                patch.object(Path, 'rglob', return_value=[Path('global-metadata.dat')]), \
                patch.dict(build.__globals__, read=axis, digest=lambda _: 'digest'):
            matrix = build(args)
        self.assertEqual([(x['seed'], x['frames'], x['stride']) for x in matrix['cases']],
                         [(371, 7200, 1), (609, 6245, 30), (932, 7200, 30), (314159, 3588, 30)])
        for case in matrix['cases']:
            for group, command in case['commands'].items():
                self.assertEqual('--experimental-support-effect-snapshot' in command, group == 'custom')
                self.assertEqual('--experimental-fast-observation' in command, group == 'custom')
                self.assertEqual('--defer-native-gc' in command, case['stride'] > 1)
                self.assertEqual(any(flag.startswith('--experimental-') for flag in command), group != 'native')
                self.assertTrue(set(suite['BENCH']['RICH']) <= set(command))
            for verify in case['comparisons'].values():
                self.assertEqual('--require-full' in verify, case['stride'] == 1)
                self.assertIn('--require-indexed', verify)


if __name__ == '__main__':
    unittest.main()
