# The `operator` command

`ergane operator run` runs the brief, the session hook or `rows.py` packaged with this ergane, so a host needs no Ergane checkout to run a repository's hooks.

The wheel carries the three scripts as data under `factory/operator-scripts/`;
an editable install finds the same three in `operator/` beside the `factory/`
package, which is the source tree. Nothing else from `operator/` is packaged:
the wake, the turns and `act.py` run from the deployed worker's tree, and
`operator/bounds.yaml` never ships, because one repository's bounds are no
repository's bounds.

## `ergane operator run <script> [args...]`

Run one of `rows`, `session-brief` or `session-hook`:

```
ergane operator run rows <rows.py arguments>
ergane operator run session-brief <session-brief.py arguments>
ergane operator run session-hook <session-hook.py arguments>
```

The script's source is read from `factory/operator-scripts/<script>.py`, or from
`operator/<script>.py` in an editable install, and run as
`[sys.executable, "-I", "-c", <source>, <args...>]`. It therefore runs under the
CLI's own interpreter with no `__file__` and no script folder on `sys.path`, as
the landed `git show` copies did. Arguments after the script name are passed
through with `argparse.REMAINDER`; the script's stdin, stdout and stderr are the
CLI's, and the command exits with the script's own status.

The child's environment is the CLI's environment plus `ERGANE_OPERATOR_EXE`, the
absolute path of the running `ergane` executable (symlinks kept), so a script
that prints a command can name the same ergane that ran it.

For `session-hook` only, `--rows-file <scripts folder>/rows.py` is appended when
the arguments do not already carry one, so the hook loads the packaged
`rows.py` instead of reading a checkout with `git show`.

A script name outside `rows`, `session-brief` and `session-hook` exits 1 without
starting a process. A package with neither script folder exits 1 naming both
folders it looked in. An unknown verb or missing script name is an argparse
usage error and exits 2.

## Exit codes

| code | meaning |
| --- | --- |
| the script's status | the script ran; its status is passed through |
| 1 | a script name this ergane does not carry, or a package with no scripts |