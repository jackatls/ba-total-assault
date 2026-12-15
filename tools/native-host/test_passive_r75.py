"""Negative checks for the R75 native passive experiment and audit."""
from pathlib import Path
import runpy
import struct
from tempfile import TemporaryDirectory
import unittest

import native_passive_r75 as P
import passive_trace_r75 as T
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r75.py')))


class TestPassive(unittest.TestCase):
    def test_diagnostic_selection(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'observation.dll'
            for symbol in (b'ba_only_census75',b'ba_counts75',b'ba_condition_counts68'):
                f.write_bytes(b'ba_bind_filters58 ba_filters58 ba_predicate75 '+symbol)
                self.assertRaises(ValueError,filters_library,f)

    def test_sites(self):
        base=0x7ffa80000000
        for i,(a,end) in enumerate(P.SITES):
            self.assertEqual(end,T.SITES[i])
            target=base+0xf100000
            raw=P.dispatch(base,i,target)
            self.assertEqual(len(raw),end-a)
            self.assertEqual(a+base+5+struct.unpack_from('<i',raw,1)[0],target)
            k=5
            if i==0:
                self.assertEqual(raw[5:9],bytes.fromhex('85c00f84'))
                self.assertEqual(a+13+struct.unpack_from('<i',raw,9)[0],0x12db44f)
                k=13
            self.assertEqual(raw[k],0xe9)
            self.assertEqual(a+k+5+struct.unpack_from('<i',raw,k+1)[0],end)
            original=T.EXPECTED[i]
            patch,code=T.instrument(i,base,target,0x12345000,original)
            self.assertEqual(base+end+5+struct.unpack_from('<i',patch,1)[0],target)
            self.assertEqual(target+len(code)+struct.unpack_from('<i',code,len(code)-4)[0],
                             base+end+len(original))
            self.assertTrue(code[:-5].endswith(original))
            self.assertRaises(RuntimeError,T.instrument,i,base,target,1,original[:-1])
        source=(S['HERE']/'run-battle.py').read_text('utf8')
        compile(T.prepare(source),'return-stream','exec')
        pair=runpy.run_path(str(S['HERE']/'pair-passive-r75.py'))
        for order in (*pair['P']['ORDERS'],*S['SPLIT']['ORDERS']):
            compile(pair['prepare'](source,order),'switch','exec')
        for order in pair['P']['ORDERS']:
            compile(pair['prepare_legacy'](source,order),'boxed','exec')

    def test_counts(self):
        row=dict(watch=10,keep=1,local=9,calls=6,other=2,single=2,logical=2,skipped=1,
                 reads=5,positive=3,checked=4,different=0,order=0)
        P.validate(row,True)
        for field in ('watch','keep','local','calls','other','single','logical',
                      'skipped','reads','checked','different'):
            self.assertRaises(ValueError,P.validate,{**row,field:row[field]+1},True)
        self.assertRaises(ValueError,P.validate,row,False)
        self.assertRaises(ValueError,P.validate,dict(row,positive=5),True)
        self.assertRaises(ValueError,P.validate,dict(row,reads=True),True)
        self.assertRaises(ValueError,P.validate,dict(row,order=-1),True)

    def test_frames(self):
        x=(4,'kept',40)
        y=(5,'unchanged',24)
        for a,b in (([x,y],[y,x]),([x],[x,y]),([(3,'System.Boolean',18)],[]),
                    ([(7201,'System.Diagnostics.Stopwatch',40)],[])):
            self.assertRaises(AssertionError,S['deleted'],a,b)
        items=[(5,*S['LAYERS'][i]) for i in [0,1,2,2,3,4]]
        delta=S['deleted']([x,*items,y],[x,y])
        base=dict(frames=7200,total=8,payload=64+sum(a[2] for a in items))
        end=dict(frames=7200,total=2,payload=64)
        work=dict(checked=1,single=1,reads=1,local=1)
        self.assertEqual(S['check_delta'](delta,base,end,work)['count'],6)
        self.assertRaises(AssertionError,S['check_delta'],delta,base,end,dict(work,local=0))

    def test_archive(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        for field in ('hot','cold','watch','order','operator','read','score','sequence','extra','subset',
                      'observer','bytes','pairs','legacy','split','return','profile','activation','timestamp'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                probe=d['runs'][1]['shadow']['filters_r58']['passive']['counts']
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='watch': probe['keep']+=1
                if field=='order': probe['order']+=1
                if field=='operator': probe['logical']+=1
                if field=='read': probe['reads']-=1
                if field=='score': d['search'][0]['fitness']+=1
                if field=='sequence': d['post'][2]['candidate']['sha256']=''
                if field=='extra': d['modes']['2021107']['shadow']['info']['digest']=''
                if field=='subset': d['post'].pop()
                if field=='observer': d['observer']['rows'][0]['delta']['sha256']=''
                if field=='bytes': d['observer']['rows'][0]['events']['payload']+=1
                if field=='pairs': d['pairs'][0]['rows'][1]['arm']='?'
                if field=='legacy': d['legacy']=d['pairs']
                if field=='split': d['split'][1]['rows'][2]['arm']='?'
                if field=='return': d['post'][1]['candidate']['counts'][1]+=1
                if field=='profile': d['profiles']['cpu']['rows'][1]['native']+=1
                if field=='activation': d['runs'][1]['trace']['filters_r58']['passive']['shadow']=True
                if field=='timestamp': d['post'][0]['reference']['frames']-=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
