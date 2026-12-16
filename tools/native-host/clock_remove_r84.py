"""Accumulate ProcessRemove QPC intervals in a separate diagnostic worker."""
import ctypes as C
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys

from audit_control_series import HERE,read,digest
from native_update import P,entry_trampoline,jump,write_code
from audit_remove_r84 import RUN, PREV

B=RUN['B']
ORDER='AB'+('ABBABAAB'*3)
HEAD=bytes.fromhex('5556574881ecc0000000488dac2480000000')
UNWIND=bytes.fromhex('1912068512030a011800037002600150')


class Clock:
    def __init__(self,runtime,root):
        self.actions=iter(ORDER)
        self.worker=runtime.hash_window.queues
        self.worker.idle()
        base=runtime.dll._handle
        pc=base+0x14018c0
        lib=self.lib=C.CDLL(str(root/'clock.dll'))
        lib.begin84.argtypes,lib.begin84.restype=[P],C.c_int
        lib.end84.argtypes,lib.end84.restype=[P],C.c_int64
        if C.string_at(pc,len(HEAD))!=HEAD or C.string_at(base+0xcd48b78,len(UNWIND))!=UNWIND:
            raise RuntimeError('Unexpected ProcessRemove prologue')
        # Duplicate only the prologue, outside all cleanup scopes. The protected
        # body still has its original function table and exception handler.
        self.original=entry_trampoline(pc,HEAD,b'\x01'+UNWIND[1:])
        code=jump(C.cast(lib.measure84,P).value).ljust(len(HEAD),b'\x90')
        write_code(pc,code)
        assert C.string_at(pc,len(HEAD))==code

    def begin(self):
        self.arm=next(self.actions)
        self.worker.select('full' if self.arm=='B' else 'classic')
        if not self.lib.begin84(self.original): raise RuntimeError('Busy timer')

    def end(self):
        buf=(C.c_uint64*2)()
        hz=self.lib.end84(buf)
        if hz<=0: raise RuntimeError('QPC unavailable')
        return dict(arm=self.arm,hz=hz,calls=buf[0],ticks=buf[1])


def instrument():
    path=HERE/'run-battle.py'
    code=path.read_text(encoding='utf8')
    a='        memo = runtime.hash_window'
    b="                  timing_is_diagnostic=args.engine == 'native-profile'"
    assert code.count(a)==code.count(b)==1
    return code.replace(a,"""            runtime.clock84=Clock84(runtime,root84)
        runtime.clock84.begin()
"""+a).replace(b,"                  clock84=runtime.clock84.end(),\n"+b.replace('=args.engine','=True or args.engine'))


def run(root):
    B['pin'](2)
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    subprocess.run([zig,'cc','-Wall','-Wextra','-Werror','-O3','-target','x86_64-windows-gnu','-shared',
                    HERE/'clock-remove-r84.c','-o',root/'clock.dll'],check=True)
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
    ref=read(PREV)['jobs'][0]['constants']
    data=[]
    for n in range(len(ORDER)):
        path=root/'clock'/f'run-{n+1:03}'
        r=read(path/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==4
        assert r['hash_r47']['sha256']==digest(root/'fast84.dll')
        assert r['remove_r84']==dict(mode='full' if ORDER[n]=='B' else 'classic',variant='fast')
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52 and r['reused_data']==bool(n)
        assert digest(path/'inputs.jsonl')==ref['inputs_sha256']
        assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==ref['casts_sha256']
        with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==ref['checkpoints_sha256']
        data.append(dict(report=digest(path/'report.json'),**r['clock84']))
    return data


def verify(rows):
    values={'A':[],'B':[]}
    for i,(arm,row) in enumerate(zip(ORDER,rows,strict=True)):
        assert row['arm']==arm and row['calls']==7200 and row['ticks']>0 and row['hz']>0
        if i>=2: values[arm].append(1000*row['ticks']/row['hz'])
    return {key:round(statistics.median(times),4) for key,times in values.items()}


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--worker':
        root=Path(sys.argv[2])
        path=HERE/'run-battle.py'
        sys.argv=[str(path),*sys.argv[3:],'--worker']
        exec(compile(instrument(),str(path),'exec'),dict(__name__='__main__',__file__=str(path),
                                                       Clock84=Clock,root84=root))
    else:
        run(Path(sys.argv[1]).resolve())
