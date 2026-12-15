"""Compare both pure hash overloads before/after installation; no battle timings."""
import argparse
import ctypes as C
import json
from pathlib import Path
import runpy
from native_hash_r47 import HashWindow, SITES
from native_update import verify_native_image

P = C.c_void_p
Runtime = runpy.run_path(str(Path(__file__).with_name('restore-setting.py')))['Runtime']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--game',required=True,type=Path)
    p.add_argument('--hash-r47',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    args=p.parse_args()
    runtime=Runtime(args.game.resolve())
    base=verify_native_image(runtime,args.game)
    text,blob=[C.CFUNCTYPE(C.c_uint64,P,P)(base+rva)for rva,*_ in SITES]
    corlib=runtime.api('get_corlib',P)()
    byte=runtime.api('class_from_name',P,P,C.c_char_p,C.c_char_p)(corlib,b'System',b'Byte')
    alloc=runtime.api('array_new',P,P,C.c_size_t)
    def make(data):
        array=runtime.keep(alloc(byte,len(data)))
        if data:C.memmove(array+32,data,len(data))
        return array
    strings=[None,'','a','é','e\u0301','漢字','角色','🎵','a'*127,'a'*128,'a'*129,'a'*512]
    samples=[bytes(i%251 for i in range(n))for n in (0,1,2,15,16,31,32,33,64,127,128,255,256,257,2048)]
    def convert(s):return None if s is None else runtime.string(s)
    str_ref=[text(convert(s),None)for s in strings]
    raw_ref=[blob(make(b),None)for b in samples]
    a=make(b'abcd')
    b=make(b'abce')
    ref=[blob(x,None) for x in (a,b)]
    assert ref[0]!=ref[1]
    window=HashWindow(runtime,args.game,args.hash_r47)
    results=[]
    for check in [True,False]:
        window.begin(check)
        for i in range(5):
            for s,v in zip(strings,str_ref):
                assert text(convert(s),None)==v
                assert text(convert(s),None)==v
            for buf,v in zip(samples,raw_ref):
                assert blob(make(buf),None)==v
                assert blob(make(buf),None)==v
            for j in [0,1,1,0]:
                C.c_uint8.from_address(a+35).value=100+j
                assert blob(a,None)==ref[j]
        report=window.end()
        assert min(report[k]for k in ('text_hits','bytes_hits','text_miss','bytes_miss',
                                      'text_bypass','bytes_bypass'))>0
        results.append(report)
    doc=dict(strings=len(strings),buffers=len(samples),mutation_checks=40,passes=results)
    with args.output.open('x',encoding='utf8')as f:json.dump(doc,f,indent=1)
    print(doc)


if __name__=='__main__':
    main()
