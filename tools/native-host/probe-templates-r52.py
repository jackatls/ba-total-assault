"""Exercise live template predicates on independent native managed collections."""
import argparse
import ctypes as C
import json
from pathlib import Path
import runpy
import subprocess
import sys

from native_templates_r52 import GROUPS, TemplateQueries, check_layout, field_at
from native_update import P, verify_native_image, sha256

HERE=Path(__file__).resolve().parent
HIGH=0xfedcba9876543210
OTHER=0x1234567876543210
MISSING=0x7777777777777777


def exercise(game,lib):
    host=runpy.run_path(str(HERE/'run-battle.py'))['host']
    r=host.Runtime(game.resolve())
    verify_native_image(r,game)
    classes=check_layout(r)
    templates=TemplateQueries(r,game,lib) if lib else None
    cases={}
    for name,(k,field,lst,holder,kind) in zip(GROUPS,classes,strict=True):
        owner=r.keep(r.object_new(k))
        method=r.method(k,b'HasLogicEffectTemplateId',2)
        if not method: raise RuntimeError('Missing template query')
        values=r.keep(r.object_new(lst))
        r.call(lst,'.ctor',values)
        r.field_set_object(owner,field,values)
        active=field_at(r,holder,16)[0]

        def read(key,skip):
            ident=C.c_uint64(key)
            expired=C.c_uint8(skip)
            argv=(P*2)(C.addressof(ident),C.addressof(expired))
            exc=P()
            ans=r.keep(r.invoke(method,owner,argv,C.byref(exc)))
            if exc.value:
                return r.api('class_get_name',C.c_char_p,P)(r.object_class(r.keep(exc.value))).decode()
            return C.c_bool.from_address(r.unbox(ans)).value

        def add(key,expired):
            entry=r.keep(r.object_new(holder))
            if name=='status':
                C.c_uint64.from_address(entry+0x50).value=key
            else:
                effect=r.keep(r.object_new(kind))
                if name=='dot':
                    f,set_type=field_at(r,kind,64)
                    ids=r.keep(r.object_new(set_type))
                    r.call(set_type,'.ctor',ids)
                    r.field_set_object(effect,f,ids)
                    for ident in (key,key+1):
                        number=C.c_uint64(ident)
                        r.call(set_type,'Add',ids,[C.addressof(number)])
                else:
                    C.c_uint64.from_address(effect+0x78).value=key
                r.field_set_object(entry,active,effect)
            C.c_uint8.from_address(entry+(0x98 if name=='status' else 0x20)).value=expired
            r.call(lst,'Add',values,[entry])
            return entry

        results={}
        def check(tag,key,skip,want):
            actual=read(key,skip)
            if actual!=want: raise AssertionError((name,tag,actual,want))
            results[tag]=actual

        check('empty',0,False,False)
        check('empty_skip',0,True,False)
        first=add(HIGH,True)
        check('expired_skipped',HIGH,True,False)
        check('expired_included',HIGH,False,True)
        check('same_low_word',OTHER,False,False)
        check('multiple_template',HIGH+1,False,name=='dot')
        check('expired_still_skipped',HIGH,True,False)
        add(OTHER,False)
        check('later_active',OTHER,True,True)
        check('different_high_word',HIGH,True,False)
        C.c_uint8.from_address(first+(0x98 if name=='status' else 0x20)).value=0
        check('unexpired_now',HIGH,True,True)
        add(0,False)
        check('zero',0,True,True)
        check('miss',MISSING,False,False)
        r.call(lst,'Add',values,[None])
        check('early_before_null',HIGH,False,True)
        check('late_before_null',0,True,True)
        check('null_holder',MISSING,False,'NullReferenceException')
        check('post_exception',OTHER,False,True)
        r.call(lst,'Clear',values)
        check('cleared',HIGH,True,False)
        add(HIGH,True)
        add(HIGH,False)
        check('duplicate',HIGH,True,True)
        check('expired_first',HIGH,False,True)
        cases[name]=results
    return dict(cases=cases,templates=templates.report() if templates else None)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=('native','check52','templates52'))
    p.add_argument('--baseline',type=Path,help='Optional R51 compare-joint directory to shadow')
    a=p.parse_args()
    if not __debug__: p.error('Assertions required')
    if a.mode:
        lib=None if a.mode=='native' else a.out/(a.mode+'.dll')
        results=exercise(a.game,lib)
        (a.out/(a.mode+'.cases.json')).write_bytes(json.dumps(results).encode())
        return
    bench=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    bench['pin'](8)
    if a.baseline:
        cmd=bench['read'](a.baseline/'01-joint51.command.json')
        cmd[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
        assert Path(cmd[cmd.index('--game')+1]).resolve()==a.game.resolve()
        for key,value in [('--output',a.out/'shadow'),('--repeat',3)]:
            cmd[cmd.index(key)+1]=str(value)
        cmd.extend(['--experimental-templates-r52',str(a.out/'check52.dll')])
        bench['save'](a.out/'shadow.command.json',cmd)
        subprocess.run(cmd,stdout=subprocess.DEVNULL,check=True)
    rows={}
    for mode in ('native','check52','templates52'):
        subprocess.run([sys.executable,'-B',__file__,'--game',a.game,'--out',a.out,'--mode',mode],
                       stdout=subprocess.DEVNULL,check=True)
        file=a.out/(mode+'.cases.json')
        data=json.loads(file.read_bytes())
        if mode=='native': ref=data['cases']
        assert data['cases']==ref
        if mode!='native':
            assert data['templates']['sha256']==sha256(a.out/(mode+'.dll'))
            assert data['templates']['shadow']==(mode=='check52')
        rows[mode]=dict(sha256=sha256(file),templates=data['templates'])
    for q in rows['check52']['templates']['queries'].values():
        assert min(q['hit'],q['miss'],q['excluded'],q['empty'])>0 and q['wrong']==0
    (a.out/'cases.json').write_bytes(json.dumps(dict(cases=ref,comparisons=rows)).encode())
    print(sum(map(len,ref.values())),rows['check52']['templates']['queries'])


if __name__=='__main__': main()
