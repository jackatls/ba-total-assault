"""Reject corrupted state digests, mixed probes, altered mode order or missing runs."""
import copy
from pathlib import Path
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r78.py')))


class GeometryTest(unittest.TestCase):
    def test_switch(self):
        raw=(M['HERE']/'run-battle.py').read_text('utf8')
        probe=M['PROBE']
        for order in (*probe['P']['P']['ORDERS'],probe['ORDER']):
            compile(probe['P']['prepare'](raw,order),'paired-worker','exec')

    def test_evidence(self):
        e=M['read'](M['EVIDENCE'])
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,new in [
            (('eq',0,'trace'),'0'*64),
            (('eq',1,'accepted'),'0'*64),
            (('diag','shadow',1,'verification','mismatched'),1),
            (('diag','trace',0,'geometry','hit'),0),
            (('diag','clock',2,'arm'),'A'),
            (('jobs',0,'passive'),e['helpers']['switch']),
            (('jobs',1,'rows',2,'total_ms'),1),
            (('jobs',4,'rows',0,'warm'),True),
            (('pairs','current',0,'rows',0,'arm'),'B'),
            (('search',0,'fitness'),None),
            (('jobs',),e['jobs'][:-1])]:
            with self.subTest(keys=keys):
                data=copy.deepcopy(e)
                dest=data
                for key in keys[:-1]:
                    dest=dest[key]
                dest[keys[-1]]=new
                self.assertRaises(AssertionError,M['verify'],data)
