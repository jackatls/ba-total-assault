"""Standalone R79 clock build. Do not mix these runs with whole-battle measurements."""
import ctypes as C
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics
import subprocess
import sys

from audit_control_series import HERE,read,digest
from native_keys_r66 import edge
from native_sets_r79 import SITES
from native_update import P,write_code

RUN=runpy.run_path(str(HERE/'run-sets-r79.py'))
B=RUN['B']
ORDER='ABC'+'ABCCBA'*3
KINDS=('u32','u64')


class Clock:
    def __init__(self,runtime,root):
        self.actions=iter(ORDER)
        self.window=runtime.mark_window
        self.base=base=runtime.dll._handle
        lib=self.lib=C.CDLL(str(root/'clock.dll'))
        lib.choose79.argtypes,lib.choose79.restype=[P,P],C.c_int
        lib.snapshot79.argtypes,lib.snapshot79.restype=[P],C.c_int64
        first=runtime.keys66.lib
        second=self.second=C.CDLL(str(root/'second/fast.dll'))
        second.ba_bind_keys66.argtypes,second.ba_bind_keys66.restype=[P,P],C.c_int
        second.ba_begin79.argtypes,second.ba_begin79.restype=[],C.c_int
        if second.ba_bind_keys66(base,C.addressof(self.window.data))!=1:
            raise RuntimeError('R79 clock binding')
        self.methods={'A':(base+0x5a9ec50,base+0x5a92e80),
                      'B':(first.ba_contains32,first.ba_contains64),
                      'C':(second.ba_contains32,second.ba_contains64)}
        edits=[]
        for site,_,tail,name in SITES:
            addr=base+site
            assert C.string_at(addr,5)==edge(addr,C.cast(getattr(first,name),P).value,tail)
            f=lib.measure64 if name=='ba_contains64' else lib.measure32
            edits.append((addr,edge(addr,C.cast(f,P).value,tail)))
        for addr,code in edits:
            write_code(addr,code)
            assert C.string_at(addr,5)==code

    def begin(self):
        self.arm=next(self.actions)
        if any(self.window.data[:2]) or self.second.ba_begin79()!=1:
            raise RuntimeError('Busy clock')
        if self.lib.choose79(*self.methods[self.arm])!=1:
            raise RuntimeError('Clock selection')

    def end(self):
        buf=(C.c_uint64*8)()
        hz=self.lib.snapshot79(buf)
        if hz<=0: raise RuntimeError('QPC unavailable')
        return dict(arm=self.arm,hz=hz,**{k:dict(zip(('calls','yes','ticks','order'),
                    buf[i*4:i*4+4],strict=True)) for i,k in enumerate(KINDS)})


def instrument():
    path=HERE/'run-battle.py'
    code=path.read_text(encoding='utf8')
    a='        keys66 = runtime.keys66'
    b="                  timing_is_diagnostic=args.engine == 'native-profile'"
    assert code.count(a)==code.count(b)==1
    return code.replace(a,"""            runtime.clock79=Clock79(runtime,root79)
        runtime.clock79.begin()
"""+a).replace(b,"                  clock79=runtime.clock79.end(),\n"+b.replace('=args.engine','=True or args.engine'))


def run(root):
    B['pin'](8)
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    subprocess.run([zig,'cc','-Wall','-Wextra','-Werror','-O3','-target','x86_64-windows-gnu','-shared',
                    HERE/'clock-sets-r79.c','-o',root/'clock.dll'],check=True)
    dest=root/'clock'
    dest.mkdir()
    cmd=RUN['command'](root/'fast.command.json',dest)
    cmd[cmd.index('--repeat')+1]=str(len(ORDER))
    cmd[:3]=[sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(root)]
    B['save'](dest/'command.json',cmd)
    with (dest/'log').open('xb') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    print(verify(gather(root)))


def gather(root):
    ref=read(HERE/'evidence/r78-geometry.json')['jobs'][0]['constants']
    data=[]
    for n in range(len(ORDER)):
        path=root/'clock'/f'run-{n+1:03}'
        r=read(path/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
        assert r['keys_r66']==dict(sha256=digest(root/'fast.dll'),diagnostic=False)
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52 and r['reused_data']==bool(n)
        assert digest(path/'inputs.jsonl')==ref['inputs_sha256']
        assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==ref['casts_sha256']
        with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==ref['checkpoints_sha256']
        data.append(dict(report=digest(path/'report.json'),**r['clock79']))
    return dict(rows=data,first=digest(root/'fast.dll'),second=digest(root/'second/fast.dll'),clock=digest(root/'clock.dll'))


def verify(data):
    rows=data['rows']
    for n,(row,arm) in enumerate(zip(rows,ORDER,strict=True)):
        assert row['arm']==arm and row['hz']==rows[0]['hz']>0
        for k in KINDS:
            item=row[k]
            assert 0<item['yes']<item['calls'] and item['ticks']>0
            if n:
                for f in ('calls','yes','order'):
                    assert item[f]==rows[1][k][f]
    def medians(arm):
        values=[[1000*r[k]['ticks']/r['hz'] for k in KINDS] for r in rows[3:] if r['arm']==arm]
        assert len(values)==6
        return [round(statistics.median(v),4) for v in zip(*[v+[sum(v)] for v in values],strict=True)]
    return {k:medians(k) for k in 'ABC'}


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--worker':
        root=Path(sys.argv[2])
        path=HERE/'run-battle.py'
        sys.argv=[str(path),*sys.argv[3:],'--worker']
        exec(compile(instrument(),str(path),'exec'),dict(__name__='__main__',__file__=str(path),
                                                       Clock79=Clock,root79=root))
    else:
        run(Path(sys.argv[1]).resolve())
