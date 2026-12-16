"""Verify an observed negative SkillLogic lookup against a client trace first."""
import ctypes as C
import hashlib
from pathlib import Path
import subprocess
import sys

from boss_routes_r85 import HERE,B,RUN,INDEX,command,read,digest,cases
from native_update import P,jump,write_code,verify_native_image
from native_position_center import allocate_near_image,relative_call,PAGE_SIZE

BODY=((0x1a369d0,419,'7639a391f8070cecc08cc0df16fc7d294245f6abf69ddb03089964906b08b61c'),
      (0x1a36bc0,740,'f16c4045f880b25f80c55e7df947dd2357e2bf431ca88d750b447e66dce589cc'))
FIELDS=('battle','logicState','entities','summary','cards','skillUses','buffs','internals')


def read_key(request,response,ref):
    x=read(response)
    assert x['ok'] is True and x['result']['found'] is False and x['result']['type'] is None
    assert x['result']['source']=='original SkillLogicDAORepository.TryGetValue'
    key=x['result']['key']
    assert ref['nativeFound'] is False and ref['nativeKey']==key
    assert read(request)==dict(method='runtimedata',args=['probeSkillLogic',dict(key=key)])
    assert 0<len(key)<=512 and key.isascii()
    return key


def install(runtime,game,folder):
    base=verify_native_image(runtime,game)
    for off,n,expected in BODY:
        assert hashlib.sha256(C.string_at(base+off,n)).hexdigest()==expected
    req=folder.parent.parent/'en0013-skill-lookup-request.json'
    resp=folder.parent.parent/'en0013-skill-lookup-result.json'
    row=read(INDEX)['remainingRaidProbe']
    key=read_key(req,resp,row)
    lib=C.CDLL(str(folder/'absence.dll'))
    lib.configure.argtypes=[P,C.c_wchar_p,C.c_uint]
    assert lib.configure(base+BODY[1][0],key,len(key))
    kernel=C.WinDLL('kernel32',use_last_error=True)
    page=allocate_near_image(kernel,base)
    C.memmove(page,jump(C.cast(lib.lookup,P).value),14)
    protect=kernel.VirtualProtect
    protect.argtypes=[P,C.c_size_t,C.c_uint32,C.POINTER(C.c_uint32)]
    flush=kernel.FlushInstructionCache
    flush.argtypes=[P,P,C.c_size_t]
    if not protect(page,PAGE_SIZE,0x20,C.byref(C.c_uint32())) or not flush(P(-1),page,PAGE_SIZE):
        raise C.WinError(C.get_last_error())
    pc=base+0x1a36b21
    assert C.string_at(pc,5)==relative_call(pc,base+BODY[1][0])
    write_code(pc,relative_call(pc,page))
    return lib


def worker():
    folder=Path(sys.argv[2])
    path=HERE/'run-battle.py'
    sys.argv=[str(path),*sys.argv[3:],'--worker']
    dst=Path(sys.argv[sys.argv.index('--output')+1])
    dst.mkdir()
    source=path.read_text('utf8')
    line='    runtime = runtime or host.Runtime(args.game.resolve(), cache_api=args.api_cache)'
    assert source.count(line)==1
    libs=[]
    def attach(runtime,game):
        libs.append(install(runtime,game,folder))
    source=source.replace(line,line+'\n    attach(runtime,args.game)')
    exec(compile(source,str(path),'exec'),dict(__name__='__main__',__file__=str(path),attach=attach))
    assert len(libs)==1
    B['save'](dst/'source.json',dict(sha256=digest(folder/'absence.dll'),lookups=libs[0].observed()))


def main(root):
    B['pin'](2)
    folder=root/'observed-absence'
    folder.mkdir(exist_ok=True)
    lib=folder/'absence.dll'
    if not lib.exists():
        zig=root.parent/'native-build-tools/ziglang/zig.exe'
        subprocess.run([zig,'cc','-Wall','-Wextra','-Werror','-O3','-target','x86_64-windows-gnu','-shared',
                        HERE/'absent-data-r85.c','-o',lib],check=True)
    stage=read(INDEX)['remainingRaidProbe']['stageId']
    row,=[r for mode,boss,r in cases() if r['stageId']==stage]
    source=root.parent/'all-raid-highest-reference-03'/stage
    for case in ('control','opening'):
        dest=folder/case
        dest.mkdir(exist_ok=True)
        plan=dest/'plan.json'
        if not plan.exists():
            B['save'](plan,read(source/'plan.json' if case=='control' else root/'opening'/stage/'plan.json'))
        for arm in (('native',) if case=='control' else ('native','fast')):
            cmd,path=command(root,row,plan,arm)
            cmd[:3]=[sys.executable,'-B',str(Path(__file__).resolve()),'--worker',str(folder)]
            if case=='control':
                cmd.remove('--ground-visual-directions')
                cmd.remove('--compress-checkpoints')
            if not path.exists():
                try:
                    RUN['execute'](cmd,path)
                except subprocess.CalledProcessError:
                    if (path/'report.json').exists(): raise
            if not (path/'report.json').exists():
                log=path.with_suffix('.log')
                lines=log.read_text('utf8',errors='replace').splitlines()
                for line in lines:
                    if line.startswith('SkillLogicDAO query '): print(line)
                raise SystemExit('Offline source unresolved. Diagnostic stopped, no equivalence claim.')
            assert read(path.with_suffix('.command.json'))==cmd
            r=read(path/'report.json')
            print(case,arm,read(path/'source.json'),r['updates'],r['accepted_steps'],flush=True)
            assert r['completed'] and read(path/'source.json')['lookups']>0
            if case=='control':
                cmp=folder/'comparison.json'
                if not cmp.exists():
                    subprocess.run([sys.executable,'-B',HERE/'compare-frame-reference.py',source,path,
                                    '--stride','30','--output',cmp,'--fields',*FIELDS],check=True)
                assert read(cmp)['same_observed_state']
                print(str(read(cmp))[:340],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--worker': worker()
    else: main(Path(sys.argv[1]).resolve())
