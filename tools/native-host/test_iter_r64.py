"""R64 fallback, entry, PC accounting and recorded experiment checks."""
import runpy
import tempfile
import unittest
from pathlib import Path

from native_iter_r64 import FIELDS, METHODS, check
from update_r40 import iter_library, search_options

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r64.py'))


class IterTest(unittest.TestCase):
    def test_isolated_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'iter64.dll'
            path.write_bytes(b'ba_bind_iter64')
            self.assertRaises(ValueError,iter_library,path)
            path.write_bytes(b'ba_bind_iter64 ba_next64 ba_begin64 ba_item64 ba_iter_counts64')
            self.assertRaises(ValueError,iter_library,path)
            for k in ('stats','aura','layout'):
                self.assertRaises(ValueError,search_options,'iter64',iter_helper=path,**{k:path})
            self.assertRaises(ValueError,search_options,'control60',iter_helper=path)
            self.assertRaises(ValueError,search_options,'iter64')

    def test_list_bounds(self):
        for entry,n,digest,unwind,info,head,export in METHODS:
            self.assertGreaterEqual(len(bytes.fromhex(head)),5)
            self.assertEqual(bytes.fromhex(info)[1],len(bytes.fromhex(head)))
            self.assertEqual(A['pc_group']('GameAssembly.dll',hex(entry+n-1),[]),export)
            self.assertNotEqual(A['pc_group']('GameAssembly.dll',hex(entry+n),[]),export)
            self.assertEqual(A['pc_group']('iter64.dll',hex(entry),[]),'helper')

    def test_counter_integrity(self):
        c=dict.fromkeys(FIELDS,0)
        c.update(moves=2,ends=1,fallback=3,checked=3)
        self.assertEqual(check(c),c)
        for key,value in (('reads',1),('checked',4),('fallback',-1),('ends',1.0),('mismatches',1)):
            self.assertRaises(ValueError,check,{**c,key:value})

    def test_proof_rejects_damage_to_evidence(self):
        if not __debug__: self.skipTest('Requires assertions')
        for what in ('control','cold','worker','score','shadow','search','mixed_cpu','sequence','instructions','edges','binary'):
            with self.subTest(what=what):
                d=A['read'](A['EVIDENCE'])
                if what=='control':
                    d['eq']['cases'][0]['control_r60']['reads']+=1
                if what=='cold':
                    d['series']['reverse']['jobs'][0]['rows'][0]['warm']=True
                if what=='worker':
                    d['series']['isolate']['jobs'][1]['constants']['iter_r64']['diagnostic']=True
                if what=='score':
                    d['eq']['cases'][0]['score_inputs']['boss']={}
                if what=='shadow':
                    d['probes']['shadow'][1]['helper']['counts']['mismatches']+=1
                if what=='sequence':
                    d['probes']['census'][1]['events']['payload']+=1
                if what=='instructions':
                    d['probes']['offsets']['iter64']['rows'][1]['total']+=1
                if what=='edges':
                    d['probes']['edges']['barriers']-=1
                if what=='binary':
                    d['probes']['timed']=d['probes']['trace']
                if what=='search':
                    d['search'][0]['reports'][0]['checks']['events']=''
                if what=='mixed_cpu':
                    d['probes']['cpu'][1]['baseline']=''
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
