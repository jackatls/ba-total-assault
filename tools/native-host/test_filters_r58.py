import struct
import unittest

from native_filters_r58 import FAILED, FIELDS, START, TAIL, check_counts, dispatch


class FilterTests(unittest.TestCase):
    def test_branches(self):
        addr=0x7ffe00102000
        block=dispatch(addr)
        self.assertEqual(struct.unpack_from('<Q',block,8)[0],addr)
        self.assertEqual(block[16:22],bytes.fromhex('ffd084c00f84'))
        self.assertEqual(START+26+struct.unpack_from('<i',block,22)[0],FAILED)
        self.assertEqual(block[26],0xe9)
        self.assertEqual(START+31+struct.unpack_from('<i',block,27)[0],TAIL)
        self.assertLess(START+len(block),TAIL)

    def test_counts(self):
        rows=[dict.fromkeys(FIELDS,0) for _ in range(11)]
        for i,r in enumerate(rows):
            r.update(seen=30-i,native=2,guard=28-i,first=1,reject=1,nonnull=8)
        check_counts(rows)
        self.assertRaises(RuntimeError,check_counts,rows[:-1])
        for key,value in [('guard',0),('first',3),('mismatch',1),('reject',3),
                          ('reject',2),('nonnull',31)]:
            changed=[r.copy() for r in rows]
            changed[4][key]=value
            self.assertRaises(RuntimeError,check_counts,changed)


if __name__=='__main__':
    unittest.main()
