"""Measure passive time separately. Check every prediction against live virtual calls."""
import ctypes as C
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read, digest
P=runpy.run_path(str(HERE/'pair-passive-r78.py'))
D=runpy.run_path(str(HERE/'diagnose-passive-r41.py'))
B=P['B']
ORDER='ABC'+'ABCCBA'*3
FLAGS=['cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu','-shared']


def probe(runtime,mode):
    if mode=='clock':
        calls=C.c_uint64()
        total=runtime.passive_scan.ba_total78
        total.argtypes,total.restype=[C.POINTER(C.c_uint64)],C.c_double
        ms=total(C.byref(calls))
        return dict(calls=calls.value,ms=ms)
    def read_fields(name,fields):
        fn=getattr(runtime.passive_scan,name)
        buf=(C.c_uint64*len(fields))()
        fn.argtypes,fn.restype=[C.POINTER(C.c_uint64)],None
        fn(buf)
        return dict(zip(fields,buf,strict=True))
    return dict(counts=read_fields('ba_passive_r40_counts',D['COUNTS']),
                routes=read_fields('ba_passive_r41_counts',D['ROUTES']),
                geometry=read_fields('ba_hits78',['hit','miss']),
                verification=read_fields('ba_r41_verification',D['SHADOW']) if mode=='shadow' else None)


def execute(mode,libs):
    source=(HERE/'run-battle.py').read_text(encoding='utf8')
    if mode=='clock':
        source=P['prepare'](source,ORDER).replace('for arm,path in read78.items():',f'for arm,path in {libs!r}.items():')
    else:
        source=source.replace('    passive_scan = getattr(',f'    mode70 = {mode!r}\n    passive_scan = getattr(')
    anchor="                  timing_is_diagnostic=args.engine == 'native-profile'"
    assert source.count(anchor)==1
    source=source.replace(anchor,"                  passive78=probe(runtime,mode78), arm78=mode70,\n"+anchor.replace("=args.engine","=True or args.engine"))
    path=HERE/'run-battle.py'
    exec(compile(source,str(path),'exec'),dict(__file__=str(path),__name__='__main__',probe=probe,mode78=mode))


def run(root,base,zig):
    B['pin'](8)
    dest=root/'diag'
    dest.mkdir()
    cmd=read(base/'0-0-D.command.json')
    libs=dict(A=cmd[cmd.index('--experimental-passive-scan')+1],
              B=str(root.parent/'r41-hotpath/passive41.dll'),C=str(root/'fast.dll'))
    B['save'](dest/'libs.json',libs)
    for mode in ('shadow','trace','clock'):
        dll=dest/(mode+'.dll')
        if mode=='clock':
            more=['-DBA_CLOCK78',HERE/'switch-passive-r78.c']
        else:
            code=D['instrument'](D['SOURCE'].read_text(encoding='utf8'),mode)
            src=dest/(mode+'.c')
            src.write_bytes(code.encode())
            more=['-I',HERE,'-DBA_R78_INTERIOR','-DBA_R41_DIAGNOSTIC',src]
        subprocess.run([zig,*FLAGS,*more,'-o',dll],check=True)
        path=dest/mode
        path.mkdir()
        trial=cmd[:]
        for k,v in [('--output',path),('--repeat',len(ORDER) if mode=='clock' else 2),
                    ('--experimental-passive-scan',dll)]:
            trial[trial.index(k)+1]=str(v)
        trial[:3]=[sys.executable,'-B',str(Path(__file__).resolve()),'--child',mode,str(dest/'libs.json')]
        B['save'](path/'command.json',trial)
        with (path/'log').open('xb') as log:
            subprocess.run(trial,stdout=log,stderr=subprocess.STDOUT,check=True)
        print(mode,read(path/'run-002/report.json')['passive78'],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--child':
        mode,libs=sys.argv[2],read(Path(sys.argv[3]))
        sys.argv=[str(HERE/'run-battle.py'),*sys.argv[4:],'--worker']
        execute(mode,libs)
    else:
        run(*(Path(arg).resolve() for arg in sys.argv[1:]))
