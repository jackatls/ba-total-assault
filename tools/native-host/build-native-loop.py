"""Build the tiny native batching library with a locally installed Zig C compiler."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--zig', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
parser.add_argument('--entity-capacity', type=int, help='Entity batch capacity (1..255, default 128)')
parser.add_argument('--entity-counters', action='store_true', help='Build an instrumented batch DLL, excluded from timing')
helpers = parser.add_mutually_exclusive_group()
helpers.add_argument('--status-query', action='store_true', help='Build the optional standalone status query helper')
helpers.add_argument('--position-center', action='store_true', help='Build the optional standalone position-center helper')
helpers.add_argument('--passive-schedule', action='store_true', help='Build the optional standalone passive schedule helper')
helpers.add_argument('--expiry', action='store_true', help='Build the optional standalone native expiry helper')
helpers.add_argument('--binary-expression', action='store_true', help='Build the optional standalone binary expression helper')
helpers.add_argument('--entity-traversal', action='store_true', help='Build the optional standalone entity traversal helper')
helpers.add_argument('--entity-batch', action='store_true', help='Build the optional versioned entity batch helper')
helpers.add_argument('--passive-scan', action='store_true', help='Build the optional standalone passive entry scan helper')
helpers.add_argument('--aura-effect-scan', action='store_true', help='Build the optional standalone aura effect scan helper')
helpers.add_argument('--effect-constraints', action='store_true', help='Build the optional standalone effect constraint helper')
helpers.add_argument('--late-expiry', action='store_true', help='Build the optional standalone late expiration helper')
helpers.add_argument('--skill-miss', action='store_true', help='Build the optional native absent skill slot helper')
helpers.add_argument('--coroutine-cleanup', action='store_true', help='Build the optional typed native coroutine cleanup helper')
helpers.add_argument('--effect-compaction', action='store_true', help='Build the optional native effect cleanup helper')
args = parser.parse_args()
if args.entity_counters and not args.entity_batch:
    parser.error('--entity-counters requires --entity-batch')
if args.entity_capacity is not None and (not args.entity_batch or not 1 <= args.entity_capacity <= 255):
    parser.error('--entity-capacity requires --entity-batch and an integer in 1..255')
source_name = 'native-loop.c'
if args.status_query:
    source_name = 'native-update.c'
elif args.position_center:
    source_name = 'native-position-center.c'
elif args.passive_schedule:
    source_name = 'native-passive-schedule.c'
elif args.expiry:
    source_name = 'native-expiry.c'
elif args.binary_expression:
    source_name = 'native-binary-expression.c'
elif args.entity_traversal:
    source_name = 'native-entity-traversal.c'
elif args.entity_batch:
    source_name = 'native-entity-batch.c'
elif args.passive_scan:
    source_name = 'native-passive-scan.c'
elif args.aura_effect_scan:
    source_name = 'native-aura-effect-scan.c'
elif args.effect_constraints:
    source_name = 'native-effect-constraints.c'
elif args.late_expiry:
    source_name = 'native-late-expiry.c'
elif args.skill_miss:
    source_name = 'native-skill-miss.c'
elif args.coroutine_cleanup:
    source_name = 'native-coroutine-cleanup.c'
elif args.effect_compaction:
    source_name = 'native-effect-compaction.c'
source = Path(__file__).with_name(source_name).resolve()
args.output.parent.mkdir(parents=True, exist_ok=True)
version = subprocess.check_output([str(args.zig.resolve()), 'version'], text=True).strip()
command = [str(args.zig.resolve()), 'cc', '-O3', '-shared', '-target', 'x86_64-windows-gnu',
           '-Wall', '-Wextra', '-Werror', str(source), '-o', str(args.output.resolve())]
if args.entity_batch:
    command.insert(2, f'-DBA_BATCH_CAPACITY={args.entity_capacity or 128}')
    if args.entity_counters:
        command.insert(2, '-DBA_BATCH_DIAGNOSTIC')
subprocess.run(command, check=True)
manifest = dict(compiler='zig cc', version=version, command=command,
                source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                library_sha256=hashlib.sha256(args.output.read_bytes()).hexdigest())
if args.entity_batch:
    manifest['entity_capacity'] = args.entity_capacity or 128
    manifest['entity_counters'] = args.entity_counters
    manifest['includes_sha256'] = {
        name: hashlib.sha256(source.with_name(name).read_bytes()).hexdigest()
        for name in ('native-entity-traversal.c', 'native-passive-schedule.c')}
args.output.with_suffix('.build.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print(json.dumps(manifest))
