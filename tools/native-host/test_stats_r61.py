"""Guard the archived native evidence against accidental arm or score mixups."""
import runpy
import unittest
from collections import Counter
from pathlib import Path

from native_stats_r61 import check

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r61.py'))


class StatsLookupTest(unittest.TestCase):
    def test_counts(self):
        c=dict(calls=9,cold=1,custom=1,layout=1,direct=6,hits=4,misses=2,
               links=2,sign_collisions=1,mismatches=0)
        self.assertEqual(check(c),c)
        for k,v in dict(calls=10,hits=3,misses=4,custom=0,links=0,mismatches=1).items():
            with self.subTest(field=k):
                self.assertRaises(ValueError,check,{**c,k:v})

    def test_overlap(self):
        groups=Counter({'target+allocator':2,'target':3,'other':4,'allocator':7})
        b=A['budget_report'](groups)
        self.assertEqual(b['groups']['target'],dict(inclusive=5,alone=3,allocation=2))
        self.assertEqual(b['groups']['allocator']['inclusive'],9)
        self.assertEqual((b['total'],b['named']),(16,12))

    def test_proof_rejects_damage_to_evidence(self):
        if not __debug__: self.skipTest('Requires assertions')
        for what in ('control','cold','worker','score','shadow','search','mixed_cpu'):
            with self.subTest(what=what):
                d=A['read'](A['EVIDENCE'])
                if what=='control':
                    d['eq']['cases'][0]['control_r60']['reads']+=1
                if what=='cold':
                    d['series']['reverse']['jobs'][0]['rows'][0]['warm']=True
                if what=='worker':
                    d['series']['isolate']['jobs'][1]['constants']['stats_r61']['diagnostic']=True
                if what=='score':
                    d['eq']['cases'][0]['score_inputs']['boss']={}
                if what=='shadow':
                    d['probes']['shadow'][1]['helper']['counts']['mismatches']=1
                if what=='search':
                    d['search'][0]['reports'][0]['checks']['events']=''
                if what=='mixed_cpu':
                    d['probes']['cpu'][1]['baseline']=''
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
