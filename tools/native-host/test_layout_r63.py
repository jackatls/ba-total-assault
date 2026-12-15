"""Verify layout-only diagnostics cannot silently change release evidence."""
import runpy
import tempfile
import unittest
from pathlib import Path

from native_layout_r63 import TIMED,TRACE,read_plan
from update_r40 import layout_library,search_options

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r63.py'))


class LayoutTest(unittest.TestCase):
    def test_reject_unknown_plans(self):
        self.assertNotEqual(TRACE,TIMED)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'layout63.plan'
            path.write_bytes(b'{"blocks":[],"diagnostic":false}')
            for f in (layout_library,read_plan):
                self.assertRaises(ValueError,f,path)
            for k in ('stats','aura'):
                self.assertRaises(ValueError,search_options,'layout63',layout=path,**{k:path})
            self.assertRaises(ValueError,search_options,'control60',layout=path)
            self.assertRaises(ValueError,search_options,'layout63')

    def test_ranges(self):
        d=A['read'](A['EVIDENCE'])
        ranges=A['ranges'](d['probes']['guards'])
        self.assertEqual(len(ranges),7)
        entries=list(ranges.values())
        self.assertEqual(sum(map(len,entries)),len(set().union(*entries)))
        for key,area in ranges.items():
            self.assertLess(int(key,16),area.start)
            self.assertNotIn(area.stop,area)
            self.assertIn(area.stop-1,area)

    def test_instruction_vs_ancestry(self):
        classify=A['list_bucket']
        path=['0x6dc88f0','0x6dc9490']
        self.assertEqual(classify('GameAssembly.dll','0x6dc88f0',path),'index')
        self.assertEqual(classify('GameAssembly.dll','0x6dc892f',path),'nested_other')
        self.assertEqual(classify('pools59.dll','0x6dc88f0',path),'nested_allocation')
        self.assertEqual(classify('other.dll','0x6dc88f0',[]),'outside')

    def test_instruction_accounting(self):
        def summary(pc):
            row=dict(total=15,outside=11,pcs={pc:4},lists={'outside':15},token='same',helper=None,trace='a'*64)
            return A['pc_report'](dict(rows=[row]*15,probe='b'*64),{'site':range(10,20)},'same',None)
        self.assertEqual(summary('0x13'),dict(total=210,setup=56,hits={'site':56},lists={'outside':210},direct=0))
        self.assertRaises(ValueError,summary,'0x14')

    def test_proof_rejects_damage_to_evidence(self):
        if not __debug__: self.skipTest('Requires assertions')
        for what in ('control','cold','worker','score','shadow','search','mixed_cpu','sequence','instructions','guards','plan'):
            with self.subTest(what=what):
                d=A['read'](A['EVIDENCE'])
                if what=='control':
                    d['eq']['cases'][0]['control_r60']['reads']+=1
                if what=='cold':
                    d['series']['reverse']['jobs'][0]['rows'][0]['warm']=True
                if what=='worker':
                    d['series']['isolate']['jobs'][1]['constants']['layout_r63']['diagnostic']=True
                if what=='score':
                    d['eq']['cases'][0]['score_inputs']['boss']={}
                if what=='shadow':
                    d['probes']['shadow'][1]['helper']['counts']['0x1400440']+=1
                if what=='sequence':
                    d['probes']['census'][1]['events']['payload']+=1
                if what=='instructions':
                    d['probes']['offsets']['layout63']['rows'][1]['total']+=1
                if what=='guards':
                    d['probes']['guards']['blocks'][0]['bytes']-=1
                if what=='plan':
                    d['probes']['timed']=TRACE
                if what=='search':
                    d['search'][0]['reports'][0]['checks']['events']=''
                if what=='mixed_cpu':
                    d['probes']['cpu'][1]['baseline']=''
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
