"""Compare explicit observed fields, without claiming hidden-state equivalence."""
import argparse
import json
from pathlib import Path


def first_difference(left, right, path='$'):
    if isinstance(left, dict) and isinstance(right, dict):
        if left.keys() != right.keys():
            return {'path': path, 'reason': 'keys', 'left': sorted(left), 'right': sorted(right)}
        for key in left:
            found = first_difference(left[key], right[key], path + '.' + key)
            if found:
                return found
    elif isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            return {'path': path, 'reason': 'length', 'left': len(left), 'right': len(right)}
        for index, (a, b) in enumerate(zip(left, right)):
            found = first_difference(a, b, path + '[' + str(index) + ']')
            if found:
                return found
    elif left != right:
        return {'path': path, 'reason': 'value', 'left': left, 'right': right}
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fields', nargs='+', default=['battle', 'logicState', 'entities', 'summary'])
    args = parser.parse_args()
    process_directory = args.candidate.parent.parent if args.candidate.parent.name.startswith('run-') else args.candidate.parent
    if args.candidate.name == 'checkpoints.jsonl' and not (process_directory / 'process.json').exists():
        parser.error('Candidate process has not finished; refuse to compare a running trace')
    def read(path):
        return [json.loads(line) for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
    left, right = read(args.reference), read(args.candidate)
    # Missing selected fields are errors; never silently narrow comparison.
    difference = first_difference([{k: row[k] for k in args.fields} for row in left],
                                  [{k: row[k] for k in args.fields} for row in right])
    report = dict(same_observed_state=difference is None, reference_checkpoints=len(left),
                  candidate_checkpoints=len(right), compared_fields=args.fields,
                  first_difference=difference, complete_world_equivalence_verified=False,
                  ui_equivalence_verified=False)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2)
    print(json.dumps(report))
    return 0 if difference is None else 1


if __name__ == '__main__':
    raise SystemExit(main())
