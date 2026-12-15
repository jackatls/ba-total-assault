"""Compare two passive DLLs within a worker without changing the live code during battle."""
import argparse
from pathlib import Path
import runpy
import sys
from audit_control_series import HERE, read, digest
P=runpy.run_path(str(HERE/'pair-rosters-r70.py'))
B=P['B']


def prepare(source,order):
    anchor='        scan_report = install_passive_scan(runtime, args.game, passive_scan)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
        runtime.pair78=iter({order!r})
        runtime.arms78={{}}
        from native_update import verify_native_image
        for arm,path in read78.items():
            lib=C.CDLL(path)
            lib.ba_bind_passive_scan.argtypes=[C.c_void_p]
            lib.ba_bind_passive_scan.restype=None
            lib.ba_bind_passive_scan(verify_native_image(runtime,args.game))
            runtime.arms78[arm]=lib
        runtime.passive_scan.ba_select78.argtypes=[C.c_void_p]
        runtime.passive_scan.ba_select78.restype=C.c_int
    mode70=next(runtime.pair78)
    if runtime.passive_scan.ba_select78(runtime.arms78[mode70].ba_passive_scan)!=1:
        raise RuntimeError('Cannot switch scan')
    if not reuse_data:""")


def pair(root,baseline,fast,switch):
    root.mkdir()
    cmd=read(baseline/'0-0-D.command.json')
    i=cmd.index('--experimental-passive-scan')+1
    libs={'A':cmd[i],'B':str(fast)}
    cmd[i]=str(switch)
    B['save'](root/'0-0-D.command.json',cmd)
    (root/'0-0-D').mkdir()
    B['save'](root/'0-0-D/samples.json',read(baseline/'0-0-D/samples.json'))
    B['save'](root/'helpers.json',{a:digest(Path(p)) for a,p in dict(libs,switch=str(switch)).items()})
    def inject(source,order):
        return prepare(source,order).replace('for arm,path in read78.items():',f'for arm,path in {libs!r}.items():')
    P['run'](root/'paired',root,prepare=inject)


if __name__=='__main__':
    if not __debug__: sys.exit('Assertions required')
    pair(*(Path(arg).resolve() for arg in sys.argv[1:]))
