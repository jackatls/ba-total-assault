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
PATHS50="""
    probe45.ba_paths_read50.restype=C.POINTER(C.c_uint32*56)
    paths50=probe45.ba_paths_read50()
    data50=collections.Counter()
    for i in range(count45):
        pc=start45[i]
        if pc.phase!=2: continue
        path=[]
        for frame in paths50[i]:
            if not frame: break
            path.append(hex(frame))
        data50[pc.name.decode('ascii','replace'),hex(pc.rva),tuple(path)]+=1
    (args.output/'cpu-paths.json').write_text(json.dumps([[*k,n] for k,n in data50.most_common()]),'utf-8')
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
    p.add_argument('--paths',action='store_true',help='Also collect R50 native CPU call paths')
    p.add_argument('--offsets',action='store_true',help='Use exact PC offsets instead of function starts in the leaf column')
    args=p.parse_args()
    if args.offsets and not args.paths: p.error('--offsets requires --paths')
    if not __debug__ or args.repeat<2: p.error('Run with checks enabled and at least one warm round')
    root=args.out.resolve()
    root.mkdir()
    for src in HERE.glob('*.py'):shutil.copyfile(src,root/src.name)
    path=root/'run-battle.py'
    text=path.read_text('utf8')
    text=once(text,'    ready = time.perf_counter()',BEGIN+'\n    ready = time.perf_counter()')
    text=once(text,'                        advanced = batch.advance(advance_count)',
        '                        probe45.ba_sample_area(2)\n                        advanced = batch.advance(advance_count)\n                        probe45.ba_sample_area(1)')
    mark_line='                        advanced = marks.advance(batch, advance_count, gc_window is not None)'
    text=once(text,mark_line,'                        probe45.ba_sample_area(2)\n'+mark_line+'\n                        probe45.ba_sample_area(1)')
    text=once(text,'    controls.finish()',END+(PATHS50 if args.paths else '')+'\n    controls.finish()')
    path.write_bytes(text.encode())
    extra=['-DBA_PATHS50','-lpsapi'] if args.paths else []
    if args.offsets: extra.append('-DBA_OFFSETS63')
    subprocess.run([args.zig,'cc','-O3','-Wall','-Wextra','-Werror','-shared','-target','x86_64-windows-gnu',
                    HERE/'sample-cpu-r45.c',*extra,'-o',root/'sample.dll'],check=True)
    B['pin'](args.cpu)
    source=B['read'](args.baseline/'series.json')['jobs'][0]
    arm=source['group']
    if arm not in ('both','reader49','joint51','templates52','steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68') or (not args.paths and arm!='both'):
        raise ValueError('Use R40 both, or reader49/joint51/templates52/steps54/marks55/reserve57/filters58/pools59/control60/stats61/aura62/layout63/iter64/keys66/combined67/conditions68 with --paths')
    cmd=B['read'](args.baseline/f'01-{arm}.command.json')
    ref=source['rows'][0]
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
        if args.paths:
            assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            layer=r['update_optimization']
            while layer and layer['name']!='direct_native_passive_entry_scan':
                layer=layer.get('other_optimizations')
            assert layer and layer['helper_sha256']==source['libraries']['passive2.dll']
            compiled=(r.get('borrowed_checkpoint') or {}).get('compiled')
            assert bool(compiled)==(arm!='both')
            if compiled: assert compiled==ref['borrow']['compiled']
            if arm=='conditions68':
                assert r['conditions_r68']==ref['conditions_r68'] and not r['conditions_r68']['diagnostic']
            else: assert r.get('conditions_r68') is None
            if arm in ('combined67','conditions68'):
                assert r['hash_r47']==ref['hash_r47'] and not r['hash_r47']['shadow']
            if arm in ('stats61','combined67','conditions68'):
                assert r['stats_r61']==ref['stats_r61'] and not r['stats_r61']['diagnostic']
            else: assert r.get('stats_r61') is None
            if arm in ('aura62','combined67','conditions68'):
                assert r['aura_r62']==ref['aura_r62'] and not r['aura_r62']['diagnostic']
            else: assert r.get('aura_r62') is None
            if arm=='iter64':
                assert r['iter_r64']==ref['iter_r64'] and not r['iter_r64']['diagnostic']
            else: assert r.get('iter_r64') is None
            if arm in ('keys66','combined67','conditions68'):
                assert r['keys_r66']==ref['keys_r66'] and not r['keys_r66']['diagnostic']
            else: assert r.get('keys_r66') is None
            if arm in ('layout63','combined67','conditions68'):
                assert r['layout_r63']==ref['layout_r63'] and not r['layout_r63']['diagnostic']
            else: assert r.get('layout_r63') is None
            if arm in ('control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['control_r60']==ref['control_r60']
            else: assert r.get('control_r60') is None
            if arm in ('pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['pools_r59']==ref['pools_r59'] and not r['pools_r59']['diagnostic']
            else: assert r.get('pools_r59') is None
            if arm in ('filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['filters_r58']==ref['filters_r58'] and not r['filters_r58']['diagnostic']
            else: assert r.get('filters_r58') is None
            if arm=='reserve57':
                assert r['reserve_r57']==ref['reserve_r57'] and not r['reserve_r57']['diagnostic']
            else: assert r.get('reserve_r57') is None
            if arm in ('marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                from native_marks_r55 import check_report
                assert check_report(r.get('marks_r55'),True)==ref['marks_r55']
            else:
                assert r.get('marks_r55') is None
            for key,lib,enabled in [('query_r51','query51.dll',arm in ('joint51','templates52','steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68')),
                                    ('templates_r52','templates52.dll',arm=='templates52'),
                                    ('steps_r54','steps54.dll',arm in ('steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'))]:
                value=r.get(key)
                assert value==ref.get(key) and bool(value)==enabled
                if enabled:
                    field='diagnostic' if key=='steps_r54' else 'shadow'
                    assert not value[field] and value['sha256']==source['libraries'][lib]
            traces=B['read'](out/'cpu-paths.json')
            assert sum(n for *_,n in traces)==totals[1]
            per_run[-1].update(paths_sha256=B['digest']((out/'cpu-paths.json').read_bytes()),
                               input_sha256=ref['inputs_sha256'],casts_sha256=ref['casts_sha256'])
        if j:
            for area,name,rva,n in rows:
                by_area[area][name,rva]+=n
    summary=dict(diagnostic=True,cpu=args.cpu,per_run=per_run)
    if args.offsets: summary['pc']='instruction'
    if args.paths:
        summary.update(arm=arm,probe_sha256=B['digest']((root/'sample.dll').read_bytes()))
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
