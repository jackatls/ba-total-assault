"""Audit actual native asset loads against captured files; never infer missing data.

This observes one executed scenario, not all possible branches or dependencies.
The trace must come from trace-dependencies.cjs and complete successfully.
"""
import argparse
import json
from pathlib import Path

from pack import confined, digest, read


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--assets', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    manifest = read(args.assets / 'manifest.json')
    if manifest.get('format') != 'ba-captured-native-assets-v1':
        parser.error('Captured native assets manifest required')
    files = {entry['path']: entry for entry in manifest['files']}
    if len(files) != len(manifest['files']):
        parser.error('Duplicate asset manifest entries')
    errors, loads, starts, exits, battles = [], [], [], [], []
    for line in args.trace.read_text(encoding='utf-8-sig').splitlines():
        row = json.loads(line)
        if 'exit' in row:
            exits.append(row['exit'])
        if row.get('check') == 'native_battle_result':
            battles.append(row)
        trace = row.get('trace', {})
        if trace.get('type') == 'error':
            errors.append({'reason': 'trace_error'})
        payload = trace.get('payload', {})
        if payload.get('event') == 'table_load':
            starts.append((payload.get('path'), payload.get('extension'), payload.get('flag')))
        if payload.get('event') != 'table_load_result':
            continue
        path, extension = payload['path'], payload['extension']
        name = path + extension if isinstance(path, str) and isinstance(extension, str) else None
        load = dict(path=name, present=payload['present'], bytes=payload['bytes'], flag=payload['flag'], sha256=payload.get('sha256'))
        loads.append(load)
        if not starts or starts.pop() != (path, extension, payload['flag']):
            errors.append({'reason': 'unmatched_load_result', 'path': name})
        if not payload['present']:
            errors.append({'reason': 'native_loader_returned_null', 'path': name})
            continue
        if name not in files:
            errors.append({'reason': 'loaded_asset_not_captured', 'path': name})
            continue
        entry = files[name]
        source = confined(args.assets / 'assets', name)
        if payload.get('sha256') != entry['sha256'] or int(payload['bytes']) != entry['bytes'] or source.stat().st_size != entry['bytes'] or digest(source) != entry['sha256']:
            errors.append({'reason': 'asset_length_or_capture_hash_mismatch', 'path': name})
    if starts or not loads:
        errors.append({'reason': 'incomplete_load_trace'})
    if len(exits) != 1 or exits[0] != {'code': 0, 'signal': None} or len(battles) != 1 or not battles[0].get('completed'):
        errors.append({'reason': 'trace_battle_did_not_finish_successfully'})
    report = dict(format='ba-native-asset-audit-v1', passed=not errors, loads=loads, errors=errors,
                  trace_sha256=digest(args.trace), asset_manifest_sha256=digest(args.assets / 'manifest.json'),
                  scope='TableService.LoadBytes calls in this executed native battle; original returned bytes versus captured file hashes',
                  native_returned_content_hash_verified=not errors, complete_dependency_closure_verified=False,
                  optional_null_assets_require_reference_resolution=True)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(report, output, indent=2)
    print(json.dumps(report))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
