"""Run isolated, untimed passive dispatch diagnostics on an authorized offline fixture."""
import argparse
import ctypes as C
import gzip
import hashlib
import json
from pathlib import Path
import platform
import runpy
import subprocess
import sys

from update_profiles import profile

HERE = Path(__file__).resolve().parent
SOURCE = HERE / 'native-passive-r40.c'
COUNTS = 'handlers empty disarmed support builds reuse advanced fallback skills skill_callbacks'.split()
SHADOW = ('compared original_calls invalid_layout fallback_writes mismatched '
          'first_bad_ordinal first_bad_target_rva first_bad_offset').split()
FLAGS = ['-O3', '-Wall', '-Wextra', '-Werror', '-shared', '-target', 'x86_64-windows-gnu',
         '-DBA_R40_DIAGNOSTIC']

# Only the diagnostic translation unit is transformed. No predicted callback
# may escape to a native function with a copy in place of the real handler.
SHADOW_C = r"""
static uint64_t verification[8];
__declspec(dllexport) void ba_r40_verification(uint64_t *out) {
    memcpy(out, verification, sizeof(verification));
}

static void dispatch(Movement *sample, Bytes *handler, Bytes *battle) {
    Bytes *klass = pointer_at(handler, 0);
    Bytes *target = pointer_at(klass, 0x198);
    uint32_t size = word_at(klass, 0xf8);
    uint32_t minimum = target == image + 0x15c4e40 ? 0x70 :
                       target == image + 0x15c8330 ? 0x41 : 0x10;
    _Alignas(16) Bytes copy[512];
    bool valid = size >= minimum && size <= sizeof(copy);
    bool handled = false;
    if (valid) {
        memcpy(copy, handler, size);
        uint64_t before = counts[FALLBACK];
        predict(sample, copy, battle);
        handled = counts[FALLBACK] == before;
        if (!handled && memcmp(copy, handler, size))
            ++verification[3];
    } else {
        sample->owner = NULL;
        ++verification[2];
    }
    /* Execute the original virtual method exactly once on the live object.
     * Compare instance fields including float bit patterns, omitting the
     * runtime class pointer and monitor header. Never emit object contents. */
    ((HandlerUpdate)target)(handler, battle, pointer_at(klass, 0x1a0));
    ++verification[1];
    if (handled) {
        ++verification[0];
        for (uint32_t i = 0x10; i < size; ++i) {
            if (copy[i] == handler[i])
                continue;
            if (!verification[4]) {
                verification[5] = verification[1];
                verification[6] = (uintptr_t)target - (uintptr_t)image;
                verification[7] = i;
            }
            ++verification[4];
            break;
        }
    }
}
"""


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open('rb') as fp:
        return hashlib.file_digest(fp, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def read(path):
    return json.loads(path.read_bytes())


def replace_once(code, old, new):
    require(code.count(old) == 1, 'Unexpected R40 source. Review the probe before using it.')
    return code.replace(old, new, 1)


def instrument(code, arm):
    if arm == 'direct_only':
        left = code.index('    /* IEnumerable<derived>')
        right = code.index('\n}', left)
        return code[:left] + '    return false;' + code[right:]
    if arm != 'shadow':
        return code
    code = replace_once(code, 'static void dispatch(', 'static void predict(')
    code = replace_once(code, '    ((HandlerUpdate)target)(handler, battle, pointer_at(klass, 0x1a0));',
                        '    /* The real dispatch follows the shadow prediction. */')
    marker = '/* Same live enumerator checks'
    return replace_once(code, marker, SHADOW_C + '\n' + marker)


def child(arm):
    sys.argv = [str(HERE / 'run-battle.py'), *sys.argv[3:], '--worker']
    path = Path(sys.argv[sys.argv.index('--output') + 1])
    if arm != 'host':
        lib = C.CDLL(sys.argv[sys.argv.index('--experimental-passive-scan') + 1])
    runpy.run_path(sys.argv[0], run_name='__main__')
    if arm != 'host':
        def values(symbol, keys):
            buf = (C.c_uint64 * len(keys))()
            fn = getattr(lib, symbol)
            fn.argtypes, fn.restype = [C.POINTER(C.c_uint64)], None
            fn(buf)
            return dict(zip(keys, buf))
        write(path / 'counts.json', values('ba_passive_r40_counts', COUNTS))
        if arm == 'shadow':
            write(path / 'verification.json', values('ba_r40_verification', SHADOW))


def run(args, arm, host):
    path = args.output / arm
    path.mkdir()
    flags = profile('host', args.helpers, None)
    if arm != 'host':
        src = path / 'probe.c'
        src.write_bytes(instrument(SOURCE.read_text(encoding='utf-8'), arm).encode())
        dll = path / 'probe.dll'
        build = [str(args.zig), 'cc', *FLAGS, '-I', str(HERE), str(src), '-o', str(dll)]
        write(path / 'build.json', build)
        subprocess.run(build, cwd=path, check=True)
        flags[flags.index('--experimental-passive-scan') + 1] = str(dll)
    cmd = [sys.executable, '-B', str(Path(__file__).resolve()), '--child', arm,
           '--game', str(args.game), '--fixture', str(args.fixture), '--data-dir', str(args.data_dir),
           '--seed', str(args.seed), '--engine', 'native-direct', '--ground-visual-directions',
           '--release-observation-roots', '--release-battle-roots', '--defer-native-gc',
           '--checkpoint-frames', str(args.stride), '--compress-checkpoints', '--output', str(path),
           *flags]
    if args.plan:
        cmd.extend(['--plan', str(args.plan)])
    write(path / 'command.json', cmd)
    with (path / 'stdout.log').open('wb') as stdout, (path / 'stderr.log').open('wb') as stderr:
        subprocess.run(cmd, stdout=stdout, stderr=stderr, check=True, timeout=args.timeout)
    report = read(path / 'report.json')
    require(report['completed'] and report['battle_executed'] and report['loop'] == 'native-direct'
            and not report['original_exe_loaded'] and not report['unity_player_loaded']
            and report['worker_affinity_mask'] == 1 << args.cpu, f'Invalid {arm} worker')
    require(report['planned_steps'] == report['accepted_steps'] == report['submitted_steps'],
            f'Incomplete inputs in {arm}')
    updates = report['updates']
    states = hashlib.sha256()
    rows = 0
    with gzip.open(path / 'checkpoints.jsonl.gz', 'rb') as log:
        for line in log:
            require(json.loads(line)['battle']['CurrentFrame'] == min(rows * args.stride, updates),
                    f'Missing frame in {arm}')
            rows += 1
            states.update(line)
    require(rows == 1 + (updates + args.stride - 1) // args.stride, 'Invalid checkpoint count')
    state = {k: report[k] for k in ('inputs', 'casts', 'native_controls', 'final')}
    state['checkpoint_sha256'] = states.hexdigest()
    summary = dict(updates=updates, casts=report['accepted_steps'], checkpoints=rows,
                   checkpoint_sha256=states.hexdigest(), host_match=state == host if host else None)
    if arm != 'host':
        c = read(path / 'counts.json')
        summary.update(counts=c, probe_source_sha256=sha(src), probe_dll_sha256=sha(dll))
        require(c['handlers'] == c['empty'] + c['disarmed'] + c['advanced'] + c['fallback'],
                'Inconsistent dispatch counts')
        if arm == 'shadow':
            v = read(path / 'verification.json')
            summary['verification'] = v
            require(v['original_calls'] == c['handlers'] and v['compared'] == c['handlers'] - c['fallback']
                    and not any(v[k] for k in ('invalid_layout', 'fallback_writes', 'mismatched')),
                    f'Shadow mismatch. Inspect {path / "verification.json"}')
        require(state == host, f'Host trace mismatch in {arm}')
    print(arm, json.dumps(summary), flush=True)
    return summary, state


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('zig', 'game', 'fixture', 'data-dir', 'helpers', 'output'):
        p.add_argument('--' + key, required=True, type=lambda value: Path(value).resolve())
    p.add_argument('--plan', type=lambda value: Path(value).resolve())
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--cpu', type=int, required=True)
    p.add_argument('--stride', type=int, default=600)
    p.add_argument('--timeout', type=int, default=1200)
    args = p.parse_args()
    require(0 <= args.cpu < C.sizeof(C.c_size_t) * 8 and args.stride > 0 and args.timeout > 0,
            'Invalid CPU, stride or timeout')
    kernel = C.WinDLL('kernel32', use_last_error=True)
    if not kernel.SetProcessAffinityMask(C.c_void_p(-1), C.c_size_t(1 << args.cpu)):
        raise C.WinError(C.get_last_error())
    args.output.mkdir(parents=True)
    sources = [SOURCE, HERE / 'native-passive-scan.c', HERE / 'native_passive_scan.py',
               HERE / 'run-battle.py', HERE / 'update_profiles.py', Path(__file__)]
    data = {f.name: sha(f) for f in sorted(args.data_dir.glob('*.json'))}
    require(data, 'No offline data tables supplied')
    write(args.output / 'data-manifest.json', data)
    flags = profile('host', args.helpers, None)
    helpers = {Path(f).name: sha(Path(f)) for f in flags if f.lower().endswith('.dll')}
    metadata = args.game / 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat'
    result = dict(diagnostic=True, timing=False, profile='host', cpu=args.cpu, seed=args.seed,
                  stride=args.stride, python=platform.python_version(), platform=platform.system(),
                  zig=subprocess.check_output([str(args.zig), 'version'], text=True).strip(),
                  flags=FLAGS, source_sha256={f.name: sha(f) for f in sources},
                  fixture_sha256=sha(args.fixture), plan_sha256=sha(args.plan) if args.plan else None,
                  data_manifest_sha256=sha(args.output / 'data-manifest.json'), data_tables=len(data),
                  helpers_sha256=helpers, metadata_sha256=sha(metadata),
                  assembly_sha256=sha(args.game / 'GameAssembly.dll'), arms={})
    arms = result['arms']
    arms['host'], host = run(args, 'host', None)
    for arm in ('shadow', 'candidate', 'direct_only'):
        arms[arm], _ = run(args, arm, host)
    require(arms['candidate']['counts'] == arms['shadow']['counts'], 'Diverging path selection')
    write(args.output / 'r40-passive.json', result)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--child']:
        child(sys.argv[2])
    else:
        main()
