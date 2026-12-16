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


def live_query_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if b'ba_bind_query51' not in binary or b'ba_query_shadow51' in binary:
        raise ValueError('R51 requires the non-diagnostic query library')
    return lib


def checkpoint_extension(path):
    lib = Path(path).resolve(strict=True) if path else None
    if not lib or b'PyInit_checkpoint49' not in lib.read_bytes():
        raise ValueError('Supply the compiled checkpoint extension via --reader-r49')
    return lib


def template_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_templates52' not in binary or b'ba_templates_check52' in binary
            or b'ba_templates_control52' in binary):
        raise ValueError('R52 requires the non-diagnostic template library')
    return lib


def steps_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    data = lib.read_bytes() if lib else b''
    if any(marker not in data for marker in (b'ba_update54', b'ba_late54', b'ba_bind_steps54_v2')) or b'ba_trace54' in data:
        raise ValueError('R54 requires the non-diagnostic coroutine iteration library')
    return lib


def reserve_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    data = lib.read_bytes() if lib else b''
    if any(k not in data for k in (b'ba_bind_reserve57', b'ba_open57', b'ba_close57', b'ba_object57')) or b'ba_trace57' in data:
        raise ValueError('R57 requires the non-diagnostic reservation library')
    return lib


def filters_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    data = lib.read_bytes() if lib else b''
    if (any(k not in data for k in (b'ba_bind_filters58', b'ba_filters58'))
            or any(k in data for k in (b'ba_trace58',b'ba_roster_counts70',b'ba_due_counts71',b'ba_route_counts72',b'ba_only_census72',b'ba_counts73',
                                        b'ba_counts76',b'ba_only_census76',
                                        b'ba_counts75',b'ba_only_census75',b'ba_condition_counts68'))):
        raise ValueError('R58 requires non-diagnostic candidate predicates')
    return lib


def pools_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    data = lib.read_bytes() if lib else b''
    exports=(b'ba_bind_pools59',b'ba_open59',b'ba_close59',b'ba_object59',b'ba_atomic59',b'ba_scanned59')
    if any(k not in data for k in exports) or b'ba_trace59' in data:
        raise ValueError('R59 requires the non-diagnostic pool library')
    return lib


def stats_library(path,*,allow_read_probe=False):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_stats61' not in binary or b'ba_lookup61' not in binary or
            (b'ba_stat_counts61' in binary and not (allow_read_probe and b'ba_counts82' in binary))):
        raise ValueError('R61 requires the non-diagnostic stat lookup library')
    return lib



def aura_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_aura62' not in binary or b'ba_apply62' not in binary or
            b'ba_aura_counts62' in binary):
        raise ValueError('R62 requires the non-diagnostic aura library')
    return lib


def iter_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_iter64' not in binary or not all(name in binary for name in
            (b'ba_item64', b'ba_begin64', b'ba_next64')) or b'ba_iter_counts64' in binary):
        raise ValueError('R64 requires the non-diagnostic reference-list library')


def keys_library(path, *, allow_set_probe=False):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_keys66' not in binary or not all(name in binary for name in
            (b'ba_keys_stat', b'ba_keys_dot', b'ba_keys_status', b'ba_keys_immune')) or
            b'ba_keys_counts66' in binary or (not allow_set_probe and b'ba_counts79' in binary)):
        raise ValueError('R66 requires the non-diagnostic effect-key library')
    return lib


def layout_library(path):
    from native_layout_r63 import read_plan
    read_plan(path,timed=True)
    return Path(path).resolve(strict=True)


def conditions_library(path):
    lib = Path(path).resolve(strict=True) if path else None
    binary = lib.read_bytes() if lib else b''
    if (b'ba_bind_condition68' not in binary or b'ba_condition68' not in binary or
            b'ba_condition_counts68' in binary or b'ba_condition_tap68' in binary):
        raise ValueError('R68 requires a non-diagnostic condition helper')
    return lib


def search_options(group, helpers=None, batch=None, passive=None, query=None, reader=None, templates=None, steps=None, reserve=None, filters=None, pools=None, stats=None, aura=None, layout=None, iter_helper=None, keys_helper=None, hash_helper=None, condition_helper=None):
    if group == 'conditions68':
        cond = conditions_library(condition_helper)
        selected = search_options('combined67', helpers, batch, passive, query, reader, templates, steps,
                                  reserve, filters, pools, stats, aura, layout, iter_helper, keys_helper, hash_helper)
        selected['experimental_conditions_r68'] = cond
        return selected
    if condition_helper:
        raise ValueError('Use conditions68 for the condition helper')
    if group == 'combined67':
        if iter_helper or not all((hash_helper, stats, aura, layout, keys_helper)):
            raise ValueError('R67 requires R47, R61, R62, R63 and R66 on control60 without R64')
        lib = Path(hash_helper).resolve(strict=True)
        if b'ba_hash_text47' not in lib.read_bytes():
            raise ValueError('Expected the R47 hash library')
        selected = search_options('keys66', helpers, batch, passive, query, reader, templates,
                                  steps, reserve, filters, pools, keys_helper=keys_helper)
        selected.update(experimental_combined_r67=True, experimental_hash_r47=lib,
                        experimental_stats_r61=stats_library(stats), experimental_aura_r62=aura_library(aura),
                        experimental_layout_r63=layout_library(layout), experimental_hash_shadow=False,
                        experimental_iter_r64=None, experimental_templates_r52=None)
        return selected
    if hash_helper:
        raise ValueError('Use combined67 for the R47 search helper')
    if group == 'keys66':
        if stats or aura or layout or iter_helper:
            raise ValueError('Use control60 without R61/R62/R63/R64 for keys66')
        selected = search_options('control60', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_keys_r66'] = keys_library(keys_helper)
        return selected
    if keys_helper:
        raise ValueError('Use keys66 for the effect-key helper')
    if group == 'iter64':
        if stats or aura or layout:
            raise ValueError('Use control60 without R61/R62/R63 for iter64')
        selected = search_options('control60', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_iter_r64'] = iter_library(iter_helper)
        return selected
    if iter_helper:
        raise ValueError('Use iter64 for the reference-list helper')
    if group == 'layout63':
        if stats or aura:
            raise ValueError('Use control60 without R61/R62 for layout63')
        selected = search_options('control60', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_layout_r63'] = layout_library(layout)
        return selected
    if layout:
        raise ValueError('Use layout63 for the fixed setup plan')
    if group == 'aura62':
        if stats:
            raise ValueError('Use control60 without R61 for aura62')
        selected = search_options('control60', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_aura_r62'] = aura_library(aura)
        return selected
    if aura:
        raise ValueError('Use aura62 for the duplicate aura helper')
    if group == 'stats61':
        selected = search_options('control60', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_stats_r61'] = stats_library(stats)
        return selected
    if stats:
        raise ValueError('Use stats61 for the live stat lookup library')
    if group == 'control60':
        selected = search_options('pools59', helpers, batch, passive, query, reader, templates, steps, reserve, filters, pools)
        selected['experimental_control_r60'] = True
        return selected
    if group == 'pools59':
        selected = search_options('filters58', helpers, batch, passive, query, reader, templates, steps, reserve, filters)
        selected['experimental_pools_r59'] = pools_library(pools)
        return selected
    if pools:
        raise ValueError('Choose pools59 to use worker-local free lists')
    if group == 'filters58':
        selected = search_options('marks55', helpers, batch, passive, query, reader, templates, steps, reserve)
        selected['experimental_filters_r58'] = filters_library(filters)
        return selected
    if filters:
        raise ValueError('Choose filters58 to use candidate predicates')
    if group == 'reserve57':
        selected = search_options('marks55', helpers, batch, passive, query, reader, templates, steps)
        selected['experimental_reserve_r57'] = reserve_library(reserve)
        return selected
    if reserve:
        raise ValueError('Choose reserve57 to use the reservation library')
    if group == 'marks55':
        selected = search_options('steps54', helpers, batch, passive, query, reader, templates, steps)
        selected['experimental_marks_r55'] = True
        return selected
    if group == 'steps54':
        selected = search_options('joint51', helpers, batch, passive, query, reader, templates)
        selected['experimental_steps_r54'] = steps_library(steps)
        return selected
    if steps:
        raise ValueError('Choose steps54, marks55, reserve57, filters58 or pools59 to use the coroutine helper')
    if group == 'templates52':
        selected = search_options('joint51', helpers, batch, passive, query, reader)
        selected['experimental_templates_r52'] = template_library(templates)
        return selected
    if templates:
        raise ValueError('Choose templates52 to use the template helper')
    if group not in ('query51', 'joint51'):
        if query or reader:
            raise ValueError('Select query51 or joint51 to use the additional search helpers')
        return options(group, helpers, batch, passive)
    selected = options('both', helpers, batch, passive)
    selected['experimental_status_query'] = live_query_library(query)
    if group == 'joint51':
        selected['experimental_reader_r49'] = checkpoint_extension(reader)
        selected['experimental_borrow_r46'] = True
    elif reader:
        raise ValueError('Select joint51 for the compiled reader')
    return selected


def series_flags(group, args):
    argv = []
    passive = args.passive_r40
    if group == 'stats61':
        argv += ['--experimental-stats-r61', str(stats_library(args.stats_r61))]
        group = 'control60'
    if group == 'aura62':
        argv += ['--experimental-aura-r62', str(aura_library(args.aura_r62))]
        group = 'control60'
    if group == 'iter64':
        argv += ['--experimental-iter-r64', str(iter_library(args.iter_r64))]
        group = 'control60'
    if group == 'keys66':
        argv += ['--experimental-keys-r66', str(keys_library(args.keys_r66))]
        group = 'control60'
    if group == 'layout63':
        argv += ['--experimental-layout-r63', str(layout_library(args.layout_r63))]
        group = 'control60'
    if group == 'control60':
        argv.append('--experimental-control-r60')
        group = 'pools59'
    if group == 'pools59':
        argv += ['--experimental-pools-r59', str(pools_library(args.pools_r59))]
        group = 'filters58'
    if group == 'filters58':
        argv += ['--experimental-filters-r58', str(filters_library(args.filters_r58))]
        group = 'marks55'
    if group == 'reserve57':
        argv += ['--experimental-reserve-r57', str(reserve_library(args.reserve_r57))]
        group = 'marks55'
    if group == 'marks55':
        argv.append('--experimental-marks-r55')
        group = 'steps54'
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
    if group == 'templates52':
        argv += ['--experimental-templates-r52', str(template_library(args.templates_r52))]
        group = 'joint51'
    if group == 'steps54':
        argv += ['--experimental-steps-r54', str(steps_library(args.steps_r54))]
        group = 'joint51'
    live = group in ('query51', 'joint51')
    if live:
        group = 'reader49' if group == 'joint51' else 'both'
    if group == 'reader49':
        argv += ['--experimental-reader-r49', str(checkpoint_extension(args.reader_r49))]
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
    if live:
        selected['experimental_status_query'] = live_query_library(args.query_r51)
    for name, value in selected.items():
        argv.append('--' + name.replace('_', '-'))
        if isinstance(value, Path):
            argv.append(str(value))
    return argv
