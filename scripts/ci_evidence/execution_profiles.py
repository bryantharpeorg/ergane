"""Finite reviewed executor allocations. Runner size never comes from the host."""
from __future__ import annotations

LOCAL = 'local-4'
HOSTED = 'hosted-8'


def profile(name: str) -> dict:
    if name == LOCAL:
        workers, vms, cpus, executors, runner = 4, 1, 4, 4, 'local'
    elif name == HOSTED:
        workers, vms, cpus, executors, runner = 8, 8, 2, 1, 'hosted'
    else:
        raise ValueError(f'unapproved execution profile: {name!r}')
    return {'name': name, 'workers': workers, 'vms': vms, 'cpus_per_vm': cpus,
        'executors_per_vm': executors, 'total_cpus': vms * cpus,
        'runner_class': runner, 'matrix': list(range(workers))}


def validate(value: dict, workers: int, *, expected: str | None = None) -> dict:
    if not isinstance(value, dict):
        raise ValueError('missing execution profile')
    declared = profile(value.get('name'))
    # JSON equality distinguishes booleans from resource counts.
    import json
    if json.dumps(value, sort_keys=True) != json.dumps(declared, sort_keys=True):
        raise ValueError('execution profile drift')
    if type(workers) is not int or workers != declared['workers']:
        raise ValueError('worker count differs from execution profile')
    if expected is not None and declared['name'] != expected:
        raise ValueError('foreign execution profile')
    return declared
