"""Toggle the classic two sites, the barrier alone and the complete R82 lookup."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order,compare='classic'):
    if compare not in ('classic','narrow'):
        raise ValueError('Unknown stat lookup control')
    anchor='            runtime.stats61 = Stats(runtime, args.game, stats_path)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            runtime.pair82=iter({order!r})
        mode70=next(runtime.pair82)
        runtime.stats61.reads82.select('full' if mode70=='B' else {compare!r})""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    p.add_argument('--compare',choices=['classic','narrow'],default='classic')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=lambda source,order:prepare(source,order,args.compare))
