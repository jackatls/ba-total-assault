"""Keep the recorded corpus honest about the limits of the tests."""
import copy
import unittest
from unittest.mock import patch

from absent_data_r85 import read_key
from record_cost_axis_r85 import mulligan
import replay_boss_routes_r85 as R
import verify_boss_routes_r85 as V


class BossRouteTest(unittest.TestCase):
    def test_corpus(self):
        data=V.read(V.EVIDENCE)
        self.assertEqual(V.verify(data),data['computed'])
        for keys,value in [
                (('openings',0,'accepted'),[]),
                (('openings',0,'runs','fast','trace'),'0'*64),
                (('openings',1,'runs','native','inputs'),'f'*64),
                (('openings',2,'plan','steps',0,'nativeInput','IsIgnoreCoolTime'),True),
                (('openings',4,'trace','count'),1),
                (('openings',5,'accepted',0,'actual','characterId'),'0'),
                (('excerpts',1,'trace','opening'),[]),
                (('excerpts',0,'source','page'),2),
                (('excerpts',2,'source','observations',0,1),'0.0'),
                (('excerpts',3,'runs','native','helper'),'a'*64),
                (('failed',0,'exit_hex'),'0x0'),
                (('unresolved','queries'),[]),
                (('prefix','completed'),True),
                (('prefix','trace','frames'),301),
                (('excerpts',),data['excerpts'][:-1])]:
            with self.subTest(keys=keys):
                bad=copy.deepcopy(data)
                node=bad
                for k in keys[:-1]: node=node[k]
                node[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),V.verify,bad)

    def test_retained(self):
        data=V.read(V.EVIDENCE)
        rows=V.read(R.ARCHIVE)
        R.validate(rows,data)
        self.assertRaises(ValueError,R.validate,rows[:-1],data)
        for field,value in [('inputs','b'*64),('trace','a'*64),('completed',False),('accepted',[])]:
            self.assertRaises(AssertionError,R.validate,[dict(rows[0],**{field:value}),*rows[1:]],data)

    def test_absent_rows_are_explicit(self):
        response=dict(ok=True,result=dict(found=False,type=None,key='Example',
                                          source='original SkillLogicDAORepository.TryGetValue'))
        request=dict(method='runtimedata',args=['probeSkillLogic',dict(key='Example')])
        src=dict(nativeFound=False,nativeKey='Example')
        with patch('absent_data_r85.read',side_effect=[response,request]):
            self.assertEqual(read_key('req','resp',src),'Example')
        with patch('absent_data_r85.read',return_value=response):
            self.assertRaises(AssertionError,read_key,'req','resp',dict(src,nativeKey='Other'))
        response['result']['found']=True
        with patch('absent_data_r85.read',return_value=response):
            self.assertRaises(AssertionError,read_key,'req','resp',src)

    def test_mulligan(self):
        def node(i,fields):
            return dict(id=i,fields=[dict(name=k,value=v) for k,v in fields.items()])
        def ref(i): return {'$ref':i}
        f=dict(nodes=[
            node(0,{'<StageId>k__BackingField':dict(hex='0800000000000000',type='System.Int64, mscorlib'),
                    '<LeftTeam>k__BackingField':ref(1)}),
            node(1,{'<SkillCardHand>k__BackingField':None,'<SkillCardMulliganCharacterIds>k__BackingField':ref(2)}),
            node(2,{'_items':ref(3),'_size':dict(hex='00000000')}),
            dict(id=3,type='System.Int64[], mscorlib',items=[])])
        ids=['3','2','1']
        for seq in (ids[:-1],['1','1','1'],['1','2','4']):
            self.assertRaises(AssertionError,mulligan,copy.deepcopy(f),'8',seq,ids)
        data=mulligan(f,'8',ids,ids)
        self.assertEqual([int.from_bytes(bytes.fromhex(i['hex']),'little') for i in data['nodes'][3]['items']],[3,2,1])
        self.assertRaises(AssertionError,mulligan,data,'8',ids,ids)
