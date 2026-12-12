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

## `ergane operator install <path> --by NAME`

`ergane operator install <path> --by NAME` records the repository at `<path>` as
an operator repository and writes its hooks into that repository's
`.claude/settings.local.json`. It needs no Ergane checkout: the hooks run this
CLI's packaged scripts with `ergane operator run`. Every check runs before any
write, and a refusal changes no settings file, manifest or row.

The slug comes from the repository's registry entry, or is `ergane` for an
unregistered checkout whose landing branch carries `operator/rows.py`. A
registry entry named `ergane` must also carry that file on its landing branch,
and at most one Ergane checkout may be installed. The executable is the
absolute `ergane` running the install; an editable install is accepted only
through `deployments/current/tree/.venv/bin/ergane`, the deployed worker's
stable link, whose target must be its editable source. A non-editable `ergane`
is accepted at any absolute path.

The command reads the target's manifest for its landing branch, records the
repository through the packaged `rows.py`, writes the six hook entries, and
records its ownership manifest. The repository must have a manifest, its
`.claude/settings.local.json` must be ignored by git, and the settings file must
be a regular file holding a JSON object. Existing keys, matcher groups and
their order are kept, as is the file's mode (a new file is `0600`). Install
refuses a symlink, a non-object settings file, and any group running the brief
or the session hook that its manifest does not own. It also refuses a missing
`ergane-cli` distribution, a `direct_url.json` that is not a JSON object, a
package carrying no operator scripts, and an editable `ergane` reached outside
the current-build link. Nothing under `.codex`, `.agents` or `HOME/.claude` is
read or written.

The six entries are three `SessionStart` matcher groups, for `head`, `rows` and
`summaries`, one `UserPromptSubmit`, one `Stop`, and one `SessionEnd`. Each
runs the recorded executable's `operator run` with `--repo <slug>`, and, when
there is an Ergane checkout, `--checkout <path>`. The three brief commands run
`session-brief --part <part>`; the other three run `session-hook`. Every command
ends ` || exit 1`, so a failure is never Claude Code's blocking exit 2.

The manifest is `$ERGANE_STATE_HOME/ergane/operator/hooks.json` (or the
resolved XDG state home's `ergane/operator/hooks.json`). Version 1 records, per
repository, its slug, settings path, whether install created the file, the
recorded executable, the Ergane checkout (or null), the landing branch and
each entry's event, part, canonical-JSON digest and group. Each repository's
bounds are its own `operator/bounds.yaml`, as landed on its landing branch:
Bryan owns each one, a path in it is `${HOME}` or `${ERGANE_OPS_DIR}`, both of
which reach turns, and the factory refuses any node diff that changes it.

Running install is an Operator step on Bryan's word, with no Claude Code
session open in that repository. On a host with a worker, run it through
`deployments/current/tree/.venv/bin/ergane`, the deployed worker's stable link.
Running it again with the same values changes nothing; through another
executable it replaces only current groups it owns, appends missing ones and
keeps and names hand-edited ones.

The hooks run the session scripts packaged with the ergane executable install recorded, which `ergane operator status` names: install accepts an editable ergane only as `deployments/current/tree/.venv/bin/ergane`, the deployed worker's, so a change reaches the hooks with each `ergane worker deploy`, or, for a non-editable ergane, when it is reinstalled. Running the install, and moving a repository's operator from a seat to rows, are Operator steps on Bryan's word. The uninstall and teardown steps remove exactly the entries install wrote and nobody has edited since; an edited entry is kept and named.

## `ergane operator uninstall <path> --by NAME`

`ergane operator uninstall` closes the repository, then removes exactly the entries install wrote and nobody has edited since; an edited entry is kept and named.

For a repository other than `ergane`, the command first runs the packaged
`rows.py close-repo` through this CLI's `operator run`, so the repository's
brief and hook stop acting before any settings write. An already-closed or
unknown row is reported and is not a failure; any other nonzero status stops
the command before it writes. `ergane` is the home repository and is never
closed.

Then each recorded entry is checked against the settings file. Unchanged
entries are removed, an edited entry is kept and named, and an entry somebody
deleted is dropped from the manifest as missing. The settings file keeps its
mode; an empty event list or `hooks` object the removal leaves is removed; and a
settings file install created is removed when what is left is `{}`. The
manifest keeps only the edited entries, or drops the repository when none are
left. A repository the manifest does not name has nothing to remove. Run
uninstall with no Claude Code session open in that repository, as install.

## `ergane operator status`

`ergane operator status` reports every installed repository and writes
nothing. It prints one line per manifest repository:

```
<slug> <path> entries: <n> current, <n> changed, <n> missing; row: active|closed|absent; executable: <path> present|missing
```

The entries are current when their canonical JSON still matches the manifest's
digest, changed when the group still runs the recorded script, repository and
part but was edited, and missing otherwise. The row is read read-only from
`operator.db` at `$ERGANE_OPS_DIR/operator/operator.db`, or
`~/ergane-ops/operator/operator.db` when `ERGANE_OPS_DIR` is unset, and is
`absent` when there is no database, table or row. The executable is the one
install recorded, `missing` when it is no longer a file, as after a redeploy
removes its deployment tree. With no installed repository it prints `no
repository has operator hooks; ergane operator install adds them`.

## Exit codes

| code | meaning |
| --- | --- |
| the script's status | the script ran; its status is passed through |
| 1 | an install or uninstall refusal, a script name this ergane does not carry, or a package with no scripts |