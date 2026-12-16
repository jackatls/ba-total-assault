"""R92 column evidence integrity and stale-window rejection."""
import copy
import unittest
import columns_r92 as M
from audit_control_series import read


class ColumnsTest(unittest.TestCase):
    def test_untouched_links_are_insufficient(self):
        results=M.verify(read(M.EVIDENCE))
        self.assertEqual(set(M.ORDER),set(M.STAGES)|{'decision_first'})
        for row in results[1:]:
            phases=row['phases']
            self.assertTrue(any(r['scalar_only']>0 for r in phases.values()))
            self.assertEqual(len(phases),len(M.STAGES)+1)

    def test_corruption(self):
        data=read(M.EVIDENCE)
        for index in (2,3,4,5,6,7,8,9):
            d=copy.deepcopy(data)
            d['runs'][2]['frame']['columns'][index]=10**9
            with self.assertRaises(AssertionError): M.verify(d)
        d=copy.deepcopy(data)
        d['runs'][0]['frame']['columns'].pop()
        with self.assertRaises(AssertionError): M.verify(d)
        d=copy.deepcopy(data)
        d['runs'][1]['frame']['counts']['actors']+=1
        with self.assertRaises(AssertionError): M.verify(d)


if __name__=='__main__': unittest.main()
