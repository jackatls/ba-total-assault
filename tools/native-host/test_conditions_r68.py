"""Small negative tests for the experimental profile and its evidence."""
from pathlib import Path
import runpy
import tempfile
import unittest

from update_r40 import conditions_library, search_options
from native_conditions_r68 import FIELDS, check

A=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r68.py')))


class ConditionsTest(unittest.TestCase):
    def test_counts(self):
        c=dict.fromkeys(FIELDS,0)
        c.update(calls=6,simple=2,logical=3,other=1,skipped=2,callbacks=6,actual=6,checked=5)
        self.assertEqual(c,check(c))
        for key,x in [('actual',5),('callbacks',5),('other',-1),('skipped',1),
                      ('checked',4),('positive',6),('mismatches',1),('logical',3.0)]:
            self.assertRaises(ValueError,check,{**c,key:x})

    def test_profile(self):
        self.assertRaises(ValueError,search_options,'conditions68')
        self.assertRaises(ValueError,search_options,'combined67',condition_helper='x')
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'guard.dll'
            for item in (b'',b'ba_bind_condition68 ba_condition68 ba_condition_tap68',
                         b'ba_bind_condition68 ba_condition68 ba_condition_counts68'):
                p.write_bytes(item)
                self.assertRaises(ValueError,conditions_library,p)

    def test_sequence(self):
        old=[(1,*A['LAYERS'][0]),(2,'Other',16)]
        self.assertRaises(AssertionError,A['deleted'],old,[(3,'Other',16)])
        self.assertRaises(AssertionError,A['deleted'],old,[])
        data=A['deleted'](old,old[1:])
        self.assertRaises(AssertionError,A['difference'],data,{},dict(),dict(checked=2,callbacks=2,simple=2))

    def test_archive_recomputes(self):
        if not __debug__: self.skipTest('Assertions required')
        data=A['read'](A['EVIDENCE'])
        self.assertEqual(A['verify'](data),data['computed'])

    def test_saved_evidence(self):
        if not __debug__: self.skipTest('Assertions required')
        for field in ('counts','trace','omitted','extra','assignment','pool','cold','order','events','hash','cost','clock'):
            with self.subTest(field=field):
                d=A['read'](A['EVIDENCE'])
                p=d['probes']
                job=d['jobs'][0]
                if field=='counts': p['runs']['shadow'][1]['condition']['counts']['actual']-=1
                if field=='trace': d['eq'][0]['trace']=''
                if field=='omitted': p['elided'][0]['sha256']=''
                if field=='extra': p['extra']['609']['token'][0]=''
                if field=='assignment': job['condition']=None
                if field=='pool': job['constants']['pools_r59']['diagnostic']=True
                if field=='cold': job['rows'][0]['warm']=True
                if field=='order': d['jobs'].reverse()
                if field=='events': d['search'][0]['checks']['events']=''
                if field=='hash': d['search'][0]['condition']['sha256']=''
                if field=='cost': job['rows'][2]['total_ms']-=1
                if field=='clock': p['runs']['candidate/ticks/conditions68'][1]['phases']['update'][0]-=1
                self.assertRaises((ValueError,AssertionError),A['verify'],d)


if __name__=='__main__':
    unittest.main()
