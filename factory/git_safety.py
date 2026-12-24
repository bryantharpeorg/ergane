"""The git settings every worker-side git call carries (spec 291).

Command scope outranks every configuration file, so a `core.fsmonitor` or a
hook planted in a target clone or a node worktree does not run when the worker
runs git there. Automatic maintenance is off too, so the worker never repacks
refs under a node's running sandbox, whose overlay holds its own view of
`packed-refs`. Git reads these variables as command-scope configuration, as it
reads `-c`, since 2.31. They replace any `GIT_CONFIG_*` entries the caller's
environment held.

The last two settings and the two variables beside them keep what the worker
reads equal to what GitHub receives. A node writes the target's real objects and
refs, so it can plant a replace ref or a commit-graph file, and git would then
show the judge a diff that differs from the commits being pushed. The forge
ignores all of these, so the worker does too. The graft setting is a second line
of defence: a node cannot write `info/grafts` since spec 291, but one planted
before that would still be read. Its path is one that cannot exist, because git
prints a deprecation hint for a graft file it can read, even an empty one.

No setting covers two other ways to the same end. A node can overwrite the loose
file of an object its base already had, because git does not check a blob against
its name when it reads one. And it can commit a file, mark it with `git
update-index --assume-unchanged`, and put another version on disk.
"""

from __future__ import annotations

_SETTINGS: tuple[tuple[str, str], ...] = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("maintenance.auto", "false"),
    ("gc.auto", "0"),
    ("core.commitGraph", "false"),
    ("core.useReplaceRefs", "false"),
)

_REAL_HISTORY: dict[str, str] = {
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_GRAFT_FILE": "/dev/null/none",
}

#: For every `git status` and `git diff` the worker runs over a node's files. A
#: node may record a repository of its own inside its worktree; asked whether
#: that repository's files changed, git runs the filters its configuration names,
#: outside the sandbox. This still notices a nested repository that moved to
#: another commit, which is all git records of one. It has to be on the command
#: line: `ignore = none` in the node's `.gitmodules` outranks the same setting at
#: command scope.
NESTED_UNREAD = "--ignore-submodules=dirty"


def safe_git_env() -> dict[str, str]:
    """A new dict holding `_SETTINGS` at git's command scope, and `_REAL_HISTORY`."""
    env = {"GIT_CONFIG_COUNT": str(len(_SETTINGS)), **_REAL_HISTORY}
    for index, (key, value) in enumerate(_SETTINGS):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
