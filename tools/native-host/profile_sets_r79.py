"""Build an unambiguous profile input for two distinct libraries called fast.dll."""
from collections import Counter
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

from audit_control_series import HERE, read, digest

RUN=runpy.run_path(str(HERE/'run-sets-r79.py'))
B=RUN['B']
GROUPS=dict(entities={'0x1403010'},effects={'0x1431e40'},passive={'0x12db220'},
            target={'0x131dee0'},set_queries={'0x5a92e80','0x5a9ec50'},timers={'0x15eb930','0x15ec420'})


def run(root,*,work=None,label='79',aliases=()):
    work=work or root/'second'
    profile=work/('inputs'+label)
    profile.mkdir()
    command=read(work/'0-0-D.command.json')
    for arg,alias in (('passive-scan','passive2.dll'),('keys-r66','sets79.dll'),*aliases):
        pos=command.index('--experimental-'+arg)+1
        dest=profile/alias
        shutil.copyfile(command[pos],dest)
        assert digest(Path(command[pos]))==digest(dest)
        command[pos]=str(dest)
    libs={Path(x).name:digest(Path(x)) for x in command if x.lower().endswith('.dll')}
    assert len(libs)==sum(x.lower().endswith('.dll') for x in command)
    ref=read(work/'0-0-D/samples.json')
    job=dict(group='combined67',rows=ref,libraries=libs)
    B['save'](profile/'series.json',dict(jobs=[job],order=['combined67']))
    B['save'](profile/'01-combined67.command.json',command)
    subprocess.run([sys.executable,'-B',HERE/'sample-cpu-r45.py','--baseline',profile,
                    '--out',root/('cpu'+label),'--zig',root.parent/'native-build-tools/ziglang/zig.exe',
                    '--repeat','15','--paths','--cpu','8'],check=True)


def gather(root,*,work=None,label='79',groups=None):
    dest=root/('cpu'+label)
    work=work or root/'second'
    summary=read(dest/'summary.json')
    assert summary['diagnostic'] and summary['cpu']==8 and summary['arm']=='combined67'
    ref=read(work/'0-0-D/samples.json')[0]
    raw=[]
    for j,r in enumerate(summary['per_run'],1):
        path=dest/'diag'/f'run-{j:03}'
        rep=read(path/'report.json')
        assert rep['keys_r66']==ref['keys_r66']
        assert r['state']==ref['checkpoints_sha256'] and r['warm']==(j>1)
        records=path/'cpu-paths.json'
        assert digest(records)==r['paths_sha256']
        counts=Counter()
        for mod,pc,stack,n in read(records):
            counts['total']+=n
            for k,sites in (groups or GROUPS).items():
                if sites.intersection(stack): counts[k]+=n
            if mod in ('sets79.dll','passive2.dll','pools59.dll','filters58.dll'):
                counts[mod]+=n
        raw.append(dict(paths=digest(records),counts=dict(counts)))
    return raw


def verify(raw):
    assert len(raw)==15
    c=Counter()
    for j,row in enumerate(raw):
        assert len(row['paths'])==64
        t=row['counts']
        assert t['total']>0 and all(type(n)==int and 0<=n<=t['total'] for n in t.values())
        if j: c.update(t)
    assert all(c[k]>0 for k in ('entities','effects','passive','sets79.dll','passive2.dll','pools59.dll'))
    return dict(c)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    root=Path(sys.argv[1]).resolve()
    run(root)
    print(verify(gather(root)))
