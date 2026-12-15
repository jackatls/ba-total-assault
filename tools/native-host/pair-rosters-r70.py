"""Within-worker R70 sensitivity check. Separate from independent-process timing.
Both arms use the same R58 and R69 libraries. Only the two collection loops differ.
"""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
B=runpy.run_path(str(HERE/'benchmark-update-series.py'))
S=runpy.run_path(str(HERE/'summarize-r52.py'))
ORDERS=('A'+'ABBA'*4,'B'+'BAAB'*4)


def prepare_worker(source,order):
    anchor="""            runtime.filters58 = Filters(runtime, args.game, filter_path)
        filters = runtime.filters58"""
    assert source.count(anchor)==1
    source=source.replace(anchor,f"""            from native_rosters_r70 import SITES
            regions=[(runtime.dll._handle+site,end-site) for site,end,*_ in SITES]
            before=[C.string_at(a,n) for a,n in regions]
            runtime.filters58 = Filters(runtime, args.game, filter_path)
            after=[C.string_at(a,n) for a,n in regions]
            assert all(a!=b for a,b in zip(before,after,strict=True))
            assert not runtime.filters58.trace and not runtime.filters58.rosters
            runtime.pair70=iter({order!r}),regions,{{'A':before,'B':after}}
        modes,regions,variants=runtime.pair70
        mode70=next(modes)
        from native_update import write_code
        for (addr,n),value in zip(regions,variants[mode70],strict=True):
            write_code(addr,value)
            assert C.string_at(addr,n)==value
        filters=runtime.filters58""")
    return source


def run(root,baseline,collect=False,*,prepare=prepare_worker):
    if not collect:
        B['pin'](10)
        root.mkdir()
    elif not root.is_dir() or (root/'pairs.json').exists():
        raise ValueError('Collect requires complete raw workers and no existing summary')
    ref=B['read'](baseline/'0-0-D/samples.json')[0]
    cmd=B['read'](baseline/'0-0-D.command.json')
    common=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)
    jobs=[]
    for j,order in enumerate(ORDERS):
        folder=root/f'pair-{j+1}'
        if not collect:
            folder.mkdir()
            for f in HERE.glob('*.py'):
                shutil.copyfile(f,folder/f.name)
        script=folder/'run-battle.py'
        source=(HERE/'run-battle.py').read_text('utf8')
        source=prepare(source,order)
        anchor='                  filters_r58=filters.report() if filters else None,'
        assert source.count(anchor)==1
        source=source.replace(anchor,anchor+' pair_mode70=mode70,')
        if not collect:
            script.write_bytes(source.encode())
        assert script.read_bytes()==source.encode()
        command=cmd[:]
        command[:3]=[sys.executable,'-B',str(script)]
        for key,val in (('--output',str(folder/'runs')),('--repeat',str(len(order)))):
            command[command.index(key)+1]=val
        if not collect:
            subprocess.run(command,check=True)
        assert len(list((folder/'runs').glob('run-*/report.json')))==len(order)
        rows=[]
        pid=None
        for i,arm in enumerate(order):
            path=folder/'runs'/f'run-{i+1:03}'
            report=B['read'](path/'report.json')
            if pid is None: pid=report['worker_pid']
            assert report['worker_pid']==pid and report['pair_mode70']==arm and not report.get('conditions_r68')
            row=B['sample'](path,common,i)
            for k in ('checkpoints_sha256','inputs_sha256','casts_sha256','marks_r55','steps_r54','query_r51','borrow','filters_r58','pools_r59','control_r60'):
                assert ref[k]==row[k]
            assert row['keys_r66']==ref['keys_r66']
            rows.append(dict(row,arm=arm))
        job=dict(order=order,rows=rows,source_sha256=B['digest'](script.read_bytes()))
        S['pack_samples'](job)
        jobs.append(job)
        print(order,[round(r['total_ms'],2) for r in rows],flush=True)
    B['save'](root/'pairs.json',jobs)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--collect',action='store_true',help='Check and summarize both existing raw workers without launching')
    args=p.parse_args()
    if not __debug__: p.error('Assertions required')
    run(args.out.resolve(),args.baseline.resolve(),args.collect)
