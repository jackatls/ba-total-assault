"""Pair R76 and R77 in both orders."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='        install(runtime, args.game, steps_path)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
        runtime.pair77=iter({order!r})
        switch=runtime.steps54_lib.ba_chain_mode77
        switch.argtypes,switch.restype=[C.c_int],C.c_int
    mode70=next(runtime.pair77)
    bit=int(mode70=='B')
    if runtime.steps54_lib.ba_chain_mode77(bit)!=bit:
        raise RuntimeError('Timer mode change outside idle window')""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=prepare)
