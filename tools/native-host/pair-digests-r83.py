"""Toggle the production R83 event digest and the original constructor in idle gaps."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='            runtime.hash_window = HashWindow(runtime, args.game, hash_path)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            runtime.pair83=iter({order!r})
        mode70=next(runtime.pair83)
        runtime.hash_window.events.select('full' if mode70=='B' else 'classic')""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=prepare)
