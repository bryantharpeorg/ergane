"""Finite reviewed executor allocations. Runner size never comes from the host."""
from __future__ import annotations

import os
from collections.abc import Mapping

LOCAL = 'local-4'
LOCAL_PROFILES = {LOCAL: 4, 'local-8': 8, 'local-12': 12}
HOSTED = 'hosted-8'


def profile(name: str) -> dict:
    if name in LOCAL_PROFILES:
        width = LOCAL_PROFILES[name]
        workers, vms, cpus, executors, runner = width, 1, width, width, 'local'
    elif name == HOSTED:
        workers, vms, cpus, executors, runner = 8, 8, 2, 1, 'hosted'
    else:
        raise ValueError(f'unapproved execution profile: {name!r}')
    return {'name': name, 'workers': workers, 'vms': vms, 'cpus_per_vm': cpus,
        'executors_per_vm': executors, 'total_cpus': vms * cpus,
        'runner_class': runner, 'matrix': list(range(workers))}


def local_profile(environ: Mapping[str, str] | None = None, *,
                  usable_cpus: int | None = None, single_lane: bool = False) -> dict:
    """Resolve a host declaration; affinity checks availability, never size.

    Finite scaled/nested controls execute one lane regardless of plan width.
    They require one available CPU, including inside a hosted allocation.
    """
    environ = os.environ if environ is None else environ
    declared = profile(environ.get('ERGANE_LOCAL_PROFILE', LOCAL))
    if declared['runner_class'] != 'local':
        raise ValueError('ERGANE_LOCAL_PROFILE requires an approved local profile')
    usable_cpus = len(os.sched_getaffinity(0)) if usable_cpus is None else usable_cpus
    required = 1 if single_lane else declared['total_cpus']
    if type(usable_cpus) is not int or usable_cpus < required:
        raise ValueError(f"local profile {declared['name']} requires {required} usable CPUs; available: {usable_cpus}")
    return declared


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
