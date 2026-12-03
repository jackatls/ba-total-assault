"""Fail on any checkpoint, input, acceptance, or final-state difference."""
import argparse
import hashlib
import json
from pathlib import Path


def compare(left, right):
    a = json.loads((left / 'report.json').read_text(encoding='utf-8'))
    b = json.loads((right / 'report.json').read_text(encoding='utf-8'))
    for report in (a, b):
        if not report['completed'] or report['original_exe_loaded'] or report['unity_player_loaded']:
            raise RuntimeError('Incomplete battle or non-standalone module set')
    # Genomes can differ (cyclic program -> expanded axis); native inputs cannot.
    for key in ('final', 'casts', 'accepted_steps', 'submitted_steps'):
        if a[key] != b[key]:
            raise RuntimeError('Different ' + key + ': ' + str(left) + ' / ' + str(right))
    for x, y in zip(a['inputs'], b['inputs'], strict=True):
        # programSlot is search metadata, not a native input field.
        if {k:v for k,v in x.items() if k != 'programSlot'} != {k:v for k,v in y.items() if k != 'programSlot'}:
            raise RuntimeError('Different native input')
    count = 0
    digest = hashlib.sha256()
    with (left / 'checkpoints.jsonl').open('rb') as aa, (right / 'checkpoints.jsonl').open('rb') as bb:
        for x, y in zip(aa, bb, strict=True):
            if json.loads(x) != json.loads(y):
                raise RuntimeError('Checkpoint difference at sample ' + str(count))
            digest.update(x)
            count += 1
    if not count:
        raise RuntimeError('No checkpoints')
    return dict(left=str(left), right=str(right), checkpoint_pairs=count, left_trace_sha256=digest.hexdigest(), exact=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('left', type=Path)
    parser.add_argument('right', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if (args.left / 'report.json').exists():
        result = [compare(args.left, args.right)]
    else:
        left = sorted(args.left.glob('candidate-*'))
        right = sorted(args.right.glob('candidate-*'))
        if not left or [p.name for p in left] != [p.name for p in right]:
            raise RuntimeError('Different candidate sets')
        result = [compare(a,b) for a,b in zip(left,right,strict=True)]
    value = dict(exact=True, battles=len(result), checkpoint_pairs=sum(r['checkpoint_pairs'] for r in result), pairs=result)
    if args.output:
        args.output.write_text(json.dumps(value, indent=2), encoding='utf-8')
    print(json.dumps({k:v for k,v in value.items() if k != 'pairs'}))
