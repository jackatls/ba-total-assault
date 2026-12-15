"""Switch only the DoT dispatch and deferred capture block within the R71 worker."""
import argparse
from pathlib import Path
import runpy

P=runpy.run_path(str(Path(__file__).resolve().with_name('pair-rosters-r70.py')))


def prepare(source,order):
    anchor="    skill_miss = getattr(args, 'experimental_skill_miss', None)"
    assert source.count(anchor)==1
    return source.replace(anchor,f"""    if not reuse_data:
        import struct as pack71
        from native_expiry import CALLS
        from native_late_expiry import CAPTURE,CAPTURE_RESUME
        from native_entity_traversal import relative_branch
        from native_update import jump
        assert filters and not filters.due and not filters.rosters and not filters.trace
        base=runtime.dll._handle
        dots=set()
        for ip,_,name in CALLS:
            if name!='ba_remove_expired_dots': continue
            site=base+ip
            assert C.string_at(site,1)==bytes([232])
            dots.add(site+5+pack71.unpack('<i',C.string_at(site+1,4))[0])
        assert len(dots)==1
        stub=dots.pop()
        slow=jump(C.cast(runtime.expiry.ba_remove_expired_dots,P).value)
        fast=jump(C.cast(filters.lib.ba_dots71,P).value)
        assert C.string_at(stub,len(fast))==fast
        entry=base+CAPTURE
        size=CAPTURE_RESUME-CAPTURE
        left=bytes.fromhex('488975a0 488d45a0 488945e8')
        left+=relative_branch(bytes([233]),entry+len(left),entry+size)
        left=left.ljust(size,bytes([144]))
        right=C.string_at(entry,size)
        assert left!=right and slow!=fast
        runtime.pair71=iter({order!r}),[(stub,len(fast)),(entry,size)],{{'A':[slow,left],'B':[fast,right]}}
    modes,regions,variants=runtime.pair71
    mode70=next(modes)
    from native_update import write_code
    for (addr,n),value in zip(regions,variants[mode70],strict=True):
        write_code(addr,value)
        assert C.string_at(addr,n)==value
"""+anchor)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    P['run'](args.out.resolve(),args.baseline.resolve(),args.collect,prepare=prepare)
