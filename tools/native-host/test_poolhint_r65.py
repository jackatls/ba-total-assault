"""Counterfactual checks for the allocator prefetch evidence."""
from pathlib import Path
import runpy
import unittest

A=runpy.run_path(str(Path(__file__).with_name('summarize-r65.py')))


class PrefetchTest(unittest.TestCase):
    def test_refuse_corrupted_evidence(self):
        if not __debug__: self.skipTest('Assertions required')
        for trial in ('helper','timing','allocation','rating','opening','search','arms','cpu','cold'):
            with self.subTest(trial=trial):
                d=A['read'](A['EVIDENCE'])
                if trial=='helper': d['eq']['cases'][0]['pools_r59']['sha256']=''
                if trial=='timing': d['series'][3]['warm_ms']['control60']['median']+=1
                if trial=='allocation': d['census'][2]['events']['sequence']=''
                if trial=='rating': d['eq']['cases'][1]['score_inputs']['boss']={}
                if trial=='opening': d['opening'][0][1]['hand'][0]=None
                if trial=='search': d['search'][0]['reports'][2]['checks']['events']=''
                if trial=='arms': d['series'][1],d['series'][2]=d['series'][2],d['series'][1]
                if trial=='cpu': d['series'][0]['cpu_index']=8
                if trial=='cold': d['series'][0]['jobs'][0]['rows'][0]['warm']=True
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
