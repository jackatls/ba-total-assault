"""Guard the archived native evidence against accidental arm or score mixups."""
import runpy
import unittest
from collections import Counter
from pathlib import Path

from native_aura_r62 import check

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r62.py'))


class AuraTest(unittest.TestCase):
    def test_counts(self):
        c=dict(calls=9,cold=1,other=1,unsafe=1,fast=4,misses=2,
               removed_items=5,checked=7,mismatches=0)
        self.assertEqual(check(c),c)
        for k,v in dict(calls=10,removed_items=3,misses=4,unsafe=0,checked=6,mismatches=1).items():
            with self.subTest(field=k):
                self.assertRaises(ValueError,check,{**c,k:v})

    def test_exact_retention(self):
        block=[(1,k,s) for k,s in A['BLOCK']]
        a,b=(1,'A',4),(1,'B',4)
        self.assertEqual(A['deleted']([a,*block,*block,b],[a,*block,b]),[[1,1]])
        for damaged in ([b,a],[a],[a,b,b],[a,(2,'B',4)],[a,*block[1:],b]):
            with self.subTest(damaged=damaged):
                self.assertRaises(AssertionError,A['deleted'],[a,*block,b],damaged)
        for original in ([a,*block[:2],b],[a,*block[:3],(1,block[3][1],64),b],
                         [a,*block[:3],(2,*block[3][1:]),b]):
            self.assertRaises(AssertionError,A['deleted'],original,[a,b])

    def test_profile_selection(self):
        import tempfile
        from update_r40 import aura_library, search_options
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'diagnostic.dll'
            path.write_bytes(b'ba_bind_aura62 ba_apply62 ba_aura_counts62')
            self.assertRaises(ValueError,aura_library,path)
            self.assertRaises(ValueError,search_options,'aura62',stats=path,aura=path)
            self.assertRaises(ValueError,search_options,'control60',aura=path)

    def test_exclusive_phase(self):
        phase=A['phase']
        self.assertEqual(phase([]),'outside')
        self.assertEqual(phase(['0x1400440']),'driver')
        self.assertEqual(phase(['0x1334a70','0x13feec0','0x1400440']),'effects')
        self.assertEqual(phase(['0x14452a0','0x1400440']),'dispatch')
        self.assertEqual(phase(['0x1334a70','0x1403010','0x14452a0','0x1400440']),'aura')
        self.assertEqual(phase(['0x1400440','0x1579960','0x1579980','0x1400440']),'passive')

    def test_overlap(self):
        groups=Counter({'target+allocator':2,'target':3,'other':4,'allocator':7})
        b=A['budget_report'](groups)
        self.assertEqual(b['groups']['target'],dict(inclusive=5,alone=3,allocation=2))
        self.assertEqual(b['groups']['allocator']['inclusive'],9)
        self.assertEqual((b['total'],b['named']),(16,12))

    def test_proof_rejects_damage_to_evidence(self):
        if not __debug__: self.skipTest('Requires assertions')
        for what in ('control','cold','worker','score','shadow','search','mixed_cpu','sequence','deletions'):
            with self.subTest(what=what):
                d=A['read'](A['EVIDENCE'])
                if what=='control':
                    d['eq']['cases'][0]['control_r60']['reads']+=1
                if what=='cold':
                    d['series']['reverse']['jobs'][0]['rows'][0]['warm']=True
                if what=='worker':
                    d['series']['isolate']['jobs'][1]['constants']['aura_r62']['diagnostic']=True
                if what=='score':
                    d['eq']['cases'][0]['score_inputs']['boss']={}
                if what=='shadow':
                    d['probes']['shadow'][1]['helper']['counts']['mismatches']=1
                if what=='sequence':
                    d['probes']['census'][1]['events']['payload']+=1
                if what=='deletions':
                    d['probes']['removed'][2][0][1]+=1
                if what=='search':
                    d['search'][0]['reports'][0]['checks']['events']=''
                if what=='mixed_cpu':
                    d['probes']['cpu'][1]['baseline']=''
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
