"""Plan shared raid ground resources and all installed character RootMotion curves.

This enumerates dependencies; it does not prove that every combat path is covered.
Original bytes are subsequently captured through native TableService.LoadBytes.
"""
import argparse
import json
from pathlib import Path
import re
import zipfile


def plan(catalog, client, allow_missing_grounds=False):
    if catalog.get('format') != 'ba-native-raid-catalog-v1' or not catalog.get('stages'):
        raise ValueError('Nonempty original native raid catalog required')
    grounds = {str(row['Id']): row for row in catalog['grounds']}
    if len(grounds) != len(catalog['grounds']):
        raise ValueError('Duplicate ground IDs')
    assets = {}

    def add(name, extension='.bytes'):
        if not re.fullmatch(r'RawData/(Ground|RootMotion|Table/Battle)/[A-Za-z0-9_/-]+', name) or '..' in name:
            raise ValueError('Invalid native asset path: ' + name)
        assets.setdefault((name + extension).lower(), dict(path=name, extension=extension))

    for stage in catalog['stages']:
        ground = grounds.get(str(stage['GroundId']))
        if ground is None:
            if allow_missing_grounds:
                continue
            raise ValueError('Missing original ground: ' + str(stage['GroundId']))
        scene = ground['GroundSceneName'].split('/')[-1]
        if not scene or not ground['StageFileName']:
            raise ValueError('Missing ground asset names')
        add('RawData/Ground/Grid/' + scene)
        add('RawData/Ground/NodeLayer/' + scene + '_nodelayer')
        for name in ground['StageFileName']:
            add('RawData/Ground/Stage/Bytes/' + name)
    bundle = client / 'BlueArchive_Data/StreamingAssets/PUB/Resource/GameData/TableBundles/RootMotion.zip'
    with zipfile.ZipFile(bundle) as archive:
        for entry in archive.infolist():
            name = Path(entry.filename)
            if entry.is_dir() or name.suffix.lower() != '.bytes' or len(name.parts) != 1:
                raise ValueError('Unexpected RootMotion archive entry')
            add('RawData/RootMotion/' + name.stem)
    add('RawData/Table/Battle/ObstacleData', '.bin')
    return list(assets.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--client', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--allow-missing-grounds', action='store_true', help='Export available scenes only; missing original grounds remain blocked')
    args = parser.parse_args()
    catalog = json.loads(args.catalog.read_bytes())
    assets = plan(catalog, args.client, args.allow_missing_grounds)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(assets, output, indent=2)
    found = {str(row['Id']) for row in catalog['grounds']}
    missing = sorted({str(row['GroundId']) for row in catalog['stages']} - found)
    print(json.dumps(dict(assets=len(assets), output=str(args.output), missingGroundIds=missing, completeCatalog=not missing)))


if __name__ == '__main__':
    main()
