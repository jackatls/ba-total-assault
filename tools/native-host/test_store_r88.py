"""Checks for the R88 scope, continuity, controls and witnessed coverage."""
import copy
import runpy
from types import SimpleNamespace
import unittest

from audit_control_series import HERE, read
from native_marks_r55 import MarkWindow
from replay_timer_routes_r87 import validate,EVIDENCE

AUDIT=runpy.run_path(str(HERE/'summarize-r88.py'))
DATA=HERE/'evidence/r88-store.json'


class StoreTest(unittest.TestCase):
    def test_release_before_gc_and_after_exception(self):
        for deferred in (False,True):
            for throws in (False,True):
                calls=[]
                marks=MarkWindow.__new__(MarkWindow)
                marks.owner=1
                marks.thread=lambda:1
                marks.data=[0,0]
                marks.batches=0
                marks.low,marks.high=10,500
                marks.disable=lambda:calls.append('disable')
                marks.disabled=lambda:deferred or 'disable' in calls
                marks.enable=lambda:calls.append('enable')
                def end():
                    self.assertEqual(marks.data,[0,0])
                    calls.append('release')
                marks.store88=SimpleNamespace(end=end)

                def run(n):
                    self.assertEqual(marks.data,[10,500])
                    calls.append('run')
                    if throws: raise ArithmeticError()
                    return n
                batch=SimpleNamespace(advance=run)
                if throws: self.assertRaises(ArithmeticError,marks.advance,batch,17,deferred)
                else: self.assertEqual(marks.advance(batch,17,deferred),17)
                self.assertEqual(calls,['run','release'] if deferred else ['disable','run','release','enable'])

    def test_replays(self):
        data=read(DATA)
        lib=data['lib']['fast']
        rows=read(HERE/'evidence/r88-routes.json')
        cases=read(EVIDENCE)
        validate(rows,cases,lib,field='store',arm='store')
        self.assertRaises(ValueError,validate,rows[:-1],cases,lib,field='store',arm='store')
        for key in ('arm','inputs','accepted','store','frames','completed','trace'):
            with self.subTest(key=key):
                changed=copy.deepcopy(rows)
                changed[0][key]=None
                self.assertRaises(AssertionError,validate,changed,cases,lib,field='store',arm='store')

    def test_archive(self):
        data=read(DATA)
        self.assertEqual(AUDIT['verify'](data),data['computed'])
        cases=[
            (('lib','fast'),data['lib']['trace']),
            (('pilot','trace',0,'store','phases',6,'order'),0),
            (('pilot','shadow',2,'store','phases',9,'character'),0),
            (('pilot','trace',0,'store','phases',1,'different'),1),
            (('history','runs',0,'history','passive','rebound'),-1),
            (('profiles','base',1,'paths'),'0'*64),
            (('jobs',0,'stores',1,'mode'),1),
            (('jobs',0,'rows',1,'total_ms'),0),
            (('pairs','kernel',0,'store',0,'mode'),0),
            (('pairs','layout',1,'store',0,'mode'),2),
            (('pairs','pair',0,'rows',1,'arm'),'B'),
            (('eq',0,'trace'),'0'*64),
            (('eq',0,'final','damage'),-1),
            (('search',1,'checks','events'),'0'*64),
            (('search',0,'store','sha256'),'0'*64)]
        for keys,value in cases:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(data)
                dest=variant
                for k in keys[:-1]: dest=dest[k]
                dest[keys[-1]]=value
                self.assertRaises((ValueError,AssertionError),AUDIT['verify'],variant)
