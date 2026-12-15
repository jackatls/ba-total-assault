"""Diagnose the measured standalone R67 workers, without mixing timings."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys
from audit_control_series import HERE, read, digest, samples

R67=runpy.run_path(str(HERE/'summarize-r67.py'))
B=R67['TRIAL']['B']


def prepare(root):
    local=root.parent
    src=local/'r67-combined'
    raw=read(R67['EVIDENCE'])
    assert raw['computed']==R67['verify'](raw)
    jobs=[]
    root.mkdir()
    for arm,key,index in [('combined67','0-0-C',0),('control60','2-0-B',8)]:
        cmd=read(src/f'{key}.command.json')
        rows=read(src/key/'samples.json')
        assert rows==samples(raw['jobs'][index])
        libs={Path(x).name:digest(Path(x)) for x in cmd if x.lower().endswith('.dll')}
        jobs.append(dict(group=arm,libraries=libs,rows=rows))
        B['save'](root/f'{len(jobs):02}-{arm}.command.json',cmd)
    B['save'](root/'series.json',dict(jobs=jobs,order=[j['group'] for j in jobs]))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--zig',type=Path,required=True)
    args=p.parse_args()
    root=args.root.resolve()
    prepare(root)
    def run(script,name,*extra):
        subprocess.run([sys.executable,'-B',HERE/script,'--baseline',root,'--out',root/name,*extra],check=True)
    run('sample-cpu-r45.py','cpu','--zig',args.zig,'--paths','--repeat','15')
    run('profile-allocation-r47.py','calls','--zig',args.zig,'--paths','--arm','combined67')
    run('diagnose-control-r60.py','ticks','--arms','control60','combined67')
    run('profile-allocation-r47.py','census','--zig',args.zig,'--frames','--arm','combined67')
