"""Check R79 on both pilot variants and reject inconsistent archives."""
import copy
from pathlib import Path
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().with_name("summarize-r79.py")))


class SetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive=M['read'](M['EVIDENCE'])

    def test_worker(self):
        source=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            for extra in (None,M['EVIDENCE']):
                compile(M['PAIR']['make_worker'](source,order,extra),'worker','exec')

    def test_archive(self):
        e=self.archive
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('main','eq',0,'trace'),'a'*64),
            (('main','eq',1,'accepted'),'b'*64),
            (('second','eq',3,'final','battle','CurrentFrame'),1),
            (('main','pilot','trace',1,'sets','counts','u64','order'),0),
            (('second','pilot','shadow',2,'sets','counts','u32','differences'),1),
            (('second','pilot','fast',0,'diagnostic'),True),
            (('main','pairs',1,'rows',0,'warm'),True),
            (('second','pairs',0,'rows',1,'arm'),'B'),
            (('second','lib','fast'),e['main']['lib']['fast']),
            (('main','jobs',0,'rows',1,'total_ms'),0),
            (('main','jobs',1,'passive'),'c'*64),
            (('main','jobs',),e['main']['jobs'][:-1]),
            (('clock','rows',2,'u32','order'),None),
            (('second','jobs',2,'position'),0),
            (('bridge',0,'rows',1,'warm'),False),
            (('main','search',0,'checks','events'),'d'*64),
            (('second','search',0,'valid'),None)]:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(e)
                row=variant
                for k in keys[:-1]:
                    row=row[k]
                row[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),M['verify'],variant)
