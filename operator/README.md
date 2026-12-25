# Operator tooling

These files are for an operator session: a session working *on* the factory, not
a node working inside it. A dispatched implementer node is bound by its prompt
and the standards file `ergane.yaml` names. Nothing here applies to it.

- `bounds.yaml` lists what an operator session may do without asking. Everything
  else is an ask. Bryan owns the file, and changes to it land as PRs he approves.
  The copy on `ergane-buildout` is the one that binds.
- `session-brief.py` builds a brief from live sources: the operators, the floor, the
  bounds, open asks, grants, queued actions, work in progress, unreconciled prompts,
  peer drops, PRs, findings and specs. Its three parts are head, open rows and live
  summaries. It hands them to a Claude Code session when it starts, resumes,
  clears, compacts or forks. Every source it uses is a read. Its
  `Wake daemon (dry-run)` section is what the wake last recorded.
- `skills/ergane-brief/SKILL.md` prints the whole brief with its sizes from any
  provider with a shell. See [The brief's size](#the-briefs-size).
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
changes every turn. The brief reads the seat's drops, no longer reads the
packet or the away-log, and writes nothing there. Its two derived files are
ephemeral, in a temporary folder. The wake's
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

Rows schema 3 adds `operator_repos`, `repo_scope` and an active-checkout
unique index without changing earlier tables or rows.
A row with no repository is Ergane's, and a new row is refused when more than one repository could own it.
Ask, grant and work ids are host-wide: one id names one row across every repository.
Once another repository is active, an ask, grant or work row written outside a turn names its repository with `--repo` or `--session`.

Run the landed copy from the operator checkout, after the next fetch:

```bash
python3 -I -c "$(git show origin/ergane-buildout:operator/rows.py)" ask --id … --question … --by …
```

The verbs are `ask`, `answer`, `grant`, `close-grant`, `work`, `close-work`,
`import-packet`, `queue`, `claim`, `finish`, `expire`, `keep`, `prompt`, `seen`,
`session-end`, `reconcile`, `repo` and `close-repo`. Every verb requires `--by` to
name who records it; `--db` and `--away-log` can name alternate paths. A grant
can answer an ask or supersede active grants. A claim records a holder and
lease; `finish` records that holder's outcome.

`repo --id <slug> --checkout <absolute-path> --landing-branch <branch>`
records, updates or reopens a repository. An unchanged registration writes
nothing and appends no log line. `close-repo --id <slug>` closes it while
keeping its scoped rows; `ergane`, the home repository, is never closed.
`--repo <slug>` selects a repository for rows and session marks; otherwise
`ERGANE_OPERATOR_REPO`, then the recorded `--session` repository, supplies it.
An existing row keeps its repository and refuses a different named owner.
Inside a turn the environment fixes its repository (default `ergane`), and
`repo` and `close-repo` are refused. `import-packet` remains Ergane's, and
imports add no scope rows; a queued row is its grant's repository's, and
`act.py run-row` runs it only as that repository's landed bounds allow. `repo`
also takes `--github <owner>/<name>`, the GitHub repository a repository's
landed bounds are read from, and `--target <absolute-path>`, the path its epics
are dispatched with, and records them in a `repo_identity` table that the first
such `repo` creates without changing the rows schema; an omitted flag keeps the
recorded value.

Importing the packet is an Operator step, run once on Bryan's word.
The `import-packet` verb copies its approvals, asks, pending decision and next
transition into rows in one transaction, leaving the packet unchanged. A
second import is refused when an id already exists.

Once the rows exist, the brief no longer reads the packet's asks.
It shows every open ask, active grant, pending or claimed queued action, open
work row and session with unreconciled prompts, with their counts. With no
`asks` table it says `no rows yet`.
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
`queue` lane can run anything.
`act.py` checks every press and answer against the landed
`operator/bounds.yaml` of the turn's own repository, read through `gh api` from
the GitHub repository the Operator recorded for it with `rows.py repo
--github`, at its landing branch, never from a checkout.
Three entries under `allowed_unattended` are checked in code for them:
`escalation_buttons` allows RETRY while it is offered and a node-only KILL when
it is not, `escalation_retry` allows only that RETRY, and
`answer_spec_interpretation_questions` allows an answer.
Each is an `- action: <name>` line indented two spaces with nothing after the
name; any other entry grants nothing, and bounds that cannot be read or filled,
or are not version 1, refuse every press and answer.
`act.py run-row` reads the turn's own repository's landed `operator/bounds.yaml`
the same way for a queued row, whose grant's repository must be the turn's own,
and runs the row only when that file grants a fourth entry,
`run_granted_queued_row`, by such a line; bounds that cannot be read or filled,
or are not version 1, refuse every queued row.
An epic is a repository's only when its dispatched target path is the one the
Operator recorded for it with `rows.py repo --target`, or, for a repository
other than Ergane, its checkout when none is recorded, and a turn's repository
is read from the turn's own unit, so no repository's bounds widen another's.
While Ergane is installed with no target recorded with `rows.py repo --target`,
every wake is unavailable and says so, and no repository's turn starts or is
reaped until that target is recorded.
Before any lane is enabled, the Operator runs
the real-turn release check of the template's denials and brief hook.
That check proves that a turn's allowed commands get through, not only that its denied ones are blocked.

Whatever the bounds allow, a story gets one RETRY from `act.py press` in each
run of its epic, and a RETRY that a person pressed counts. It gets another one
only while it waits for something outside itself. Either its newest attempt
waits for a judge that is down, or that attempt passed, the page would end the
story if nobody answered, and the page came at least ten minutes after the last
RETRY. On any other page the turn records an ask and defers, and the page stays
open for Bryan until it expires.

The installed launcher is a copy: a lane takes effect only once the landed
`wake-current.sh` has been copied again and `ERGANE_OPERATOR_LANES` is set in
the service to the comma-separated lanes to enable. With no lanes set, the
wake remains a dry run. For example, `ERGANE_OPERATOR_LANES=deadline,judgment`
selects those two lanes. Deadline turns have a 10-minute hard limit, never wait
on the usage ceiling or an ordinary limit, and run at most 2 at a time for each
repository; another waits until one of them ends.
An escalation or near-expiry question of another repository Ergane builds starts a deadline turn on the same terms while the deadline lane is on, and that turn presses or answers only as its own repository's landed bounds allow, recording an ask and deferring its event otherwise.
Each repository's ordinary turns run one at a time, for at most
30 minutes, at most 6 an hour and 60 a day for that repository; every
repository's ordinary turns wait when the account's weekly usage is 50% or
higher, or unreadable. The brief shows running turns and held reasons.

## Hooking it up

Wiring the three `SessionStart` parts is an Operator step after landing.
The hook is set up per host, in the operator checkout's
`.claude/settings.local.json`, which git ignores. It runs the copy of the script
that is on the landing branch, so the branch the checkout is on changes neither
the script nor the bounds:

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume|clear|compact|fork",
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-brief.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\" --part head",
            "timeout": 45,
            "statusMessage": "Building the Ergane operator brief"
          }
        ]
      },
      {
        "matcher": "startup|resume|clear|compact|fork",
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-brief.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\" --part rows",
            "timeout": 45,
            "statusMessage": "Building the Ergane open rows"
          }
        ]
      },
      {
        "matcher": "startup|resume|clear|compact|fork",
        "hooks": [
          {
            "type": "command",
            "command": "cd /path/to/ergane && s=\"$(git show origin/ergane-buildout:operator/session-brief.py)\" && exec python3 -I -c \"$s\" --checkout \"$PWD\" --part summaries",
            "timeout": 45,
            "statusMessage": "Building the Ergane live summaries"
          }
        ]
      }
    ]
  }
}
```

The local `origin/ergane-buildout` ref decides which version runs. A landed
change to either file reaches new sessions only after the next fetch.
The old one entry without `--part` still works as one string until the
Operator rewires it. Replace `/path/to/ergane` with the operator checkout.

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

## Repositories

Each repository Ergane builds can have the same operator: its rows in the one operator.db, its own bounds, its own brief and session hooks, and the wake's events and bounded turns.
`ergane operator install` records a repository and writes hooks that run the installed CLI's packaged scripts into the repository's untracked `.claude/settings.local.json`; `docs/cli/operator.md` says how they are removed.
Each repository's bounds are its own `operator/bounds.yaml`, as landed on its landing branch: Bryan owns each one, a path in it is `${HOME}` or `${ERGANE_OPS_DIR}`, both of which reach turns, and the factory refuses any node diff that changes it.
The hooks run the session scripts packaged with the ergane executable install recorded, which `ergane operator status` names: install accepts an editable ergane only as `deployments/current/tree/.venv/bin/ergane`, the deployed worker's, so a change reaches the hooks with each `ergane worker deploy`, or, for a non-editable ergane, when it is reinstalled.
Running the install, and moving a repository's operator from a seat to rows, are Operator steps on Bryan's word.

## Limits

- The wake records the floor every two minutes, in dry-run, and acts on nothing
  until phase 2. It records from the moment the Operator installs its timer;
  see [Installing it](#installing-it). Until then the brief's wake section
  says `Not installed`.
- The bounds hold only as far as the model follows them. They do not stop a
  tool call.
- The hook exists only for Claude Code. A Codex operator can print the whole
  brief with `--sizes`, or use the `ergane-brief` skill below.

## The brief's size

The three `SessionStart` strings are head (Operators, Floor, Wake and Bounds),
open rows (asks, grants, queue, work and unreconciled prompts), and live
summaries (peer drops, PRs, findings and specs). Each names its part; the head
also says that a missing part means its hook failed. Claude Code does not
document which of several strings Claude reads first. The size warning sits
at the top of the head string, directly under its title, so it may not be the
first string Claude reads.

Each string the brief prints holds at most 9,500 characters, under Claude Code's limit of 10,000.
The head and the whole one-string form reserve 800 characters for a warning,
leaving 8,700 for the fit whether or not the warning fires. If the fixed head
sections alone exceed the limit, they print whole with a notice: Claude Code
shows the first 2,000 characters and saves the longer string to a file without
asking the session to read it. The brief has a 35-second deadline inside the
hook's 45-second timeout, and reports failed sources as `unavailable:`.

Fitting first tries every line in full, then row lines at 80 characters, then
ids. In the whole-string form it next moves Specs, Findings, Open PRs and Peer
drops, in that order. Finally it lists excess row ids only in a file, starting
with the last item of the last row section. Head and live summaries stay whole.
The notice states what was shortened or moved and how many rows are listed
only in a file. It says that what is only in the file is not in the context
until the session reads it, and gives the `--sizes` command. When no file can
be written, it reports the reason and the omitted counts with that command.

The whole-string form writes `brief.<slug>.md` (`brief.ergane.md` for the home
repository), holding the full brief, and the rows part writes
`brief-rows.<slug>.md`, holding all row sections. Both are session-neutral,
with no hook source in the full brief's title. They are written only when ids
do not fit, never inside a turn. The folders tried in order are
`$XDG_RUNTIME_DIR/ergane-brief` (only with an absolute runtime path), then
exactly `/tmp/ergane-brief-<uid>`. Both are private, owned by the current user,
mode 0700; the files are mode 0600 and replaced atomically. No other temporary
folder is used. Every session start cleans both folders of matching regular
brief files older than 24 hours, without following symlinks or recursing.
Cleanup never creates a folder and preserves the file just written; a reboot
also clears both folders on this host. `--text` and `--sizes` create, write and
remove nothing, and open no brief folder.

The brief's two files are temporary plumbing from the database to the session, which reads them; Bryan never opens or manages them.

The warning measures the full brief before fitting. Its only trigger is the
estimated tokens exceeding `ERGANE_BRIEF_WARN_PERCENT` (default 1) percent of
`ERGANE_BRIEF_WINDOW_TOKENS` (default 500000). A brief exceeding one hook string
alone does not trigger it. The window is configured, not detected. Tokens are
estimated as characters divided by 3.5, rounded up; they are not measured model
usage. The warning lists the largest sections, row counts and stale ids.
Nothing is hidden or dropped because of the warning.

Set these knobs in the head hook command, after the guarded `git show`:

```bash
cd /path/to/ergane && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && exec env ERGANE_BRIEF_WINDOW_TOKENS=500000 ERGANE_BRIEF_WARN_PERCENT=1 python3 -I -c "$s" --checkout "$PWD" --part head
```

The window accepts an integer from 1,000 to 10,000,000; the warning percent
accepts a number above 0 and at most 100. Stale thresholds are
`ERGANE_BRIEF_STALE_ASK_DAYS` (7), `ERGANE_BRIEF_STALE_GRANT_DAYS` (14) and
`ERGANE_BRIEF_STALE_WORK_DAYS` (3), each an integer from 1 to 365. Set stale
knobs consistently in all three hook commands. Invalid knob values produce a
notice and use the default. Done and stale items lead their sections; sessions
other than this one are stale after 30 days or when their transcript is gone.
A stale item is closed or kept on Bryan's word.
`rows.py answer`, `close-grant` or `close-work` closes a row;
`rows.py keep --kind <ask|grant|work> --id <id> --until <UTC time> --note <why>`
keeps it until that review time. Stale prompts are reconciled on Bryan's word.

For inspection from any folder, `--sizes` prints each part's and section's
characters, estimated tokens and items, the totals, limits, window percentage
and what each hook string would shorten or list in a file, then every full
line. It reads sources without changing rows or files. Set
`ERGANE_OPERATOR_CHECKOUT` to the operator checkout, or replace
`/path/to/ergane` in this command when the variable is not set:

```bash
cd "${ERGANE_OPERATOR_CHECKOUT:-/path/to/ergane}" && s="$(git show origin/ergane-buildout:operator/session-brief.py)" && python3 -I -c "$s" --checkout "$PWD" --sizes < /dev/null
```

Installing the skill is an Operator step.
From the operator checkout after fetching the landed copy, copy the skill
user-wide for Codex and link Claude Code's alias:

```bash
mkdir -p ~/.agents/skills/ergane-brief ~/.claude/skills
s="$(git show origin/ergane-buildout:operator/skills/ergane-brief/SKILL.md)" && printf '%s\n' "$s" > ~/.agents/skills/ergane-brief/SKILL.md
ln -s ../../.agents/skills/ergane-brief ~/.claude/skills/ergane-brief
```

Invoke `ergane-brief` from any provider with a shell. The skill prints the
size table through `| Total` unchanged. When the output is longer than the tool
shows, it gives Bryan the command above to run himself (prefixed `!` in Claude
Code). No story installs the skill or edits a settings file.

## The wake (dry-run)

The wake (`wake.py`) records the floor so that it has a history that does not
depend on an operator session being open. One wake reads the running epics and
their nodes, the escalations and questions still waiting, and the landing
branch's tip. It writes one row to `operator/operator.db` under `~/ergane-ops`
(or `$ERGANE_OPS_DIR`), with the events that are new since the last good wake:
a merged node, an escalation waiting, a killed node, an epic that ended, an
epic that is wedged because its workflow task keeps failing.

A wedged epic can answer nothing, so the wake keeps what it last knew of it. An
epic that was already wedged when the wake first saw it never said which
repository it belongs to: its event is recorded with target `unknown`, and an
event with no known target is held and starts no turn. `ergane status` and
`ergane doctor` name such an epic as well.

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
and systemd stops a wake after 90 seconds (`TimeoutStartSec=90`). A oneshot
service ignores `RuntimeMaxSec`, so the wake's limit is its start timeout.
