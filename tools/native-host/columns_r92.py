"""Build or check the R92 per-phase column mirror in an isolated R91 player."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess

from audit_control_series import HERE, read, digest
from native_frame_r91 import STAGES
from native_digest_r83 import check

RUN=runpy.run_path(str(HERE/'run-frame-r91.py'))
R83=runpy.run_path(str(HERE/'summarize-r83.py'))
EVIDENCE=HERE/'evidence/r92-columns.json'
COLUMNS=('a0','278','288','100','b8','430','f8','440','290','400',
         '418','41c','2ba','288+1c','290+18')
ORDER=(*STAGES[:3],'decision_first',*STAGES[3:5],STAGES[-1],*STAGES[5:-1])


def swap(text,before,after):
    if text.count(before)!=1: raise ValueError('Changed scheduler source '+before)
    return text.replace(before,after)


def sources():
    def get(name): return (HERE/name).read_text('utf8')
    c=get('native-frame-r91.c')
    marker='static inline void actors91(Obj91 b,unsigned pass) {'
    c=swap(c,marker,'#include "frame-columns-r92.h"\n'+marker)
    c=swap(c,'        if (!p) continue;', '        if (!p) continue;\n        join92(p);')
    c=swap(c,'        actors91(b,0);','        actors91(b,0);\n        barrier92(STAGES91);')
    c=swap(c,'#define END91(k) do {','#define END91(k) do { barrier92(k);')
    w=get('native_marks_r55.py')
    w=swap(w,'            self.data[0]=0',"""            self.data[0]=0
            if clear:=getattr(self,'clear92',None): clear()""")
    f=get('native_frame_r91.py')
    f=swap(f,'        self.mode=0',"""        if not self.trace: raise RuntimeError('R92 requires a diagnostic build')
        lib.ba_clear92.argtypes,lib.ba_clear92.restype=[],None
        lib.ba_columns92.argtypes,lib.ba_columns92.restype=[C.POINTER(C.c_uint64),C.c_size_t],C.c_int
        w.clear92=lib.ba_clear92
        self.mode=0""")
    f=swap(f,'        return info',f"""        data=(C.c_uint64*{6+(len(STAGES)+1)*(4+len(COLUMNS))})()
        if not self.lib.ba_columns92(data,len(data)): raise RuntimeError('Leaked R92 state')
        info['columns']=list(data)
        return info""")
    return {'columns92.c':c,'native_frame_r91.py':f,'native_marks_r55.py':w}


def launch(root):
    base=root.parent/'r83-events'
    zig=root.parent/'native-build-tools/ziglang/zig.exe'
    RUN['B']['pin'](8)
    folder=root/'src'
    folder.mkdir(parents=True)
    for src in HERE.glob('*.py'): shutil.copyfile(src,folder/src.name)
    for name,s in sources().items(): (folder/name).write_bytes(s.encode())
    subprocess.run([str(zig),'cc','-O3','-fno-strict-aliasing','-Wall','-Wextra','-Werror',
                    '-target','x86_64-windows-gnu','-shared','-DBA_TRACE91','-I',str(HERE),
                    str(folder/'columns92.c'),'-o',str(root/'trace92.dll')],check=True)
    worker=root/'audit'
    cmd=RUN['command'](base/'0-0-D.command.json',worker,root/'trace92.dll')
    cmd[2]=str(folder/'run-battle.py')
    cmd[cmd.index('--repeat')+1]='3'
    RUN['execute'](cmd,worker)


def gather(root):
    result={'runs':[],'rev':92,'sources':{}}
    result['sources']['frame-columns-r92.h']=digest(HERE/'frame-columns-r92.h')
    for name,s in sources().items():
        src=root/'src'/name
        assert src.read_bytes()==s.encode()
        result['sources'][name]=digest(src)
    ref=read(R83['R78']['EVIDENCE'])
    lib=result['lib']=digest(root/'trace92.dll')
    for i in range(3):
        path=root/'audit'/f'run-{i+1:03}'
        row=R83['pilot'](path,ref,lib,'shadow',i+1)
        r=read(path/'report.json')
        result['runs'].append(dict(row,frame=r['frame_r91'],batches=r['marks_r55']['batches']))
    return result


def unpack(buf):
    assert all(type(v) is int and v>=0 for v in buf)
    n=4+len(COLUMNS)
    assert len(buf)==6+n*(len(STAGES)+1)
    assert buf[2:5]==[0,0,0]
    rows={}
    for i,key in enumerate((*STAGES,'decision_first')):
        ncall,total,links,values,*changed=buf[6+i*n:6+(i+1)*n]
        assert total<=64*ncall and links+values<=total
        assert max(changed[:10])<=links<=sum(changed[:10])
        assert values<=sum(changed[10:]) and max(changed[10:])<=links+values
        rows[key]=dict(calls=ncall,rows=total,links=links,scalar_only=values,
                       changed=dict(zip(COLUMNS,changed,strict=True)))
    return {k:rows[k] for k in ORDER}


def verify(d):
    assert d['rev']==92 and len(d['runs'])==3 and len(bytes.fromhex(d['lib']))==32
    baseline=read(HERE/'evidence/r91-frame.json')
    assert d['sources']['frame-columns-r92.h']==digest(HERE/'frame-columns-r92.h')
    for name,s in sources().items():
        assert hashlib.sha256(s.encode()).hexdigest()==d['sources'][name]
    summary=[]
    for i,r in enumerate(d['runs']):
        frame=r['frame']
        old=baseline['pilot']['trace'][i]
        assert frame['diagnostic'] and frame['sha256']==r['hash_r47']['sha256']==d['lib']
        assert frame['counts']==old['frame']['counts'] and frame['frames']==7200
        assert r['timing_is_diagnostic'] and r['index']==i+1
        assert check(r['digest_r83'])==check(old['digest_r83'])
        buf=frame['columns']
        rows=unpack(buf)
        assert buf[0]>0 and buf[1]>0
        assert frame['counts']['actors']<=buf[0]+buf[1]<=sum(frame['counts'][k] for k in ('party','decision_first','decision_second'))
        assert buf[5]==r['batches']==old['batches']
        for k,v in rows.items():
            assert v['calls']==7200-int(k=='decision_first' and not i)
        summary.append(dict(joined=buf[0],again=buf[1],windows=buf[5],phases=rows))
    return summary


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path)
    p.add_argument('--launch',action='store_true')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.launch: launch(args.root.resolve())
    d=gather(args.root.resolve()) if args.root else read(EVIDENCE)
    result=verify(d)
    if args.write: args.write.write_bytes((json.dumps(d,indent=1)+'\n').encode())
    for v in result:
        print(v['joined'],v['again'],v['windows'])
        for k,row in v['phases'].items():
            print(k,row['rows'],row['links'],row['scalar_only'],{f:n for f,n in row['changed'].items() if n})
