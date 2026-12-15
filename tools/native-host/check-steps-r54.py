"""Read actual native manager list transitions in isolated small edge cases.
The iterator is a real generated enumerator in the completed state. Its Current
is set to real managed wait objects. This is not a battle or timing sample.
"""
import argparse
import ctypes as C
import json
from pathlib import Path
import runpy
import subprocess
import sys

from native_update import P,verify_native_image,sha256
from native_templates_r52 import field_at

HERE=Path(__file__).resolve().parent


def exercise(game,library,cleanup):
    host=runpy.run_path(str(HERE/'run-battle.py'))['host']
    r=host.Runtime(game.resolve())
    base=verify_native_image(r,game)
    api=r.api
    def new(typ):return r.keep(r.object_new(typ))
    def ptr(obj,off):return P.from_address(obj+off).value
    def cls(typ):return api('class_get_name',C.c_char_p,P)(typ).decode()
    if library:
        from native_steps_r54 import install
        install(r,game,library)
        from native_coroutines import install_coroutine_closures
        install_coroutine_closures(r,game)
        from native_coroutine_cleanup import install_coroutine_cleanup
        install_coroutine_cleanup(r,game,cleanup)
    mgr=r.resolve('MX.Logic.Coroutine.BattleCoroutineManager, BlueArchive')
    def manager():
        m=new(mgr)
        r.call(mgr,'.ctor',m)
        return m
    m=manager()
    r.call(mgr,'Update',m)
    r.call(mgr,'LateUpdate',m)
    info=r.resolve('MX.Logic.Coroutine.BattleCoroutineManager+CoroutineInfo, BlueArchive')
    dep,late,frames=[ptr(base,k)for k in (0xdd5f8e8,0xdd5f900,0xdd5f908)]
    get_class=api('image_get_class',P,P,C.c_size_t)
    image=api('class_get_image',P,P)(mgr)
    method=api('class_get_method_from_name',P,P,C.c_char_p,C.c_int)
    for idx in range(api('image_get_class_count',C.c_size_t,P)(image)):
        klass=get_class(image,idx)
        if cls(klass)=='<CoDurationCheck>d__17':
            mv=method(klass,b'MoveNext',0)
            if mv and ptr(mv,0)==base+0x12d9590:
                iterator=klass
                break
    else: raise ValueError('iterator not found')

    assert [cls(x) for x in (dep,late,frames)]==['WaitForCoroutine','WaitForLateUpdate','WaitForPreUpdate']
    enumerator=field_at(r,info,16)[0]
    current=field_at(r,iterator,24)[0]
    dependency=field_at(r,dep,24)[0]
    integer=C.c_int32.from_address
    cases={}
    def check(name,setup,phases):
        owner=manager()
        active=ptr(owner,16)
        ids={}
        iters=[]
        for i,(kind,wait,stop) in enumerate(setup):
            it=new(iterator)
            integer(it+16).value=-1
            iters.append(it)
            entry=new(info)
            ids[entry]=i
            r.field_set_object(entry,enumerator,it)
            integer(entry+24).value=wait
            C.c_uint8.from_address(entry+28).value=stop
            if kind:
                obj=new(kind)
                if kind==dep:
                    r.field_set_object(obj,dependency,iters[0])
                r.field_set_object(it,current,obj)
            r.call(r.object_class(active),'Add',active,[entry])
        def snapshot():
            count=integer(active+24).value
            entries=[ptr(ptr(active,16),32+8*i) for i in range(count)]
            return dict(active=[[ids[e],integer(e+24).value] for e in entries],version=integer(active+28).value,
                        pending=integer(ptr(owner,24)+24).value)
        rows=[snapshot()]
        for phase in phases:
            r.call(mgr,'Update' if phase=='u' else 'LateUpdate',owner)
            rows.append(snapshot())
        cases[name]=rows

    check('empty', [], 'ul')
    check('finished', [(None,0,0)], 'ul')
    check('pre_countdown', [(frames,2,0)], 'lululu')
    check('late_countdown', [(late,2,0)], 'ululul')
    check('wait_dependency', [(frames,1,0),(dep,0,0)], 'ululul')
    check('cancelled', [(frames,8,1),(late,7,1)], 'ul')
    check('mixed', [(frames,2,0),(late,1,0),(None,0,0),(frames,5,1),(dep,0,0)], 'ulululul')
    check('negative', [(frames,-3,0),(late,-1,0)], 'ul')
    assert cases['wait_dependency'][1]['active']==[[0,0],[1,0]]
    assert cases['wait_dependency'][3]['active']==[[1,0]]
    assert not cases['wait_dependency'][-1]['active']
    assert all(not rows[-1]['active'] for rows in cases.values())
    return cases


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game',type=Path,required=True)
    parser.add_argument('--cleanup',type=Path,required=True)
    parser.add_argument('--root',type=Path,required=True)
    parser.add_argument('--mode',choices=('native','steps54'))
    a=parser.parse_args()
    if not __debug__: parser.error('Assertions required')
    lib=a.root/'steps54.dll'
    if a.mode:
        data=exercise(a.game.resolve(),lib if a.mode=='steps54' else None,a.cleanup)
        (a.root/(a.mode+'.edges.json')).write_bytes(json.dumps(data).encode())
        return
    proofs={}
    for mode in ('native','steps54'):
        subprocess.run([sys.executable,'-B',__file__,'--game',a.game,'--root',a.root,
                        '--cleanup',a.cleanup,'--mode',mode],check=True)
        file=a.root/(mode+'.edges.json')
        proofs[mode]=sha256(file)
    assert proofs['native']==proofs['steps54']
    cases=json.loads(file.read_bytes())
    summary=dict(digests=proofs,library=sha256(lib),cleanup=sha256(a.cleanup),cases=cases)
    (a.root/'edges.json').write_bytes(json.dumps(summary,indent=1).encode())
    print(len(cases),'cases',sum(len(v)-1 for v in cases.values()),'calls')


if __name__=='__main__':
    main()
