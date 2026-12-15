"""Count reads and empty values on selected shared paths in an untimed worker.

Keep the complete native load, fence, conditional creation and publication.
Selection is the union of physical getters sampled on R72 and R73 hot stacks.
Names or inferred semantics of generic instantiations are not required.
"""
import argparse
from collections import Counter
import ctypes as C
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys

from audit_control_series import HERE,read,digest
from interface_trace_r73 import branch,prepare as trace_prepare
from native_position_center import allocate_near_image
from native_update import P,write_code,verify_native_image

SITES=(0x42c69c0,0x50c3ea0,0x50c4b50,0x50c6530,0x5296b40,0x531cbf0,0x5326cc0,
       0x5327970,0x5328620,0x53a6e00)
EXPECTED='022ee879bdeddaeafeefb9171c3238b8c69d8d8a73407cc06027e411a1d4634b'
BRANCH=bytes.fromhex('4885ff 0f85 cf000000')
STRIDE=64


def fingerprint(rva,raw):
    # Normalize displacement to the *actual* callee RVA. All remaining
    # instructions, offsets, branch targets and indirect calls stay exact.
    if len(raw)!=298: raise ValueError('Unexpected getter size')
    body=bytearray(raw)
    for off in (25,52,67,102,138,162,183,210,241,268,283):
        if body[off]!=0xe8: raise ValueError('Expected direct call')
        target=rva+off+5+struct.unpack_from('<i',body,off+1)[0]
        struct.pack_into('<I',body,off+1,target)
    if hashlib.sha256(body).hexdigest()!=EXPECTED or raw[72:81]!=BRANCH:
        raise ValueError('Different getter or call target')


def count_site(addr,place,buf,thread):
    # Win64 worker only. R11 is volatile and dead after the preceding call.
    # Check ClientId.UniqueThread, count reads and nulls, then replay TEST.
    body=bytearray(bytes.fromhex('65 81 3c 25 48000000')+struct.pack('<I',thread))
    body.extend(b'\x75\x00')
    skip=len(body)
    body.extend(b'\x49\xbb'+struct.pack('<Q',buf))
    body.extend(bytes.fromhex('49ff03 4885ff 7504 49ff4308'))
    body[skip-1]=len(body)-skip
    body.extend(BRANCH[:5])
    body.extend(struct.pack('<i',addr+0x120-place-len(body)-4))
    body.extend(branch(place+len(body),addr+81))
    assert len(body)<=STRIDE
    return branch(addr+72,place).ljust(len(BRANCH),b'\x90'),bytes(body)


class Recorder:
    def __init__(self,runtime,game):
        self.data=(C.c_uint64*(2*len(SITES)))()
        base=verify_native_image(runtime,game)
        kernel=C.WinDLL('kernel32',use_last_error=True)
        thread=kernel.GetCurrentThreadId()
        page=allocate_near_image(kernel,base)
        assert len(SITES)*STRIDE<=4096
        edits=[]
        for i,rva in enumerate(SITES):
            fingerprint(rva,C.string_at(base+rva,298))
            target=page+i*STRIDE
            edit,code=count_site(base+rva,target,C.addressof(self.data)+16*i,thread)
            C.memmove(target,code,len(code))
            edits.append((base+rva+72,edit))
        protect=kernel.VirtualProtect
        protect.argtypes,protect.restype=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)],C.c_int
        flush=kernel.FlushInstructionCache
        flush.argtypes,flush.restype=[P,P,C.c_size_t],C.c_int
        prior=C.c_uint32()
        if not protect(page,4096,0x20,C.byref(prior)) or not flush(P(-1),page,4096):
            raise C.WinError(C.get_last_error())
        for site,edit in edits: write_code(site,edit)

    def begin(self):
        C.memset(self.data,0,C.sizeof(self.data))

    def finish(self,path):
        counts=[list(self.data[i:i+2]) for i in range(0,len(self.data),2)]
        (path/'reads74.json').write_bytes(json.dumps(counts).encode())


def prepare(source):
    return trace_prepare(source).replace('from interface_trace_r73 import Recorder',
        'from shared_reads_r74 import Recorder').replace('=Recorder(runtime)','=Recorder(runtime,args.game)')


def run(root):
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    b['pin'](6)
    stage=root/'reads74'
    stage.mkdir()
    for f in HERE.glob('*.py'): shutil.copyfile(f,stage/f.name)
    main=stage/'run-battle.py'
    main.write_bytes(prepare(main.read_text(encoding='utf8')).encode())
    cmd=read(root.parent/'r67-combined/0-0-C.command.json')
    cmd[:3]=[sys.executable,'-B',str(main)]
    for flag,value in [('--experimental-filters-r58',root/'live/filters58.dll'),
                       ('--experimental-steps-r54',root/'live/steps54.dll'),
                       ('--engine','native-profile'),('--repeat','3'),('--output',stage/'cases')]:
        cmd[cmd.index(flag)+1]=str(value)
    b['save'](stage/'command.json',cmd)
    with (stage/'run.log').open('xb') as f:
        subprocess.run(cmd,check=True,stdout=f,stderr=subprocess.STDOUT)


def gather(root,token,profiles,phase):
    result=dict(sites=list(SITES),fingerprint=EXPECTED,runs=[],samples=[])
    for i in range(1,4):
        folder=root/'reads74/cases'/f'run-{i:03}'
        r=read(folder/'report.json')
        assert r['completed'] and r['worker_affinity_mask']==64 and r['timing_is_diagnostic']
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        result['runs'].append(dict(token=token(folder,r),library=r['filters_r58'],timer=r['steps_r54'],
            frames=r['updates'],casts=r['accepted_steps'],warm=r['reused_data'],
            report=digest(folder/'report.json'),counts=read(folder/'reads74.json')))
    sites={hex(k):i for i,k in enumerate(SITES)}
    for i,ref in enumerate(profiles['cpu']['rows'],1):
        path=root/'cpu/diag'/f'run-{i:03}/cpu-paths.json'
        assert digest(path)==ref['paths']
        rows=Counter()
        rest=0
        for mod,pc,stack,n in read(path):
            hit=next((j for j,x in enumerate(stack) if x in sites),None)
            if hit is None:
                rest+=n
                continue
            caller=stack[hit+1] if hit+1<len(stack) else ''
            rows[sites[stack[hit]],caller,phase(tuple(stack))]+=n
        result['samples'].append(dict(rest=rest,rows=[[*k,n] for k,n in sorted(rows.items())]))
    return result


def verify(data):
    d=data['reads']
    assert d['sites']==list(SITES) and d['fingerprint']==EXPECTED
    totals=[]
    for row,ref in zip(d['runs'],data['post'][:3],strict=True):
        for key in ('token','library','timer','frames','casts','warm'):
            assert row[key]==ref['candidate'][key]
        counts=row['counts']
        assert len(counts)==len(SITES)
        assert all(type(c) is int and type(e) is int and 0<=e<=c for c,e in counts)
        totals.append([sum(col) for col in zip(*counts,strict=True)])
    assert all(t[0]>0 for t in totals)
    assert d['runs'][1]['counts']==d['runs'][2]['counts']
    by_phase,by_site,by_parent=Counter(),Counter(),Counter()
    total=0
    for i,(row,ref) in enumerate(zip(d['samples'],data['profiles']['cpu']['rows'],strict=True)):
        assert type(row['rest']) is int and row['rest']>=0
        assert row['rest']+sum(k[3] for k in row['rows'])==ref['native']
        if i: total+=ref['native']
        for lane,caller,phase,n in row['rows']:
            assert type(n) is int and n>0 and 0<=lane<len(SITES)
            if not i: continue
            by_phase[phase]+=n
            by_site[hex(SITES[lane])]+=n
            by_parent[caller]+=n
    return dict(totals=totals,selected=sum(by_site.values()),total=total,by_phase=dict(by_phase),
                by_site=dict(by_site),parents=len(by_parent),top=by_parent.most_common(1)[0][0] if by_parent else None)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    if not __debug__: p.error('Assertions required')
    run(p.parse_args().root.resolve(strict=True))
