"""Verify opt-in behavior and matching benchmark and search helper selection."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from native_query_r51 import LiveQueries
from update_profiles import BASE
from update_r40 import search_options, series_flags


class QueryProfiles(TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        root=Path(t.name)
        for name in (*BASE,'coroutine-cleanup','skill-miss'):
            (root/('ba-'+name+'.dll')).write_bytes(b'stock')
        self.args=SimpleNamespace(helpers=root,entity_batch=None,passive_r40=root/'passive2.dll',
                                  reader_r49=root/'checkpoint49.dll',query_r51=root/'query51.dll')
        self.args.passive_r40.write_bytes(b'ba_reference_passive_scan ba_passive_scan')
        self.args.reader_r49.write_bytes(b'PyInit_checkpoint49')
        self.args.query_r51.write_bytes(b'ba_bind_query51')

    def test_benchmark_and_search_flags(self):
        a=self.args
        for profile in ('query51','joint51'):
            opt=search_options(profile,a.helpers,None,a.passive_r40,a.query_r51,
                               a.reader_r49 if profile=='joint51' else None)
            self.assertEqual(opt['experimental_status_query'],a.query_r51.resolve())
            self.assertTrue(opt['experimental_fast_observation'])
            self.assertEqual(opt.get('experimental_borrow_r46',False),profile=='joint51')
            result=[]
            for key,value in opt.items():
                result.append('--'+key.replace('_','-'))
                if isinstance(value,Path):
                    result.append(str(value))
            self.assertCountEqual(result,series_flags(profile,a))

    def test_shadow_excluded(self):
        a=self.args
        a.query_r51.write_bytes(b'ba_bind_query51 ba_query_shadow51')
        self.assertRaises(ValueError,series_flags,'query51',a)
        self.assertRaises(ValueError,search_options,'joint51',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49)

    def test_fail_closed(self):
        a=self.args
        self.assertEqual(search_options('native'),{})
        self.assertRaises(ValueError,search_options,'native',query=a.query_r51)
        self.assertRaises(ValueError,search_options,'query51',a.helpers,None,a.passive_r40)
        self.assertRaises(ValueError,search_options,'joint51',a.helpers,None,a.passive_r40,a.query_r51)
        self.assertRaises(ValueError,search_options,'query51',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49)

    def test_mismatch_rejected(self):
        q=object.__new__(LiveQueries)
        q.sha='test'
        for index in (3,7):
            q.snapshot=Mock(side_effect=lambda counters:counters.__setitem__(index,1))
            self.assertRaises(RuntimeError,q.report)
