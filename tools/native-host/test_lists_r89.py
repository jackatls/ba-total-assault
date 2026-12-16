"""R89 verification rejects changes to traversal order, inputs and performance."""
import copy
import runpy
from types import SimpleNamespace
import unittest

from audit_control_series import HERE, read
from native_lists_r89 import Lists, enabled
from native_marks_r55 import MarkWindow
from replay_list_routes_r89 import validate, EVIDENCE

AUDIT=runpy.run_path(str(HERE/'summarize-r89.py'))
ARCHIVE=HERE/'evidence/r89-lists.json'


class ListsTest(unittest.TestCase):
    def test_modes_and_gc_scope(self):
        self.assertEqual([sum(enabled(m,i) for i in range(13)) for m in range(3)],[0,3,13])
        import threading
        records=[]
        marks=MarkWindow.__new__(MarkWindow)
        marks.owner=7
        marks.thread=lambda:7
        marks.low,marks.high=8,17
        marks.data=[0,0]
        marks.batches=0
        marks.disable=lambda:records.append('disable')
        marks.enable=lambda:records.append('enable')
        marks.disabled=lambda:'disable' in records
        marks.audit89=SimpleNamespace(flush=lambda:records.append(tuple(marks.data)))
        kernel=Lists.__new__(Lists)
        kernel.window=marks
        kernel.owner=threading.get_ident()

        def callback(count):
            self.assertEqual(count,1)
            self.assertRaises(RuntimeError,kernel.idle)
            raise ArithmeticError()
        with self.assertRaises(ArithmeticError):
            marks.advance(SimpleNamespace(advance=callback),1,False)
        self.assertEqual(records,['disable',(0,0),'enable'])

    def test_archived_controls(self):
        data=read(ARCHIVE)
        self.assertEqual(data['computed'],AUDIT['verify'](data))
        for path in (
            ('pilot','trace',1,'lists','counts','item','order'),
            ('pilot','oracle',2,'lists','sequence'),
            ('pilot','trace',0,'lists','counts','add','finished'),
            ('sources','runs',2,'sites',0,2),
            ('eq',0,'lists','mode'),('pairs','pair',0,'lists',0,'mode'),
            ('jobs',0,'layers',2,'mode'),('search',0,'casts'),
        ):
            d=copy.deepcopy(data)
            item=d
            for field in path[:-1]: item=item[field]
            item[path[-1]]+=1
            with self.subTest(path=path), self.assertRaises((AssertionError,ValueError)):
                AUDIT['verify'](d)

    def test_fixed_routes(self):
        data=read(EVIDENCE)
        rows=read(HERE/'evidence/r89-routes.json')
        lib=read(ARCHIVE)['lib']['fast']
        validate(rows,data,lib)
        for field in ('report','lib','trace','inputs','accepted','stage'):
            bad=copy.deepcopy(rows)
            bad[0][field]=''
            with self.subTest(field=field),self.assertRaises(AssertionError):
                validate(bad,data,lib)
        with self.assertRaises(ValueError):
            validate(rows[:-1],data,lib)
