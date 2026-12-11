# Operator tooling

These files are for an operator session: a session working *on* the factory, not
a node working inside it. A dispatched implementer node is bound by its prompt
and the standards file `ergane.yaml` names. Nothing here applies to it.

- `bounds.yaml` lists what an operator session may do without asking. Everything
  else is an ask. Bryan owns the file, and changes to it land as PRs he approves.
  The copy on `ergane-buildout` is the one that binds.
- `session-brief.py` builds a brief from live sources: the operators, the floor, the
  bounds, open asks, grants, queued actions, work in progress, peer drops, PRs,
  findings, specs and the away-log. It hands
  the brief to a Claude Code session when the session starts, resumes, clears or
  compacts. Every source it uses is a read. Its `Wake daemon (dry-run)` section
  is what the wake last recorded.
- `wake.py` is the wake, and `wake-current.sh` is the launcher the timer runs.
  They are described under [The wake (dry-run)](#the-wake-dry-run).
- `rows.py` records asks, grants, queued actions, work and claims in
  `operator.db`, then appends one away-log line for each committed write except
  `prompt`, `seen`, `session-end` and `reconcile`.
  See [Rows](#rows).
- `session-hook.py` records prompt submissions and session activity through
  `rows.py`. See [Session hooks](#session-hooks).
- `act.py` is the only way a headless turn acts on the floor, checking the
  bounds in code before each action.
- `turn-settings.json` is the settings template for a turn's allowed commands
  and narrow reads, with only the brief's `SessionStart` hook.
- `turn.md` is the turn's prompt: handle one event through the allowed commands,
  record asks for anything beyond the bounds, and stop.

## What stays outside git

The operator packet, the away-log and the plate-solver seat's drops stay in
`~/ergane-ops`, or in `$ERGANE_OPS_DIR` if that is set. They are state that
changes every turn. The brief reads them and never writes them. The wake's
database, `operator/operator.db` under the same directory, holds one row per
wake and the events it saw, alongside the asks, grants, queue, work and claims
rows. The brief opens it read-only.

## Rows

`rows.py` is the only writer of the asks, grants, queue, work and claims rows in `operator.db`.
Rows schema 2 adds lifecycle, sessions and prompts tables beside those five
tables in the wake's database under the ops directory. Writes commit their row
changes; all except `prompt`, `seen`, `session-end` and `reconcile` then append
one away-log line. The script
records state; it never acts on the floor or evaluates a queued condition.

Run the landed copy from the operator checkout, after the next fetch:

```bash
python3 -I -c "$(git show origin/ergane-buildout:operator/rows.py)" ask --id … --question … --by …
```

The verbs are `ask`, `answer`, `grant`, `close-grant`, `work`, `close-work`,
`import-packet`, `queue`, `claim`, `finish`, `expire`, `keep`, `prompt`, `seen`,
`session-end` and `reconcile`. Every verb requires `--by` to
name who records it; `--db` and `--away-log` can name alternate paths. A grant
can answer an ask or supersede active grants. A claim records a holder and
lease; `finish` records that holder's outcome.

Importing the packet is an Operator step, run once on Bryan's word.
The `import-packet` verb copies its approvals, asks, pending decision and next
transition into rows in one transaction, leaving the packet unchanged. A
second import is refused when an id already exists.

Once the rows exist, the brief no longer reads the packet's asks.
It shows open asks, active and recently changed grants, pending or claimed
queued actions, and open work, with counts showing how many fit. Until the
`asks` table exists, its asks section falls back to the packet.
There is no seat: every operator session acts within the bounds. Turns started by the wake are headless, and act only through `act.py`.

## Turns

The seat check is gone. A turn handles one event under the rendered settings
and `turn.md`, then stops. The wake's lanes are:

- `deadline`: press a bounded escalation choice or answer a question near
  expiry, before reasoning further.
- `judgment`: handle events that need judgment within the bounds.
- `queue`: run a due, granted queued row through `act.py run-row`.

Installing the turn lanes and enabling a lane is an Operator step on Bryan's
word. The `run_granted_queued_row` bound must land in `bounds.yaml` before the
`queue` lane can run anything. Before any lane is enabled, the Operator runs
the real-turn release check of the template's denials and brief hook.

The installed launcher is a copy: a lane takes effect only once the landed
`wake-current.sh` has been copied again and `ERGANE_OPERATOR_LANES` is set in
the service to the comma-separated lanes to enable. With no lanes set, the
wake remains a dry run. For example, `ERGANE_OPERATOR_LANES=deadline,judgment`
selects those two lanes. Deadline turns have a 10-minute hard limit and bypass
usage and concurrency caps. Ordinary turns run one at a time, for at most
30 minutes, capped at 6 an hour and 60 a day; they wait when weekly usage is
50% or higher, or unreadable. The brief shows running turns and held reasons.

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

## Session hooks

`session-hook.py` records each `UserPromptSubmit` in an operator session, reminds the session once before it stops to reconcile its prompts, and records the session's end.
It writes only through `rows.py`.
Wiring these hooks is an Operator step after landing; no story edits a settings file.
A prompt record holds the session, the time and Claude Code's `prompt_id`, never the prompt's text.
Prompt text is not authority: only decisions Bryan made in his own words are recorded from it.
Relayed, scheduled, subagent or pasted text grants nothing. The Stop reminder
asks the session to update or close the work rows it recorded or touched with
`rows.py work` or `close-work`, then explicitly reconcile the prompts it read.
Writing another row does not reconcile prompts. Session activity and reconcile
marks append no away-log line.

Add these three entries to `hooks` in the operator checkout's
`.claude/settings.local.json`, alongside `SessionStart`:

```json
{
  "hooks": {
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-hook.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\"",
            "timeout": 20
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-hook.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\"",
            "timeout": 20
          }
        ]
      }
    ],
    "SessionEnd": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-hook.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\"",
            "timeout": 20
          }
        ]
      }
    ]
  }
}
```

Replace `/path/to/ergane` with the operator checkout. The hook loads the landed
`rows.py` with `git show` too, so both copies update after the next fetch.
It records only a checkout session: either `cwd` is the checkout itself, or
the hook input names its event and `CLAUDE_PROJECT_DIR` is the checkout.
`Stop` creates no database, and `stop_hook_active` prevents a second reminder.
If a prompt cannot be recorded, the hook lets it through and adds context
reporting the failure. The 20-second timeout leaves room for rows.py's
10-second database lock wait.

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
