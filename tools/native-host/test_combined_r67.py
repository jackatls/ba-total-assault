"""Coverage, provenance, and ordering checks for the combined experiment."""
import runpy
import unittest
from pathlib import Path

from update_r40 import search_options

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r67.py'))


class CombinedTest(unittest.TestCase):
    def test_isolation(self):
        self.assertRaises(ValueError,search_options,'combined67')
        self.assertRaises(ValueError,search_options,'control60',hash_helper='x')
        self.assertRaises(ValueError,search_options,'keys66',hash_helper='x')
        self.assertRaises(ValueError,search_options,'combined67',hash_helper='x',stats='x',
                          aura='x',layout='x',iter_helper='x',keys_helper='x')

    def test_corruption(self):
        if not __debug__: self.skipTest('Requires assertions')
        for field in ('trace','score','profile','mask','cold','cost','order','random','hash','count'):
            with self.subTest(field=field):
                data=A['read'](A['EVIDENCE'])
                row=data['eq'][0]
                job=data['jobs'][0]
                if field=='trace': row['trace']=''
                if field=='score': row['final']['boss']={}
                if field=='profile': job['constants']['layout_r63']['diagnostic']=True
                if field=='mask': job['constants']['worker_mask']=512
                if field=='cold': job['rows'][0]['warm']=True
                if field=='cost': job['rows'][2]['total_ms']-=1
                if field=='order': data['jobs'][0],data['jobs'][1]=data['jobs'][1],data['jobs'][0]
                if field=='random': data['search'][0]['checks']['events']=''
                if field=='hash': data['search'][1]['hash_r47']['mismatches']=1
                if field=='count': data['jobs'].pop()
                self.assertRaises(AssertionError,A['verify'],data)


if __name__=='__main__':
    unittest.main()
