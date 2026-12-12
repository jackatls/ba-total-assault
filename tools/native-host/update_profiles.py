"""Shared, explicit opt-in helper sets for offline evaluation and benchmarks."""
from pathlib import Path

BASE = ('status-query', 'position-center', 'passive-schedule', 'expiry',
        'binary-expression', 'entity-traversal', 'passive-scan', 'aura-effect-scan',
        'effect-constraints', 'late-expiry')
GROUPS = ('native', 'legacy', 'cleanup', 'combined', 'indexed', 'host', 'batch')


def options(group, helpers=None, batch=None):
    if group not in GROUPS:
        raise ValueError('Unknown Update profile')
    if group == 'native':
        return {}
    if not helpers or (group == 'batch' and not batch):
        raise ValueError('Provide helper directory and a batch DLL for profile batch')
    names = list(BASE)
    if group != 'legacy':
        names.append('coroutine-cleanup')
    if group not in ('legacy', 'cleanup'):
        names.append('skill-miss')
    result = {'experimental_coroutine_closures': True}
    for name in names:
        library = Path(helpers) / ('ba-' + name + '.dll')
        if group == 'batch' and name == 'entity-traversal':
            library = Path(batch)
        if not library.is_file():
            raise FileNotFoundError(library)
        result['experimental_' + name.replace('-', '_')] = library.resolve()
    if group in ('indexed', 'host', 'batch'):
        result['experimental_indexed_uses'] = True
    if group in ('host', 'batch'):
        result['experimental_observation_metadata'] = True
    return result


def profile(group, helpers, batch):
    argv = []
    for name, value in options(group, helpers, batch).items():
        argv.append('--' + name.replace('_', '-'))
        if isinstance(value, Path):
            argv.append(str(value))
    return argv
