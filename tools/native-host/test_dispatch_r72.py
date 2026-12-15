"""R72 ABI boundaries, allocation shape and archived regression tests."""
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory

import native_dispatch_r72 as H
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r72.py')))


class DispatchTest(unittest.TestCase):
    def test_bind(self):
        clean=SimpleNamespace(data=[0,0],diagnostic=False)
        helper=SimpleNamespace(ba_dots71=True,ba_bind_rosters70=True)
        with patch.object(H.C,'string_at',side_effect=lambda a,n:bytes(n)):
            self.assertRaises(RuntimeError,H.verify,helper,0,clean)
        with TemporaryDirectory() as d:
            lib=Path(d)/'trace.dll'
            for marker in (b'ba_route_counts72',b'ba_only_census72'):
                lib.write_bytes(b'ba_filters58 ba_bind_filters58 '+marker)
                self.assertRaises(ValueError,filters_library,lib)

    def test_windows(self):
        for base in (0,0x7ffa10000000):
            for i,(site,end,done,null,_) in enumerate(H.SITES):
                entry=base+site
                target=entry-0x1555
                code=H.dispatch(i,base,target)
                self.assertEqual(len(code),end-site)
                def relative(pc):
                    return entry+pc+4+struct.unpack_from('<i',code,pc)[0]
                self.assertEqual(relative(code.index(b'\xe8')+1),target)
                self.assertEqual(relative(code.index(b'\x0f\x84')+2),base+null)
                if i==0:
                    self.assertEqual(relative(code.index(b'\xe9')+1),base+done)
                    p=code.index(b'\x74\x08')+10
                    self.assertEqual(code[p:p+3],b'\x48\x89\xc3')
                else:
                    self.assertEqual(relative(code.index(b'\x0f\x85')+2),base+done)

    def test_counts(self):
        row=dict.fromkeys(H.FIELDS,0)
        row.update(calls=3,added=1,duplicate=1,capacity=1,avoided=1,checked=4)
        self.assertEqual(H.check(row,'start',True),row)
        for change in (dict(added=2),dict(avoided=0),dict(checked=3),dict(different=1),
                       dict(hit=1),dict(outside=-1),dict(nested=4),dict(added=True)):
            self.assertRaises(ValueError,H.check,{**row,**change},'start',True)
        self.assertRaises(ValueError,H.check,row,'start',False)
        self.assertRaises(ValueError,H.check,row,'stop',True)

    def test_delta(self):
        start,stop,pred=S['LABELS']
        last=(2,'Game',32)
        drop=[(1,start,24),(1,pred,128),(1,pred,128),(2,stop,24),(2,pred,128),(2,pred,128)]
        delta=S['difference']([*drop,last],[last])
        a=dict(frames=7200,payload=592,total=7)
        b=dict(frames=7200,payload=32,total=1)
        run=dict(start=dict(added=1),stop=dict(hit=0,miss=1),update=dict(empty=1),late=dict(empty=0))
        self.assertEqual(S['check_delta'](delta,a,b,run)['bytes'],560)
        for odd in ([drop[0],drop[1],drop[-1]],[(1,pred,128)]*3,[(1,start,48)],
                    [(0,pred,128)],[(1,'Game',128)]):
            self.assertRaises(AssertionError,S['difference'],[*odd,last],[last])
        self.assertRaises(AssertionError,S['check_delta'],delta,{**a,'payload':591},b,run)
        run['stop']['miss']=0
        self.assertRaises(AssertionError,S['check_delta'],delta,a,b,run)

    def test_boundaries(self):
        a,b,c,d=(bytes([n])*8 for n in range(4))
        self.assertEqual(S['retained'](a+b+c+d+a+b,a+b+c+a+b),[1,0])
        self.assertEqual(S['retained'](a+b+c+d+a+b,a+b+c+d+a),[0,1])
        for row in (b+c+d,a+d+c,a+c+c,a+c+d,a+b+c+d+d):
            self.assertRaises(AssertionError,S['retained'],a+b+c+d,row)

    def test_recompute(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        if not __debug__: self.skipTest('Assertions required')
        for field in ('check','scope','trace','callback','order','helper','hash','old','timing',
                      'pair','seed','cpu','stage','gc','hot','cold','omit','samples','score','stack',
                      'omitted','moves','watch','observer','payload','groups','guard'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                r=d['runs'][1]
                shadow=r['shadow']['filters_r58']['dispatch']
                if field=='observer': d['observer']['rows'][1]['filters_r58']['sha256']=d['helpers']['fast']
                if field=='payload': d['observer']['rows'][0]['events']['payload']+=1
                if field=='groups': d['groups'][3].clear()
                if field=='guard': d['profiles']['census']['rosters'][0]['events']['sequence']=''
                if field=='omitted': d['boundaries'][1]['omitted'][0]+=1
                if field=='moves': d['boundaries'][1]['trace']['moves'].clear()
                if field=='watch': shadow['watch']['cancelled']+=1
                if field=='check': shadow['start']['checked']-=1
                if field=='scope': shadow['stop']['outside']+=1
                if field=='trace': r['trace']['filters_r58']['dispatch']['shadow']=True
                if field=='callback': shadow['stop']['hit']-=1
                if field=='order': shadow['stop']['order']+=1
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
