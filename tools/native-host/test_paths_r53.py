"""Accounting invariants, independent of availability of a native runtime."""
import runpy
from pathlib import Path
import unittest

M = runpy.run_path(str(Path(__file__).with_name('summarize-r53.py')))
classify, totals = M['classify'], M['totals']


class TestPaths(unittest.TestCase):
    def test_nested_target_costs_are_counted_once(self):
        stack = ['alloc', M['PATHS']['find_targets'], M['PATHS']['find_targets'],
                 M['PATHS']['aura'], M['PHASES']['entity'][0]]
        key = classify(stack, {'alloc'}, 'GameAssembly.dll', '0x46e0c0')
        phases, counters = totals({key: 3})
        self.assertEqual(phases, {'entity':3})
        for name in ('samples','target','entity_target','aura_and_find','target_memory',
                     'allocation_parent','dirty_bucket','memory','compound'):
            self.assertEqual(counters[name],3,name)
        self.assertEqual(counters['outside'],0)

    def test_start_is_distinct_from_update(self):
        start = next(iter(M['EXTRA']['start']))
        spawn = next(iter(M['EXTRA']['spawn']))
        co = M['PHASES']['coroutine'][0]
        rows = {classify([start,spawn],set()):2, classify([start,co],set()):1,
                classify([co],set()):5, classify([],set()):3}
        phases, counts = totals(rows)
        self.assertEqual(phases, {'unassigned':5,'coroutine':6})
        self.assertEqual(counts['all_coroutine'],8)
        self.assertEqual(counts['spawn_and_start'],2)
        self.assertEqual(counts['outside_extra.start'],2)
        self.assertEqual(counts['outside'],5)

    def test_incomplete_trace_does_not_disappear(self):
        sample = classify([],set(),'templates52.dll','0x46e0c0')
        phases,counters = totals({sample:7})
        self.assertEqual(phases,{'unassigned':7})
        self.assertEqual(counters['template_frames_or_module'],7)
        self.assertEqual(counters['dirty_bucket'],0)
        self.assertEqual(counters['outside'],7)

    def test_corrupt_evidence_fails(self):
        for key,count in [('entity/0',0),('invalid/0',1),('entity/80000000',1)]:
            with self.assertRaises(AssertionError):
                totals({key:count})
