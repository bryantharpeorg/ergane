# Plan: The floor is watched with no session open

## Reviewed source

Reviewed at `d780d5c29e57860c76e07305cf960710dfb5c09b` on `ergane-buildout`
(271 landed and marked landed). This spec's own pull request adds
`operator/STATELESS-DESIGN.md` and D-094. Recheck every anchor by symbol at your
assignment base. The line numbers are hints.

- `OPS` (`operator/session-brief.py:34`): the ops directory, `$ERGANE_OPS_DIR` or `~/ergane-ops`, which the wake shares
- `MAX_CHARS` (`operator/session-brief.py:43`): today 9000; US3 raises it
- `operator/session-brief.py:46` — `run` (how the brief runs a read in the checkout, evaluating `scripts/ergane-env.sh` silently)
- `operator/session-brief.py:61` — `section` (a failed source is reported, never guessed)
- `operator/session-brief.py:69` — `central` (Central time, which the wake section reuses)
- `operator/session-brief.py:73` — `seat` (unchanged here; phase 2 removes the gate)
- `operator/session-brief.py:105` — `floor` (the reads the wake mirrors: the running list, the landing tip through `gh api`)
- `operator/session-brief.py:225` — `main` (its section list at `operator/session-brief.py:248`; the wake section goes after `Floor`)
- `operator/README.md:57` — the limits, whose first line, `operator/README.md:59`, US3 replaces
- `tests/test_operator_bounds.py:23` — `_brief` and `tests/test_operator_bounds.py:56` — `test_the_landed_copy_honours_the_named_checkout` (the landed copy runs with `-c` and no `__file__`)
- `factory/workgraph/workflow.py:1212` — `epic_status` (the query the wake reads)
- `factory/workgraph/workflow.py:884` — `EpicStatus` (its `target_repo` at `factory/workgraph/workflow.py:927`, `""` for an older worker's answer)
- `factory/workgraph/workflow.py:787` — `NodeStatus` (`state`, `attempt`, `landing_state`, `pr_number`)
- `factory/workgraph/models.py:104` — `NodeState` and `factory/workgraph/models.py:161` — `EpicState` (the string values the wake compares)
- `factory/verify/store.py:271` — the `escalations` table and `factory/verify/store.py:313` — the `questions` table (`expires_at`, `resolution IS NULL` while pending)
- `ESCALATION_STATUS_QUERY` (`factory/escalation/workflow.py:99`) and `factory/escalation/workflow.py:203` — `OpenEscalation` (its docstring: a query answers for a completed workflow too)
- `factory/supervision/watch.py:76` — `ObservationSource` and `WATCH_SCHEMA_VERSION` (`factory/supervision/watch.py:18`): 202's quiet-watch core, which this spec does not reuse (trap 13)
- `factory/cli/nouns/build.py:1193` — `_worker_advertisement` (the skew guard; why the launcher asks Temporal which version is current)
- `tests/test_ergane_install_closing_step.py:326` — `_ergane_residue` (trap 12)
- `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`): moved to 250 by this spec's pull request, not by any story

## Measured facts

Measured on tharpebox on 2026-12-06, and used below:

- `temporal workflow list --namespace factory --query "ExecutionStatus='Running'" -o json`
  prints a JSON array. Each item has `execution.workflowId`, `execution.runId`,
  `type.name`, `startTime` and `status`.
- `temporal workflow query --namespace factory -w <id> --type epic_status -o json`
  prints `{"queryResult": [<EpicStatus as JSON>]}`, for a running epic and for a
  completed one. `epic-277-…`'s completed run answered `epic_state: COMPLETED`
  with `us1: KILLED`.
- `temporal workflow describe --namespace factory -w <id> -o json` prints
  `{"workflowExecutionInfo": {"status": "WORKFLOW_EXECUTION_STATUS_COMPLETED", …}}`.
  Both `query` and `describe` take `--run-id`.
- `temporal worker deployment describe --namespace factory --name ergane-worker`
  prints a line `CurrentVersionBuildID  be2bdf68`. The dispatch scripts read it
  with `awk '$1=="CurrentVersionBuildID"{print $2}'`.
- In `~/.local/state/ergane/runtime/verification.db`, question `665100ce1f3e`
  has `workflow_id 665100ce1f3e` and `epic_id 275-an-antigravity-builder-runs-one-story-at-a-time`.
  Escalation `d6e134bc0df6` likewise has workflow id `d6e134bc0df6`. The epic's
  workflow id is `epic-` plus `epic_id`.
- The Ergane target clone's origin and the operator checkout's origin are both
  `https://github.com/bryantharpeorg/ergane.git`.
- `/usr/bin/python3` is 3.14.4. Worker versions are frozen at
  `~/.local/state/ergane/supervision/deployments/<build id>/tree`.

## US1 design

**A new script, `operator/wake.py`.** It lives beside `session-brief.py`, and in
the same style: one file, standard library only, runnable as `python3 -I`. Its
module docstring says what it is: a model-free wake that records Ergane's floor
in dry-run. It says that it reads only, acts on nothing, and is run by the
launcher from the current worker's deployed tree.

**Constants.**
- `OPS`, the same expression as the brief's.
- `DEFAULT_DB = OPS / "operator" / "operator.db"`.
- `TEMPORAL = Path.home() / ".temporalio" / "bin" / "temporal"`.
- `NAMESPACE = "factory"`, `LANDING_BRANCH = "ergane-buildout"`, `READ_TIMEOUT_S = 15`. These are hardcoded, as the brief's are (`LANDING_BRANCH` (`operator/session-brief.py:39`)): operator tooling for this one repository, not factory code that reads `ergane.yaml`'s `landing_branch`.
- `SCHEMA_VERSION = 1`, and `SCHEMA`, the DDL below.

```sql
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS wakes (
    wake_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    taken_at      TEXT NOT NULL,           -- UTC, ISO 8601, ends in Z
    outcome       TEXT NOT NULL,           -- 'ok' or 'unavailable: <source>: <message>'
    digest        TEXT,                    -- SHA-256 hex of the canonical snapshot; NULL unless ok
    snapshot      TEXT,                    -- canonical JSON; only when digest differs from the last ok wake's
    noise         INTEGER NOT NULL DEFAULT 0,
    skipped_other INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    event_id  TEXT PRIMARY KEY,            -- SHA-256 hex of kind + "\n" + subject
    wake_id   INTEGER NOT NULL REFERENCES wakes (wake_id),
    class     TEXT NOT NULL CHECK (class IN ('milestone', 'needs_judgment', 'deadline')),
    kind      TEXT NOT NULL,
    subject   TEXT NOT NULL,
    target    TEXT NOT NULL CHECK (target IN ('ergane', 'unknown')),
    detail    TEXT NOT NULL,               -- JSON object
    would     TEXT NOT NULL
);
```

`open_db(path)` creates the parent directory and runs `SCHEMA` inside one
transaction. It inserts the `schema_version` row once, and refuses a database
whose version is not `SCHEMA_VERSION`. US1 creates `events`, which US2 fills
and US3 reads, so that US2 and US3 can be built in parallel.

**Sources.** `CliSources(checkout, runner=None, store_path=None)` is the only
place that touches the outside. Every method raises
`SourceUnavailable(source, message)` on any failure:
- `running()`: the running list.
- `epic_status(workflow_id, run_id=None)`: the query's `queryResult[0]`.
- `describe(workflow_id, run_id=None)`: `workflowExecutionInfo`.
- `store_pending()`: unresolved escalation rows and unresolved question rows,
  each as `{id, epic_id, node_id, expires_at}`, read with
  `sqlite3.connect(f"file:{path}?mode=ro", uri=True)`.
- `landing_tip()`: `gh api repos/{owner}/{repo}/branches/ergane-buildout --jq .commit.sha`, run in the checkout.
- `remote_url(path)`: `git -C <path> remote get-url origin`, which US2 uses to resolve targets. US1 adds it so that US2 adds no new command.

The store path is `$ERGANE_VERIFICATION_DB_PATH`, or
`~/.local/state/ergane/runtime/verification.db` when that is unset.

The runner is `runner(argv, *, env_script) -> str`. The default runs `argv` in
the checkout, through `bash -c 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"'`
when `env_script` is true (as `run` in the brief does), with
`stdin=subprocess.DEVNULL` and `READ_TIMEOUT_S`. Every `temporal` call passes
`--namespace factory` and `-o json`. US1-S7's allowlist is checked against the argv the runner receives.

**How the tests fake the outside.** US1's tests drive `CliSources` itself, not a duck-typed stand-in. They pass a recording runner that answers from a table keyed by the command, and returns `""` for any command it does not know. They also pass a `store_path` to a small SQLite file built with the store's `escalations` and `questions` columns. US2 then adds calls through the same runner. An empty answer from `remote_url` resolves to `unknown`, so US1's tests keep passing unedited. Assert on `events` only as a before-and-after count around the wake under test, never that the table is empty: US2 fills it on the first `ok` wake, for example with US1-S1's pending escalation. A failing source in the runner's table raises, and `CliSources` turns that into `SourceUnavailable`. Build that store file and any fake checkout in a sibling of the database's directory, and keep SQLite's default rollback journal (no WAL), so US1-S7's "nothing else in the database's directory" holds.

**The snapshot.** `take_snapshot(sources) -> dict` builds a mapping from the
running list:

```json
{"landing_tip": "<sha>",
 "epics": {"<workflow id>": {"run_id": "…", "epic_state": "RUNNING", "target_repo": "…",
           "worker_revision": "…",
           "nodes": {"us1": {"state": "RUNNING", "attempt": 1, "landing_state": null, "pr_number": null}}}},
 "escalations": {"<id>": {"epic": "epic-<epic_id>", "node": "us1", "expires_at": "…"}},
 "questions":   {"<id>": {"epic": "epic-<epic_id>", "node": "us4", "expires_at": "…"}}}
```

- **Epics.** Each `EpicWorkflow` in the list is queried, including other
  repositories' epics, which US2 skips.
- **Escalations and questions.** Each `EscalationWorkflow` and
  `QuestionWorkflow` in the list is joined to its store row by id. A workflow
  with no row is recorded with `epic`, `node` and `expires_at` null. A row with
  no running workflow is not pending, and is left out.
- **Canonical text.** `canonical(snapshot)` is
  `json.dumps(snapshot, sort_keys=True, separators=(",", ":"))`, and the digest
  is its SHA-256. `taken_at` is not in the snapshot, so an unchanged floor has
  an unchanged digest.

**The wake.** `wake(sources, db_path, now) -> int` opens the database, takes the
snapshot and writes the row in one `BEGIN IMMEDIATE` transaction, then returns
its `wake_id`:
- If the snapshot raises `SourceUnavailable`, the row's outcome is
  `unavailable: <source>: <message>` (the message cut to 200 characters), with
  digest and snapshot NULL.
- Otherwise the outcome is `ok`, and the snapshot text is stored only if its
  digest differs from the last `ok` wake's digest.
- US1 writes no events.

**The command line.** `main(argv)` accepts `--dry-run`, `--checkout` and `--db`:
- **`--dry-run`.** Without it, `main` prints `wake: only --dry-run exists until the operator can act (phase 2)`
  to stderr and returns 2, before opening anything.
- **`--checkout`.** It works as `checkout_from` does in the brief: a named path,
  or this file's repository when there is a `__file__`.
- **`--db`.** It defaults to `DEFAULT_DB`.
- **Exit status.** `main` returns 0 when a row was written, `ok` or
  `unavailable`, and 3 when the database cannot be written.

## US2 design

**`classify(base, current, ended, targets, now) -> Classified`** is pure. It
returns the events plus two counts, `noise` and `skipped_other`. Its inputs:
- `base`: the last `ok` wake's stored snapshot, or `None` on the first.
- `current`: the new snapshot.
- `ended`: one entry for each `(workflow id, run id)` that is in `base` but not
  in `current`. Each entry is `{"execution_status", "final"}`. `final` is the
  final `epic_status`, or `None` when it could not be read.
- `targets`: each epic's resolved target (`ergane`, `other` or `unknown`).

| Change | Class | Kind | Subject |
| --- | --- | --- | --- |
| escalation pending, absent from `base` | deadline | `escalation_pending` | escalation id |
| question pending, absent from `base` | needs_judgment | `question_new` | question id |
| question pending, `0 < expires_at - now <= 3600 s` | deadline | `question_near_expiry` | question id |
| node state becomes `MERGED` | milestone | `node_merged` | `<epic>/<run>/<node>` |
| node state becomes `KILLED` / `FAILED` | needs_judgment | `node_killed` / `node_failed` | `<epic>/<run>/<node>` |
| any other node change | noise | — | — |
| epic run absent from `base` | milestone | `epic_started` | `<epic>/<run>` |
| ended, `final` unreadable (checked first) | needs_judgment | `epic_ended_unreadable` | `<epic>/<run>` |
| ended, final `epic_state` `KILLED` (any execution status) | needs_judgment | `epic_killed` | `<epic>/<run>` |
| ended, execution `COMPLETED`, final `COMPLETED` | milestone | `epic_completed` | `<epic>/<run>` |
| ended, anything else | needs_judgment | `epic_ended_<status>` | `<epic>/<run>` |
| epic state becomes `PAUSED`, none of its questions pending | needs_judgment | `epic_paused` | `<epic>/<run>/<taken_at>` |
| epic state becomes `PAUSED`, one of its questions pending | noise | — | — |
| landing tip differs | milestone | `landing_tip_moved` | `<old>..<new>` |

**How the rules apply.**
- **Order.** For an ended epic, the four `ended` rows are tried top to bottom, and the first that matches decides.
- **A repeated pause.** `epic_paused`'s subject carries the wake's `taken_at`, so a second pause of the same run is a new event, not a duplicate. Every other subject is unique by construction: terminal node states, run ids, escalation and question ids, and `<old>..<new>`.
- **Execution status.** It is `WORKFLOW_EXECUTION_STATUS_` stripped and
  lower-cased, so `epic_ended_terminated` or `epic_ended_timed_out`.
- **Final nodes.** An ended epic's nodes are compared with `base` from `final`,
  so a node that died in the last two minutes still gives `node_killed`.
- **The first ok wake.** With `base` `None`, only the escalation and question
  rows apply.
- **`question_near_expiry`** is checked on every `ok` wake, changed or not,
  because it depends on `now`.
- **`would`.** It comes from the class: `"start a deadline turn"`,
  `"start an ordinary turn"` or `"re-evaluate queued actions"`.
- **`detail`.** It is a small JSON object: the epic, node, `from` and `to`
  states, and `expires_at` where they apply.

**Targets.** US2 resolves targets with US1's `CliSources.remote_url`. An empty or
failed answer is `unknown`, never a failed wake. `normalize_remote(url)`:
- strips whitespace, a trailing `/` and a trailing `.git`;
- rewrites `git@host:owner/repo` and `ssh://git@host/owner/repo` to `host/owner/repo`;
- removes `https://`;
- lower-cases the result.

An epic is `ergane` when its normalized `target_repo` origin equals the operator
checkout's, `other` when both resolve and differ, and `unknown` when
`target_repo` is empty or its origin cannot be read. Escalations and questions
take the target of `epic` in the snapshot. When that epic is not in the
snapshot, or is null, the target is `unknown`. Results are cached for one wake.

**What `other` skips.** Every change that would have been an event or noise on
an `other` epic adds one to `skipped_other` and is not recorded.

**Wiring.** US2 extends `wake`, which keeps its signature:
1. For each base epic run missing from `current`, call `describe` and then
   `epic_status`, with its run id. A failure here does not make the wake
   unavailable. It makes `final` `None`, so the epic gets
   `epic_ended_unreadable`.
2. Resolve targets.
3. Classify against the last stored `ok` snapshot.
4. Insert every event with `INSERT OR IGNORE`, and the two counts on the wake
   row, all in the wake's one transaction.

An `unavailable` wake still classifies nothing (FR-003).

## US3 design

**The brief's section.** `wake_daemon(db_path=None, now=None) -> str` goes in
`operator/session-brief.py`. `WAKE_DB = OPS / "operator" / "operator.db"`, and
`main` adds `section("Wake daemon (dry-run)", wake_daemon)` straight after
`Floor`. The function:
- **No file.** Returns
  `Not installed: no <path>. Nothing watches the floor while no operator session is open.`
- **Reading.** Otherwise opens the file with `mode=ro`, never creating or
  changing it.
- **The last wake.** Reads the last `wakes` row. If it is more than 10 minutes
  old, the first line is `STALE: no wake for <N> min; the timer may be stopped.`
  Then comes `Last wake <central(...)> (<N> min ago): <outcome>.`
- **Counts.** A `Last 24 h:` line gives the count of each class whose wake's
  `taken_at` is within 24 hours of `now`.
- **Latest events.** Up to five of the latest `deadline` and `needs_judgment`
  events follow, as `- <class> <kind> <subject[:48]>: would <would>`.
- **Length.** Lines are dropped from the end until the body is at most 700
  characters.

`MAX_CHARS` becomes `12000`. The function uses `sqlite3` from the standard
library, and never `__file__`.

**The units, in `operator/systemd/`.** The service is `ergane-operator-wake.service`:

```ini
[Unit]
Description=ergane operator wake (dry-run): record the floor; acts on nothing

[Service]
Type=oneshot
RuntimeMaxSec=90
ExecStart=/usr/bin/flock -n %t/ergane-operator-wake.lock %h/.local/libexec/ergane-operator-wake
```

The timer is `ergane-operator-wake.timer`:

```ini
[Unit]
Description=ergane operator wake, every two minutes

[Timer]
OnBootSec=90s
OnUnitActiveSec=2min
AccuracySec=15s
Unit=ergane-operator-wake.service

[Install]
WantedBy=timers.target
```

**The launcher, `operator/wake-current.sh`**, is POSIX `sh` and runs with
`set -eu`. The operator installs it as `~/.local/libexec/ergane-operator-wake`.
- **Paths.** It reads them from `ERGANE_OPERATOR_CHECKOUT` (default
  `$HOME/code/ergane`), `ERGANE_DEPLOYMENTS_DIR` (default
  `$HOME/.local/state/ergane/supervision/deployments`) and `ERGANE_TEMPORAL_BIN`
  (default `$HOME/.temporalio/bin/temporal`).
- **The current version.** It changes to the checkout and evals
  `scripts/ergane-env.sh` silently. It reads `CurrentVersionBuildID` from
  `worker deployment describe`.
- **Missing pieces.** With no version, or no `operator/wake.py` in that
  version's tree, it prints what is missing to stderr and exits with status 4.
- **Running the wake.** Otherwise it runs
  `exec python3 -I "$tree/operator/wake.py" --dry-run --checkout "$checkout"`.

**The README.** Its first limit becomes: the wake records the floor every two
minutes, in dry-run, and acts on nothing until phase 2. A new section,
`## The wake (dry-run)`, says:
- what the wake reads and records, and where;
- that it acts on nothing;
- the install steps, as operator steps, each copying the landed file:
  - `git show origin/ergane-buildout:operator/wake-current.sh` to the libexec path, with mode 0755;
  - the two unit files to `~/.config/systemd/user/`;
  - `systemctl --user daemon-reload`;
  - `systemctl --user enable --now ergane-operator-wake.timer`.

## Named traps

1. **Standard library only, by choice.** The deployed tree has its own
   virtualenv, and `ergane-run.sh` (generated by `ergane worker install`)
   already runs a frozen tree with it, for `ergane-probe.timer`. The wake still
   runs under the system `python3 -I` (3.14.4 on tharpebox), for three reasons:
   - It needs no `temporalio` client, so its tests need fakes, not a Temporal
     test server.
   - It matches the brief, which the hook already runs that way.
   - The launcher stays a build-id lookup and one `exec`.

   Import no `yaml`, no `temporalio` and nothing under `factory/`. US1-S8
   proves it. The units follow the probe's pattern (`PROBE_TIMER`
   (`factory/supervision/units.py:89`)): a oneshot service and a two-minute
   timer.
2. **A failed read is not an empty floor.** If an unavailable wake were
   compared, every epic would "end" at once. Record it as `unavailable` and
   compare the next good wake with the last good snapshot (FR-003).
3. **Reads only.** No `temporal workflow signal`, `terminate` or `reset`, no
   `git fetch`, no `gh` with a method flag, and no `ergane` in any form. The
   wake is standard library only (trap 1), and a test sandbox has no factory
   CLI and no live sources (trap 9), so the wake must not need `ergane`.
   US1-S7 checks the argv.
4. **Store ids.** An escalation's and a question's id is its workflow id. The
   store's `epic_id` has no `epic-` prefix. Both were measured; see the facts
   above.
5. **Queries outlive their workflows.** `epic_status` answers for a completed
   epic. Pass `--run-id`, because a re-dispatch reuses the workflow id. That is
   why a subject carries the run id. `target_repo` is `""` from an older
   worker, which is `unknown`, not `other`.
6. **Never filter by id or spec number.** Ergane's and plate-solver's spec
   numbers collide. Only `target_repo`'s origin decides.
7. **The brief runs as the landed copy.** The hook runs it with `-c` and no
   `__file__` (README "Hooking it up"). The wake section takes its path from
   `OPS`. `tests/test_operator_bounds.py` runs it that way and must pass
   unedited.
8. **The brief's size.** It was about 8.8k of 9k characters on 2026-12-06.
   `MAX_CHARS` goes to 12000, and the section body is at most 700 characters.
9. **No real sources in tests.** A builder's sandbox has no Temporal server and
   no `gh` login. Every test uses fakes: a recording runner, a temporary store
   built with the store's own DDL columns, and fake `temporal` and `python`
   targets for the launcher. Never call the real `temporal` or `gh`.
10. **The judge sees only the diff.** Paste the failing control and the passing
    runs into `specs/280-the-floor-is-watched-with-no-session-open/artifacts/usN-evidence.md`.
11. **The hosted timing coverage floor.** This spec adds three test modules.
    Until 277 US1 lands, `tests/test_251_balanced_shards.py` fails when hosted
    timings cover fewer than 95% of modules. The Operator checks the margin
    before dispatch, and refreshes the hints if it is thin. If test_251 fails
    on coverage at your handoff, do not edit it or the hints file. Ask.
12. **Temporary directory names.** `_ergane_residue` flags any directory under
    the temp root whose name contains `ergane` and holds `specs/`. A fake
    checkout needs only `scripts/ergane-env.sh`. Never create a `specs/`
    directory in a test.
13. **202's quiet-watch core is not the wake.** `factory/supervision/watch.py`
    observes one node through a Temporal client inside the worker, and imports
    `factory.attestation`. The wake is floor-wide, outside the worker and
    standard-library only. That core belongs to the in-factory supervisor of
    the 162 chain. Do not import it.
14. **Queries cost Temporal actions.** A wake queries each running epic once,
    about 720 queries a day per epic. Do not query anything else on an
    unchanged floor.

## Refinement Record

```yaml
version: 1
reviewed_revision: d780d5c29e57860c76e07305cf960710dfb5c09b
stories:
  US1:
    tests:
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: new
      disposition: add
      assertion: A wake over fake sources writes one ok wakes row with a digest and the canonical snapshot of epics, nodes, escalations joined to store rows, and the landing tip; an unchanged floor writes the same digest with a NULL snapshot; a failed source writes an unavailable row that is never a comparison base; a workflow with no store row is kept with null epic and node, and a store row with no workflow is not pending; the schema is created once; without --dry-run main exits 2 and writes nothing; every runner argv is a listed read, including git remote get-url origin, and the database's directory holds only the database; the module imports in python3 -I using only standard-library modules.
      decision: spec.md FR-001 to FR-005; docs/decisions.md D-094
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The bounds parse with every section, and the brief injects nothing outside the operator checkout, including as the landed copy.
      decision: spec.md FR-004
    preserved_behavior:
    - operator/session-brief.py, operator/bounds.yaml, the packet and the away-log are untouched.
    - Nothing under factory/ changes, and no command the wake runs writes to Temporal, GitHub or git.
    checks:
      development:
      - uv run pytest -q tests/test_280_us1_a_wake_records_the_floor.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the wake runs only once a worker carrying the landing is deployed and the launcher and units are installed, each on Bryan''s word.'
    writes:
    - operator/wake.py
    - tests/test_280_us1_a_wake_records_the_floor.py
    - specs/280-the-floor-is-watched-with-no-session-open/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_280_us2_a_change_becomes_an_event.py
      status: new
      disposition: add
      assertion: classify gives escalation_pending once, question_new and one question_near_expiry, node_merged, node_killed and node_failed, epic_started, epic_completed, epic_killed, epic_ended_<status>, epic_ended_unreadable, epic_paused only with no pending question, and landing_tip_moved, with the class's would text; other changes count as noise; another repository's changes count in skipped_other and record nothing, while an unresolvable target records with target unknown; escalations and questions take their epic's target; event_id is the SHA-256 of kind and subject and a repeat inserts once; the first ok wake records only escalations and questions; wake describes and queries an ended run by run id and records only reads, including git remote get-url origin.
      decision: spec.md FR-006 to FR-008; docs/decisions.md D-094
    preserved_behavior:
    - An unavailable wake classifies nothing and writes no event.
    - The wakes row, schema and command line of US1 are unchanged, and US1's test module, tests/test_280_us1_a_wake_records_the_floor.py, passes unedited once US1 has landed.
    checks:
      development:
      - uv run pytest -q tests/test_280_us2_a_change_becomes_an_event.py tests/test_280_us1_a_wake_records_the_floor.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; one dry-run night of events is compared with the away-log before phase 2 lets any class act.'
    writes:
    - operator/wake.py
    - tests/test_280_us2_a_change_becomes_an_event.py
    - specs/280-the-floor-is-watched-with-no-session-open/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: new
      disposition: add
      assertion: The brief's wake section follows Floor and shows the last wake in Central with its age, 24-hour counts by class and up to five latest deadline and needs_judgment events within 700 characters; a wake over 10 minutes old starts STALE and an unavailable outcome is named; a missing database says not installed and creates nothing; the database is opened read-only; MAX_CHARS is 12000; the service is a flock'd oneshot with RuntimeMaxSec=90 and no Install section and the timer fires every two minutes; the launcher runs the current version's deployed wake.py with -I, --dry-run and --checkout, and exits 4 naming a missing version or file; the README drops the old limit and documents the wake and its install steps.
      decision: spec.md FR-009 to FR-011; docs/decisions.md D-094
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The bounds parse with every section, and the brief, including its landed copy run with -c, injects nothing outside the operator checkout.
      decision: spec.md FR-009
    preserved_behavior:
    - Every existing brief section, its order before and after the new one, and its read-only sources are unchanged.
    - The seat check is unchanged; phase 2 removes it.
    checks:
      development:
      - uv run pytest -q tests/test_280_us3_the_brief_shows_the_wake.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; installing the launcher and units and repointing the session hook at the landed brief are separate asks to Bryan after the landing.'
    writes:
    - operator/session-brief.py
    - operator/README.md
    - operator/systemd/ergane-operator-wake.service
    - operator/systemd/ergane-operator-wake.timer
    - operator/wake-current.sh
    - tests/test_280_us3_the_brief_shows_the_wake.py
    - specs/280-the-floor-is-watched-with-no-session-open/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
