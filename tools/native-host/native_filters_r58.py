"""Checked middle predicates for the 480345 standalone candidate filter."""
import ctypes as C
import hashlib
import struct
from native_update import P, sha256, verify_native_image, write_code

METHOD=0x1321660
LENGTH=0x33b
EXPECTED='2d2ecce2411c7c45ab732ff9170f9a53da329028f14999ad13b97e423a746f67'
START,TAIL,FAILED=0x1321701,0x132191e,0x132198b
FIELDS=('seen','first','guard','native','reject','mismatch','nonnull','no_type','no_count','known','nonempty','lookup')


def dispatch(target):
    # Win64 IsMatch has its candidate in RSI, value filter in R14, reserves
    # home space, and continues to need the same nonvolatile registers.
    code=bytes.fromhex('4889f1 4c89f2 48b8')+struct.pack('<Q',target)+bytes.fromhex('ffd0 84c0')
    code+=b'\x0f\x84'+struct.pack('<i',FAILED-START-len(code)-6)
    return code+b'\xe9'+struct.pack('<i',TAIL-START-len(code)-5)


def check_counts(rows):
    if len(rows)!=11:
        raise RuntimeError('Missing R58 filter stages')
    prior=None
    for r in rows:
        if (r['seen']!=r['guard']+r['native'] or r['mismatch']
                or r['first']>r['native'] or r['reject']>r['native']
                or r['nonnull']>r['seen'] or (prior is not None and r['seen']!=prior)):
            raise RuntimeError('R58 predicate disagreement or short circuit mismatch')
        prior=r['seen']-r['reject']


class Filters:
    def __init__(self,runtime,game,path):
        base=verify_native_image(runtime,game)
        if runtime.module_paths()['UnityPlayer.dll'] or not getattr(runtime,'mark_window',None):
            raise RuntimeError('R58 requires the standalone R55 worker')
        if hashlib.sha256(C.string_at(base+0x9e8f2c0,0x55)).hexdigest()!=(
                '89187e465272880c055af94b8d91b707f4ce9c1b5a285f56de86844813c7429e'):
            raise RuntimeError('Array length getter changed')
        if hashlib.sha256(C.string_at(base+METHOD,LENGTH)).hexdigest()!=EXPECTED:
            raise RuntimeError('IsMatch implementation changed')
        lib=self.lib=C.CDLL(str(path.resolve(strict=True)))
        self.passive=None
        self.target=None
        self.sha=sha256(path)
        lib.ba_bind_filters58.argtypes,lib.ba_bind_filters58.restype=[P],C.c_int
        if not lib.ba_bind_filters58(base):
            raise RuntimeError('R58 bind failed')
        self.trace=getattr(lib,'ba_trace58',None)
        self.rosters=None
        self.due=None
        self.route=None
        self.interface=None
        if hasattr(lib,'ba_start72'):
            from native_dispatch_r72 import bind
            bind(self,base,runtime.mark_window)
        if hasattr(lib,'ba_dots71'):
            from native_due_r71 import setup
            self.due=setup(lib,base,runtime.mark_window)
        if hasattr(lib,'ba_bind_rosters70'):
            from native_rosters_r70 import install
            self.rosters=install(lib,base,runtime.mark_window)
        if self.trace:
            self.trace.argtypes,self.trace.restype=[C.POINTER(C.c_uint64)],None
        write_code(base+START,dispatch(C.cast(lib.ba_filters58,P).value))

    def report(self):
        report=dict(sha256=self.sha,diagnostic=bool(self.trace))
        if self.target:
            from native_target_r76 import report as target_report
            report.update(diagnostic=True,target=target_report(self.target))
        if self.passive:
            from native_passive_r75 import report as passive_report
            report.update(diagnostic=True,passive=passive_report(self.passive))
        if self.interface:
            from native_interface_r73 import report as interface_report
            report.update(diagnostic=True,interface=interface_report(self.interface,len(self.original73)))
        if self.route:
            from native_dispatch_r72 import report as route_report
            report.update(diagnostic=True,dispatch=route_report(self.route))
        if self.due:
            from native_due_r71 import report as due_report
            report.update(diagnostic=True,due=due_report(self.due))
        if self.rosters:
            from native_rosters_r70 import report as roster_report
            report.update(diagnostic=True,rosters=roster_report(self.rosters))
        if self.trace:
            width=len(FIELDS)
            data=(C.c_uint64*(11*width))()
            self.trace(data)
            rows=[dict(zip(FIELDS,data[j*width:(j+1)*width],strict=True))for j in range(11)]
            check_counts(rows)
            report['checks']=rows
        return report
