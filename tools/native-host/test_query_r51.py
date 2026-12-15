"""Verify opt-in behavior and matching benchmark and search helper selection."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from native_query_r51 import LiveQueries
from native_templates_r52 import TemplateQueries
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

    def test_steps_flags(self):
        a=self.args
        a.steps_r54=a.helpers/'steps54.dll'
        a.steps_r54.write_bytes(b'ba_update54 ba_late54 ba_bind_steps54_v2')
        opts=search_options('steps54',a.helpers,None,a.passive_r40,a.query_r51,
                            a.reader_r49,steps=a.steps_r54)
        self.assertEqual(opts['experimental_steps_r54'],a.steps_r54.resolve())
        self.assertNotIn('experimental_templates_r52',opts)
        expected=[]
        for key,value in opts.items():
            expected.append('--'+key.replace('_','-'))
            if isinstance(value,Path):
                expected.append(str(value))
        self.assertCountEqual(expected,series_flags('steps54',a))
        marked=search_options('marks55',a.helpers,None,a.passive_r40,a.query_r51,
                              a.reader_r49,steps=a.steps_r54)
        self.assertEqual(marked,dict(opts,experimental_marks_r55=True))
        self.assertCountEqual(expected+['--experimental-marks-r55'],series_flags('marks55',a))
        a.filters_r58=a.helpers/'filters58.dll'
        a.filters_r58.write_bytes(b'ba_bind_filters58 ba_filters58')
        filtered=search_options('filters58',a.helpers,None,a.passive_r40,a.query_r51,
                                a.reader_r49,steps=a.steps_r54,filters=a.filters_r58)
        self.assertEqual(filtered,dict(marked,experimental_filters_r58=a.filters_r58.resolve()))
        self.assertCountEqual(series_flags('marks55',a)+['--experimental-filters-r58',str(a.filters_r58.resolve())],
                              series_flags('filters58',a))
        self.assertRaises(ValueError,search_options,'marks55',filters=a.filters_r58)
        self.assertRaises(ValueError,search_options,'filters58',filters=a.filters_r58,reserve=a.filters_r58)
        a.pools_r59=a.helpers/'pools59.dll'
        a.pools_r59.write_bytes(b'ba_bind_pools59 ba_open59 ba_close59 ba_atomic59 ba_scanned59 ba_object59')
        options=search_options('pools59',a.helpers,None,a.passive_r40,a.query_r51,a.reader_r49,
                               steps=a.steps_r54,filters=a.filters_r58,pools=a.pools_r59)
        self.assertEqual(options,dict(filtered,experimental_pools_r59=a.pools_r59.resolve()))
        self.assertCountEqual(series_flags('filters58',a)+['--experimental-pools-r59',str(a.pools_r59.resolve())],
                              series_flags('pools59',a))
        self.assertRaises(ValueError,search_options,'filters58',pools=a.pools_r59)
        self.assertRaises(ValueError,search_options,'pools59',pools=a.pools_r59,reserve=a.pools_r59)
        self.assertEqual(search_options('control60',a.helpers,None,a.passive_r40,a.query_r51,a.reader_r49,
                                        steps=a.steps_r54,filters=a.filters_r58,pools=a.pools_r59),
                         dict(options,experimental_control_r60=True))
        self.assertCountEqual(series_flags('pools59',a)+['--experimental-control-r60'],
                              series_flags('control60',a))
        a.stats_r61=a.helpers/'stats61.dll'
        a.stats_r61.write_bytes(b'ba_bind_stats61 ba_lookup61')
        stat=search_options('stats61',a.helpers,None,a.passive_r40,a.query_r51,a.reader_r49,
                            steps=a.steps_r54,filters=a.filters_r58,pools=a.pools_r59,stats=a.stats_r61)
        self.assertEqual(stat,dict(options,experimental_control_r60=True,experimental_stats_r61=a.stats_r61.resolve()))
        self.assertCountEqual(series_flags('control60',a)+['--experimental-stats-r61',str(a.stats_r61.resolve())],
                              series_flags('stats61',a))
        self.assertRaises(ValueError,search_options,'control60',stats=a.stats_r61)
        a.stats_r61.write_bytes(a.stats_r61.read_bytes()+b' ba_stat_counts61')
        self.assertRaises(ValueError,series_flags,'stats61',a)
        a.pools_r59.write_bytes(a.pools_r59.read_bytes()+b' ba_trace59')
        self.assertRaises(ValueError,series_flags,'control60',a)
        self.assertRaises(ValueError,series_flags,'pools59',a)
        a.filters_r58.write_bytes(a.filters_r58.read_bytes()+b' ba_trace58')
        self.assertRaises(ValueError,series_flags,'filters58',a)
        a.reserve_r57=a.helpers/'reserve57.dll'
        a.reserve_r57.write_bytes(b'ba_bind_reserve57 ba_open57 ba_close57 ba_object57')
        reserved=search_options('reserve57',a.helpers,None,a.passive_r40,a.query_r51,
                                a.reader_r49,steps=a.steps_r54,reserve=a.reserve_r57)
        self.assertEqual(reserved,dict(marked,experimental_reserve_r57=a.reserve_r57.resolve()))
        self.assertCountEqual(series_flags('marks55',a)+['--experimental-reserve-r57',str(a.reserve_r57.resolve())],
                              series_flags('reserve57',a))
        self.assertRaises(ValueError,search_options,'marks55',reserve=a.reserve_r57)
        a.reserve_r57.write_bytes(a.reserve_r57.read_bytes()+b' ba_trace57')
        self.assertRaises(ValueError,series_flags,'reserve57',a)
        self.assertRaises(ValueError,search_options,'joint51',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49,steps=a.steps_r54)
        self.assertRaises(ValueError,search_options,'steps54',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49,a.helpers/'templates52.dll',a.steps_r54)

    def test_steps_reject_incompatible_or_diagnostic(self):
        a=self.args
        a.steps_r54=a.helpers/'test.dll'
        for extra in (b'', b'_v2 ba_trace54'):
            a.steps_r54.write_bytes(b'ba_update54 ba_late54 ba_bind_steps54'+extra)
            self.assertRaises(ValueError,series_flags,'steps54',a)
            self.assertRaises(ValueError,search_options,'steps54',a.helpers,None,a.passive_r40,
                              a.query_r51,a.reader_r49,steps=a.steps_r54)

    def test_template_flags(self):
        a=self.args
        a.templates_r52=a.helpers/'templates52.dll'
        a.templates_r52.write_bytes(b'ba_bind_templates52')
        opt=search_options('templates52',a.helpers,None,a.passive_r40,a.query_r51,
                           a.reader_r49,a.templates_r52)
        self.assertEqual(opt['experimental_templates_r52'],a.templates_r52.resolve())
        self.assertEqual(opt['experimental_reader_r49'],a.reader_r49.resolve())
        self.assertTrue(opt['experimental_borrow_r46'])
        expected=[]
        for key,value in opt.items():
            expected.append('--'+key.replace('_','-'))
            if isinstance(value,Path):
                expected.append(str(value))
        self.assertCountEqual(expected,series_flags('templates52',a))
        self.assertRaises(ValueError,search_options,'joint51',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49,a.templates_r52)
        a.templates_r52.write_bytes(b'ba_bind_templates52 ba_templates_check52')
        self.assertRaises(ValueError,series_flags,'templates52',a)
        self.assertRaises(ValueError,search_options,'templates52',a.helpers,None,a.passive_r40,
                          a.query_r51,a.reader_r49,a.templates_r52)

    def test_template_checks(self):
        q=object.__new__(TemplateQueries)
        q.sha='test'
        for i in (1,7,15,23,31):
            q.snapshot=Mock(side_effect=lambda c:c.__setitem__(i,1))
            self.assertRaises(RuntimeError,q.report)
        q.snapshot=None
        self.assertEqual(q.report(),dict(sha256='test',shadow=False))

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
