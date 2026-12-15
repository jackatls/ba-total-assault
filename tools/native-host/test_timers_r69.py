"""Negative and full-archive checks for R69 standalone coroutine timers."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

import native_timers_r69 as T

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r69.py')))


class TimersTest(unittest.TestCase):
    def test_refuse_layout_before_install(self):
        # A different code sequence must be rejected before accessing exports.
        with patch.object(T.C,'string_at',side_effect=lambda a,n:bytes(n)):
            self.assertRaises(RuntimeError,T.verify_bind,object(),0)

    def test_counts(self):
        good=dict(attempts=9,first=3,second=2,advanced=5,terminal=1,fallback=3,different=0)
        self.assertEqual(good,T.check(good))
        for field,value in [('different',1),('first',1),('advanced',0),('terminal',0),
                            ('attempts',-1),('fallback',3.0),('unexpected',0)]:
            self.assertRaises(ValueError,T.check,{**good,field:value})

    def test_archive(self):
        if not __debug__: self.skipTest('Assertions required')
        data=S['read'](S['EVIDENCE'])
        self.assertEqual(S['verify'](data),data['computed'])

    def test_invalid_records(self):
        if not __debug__: self.skipTest('Assertions required')
        for field in ('counter','mode','boundaries','method','current','replay','helper','search',
                      'ref','order','mask','cold','score','token'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                trial=d['runs'][1]['trace']
                info=trial['steps_r54']['timers']
                if field=='counter': info['counts']['second']-=1
                if field=='mode': info['shadow']=True
                if field=='boundaries': trial['trace']['digest']=''
                if field=='method': trial['trace']['moves']['0x995ad60'][1]-=1
                if field=='current': trial['trace']['steps']['late']['wrong']=1
                if field=='replay': d['eq'][0]['steps_r54']['sha256']=''
                if field=='helper': d['helpers']['fast']=d['helpers']['trace']
                if field=='search': d['search'][0]['checks']['events']=''
                if field=='ref': d['jobs'][1]['constants']['steps_r54']=d['jobs'][0]['constants']['steps_r54']
                if field=='order': d['jobs'].reverse()
                if field=='mask': d['jobs'][0]['constants']['worker_mask']=1
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='score': d['search'][0]['fitness']=-999999
                if field=='token': trial['token'][0]=''
                self.assertRaises((AssertionError,ValueError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
