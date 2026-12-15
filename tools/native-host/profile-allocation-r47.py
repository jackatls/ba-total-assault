"""Measure allocation events reported by the standalone runtime during progression.
This run is instrumented and must not be used for elapsed-time comparisons.
"""
import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/'benchmark-update-series.py'))


def replace(source,anchor,text):
    if source.count(anchor)!=1:raise ValueError(anchor)
    return source.replace(anchor,text)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--zig',type=Path,required=True)
    p.add_argument('--cpu',type=int,default=8)
    p.add_argument('--arm',choices=('both','hash47','joint51','templates52','steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'),default='both')
    p.add_argument('--paths',action='store_true',help='R48 sampled allocation paths')
    p.add_argument('--frames',action='store_true',help='R56 class, size and update for each allocation')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    if args.frames and (args.paths or args.arm not in ('steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68')):
        p.error('Use --frames on steps54, marks55, reserve57, filters58, pools59, control60, stats61, aura62, layout63, iter64, keys66, combined67 or conditions68 without --paths')
    root=args.out.resolve()
    root.mkdir()
    for source in HERE.glob('*.py'):
        shutil.copyfile(source,root/source.name)
    path=root/'run-battle.py'
    text=path.read_text('utf8')
    text=replace(text,'    ready = time.perf_counter()', '''
    from allocation_r47 import AllocationProbe
    if not reuse_data:
        runtime.allocation_probe = AllocationProbe(runtime,args.game)
    probe=runtime.allocation_probe
    probe.begin()
    ready = time.perf_counter()''')
    text=replace(text,'                        advanced = batch.advance(advance_count)',
                 '                        advanced = probe.advance(batch, advance_count)')
    text=replace(text,'                        advanced = marks.advance(batch, advance_count, gc_window is not None)',
                 '''                        from types import SimpleNamespace
                        traced_batch = SimpleNamespace(advance=lambda n: probe.advance(batch, n))
                        advanced = marks.advance(traced_batch, advance_count, gc_window is not None)''')
    text=replace(text,'    controls.finish()','    probe.finish(args.output)\n    controls.finish()')
    path.write_bytes(text.encode())
    subprocess.run([args.zig,'cc','-O3','-Wall','-Wextra','-Werror','-shared','-target','x86_64-windows-gnu',
                    *(['-DBA_FRAME_COUNTS56'] if args.frames else []),
                    HERE/('allocation-r48.c' if args.paths else 'allocation-r47.c'),'-o',root/'alloc.dll'],check=True)
    B['pin'](args.cpu)
    matrix=B['read'](args.baseline/'series.json')
    i=matrix['order'].index(args.arm)
    cmd=B['read'](args.baseline/f'{i+1:02}-{args.arm}.command.json')
    ref=matrix['jobs'][i]['rows'][0]
    cmd[:3]=[sys.executable,'-B',str(path)]
    for flag,value in [('--repeat','3'),('--output',str(root/'diag')),('--engine','native-profile')]:
        cmd[cmd.index(flag)+1]=value
    subprocess.run(cmd,check=True)
    summary=[]
    for i in range(3):
        out=root/'diag'/('run-%03d'%(i+1))
        r=B['read'](out/'report.json')
        assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==1<<args.cpu
        with gzip.open(out/'checkpoints.jsonl.gz','rb')as f:
            digest=hashlib.file_digest(f,'sha256').hexdigest()
        assert digest==ref['checkpoints_sha256']
        assert ref['inputs_sha256']==B['digest']((out/'inputs.jsonl').read_bytes())
        assert ref['casts_sha256']==B['digest'](json.dumps(r['casts'],sort_keys=True).encode())
        records=B['read'](out/'allocation.json')
        kinds=collections.Counter()
        for row in records:kinds[row['label'].partition('<')[0]]+=row['count']
        item=dict(warm=i>0,diagnostic=True,cpu=args.cpu,trace=digest,updates=r['updates'],
                  classes=len(records),total=sum(r['count'] for r in records),
                  payload=sum(r['bytes'] for r in records),groups=kinds.most_common(15),
                  top=records[:25],sha256=B['digest']((out/'allocation.json').read_bytes()))
        if args.arm in ('joint51','templates52','steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
            assert r['completed'] and r['updates']==7200 and r['accepted_steps']==52
            assert not r['original_exe_loaded'] and not r['unity_player_loaded']
            assert r['query_r51']==ref['query_r51'] and r['borrowed_checkpoint']==ref['borrow']
            assert r['templates_r52']==ref.get('templates_r52')
            assert bool(r['templates_r52'])==(args.arm=='templates52')
            assert r.get('steps_r54')==ref.get('steps_r54')
            assert bool(r.get('steps_r54'))==(args.arm in ('steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'))
            item.update(query=r['query_r51'],reader=r['borrowed_checkpoint']['compiled'],
                        templates=r['templates_r52'],arm=args.arm)
            if args.arm in ('steps54','marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'): item.update(steps=r['steps_r54'])
            if args.arm=='conditions68':
                assert r['conditions_r68']==ref['conditions_r68'] and not r['conditions_r68']['diagnostic']
            else: assert r.get('conditions_r68') is None
            if args.arm in ('combined67','conditions68'):
                assert r['hash_r47']==ref['hash_r47'] and not r['hash_r47']['shadow']
            if args.arm in ('stats61','combined67','conditions68'):
                assert r['stats_r61']==ref['stats_r61'] and not r['stats_r61']['diagnostic']
            else: assert r.get('stats_r61') is None
            if args.arm in ('aura62','combined67','conditions68'):
                assert r['aura_r62']==ref['aura_r62'] and not r['aura_r62']['diagnostic']
            else: assert r.get('aura_r62') is None
            if args.arm=='iter64':
                assert r['iter_r64']==ref['iter_r64'] and not r['iter_r64']['diagnostic']
            else: assert r.get('iter_r64') is None
            if args.arm in ('keys66','combined67','conditions68'):
                assert r['keys_r66']==ref['keys_r66'] and not r['keys_r66']['diagnostic']
            else: assert r.get('keys_r66') is None
            if args.arm in ('layout63','combined67','conditions68'):
                assert r['layout_r63']==ref['layout_r63'] and not r['layout_r63']['diagnostic']
            else: assert r.get('layout_r63') is None
            if args.arm in ('control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['control_r60']==ref['control_r60']
            else: assert r.get('control_r60') is None
            if args.arm in ('pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['pools_r59']==ref['pools_r59'] and not r['pools_r59']['diagnostic']
                item['pools']=r['pools_r59']
            else: assert r.get('pools_r59') is None
            if args.arm in ('filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                assert r['filters_r58']==ref['filters_r58'] and not r['filters_r58']['diagnostic']
                item['filters']=r['filters_r58']
            else: assert r.get('filters_r58') is None
            if args.arm=='reserve57':
                assert r['reserve_r57']==ref['reserve_r57'] and not r['reserve_r57']['diagnostic']
                item['reserve']=r['reserve_r57']
            else: assert r.get('reserve_r57') is None
            if args.arm in ('marks55','reserve57','filters58','pools59','control60','stats61','aura62','layout63','iter64','keys66','combined67','conditions68'):
                from native_marks_r55 import check_report
                item['marks']=check_report(r.get('marks_r55'),True)
                assert item['marks']==ref['marks_r55']
            else:
                assert r.get('marks_r55') is None
        summary.append(item)
        print(i,item['total'],item['payload'],item['classes'])
    B['save'](root/'summary.json',summary)

if __name__=='__main__':main()
