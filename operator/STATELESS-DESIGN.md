# A stateless operator

Spec 286 extends this design to every repository Ergane builds; where this page scopes it to Ergane, or says other repositories' events are skipped, it describes the design before 286.

Status: **approved by Bryan on 2026-12-06** ("i approve of the design"), with no
MCP server for now. D-094 records it. It is built as factory specs, one per
phase, starting with spec 280 (phase 0). That replaces Decision 1's
recommendation of an operator PR: Bryan asked for it to be broken into specs.
Decisions 3, 4, 7 and 8 stay open until phase 2 is refined.

Written 2026-12-06 by the operator seat (7dffbd47) on Bryan's "Yes" to "design
the stateless operator, draft only". Revised the same evening after an
adversarial review by a Fable 5 subagent. The seat re-checked the review's
claims against the tree and the CLI before folding them in (see
"Review record" at the end). This document describes; it binds no
implementer. Each phase's spec does.

## The goal

Bryan, 2026-12-06: "I want to get to where get to more of a stateless operator
so I dont have to do handoffs."

Today the operator is one long-lived Claude Code session, the seat. It watches
the floor, acts within `bounds.yaml`, and holds the night's plan in its head and
in a 16 KiB packet. When it ages out, someone appoints a successor. The goal is
that no session is special. Any operator turn starts cold, reads the same
sources, acts within the same bounds and stops, and nothing is lost when it
stops.

## What already exists

- **`operator/bounds.yaml` and `operator/session-brief.py`** (#941). The
  standing policy, and an ~8.8 KB brief built from live sources and injected by
  a SessionStart hook. That is why tonight's compaction resumed without a
  handoff.
- **The packet** (`~/ergane-ops/operator/operator-packet.json`) and the
  append-only **away-log**.
- **A push channel.** Escalations and builders' questions already reach Bryan's
  Telegram through the factory's own transport. `ergane-bridge.service` runs
  `factory.notify.service`, and every escalation row since 12-05 has
  `delivered = 1`.
- **Two idempotent guards.** An escalation or question is decided by one guarded
  UPDATE in the verification store; a second press is recorded as late and
  changes nothing. A second `build start` for a running epic is refused by its
  Temporal workflow id ("epic … is already running").

## What still forces a seat

1. **Watchers live in the seat.** Every wait tonight (an epic ending, a PR
   merging, a question arriving) was a background shell of this session. If the
   session ends, nothing watches. An escalation then expires after its hour,
   and expiry kills the node, as 269 US1 on 10-31 and plate-solver 063 us15 on
   12-05 both show.
2. **Granted follow-ups are prose.** "When 276 us2 lands, start 271 on Sonnet"
   sat in the packet's `next_transition` as a sentence.
3. **Ownership is a session id.** The brief tells every session that is not the
   packet's owner to stay read-only (`session-brief.py` `seat()`), so a new
   session must be appointed. That appointment is the handoff.
4. **The packet is the one shared mutable file, and it is full.** It is
   rewritten whole by whoever acts, at about 15 KB of its 16 KiB. The brief
   shows 12 of its 19 open asks and sits at 8.8 KB of its 9 KB cap.
5. **The hook runs the `~/ergane-ops` copy of the brief.** The operator checkout
   is on an old branch with no `operator/` directory.

## The design in one paragraph

A small **model-free wake daemon** (a systemd timer) reads the floor every two
minutes and compares a digest. When something changes, it does nothing (noise),
marks a **queued granted action** as ready, or starts a **fresh headless
operator turn** (`claude -p`) for anything that needs judgment. Turns run under
a **mechanical tool surface**: `dontAsk` with an explicit allowlist of wrapper
scripts, so the bounds stop tool calls instead of relying on the model.
Operator state moves from the packet into rows (asks, grants, queue, claims) in
a small SQLite store, written only through those wrappers. The away-log stays
the append-only history. Nothing owns anything, so there is nothing to hand
off.

## Pieces

### 1. The wake daemon (no model)

`wake.py`, run by `ergane-operator-wake.timer` (`OnUnitActiveSec=2min`, like
`ergane-probe.timer`) as a oneshot with `RuntimeMaxSec=90` under `flock -n`. A
hung run is killed and the next one fires.

**Where its code comes from.** The daemon, `turn.md` and `turn-settings.json`
are read from the **current worker's frozen tree**
(`~/.local/state/ergane/supervision/deployments/<current>/tree/operator/`),
never from the operator checkout's branch. `bounds.yaml` is read at the landing
tip through `gh api …/contents?ref=ergane-buildout`, a read. A landed bounds
change therefore binds at once, and operator code changes ship with a worker
deploy. No `git fetch` is needed.

**Reads only:**
- `temporal workflow list` to find workflows;
- `describe` and the `escalation_status` query for each pending escalation and
  question, and its expiry;
- `gh api` for the landing tip and watched PRs;
- the runtime DBs.

**Only Ergane's floor.** Ids carry no target, and spec numbers collide across
targets, so no id pattern can be trusted. The daemon resolves every escalation
and question to its parent epic, and the epic to its `graph.target_repo`, and
skips anything that is not Ergane's. plate-solver stays with its own seat.

| Event | Example | Handled by |
| --- | --- | --- |
| noise | heartbeats, a gate still running | nothing; the digest updates |
| milestone | a node MERGED, an epic COMPLETED, a PR merged | queued rows are re-evaluated; one away-log line |
| needs judgment | a new question, a failed queued action, a node KILLED, a stuck epic | an ordinary turn |
| deadline | an escalation, whenever seen; a question within 60 minutes of expiry | a **deadline turn** (below) |

**Why a systemd timer, and not a Temporal Schedule or Claude's scheduler.** A
Temporal Schedule would be durable and visible in the UI, and it is how
`ergane-roadmap-*` runs: every 5 minutes, overlaps skipped. But its action is a
workflow, which means factory code and a spec. It is the right end state for
the in-factory supervisor. Claude Code's `/loop` and cron need an open session,
and cloud routines cannot reach Temporal. The timer is the bridge `operator/`
can ship now.

### 2. Granted queued actions (data, not prose)

A grant that waits on a condition becomes a row:

```yaml
id: q-271-after-276
grant: queue_271_and_274_overnight
source: 'Bryan "Both", 2026-12-06 5:54 PM CST'
when: {epic: epic-276-a-builder-leaves-the-full-suite-to-the-factory, status: COMPLETED}
requires: [no_draining_pinned_epics]
run: [bash, ~/ergane-ops/operator/dispatch-271-sonnet.sh]
env: {GO: "1", BASE: "@landing_tip", WORKER: "@current_worker"}
mode: model
expires: 2026-12-07T18:00:00Z
state: pending        # pending -> claimed -> done | failed | expired
```

- **Single use.** A row moves to `claimed` in one SQLite transaction before
  anything runs.
- **`@landing_tip` and `@current_worker`** are resolved at run time.
  `@current_worker` is Temporal's current version.
- **`mode: model` for every dispatch, for now.** Today's dispatch scripts do
  three things on `always_ask`'s list:
  - fetch into the target clone;
  - install a persona overlay;
  - read the worker's OAuth token out of `/proc` to probe the model.

  So a turn runs them, told exactly what the script will do. `mode: direct`
  (the daemon runs the script with no model) is reserved for scripts that do
  nothing on that list. Trimming the dispatch scripts until they qualify is a
  separate piece of work.
- **`requires: no_draining_pinned_epics`.** The skew guard refuses every new
  epic while an epic pinned to a draining worker version runs (finding
  `cli/the-skew-guard-reads-a-draining-epics-revision…`, filed 12-06). A row
  whose requirement fails stays pending. Starting through the old CLI is a
  judgment that needs Bryan, as it did tonight.

Tonight, as rows: 276's epic completed at 8:01 PM. By 8:03 the row would have
been ready, its requirement would have failed (277 us1 was pinned to the
draining a291a655), and a turn would have recorded the ask Bryan answered with
"1."

### 3. Operator turns (disposable)

The daemon starts each turn in `~/code/ergane` like this:

```
claude -p "<event>" --model claude-opus-5-5 --effort xhigh \
  --permission-mode dontAsk --permission-prompts none \
  --setting-sources local --settings <deployed>/operator/turn-settings.json \
  --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  --append-system-prompt-file <deployed>/operator/turn.md \
  --max-turns 40 --output-format json
```

- **`dontAsk` and `--permission-prompts none`.** Anything not allowed is denied
  at once; there is nobody to prompt. This user's default mode is `auto`
  (`~/.claude/settings.json`), so the mode must be set explicitly.
- **`--setting-sources local`** keeps `~/.claude/settings.json` out. Its
  `defaultMode: auto` would otherwise govern the turn, and `--settings` merges
  allow lists rather than replacing them. The local file keeps the SessionStart
  hook (the brief) and allows only reads of `~/ergane-ops`.
- **`--strict-mcp-config` with no servers** drops the HOME's MCP servers: mail,
  calendar, drive and the browser.
- **The allowlist names wrapper scripts at fixed paths, not CLI verbs:**
  - `press.py RETRY|KILL` validates the choice, because `build resolve` takes
    the choice last and a pattern cannot constrain it;
  - `answer.py`, `claim.py`, `record.py` (ask, grant and away-log writes), and
    `run-row.py <row-id>` for a claimed queued row;
  - read-only temporal and gh verbs.

  There is no `Write` or `Edit` (a turn that can edit a script it may run can
  run anything), no `Agent`, and no `bash *`, `python3 *` or `uv run *`. Deny
  rules cover `git fetch`/`push`, `gh pr merge`/`edit`, temporal
  `signal`/`terminate`/`reset` and `systemctl`, and deny wins at every level.
  Bash patterns are not a security boundary on their own. The boundary is that
  nothing allowed interprets text the model wrote.
- **Audit.** Each turn's session id goes into the store, and its transcript is
  copied to `~/ergane-ops/turns/`, because `-p` transcripts age out after 30
  days.
- **Lanes and caps:**
  - **Deadline turns** never wait. One may start while an ordinary turn runs.
    It has a 10-minute clock and no hourly cap, and is told to press the
    bounded answer first and reason second.
  - **Ordinary turns** run one at a time, with a 30-minute clock enforced by
    the daemon (`timeout`, then SIGKILL), at most 6 an hour and 60 a day.
  - A killed turn's claim is released by the daemon, and the kill is logged.

### 4. State as rows; claims only where the floor has no guard

**The packet goes.** Its `state` section is what the brief already derives
live. Its `authorizations`, `pending_decision` and `next_transition` become
rows in `operator.db` (`asks`, `grants`, `queue`), written only through
`record.py` and `claim.py`. The away-log stays the history: `O_APPEND`, one
line per write, so two writers interleave rather than clobber. This also
removes the 16 KiB ceiling and the "N of M asks shown" truncation.

**Claims** are leased:

```
claims(event_id PRIMARY KEY, claimed_by, claimed_at, lease_until, outcome, finished_at)
```

A claim is required for a queued row and for record writes. It is advisory for
pressing an escalation or answering a question, which the store already
serializes, and for `build start`, which Temporal already serializes. A claim
past `lease_until` with no outcome is reclaimable once the daemon confirms the
holder's process is gone. Interactive sessions and Bryan's Telegram presses sit
outside the claim table by construction. The design does not pretend otherwise:
the store's guard is what makes them safe.

**The seat check goes.** `seat()` stops gating on a session id. Every session
in `~/code/ergane` gets the brief and acts within the bounds. Appointment, and
so handoff, disappears.

### 5. How Bryan reaches "the operator"

- **To talk:** open any Claude Code session in `~/code/ergane`, on the desktop
  or over Remote Control. It is an operator turn with a human in it.
- **To grant:** answer an ask there. The session records a grant row, plus a
  queue row if the grant is conditional.
- **To be told:** the brief lists open asks first, oldest first, with "N asks"
  so a truncation is visible. Escalations and questions already reach Telegram.
  Whether the operator's own asks should too is Decision 3.

## Failure modes

| Failure | What prevents or catches it |
| --- | --- |
| The daemon stops waking | The timer re-fires the oneshot every 2 minutes. `RuntimeMaxSec` and `flock -n` stop a hung run from silencing the rest. The brief prints the last wake and flags a gap over 10 minutes. |
| An escalation expires | Expiry marks the row EXPIRED. The epic then kills the node, or pauses the epic for an authentication escalation, and a late press loses. Every escalation is a deadline event, its lane never waits, and RETRY and node-only KILL are on its allowlist. |
| A double answer | The store's guarded UPDATE. |
| A double dispatch | Temporal's workflow id first; then the queue row's claim; then the script's preflight. |
| A turn dies holding a claim | The daemon's clock kills it and releases the claim. A lease past `lease_until` is reclaimable. |
| A turn tries something outside the bounds | `dontAsk` + allowlist + deny rules; no MCP servers; no edit tools. |
| A runaway | Turn caps, and a ceiling on usage per subscription window (below). Past a cap, ordinary events wait and the brief says so; deadline turns still run. |
| The brief or the ask list silently truncates | Asks become rows; the brief prints "N asks, M shown", and the daemon flags a brief within 5% of `MAX_CHARS`. |
| Stale bounds or stale code | Bounds are read at the landing tip via `gh api`; code comes from the deployed tree. Neither depends on the local origin ref. |
| plate-solver's floor | Each event is resolved to its epic's `target_repo`; non-Ergane events are skipped. |

## Models

The daemon uses no model. A turn is a judgment call on short, bounded state.
The default is **Opus 5.5 at xhigh**, which has done this seat's work all along,
passed explicitly as `claude-opus-5-5`. The user default `opus[1m]` buys nothing
on a turn of about 40k tokens.

**Fable** pays off on deep work: refinement, spec review and design, which is
where CLAUDE.md says the leverage is. This review itself is an example. Two
reasons to keep it off wake turns: the API model reference prices Fable at a
multiple of Opus 5.5 per token, and turns on the subscription draw from a
shared usage window. The model is a per-event-class setting in
`turn-settings.json`; measure before moving any class to Fable.

## Budget

Turns run on the Claude subscription, so the budget is a share of the usage
window, not dollars. Estimated footprint:
- **A cold turn:** roughly 30–40k tokens before the first tool call (system
  prompt and tools, CLAUDE.md, the memory index, the brief and `turn.md`).
- **A typical turn:** 8–15 tool calls, about 0.5–0.8M tokens processed, mostly
  cache reads.
- **60 turns a day:** roughly 30–50M tokens processed, about 2M of them fresh
  input. That is about one to three builder stories' worth.
- **Idle wakes:** cost nothing.

The daemon reads each turn's token count from `--output-format json`. Past a
per-window ceiling that Bryan sets, it stops starting ordinary turns. Deadline
turns are exempt.

## Testing

- **Unit tests** (`tests/test_operator_wake.py`), with recorded digests and fake
  sources (no Temporal server):
  - event classification;
  - target resolution;
  - condition and `requires` evaluation;
  - claim atomicity with two concurrent claimers;
  - lease expiry;
  - lane and cap enforcement.
- **An allowlist test.** A `claude -p` turn under the real `turn-settings.json`
  tries a forbidden command, an MCP tool and an edit, and each is denied rather
  than prompted.
- **A shadow night.** `--dry-run` logs what the daemon would wake and run while
  the seat still acts. The next morning, its log is compared with the away-log.
- **Then enable in steps:** queued rows through turns; then deadline turns; then
  every needs-judgment event; then retire the seat.

## Phases

| Phase | Delivers |
| --- | --- |
| 0 | `wake.py`, the digest, `operator.db`, target resolution, `--dry-run`, tests; the brief shows the last wake. Code runs from the deployed tree; the hook is repointed at the landed brief. |
| 1 | Asks, grants and queue rows replace the packet; `record.py` and `claim.py`; leases. The brief reads rows. |
| 2 | Before any turn acts: the `seat()` gate is removed; `turn-settings.json` (`dontAsk`, allowlist, deny rules, no MCP); the wrappers; the allowlist test; the `away-mode` skill is retired or rewritten (it says to land and dispatch unattended, which contradicts the bounds). Then turns: the deadline lane first, then ordinary turns, caps and the usage ceiling. |
| 3 | Retire the seat: removals only. |
| later | Trim the dispatch scripts so dispatch rows can run `mode: direct`. Move the wake source into a Temporal Schedule inside the factory (the 162 chain). |

Phases 0 and 1 close gap 1 and most of gaps 2, 4 and 5. Gap 3 closes in phase
2, before any turn acts, not after.

## Against the in-factory path

The long-term design (Duet's research, 11-29) puts a durable supervisor inside
the factory through specs 162 → 203/204 → 124 → 206 → 192. That is 19 stories
across six September drafts nobody has refined since. It is the right end state,
and a Temporal Schedule is its natural wake source, but it is weeks away. This
design is days away and lives in `operator/` as #941 did. Its shapes (rows,
claims, queued grants, event classes, lanes) are what the in-factory supervisor
would take over.

## Decisions for Bryan

1. **Where it lives.** `operator/` via an operator PR, as #941 did
   (recommended), or a factory spec. The scope includes replacing the packet
   with rows.
2. **The headless tool surface is a requirement, not a choice:** `dontAsk` plus
   an allowlist of wrapper scripts. `auto` is ruled out, because it is already
   this user's default and is what each turn must override.
3. **Telling Bryan.** Escalations and questions already reach Telegram. Should
   the operator's own asks and the daemon's alerts ride that channel too? That
   means either the factory's bot used from outside the factory (a bounds change
   and a token exposure) or a small factory change (a spec). Or they stay in the
   brief only.
4. **Bounds changes.**
   - Move "run a granted queued row whose condition is met, once" from
     `candidates` to `allowed_unattended`. Until the dispatch scripts are
     trimmed, a turn runs every dispatch row, including the fetch, overlay
     install and token probe that row's script performs.
   - A daemon `git fetch` is no longer needed.
5. **Models.** Opus 5.5 xhigh for turns (recommended); Fable for refinement and
   design, after measuring.
6. **Scope.** Ergane only (recommended).
7. **Caps.** 6 ordinary turns an hour, 60 a day, 30 minutes a turn, 10 minutes
   a deadline turn, or other numbers.
8. **The usage ceiling, and which account.** Do operator turns use the same
   Claude account as the subscription-routed builders (`sonnet-implementer`,
   `haiku-implementer`)? If so, the ceiling is shared with them. What
   per-window ceiling should the daemon stop at?

## Review record

The Fable review raised 11 findings. The seat verified these against the host
before folding them in:
- `~/.claude/settings.json` sets `defaultMode: auto`.
- `claude --help` (2.1.330) lists `dontAsk`, `--permission-prompts none`,
  `--setting-sources` and `--strict-mcp-config`.
- `session-brief.py` `seat()` tells non-owners to stay read-only; it sets
  `MAX_CHARS = 9000` and slices asks `[:12]`. The packet holds 19 asks.
- `ESCALATION_TIMEOUT_S = 3600` and `QUESTION_TIMEOUT_S = 28800`.
- `build start` refuses an already-running epic.
- `ergane-bridge.service` and `ergane-probe.timer` are active.
- The operator checkout has no `operator/` directory.
- `.claude/settings.local.json` allows only `Read(//home/tharpeboxadmin/ergane-ops/**)`.

One review point was kept with a change. The reviewer could not find the Fable
price multiple locally. It comes from the Claude API skill's model table, which
lists Fable 5.1 and Opus 5.5. The doc now states only the direction, and says
why API prices are not the binding constraint on the subscription.
