"""Compare R72 against R73 (29 sites) or R74 (4 sites) with fixed DLLs."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='        install_interface(runtime,runtime.dll._handle)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
        from native_interface_r73 import select
        active,_=select(filters.lib)
        regions=[(runtime.dll._handle+start,end-start) for start,end,*_ in active]
        before=filters.original73
        after=tuple(C.string_at(a,n) for a,n in regions)
        assert not filters.interface and all(a!=b for a,b in zip(before,after,strict=True))
        runtime.pair73=iter({order!r}),regions,{{'A':before,'B':after}}
    modes,regions,variants=runtime.pair73
    mode70=next(modes)
    from native_update import write_code
    for (addr,n),value in zip(regions,variants[mode70],strict=True):
        write_code(addr,value)
        assert C.string_at(addr,n)==value""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,prepare=prepare)
