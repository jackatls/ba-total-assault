"""Check overlap, recursion, missing frames and counter conservation."""
from pathlib import Path
import runpy
from unittest import TestCase

module = runpy.run_path(str(Path(__file__).with_name('summarize-r50.py')))
count = module['count']
paths = module['PATHS']
phases = module['PHASES']


class TestCounts(TestCase):
    def test_overlap_and_repeated_frames(self):
        row = ['entry', 'entry', paths['find_targets'], paths['find_targets'],
               paths['aura'], phases['entity'][0], paths['battle']]
        c = count([('GameAssembly.dll','0x46e0c0',row,3)],{'entry'})
        self.assertEqual(c['samples'],3)
        for key in ('dirty_in_parent','dirty_bucket','path.aura','within.aura','phase.entity',
                    'allocation.entity','allocation_parent','aura_and_find','path.find_targets'):
            self.assertEqual(c[key],3)

    def test_outermost_and_unknown(self):
        row = [phases['entity'][0],phases['effects'][0],paths['battle']]
        c = count([('helper.dll','0x46e0c0',row,1),('','',[],3)],set())
        self.assertEqual(c['samples'],4)
        self.assertEqual(c['phase.unassigned'],3)
        self.assertEqual(c['phase.effects'],1)
        self.assertEqual(c['phase.entity'],0)
        self.assertEqual(c['dirty_bucket'],0)
        self.assertEqual(c['empty'],3)

    def test_invalid_stack(self):
        with self.assertRaises(AssertionError):
            count([('','',[paths['battle'],'extra'],1)],set())
        with self.assertRaises(AssertionError):
            count([('','',['a']*57,1)],set())
