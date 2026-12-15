"""Control reads must be scoped, GC-safe and leave all mutations on the original API."""
from types import SimpleNamespace
import unittest

from control_reads_r60 import ControlReads, check_report


class Bridge:
    def __init__(self, owner):
        self.owner=owner
        self.reads=0

    def call(self,*args):
        if not self.owner.active:
            raise RuntimeError('outside')
        self.reads+=1
        return ('compiled',args)
    scalar=field=items=skill_use=props=call


class Obs:
    def call(self,*args):
        return ('regular',args)


class ScopeTest(unittest.TestCase):
    def scope(self,deferred):
        self.paused=deferred
        self.events=[]
        def toggle(value):
            self.events.append(value)
            self.paused=value
        obs=Obs()
        obs.r=object()
        c=SimpleNamespace(obs=obs,runtime=obs.r,disabled=lambda:self.paused,bridge=Bridge(None),
                          disable=lambda:toggle(True),enable=lambda:toggle(False),
                          deferred=deferred,sha256='abc')
        return ControlReads(c,'State')

    def test_mutations_and_non_scalar_args_fall_back(self):
        r=self.scope(True)
        obs=r.obs
        before=dict(vars(obs))
        with r:
            for name,args in [('get_Foo',()),('get_Item',[2]),('State',()),('GetBaseCost',())]:
                self.assertEqual(obs.call(87,name,args),('compiled',(87,name,args)))
            for name,args in [('get_Item',[True]),('get_X',[None]),('State',[2,3]),('ReceiveInput',[1]),
                              ('Add',[2]),('set_State',[1]),('SetBulletTime',()),('Update',())]:
                self.assertEqual(obs.call(87,name,args),('regular',(87,name,args)))
            self.assertEqual(obs.field(87,'key')[0],'compiled')
            stale=obs.field
            with self.assertRaises(RuntimeError): r.report()
            with self.assertRaises(RuntimeError):
                with r: pass
        self.assertEqual(vars(obs),before)
        self.assertEqual(self.events,[])
        self.assertRaises(RuntimeError,stale,1)
        self.assertRaises(RuntimeError,r.call,87,'get_Item')
        self.assertEqual(obs.call(87,'State')[0],'regular')
        report=dict(sha256='abc',windows=1,reads=5,getters=4,regular=8,deferred=True)
        ref=dict(compiled=dict(sha256='abc'),deferred=True)
        self.assertEqual(check_report(r.report(),ref,1),report)
        for k,v in dict(windows=3,getters=0,reads=0,regular=-1,deferred=False,sha256='oops').items():
            self.assertRaises(ValueError,check_report,{**report,k:v},ref,1)

    def test_exception_unwind(self):
        r=self.scope(False)
        with self.assertRaisesRegex(ValueError,'fail'):
            with r:
                self.assertTrue(self.paused)
                raise ValueError('fail')
        self.assertEqual(self.events,[True,False])
        self.assertFalse(self.paused)
        self.assertEqual(set(vars(r.obs)),{'r'})
        with r:
            self.assertEqual(r.obs.call(1,'State')[0],'compiled')
        self.assertFalse(r.active)

    def test_preconditions_and_bad_gc(self):
        r=self.scope(True)
        r.obs.field=1
        self.assertRaises(RuntimeError,r.__enter__)
        self.assertEqual(r.obs.field,1)
        del r.obs.field
        self.paused=False
        self.assertRaises(RuntimeError,r.__enter__)
        self.paused=True
        with self.assertRaisesRegex(RuntimeError,'resumed'):
            with r:
                self.paused=False
        self.assertEqual(set(vars(r.obs)),{'r'})
        self.assertFalse(r.active)
