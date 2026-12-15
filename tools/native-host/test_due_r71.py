"""R71 ABI boundaries, allocation shape and archived regression tests."""
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

import native_due_r71 as H
from native_late_expiry import CAPTURE, CAPTURE_RESUME
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r71.py')))


class DueTest(unittest.TestCase):
    def test_bind(self):
        clean=SimpleNamespace(data=[0,0],diagnostic=False)
        helper=SimpleNamespace(ba_first71=True,ba_bind_rosters70=True)
        with patch.object(H.C,'string_at',side_effect=lambda a,n:bytes(n)):
            self.assertRaises(RuntimeError,H.setup,helper,0,clean)
        with TemporaryDirectory() as d:
            lib=Path(d)/'trace.dll'
            lib.write_bytes(b'ba_filters58 ba_bind_filters58 ba_due_counts71')
            self.assertRaises(ValueError,filters_library,lib)
        self.assertIsNone(H.library(object()))

    def test_capture(self):
        start=bytes.fromhex('488975a0 488d45a0 488945e8')
        for base in (0,0x7ffa10000000):
            entry=base+CAPTURE
            dest=entry-0x1555
            code=H.capture71(entry,base+CAPTURE_RESUME,base,dest,start)
            self.assertTrue(code.startswith(start))
            self.assertLessEqual(len(code),CAPTURE_RESUME-CAPTURE)
            def relative(pc):
                return entry+pc+4+struct.unpack_from('<i',code,pc)[0]
            self.assertEqual(relative(len(start)+4),dest)
            self.assertEqual(relative(code.index(b'\x0f\x84')+2),base+CAPTURE_RESUME)
            self.assertEqual(relative(len(code)-4),base+0x1303048)
            self.assertRaises(RuntimeError,H.capture71,entry,entry+1,base,dest,start)

    def test_counters(self):
        record=dict.fromkeys(H.FIELDS,0)
        record.update(calls=6,quiet=3,active=1,callback=1,init=1,items=2,empty=1,read=9)
        self.assertEqual(H.check(record,False),record)
        for field,value in [('quiet',2),('bad',1),('different',1),('callback',0),('items',True),
                            ('checked',1),('read',1),('empty',2),('scope',-1)]:
            self.assertRaises(ValueError,H.check,{**record,field:value},False)
        self.assertRaises(ValueError,H.check,record,True)

    def test_allocation_sequence(self):
        first=(1,'X',80)
        last=(2,'Y',64)
        drop=[(1,S['LIST'],40),(1,S['ARRAY'],56)]
        after=[first,last]
        before=[first,*drop,last]
        delta=S['difference'](before,after)
        a=dict(total=4,payload=240,frames=7200)
        b=dict(total=2,payload=144,frames=7200)
        counts=dict(dots=dict(items=1,quiet=2,checked=11))
        self.assertEqual(S['check_delta'](delta,a,b,counts),dict(total=2,frames=1,bytes=96,slots=3))
        for damaged in ([first],after[::-1],[first,last,last],[first,(3,'Y',64)]):
            self.assertRaises(AssertionError,S['difference'],before,damaged)
        for odd in ([drop[0]],[(2,S['LIST'],40),drop[1]],[drop[0],(1,S['ARRAY'],32)],
                    [(1,S['LIST'],48),drop[1]],[drop[0],(1,'Other[]',56)]):
            self.assertRaises(AssertionError,S['difference'],[first,*odd,last],after)
        self.assertRaises(AssertionError,S['check_delta'],delta,{**a,'payload':241},b,counts)
        counts['dots']['checked']+=3
        self.assertRaises(AssertionError,S['check_delta'],delta,a,b,counts)

    def test_recompute(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        if not __debug__: self.skipTest('Assertions required')
        for field in ('check','scope','trace','callback','order','helper','hash','old','timing',
                      'pair','seed','cpu','stage','gc','hot','cold','omit','samples','score','stack'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                r=d['runs'][1]
                shadow=r['shadow']['filters_r58']['due']
                if field=='check': shadow['dots']['checked']-=1
                if field=='scope': shadow['effects']['scope']+=1
                if field=='trace': r['trace']['filters_r58']['due']['shadow']=True
                if field=='callback': shadow['effects']['callback']-=1
                if field=='order': shadow['effects']['order']+=1
                if field=='helper': d['helpers']['trace']=d['helpers']['fast']
                if field=='hash': d['profiles']['elided'][2]['sha256']=''
                if field=='old': d['jobs'][8]['constants']['filters_r58']['sha256']=''
                if field=='timing': d['jobs'][0]['rows'][1]['total_ms']-=1
                if field=='pair': d['pairs'][1]['rows'][-1]['released_roots']+=1
                if field=='seed': d['search'][0]['seed']+=1
                if field=='cpu': d['profiles']['cpu']['rows'][3]['native']+=1
                if field=='stack': d['coverage'][2].clear()
                if field=='stage': d['profiles']['stages']['rosters'][0]['phases']['update'][0]+=1
                if field=='gc': d['jobs'][0]['rows'][0]['gc_ms']-=1
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='cold': d['jobs'][1]['rows'][0]['warm']=True
                if field=='omit': d['runs'].pop()
                if field=='samples': d['eq'][0]['trace']=''
                if field=='score': d['search'][0]['fitness']+=1
                self.assertRaises((AssertionError,ValueError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
