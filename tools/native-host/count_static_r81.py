"""Count static reads by verified getter and caller in a separate R79b worker."""
from collections import Counter
import ctypes as C
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE,read,digest
from native_keys_r66 import edge
from native_static_r81 import GETTERS,OFFSET,validate
from native_update import P,write_code

RUN=runpy.run_path(str(HERE/'run-static-r81.py'))
B=RUN['B']
CAP=2048
INDEX={p+OFFSET+5:i for i,p in enumerate(GETTERS)}


class Counter81:
    def __init__(self,runtime,root):
        base=runtime.dll._handle
        validate(lambda p,n:C.string_at(base+p,n))
        lib=self.lib=C.CDLL(str(root/'calls.dll'))
        lib.bind81.argtypes,lib.bind81.restype=[P,P],C.c_int
        lib.finish81.argtypes,lib.finish81.restype=[P,C.c_uint],C.c_int
        if not lib.bind81(base,C.addressof(runtime.mark_window.data)):
            raise RuntimeError('R81 counter binding')
        for p in GETTERS:
            addr=base+p+OFFSET
            code=edge(addr,C.cast(lib.count81,P).value,False)
            write_code(addr,code)
            assert C.string_at(addr,5)==code

    def end(self):
        rows=((C.c_uint64*3)*CAP)()
        if not self.lib.finish81(rows,CAP):
            raise RuntimeError('Invalid caller stack or histogram overflow')
        return sorted((INDEX[pc],caller,n) for pc,caller,n in rows if n)


def instrument():
    code=(HERE/'run-battle.py').read_text('utf8')
    a='        keys66 = runtime.keys66'
    b="                  timing_is_diagnostic=args.engine == 'native-profile'"
    assert code.count(a)==code.count(b)==1
    return code.replace(a,"""            runtime.count81=Counter81(runtime,root81)
"""+a).replace(b,"                  reads81=runtime.count81.end(),\n"+b.replace('=args.engine','=True or args.engine'))


def run(root):
    B['pin'](8)
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    subprocess.run([zig,'cc','-Wall','-Wextra','-Werror','-O3','-target','x86_64-windows-gnu','-shared',
                    HERE/'count-static-r81.c','-o',root/'calls.dll'],check=True)
    dest=root/'calls'
    dest.mkdir()
    cmd=RUN['command'](root.parent/'r79-locality/second/0-0-D.command.json',dest)
    cmd[cmd.index('--repeat')+1]=str(3)
    cmd[:3]=[sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(root)]
    B['save'](dest/'command.json',cmd)
    with (dest/'log').open('xb') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
    print(verify(gather(root)))


def gather(root):
    ref=read(HERE/'evidence/r78-geometry.json')['jobs'][0]['constants']
    data=[]
    keys=read(HERE/'evidence/r79-sets.json')['second']['lib']['fast']
    for n in range(3):
        path=root/'calls'/f'run-{n+1:03}'
        r=read(path/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
        assert r['keys_r66']==dict(sha256=keys,diagnostic=False)
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52 and r['reused_data']==bool(n)
        assert digest(path/'inputs.jsonl')==ref['inputs_sha256']
        assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==ref['casts_sha256']
        with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==ref['checkpoints_sha256']
        data.append(dict(report=digest(path/'report.json'),reads=r['reads81']))
    return dict(rows=data,library=digest(root/'calls.dll'))


def verify(data):
    assert len(data['rows'])==3
    summaries=[]
    for i,r in enumerate(data['rows']):
        items=r['reads']
        assert len({(i,x) for i,x,n in items})==len(items)
        assert all(0<=i<len(GETTERS) and 0<=x<184779413 and type(n) is int and n>0 for i,x,n in items)
        if i: assert items==data['rows'][1]['reads']
        summaries.append(summarize(items))
    return dict(cold=summaries[0],warm=summaries[1])


def summarize(items):
    hist=Counter()
    calls=Counter()
    for i,x,n in items:
        hist[i]+=n
        calls[x]+=n
    return dict(total=sum(hist.values()),sites=[hist[i] for i in range(len(GETTERS))],
                callers=len(calls),outside=calls[0],top=[[hex(x),n] for x,n in calls.most_common(15)])


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--worker':
        root=Path(sys.argv[2])
        path=HERE/'run-battle.py'
        sys.argv=[str(path),*sys.argv[3:],'--worker']
        exec(compile(instrument(),str(path),'exec'),dict(__name__='__main__',__file__=str(path),
                                                       Counter81=Counter81,root81=root))
    else:
        run(Path(sys.argv[1]).resolve())
