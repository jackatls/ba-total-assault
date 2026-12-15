"""R77 guard, worker, evidence and negative checks."""
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

import native_chains_r77 as C
import clock_chains_r77 as Clock

S=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r77.py')))


class ChainsTest(unittest.TestCase):
    def test_bindings(self):
        for data,diagnostic in [([1,0],False),([0,0],True),([0,0],False)]:
            runtime=SimpleNamespace(mark_window=SimpleNamespace(data=data,diagnostic=diagnostic))
            self.assertRaises(RuntimeError,C.bind_chains,object(),runtime)
        bad=SimpleNamespace(ba_bind_timers69=True,ba_trace54=True)
        self.assertRaises(RuntimeError,C.bind_chains,bad,runtime)
        self.assertRaises(RuntimeError,C.bind_chains,bad,object())

    def test_workers(self):
        pair=runpy.run_path(str(S['HERE']/'pair-chains-r77.py'))
        raw=(S['HERE']/'run-battle.py').read_text('utf8')
        for order in pair['P']['ORDERS']:
            compile(pair['prepare'](raw,order),'pair','exec')
        compile(Clock.prepare((S['HERE']/'native_steps_r54.py').read_text('utf8')),'clock','exec')
        self.assertRaises(AssertionError,Clock.prepare,'')
        self.assertRaises(AssertionError,pair['prepare'],'','ABBA')

    def test_counts(self):
        row=dict(regular=3,late=2,wait=1,first=1,second=1,checked=6,learn=1,end=1,
                 chains=3,longest=3,order=0,different=0)
        self.assertEqual(C.check(row),row)
        for k in ('regular','late','wait','first','second','checked','different'):
            self.assertRaises(ValueError,C.check,dict(row,**{k:row[k]+1}))
        for k,v in [('chains',1),('longest',1),('longest',7),('end',True),('order',-1)]:
            self.assertRaises(ValueError,C.check,dict(row,**{k:v}))

    def test_archive(self):
        d=S['read'](S['EVIDENCE'])
        self.assertEqual(d['computed'],S['verify'](d))

    def test_corruption(self):
        for field in ('order','steps','advance','calls','mode','extra','cold','hot','score',
                      'previous','phase','control','switch','pair','budget','trace','allocation','seed'):
            with self.subTest(field=field):
                d=S['read'](S['EVIDENCE'])
                run=d['runs'][1]['shadow']
                probe=run['steps_r54']['chains']
                if field=='order': probe['counts']['order']+=1
                if field=='steps': run['trace']['digest']=''
                if field=='advance': probe['counts']['late']+=1
                if field=='calls': d['budget'][1]['cost']['late']['calls']-=1
                if field=='mode': probe['shadow']=False
                if field=='extra': d['modes']['10124']['shadow']['timer']['chains']['counts']['different']=1
                if field=='cold': d['jobs'][0]['rows'][0]['warm']=True
                if field=='hot': d['jobs'][0]['rows'][1]['warm']=False
                if field=='score': d['search'][0]['fitness']+=1
                if field=='previous': d['profiles']['stages']['reference'][1]['steps_r54']['sha256']=''
                if field=='phase': d['profiles']['cpu']['rows'][1]['native']+=1
                if field=='control': d['boundaries'][0]['trace']['boundaries']-=1
                if field=='switch': d['budget'][1]['cost']['update']['order']+=1
                if field=='pair': d['pairs'][0]['rows'][1]['arm']='?'
                if field=='budget': d['budget'].pop()
                if field=='trace': d['profiles']['stages']['rosters'][1]['steps_r54']['sha256']=''
                if field=='allocation': d['profiles']['elided'][1]['total']+=1
                if field=='seed': d['eq'][2]['seed']+=1
                self.assertRaises((ValueError,AssertionError),S['verify'],d)


if __name__=='__main__':
    unittest.main()
