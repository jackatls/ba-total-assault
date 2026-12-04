"""Reconcile every planned stage against the saved native comparison artifacts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path


MODES = ('raid', 'eliminate', 'multifloor')


def read(path):
    return json.loads(path.read_bytes())


def check_match(workspace, observation, evidence):
    directory = (workspace / observation['evidenceDirectory']).resolve()
    if not directory.is_relative_to(workspace):
        raise ValueError('Evidence directory outside workspace')
    process = read(directory / 'process.json')
    report = read(directory / 'report.json')
    comparison = read(directory / 'compare.json')
    configuration = read(directory / 'configuration.json')
    frame = report['final']['battle']['CurrentFrame']
    stride = evidence['observationStride']
    initial = configuration['initial']
    valid = (
        process['exit_hex'] == '0x0' and not process['timeout'] and report['completed']
        and report['battle_executed'] and not report['original_exe_loaded'] and not report['unity_player_loaded']
        and initial['StageId'] == observation['stageId'] and initial['RandomSeed'] == evidence['seed']
        and report['submitted_steps'] == evidence['manualEXInputs']
        and frame == observation['referenceEndFrame']
        and comparison['comparison_kind'] == 'native-reference-to-independent-host'
        and comparison['same_observed_state'] and comparison['first_difference'] is None
        and comparison['compared_fields'] == evidence['fields']
        and comparison['observation_stride'] == stride
        and comparison['ignored_fields'] == ['cards.hand[].card.SkillCardUniqueId', 'cards.deck[].SkillCardUniqueId']
        and comparison['compared_frame_pairs'] == observation['comparedPairs'] == (frame + stride - 1) // stride + 1
    )
    if not valid:
        raise ValueError('Claimed match does not agree with saved evidence: ' + observation['stageId'])


def index(rows):
    indexed = {row['stageId']: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError('Duplicate stage in validation input')
    return indexed


def audit(plan, evidence, workspace):
    mode = plan['mode']
    if plan['format'] != 'ba-native-validation-plan-v1' or mode not in MODES:
        raise ValueError('Unsupported validation plan')
    planned = index(plan['entries'])
    observed = index(evidence[mode]['results'])
    if observed.keys() - planned.keys():
        raise ValueError('Evidence contains stages outside the selected native plan')
    stages = []
    for stage_id, entry in planned.items():
        row = {key: entry[key] for key in ('stageId', 'group', 'groundId', 'difficulty', 'highestDifficulty')}
        row['catalogStatus'] = entry['status']
        observation = observed.get(stage_id)
        if observation is None:
            row['status'] = 'missing_native_ground' if entry['status'] == 'missing_native_ground' else 'not_run'
        else:
            if any(entry[key] != observation[key] for key in ('group', 'groundId', 'difficulty')):
                raise ValueError('Native catalog and evidence disagree for stage ' + stage_id)
            row['status'] = observation['backgroundStatus']
            row['referenceStatus'] = observation['referenceStatus']
            row['evidenceDirectory'] = observation['evidenceDirectory']
            if row['status'] == 'observed_match':
                check_match(workspace, observation, evidence)
                row['comparedPairs'] = observation['comparedPairs']
        stages.append(row)
    return dict(mode=mode, stageCount=len(stages), counts=Counter(row['status'] for row in stages), stages=stages)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plans', type=Path, nargs='+', required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    evidence = read(args.evidence)
    modes = [audit(read(path), evidence, Path.cwd().resolve()) for path in args.plans]
    if len({row['mode'] for row in modes}) != len(modes):
        raise ValueError('Provide one native validation plan per mode')
    inputs = {str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in [args.evidence, *args.plans]}
    output = dict(format='ba-native-stage-coverage-v1', inputs=inputs, modes=modes,
                  comparisonScope=dict(seed=evidence['seed'], manualEXInputs=evidence['manualEXInputs'],
                                       observationStride=evidence['observationStride'], fields=evidence['fields']))
    with args.output.open('x', encoding='utf-8') as file:
        json.dump(output, file, indent=2)
    print(json.dumps([{key: row[key] for key in ('mode', 'stageCount', 'counts')} for row in modes]))


if __name__ == '__main__':
    main()
