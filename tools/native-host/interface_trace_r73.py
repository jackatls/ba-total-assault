"""Independent, non-timed record of native calls after interface resolution."""
import argparse
from collections import Counter
import ctypes as C
import gzip
import hashlib
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys

from audit_control_series import HERE,read,digest
from native_interface_r73 import SITES
from native_position_center import allocate_near_image
from native_update import P,write_code

LIMIT=4_000_000
STRIDE=128


def branch(start,end):
    return b'\xe9'+struct.pack('<i',end-start-5)


def instrument(i,base,place,buffer,original):
    """Only use volatile registers overwritten by the following call."""
    _,_,site,reg=SITES[i]
    regs={'count':'rsi','spill':'r15'}
    receiver=regs.get(reg,reg)
    prefix='4c8b4008' if i==12 else '488b5008'
    tail={'rsi':'4889f1','rdi':'4889f9','r15':'4c89f9','head':''}[receiver]
    expected=bytes.fromhex('488975c090' if reg=='head' else prefix+tail)
    if not original.startswith(expected): raise RuntimeError(f'Unexpected R73 observation point {i}')
    # R11 = trace, R10 = index. EDX is overwritten just before the original
    # virtual call (also in the position-center wrapper and indexed access).
    b=bytearray.fromhex('49bb')+struct.pack('<Q',buffer)
    b.extend(bytes.fromhex('458b13 4181fa')+struct.pack('<I',LIMIT))
    b.extend(bytes.fromhex('720a 41c7430401000000 eb00'))
    skip=len(b)-1
    b.extend(bytes.fromhex('41ff03 8b10 81ea')+struct.pack('<I',base&0xffffffff))
    b.extend(bytes.fromhex('438954d308 4889c2'))
    b.extend(bytes.fromhex({'head':'482b11','rsi':'482b16','rdi':'482b17','r15':'492b17'}[receiver]))
    b.extend(bytes.fromhex('c1e208 80ca')+bytes([i])+bytes.fromhex('438954d30c'))
    b[skip]=len(b)-skip-1
    b.extend(expected)
    b.extend(branch(place+len(b),base+site+len(expected)))
    assert len(b)<=STRIDE
    return branch(base+site,place).ljust(len(expected),b'\x90'),bytes(b)


def attach(runtime,storage,locations,emit):
    base=runtime.dll._handle
    kernel=C.WinDLL('kernel32',use_last_error=True)
    page=allocate_near_image(kernel,base)
    assert len(locations)*STRIDE<=4096
    edits=[]
    for i,site in enumerate(locations):
        target=page+i*STRIDE
        edit,code=emit(i,base,target,C.addressof(storage),C.string_at(base+site,8))
        C.memmove(target,code,len(code))
        edits.append((base+site,edit))
    protect=kernel.VirtualProtect
    protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)],C.c_int
    flush=kernel.FlushInstructionCache
    flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
    prior=C.c_uint32()
    if not protect(page,4096,0x20,C.byref(prior)) or not flush(P(-1),page,4096):
        raise C.WinError(C.get_last_error())
    for site,edit in edits: write_code(site,edit)


class Recorder:
    def __init__(self,runtime):
        self.data=C.create_string_buffer(8+8*LIMIT)
        attach(runtime,self.data,[row[2] for row in SITES],instrument)

    def begin(self):
        C.memset(self.data,0,8)

    def finish(self,path):
        count,overflow=struct.unpack_from('<II',self.data)
        assert not overflow and 0<count<=LIMIT
        raw=C.string_at(C.addressof(self.data)+8,count*8)
        (path/'interface73.bin.gz').write_bytes(gzip.compress(raw,compresslevel=1,mtime=0))


def prepare(source):
    start='    round_root_mark = len(runtime.handles)\n    if args.trace:'
    end="    (args.output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')"
    assert source.count(start)==1 and source.count(end)==1
    return source.replace(start,"""    from interface_trace_r73 import Recorder
    assert args.engine=='native-profile'
    if not reuse_data: runtime.recorder73=Recorder(runtime)
    runtime.recorder73.begin()
"""+start).replace(end,'    runtime.recorder73.finish(args.output)\n'+end)


def run(root,previous,*,prior='r72-dispatch',folder='trace73',prepare_worker=prepare):
    assert digest(previous)==read(HERE/'evidence'/(prior+'.json'))['helpers']['fast']
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](4)
    stage=root/folder
    stage.mkdir()
    for f in HERE.glob('*.py'): shutil.copyfile(f,stage/f.name)
    main=stage/'run-battle.py'
    main.write_bytes(prepare_worker(main.read_text(encoding='utf8')).encode())
    for label,lib in (('reference',previous),('candidate',root/'live/filters58.dll')):
        dest=stage/label
        dest.mkdir()
        for seed in ('371','609','932','314159'):
            src='0-0-C' if seed=='371' else seed
            cmd=read(root.parent/'r67-combined'/(src+'.command.json'))
            cmd[:3]=[sys.executable,'-B',str(main)]
            for flag,value in [('--experimental-filters-r58',lib),('--experimental-steps-r54',root/'live/steps54.dll'),
                               ('--engine','native-profile'),('--output',dest/seed)]:
                cmd[cmd.index(flag)+1]=str(value)
            if seed=='371': cmd[cmd.index('--repeat')+1]='3'
            b['save'](dest/(seed+'.command.json'),cmd)
            with (dest/(seed+'.log')).open('xb') as f:
                subprocess.run(cmd,check=True,stdout=f,stderr=subprocess.STDOUT)
            print(label,seed,flush=True)


def gather(root,token):
    pairs=[]
    for sub in ('371/run-001','371/run-002','371/run-003','609','932','314159'):
        pair={}
        for label in ('reference','candidate'):
            folder=root/'trace73'/label/sub
            r=read(folder/'report.json')
            assert r['completed'] and r['worker_affinity_mask']==16 and r['timing_is_diagnostic']
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            raw=gzip.decompress((folder/'interface73.bin.gz').read_bytes())
            assert len(raw)%8==0
            if label=='reference': before=raw
            else: assert raw==before
            counts=Counter(raw[4::8])
            assert counts and max(counts)<len(SITES)
            variants=Counter()
            for method,key in struct.iter_unpack('<II',raw):
                assert 0<method<0xef5a000 and 0x138<=(key>>8)<0x100138 and (key>>8)%16==8
                variants[key&255,method,key>>8]+=1
            pair[label]=dict(token=token(folder,r),library=r['filters_r58'],timer=r['steps_r54'],
                             frames=r['updates'],casts=r['accepted_steps'],warm=r['reused_data'],
                             report=digest(folder/'report.json'),sha256=hashlib.sha256(raw).hexdigest(),
                             counts=[counts[i] for i in range(len(SITES))],
                             methods=[[*k,v] for k,v in sorted(variants.items())])
        pairs.append(pair)
    return pairs


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--previous',type=Path)
    if not __debug__: p.error('Assertions required')
    args=p.parse_args()
    root=args.root.resolve(strict=True)
    run(root,args.previous or root.parent/'r72-dispatch/live/filters58.dll')
