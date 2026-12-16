"""Fail closed on unknown R83 call sites, activation, event order or evidence."""
import copy
from pathlib import Path
import runpy
import threading
import unittest
from unittest.mock import patch

import native_digest_r83 as R

M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r83.py')))


class DigestTest(unittest.TestCase):
    def test_instructions(self):
        self.assertRaises(ValueError,R.validate,lambda p,n:bytes(n))
        stub=R.replacement(42)
        self.assertEqual(len(stub),len(R.BLOCK))
        self.assertEqual(stub[:8],bytes.fromhex('4889c1488b1748b8'))
        self.assertEqual(int.from_bytes(stub[8:16],'little'),42)
        self.assertEqual(stub[16:18],b'\xff\xd0')
        self.assertEqual(stub[18:],b'\x90'*(len(R.BLOCK)-18))

    def test_idle(self):
        obj=R.EventDigests.__new__(R.EventDigests)
        obj.owner=threading.get_ident()
        obj.mode='classic'
        obj.active=True
        obj.addr=1
        obj.code={'classic':R.BLOCK,'full':R.replacement(42)}
        self.assertRaises(RuntimeError,obj.select,'full')
        obj.active=False
        with patch.object(R.C,'string_at',return_value=b'wrong'):
            self.assertRaises(RuntimeError,obj.select,'full')
        with patch.object(R.C,'string_at',side_effect=lambda *_:obj.code[obj.mode]),patch.object(R,'write_code') as write:
            obj.select('full')
            obj.select('classic')
            self.assertEqual(write.call_count,2)
            obj.owner=-1
            self.assertRaises(RuntimeError,obj.select,'full')

    def test_counters(self):
        good=dict(mode='full',shadow=True,calls=5,hits=3,fills=1,bypass=1,checked=3,mismatches=0,trace=42)
        self.assertEqual(R.check(good),good)
        for k,v in [('calls',7),('checked',0),('hits',-1),('trace',2**64),('mismatches',1),
                    ('shadow',False),('mode','classic'),('mode','other')]:
            self.assertRaises(ValueError,R.check,dict(good,**{k:v}))

    def test_worker(self):
        src=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            compile(M['PAIR']['prepare'](src,order),'worker','exec')

    def test_archive(self):
        e=M['read'](M['EVIDENCE'])
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('eq',0,'trace'),'a'*64),
            (('eq',1,'accepted'),'b'*64),
            (('eq',3,'final','battle','CurrentFrame'),1),
            (('extra',1,'trace'),'c'*64),
            (('extra',2,'events','trace'),0),
            (('extra',3,'final','battle','CurrentFrame'),1),
            (('extra',6,'events','trace'),1),
            (('extra',0,'mode'),'fast'),
            (('lib','fast'),e['lib']['shadow']),
            (('pilot','shadow',0,'digest_r83','mismatches'),1),
            (('pilot','fast',1,'timing_is_diagnostic'),True),
            (('profiles','old',0,'paths'),'d'*64),
            (('allocations',1,'delta','System.Byte[]'),0),
            (('pairs',0,'rows',1,'arm'),'B'),
            (('pairs',1,'events',0,'mode'),'classic'),
            (('jobs',0,'reads','sites'),2),
            (('jobs',0,'events',2,'trace'),17),
            (('jobs',0,'rows',1,'total_ms'),0),
            (('jobs',2,'position'),0),
            (('jobs',),e['jobs'][:-1]),
            (('checked_search',2,'events','trace'),0),
            (('checked_search',1,'events','checked'),0),
            (('search',0,'checks','events'),'d'*64),
            (('search',0,'valid'),None)]:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(e)
                row=variant
                for k in keys[:-1]: row=row[k]
                row[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),M['verify'],variant)
