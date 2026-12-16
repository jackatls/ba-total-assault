"""Small exhaustive controls for the R90 coverage optimizer."""
from collections import Counter
import random
import unittest

import coverage_r90 as script


class CoverageTest(unittest.TestCase):
    def test_exhaustive(self):
        rng=random.Random(371)
        for width in range(1,8):
            counts=Counter(rng.randrange(1<<width) for _ in range(127))
            got=script.best(counts,width)
            for k,(score,mask) in enumerate(got):
                selected=max((sum(v for m,v in counts.items() if m&s),-s)
                             for s in range(1<<width) if s.bit_count()==k)
                self.assertEqual((score,-mask),selected)

    def test_overlay(self):
        path=['0x131dee0','0x131dee0','0x1334a70','0x1403010','0x1400270']
        data=[('pools59.dll','',path,17),('GameAssembly.dll','',path,1),('x','',[],2)]
        masks,extra=script.measure(data)
        self.assertEqual(extra,dict(root=18,entity=18))
        self.assertEqual([m.bit_count() for m,_ in masks],[0,2,3])
        opt=script.best(dict(masks),len(script.AREAS))
        self.assertEqual(opt[1][0],18)
        self.assertEqual(opt[-1][0],18)
        with self.assertRaises(ValueError): script.best({8:1},3)

    def test_repeat(self):
        first=script.read(script.PATH)
        second=script.read(script.HERE/'evidence/r90-repeat.json')
        self.assertEqual(script.verify(second),second['computed'])
        self.assertNotEqual(first['runs'][15:],second['runs'][15:])
        self.assertEqual(first['computed']['plan'][5]['all'],second['computed']['plan'][5]['all'])

    def test_real_profiles(self):
        data=script.read(script.PATH)
        self.assertEqual(script.verify(data),data['computed'])
        data['runs'][15]['masks'][0][1]+=1
        with self.assertRaises(AssertionError): script.verify(data)
