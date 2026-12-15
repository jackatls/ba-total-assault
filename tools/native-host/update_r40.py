"""Named, opt-in R40 arms shared by the standalone runner and search worker."""
from pathlib import Path

from update_profiles import GROUPS as STABLE, options as stable_options

R40 = ('observe', 'passive', 'both')
GROUPS = STABLE + R40


def options(group, helpers=None, batch=None, passive=None):
    if group not in R40:
        return stable_options(group, helpers, batch)
    flags = stable_options('host', helpers)
    if group in ('passive', 'both'):
        if not passive:
            raise ValueError('Supply --passive-r40 for passive/both')
        path = Path(passive).resolve()
        data = path.read_bytes()
        # This excludes profiling builds. Image checks still belong to the native loader.
        if (b'ba_passive_r40_counts' in data or b'ba_reference_passive_scan' not in data
                or b'ba_passive_scan' not in data):
            raise ValueError('Expected a non-diagnostic R40 passive library')
        flags['experimental_passive_scan'] = path
    if group in ('observe', 'both'):
        flags['experimental_fast_observation'] = True
    return flags


def series_flags(group, args):
    argv = []
    passive = args.passive_r40
    if group == 'enums':
        argv += ['--experimental-enum-labels', 'live']
        group = 'history'
    if group == 'history':
        argv += ['--experimental-history', 'live']
        group = 'both'
    if group == 'r41':
        passive = args.passive_r41
        if not passive or b'ba_passive_r41_counts' in passive.read_bytes():
            raise ValueError('Supply a non-diagnostic --passive-r41 library')
        if args.passive_r40 and passive.read_bytes() == args.passive_r40.read_bytes():
            raise ValueError('R41 and R40 library images must differ')
        group = 'both'
    if group == 'reader49':
        lib = args.reader_r49
        if not lib or b'PyInit_checkpoint49' not in lib.read_bytes():
            raise ValueError('Supply the compiled checkpoint extension via --reader-r49')
        argv += ['--experimental-reader-r49', str(lib.resolve(strict=True))]
        group = 'borrow46'
    if group == 'combined48':
        argv.append('--experimental-borrow-r46')
        group = 'hash47'
    if group == 'hash47':
        lib = args.hash_r47
        if not lib or b'ba_hash_text47' not in lib.read_bytes():
            raise ValueError('Supply --hash-r47 for this candidate')
        argv += ['--experimental-hash-r47', str(lib.resolve(strict=True))]
        group = 'both'
    if group == 'borrow46':
        argv.append('--experimental-borrow-r46')
        group = 'both'
    if group == 'dirty45':
        lib = args.dirty_r45
        if not lib or b'ba_dirty_mark_r45' not in lib.read_bytes():
            raise ValueError('Supply --dirty-r45 with the matching offline library')
        argv += ['--experimental-dirty-r45', str(lib.resolve(strict=True))]
        group = 'both'
    streaming = group == 'stream44'
    selected = options('both' if streaming else group, args.helpers, args.entity_batch, passive)
    if streaming:
        library = args.entity_r44
        data = library.read_bytes() if library else b''
        if b'ba_live_schedule_revision' not in data or b'ba_read_phase_ticks' in data:
            raise ValueError('Supply a non-diagnostic R44 live schedule library with --entity-r44')
        selected['experimental_entity_traversal'] = library.resolve(strict=True)
    for name, value in selected.items():
        argv.append('--' + name.replace('_', '-'))
        if isinstance(value, Path):
            argv.append(str(value))
    return argv
