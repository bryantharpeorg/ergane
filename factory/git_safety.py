"""The git settings every worker-side git call carries (spec 291).

Command scope outranks every configuration file, so a `core.fsmonitor` or a
hook planted in a target clone or a node worktree does not run when the worker
runs git there. Automatic maintenance is off too, so the worker never repacks
refs under a node's running sandbox, whose overlay holds its own view of
`packed-refs`. Git reads these variables as command-scope configuration, as it
reads `-c`, since 2.31. They replace any `GIT_CONFIG_*` entries the caller's
environment held.
"""

from __future__ import annotations

_SETTINGS: tuple[tuple[str, str], ...] = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("maintenance.auto", "false"),
    ("gc.auto", "0"),
)


def safe_git_env() -> dict[str, str]:
    """A new dict holding the four settings as git's command-scope environment."""
    env = {"GIT_CONFIG_COUNT": str(len(_SETTINGS))}
    for index, (key, value) in enumerate(_SETTINGS):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
