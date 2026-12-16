"""Matched trials for native traversal, ordered rows and rewritten lifecycles."""
import argparse
from functools import partial
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))
CASES={'pair':(0,2),'layout':(0,1),'kernel':(1,2)}


def prepare(source,order,case='pair'):
    anchor='    traversal_helper = getattr(runtime, \'entity_traversal\', None)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
    if not hasattr(runtime,'pair88'): runtime.pair88=iter({order!r})
    mode70=next(runtime.pair88)
    runtime.store88.select({CASES[case]!r}[int(mode70=='B')])""")


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    p.add_argument('--case',choices=CASES,default='pair')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=partial(prepare,case=args.case))
