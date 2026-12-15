"""Diagnostic inclusive cost of the target sort at the caller, both orders."""
import argparse
from collections import Counter
import ctypes as C
import gzip
import hashlib
from pathlib import Path
import runpy
import shutil
import statistics
import struct
import subprocess
import sys

from audit_control_series import HERE,digest,read
import target_trace_r76 as Trace

ORDER='CDDC'
REPEAT=5


class Recorder(Trace.Recorder):
    def __init__(self,runtime):
        super().__init__(runtime,'clock76.dll')

    def finish(self,path):
        super().finish(path)
        hz=C.c_int64()
        assert C.windll.kernel32.QueryPerformanceFrequency(C.byref(hz)) and hz.value>0
        (path/'frequency.txt').write_text(str(hz.value),encoding='ascii')


def run(root,previous):
    assert digest(previous)==read(HERE/'evidence/r75-passive.json')['helpers']['fast']
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](4)
    dest=root/'budget76'
    dest.mkdir()
    subprocess.run([root.parent/'native-build-tools/ziglang/zig.exe','cc','-O2','-Wall','-Wextra',
                    '-Werror','-target','x86_64-windows-gnu','-shared',HERE/'clock-target-r76.c',
                    '-o',root/'clock76.dll'],check=True)
    for f in HERE.glob('*.py'): shutil.copyfile(f,dest/f.name)
    main=dest/'run-battle.py'
    code=Trace.prepare(main.read_text(encoding='utf8'))
    main.write_bytes(code.replace('from target_trace_r76 import Recorder',
                                  'from clock_target_r76 import Recorder').encode())
    for i,arm in enumerate(ORDER):
        folder=dest/f'{i}-{arm}'
        lib=previous if arm=='C' else root/'live/filters58.dll'
        cmd=read(root.parent/'r67-combined/0-0-C.command.json')
        cmd[:3]=[sys.executable,'-B',str(main)]
        for flag,value in [('--experimental-filters-r58',lib),('--experimental-steps-r54',root/'live/steps54.dll'),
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
            p=root/'budget76'/f'{i}-{arm}'/f'run-{j+1:03}'
            r=read(p/'report.json')
            assert r['completed'] and r['timing_is_diagnostic'] and r['worker_affinity_mask']==16
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            raw=gzip.decompress((p/'target76.bin.gz').read_bytes())
            counts,ticks=Counter(),Counter()
            for n,cost in struct.iter_unpack('<II',raw):
                counts[n]+=1
                ticks[n]+=cost
            rows.append(dict(arm=arm,token=token(p,r),warm=r['reused_data'],library=r['filters_r58'],
                             timer=r['steps_r54'],hz=int((p/'frequency.txt').read_text('ascii')),
                             report=digest(p/'report.json'),sha256=hashlib.sha256(raw).hexdigest(),
                             sizes=[[n,counts[n],ticks[n]] for n in sorted(counts)]))
    return rows


def verify(data,post):
    times={'C':[],'D':[]}
    cold=[]
    rows=data['budget']
    assert len(rows)==REPEAT*len(ORDER)
    for i,r in enumerate(rows):
        arm=ORDER[i//REPEAT]
        ref=data['post'][0]['reference' if arm=='C' else 'candidate']
        assert r['arm']==arm and r['warm']==(i%REPEAT!=0) and r['hz']==rows[0]['hz']>0
        assert all(r[k]==ref[k] for k in ('token','library','timer'))
        assert len(bytes.fromhex(r['sha256']))==32
        assert [x[:2] for x in r['sizes']]==[x[:2] for x in rows[0]['sizes']]
        assert all(n>=0 and count>0 and cost>=0 for n,count,cost in r['sizes'])
        assert sum(count for _,count,_ in r['sizes'])==post[0]['calls']
        assert sum(n*count for n,count,_ in r['sizes'])==post[0]['items']
        ms=sum(cost for _,_,cost in r['sizes'])*1000/r['hz']
        assert ms>0
        (times[arm] if r['warm'] else cold).append(ms)
    return dict(cold=cold,warm={arm:statistics.median(values) for arm,values in times.items()})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--previous',type=Path)
    if not __debug__: parser.error('Assertions required')
    opts=parser.parse_args()
    root=opts.root.resolve(strict=True)
    run(root,opts.previous or root.parent/'r75-passive/live/filters58.dll')
