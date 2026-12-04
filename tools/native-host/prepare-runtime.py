"""Assemble a local runtime from original DLL/metadata and verified captured assets."""
import argparse
import json
from pathlib import Path
import shutil

from pack import ASSEMBLY_SHA256, METADATA_SHA256, confined, digest, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, required=True, help='Original, unmodified metadata file')
    parser.add_argument('--assets', type=Path, required=True, action='append', help='capture-assets.cjs output directory; repeat to combine verified scenes')
    parser.add_argument('--loop-library', type=Path, required=True, help='Compiled ba-loop.dll with adjacent .build.json')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Runtime output must be a new directory')
    for source in (args.client, *args.assets):
        if args.output.resolve().is_relative_to(source.resolve()):
            parser.error('Runtime output cannot be inside an input directory')
    if digest(args.client / 'GameAssembly.dll') != ASSEMBLY_SHA256 or digest(args.metadata) != METADATA_SHA256:
        parser.error('Original supported GameAssembly and metadata hashes required')
    build_file = args.loop_library.with_suffix('.build.json')
    build = read(build_file)
    if build['library_sha256'] != digest(args.loop_library) or build['source_sha256'] != digest(Path(__file__).with_name('native-loop.c')):
        parser.error('Batching library build does not match current source')
    pairs = [(args.client / name, name) for name in ('GameAssembly.dll', 'baselib.dll')]
    pairs += [(args.metadata, 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat'),
              (args.loop_library, 'ba-loop.dll'), (build_file, 'ba-loop.build.json')]
    seen, asset_manifests = {}, []
    for asset_directory in args.assets:
        manifest = read(asset_directory / 'manifest.json')
        if manifest.get('format') != 'ba-captured-native-assets-v1' or not manifest['files'] or manifest.get('complete') is False:
            parser.error('Complete captured native asset manifest required')
        asset_manifests.append(dict(source=str(asset_directory.resolve()), sha256=digest(asset_directory / 'manifest.json')))
        local_seen = set()
        for entry in manifest['files']:
            name = entry['path']
            if name in local_seen:
                parser.error('Duplicate captured asset path in one manifest: ' + name)
            local_seen.add(name)
            if not name.startswith(('RawData/Ground/', 'RawData/RootMotion/', 'RawData/Table/Battle/')) or Path(name).suffix not in ('.bytes', '.json', '.bin'):
                parser.error('Unexpected captured asset path')
            source = confined(asset_directory / 'assets', name)
            if source.stat().st_size != entry['bytes'] or digest(source) != entry['sha256']:
                parser.error('Captured asset checksum mismatch: ' + name)
            identity = (entry['bytes'], entry['sha256'])
            if name in seen:
                if seen[name] != identity:
                    parser.error('Conflicting captured assets across scenes: ' + name)
                continue
            seen[name] = identity
            pairs.append((source, 'BlueArchive_Data/_MX/AddressableAsset/' + name))
    for source, _ in pairs:
        if not source.is_file() or source.is_symlink():
            parser.error('Regular runtime source file required: ' + str(source))
    args.output.mkdir(parents=True)
    records = []
    for source, name in pairs:
        target = confined(args.output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        records.append(dict(path=name, bytes=target.stat().st_size, sha256=digest(target)))
    (args.output / 'import-manifest.json').write_text(json.dumps(dict(format='ba-native-runtime-import-v1', files=records,
        asset_manifest_sha256=asset_manifests[0]['sha256'] if len(asset_manifests) == 1 else None,
        asset_manifests=asset_manifests, minimality_verified=False), indent=2), encoding='utf-8')
    print(json.dumps(dict(runtime=str(args.output.resolve()), files=len(records), verified=True)))


if __name__ == '__main__':
    main()
