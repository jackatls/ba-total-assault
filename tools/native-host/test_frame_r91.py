"""R91 fixed-input, scheduler lifetime and diagnostic partition guards."""
import copy
import ctypes as C
from pathlib import Path
import runpy
import struct
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import native_frame_r91 as F
from audit_control_series import HERE, read

S=runpy.run_path(str(HERE/'summarize-r91.py'))


class FrameTest(unittest.TestCase):
    def test_return_addresses(self):
        for start,stop,prefix,_ in F.SITES:
            for target in (start+100000,start-100000):
                code=F.bridge(start,stop,prefix,target)
                p=len(bytes.fromhex(prefix))
                self.assertEqual(len(code),14)
                self.assertEqual(code[:p],bytes.fromhex(prefix))
                self.assertEqual((code[p],code[p+5]),(0xe8,0xe9))
                self.assertEqual(start+p+5+struct.unpack_from('<i',code,p+1)[0],target)
                self.assertEqual(start+p+10+struct.unpack_from('<i',code,p+6)[0],stop)
                self.assertEqual(code[p+10:],b'\x90'*(4-p))
        with self.assertRaises(struct.error):
            F.bridge(1,2,'',1<<35)

    def test_refuse_unknown(self):
        with self.assertRaisesRegex(ValueError,'unexpected body'):
            F.validate(lambda a,n:bytes(n),123)

    def test_scope_and_restore(self):
        f=F.Frame.__new__(F.Frame)
        f.owner=threading.get_ident()
        f.window=SimpleNamespace(data=[0,0])
        f.mode=0
        a=C.create_string_buffer(b'0123')
        b=C.create_string_buffer(b'abcd')
        f.sites=[(C.addressof(a),b'0123',b'4567'),(C.addressof(b),b'abcd',b'efgh')]
        with patch.object(F,'write_code',lambda pc,data:C.memmove(pc,data,len(data))):
            f.select(1)
            self.assertEqual((a.value,b.value),(b'4567',b'efgh'))
            f.window.data[1]=1
            with self.assertRaises(RuntimeError): f.select(0)
            f.window.data[1]=0
            b.value=b'AAAA'
            with self.assertRaises(RuntimeError): f.select(0)
            self.assertEqual(a.value,b'4567')
            b.value=b'efgh'
            f.select(0)
            self.assertEqual((a.value,b.value),(b'0123',b'abcd'))
            f.owner=-1
            with self.assertRaises(RuntimeError): f.select(1)

    def test_partition(self):
        data=read(HERE/'evidence/r91-frame.json')
        row=data['pilot']['trace'][1]['frame']
        values=S['partition'](row,1)
        self.assertAlmostEqual(values['party']+values['entities'],
                               1000*row['ticks']['entities']/row['frequency'],places=4)
        for group,name,value in [('counts','actors',0),('counts','progress',7199),
                                 ('ticks','party_inside_entities',row['ticks']['entities']+1)]:
            t=copy.deepcopy(row)
            t[group][name]=value
            with self.assertRaises(AssertionError): S['partition'](t,1)

    def test_corrupt_proof(self):
        data=read(HERE/'evidence/r91-frame.json')
        self.assertEqual(S['verify'](data),data['computed'])
        for path in (('eq',0,'frame','frames'),('eq',0,'trace'),('eq',1,'casts'),
                     ('pairs','pair',0,'frame',1,'mode'),('jobs',0,'layers',2,'sha256'),
                     ('search',0,'fitness')):
            d=copy.deepcopy(data)
            row=d
            for key in path[:-1]: row=row[key]
            row[path[-1]]=None
            with self.assertRaises((AssertionError,TypeError,ValueError)): S['verify'](d)


if __name__=='__main__': unittest.main()
