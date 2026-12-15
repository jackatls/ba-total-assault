"""Keep the R68 search, allocation probes, and stage timings separate."""
import argparse
from pathlib import Path
import runpy
import subprocess
import sys

from audit_control_series import HERE, read
T=runpy.run_path(str(HERE/'run-conditions-r68.py'))
B=T['B']


def search(root):
    B['pin'](10)
    cmd=read(root.parent/'r67-combined/search.command.json')
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    cmd[cmd.index('--output')+1]=str(root/'search-conditions')
    cmd[cmd.index('--update-profile')+1]='conditions68'
    cmd+=['--conditions-r68',str(root/'live/conditions68.dll')]
    assert not (root/'search-conditions').exists()
    B['save'](root/'search.command.json',cmd)
    subprocess.run(cmd,check=True)


def shadow(root):
    B['pin'](8)
    folder=root/'extra'
    folder.mkdir()
    for case in read(T['R67']['REF'])['eq']['cases']:
        if case['seed']==371: continue
        seed=str(case['seed'])
        T['launch'](root.parent/'r67-combined'/(seed+'.command.json'),folder/seed,root/'live/trace68.dll')
        r=read(folder/seed/'report.json')
        assert r['timing_is_diagnostic'] and r['accepted_steps']==case['casts']
        print('checked',seed,r['conditions_r68']['counts'],flush=True)


def profile(root,zig):
    inputs=root/'candidate'
    inputs.mkdir()
    matrix=read(root/'series.json')
    job=matrix['jobs'][0]
    new=read(root/'0-0-D/samples.json')
    for i,row in enumerate(new):
        row['conditions_r68']=read(root/f'0-0-D/run-{i+1:03}/report.json')['conditions_r68']
    matrix['jobs']=[dict(group='conditions68',rows=new,libraries=job['libraries']),job]
    matrix['order']=['conditions68','combined67']
    B['save'](inputs/'series.json',matrix)
    B['save'](inputs/'01-conditions68.command.json',read(root/'0-0-D.command.json'))
    B['save'](inputs/'02-combined67.command.json',read(root/'01-combined67.command.json'))
    def run(script,dest,*args):
        subprocess.run([sys.executable,'-B',HERE/script,'--baseline',inputs,'--out',inputs/dest,*args],check=True)
    run('profile-allocation-r47.py','census','--zig',zig,'--frames','--arm','conditions68')
    run('diagnose-control-r60.py','ticks','--arms','combined67','conditions68')
    run('sample-cpu-r45.py','cpu','--zig',zig,'--paths','--repeat','15')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--zig',type=Path,required=True)
    args=p.parse_args()
    root=args.root.resolve()
    if not (root/'3-3-D/samples.json').exists(): p.error('Run the four series first')
    search(root)
    profile(root,args.zig)
    shadow(root)
