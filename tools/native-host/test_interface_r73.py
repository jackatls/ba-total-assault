"""R73 Win64 continuations, verification invariants and archive corruption."""
from pathlib import Path
import runpy
import struct
from tempfile import TemporaryDirectory
import unittest

import interface_trace_r73 as T
import native_interface_r73 as H
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r73.py')))


class TestInterfaces(unittest.TestCase):
    def test_distinct_regions(self):
        ordered=sorted(H.SITES)
        self.assertEqual(len(ordered),29)
        for first,second in zip(ordered,ordered[1:]):
            self.assertLess(first[2]+8,second[0])
        self.assertEqual(len(H.GROUP),len(H.SITES))
        with TemporaryDirectory() as folder:
            f=Path(folder)/'instrumented.dll'
            f.write_bytes(b'ba_bind_filters58 ba_filters58 ba_counts73')
            self.assertRaises(ValueError,filters_library,f)

    def test_sites(self):
        for base in (0,0x7ffa70000000):
            for i,(addr,end,continuation,register) in enumerate(H.SITES):
                original=b'\x48\x8b\x15'+bytes(end-addr-3)
                target=base+addr+0x55123
                body=H.dispatch(base,i,original,target)
                self.assertEqual(len(body),end-addr)
                k=body.index(b'\x41\xb8')
                self.assertEqual(struct.unpack_from('<I',body,k+2)[0],i)
                self.assertEqual(body[k+6],0xe8)
                self.assertEqual(base+addr+k+11+struct.unpack_from('<i',body,k+7)[0],target)
                p=k+11+(4 if register=='head' else 0)
                self.assertEqual(body[p],0xe9)
                self.assertEqual(addr+p+5+struct.unpack_from('<i',body,p+1)[0],continuation)
                self.assertRaises(RuntimeError,H.dispatch,base,i,original[:-1],target)
                if i!=28: self.assertRaises(RuntimeError,H.dispatch,base,i,bytes(end-addr),target)

    def test_trace(self):
        source=(S['HERE']/'run-battle.py').read_text('utf8')
        compile(T.prepare(source),'probe','exec')
        for i,(_,_,site,register) in enumerate(H.SITES):
            original=bytes.fromhex('4c8b4008' if i==12 else '488b5008')
            if register=='head': original=bytes.fromhex('488975c090')
            else:
                original+=bytes.fromhex('4c89f9' if register in ('spill','r15')
                                        else '4889f9' if register=='rdi' else '4889f1')
            entry=0xf300000+i*T.STRIDE
            patch,code=T.instrument(i,0,entry,0x10000,original)
            self.assertEqual(site+5+struct.unpack_from('<i',patch,1)[0],entry)
            self.assertEqual(entry+len(code)+struct.unpack_from('<i',code,len(code)-4)[0],site+len(original))
            self.assertTrue(code[:-5].endswith(original))
            self.assertRaises(RuntimeError,T.instrument,i,0,entry,0x10000,bytes(8))

    def test_accounting(self):
        row=dict.fromkeys(H.FIELDS,0)
        row.update(calls=7,outside=2,hit=3,fill=2,variance=1,direct=1,checked=5)
        self.assertEqual(H.check(row,True),row)
        for change in (dict(calls=8),dict(checked=6),dict(hit=2),dict(replace=3),
                       dict(alternate=4),dict(different=1),dict(fill=True)):
            self.assertRaises(ValueError,H.check,{**row,**change},True)
        self.assertRaises(ValueError,H.check,row,False)
        a,b=(1,'first',40),(2,'last',24)
        self.assertEqual(S['difference']([a,b],[a,b]),dict(total=2,bytes=64))
        self.assertRaises(AssertionError,S['difference'],[a,b],[b,a])
        self.assertRaises(ValueError,S['difference'],[a,b],[a])

    def test_balanced(self):
        g=runpy.run_path(str(S['HERE']/'decompose-r73.py'))
        a,b=g['ORDERS']
        self.assertEqual(a[:0:-1],b[1:])
        for order in (a,b):
            for i in range(5):
                self.assertEqual(sorted(order[1+i::5]),list(g['ARMS']))
            compile(g['prepare']((S['HERE']/'run-battle.py').read_text('utf8'),order),'split','exec')

    def test_archive(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        for field in ('checked','alternate','order','calls','record','method','counts','prior','new',
                      'mode','stage','arms','hot','cold','score','delta','allocation','split','profile'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                shadow=d['runs'][1]['shadow']['filters_r58']['interface']['sites']
                call=d['post'][1]['candidate']
                if field=='checked': shadow[0]['checked']-=1
                if field=='alternate': shadow[0]['alternate']=1
                if field=='order': shadow[-1]['order']+=1
                if field=='calls': call['counts'][0]+=1
                if field=='record': call['sha256']=''
                if field=='method': call['methods'][1][1]+=1
                if field=='counts': d['runs'].pop()
                if field=='prior': d['prior_masks'][1].clear()
                if field=='new': d['path_masks'][1].clear()
                if field=='mode': d['modes']['10124']['fast']['info']['frames']+=1
                if field=='stage': d['modes']['2021107']['shadow']['info']['digest']=''
                if field=='arms': d['pairs'][0]['rows'][3]['arm']='?'
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='score': d['search'][0]['fitness']+=1
                if field=='delta': d['profiles']['elided'][2]['total']+=1
                if field=='allocation': d['profiles']['census']['rosters'][0]['events']['sequence']=''
                if field=='split': d['split'][0]['rows'][0]['total_ms']+=1
                if field=='profile': d['profiles']['cpu']['rows'][1]['native']+=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
