"""Compare real managed enum containers on pristine, shadow and fast paths."""
import argparse
import ctypes as C
import json
from pathlib import Path
import runpy
import subprocess
import sys

from native_query_r51 import SIDE, check_types
from native_update import verify_native_image, install_status_query, P, sha256

HERE=Path(__file__).resolve().parent


def exercise(game,lib):
    host=runpy.run_path(str(HERE/'run-battle.py'))['host']
    r=host.Runtime(game.resolve())
    base=verify_native_image(r,game)
    check_types(r)
    if lib:
        install_status_query(r,game,lib)
    slot=r.api('field_get_offset',C.c_size_t,P)
    fields=r.api('class_get_fields',P,P,P)
    def attach(owner,klass,offset):
        it=P()
        while f:=fields(klass,C.byref(it)):
            if slot(f)==offset:
                t=r.api('field_get_type',P,P)(f)
                k=r.api('class_from_type',P,P)(t)
                value=r.keep(r.object_new(k))
                r.call(k,'.ctor',value)
                r.field_set_object(owner,f,value)
                return k,value
        raise RuntimeError('Missing native collection')
    def call(pair,key,*values):
        k,owner=pair
        args=[C.c_uint32(x) for x in values]
        return r.call(k,key,owner,[C.addressof(x) for x in args])
    def raw(method,processor,uid,expired):
        key=C.c_int32(uid)
        flag=C.c_bool(expired)
        argv=(P*2)(C.addressof(key),C.addressof(flag))
        exc=P()
        ans=r.keep(r.invoke(method,processor,argv,C.byref(exc)))
        if exc.value: raise RuntimeError('Status query failed')
        return C.c_bool.from_address(r.unbox(ans)).value
    k=r.resolve('MX.Logic.BattleEntities.StatusProcessor, BlueArchive')
    proc=r.keep(r.object_new(k))
    method=r.method(k,b'HasStatus',2)
    if not method: raise RuntimeError('Missing native HasStatus')
    shortcuts=attach(proc,k,40)
    attach(proc,k,16)
    statuses=[]
    def test_list():
        for key in (0,1,2,3,1100,1110,-1,0x80000000):
            for expired in (True,False):
                statuses.append(raw(method,proc,key,expired))
    test_list()
    for key in (1,1100,1110,-1,0x80000000,1100):
        call(shortcuts,'Add',key)
        test_list()
    for key in (1100,1100,3,1,-1):
        call(shortcuts,'Remove',key)
        test_list()
    call(shortcuts,'Clear')
    test_list()
    klass=r.resolve('MX.Logic.Battles.CharacterGroupTargetSideMapping, BlueArchive')
    obj=r.keep(r.object_new(klass))
    first,second=[attach(obj,klass,o) for o in (16,24)]
    query=C.CFUNCTYPE(C.c_uint32,P,C.c_uint32,C.c_uint32,P)(base+SIDE)
    sides=[]
    def test_map():
        for key in (0,1,2,3,4,5,6,7,0x80000001,0xffffffff):
            for bits in (0,1,2,3,4,5,8,16,0x80000000,0xffffffff):
                sides.append(query(obj,key,bits,None))
    test_map()
    for coll,key,value in ((first,1,5),(second,1,3),(first,0x80000001,2),
                           (first,4,1),(first,7,8),(second,0xffffffff,0x80000000),
                           (first,1,6),(second,1,0),(first,0,0xffffffff)):
        call(coll,'set_Item',key,value)
        test_map()
    for coll,key in ((first,1),(second,1),(first,5),(first,7)):
        call(coll,'Remove',key)
        test_map()
    call(first,'set_Item',1,3)
    call(first,'set_Item',5,9)
    test_map()
    for coll in (first,second):
        call(coll,'Clear')
        test_map()
    report=r.live_queries.report() if lib else None
    return dict(statuses=statuses,sides=sides,query=report)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mode',choices=('native','check51','query51'))
    p.add_argument('--baseline',type=Path,help='Optionally shadow the first R40 both command for three rounds')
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
        src=bench['read'](a.baseline/'01-both.command.json')
        src[:3]=[sys.executable,'-B',str(HERE/'run-battle.py')]
        assert Path(src[src.index('--game')+1]).resolve()==a.game.resolve()
        for key,value in [('--output',a.out/'shadow'),('--repeat',3),
                          ('--experimental-status-query',a.out/'check51.dll')]:
            src[src.index(key)+1]=str(value)
        bench['save'](a.out/'shadow.command.json',src)
        subprocess.run(src,stdout=subprocess.DEVNULL,check=True)
    all_rows={}
    for mode in ('native','check51','query51'):
        subprocess.run([sys.executable,'-B',__file__,'--game',a.game,'--out',a.out,'--mode',mode],
                       stdout=subprocess.DEVNULL,check=True)
        file=a.out/(mode+'.cases.json')
        data=json.loads(file.read_bytes())
        if mode=='native':
            ref=data
        assert data['statuses']==ref['statuses'] and data['sides']==ref['sides']
        assert set(data['statuses'])=={True,False} and set(data['sides'])=={6,8,14,16}
        assert bool(data['query'])==(mode!='native')
        if mode!='native':
            assert data['query']['sha256']==sha256(a.out/(mode+'.dll'))
            assert data['query']['shadow']==(mode=='check51')
        all_rows[mode]=dict(sha256=sha256(file),query=data['query'])
    q=all_rows['check51']['query']
    assert 0<q['list_found']<q['list_checks'] and 0<q['side_found']<q['side_checks']
    result=dict(native=ref,comparisons=all_rows)
    (a.out/'cases.json').write_bytes(json.dumps(result).encode())
    print(len(ref['statuses']),len(ref['sides']),q)
if __name__=='__main__':main()
