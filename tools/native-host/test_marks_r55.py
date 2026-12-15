"""Guard the GC scope and reject incomplete experiment metadata."""
from types import SimpleNamespace
import unittest

from native_marks_r55 import MarkWindow, SITES, check_report, operation


class MarkTests(unittest.TestCase):
    def setUp(self):
        m=self.m=MarkWindow.__new__(MarkWindow)
        m.data=[0]*4
        m.owner=4
        m.thread=lambda:4
        m.low,m.high=100,200
        m.sites=[hex(row[3]) for row in SITES]
        m.diagnostic=False
        m.batches=0
        self.gc=True
        m.disabled=lambda:not self.gc
        m.disable=lambda:setattr(self,'gc',False)
        m.enable=lambda:setattr(self,'gc',True)

    def test_exception_and_reentry(self):
        def advance(n):
            self.assertFalse(self.gc)
            self.assertEqual(self.m.data[:2],[100,200])
            with self.assertRaises(RuntimeError):
                self.m.advance(batch,1,True)
            raise LookupError(n)
        batch=SimpleNamespace(advance=advance)
        for defer in (False,True):
            self.gc=not defer
            with self.assertRaises(LookupError):
                self.m.advance(batch,600,defer)
            self.assertEqual(self.gc,not defer)
            self.assertEqual(self.m.data[:2],[0,0])
            self.assertEqual(check_report(self.m.report(defer),defer)['batches'],1)
            with self.assertRaises(ValueError):
                check_report(self.m.report(defer),defer)

    def test_unsafe_scope(self):
        for n,deferred in [(601,False),(0,False),(1,True)]:
            self.assertRaises(RuntimeError,self.m.advance,None,n,deferred)
        self.gc=False
        self.assertRaises(RuntimeError,self.m.advance,None,1,False)
        self.m.thread=lambda:5
        self.assertRaises(RuntimeError,self.m.advance,None,1,True)
        self.assertFalse(self.gc)
        self.assertEqual(self.m.batches,0)
        self.assertEqual(self.m.data[:2],[0,0])

    def test_report(self):
        self.m.batches=3
        r=self.m.report(True)
        self.assertIs(check_report(r,True),r)
        for bad in [None,{},dict(r,sites=r['sites'][:1]),dict(r,diagnostic=True),
                    dict(r,duplicates=[]),dict(r,deferred=False),dict(r,batches=0)]:
            self.assertRaises(ValueError,check_report,bad,True)

    def test_bounds(self):
        for _,_,_,site,size,tail in SITES:
            for counter in (None,0x3000):
                code=operation(site,size,tail,0x1000,0x2000,counter)
                self.assertEqual(len(code),size)
                self.assertRaises(ValueError,operation,site,32,tail,0x1000,0x2000,counter)


if __name__=='__main__':
    unittest.main()
