"""Guard the timer redesign, classification, fixed replays and independent search."""
import copy
from pathlib import Path
import tempfile
import unittest

import architecture_r87 as arch
import timer_series_r86 as audit
from replay_timer_routes_r87 import ARCHIVE, EVIDENCE, validate
from audit_control_series import HERE, read


class TimerLayout(unittest.TestCase):
    def test_library_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertRaises(ValueError,audit.LIB,root)
            (root/'fast86.dll').touch()
            self.assertEqual(audit.LIB(root,'trace'),root/'trace86.dll')
            (root/'fast87.dll').touch()
            self.assertRaises(ValueError,audit.LIB,root)

    def test_routes(self):
        records=read(ARCHIVE)
        cases=read(EVIDENCE)
        lib=read(HERE/'evidence/r87-timers.json')['lib']['fast']
        validate(records,cases,lib)
        self.assertRaises(ValueError,validate,records[:-1],cases,lib)
        for key in ('inputs','trace','accepted','frames','stage','steps','completed'):
            with self.subTest(key=key):
                bad=copy.deepcopy(records)
                bad[0][key]=None
                self.assertRaises(AssertionError,validate,bad,cases,lib)

    def test_ownership(self):
        # CPU stacks are ordered from innermost to outermost.
        self.assertEqual(arch.classify(['0x131dee0','0x1334a70','0x1403010','0x1400440']),'entity.Aura.Update')
        self.assertEqual(arch.classify(['0x156f7e0','0x1579980','0x1400440']),'passive')
        self.assertEqual(arch.classify([]),'outside_or_unresolved')
        data=read(arch.ARCHIVE)
        timing=read(HERE/'evidence/r87-timers.json')
        self.assertEqual(arch.verify(data,timing),data['computed'])
        data['r87'][1]['total']+=1
        self.assertRaises(AssertionError,arch.verify,data,timing)

    def test_reject_changed_inputs_and_outcomes(self):
        for rev in (86,87):
            e=read(HERE/f'evidence/r{rev}-timers.json')
            self.assertEqual(audit.verify(e,rev),e['computed'])
            cases=[
                (('rev',),0),
                (('lib','fast'),e['lib']['shadow']),
                (('eq',0,'trace'),'0'*64),
                (('eq',0,'final','damage'),-1),
                (('pilot','shadow',1,'timer','chains','repeated86'),0),
                (('pilot','trace',1,'trace','digest'),'0'*64),
                (('pilot','fast',1,'timing_is_diagnostic'),True),
                (('jobs',2,'position'),0),
                (('jobs',0,'rows',1,'total_ms'),0),
                (('jobs',),e['jobs'][:-1]),
                (('pairs',0,'rows',1,'arm'),'B'),
                (('search',0,'checks','events'),'d'*64)]
            if rev==87:
                cases.append((('pilot','shadow',0,'timer','chains','columns87',3),0))
            for keys,value in cases:
                with self.subTest(rev=rev,keys=keys):
                    bad=copy.deepcopy(e)
                    row=bad
                    for k in keys[:-1]: row=row[k]
                    row[keys[-1]]=value
                    self.assertRaises((AssertionError,ValueError),audit.verify,bad,rev)
