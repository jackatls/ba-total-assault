"""Diagnostic only. Run the offline baseline command in an isolated copy with CPU sampling.
No samples or processor time from this process belong in the speed comparison.
"""
import argparse, collections, gzip, hashlib, json, runpy, shutil, subprocess, sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/'benchmark-update-series.py'))
BEGIN="""
    class Location45(C.Structure):
        _fields_=[("phase",C.c_uint32),("rva",C.c_uint32),("name",C.c_char*64)]
    probe45=C.CDLL(str(Path(__file__).with_name('sample.dll')))
    if not probe45.ba_sample_begin(): raise RuntimeError('CPU sample startup')
    probe45.ba_sample_area(1)
"""
END="""
    import collections
    start45=C.POINTER(Location45)()
    count45=probe45.ba_sample_end(C.byref(start45))
    if count45<=0: raise RuntimeError('CPU sample failure')
    freq45=collections.Counter((r.phase,r.name.decode('ascii','replace'),hex(r.rva)) for r in start45[:count45])
    (args.output/'samples.json').write_text(json.dumps([[*k,n] for k,n in freq45.most_common()]),'utf-8')
"""
def once(t,a,b):
    if t.count(a)!=1:raise ValueError(a)
    return t.replace(a,b)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--zig',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=8)
    p.add_argument('--repeat',type=int,default=7)
    args=p.parse_args()
    root=args.out.resolve()
    root.mkdir()
    for src in HERE.glob('*.py'):shutil.copyfile(src,root/src.name)
    path=root/'run-battle.py'
    text=path.read_text('utf8')
    text=once(text,'    ready = time.perf_counter()',BEGIN+'\n    ready = time.perf_counter()')
    text=once(text,'                        advanced = batch.advance(advance_count)',
        '                        probe45.ba_sample_area(2)\n                        advanced = batch.advance(advance_count)\n                        probe45.ba_sample_area(1)')
    text=once(text,'    controls.finish()',END+'\n    controls.finish()')
    path.write_bytes(text.encode())
    subprocess.run([args.zig,'cc','-O3','-Wall','-Wextra','-Werror','-shared','-target','x86_64-windows-gnu',HERE/'sample-cpu-r45.c','-o',root/'sample.dll'],check=True)
    B['pin'](args.cpu)
    cmd=B['read'](args.baseline/'01-both.command.json')
    ref=B['read'](args.baseline/'series.json')['jobs'][0]['rows'][0]
    cmd[:3]=[sys.executable,'-B',str(path)]
    for flag,value in [('--repeat',str(args.repeat)),('--output',str(root/'diag')),('--engine','native-profile')]:
        cmd[cmd.index(flag)+1]=value
    subprocess.run(cmd,check=True)
    by_area=[collections.Counter() for _ in range(3)]
    per_run=[]
    for j in range(args.repeat):
        out=root/'diag'/('run-%03d'%(j+1))
        r=B['read'](out/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==1<<args.cpu
        with gzip.open(out/'checkpoints.jsonl.gz','rb')as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        assert digest==ref['checkpoints_sha256']
        assert ref['inputs_sha256']==B['digest']((out/'inputs.jsonl').read_bytes())
        assert ref['casts_sha256']==B['digest'](json.dumps(r['casts'],sort_keys=True).encode())
        rows=B['read'](out/'samples.json')
        totals=[sum(n for a,_,_,n in rows if a==x)for x in (1,2)]
        per_run.append(dict(warm=j>0,host=totals[0],native=totals[1],state=digest))
        if j:
            for area,name,rva,n in rows:
                by_area[area][name,rva]+=n
    summary=dict(diagnostic=True,cpu=args.cpu,per_run=per_run)
    for i,key in ((1,'host'),(2,'native')):
        c=by_area[i]
        modules=collections.Counter()
        for (name,rva),count in c.items():modules[name]+=count
        summary[key]=dict(count=sum(c.values()),modules=modules.most_common(20),
                          functions=[[*k,n]for k,n in c.most_common(64)])
    B['save'](root/'summary.json',summary)
    print(summary['native']['count'],summary['native']['modules'][:8])
    print(summary['native']['functions'][:14])
if __name__=='__main__':main()
