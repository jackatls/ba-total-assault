"""R66 entry, object order, observer and recorded experiment checks."""
import runpy
import tempfile
import unittest
from pathlib import Path

from native_keys_r66 import FIELDS, KINDS, check
from update_r40 import keys_library, search_options

HERE=Path(__file__).resolve().parent
A=runpy.run_path(str(HERE/'summarize-r66.py'))


class KeysTest(unittest.TestCase):
    def test_isolated_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'keys66.dll'
            path.write_bytes(b'ba_bind_keys66')
            self.assertRaises(ValueError,keys_library,path)
            path.write_bytes(b'ba_bind_keys66 ba_keys_stat ba_keys_status ba_keys_immune ba_keys_dot ba_keys_counts66')
            self.assertRaises(ValueError,keys_library,path)
            for k in ('stats','aura','layout','iter_helper'):
                self.assertRaises(ValueError,search_options,'keys66',keys_helper=path,**{k:path})
            self.assertRaises(ValueError,search_options,'control60',keys_helper=path)
            self.assertRaises(ValueError,search_options,'keys66')

    def test_pair_order(self):
        pairs=[]
        for (name,size),(kind,predicate) in A['BY_LABEL'].items():
            pairs.append([(7200,name,size),(7200,predicate,128)])
        retained=[(1,'Other',16),*pairs[0]]
        before=retained+sum(pairs,[])
        c=A['deleted'](before,retained)
        self.assertEqual(A['decode'](A['encode'](c)),c)
        for k in KINDS:
            self.assertEqual(c[k][7200],1)
        for bad in (before[:-1],before+[(1,'Other',16)],before[::-1],
                    [*before[:-1],(7199,*before[-1][1:])]):
            self.assertRaises(AssertionError,A['deleted'],bad,retained)
        self.assertRaises(AssertionError,A['deleted'],before,[*before,*retained])

    def test_nested_samples(self):
        stage=A['stage_key']
        shared=['0x11bdd10','0x12362d0','0x12db220','0x1431e40']
        self.assertEqual(stage(shared),'effects+passive/hash64')
        self.assertEqual(stage(shared[1:-1]),'passive/function')
        self.assertEqual(stage(shared[-1:]),'effects/other')
        self.assertEqual(stage(shared[2:3],'passive2.dll'),'passive/scan')
        self.assertEqual(stage([]),'outside/other')
        self.assertRaises(AssertionError,A['audit_split'],{'effects/other':3},2)

    def test_counter_integrity(self):
        rows={k:dict.fromkeys(FIELDS,0) for k in KINDS}
        c=rows['dot']
        c.update(calls=3,cold=1,fast=2,checked=2,visited=4,expired=1,callbacks=3,hits=1)
        self.assertEqual(check(rows),rows)
        for key,value in (('hits',3),('checked',4),('expired',-1),('fast',2.0),('mismatches',1)):
            self.assertRaises(ValueError,check,{**rows,'dot':{**c,key:value}})
        self.assertRaises(ValueError,check,{'dot':c})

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
                    d['series']['isolate']['jobs'][1]['constants']['keys_r66']['diagnostic']=True
                if what=='score':
                    d['eq']['cases'][0]['score_inputs']['boss']={}
                if what=='shadow':
                    d['probes']['shadow'][1]['helper']['counts']['dot']['mismatches']+=1
                if what=='sequence':
                    d['probes']['census'][1]['events']['payload']+=1
                if what=='instructions':
                    d['probes']['cpu'][1]['current']['samples']+=1
                if what=='edges':
                    d['probes']['edges']['detected']-=1
                if what=='binary':
                    d['probes']['timed_sha256']=d['probes']['trace_sha256']
                if what=='search':
                    d['search'][0]['reports'][0]['checks']['events']=''
                if what=='mixed_cpu':
                    d['probes']['cpu'][1]['baseline']=''
                with self.assertRaises((AssertionError,ValueError)):
                    A['verify'](d)


if __name__=='__main__':
    unittest.main()
