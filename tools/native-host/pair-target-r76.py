"""Pair R75 and R76 in both orders."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='            install_target76(runtime,args.game)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            from native_target_r76 import SITES
            regions=[(runtime.dll._handle+s,5) for s,_ in SITES]
            before=filters.original76
            after=tuple(C.string_at(a,n) for a,n in regions)
            assert not filters.target and all(a!=b for a,b in zip(before,after,strict=True))
            variants={{'A':before,'B':after}}
            runtime.pair76=iter({order!r}),regions,variants
    modes,regions,variants=runtime.pair76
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
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=prepare)
