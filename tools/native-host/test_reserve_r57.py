"""Check that reservation windows cannot escape into GC or mixed modes."""
from types import SimpleNamespace
import unittest

from native_marks_r55 import MarkWindow
from native_reserve_r57 import Reservation, check_counts


class ReservationTests(unittest.TestCase):
    pool_type=Reservation

    def setUp(self):
        m=self.marks=MarkWindow.__new__(MarkWindow)
        self.events=[]
        m.thread=lambda:1
        m.owner=1
        m.low,m.high=8,16
        m.data=[0]*4
        m.batches=0
        self.active=False
        m.disabled=lambda:self.active
        def set_state(x):
            self.assertEqual(m.data[:2],[0,0])
            self.events.append('defer' if x else 'enable')
            self.active=x
        m.disable=lambda:set_state(True)
        m.enable=lambda:set_state(False)
        r=m.reserve=self.pool_type.__new__(self.pool_type)
        def action(name):
            self.assertTrue(m.disabled())
            self.assertEqual(m.data[:2],[8,16])
            self.events.append(name)
            return True
        r.windows=0
        r.sha='example'
        r.trace=None
        r.open=lambda:action('open')
        r.close=lambda:action('close')

    def test_throw_closes_first(self):
        def error(count):
            self.events.append('advance')
            raise LookupError(count)
        batch=SimpleNamespace(advance=error)
        with self.assertRaises(LookupError):
            self.marks.advance(batch,12,False)
        self.assertEqual(self.events,['defer','open','advance','close','enable'])
        self.assertFalse(self.active)
        self.assertEqual(self.marks.reserve.report(),dict(windows=1,diagnostic=False,sha256='example'))
        self.assertEqual(self.marks.reserve.report()['windows'],0)

    def test_external_defer_and_failure(self):
        batch=SimpleNamespace(advance=lambda count:count)
        self.assertRaises(RuntimeError,self.marks.advance,batch,14,True)
        self.assertEqual(self.events,[])
        self.active=True
        self.assertEqual(self.marks.advance(batch,14,True),14)
        self.assertEqual(self.events,['open','close'])
        self.marks.reserve.open=lambda:False
        with self.assertRaises(RuntimeError):
            self.marks.advance(batch,1,True)
        self.assertEqual(self.marks.data[:2],[0,0])
        self.assertTrue(self.active)
        self.assertEqual(self.marks.reserve.report()['windows'],1)

    def test_balance(self):
        good=dict(requests=13,typed=9,atomic=2,excluded=1,empty=1,refills=3,reserved=29,
                  returned=18,byte_reserve=29*32,byte_return=18*32,byte_used=11*32,
                  marks=9,notifications=0,windows=3)
        check_counts(good,3)
        for field in ('typed','atomic','requests','excluded','empty','reserved','returned',
                      'byte_reserve','byte_return','byte_used','marks','windows'):
            changed=dict(good)
            changed[field]+=1
            self.assertRaises(ValueError,check_counts,changed,3)


if __name__=='__main__':
    unittest.main()
