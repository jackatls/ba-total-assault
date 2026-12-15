"""Pair R74 with R75 or isolate the two passive paths and the old R68 evaluator."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='            install_passive75(runtime,args.game)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            from native_passive_r75 import SITES
            from native_position_center import relative_call
            regions=[(runtime.dll._handle+s,e-s) for s,e in SITES]
            before=filters.original75
            after=tuple(C.string_at(a,n) for a,n in regions)
            assert not filters.passive and all(a!=b for a,b in zip(before,after,strict=True))
            legacy=relative_call(regions[1][0],C.cast(filters.lib.ba_condition68,C.c_void_p).value)
            variants={{'A':before,'B':after,'C':(after[0],before[1]),'D':(before[0],after[1]),
                       'E':(before[0],legacy+before[1][5:])}}
            runtime.pair75=iter({order!r}),regions,variants
    modes,regions,variants=runtime.pair75
    mode70=next(modes)
    from native_update import write_code
    for (addr,n),value in zip(regions,variants[mode70],strict=True):
        write_code(addr,value)
        assert C.string_at(addr,n)==value""")


def prepare_legacy(source,order):
    # Hold the Stopwatch adjustment fixed to compare just the two ways of
    # consuming the result, in both orders. E is the old boxed evaluator.
    worker=prepare(source,order)
    anchor='            runtime.pair75=iter('
    assert worker.count(anchor)==1
    return worker.replace(anchor,"            variants['A']=(after[0],variants['E'][1])\n"+anchor)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--split',action='store_true',help='Rotate A through E then reverse the order')
    mode.add_argument('--legacy',action='store_true',help='Keep watch fixed, compare boxed vs scalar')
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    if args.split:
        other=runpy.run_path(str(Path(__file__).resolve().with_name('decompose-r73.py')))
        P['run'].__globals__['ORDERS']=other['ORDERS']
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=prepare_legacy if args.legacy else prepare)
