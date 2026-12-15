"""Check type normalization and update boundaries of the allocation census."""
from pathlib import Path
import runpy
import unittest


M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r56.py')))
event=M['EVENT'].pack


class CensusTests(unittest.TestCase):
    def analyze(self,a,b,flip=False):
        rows=[dict(tag='a',label='System.Byte[]',count=5,bytes=128),
              dict(tag='b',label='System.Predicate<T>',count=1,bytes=128)]
        entries=[(1,a,24),(1,b,128),(1,a,24),(1,a,24),(1,a,32),(2,a,24)]
        if flip: entries[0],entries[1]=entries[1],entries[0]
        raw=b''.join(event(*e) for e in entries)
        return M['analyze'](raw,dict(frames=2,slots={str(a):'a',str(b):'b'}),rows)

    def test_slot_independence(self):
        a=self.analyze(9,2)
        self.assertEqual(a,self.analyze(0,8191))
        self.assertNotEqual(a['sequence'],self.analyze(9,2,True)['sequence'])
        group=a['groups']['byte_array']
        self.assertEqual(group['repeat_type'],3)
        self.assertEqual(group['repeat_exact'],2)
        self.assertEqual(group['adjacent_exact'],1)
        self.assertEqual(a['events']['median'],3)
        self.assertEqual(a['events']['peak_update'],1)

    def test_reject_invalid_series(self):
        row=dict(tag='a',label='System.Byte[]',count=1,bytes=16)
        meta=dict(frames=1,slots={'0':'a'})
        for data in (event(0,0,16),event(2,0,16),event(1,0,17),event(1,0,16)*2):
            with self.assertRaises(AssertionError):
                M['analyze'](data,meta,[row])
        with self.assertRaises(AssertionError):
            M['analyze'](event(1,0,16),dict(frames=2,slots={'0':'a'}),[row])


if __name__=='__main__':
    unittest.main()
