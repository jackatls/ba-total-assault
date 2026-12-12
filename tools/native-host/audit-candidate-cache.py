"""Falsify a proposed candidate cache key using recorded native calls only."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def audit(raw):
    trace = json.loads(raw)
    rows = trace['rows']
    if (not rows or not trace['diagnostic'] or not trace['balanced'] or trace['invalidLists']
            or trace['fallbackScans'] or trace['nativeEnumerators'] + trace['directScans'] != len(rows)):
        raise ValueError('Expected a complete, balanced candidate-order probe with no fallbacks')

    last = {}
    outputs = defaultdict(Counter)
    calls = hits = wrong = same_length = 0
    first = None
    for index, row in enumerate(rows, 1):
        filters = row['filters']
        ids = tuple(entity for entity, _ in filters)
        flags = tuple(ok for _, ok in filters)
        appended = tuple(row['appended'])
        if (any(type(value) is not int for value in
                (row['initial'], row['side'], row['version'], *ids, *flags, *appended))
                or any(ok not in (0, 1) for ok in flags)
                or appended != tuple(entity for entity, ok in filters if ok)):
            raise ValueError(f'Inconsistent candidate record at call {index}')

        key = row['side'], row['initial'], ids
        calls += len(filters)
        outputs[key][appended] += 1
        if key in last:
            hits += 1
            previous, predicted = last[key]
            if predicted != appended:
                wrong += 1
                same_length += len(predicted) == len(appended)
                if first is None:
                    first = dict(previous_call=previous, current_call=index,
                                 predicted_count=len(predicted), actual_count=len(appended))
        # Even after a failed prediction, refresh from the reference, never the prediction.
        last[key] = index, appended

    return {
        'profile_sha256': hashlib.sha256(raw).hexdigest(),
        'reproduce': 'python tools/native-host/audit-candidate-cache.py profile.json',
        'key': ['side', 'initial output count', 'ordered entity IDs passed to IsMatch'],
        'test': 'Compare ordered appends with the preceding native result for this key. '
                'Call positions are one-based probe rows, not frame numbers.',
        'candidate_calls': len(rows), 'is_match_calls': calls,
        'distinct_keys': len(last), 'keys_with_conflicting_outputs': sum(len(c) > 1 for c in outputs.values()),
        'minimum_errors_for_any_fixed_output_per_key': len(rows) - sum(max(c.values()) for c in outputs.values()),
        'shadow_hits': hits, 'wrong_hits': wrong, 'wrong_hits_with_unchanged_length': same_length,
        'first_mismatch': first,
        'conclusion': ('Reject this key. Identical inputs to the proposed key give different ordered appends.'
                       if wrong else 'No counterexample in this trace. Correctness is unproven.'),
        'scope': 'Offline diagnostic only. The key requires the observed filter order. '
                 'No timing, side-effect or RNG equivalence is inferred.',
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    report = json.dumps(audit(args.profile.read_bytes()), indent=2) + '\n'
    if args.output:
        args.output.write_text(report, encoding='utf-8', newline='\n')
    else:
        print(report, end='')
