"""CPU 8 only. Split battle time using a diagnostic copy of the standalone host."""
import argparse
from pathlib import Path
import runpy
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
PHASES={'submit':'submitted = obs.submit_when_ready(battle, step)',
        'poll':'obs.poll_skills(wrapper', 'update':'advanced = marks.advance(',
        'checkpoint':'state = reader.state(wrapper, battle)',
        'release':'runtime.release_since(observation_mark)',
        'encode':'log.write(json.dumps(state)', 'input_log':'input_log.append(submitted)',
        'memory':'gc_window.check()', 'teardown':'released_battle_roots = runtime.release_since('}


def instrument(source):
    lines=[]
    seen=set()
    for line in source.splitlines():
        if line=='    control_scope = control_reads or nullcontext()':
            lines.append(f'    phase60 = {dict.fromkeys(PHASES)!r}')
            lines.append('    phase60 = {key:[0,0] for key in phase60}')
        if line.strip().startswith('profile_tsc_buckets=batch.profile'):
            lines.append('                  host_phase_ns=phase60,')
        keys=[k for k,v in PHASES.items() if v in line]
        if not keys:
            lines.append(line)
            continue
        key,=keys
        seen.add(key)
        spaces=line[:len(line)-len(line.lstrip())]
        lines.extend([spaces+'start60 = time.perf_counter_ns()',line,
                      spaces+f"phase60['{key}'][1] += time.perf_counter_ns()-start60",
                      spaces+f"phase60['{key}'][0] += 1"])
    assert seen==set(PHASES)
    return '\n'.join(lines)+'\n'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--baseline',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--arms',nargs=2,default=('pools59','control60'),help='Baseline and candidate group in --baseline')
    args=p.parse_args()
    if not __debug__ or args.out.exists():
        p.error('Assertions and a fresh output are required')
    b=runpy.run_path(str(HERE/'benchmark-update-series.py'))
    order=b['read'](args.baseline/'series.json')['order']
    b['pin'](8)
    args.out.mkdir()
    for f in HERE.glob('*.py'):
        shutil.copyfile(f,args.out/f.name)
    script=args.out.resolve()/'run-battle.py'
    script.write_bytes(instrument(script.read_text('utf8')).encode())
    for arm in args.arms:
        index=order.index(arm)+1
        cmd=b['read'](args.baseline/f'{index:02}-{arm}.command.json')
        cmd[:3]=[sys.executable,'-B',str(script)]
        dst=args.out.resolve()/arm
        for flag,val in [('--engine','native-profile'),('--repeat','5'),('--output',str(dst))]:
            cmd[cmd.index(flag)+1]=val
        subprocess.run(cmd,check=True)
        for i in range(1,6):
            r=b['read'](dst/f'run-{i:03}/report.json')
            assert r['timing_is_diagnostic'] and r['worker_affinity_mask']==256
            assert r['marks_r55']['batches']==148 and r['completed'] and r['updates']==7200
            print(arm,i,{k:round(v[1]/1e6,3) for k,v in r['host_phase_ns'].items()})


if __name__=='__main__':
    main()
