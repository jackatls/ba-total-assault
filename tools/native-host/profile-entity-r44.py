"""Per-phase TSC probe of both paths, isolated from speed results and the original runner."""
from pathlib import Path
import argparse
import json
import hashlib
import gzip
import runpy
import sys
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
bench = runpy.run_path(str(HERE / 'benchmark-update-series.py'))


def build(root, zig):
    root.mkdir()
    for src in HERE.glob('*.py'):
        shutil.copyfile(src, root / src.name)
    driver = root / 'run-battle.py'
    text = driver.read_text('utf-8')
    anchor = 'def batch_counters(helper):'
    assert text.count(anchor) == 1
    text = text.replace(anchor, anchor + '''
    phases = getattr(helper, 'ba_read_phase_ticks', None)
    if phases:
        phases.argtypes, phases.restype = [C.POINTER(C.c_uint64)], None
        data = (C.c_uint64 * 18)()
        phases(data)
        return {f'phase{i}_{kind}': data[2*i+j] for i in range(9)
                for j,kind in enumerate(('calls','ticks'))}
''')
    driver.write_bytes(text.encode())
    for name, flags in [('both', []), ('stream44', ['-DPROFILE_STREAM'])]:
        subprocess.run([zig, 'cc', '-O3', '-Wall', '-Wextra', '-Werror', '-shared',
                        '-target', 'x86_64-windows-gnu', *flags, HERE/'profile-entity-r44.c',
                        '-o', root/(name+'.dll')], check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--zig', required=True, type=Path)
    p.add_argument('--results', required=True, type=Path)
    p.add_argument('--cpu', default=8, type=int)
    args = p.parse_args()
    folder = args.results.resolve()
    root = folder / 'profiler'
    build(root, args.zig)
    bench['pin'](args.cpu)
    base = bench['read'](folder/'compare/series.json')
    output = dict(cpu=args.cpu, diagnostic=True, data={})
    for num, arm in enumerate(('stream44','both'),1):
        name = f'{num:02}-{arm}'
        cmd = bench['read'](folder/'compare'/(name+'.command.json'))
        job = base['jobs'][num-1]
        assert job['group']==arm
        cmd[:3] = [sys.executable, '-B', str(root/'run-battle.py')]
        dest = root / arm
        for flag, arg in [('--repeat', '4'), ('--engine', 'native-profile'),
                          ('--experimental-entity-traversal', str(root/(arm+'.dll'))),
                          ('--output', str(dest))]:
            cmd[cmd.index(flag)+1] = arg
        subprocess.run(cmd, check=True)
        trace = []
        for j in range(4):
            path = dest/f'run-{j+1:03}'
            r = bench['read'](path/'report.json')
            assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==1 << args.cpu
            with gzip.open(path/'checkpoints.jsonl.gz','rb') as inp:
                digest = hashlib.file_digest(inp, 'sha256').hexdigest()
            assert digest == job['rows'][j]['checkpoints_sha256']
            values = r['entity_batch']
            calls = [values[f'phase{i}_calls'] for i in range(9)]
            assert calls == [7200]*9
            ticks = [values[f'phase{i}_ticks'] for i in range(9)]
            trace.append(dict(warm=j>0, calls=calls, ticks=ticks, profile=r['profile_tsc_buckets'],
                              checkpoints_sha256=digest, probe_sha256=bench['digest']((root/(arm+'.dll')).read_bytes())))
        output['data'][arm] = trace
        bench['save'](folder/'diagnostic.json', output)


if __name__ == '__main__':
    main()
