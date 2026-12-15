"""R74 selection, accounting and cross-worker regression checks."""
from pathlib import Path
import runpy
import struct
from types import SimpleNamespace
import unittest

import native_interface_r73 as H

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r74.py')))


class TestCenter(unittest.TestCase):
    def test_select(self):
        self.assertEqual([j for j,g in enumerate(H.GROUP) if not g],list(range(4)))
        self.assertEqual(H.select(SimpleNamespace(ba_center74=1)),(H.SITES[:4],1))
        self.assertEqual(H.select(SimpleNamespace(ba_interface73=2)),(H.SITES,2))
        self.assertRaises(RuntimeError,H.select,SimpleNamespace())
        self.assertRaises(RuntimeError,H.select,SimpleNamespace(ba_interface73=2,ba_center74=1))
        for n in (0,3,5,28,30):
            self.assertRaises(ValueError,H.report,None,n)
        self.assertEqual(len(H.report(lambda buf,n: int(n==4*len(H.FIELDS)),4)['sites']),4)

    def test_reads(self):
        g=S['G']
        source=(S['HERE']/'run-battle.py').read_text('utf8')
        compile(g.prepare(source),'probe','exec')
        for rva in g.SITES:
            addr=0x7ffea0000000+rva
            place=0x7ffeb0000000
            patch,code=g.count_site(addr,place,0x10000,1234)
            self.assertEqual(len(patch),9)
            self.assertEqual(addr+77+struct.unpack_from('<i',patch,1)[0],place)
            self.assertEqual(code[-14:-9],g.BRANCH[:5])
            self.assertEqual(place+len(code)-5+struct.unpack_from('<i',code,len(code)-9)[0],addr+288)
            self.assertEqual(place+len(code)+struct.unpack_from('<i',code,len(code)-4)[0],addr+81)
            self.assertRaises(ValueError,g.fingerprint,rva,bytes(298))

    def test_archive(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        for field in ('checked','alternate','order','calls','record','method','counts','prior','new',
                      'mode','stage','arms','hot','cold','score','delta','allocation','correlated',
                      'profile','size','common','read','phase','worker'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                shadow=d['runs'][1]['shadow']['filters_r58']['interface']['sites']
                call=d['post'][1]['candidate']
                if field=='read': d['reads']['runs'][1]['counts'][0][0]-=1
                if field=='phase': d['reads']['samples'][1]['rest']+=1
                if field=='worker': d['reads']['runs'][1]['warm']=False
                if field=='checked': shadow[0]['checked']-=1
                if field=='alternate': shadow[0]['alternate']=1
                if field=='order': shadow[-1]['order']+=1
                if field=='calls': call['counts'][0]+=1
                if field=='record': call['sha256']=''
                if field=='method': call['methods'][1][1]+=1
                if field=='counts': d['runs'].pop()
                if field=='prior': d['study']=''
                if field=='size': shadow.append(shadow[-1].copy())
                if field=='common':
                    for arm in ('shadow','trace'):
                        d['runs'][1][arm]['filters_r58']['interface']['sites'][3]['order']+=1
                if field=='new': d['path_masks'][1].clear()
                if field=='mode': d['modes']['10124']['fast']['info']['frames']+=1
                if field=='stage': d['modes']['2021107']['shadow']['info']['digest']=''
                if field=='arms': d['pairs'][0]['rows'][3]['arm']='?'
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='score': d['search'][0]['fitness']+=1
                if field=='delta': d['profiles']['elided'][2]['total']+=1
                if field=='allocation': d['profiles']['census']['rosters'][0]['events']['sequence']=''
                if field=='correlated':
                    for arm in ('reference','candidate'):
                        row=d['post'][1][arm]
                        lane=next(m for m in row['methods'] if m[0]>=4)
                        lane[-1]+=1
                        row['counts'][lane[0]]+=1
                if field=='profile': d['profiles']['cpu']['rows'][1]['native']+=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
