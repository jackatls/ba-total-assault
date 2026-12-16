"""R85 lookup and native continuation guards."""
import copy
from pathlib import Path
import runpy
import struct
import threading
import unittest
from unittest.mock import patch

import native_keys_r85 as R

M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r85.py')))


class SkillQueryTest(unittest.TestCase):
    def test_dispatch(self):
        self.assertRaises(ValueError,R.validate,lambda p,n:bytes(n))
        base=0x180000000
        page=base+0x10000000
        def target(p,ins):
            return p+len(ins)+struct.unpack('<i',ins[-4:])[0]
        for i,pc in enumerate(R.OPEN):
            at=page+128+64*i
            code,site=R.gate(base,i,at,42)
            self.assertEqual(len(site),10)
            self.assertEqual(target(base+pc,site[:5]),at)
            self.assertEqual(target(base+pc+5,site[5:]),at+32)
            self.assertEqual(code[32:38],bytes.fromhex('4883f8010f86' if i<4 else '4883f8ff0f85'))
            self.assertEqual(target(at+32,code[32:42]),base+R.RETURN[i])
            self.assertEqual(code[-15:-5],R.HEAD[i])
            if i<3: self.assertEqual(code[42:45],bytes.fromhex('4889c1'))
            self.assertEqual(target(at+len(code)-5,code[-5:]),base+pc+10)
            self.assertLessEqual(len(code),64)

    def test_activation(self):
        obj=R.QueryWindow.__new__(R.QueryWindow)
        obj.thread=threading.get_ident()
        obj.mode='classic'
        obj.active=False
        obj.diagnostic=False
        obj.variant='fast'
        obj.edits=[(7,b'AB',b'CD')]
        with patch.object(R.C,'string_at',side_effect=lambda *_:b'AB' if obj.mode=='classic' else b'CD'),patch('native_remove_r84.write_code') as write:
            obj.select('full')
            obj.begin()
            self.assertRaises(RuntimeError,obj.select,'classic')
            self.assertEqual(obj.finish(),dict(mode='full',variant='fast'))
            obj.select('classic')
            self.assertEqual(write.call_count,2)
            self.assertRaises(ValueError,obj.select,'missing')
        with patch.object(R.C,'string_at',return_value=b'bad'):
            self.assertRaises(RuntimeError,obj.begin)
        obj.thread=-1
        self.assertRaises(RuntimeError,obj.begin)

    def test_worker(self):
        src=(M['HERE']/'run-battle.py').read_text('utf8')
        for order in M['PAIR']['P']['ORDERS']:
            compile(M['PAIR']['prepare'](src,order),'worker','exec')

    def test_archive(self):
        e=M['read'](M['EVIDENCE'])
        self.assertEqual(M['verify'](e),e['computed'])
        for keys,value in [
            (('eq',0,'trace'),'a'*64),
            (('eq',1,'accepted'),'b'*64),
            (('eq',3,'final','battle','CurrentFrame'),1),
            (('extra','pilots',0,'checked'),0),
            (('extra','pilots',1,'mismatches'),1),
            (('extra','extra','609','states',0,'trace'),'c'*64),
            (('extra','extra','1007','states',0,'final','battle','CurrentFrame'),1),
            (('extra','extra','8','queries','found'),0),
            (('lib','fast'),e['lib']['shadow']),
            (('pilot','shadow',0,'query','checked'),0),
            (('pilot','fast',1,'timing_is_diagnostic'),True),
            (('profiles','old',0,'paths'),'d'*64),
            (('allocations',1,'current','keys'),10),
            (('pairs',0,'rows',1,'arm'),'B'),
            (('pairs',1,'queries',0,'mode'),'classic'),
            (('jobs',0,'reads','sites'),2),
            (('jobs',0,'queries',2,'mode'),'classic'),
            (('jobs',0,'rows',1,'total_ms'),0),
            (('jobs',2,'position'),0),
            (('jobs',),e['jobs'][:-1]),
            (('extra','search',1,'checks','states'),'0'*64),
            (('search',0,'checks','events'),'d'*64),
            (('search',0,'valid'),None)]:
            with self.subTest(keys=keys):
                variant=copy.deepcopy(e)
                row=variant
                for k in keys[:-1]: row=row[k]
                row[keys[-1]]=value
                self.assertRaises((AssertionError,ValueError),M['verify'],variant)
