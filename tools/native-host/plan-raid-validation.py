"""Schedule every native raid group, highest difficulty first; never infer a pass."""
import argparse
import json
from pathlib import Path


def value(item):
    return item['value'] if isinstance(item, dict) else item


def plan(catalog):
    if catalog.get('format') != 'ba-native-raid-catalog-v1':
        raise ValueError('Original native catalog required')
    mode = catalog.get('mode', 'raid')
    if mode not in ('raid', 'eliminate', 'multifloor'):
        raise ValueError('Unsupported mode')
    groups = {}
    seen = set()
    grounds = {str(row['Id']) for row in catalog['grounds']}
    for stage in catalog['stages']:
        stage_id = str(stage['Id'])
        if stage_id in seen:
            raise ValueError('Duplicate stage: ' + stage_id)
        seen.add(stage_id)
        group = stage.get('RaidBossGroup', stage.get('BossGroupId'))
        if not group:
            raise ValueError('Missing boss group')
        groups.setdefault(group, []).append(stage)
    entries = []
    for group, stages in sorted(groups.items()):
        highest = max(int(value(stage['Difficulty'])) for stage in stages)
        for stage in sorted(stages, key=lambda row: (-int(value(row['Difficulty'])), int(row['Id']))):
            entries.append(dict(mode=mode, group=group, stageId=str(stage['Id']),
                                groundId=str(stage['GroundId']), difficulty=stage['Difficulty'],
                                highestDifficulty=int(value(stage['Difficulty'])) == highest,
                                bossIds=stage['BossCharacterId'],
                                status='pending' if str(stage['GroundId']) in grounds else 'missing_native_ground',
                                equivalenceVerified=False, allMechanismsCovered=False))
    return dict(format='ba-native-validation-plan-v1', mode=mode,
                sourceGamePid=catalog['sourceGamePid'], entries=entries,
                policy='Run every highest-difficulty boss/terrain/armor group first. Lower difficulties remain pending until tested.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('catalog', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    result = plan(json.loads(args.catalog.read_bytes()))
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(result, output, indent=2)
    print(json.dumps(dict(output=str(args.output), stages=len(result['entries']),
                          highest=sum(row['highestDifficulty'] for row in result['entries']),
                          blocked=sum(row['status'] != 'pending' for row in result['entries']))))


if __name__ == '__main__':
    main()
