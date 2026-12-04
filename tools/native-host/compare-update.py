"""Compare complete standalone traces, including compressed checkpoints."""
import argparse
import gzip
import itertools
import json
from pathlib import Path
import runpy


first_difference = runpy.run_path(str(Path(__file__).with_name('compare-checkpoints.py')))['first_difference']


def read(path):
    return json.loads(path.read_bytes())


def trace(directory):
    compressed = directory / 'checkpoints.jsonl.gz'
    if compressed.is_file():
        return gzip.open(compressed, 'rt', encoding='utf-8')
    return (directory / 'checkpoints.jsonl').open(encoding='utf-8')


def validate_round(directory, frames, casts):
    process = read(directory / 'process.json')
    report = read(directory / 'report.json')
    if (process['exit_hex'] != '0x0' or process['timeout'] or not report['completed']
            or report['updates'] != frames or report['accepted_steps'] != casts
            or report['final']['battle']['CurrentFrame'] != frames):
        raise ValueError(f'Incomplete or unexpected battle: {directory}')
    return report


def compare_frames(left, right, frames, stride):
    count = 0
    expected = (frames + stride - 1) // stride + 1
    with trace(left) as reference, trace(right) as candidate:
        for a, b in itertools.zip_longest(reference, candidate):
            frame = min(count * stride, frames)
            if a is None or b is None or count >= expected:
                return count, {'frame': frame, 'reason': 'unexpected trace length'}
            aa, bb = json.loads(a), json.loads(b)
            if aa['battle']['CurrentFrame'] != frame or bb['battle']['CurrentFrame'] != frame:
                return count, {'frame': frame, 'reason': 'missing or duplicated logic frame'}
            if a != b and (difference := first_difference(aa, bb)):
                return count, {'frame': frame, **difference}
            count += 1
    return count, None if count == expected else {'reason': 'trace ended before the last frame'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--frames', type=int, required=True)
    parser.add_argument('--casts', type=int, required=True)
    parser.add_argument('--stride', type=int, default=1)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.frames < 1 or args.casts < 0 or args.stride < 1:
        parser.error('Positive frame and stride counts and a nonnegative cast count are required')

    left, right = [validate_round(directory, args.frames, args.casts) for directory in (args.baseline, args.candidate)]
    for field in ('inputs', 'casts', 'native_controls', 'final'):
        if difference := first_difference(left[field], right[field], '$.' + field):
            break
    else:
        difference = None

    pairs = 0
    if not difference:
        pairs, difference = compare_frames(args.baseline, args.candidate, args.frames, args.stride)
    result = {'matched': difference is None, 'matched_pairs': pairs, 'stride': args.stride,
              'updates': args.frames, 'accepted_casts': args.casts, 'difference': difference,
              'baseline_update': left.get('update_optimization'), 'candidate_update': right.get('update_optimization')}
    with args.output.open('x', encoding='utf-8') as out:
        json.dump(result, out, indent=2)
    print(json.dumps(result))
    return 0 if result['matched'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
