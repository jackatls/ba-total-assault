"""Secondary same-worker control for R46/R47, never used as the official benchmark.
A = original, B = observation, C = hash, D = both. All roles keep the R47 dispatcher.
"""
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
# Every group appears in each position, every directed pair once per square.
SQUARE = 'ABDC' 'BCAD' 'CDBA' 'DACB'
ORDER = 'A' + SQUARE + SQUARE[::-1]


def substitute(text, before, after):
    if text.count(before) != 1:
        raise ValueError(before)
    return text.replace(before, after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    args = parser.parse_args()
    args.cpu, args.seed, args.casts, args.checkpoint, args.frames = 10, 371, 52, 600, 7200
    root = args.root.resolve()
    out = root/'crossover'
    out.mkdir()
    for source in HERE.glob('*.py'):
        shutil.copyfile(source, out/source.name)
    path = out/'run-battle.py'
    text = path.read_text('utf8')
    text = substitute(text, '            runtime = worker(args, runtime)',
                      f"            args.arm = {ORDER!r}[index]\n"
                      "            args.experimental_borrow_r46 = args.arm in 'BD'\n"
                      "            runtime = worker(args, runtime)")
    text = substitute(text, '        memo = runtime.hash_window',
                      "        memo = runtime.hash_window if args.arm in 'CD' else None")
    text = substitute(text, '                  hash_r47=hash_report,',
                      '                  crossover_r47=args.arm, hash_r47=hash_report,')
    path.write_bytes(text.encode())
    B['pin'](args.cpu)
    ref = B['read'](root/'compare/series.json')['jobs'][1]['rows'][0]
    cmd = B['read'](root/'compare/01-hash47.command.json')
    cmd[:3] = [sys.executable, '-B', str(path)]
    for flag, value in [('--repeat',str(len(ORDER))),('--output',str(out/'data'))]:
        cmd[cmd.index(flag)+1] = value
    subprocess.run(cmd,check=True)
    rows = []
    for i, arm in enumerate(ORDER):
        folder = out/'data'/f'run-{i+1:03}'
        report = B['read'](folder/'report.json')
        row = B['sample'](folder,args,i)
        assert arm == report['crossover_r47']
        assert bool(row['hash_r47']) == (arm in 'CD')
        assert bool(row['borrow']) == (arm in 'BD')
        assert all(row[k] == ref[k] for k in ['checkpoints_sha256','inputs_sha256','casts_sha256'])
        rows.append(dict(arm=arm,**row))
    summary = {a:statistics.median(x['total_ms'] for x in rows[1:] if x['arm']==a) for a in 'ABCD'}
    B['save'](out/'summary.json',dict(dispatcher_always_present=True, order=ORDER, rows=rows,
                                     driver=hashlib.sha256(path.read_bytes()).hexdigest(),median=summary))
    print(summary)


if __name__ == '__main__':
    main()
