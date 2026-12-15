"""Independent guard, accounting, sequence and negative-evidence tests."""
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

import native_rosters_r70 as H
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r70.py')))


class CollectionTest(unittest.TestCase):
    def test_guards(self):
        clean=SimpleNamespace(diagnostic=False,data=[0,0])
        with patch.object(H.C,'string_at',side_effect=lambda a,n:bytes(n)):
            self.assertRaises(RuntimeError,H.install,object(),0,clean)
        with TemporaryDirectory() as d:
            p=Path(d)/'probe.dll'
            p.write_bytes(b'ba_bind_filters58 ba_filters58 ba_roster_counts70')
            self.assertRaises(ValueError,filters_library,p)

    def test_dispatch(self):
        for row in H.SITES:
            site,slow,found,end,name=row
            code=H.dispatch(0,row,0x440000)
            self.assertEqual(len(code),slow-site)
            def relative(op):
                j=code.index(bytes.fromhex(op))+len(bytes.fromhex(op))
                return site+j+4+struct.unpack_from('<i',code,j)[0]
            self.assertEqual(relative('e8'),0x440000)
            self.assertEqual(relative('0f84'),slow)
            self.assertEqual(relative('0f87'),found)
            self.assertEqual(relative('e9'),end)
            self.assertEqual(relative('488b15'),0xdd41be0 if name=='ba_collect70' else 0xdd40e08)

    def test_accounting(self):
        row=dict.fromkeys(H.FIELDS,0)
        row.update(calls=3,opened=2,fallback=1,end=1,early=1,seen=7,skip=1,tested=6,passed=5)
        self.assertEqual(row,H.check(row,False))
        for field,value in [('end',0),('checked',1),('mutation',1),('different',1),
                            ('passed',7),('opened',-1),('early',True),('tested',5)]:
            self.assertRaises(ValueError,H.check,{**row,field:value},False)

    def test_stream(self):
        box=(1,S['BOX']+'Item>',40)
        first,second=(1,'X',80),(2,'Y',32)
        data=S['difference']([first,box,second],[first,second])
        a=dict(total=3,frames=7200,payload=152)
        b=dict(total=2,frames=7200,payload=112)
        work=dict(candidates=dict(opened=1),conditions=dict(opened=0))
        self.assertEqual(S['verify_difference'](data,a,b,work)['total'],1)
        for other in ([first],[second,first],[first,second,second],[(2,'X',80),second]):
            self.assertRaises(AssertionError,S['difference'],[first,box,second],other)

    def test_recompute(self):
        if not __debug__: self.skipTest('Assertions required')
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_tampering(self):
        if not __debug__: self.skipTest('Assertions required')
        for field in ('order','mode','tested','mutation','omit','hash','profile','region',
                      'pair','cold_roots','warm_roots','old','timer','search','replay','time','warm','frame'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                tr=d['runs'][1]['trace']['filters_r58']['rosters']
                if field=='order': tr['conditions']['order']+=1
                if field=='mode': tr['shadow']=True
                if field=='tested': tr['candidates']['tested']-=1
                if field=='mutation': tr['candidates']['mutation']=1
                if field=='omit': d['runs'].pop()
                if field=='hash': d['profiles']['elided'][0]['sha256']=''
                if field=='profile': d['profiles']['stages']['reference'][0]['phases']['poll'][0]-=1
                if field=='region': d['profiles']['cpu']['rows'][1]['native']+=1
                if field=='pair': d['pairs'][1]['rows'][0]['arm']='A'
                if field=='cold_roots': d['pairs'][0]['rows'][0]['released_roots']-=1
                if field=='warm_roots': d['pairs'][1]['rows'][-1]['released_roots']+=1
                if field=='old': d['jobs'][8]['constants']['filters_r58']['sha256']=''
                if field=='timer': d['jobs'][0]['constants']['steps_r54']['sha256']=''
                if field=='search': d['search'][0]['checks']['events']=''
                if field=='replay': d['eq'][0]['trace']=''
                if field=='time': d['jobs'][0]['rows'][1]['total_ms']-=1
                if field=='warm': d['jobs'][0]['rows'][0]['warm']=True
                if field=='frame': d['jobs'][0]['constants']['updates']-=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
