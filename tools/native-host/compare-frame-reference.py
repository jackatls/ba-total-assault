"""Stream a completed in-client reference against standalone native checkpoints.

Only the process-local skill-card serial number is excluded, as in the bridge's
existing comparable() function. Raw traces remain untouched. All candidate
frames must exist in the reference; full-frame comparison is the default.
"""
import argparse
import importlib.util
import itertools
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('checkpoint_diff', Path(__file__).with_name('compare-checkpoints.py'))
diff = importlib.util.module_from_spec(spec)
spec.loader.exec_module(diff)
FIELDS = ['battle', 'logicState', 'entities', 'summary', 'cards', 'skillUses', 'buffs', 'internals', 'world']


def comparable(row, fields=FIELDS):
    result = {key: row[key] for key in fields}
    cards = result.get('cards')
    if cards:
        for card in cards['deck'] + [slot['card'] for slot in cards['hand']]:
            if card:
                card.pop('SkillCardUniqueId', None)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fields', nargs='+', choices=FIELDS, default=FIELDS)
    parser.add_argument('--stride', type=int, default=1)
    parser.add_argument('--candidate-reference', action='store_true', help='Compare another in-client reference; this does not verify an independent host')
    args = parser.parse_args()
    if not 1 <= args.stride <= 300:
        parser.error('Observation stride must be 1..300')
    reference_result = json.loads((args.reference / 'result.json').read_bytes())
    if args.candidate_reference:
        report = json.loads((args.candidate / 'result.json').read_bytes())
        if report['final']['logicState']['value'] != 3:
            raise RuntimeError('Candidate reference must have reached a terminal state')
    else:
        process = json.loads((args.candidate / 'process.json').read_bytes())
        report = json.loads((args.candidate / 'report.json').read_bytes())
        if process['exit_hex'] != '0x0' or process['timeout'] or not report['completed']:
            raise RuntimeError('Standalone battle must have completed successfully')
    if reference_result['final']['battle']['CurrentFrame'] != report['final']['battle']['CurrentFrame']:
        raise RuntimeError('Different final frames')
    count, difference = 0, None
    candidate_trace = 'frames.jsonl' if args.candidate_reference else 'checkpoints.jsonl'
    with (args.reference / 'frames.jsonl').open(encoding='utf-8-sig') as left, (args.candidate / candidate_trace).open(encoding='utf-8-sig') as right:
        for a, b in itertools.zip_longest(left, right):
            if a is None or b is None:
                difference = dict(reason='different trace lengths', pair=count)
                break
            aa, bb = json.loads(a), json.loads(b)
            expected = min(count * args.stride, report['final']['battle']['CurrentFrame'])
            if aa['battle']['CurrentFrame'] != expected or bb['battle']['CurrentFrame'] != expected:
                difference = dict(reason='missing or duplicated logic frame', pair=count)
                break
            difference = diff.first_difference(comparable(aa, args.fields), comparable(bb, args.fields))
            if difference:
                difference['frame'] = count
                break
            count += 1
    if count != (report['final']['battle']['CurrentFrame'] + args.stride - 1) // args.stride + 1 and not difference:
        difference = dict(reason='trace does not cover completed battle')
    result = dict(same_observed_state=not difference, compared_frame_pairs=count, compared_fields=args.fields,
                  comparison_kind='native-reference-repeat' if args.candidate_reference else 'native-reference-to-independent-host',
                  observation_stride=args.stride,
                  ignored_fields=['cards.hand[].card.SkillCardUniqueId', 'cards.deck[].SkillCardUniqueId'],
                  first_difference=difference, complete_world_equivalence_verified=False, ui_equivalence_verified=False)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(result, output, indent=2)
    print(json.dumps(result))
    return 1 if difference else 0


if __name__ == '__main__':
    raise SystemExit(main())
