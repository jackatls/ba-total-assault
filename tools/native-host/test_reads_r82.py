"""R82 negative checks for site guards, paired branches and raw-state evidence."""
import copy
from pathlib import Path
import runpy
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import native_reads_r82 as R
from update_r40 import stats_library

M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r82.py')))


class StatTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive=M['read'](M['EVIDENCE'])

    def test_guards(self):
        self.assertEqual(len(set(R.SITES)),15)
        self.assertTrue(set(R.OLD)<set(R.SITES))
        self.assertRaises(RuntimeError,R.validate,lambda p,n:bytes(n))
        self.assertRaises(ValueError,R.signature,'other')
        obj=R.ReadSites.__new__(R.ReadSites)
        obj.base=0
        obj.page=0x7000000
        obj.owner=threading.get_ident()
        obj.mode=None
        obj.counts=None
        obj.window=SimpleNamespace(data=[0,0])
        code=dict(zip(R.SITES,obj.code(None),strict=True))
        with patch.object(R.C,'string_at',lambda pc,n:code[pc][:n]), patch.object(R,'write_code',code.__setitem__):
            for mode in ('full','classic','narrow','full'):
                obj.select(mode)
                self.assertEqual(obj.report(),R.signature(mode))
                self.assertEqual(sum(a!=b for a,b in zip(obj.code(None),code.values(),strict=True)),
                                 15 if mode=='full' else 2)
            self.assertNotEqual(obj.code('classic'),obj.code('narrow'))
            obj.window.data[0]=5
            self.assertRaises(RuntimeError,obj.select,'classic')
            obj.window.data[0]=0
            code[R.SITES[-1]]=bytes(5)
            self.assertRaises(RuntimeError,obj.report)

    def test_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'probe.dll'
            p.write_bytes(b'ba_bind_stats61 ba_lookup61 ba_stat_counts61 ba_counts82')
            self.assertRaises(ValueError,stats_library,p)
            self.assertEqual(stats_library(p,allow_read_probe=True),p.resolve())
            p.write_bytes(b'ba_bind_stats61 ba_lookup61 ba_stat_counts61')
            self.assertRaises(ValueError,stats_library,p,allow_read_probe=True)

    def test_worker(self):
        src=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            for compare in ('classic','narrow'):
                compile(M['PAIR']['prepare'](src,order,compare),'worker','exec')

    def test_archive(self):
        e=self.archive
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('eq',0,'trace'),'a'*64),
            (('eq',1,'accepted'),'b'*64),
            (('eq',3,'final','battle','CurrentFrame'),1),
            (('extra',1,'trace'),'c'*64),
            (('lib','fast'),e['lib']['shadow']),
            (('pilot','shadow',0,'stats_r61','counts','mismatches'),1),
            (('pilot','shadow',2,'reads_r82','reads',0,1),0),
            (('pilot','fast',1,'timing_is_diagnostic'),True),
            (('profiles','old',0,'paths'),'d'*64),
            (('pairs','classic',0,'rows',1,'arm'),'B'),
            (('pairs','narrow',0,'modes',0),'classic'),
            (('jobs',0,'reads','sites'),2),
            (('jobs',0,'rows',1,'total_ms'),0),
            (('jobs',2,'position'),0),
            (('jobs',),e['jobs'][:-1]),
            (('binah',0,'rows',2,'trace'),'0'*64),
            (('binah',1,'rows',0,'static_r81'),{}),
            (('search',0,'checks','events'),'d'*64),
            (('search',0,'valid'),None)]:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(e)
                row=variant
                for k in keys[:-1]: row=row[k]
                row[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),M['verify'],variant)
