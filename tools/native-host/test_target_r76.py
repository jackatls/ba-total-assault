"""Negative checks for the R76 target experiment and audit."""
from pathlib import Path
import runpy
import struct
from tempfile import TemporaryDirectory
import unittest

import native_target_r76 as P
import target_trace_r76 as T
from update_r40 import filters_library

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r76.py')))


class TestTarget(unittest.TestCase):
    def test_diagnostic_selection(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'observation.dll'
            for symbol in (b'ba_only_census76',b'ba_counts76',b'ba_counts75'):
                f.write_bytes(b'ba_bind_filters58 ba_filters58 ba_predicate75 ba_target76 '+symbol)
                self.assertRaises(ValueError,filters_library,f)

    def test_sites(self):
        base=0x7ffa80000000
        self.assertEqual(T.SITE,P.SITES[1][0])
        for a,end in P.SITES:
            raw=P.relative_call(base+a,base+end)
            self.assertEqual(len(raw),5)
            self.assertEqual(a+5+struct.unpack_from('<i',raw,1)[0],end)
        source=(S['HERE']/'run-battle.py').read_text('utf8')
        compile(T.prepare(source),'return-stream','exec')
        pair=runpy.run_path(str(S['HERE']/'pair-target-r76.py'))
        for order in pair['P']['ORDERS']:
            compile(pair['prepare'](source,order),'switch','exec')

    def test_counts(self):
        row=dict(calls=8,outside=1,other=2,cold=1,one=1,many=3,checked=4,different=0,order=0,items=11)
        P.validate(row,True)
        for field in ('calls','outside','other','cold','one','many','checked','different'):
            self.assertRaises(ValueError,P.validate,{**row,field:row[field]+1},True)
        self.assertRaises(ValueError,P.validate,row,False)
        for n in (0,6,50,True):
            self.assertRaises(ValueError,P.validate,dict(row,items=n),True)
        self.assertRaises(ValueError,P.validate,dict(row,order=-1),True)
        raw=struct.pack('<8I',2,4,8,9,2,5,9,8)
        self.assertEqual(T.counts(raw),[1,2,1])
        self.assertRaises(AssertionError,T.counts,raw[:-4])

    def test_frames(self):
        x=(4,'kept',40)
        y=(5,'unchanged',24)
        for a,b in (([x,y],[y,x]),([x],[x,y]),([(3,'System.Boolean',18)],[]),
                    ([(7201,*S['LAYERS'][0])],[])):
            self.assertRaises(AssertionError,S['deleted'],a,b)
        items=[(5,*S['LAYERS'][i]) for i in [0,1]]
        delta=S['deleted']([x,*items,y],[x,y])
        base=dict(frames=7200,total=4,payload=64+sum(a[2] for a in items))
        end=dict(frames=7200,total=2,payload=64)
        work=dict(checked=1)
        self.assertEqual(S['check_delta'](delta,base,end,work)['count'],2)
        self.assertRaises(AssertionError,S['check_delta'],delta,base,end,dict(work,checked=0))

    def test_archive(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        for field in ('hot','cold','check','order','operator','read','score','sequence','extra','subset',
                      'observer','bytes','pairs','return','profile','activation','timestamp','budget'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                probe=d['runs'][1]['shadow']['filters_r58']['target']['counts']
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='check': probe['checked']+=1
                if field=='order': probe['order']+=1
                if field=='operator': probe['many']+=1
                if field=='read': probe['items']-=1
                if field=='score': d['search'][0]['fitness']+=1
                if field=='sequence': d['post'][2]['candidate']['sha256']=''
                if field=='extra': d['modes']['2021107']['shadow']['info']['digest']=''
                if field=='subset': d['post'].pop()
                if field=='observer': d['observer']['rows'][0]['delta']['sha256']=''
                if field=='bytes': d['observer']['rows'][0]['events']['payload']+=1
                if field=='pairs': d['pairs'][0]['rows'][1]['arm']='?'
                if field=='return': d['post'][1]['candidate']['counts'][1]+=1
                if field=='profile': d['profiles']['cpu']['rows'][1]['native']+=1
                if field=='activation': d['runs'][1]['trace']['filters_r58']['target']['shadow']=True
                if field=='timestamp': d['post'][0]['reference']['frames']-=1
                if field=='budget': d['budget'][1]['sizes'][0][1]+=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
