"""Separate R54 traversal cost and resumption order. No official timings."""
import argparse
import ctypes as C
import json
from pathlib import Path
import runpy
import shutil
import statistics
import subprocess
import sys

from audit_control_series import HERE,digest,read
import interface_trace_r73 as Trace

ORDER='CDDC'
REPEAT=5
FIELDS=('calls','range','done','resume','ticks','bad','order')


def instrument(runtime,lib,base):
    clock=C.CDLL(str(Path(__file__).resolve().parent.parent/'clock77.dll'))
    p=C.c_void_p
    fn=clock.init_clock77
    fn.argtypes,fn.restype=[p]*3,C.c_int
    assert fn(base,C.cast(lib.ba_update54,p),C.cast(lib.ba_late54,p))
    runtime.clock77=clock
    return (clock.regular77,clock.late77)


def prepare(source):
    anchor='    for i,(_,_,_,site,name,_) in enumerate(FUNCTIONS):'
    target='code=jump(C.cast(getattr(lib,name),P).value)'
    assert source.count(anchor)==source.count(target)==1
    source=source.replace(anchor,'    from clock_chains_r77 import instrument\n'
                          '    functions=instrument(runtime,lib,base)\n'+anchor)
    return source.replace(target,'code=jump(C.cast(functions[i],P).value)')


class Recorder:
    def __init__(self,runtime):
        self.fn=runtime.clock77.read_clock77
        self.fn.argtypes,self.fn.restype=[C.POINTER(C.c_uint64),C.c_uint],C.c_int
        self.data=(C.c_uint64*(2*len(FIELDS)))()

    def begin(self):
        assert self.fn(self.data,len(self.data))

    def finish(self,path):
        hz=C.c_int64()
        assert C.windll.kernel32.QueryPerformanceFrequency(C.byref(hz)) and hz.value>0
        assert self.fn(self.data,len(self.data))
        report=dict(hz=hz.value)
        width=len(FIELDS)
        for i,key in enumerate(('update','late')):
            row=dict(zip(FIELDS,self.data[i*width:(i+1)*width],strict=True))
            assert row['calls'] and row['ticks'] and not row['bad']
            report[key]=row
        (path/'step-cost.json').write_text(json.dumps(report),encoding='ascii')


def run(root,previous):
    assert digest(previous)==read(HERE/'evidence/r69-timers.json')['helpers']['fast']
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](4)
    dest=root/'budget77'
    dest.mkdir()
    subprocess.run([root.parent/'native-build-tools/ziglang/zig.exe','cc','-O2','-Wall','-Wextra',
                    '-Werror','-target','x86_64-windows-gnu','-shared',HERE/'clock-chains-r77.c',
                    '-o',root/'clock77.dll'],check=True)
    for f in HERE.glob('*.py'): shutil.copyfile(f,dest/f.name)
    main=dest/'run-battle.py'
    code=Trace.prepare(main.read_text(encoding='utf8'))
    main.write_bytes(code.replace('from interface_trace_r73 import Recorder',
                                  'from clock_chains_r77 import Recorder').encode())
    steps=dest/'native_steps_r54.py'
    steps.write_bytes(prepare(steps.read_text('utf8')).encode())
    for i,arm in enumerate(ORDER):
        folder=dest/f'{i}-{arm}'
        lib=previous if arm=='C' else root/'live/steps54.dll'
        cmd=read(root.parent/'r67-combined/0-0-C.command.json')
        cmd[:3]=[sys.executable,'-B',str(main)]
        for flag,value in [('--experimental-filters-r58',root/'live/filters58.dll'),('--experimental-steps-r54',lib),
                           ('--engine','native-profile'),('--output',folder),('--repeat',REPEAT)]:
            cmd[cmd.index(flag)+1]=str(value)
        b['save'](folder.with_suffix('.command.json'),cmd)
        with folder.with_suffix('.log').open('xb') as f:
            subprocess.run(cmd,check=True,stdout=f,stderr=subprocess.STDOUT)
        print(i,arm,flush=True)


def gather(root,token):
    rows=[]
    for i,arm in enumerate(ORDER):
        for j in range(REPEAT):
            p=root/'budget77'/f'{i}-{arm}'/f'run-{j+1:03}'
            r=read(p/'report.json')
            assert r['completed'] and r['timing_is_diagnostic'] and r['worker_affinity_mask']==16
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            rows.append(dict(arm=arm,token=token(p,r),warm=r['reused_data'],library=r['filters_r58'],
                             timer=r['steps_r54'],report=digest(p/'report.json'),cost=read(p/'step-cost.json')))
    return rows


def verify(data,filters,control):
    rows=data['budget']
    assert len(rows)==len(ORDER)*REPEAT
    warm={'C':[],'D':[]}
    cold=[]
    for i,row in enumerate(rows):
        arm=ORDER[i//REPEAT]
        assert row['arm']==arm and row['warm']==(i%REPEAT!=0)
        assert row['library']==filters and row['token']==data['runs'][0]['shadow']['token']
        assert row['timer']==(control if arm=='C' else dict(sha256=data['helpers']['fast'],diagnostic=False))
        hz=row['cost']['hz']
        assert hz==rows[0]['cost']['hz']>0
        durations=[]
        ref=rows[1 if row['warm'] else 0]['cost']
        for name in ('update','late'):
            v=row['cost'][name]
            assert set(v)==set(FIELDS) and all(type(x) is int and x>=0 for x in v.values())
            assert v['ticks'] and v['order'] and not v['bad']
            assert v['calls']==v['done']+v['resume'] and v['range']>0
            assert all(v[k]==ref[name][k] for k in FIELDS if k!='ticks')
            # Each unhandled index is consumed by one native continuation.
            baseline=data['runs'][1 if row['warm'] else 0]['shadow']['trace']['steps'][name]
            assert v['done']==data['eq'][0]['frames']+int(name=='update')
            assert v['range']+v['resume']==baseline['read']
            assert v['resume']==baseline['complete']+baseline['unhandled']+baseline['native_post']
            durations.append(v['ticks']*1000/hz)
        (warm[arm] if row['warm'] else cold).append([*durations,sum(durations)])
    return dict(cold=cold,warm={arm:list(map(statistics.median,zip(*samples))) for arm,samples in warm.items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--previous',type=Path)
    if not __debug__: parser.error('Assertions required')
    opts=parser.parse_args()
    root=opts.root.resolve(strict=True)
    run(root,opts.previous or root.parent/'r76-target/live/steps54.dll')
