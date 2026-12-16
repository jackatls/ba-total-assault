"""Compare immediate and grouped object totals inside the same R80 worker."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='            marks.reserve = Pools(runtime, args.game, pools_path)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            runtime.pair80=iter({order!r})
            mode80=marks.reserve.lib.ba_mode80
            mode80.argtypes,mode80.restype=[C.c_int],C.c_int
        mode70=next(runtime.pair80)
        if not marks.reserve.lib.ba_mode80(int(mode70=='B')):
            raise RuntimeError('Cannot switch R80 outside idle owner')""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=prepare)
