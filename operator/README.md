# Operator tooling

These files are for the operator seat: a session working *on* the factory, not
a node working inside it. A dispatched implementer node is bound by its prompt
and the standards file `ergane.yaml` names. Nothing here applies to it.

- `bounds.yaml` lists what an operator session may do without asking. Everything
  else is an ask. Bryan owns the file, and changes to it land as PRs he approves.
  The copy on `ergane-buildout` is the one that binds.
- `session-brief.py` builds a brief from live sources: the seat, the floor, the
  bounds, open asks, peer drops, PRs, findings, specs and the away-log. It hands
  the brief to a Claude Code session when the session starts, resumes, clears or
  compacts. Every source it uses is a read. Its `Wake daemon (dry-run)` section
  is what the wake last recorded.
- `wake.py` is the wake, and `wake-current.sh` is the launcher the timer runs.
  They are described under [The wake (dry-run)](#the-wake-dry-run).

## What stays outside git

The operator packet, the away-log and the plate-solver seat's drops stay in
`~/ergane-ops`, or in `$ERGANE_OPS_DIR` if that is set. They are state that
changes every turn. The brief reads them and never writes them. The wake's
database, `operator/operator.db` under the same directory, holds one row per
wake and the events it saw. The brief opens it read-only.

## Hooking it up

The hook is set up per host, in the operator checkout's
`.claude/settings.local.json`, which git ignores. It runs the copy of the script
that is on the landing branch, so the branch the checkout is on changes neither
the script nor the bounds:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume|clear|compact",
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-brief.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\"",
            "timeout": 45,
            "statusMessage": "Building the Ergane operator brief"
          }
        ]
      }
    ]
  }
}
```

The local `origin/ergane-buildout` ref decides which version runs. A landed
change to either file reaches new sessions only after the next fetch.

To see the brief by hand:

```bash
python3 operator/session-brief.py --text < /dev/null
```

## Limits

- The wake records the floor every two minutes, in dry-run, and acts on nothing
  until phase 2. It records from the moment the Operator installs its timer;
  see [Installing it](#installing-it). Until then the brief's wake section
  says `Not installed`.
- The bounds hold only as far as the model follows them. They do not stop a
  tool call.
- The hook exists only for Claude Code. A Codex operator gets no brief.

## The wake (dry-run)

The wake (`wake.py`) records the floor so that it has a history that does not
depend on an operator session being open. One wake reads the running epics and
their nodes, the escalations and questions still waiting, and the landing
branch's tip. It writes one row to `operator/operator.db` under `~/ergane-ops`
(or `$ERGANE_OPS_DIR`), with the events that are new since the last good wake:
a merged node, an escalation waiting, a killed node, an epic that ended.

It is a dry run. It reads only and acts on nothing: it signals, terminates,
fetches, answers and dispatches nothing, and nothing is done with what it
records until phase 2. A source it cannot read makes the wake `unavailable`,
which the brief names; it is never read as an empty floor.

The brief's `Wake daemon (dry-run)` section shows the last wake. `STALE:` at
its head means no wake for more than ten minutes, so the timer may be stopped.
While the timer is not installed, the section says so.

The timer runs the launcher (`wake-current.sh`) every two minutes. The launcher
asks Temporal which worker version is current and runs that version's deployed
`operator/wake.py` with the system `python3 -I`. It exits with status 4, and
runs no wake, when there is no current version or that version's tree has no
`operator/wake.py`.

### Installing it

These are operator steps. The Operator runs them by hand on the host; neither
the factory nor any agent it dispatches installs the wake. Each step copies the
landed file, so the branch the checkout is on does not matter. Run them from
the operator checkout, after `git fetch origin`. Nothing is installed until
the last step.

1. Operator step: put the launcher in place, executable.

   ```bash
   mkdir -p ~/.local/libexec
   git show origin/ergane-buildout:operator/wake-current.sh > ~/.local/libexec/ergane-operator-wake
   chmod 0755 ~/.local/libexec/ergane-operator-wake
   ```

2. Operator step: put the two unit files where the user's systemd looks.

   ```bash
   mkdir -p ~/.config/systemd/user
   for unit in ergane-operator-wake.service ergane-operator-wake.timer; do
    git show "origin/ergane-buildout:operator/systemd/$unit" > ~/.config/systemd/user/"$unit"
   done
   ```

3. Operator step: have systemd read the units.

   ```bash
   systemctl --user daemon-reload
   ```

4. Operator step: start the timer.

   ```bash
   systemctl --user enable --now ergane-operator-wake.timer
   ```

To stop it, the Operator runs `systemctl --user disable --now
ergane-operator-wake.timer`; the brief then shows the last wake as `STALE:`.

The service takes one lock under `flock -n`, so two wakes never run at once,
and systemd stops a wake after 90 seconds (`RuntimeMaxSec=90`).
