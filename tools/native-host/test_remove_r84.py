"""R84 queue transcript and native continuation guards."""
import copy
from pathlib import Path
import runpy
import struct
import threading
import unittest
from unittest.mock import patch

import native_remove_r84 as R
from audit_remove_r84 import analyze

M=runpy.run_path(str(Path(__file__).resolve().with_name('summarize-r84.py')))


class RemovalTest(unittest.TestCase):
    def test_dispatch(self):
        self.assertRaises(ValueError,R.validate,lambda p,n:bytes(n))
        base=0x180000000
        page=base+0x10000000
        def target(p,ins):
            return p+len(ins)+struct.unpack('<i',ins[-4:])[0]
        for i,pc in enumerate(R.OPEN):
            at=page+128+160*i
            code,site=R.gate(base,i,at,42)
            self.assertEqual(len(site),10)
            self.assertEqual(target(base+pc,site[:5]),at)
            self.assertEqual(target(base+pc+5,site[5:]),at+32)
            self.assertEqual(code[8:12],struct.pack('<I',i))
            j=32
            if i==0:
                self.assertEqual(code[j:j+4],bytes.fromhex('48897dd8'))
                j+=4
            for status,addr in [(2,R.NEXT[i]),(1,R.CLEAR[i])]:
                self.assertEqual(code[j:j+5],bytes([0x83,0xf8,status,0x0f,0x84]))
                self.assertEqual(target(at+j,code[j:j+9]),base+addr)
                j+=9
            self.assertEqual(target(at+j,code[j:j+7]),base+R.ENUM)
            self.assertEqual(target(at+j+10,code[j+10:]),base+pc+10)
            self.assertLessEqual(len(code),96)

    def test_activation(self):
        obj=R.RemovalWindow.__new__(R.RemovalWindow)
        obj.thread=threading.get_ident()
        obj.mode='classic'
        obj.active=False
        obj.diagnostic=False
        obj.variant='fast'
        obj.edits=[(7,b'AB',b'CD')]
        with patch.object(R.C,'string_at',side_effect=lambda *_:b'AB' if obj.mode=='classic' else b'CD'),patch.object(R,'write_code') as write:
            obj.select('full')
            obj.begin()
            self.assertRaises(RuntimeError,obj.select,'classic')
            self.assertEqual(obj.finish(None),dict(mode='full',variant='fast'))
            obj.select('classic')
            self.assertEqual(write.call_count,2)
            self.assertRaises(ValueError,obj.select,'missing')
        with patch.object(R.C,'string_at',return_value=b'bad'):
            self.assertRaises(RuntimeError,obj.begin)
        obj.thread=-1
        self.assertRaises(RuntimeError,obj.begin)

    def test_records(self):
        def pack(rows):
            return b''.join(struct.pack('<4I',*t) for t in rows)
        rows=[]
        for lane in range(6):
            rows.extend([(0,lane,2,0xffffffff),(1,lane,42,1),(1,lane,42,0),(2,lane,0,0)])
        result=analyze(pack(rows),1)
        self.assertEqual(result['ids'],[2]*6)
        self.assertEqual(result['misses'],[1]*6)
        for invalid in (rows[:-1],rows[1:],rows+rows,rows[:3]+[(2,0,0,1)]+rows[4:],
                        [rows[0],(1,0,2,2)]+rows[2:],rows[:3]+[(2,0,1,0)]+rows[4:]):
            self.assertRaises(ValueError,analyze,pack(invalid),1)
        self.assertRaises(ValueError,analyze,b'x',0)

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
            (('extra','pilots',0,'ids',0),0),
            (('extra','pilots',1,'rows',0,'sha256'),'0'*64),
            (('extra','extra','609','states',1,'trace'),'c'*64),
            (('extra','extra','1007','states',0,'final','battle','CurrentFrame'),1),
            (('extra','extra','8','queues','rows',1,'walked'),0),
            (('lib','fast'),e['lib']['trace']),
            (('pilot','trace',0,'queue','walked'),0),
            (('pilot','fast',1,'timing_is_diagnostic'),True),
            (('profiles','old',0,'paths'),'d'*64),
            (('allocations',1,'current','boxes'),10),
            (('clock',1,'calls'),7199),
            (('pairs',0,'rows',1,'arm'),'B'),
            (('pairs',1,'queues',0,'mode'),'classic'),
            (('jobs',0,'reads','sites'),2),
            (('jobs',0,'queues',2,'mode'),'classic'),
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
