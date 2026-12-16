"""Reject invalid R81 modes, changed reads and mixed control records."""
import copy
from pathlib import Path
import runpy
import struct
import threading
from types import SimpleNamespace
from unittest.mock import patch
import unittest

import native_static_r81 as S

M=runpy.run_path(str(Path(__file__).resolve().with_name("summarize-r81.py")))


class StaticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive=M['read'](M['EVIDENCE'])

    def test_worker(self):
        source=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            for compare in ('inline','original'):
                compile(M['PAIR']['prepare'](source,order,compare),'worker','exec')
        compile(M['Count'].instrument(),'worker','exec')

    def test_barriers(self):
        for p,call in zip(S.GETTERS,S.version('original'),strict=True):
            self.assertEqual(call[0],0xe8)
            self.assertEqual(p+S.OFFSET+5+struct.unpack('<i',call[1:])[0],S.THUNK)
        self.assertEqual(S.version('inline'),(b'\x0f\xae\xf0\x66\x90',)*9)
        self.assertEqual(S.version('stack'),(b'\xf0\x83\x0c\x24\x00',)*9)
        self.assertRaises(ValueError,S.version,'none')
        self.assertRaises(RuntimeError,S.validate,lambda p,n:bytes(n))

    def test_guards(self):
        r=S.StaticReads.__new__(S.StaticReads)
        r.base=0
        r.thread=threading.get_ident()
        r.window=SimpleNamespace(data=[0,0])
        r.mode='original'
        code={p+S.OFFSET:b for p,b in zip(S.GETTERS,S.version(r.mode),strict=True)}
        r.current=lambda:tuple(code.values())
        with patch.object(S,'write_code',code.__setitem__):
            for mode in ('stack','inline','original'):
                r.select(mode)
                self.assertEqual(r.report(),S.signature(mode))
            r.window.data[1]=1
            self.assertRaises(RuntimeError,r.select,'stack')
            self.assertRaises(RuntimeError,r.report)
            r.window.data[1]=0
            code[S.GETTERS[0]+S.OFFSET]=bytes(5)
            self.assertRaises(RuntimeError,r.select,'inline')

    def test_archive(self):
        e=self.archive
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('eq',0,'trace'),'a'*64),
            (('eq',1,'accepted'),'b'*64),
            (('eq',3,'final','battle','CurrentFrame'),1),
            (('counts','rows',2,'reads',0,2),0),
            (('counts','rows',2,'reads',0,1),0xfffffff),
            (('profiles','old',0,'paths'),'f'*64),
            (('pilot','stack',0,'diagnostic'),True),
            (('pairs','original',1,'rows',0,'warm'),True),
            (('pairs','inline',0,'rows',1,'arm'),'B'),
            (('pairs','inline',0,'modes',0),'original'),
            (('eq',0,'static','sites'),8),
            (('jobs',0,'static','mode'),'original'),
            (('jobs',0,'rows',1,'total_ms'),0),
            (('jobs',1,'passive'),'c'*64),
            (('jobs',),e['jobs'][:-1]),
            (('jobs',2,'position'),0),
            (('search',0,'checks','events'),'d'*64),
            (('search',0,'valid'),None)]:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(e)
                row=variant
                for k in keys[:-1]:
                    row=row[k]
                row[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),M['verify'],variant)
