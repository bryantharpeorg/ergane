---
state: landed
depends_on_landed: [282-the-operator-acts-in-bounded-turns, 285-operator-state-stays-current-between-sessions]
---

# A turn can act, and the wake reaps it

## Scope and authority

Spec 282 made the wake start headless operator turns. The first real turn ran
at 10:54 AM CST on 2026-12-11, in the ordinary lane. It exposed three defects
in what 282 landed:

1. **A turn is never told the command its allowlist allows.** The rendered
   allowlist allows only `python3 -I <deployed tree>/operator/act.py <verb> *`
   and the same form for `rows.py`. `operator/turn.md` names the verbs bare,
   as `act.py show`, and nothing the turn sees names the deployed tree's path.
   So the turn guessed other forms, and every one was denied.
2. **The reap refuses systemd's answer for a finished turn.** systemd 259
   answers `systemctl --user is-active` with exit 4 for a unit it has already
   unloaded, and every turn's unit is unloaded when it ends. The reap accepts
   only exit 0 or 3, so every wake run with a lane has stopped acting since
   10:56 AM.
3. **The wake's own time limit is ignored.** The wake service is
   `Type=oneshot` and sets `RuntimeMaxSec=90`. systemd ignores that setting for
   a oneshot service, so a hung wake is never stopped.

On 2026-12-11 Bryan chose to land these fixes in a small spec of their own,
before spec 286. This spec fixes those three defects and nothing else, within
282's design and D-095. It records no decision. It does not change the
allowlist or the deny list, the lanes, the caps, the bounds, `act.py` or
`rows.py`.

Turn 1's row still reads `running` and holds an unfinished claim. No story
cleans it up: once US1's fix runs, the next wake that acts reaps it like any
other finished turn (plan, "Turn 1").

## What happens today

**Turn 1 could not act.** Its files are in `~/ergane-ops/turns/1/`. Its
`settings.json` allows `python3 -I` followed by
`/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/6dd8847f/tree/operator/act.py`,
a verb and ` *`. Its `result.json` shows 24 model turns, $0.85 and 11
permission denials. Every `act.py` and `rows.py` call was among them, in these
forms:
- `ls operator/ && uv run python operator/act.py show <id> …`
- `python3 operator/act.py show <id>`
- `operator/act.py show <id>`
- `act.py show <id>`, `act.py status` and `act.py pending`
- `python3 -I -c "$(git show origin/ergane-buildout:operator/act.py)" show <id>`
- `rows.py ask --id … --by "daemon turn 1" --text …`

The other three denials were reads outside its allowed paths: the installed
launcher, a `turn.md` in another worktree, and an archived README. Its last
message says it handled nothing: it could not read the question, defer it or
record an ask.

Nothing in the turn's view held the path. `turn.md` says `act.py show`. The
prompt for an event carries no path. The turn is not shown the path of the
file appended to its system prompt. Only a queued row's prompt spells out its
whole `run-row` command. The 282 release check proved only that denials hold.
It never proved that an allowed verb gets through.

**Every acting wake exits 6.** From 10:56 AM the wake's journal shows
`wake: cannot act: systemctl is-active exit 4:` and status 6 on every run with
a lane. On this host, `systemctl(1)` documents exit 4 as "no such unit".
systemd's NEWS for version 253 says that `is-active` returns 4 for an unknown
unit, where it used to return 1 or 3. Each turn runs as a transient unit
started with `--collect`, so systemd unloads it once it ends. The reap in
`operator/turns.py` accepts only 0 and 3, and raises on 4. 282's plan expected
3 for a collected unit, and its test rig answers 3.

**A hung wake is never stopped.** systemd.service(5) says that `RuntimeMaxSec=`
has no effect on a `Type=oneshot` service, and that `TimeoutStartSec=` limits
one. That limit is off by default for a oneshot service. On a daemon-reload at
6:36 PM, the user journal logged that `RuntimeMaxSec=` has no effect with
`Type=oneshot` and was ignored. The timer does not start a unit that is still starting, so one
hung wake would stop every later one. A turn's own unit is different:
`systemd-run` starts it as `Type=simple`, its default, so the unit's
`RuntimeMaxSec` holds.

## User Scenarios & Testing

### User Story 1 - The wake reaps a finished turn, and a hung wake is stopped (Priority: P1)

As the Operator, I want the wake to read systemd's answer for a turn unit it
has unloaded as a finished turn, and the wake service to be stopped after 90
seconds, so that one finished turn no longer stops every later wake from acting
and one hung wake no longer stops every later one from running.

**Independent Test**: Call `operator/turns.py`'s `act_on` through spec 282 US3's
test rig, with a runner that answers `systemctl --user is-active` for a unit
that is not active with exit 4 and `inactive`, as systemd 259 does for an
unloaded unit. Parse `operator/systemd/ergane-operator-wake.service` and read
`operator/README.md`. No `systemctl` process runs.

**Acceptance Scenarios**:

1. **Given** a `running` ordinary turn whose unit's `is-active` exits 4 and
   prints `inactive`, whose `result.json` holds `is_error` false and 11
   permission denials, whose `question_new` event names a question the store
   holds as `ANSWERED`, and whose claim's lease has lapsed, **When** `act_on`
   next runs, with no lanes, **Then** the turn's row records `ended_at`, outcome
   `done` and 11 denials, and its claim is finished `done` by
   `daemon turn <turn_id>`.
2. **Given** a `running` turn whose unit's `is-active` exits 4 and that left no
   `result.json`, **When** the next wake acts, **Then** its row is `killed` and
   its claim is left unfinished, exactly as when `is-active` exits 3. **And**
   exit 4 that prints nothing is read the same way. **And** a `starting` row
   more than 5 minutes old whose unit's `is-active` exits 4 is `killed` with the
   note `never started`.
3. **Given** a `running` turn whose unit's `is-active` exits 1, **When** the
   wake acts, **Then** `act_on` raises an error naming
   `systemctl is-active exit 1`, and the row stays `running` with no `ended_at`.
   **And** given exit 0 and `active`, the row stays `running`.
4. **Given** `operator/systemd/ergane-operator-wake.service`, **When** it is
   parsed, **Then** its `[Service]` section has `Type=oneshot`,
   `TimeoutStartSec=90` and the same `ExecStart` under `flock -n`, and no
   `RuntimeMaxSec`. **And** `operator/README.md` says that a wake is stopped
   after 90 seconds by `TimeoutStartSec=90`, that a oneshot service ignores
   `RuntimeMaxSec`, and no longer names `RuntimeMaxSec=90` as the wake's limit.

### User Story 2 - A turn is told each command in the form its allowlist allows (Priority: P1)

As the Operator, I want `turn.md` to give a turn every command it may run,
whole, with the deployed tree's path, so that a turn runs the form its
allowlist allows instead of guessing one that is denied.

**Independent Test**: Call `act_on` through spec 282 US3's test rig for one
fresh deadline event. Read the argv it started, and the `turn.md` and
`settings.json` it wrote for the turn. Load the `parser()` of `act.py` and of
`rows.py`. No `claude` process runs. The test checks `turn.md` against the
allowlist under Claude Code's documented matching rule; the real turn in the
release check is still the proof that the allowlist works (D-095).

**Acceptance Scenarios**:

1. **Given** a turn the wake has started, **When** its argv is read, **Then**
   `--append-system-prompt-file` names `<ops>/turns/<turn_id>/turn.md`. That
   file is `operator/turn.md` with `{tree}`, `{checkout}` and `{ops}` replaced by
   the paths the turn's settings were rendered with, and nothing else changed.
   Every other element of the argv is as spec 282 left it.
2. **Given** that rendered `turn.md`, **When** each place it names a verb of
   `act.py` or `rows.py` is read, **Then** the verb directly follows
   `python3 -I <tree>/operator/act.py ` or `python3 -I <tree>/operator/rows.py `.
   It names no verb in any other form, such as `act.py show`,
   `operator/act.py show` or `uv run python operator/act.py show`.
3. **Given** each inline code span of the rendered `turn.md` that starts with
   `python3 -I <tree>/operator/`, **When** it is checked against the rendered
   settings under Claude Code's documented rule for `Bash(<prefix> *)` (the
   command is the prefix itself, or the prefix, a space and more), **Then** it
   matches exactly one allow rule and no deny rule, and it holds no `&&`, `||`,
   `;`, `|`, `&`, `$(`, backtick or redirection. **And** under the same rule, no
   allow rule matches the forms turn 1 tried: `act.py show <id>`,
   `operator/act.py show <id>`, `python3 operator/act.py show <id>`,
   `uv run python operator/act.py show <id>` and `act.py pending`.
4. **Given** the verbs those commands use, **Then** they are exactly the verbs
   the allowlist allows: `press`, `answer`, `run-row`, `defer`, `status`,
   `pending` and `show` of `act.py`, and `ask`, `work` and `close-work` of
   `rows.py`.
5. **Given** each of those commands, with its `<…>` placeholders filled from
   the table in `plan.md`, **When** the arguments after its script's path are
   parsed by that script's own `parser()`, **Then** none is refused. **And** a
   placeholder the table does not hold fails the test.
6. **Given** `operator/turn.md`, **Then** it keeps 282's seven points in order,
   tells a turn to run each command exactly as written, and says that any other
   form is denied. It keeps free text inside double quotes, and says that the
   text inside them is plain words: ``The text you put inside double quotes is plain words, with no backtick, no `$`, no double quote and no line break.``
   It is at most 6000 characters, as the template and as rendered with a
   128-character tree path. **And** `operator/turn-settings.json` is unchanged.

## Functional Requirements

- **FR-001**: The reap MUST read `systemctl --user is-active` exit 4 as a unit
  that is no longer running, whatever it prints, and reap that turn exactly as
  it reaps a unit whose `is-active` exits 3. Any exit other than 0, 3 and 4 MUST
  still stop the wake's acting with `systemctl is-active exit <n>`, and leave
  that turn's row as it was.
- **FR-002**: `operator/systemd/ergane-operator-wake.service` MUST limit the
  oneshot wake with `TimeoutStartSec=90`, and MUST NOT set `RuntimeMaxSec`. Its
  type, its `ExecStart`, its description and the timer MUST stay as they are. A
  turn's transient unit MUST keep its `RuntimeMaxSec`.
- **FR-003**: `operator/README.md` MUST say that systemd stops a wake after 90
  seconds through `TimeoutStartSec=90`, and that a oneshot service ignores
  `RuntimeMaxSec`.
- **FR-004**: The wake MUST render `operator/turn.md` for each turn, with the
  tree, checkout and ops paths it renders that turn's settings with, into
  `<ops>/turns/<turn_id>/turn.md`, and MUST pass that file to
  `--append-system-prompt-file`.
- **FR-005**: Every command `operator/turn.md` gives a turn MUST be written
  whole, as `python3 -I {tree}/operator/act.py <verb> …` or
  `python3 -I {tree}/operator/rows.py <verb> …`. Rendered, each MUST match one
  allow rule and no deny rule of the rendered settings, hold no shell operator,
  and parse under its script's own parser. `turn.md` MUST give every verb the
  allowlist allows, and MUST name no verb of either script in another form.
  `operator/turn-settings.json` MUST stay as it is.
- **FR-006**: `operator/turn.md` MUST keep 282's seven points in their order, and
  MUST be at most 6000 characters, both as the template and as rendered with a
  128-character tree path.

## Out of scope

- **Turn 1's row and claim.** No story or script closes them. The fixed reap
  does, at the next wake that acts (plan, "Turn 1").
- **The allowlist and the deny list.** Their rules are right; `turn.md` is
  what disagreed with them. Neither file's rules change.
- **Other `is-active` states**, such as a unit that is still `deactivating`.
- **The wake service's description**, which still says "dry-run" and "acts on
  nothing". Spec 280's test pins it.
- **`operator/STATELESS-DESIGN.md`**, which records the design Bryan approved
  with `RuntimeMaxSec=90` in it. `operator/README.md` is the operating
  document, and it changes.
- **Operator steps.** Redeploying the worker once after US2's merge, copying
  the unit again, running US2's real turn and only then enabling a lane are
  the Operator's, on Bryan's word.
- **Spec 286.** It is a draft that writes some of the same files, and is not
  changed here. Once this spec lands, 286 is checked against it again.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006]
  consumes:
    US1: [operator/turns.py]
```
