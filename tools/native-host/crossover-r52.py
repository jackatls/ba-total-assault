"""Secondary same-process check. A calls the original predicates via the
dispatcher, B uses the direct template scan. Never use for official latency."""
import argparse
import hashlib
from pathlib import Path
import runpy
import shutil
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
B = runpy.run_path(str(HERE/'benchmark-update-series.py'))
ORDER = 'A' + ('ABBA' + 'BAAB') * 6


def substitute(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--zig',type=Path,required=True)
    args = parser.parse_args()
    args.cpu, args.seed, args.casts, args.checkpoint, args.frames = 10, 371, 52, 600, 7200
    root = args.root.resolve()
    out = root/'crossover'
    out.mkdir()
    for source in HERE.glob('*.py'):
        shutil.copyfile(source, out/source.name)
    path = out/'run-battle.py'
    text = path.read_text('utf8')
    if not __debug__: parser.error('Assertions required')
    library=out/'alternate.dll'
    subprocess.run([args.zig,'cc','-O3','-Wall','-Wextra','-Werror','-shared','-target',
                    'x86_64-windows-gnu','-DBA_TEMPLATES_CROSSOVER',HERE/'native-templates-r52.c',
                    '-o',library],check=True)
    text = substitute(text, '            runtime = worker(args, runtime)',
                      f"            args.arm = {ORDER!r}[index]\n"
                      "            runtime = worker(args, runtime)")
    text = substitute(text, "    status_query = getattr(args, 'experimental_status_query', None)",
                      "    arm52 = runtime.templates_r52.lib.ba_templates_control52\n"
                      "    arm52.argtypes, arm52.restype = [C.c_uint], C.c_uint\n"
                      "    if arm52(args.arm=='B') != (args.arm=='B'): raise RuntimeError('Arm mismatch')\n"
                      "    status_query = getattr(args, 'experimental_status_query', None)")
    text = substitute(text, '                  templates_r52=template_report,',
                      '                  crossover_r52=args.arm, templates_r52=template_report,')
    path.write_bytes(text.encode())
    B['pin'](args.cpu)
    ref=B['read'](root/'compare/series.json')['jobs'][0]['rows'][0]
    cmd=B['read'](root/'compare/01-templates52.command.json')
    cmd[:3]=[sys.executable, '-B',str(path)]
    cmd[cmd.index('--experimental-templates-r52')+1]=str(library)
    for flag, value in [('--repeat',str(len(ORDER))),('--output',str(out/'data'))]:
        cmd[cmd.index(flag)+1]=value
    subprocess.run(cmd,check=True)
    rows=[]
    worker=None
    for i,arm in enumerate(ORDER):
        folder=out/'data'/f'run-{i+1:03}'
        report=B['read'](folder/'report.json')
        if worker is None: worker=report['worker_pid']
        assert worker==report['worker_pid'] and arm==report['crossover_r52']
        row=B['sample'](folder,args,i)
        assert row['templates_r52']['sha256']==hashlib.sha256(library.read_bytes()).hexdigest()
        assert row['query_r51']==ref['query_r51'] and row['borrow']==ref['borrow']
        assert all(row[k]==ref[k] for k in ['checkpoints_sha256','inputs_sha256','casts_sha256'])
        rows.append(dict(arm=arm,**row))
    median={a:statistics.median(x['total_ms'] for x in rows[1:] if x['arm']==a) for a in 'AB'}
    B['save'](out/'summary.json',dict(dispatcher_always_present=True,order=ORDER,rows=rows,
                                     driver=hashlib.sha256(path.read_bytes()).hexdigest(),median=median))
    print(median)


if __name__=='__main__':
    main()
