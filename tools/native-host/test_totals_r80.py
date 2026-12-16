"""Exercise the R80 replay, counter, helper, search and paired timing checks."""
import copy
from pathlib import Path
import runpy
import unittest

M=runpy.run_path(str(Path(__file__).resolve().with_name("summarize-r80.py")))


class TotalTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive=M['read'](M['EVIDENCE'])

    def test_worker(self):
        source=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            compile(M['PAIR']['prepare'](source,order),'worker','exec')
        for name,s in M['Audit'].sources().items():
            compile(s,name,'exec')

    def test_archive(self):
        e=self.archive
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('eq',0,'trace'),'a'*64),
            (('eq',1,'accepted'),'b'*64),
            (('eq',3,'final','battle','CurrentFrame'),1),
            (('audit','rows',1,'counts',1),1),
            (('audit','rows',2,'counts',3),1),
            (('audit','rows',2,'counts',4),0),
            (('audit','rows',3,'counts',6),1),
            (('pilot',0,'diagnostic'),True),
            (('pairs',1,'rows',0,'warm'),True),
            (('pairs',0,'rows',1,'arm'),'B'),
            (('lib',),e['audit']['lib']),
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
