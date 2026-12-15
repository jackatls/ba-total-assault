"""Re-run the GC lifetime tests with whole-list exchanges and new counters."""
import unittest
from unittest.mock import Mock
import test_reserve_r57
from native_pools_r59 import Pools, check_counts


class PoolTests(test_reserve_r57.ReservationTests):
    pool_type=Pools

    def test_balance(self):
        good=dict(typed=9,atomic=2,scanned=3,plain=1,taken=15,bytes=480,billed=480,
                  loads=5,restored=2,joined=1,marks=9,windows=3,flushes=5,notifications=11)
        check_counts(good,3)
        for field in good:
            changed=dict(good)
            changed[field]+=25
            self.assertRaises(ValueError,check_counts,changed,3)

    def test_close_failure(self):
        self.marks.reserve.close=lambda:False
        with self.assertRaises(RuntimeError):
            self.marks.advance(Mock(),10,False)
        self.assertFalse(self.active)
        self.assertEqual(self.marks.data[:2],[0,0])


if __name__=='__main__':
    unittest.main()
