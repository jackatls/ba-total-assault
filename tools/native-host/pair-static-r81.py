"""Toggle static read implementations only between battles of an idle R81 worker."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order,compare='original'):
    if compare not in ('original','inline'):
        raise ValueError('Unknown static getter control')
    anchor='            runtime.static81 = StaticReads(runtime, keys66, static81)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            runtime.pair81=iter({order!r})
        mode70=next(runtime.pair81)
        static81='stack' if mode70=='B' else {compare!r}
        runtime.static81.select(static81)""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    p.add_argument('--compare',choices=['original','inline'],default='original')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=lambda source,order:prepare(source,order,args.compare))
