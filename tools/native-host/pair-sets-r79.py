"""Toggle only the three Contains call sites between R78 and R79 in idle workers."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor='            runtime.keys66 = Keys(runtime, args.game, keys66_path)'
    assert source.count(anchor)==1
    return source.replace(anchor,anchor+f"""
            from native_sets_r79 import SITES
            sites=[runtime.dll._handle+s for s,*_ in SITES]
            before=runtime.keys66.original79
            after=tuple(C.string_at(addr,5) for addr in sites)
            assert all(a!=b for a,b in zip(before,after,strict=True))
            runtime.pair79=iter({order!r}),sites,{{'A':before,'B':after}}
        order79,sites,versions=runtime.pair79
        mode70=next(order79)
        if any(runtime.mark_window.data[:2]): raise RuntimeError('R79 window active')
        from native_update import write_code
        for addr,code in zip(sites,versions[mode70],strict=True):
            write_code(addr,code)
            assert C.string_at(addr,len(code))==code""")


def make_worker(source,order,alternative=None):
    source=prepare(source,order)
    if not alternative:
        return source
    from audit_control_series import digest
    first='            before=runtime.keys66.original79'
    last='            after=tuple(C.string_at(addr,5) for addr in sites)'
    extra=f"""
            from native_keys_r66 import edge
            from native_update import sha256
            from pathlib import Path as File79
            alt_path=File79({str(alternative)!r})
            assert sha256(alt_path)=={digest(alternative)!r}
            lib=runtime.alt79=C.CDLL(str(alt_path))
            assert not hasattr(lib,'ba_counts79')
            lib.ba_bind_keys66.argtypes,lib.ba_bind_keys66.restype=[C.c_void_p,C.c_void_p],C.c_int
            lib.ba_begin79.argtypes,lib.ba_begin79.restype=[],C.c_int
            if lib.ba_bind_keys66(runtime.dll._handle,C.addressof(runtime.mark_window.data))!=1: raise RuntimeError('R79 second bind')
            before=tuple(C.string_at(addr,5) for addr in sites)
            after=tuple(edge(addr,C.cast(getattr(lib,sym),C.c_void_p).value,tail)
                        for addr,(_,_,tail,sym) in zip(sites,SITES,strict=True))
            """
    assert source.count(first+'\n'+last)==1
    source=source.replace(first+'\n'+last,extra.rstrip())
    return source.replace('        mode70=next(order79)',
                          '        mode70=next(order79)\n        if runtime.alt79.ba_begin79()!=1: raise RuntimeError("R79 second begin")')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    p.add_argument('--second',type=Path,help='Compare the two Contains variants with the same R66 producer code')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,
             prepare=lambda source,order:make_worker(source,order,args.second.resolve() if args.second else None))
