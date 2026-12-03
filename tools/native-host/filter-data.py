"""Build a local candidate by excluding explicitly selected captured cache rows.

This does not discover dependencies or prove minimality/equivalence. Retained
managed graphs are unchanged; native differential replay must validate candidates.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil

FORMATS = {'ba-managed-data-row-v1', 'ba-managed-data-field-v1', 'ba-native-excel-cache-v1'}


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def string_key(row):
    """Only a string key, or Item1 of a captured ValueTuple, may be filtered."""
    graph = row['selection']['key']
    root = graph['root']
    if '$ref' in root:
        nodes = {node['id']: node for node in graph['nodes']}
        if len(nodes) != len(graph['nodes']):
            raise ValueError('Duplicate key graph node ID')
        node = nodes[root['$ref']]
        if not node['type'].startswith('System.ValueTuple`') or not node.get('valueType'):
            raise ValueError('Only string and ValueTuple string keys are supported')
        fields = [field for field in node['fields'] if field['name'] == 'Item1']
        if len(fields) != 1:
            raise ValueError('Missing or ambiguous tuple Item1')
        root = fields[0]['value']
    if root.get('kind') != 'string' or not isinstance(root.get('value'), str):
        raise ValueError('Expected an explicit string key')
    return root['value']


def build(source, rules_file, output):
    source, rules_file, output = source.resolve(), rules_file.resolve(), output.resolve()
    if output.exists() or output.is_relative_to(source):
        raise ValueError('Output must be a new directory outside the input')
    rules = json.loads(rules_file.read_bytes())
    if rules.get('format') != 'ba-native-cache-filter-v1' or not rules.get('rules'):
        raise ValueError('Explicit nonempty cache filter rules required')
    by_name = {}
    for rule in rules['rules']:
        name, prefixes = rule['file'], rule['drop_key_prefixes']
        if not re.fullmatch(r'[a-z0-9_-]+\.json', name) or name in by_name:
            raise ValueError('Invalid or duplicate rule filename')
        if not isinstance(prefixes, list) or not prefixes or any(not isinstance(p, str) or not p for p in prefixes):
            raise ValueError('Nonempty string prefixes required')
        if type(rule['expected_removed_rows']) is not int or rule['expected_removed_rows'] < 1:
            raise ValueError('Positive expected removal count required')
        by_name[name] = rule
    files = sorted(source.glob('*.json'))
    if not files or not set(by_name).issubset(path.name for path in files):
        raise ValueError('Missing source files or rule targets')
    prepared, records = {}, []
    # Validate every rule before creating output, preserving the original input.
    for path in files:
        if path.is_symlink() or not path.resolve().is_relative_to(source):
            raise ValueError('Linked source data is not accepted')
        value = json.loads(path.read_bytes())
        if value.get('format') not in FORMATS:
            raise ValueError('Unsupported data format: ' + path.name)
        record = dict(file=path.name, source_sha256=digest(path), source_bytes=path.stat().st_size,
                      removed_rows=0, removed_keys=[])
        if path.name in by_name:
            rule = by_name[path.name]
            if value['format'] != 'ba-managed-data-field-v1' or not isinstance(value.get('rows'), list):
                raise ValueError('Filter target must contain independently captured rows')
            retained, removed = [], []
            for row in value['rows']:
                key = string_key(row)
                (removed if any(key.startswith(p) for p in rule['drop_key_prefixes']) else retained).append(row)
            if len(removed) != rule['expected_removed_rows'] or not retained:
                raise ValueError('Removal count mismatch or empty table: ' + path.name)
            record.update(source_rows=len(value['rows']), retained_rows=len(retained),
                          removed_rows=len(removed), removed_keys=[row['selection']['key'] for row in removed])
            value['rows'] = retained
            value['minimalityVerified'] = False
            prepared[path.name] = json.dumps(value, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
        records.append(record)
    output.mkdir(parents=True)
    (output / '.gitignore').write_text('*\n', encoding='utf-8')
    for record in records:
        name = record['file']
        if name in prepared:
            (output / name).write_bytes(prepared[name])
        else:
            shutil.copyfile(source / name, output / name)
        record.update(output_sha256=digest(output / name), output_bytes=(output / name).stat().st_size)
    manifest = dict(format='ba-native-data-filter-result-v1', source=str(source),
                    rules_sha256=digest(rules_file), source_code_sha256=digest(Path(__file__)),
                    rules=rules, files=records, removed_rows=sum(r['removed_rows'] for r in records),
                    source_bytes=sum(r['source_bytes'] for r in records),
                    output_bytes=sum(r['output_bytes'] for r in records),
                    minimality_verified=False, equivalence_verified=False)
    # JSONL avoids being mistaken for a captured data file by the native loader.
    (output / 'filter-manifest.jsonl').write_text(json.dumps(manifest) + '\n', encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--rules', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = build(args.source, args.rules, args.output)
    print(json.dumps({key: result[key] for key in ('removed_rows', 'source_bytes', 'output_bytes',
                                                  'minimality_verified', 'equivalence_verified')}))


if __name__ == '__main__':
    main()
