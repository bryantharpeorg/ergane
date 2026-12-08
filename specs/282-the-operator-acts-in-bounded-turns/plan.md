# Plan: The operator acts in short, bounded turns

## Reviewed source

Drafted at `6c99d30791302856827466a6152d911ecf828f07` on `ergane-buildout`, and
re-anchored on 2026-12-08 at `6cce3b5564bc06a8f107f1af41e77b8d27bdcf82`, once
spec 280 and all three of spec 281's stories (#980, #981, #982) had landed. The
session-brief anchors moved when 281 landed. The `rows.py` facts below were
checked against the landed code. Recheck every anchor by symbol at your
assignment base. The line numbers are hints.

- `operator/wake.py:513` — `wake` (unchanged by this spec: trap 1)
- `operator/wake.py:569` — `main` (US3 adds `--act`)
- `operator/wake.py:136` — `run_read` (the fixed `bash -c` wrapper `act.py` and `turns.py` copy: the argv goes in as positional arguments, after `scripts/ergane-env.sh` is evaluated)
- `operator/wake.py:154` — `CliSources` (`store_pending` opens the store read-only, the way `act.py` reads it)
- `operator/wake.py:305` — `normalize_remote` (what `act.py` uses to compare an epic's origin with the checkout's)
- `OPS` (`operator/wake.py:39`) and `DEFAULT_DB` (`operator/wake.py:40`): `$ERGANE_OPS_DIR` or `~/ergane-ops`, and `operator.db` under it
- `STORE` (`operator/wake.py:48`): the runtime verification store's path. `STORE` itself never reads the environment: `CliSources` (`operator/wake.py:154`) uses `ERGANE_VERIFICATION_DB_PATH` instead when it is set
- `TEMPORAL` (`operator/wake.py:41`): `~/.temporalio/bin/temporal`
- `WOULD` (`operator/wake.py:84`): what each event class would do
- `operator/session-brief.py:81` — `seat` (US2 replaces it)
- `operator/session-brief.py:411` — `main` (its `section("Seat", …)` is the one US2 replaces in place)
- `operator/session-brief.py:99` — `bounds` (it reads the landed bounds through the local origin ref; `act.py` reads them through `gh api` instead: trap 6)
- `factory/cli/nouns/build.py:2719` — `_resolve` (refuses another epic's escalation, a resolved one and an expired one)
- `factory/cli/nouns/build.py:2279` — `_answer`
- `operator/rows.py:197` — `parser` (every verb is a subparser, and each subparser adds its own `--db` and `--away-log`)
- `operator/rows.py:542` — `main` (it parses, then opens the database; a parse error's `SystemExit` code is returned, not raised)
- `operator/rows.py:317` — `record_claim`
- `operator/rows.py:370` — `write_row` (`finish` is its second branch; US4's `expire` is a new branch beside it)
- `ERGANE_VERIFICATION_DB_PATH_ENV` (`factory/env.py:18`): the one store variable `build resolve` and `build answer` need
- `tests/test_operator_bounds.py:33` — `test_the_bounds_parse_with_every_section`
- `tests/test_operator_bounds.py:56` — `test_the_landed_copy_honours_the_named_checkout`
- `tests/test_280_us1_a_wake_records_the_floor.py:299` — `test_without_dry_run_the_command_refuses_before_writing_anything` (its message assertion is replaced by US3)

**What spec 280 provides, by symbol, once landed:**
- `operator/wake.py`: `SCHEMA` with the `wakes` and `events` tables, `open_db`, `event_id`, `normalize_remote`, and the event kinds:
  - `escalation_pending`, `question_new` and `question_near_expiry`;
  - `node_merged`, `node_killed` and `node_failed`;
  - `epic_started`, `epic_completed`, `epic_killed`, `epic_ended_<status>`, `epic_ended_unreadable` and `epic_paused`;
  - `landing_tip_moved`.
- **Event subjects:**
  - An escalation's or question's event has the waiting workflow's id as its `subject`, and `epic`, `node` and `expires_at` in its `detail`.
  - A node's event has subject `<epic workflow id>/<run id>/<node>`.
  - An epic's end has subject `<epic workflow id>/<run id>`.
  - Node and epic events carry `epic` in their detail.
  - `landing_tip_moved` has subject `<old>..<new>`.
- **The wakes table.** A `wakes` row stores its `snapshot` only when the floor changed. The latest floor is the last `ok` row whose `snapshot` is not NULL.
- `operator/session-brief.py`: `WAKE_DB`, `wake_daemon` and the `Wake daemon (dry-run)` section; `MAX_CHARS = 12000`.
- `operator/wake-current.sh`, and the units in `operator/systemd/`: a oneshot service with `RuntimeMaxSec=90`.

**What spec 281 provides, by symbol, once landed:**
- `operator/rows.py`: `ROWS_SCHEMA` with the `asks`, `grants`, `queue`, `work` and `claims` tables; `main`, and the verbs `ask`, `answer`, `grant`, `close-grant`, `work`, `close-work`, `import-packet`, `queue`, `claim` and `finish`; `alive`; the exit statuses 0, 1, 2, 3 and 5; the away-log line `- <time> (<by>): rows <verb> <id>: <summary>`.
- **`--id`** must match `ID_PATTERN` (`operator/rows.py:28`): lowercase, at most 64 characters. A wake event's id is a 64-character sha256 hex digest, so it fits.
- **`claim`** takes `--id`, `--lease-min` (1 to 240, default 30) and `--pid`. It claims a pending queued row or a wake event. An existing claim with an outcome is refused for good. A lapsed one passes to the new claimer when its holder ran on this host and its pid is absent or no longer alive.
- **`finish`** takes `--id`, `--outcome done|failed` and `--note`, and only from the holder: `--by` must equal the claim's `claimed_by`. It stores the claim's `outcome` as `done` or `failed`, followed by `: <note>` when a note is given, so an outcome is read by its prefix, never by equality. For a queued row it also sets the row's `state` to the outcome.
- **The queue's columns.** A queued row's condition is stored in `when_json`, beside `requires`, `run`, `env`, `mode`, `expires_at`, `state`, `created_at` and `updated_at`.
- `operator/session-brief.py`: the `Open asks`, `Grants`, `Queued actions` and `Work in progress` sections.

## Measured facts

Measured on tharpebox on 2026-12-08:

- **The CLI's flags.** `claude --version` is `2.1.330 (Claude Code)`. `claude --help` lists:
  - `--permission-mode` with `dontAsk`;
  - `--permission-prompts none` ("anything that would prompt is denied automatically");
  - `--setting-sources`, `--settings <file-or-json>`, `--strict-mcp-config`,
    `--mcp-config`, `--append-system-prompt-file` and `--max-turns`;
  - `--effort` (`low`, `medium`, `high`, `xhigh`, `max`);
  - `--session-id <uuid>` and `--output-format json`.
- **A broken settings file is ignored, not reported.** Under `-p`, "Settings
  files that fail validation are silently ignored". A malformed template
  therefore fails closed under `dontAsk`: nothing is allowed.
- **Usage, without a model.** `claude -p "/usage" --setting-sources ""` exited 0
  and printed
  `Current week (all models): 11% used · resets Dec 13, 7:59pm (America/Chicago)`,
  then `Current week (Fable): 5% used …`. There was no five-hour line, and no
  model request was made.
- **The JSON result.** A one-line `claude -p … --output-format json` run printed
  one JSON object with these fields:
  - `type` `result`, `subtype` `success` and `is_error` false;
  - `session_id`, `num_turns` and `total_cost_usd`;
  - `permission_denials`, a list;
  - `usage`, with `input_tokens`, `output_tokens`, `cache_read_input_tokens`
    and `cache_creation_input_tokens`.
- **This host's settings.** `~/.claude/settings.json` sets `defaultMode: auto`.
  The checkout's `.claude/settings.local.json` holds the brief's
  `SessionStart` hook and one allow rule,
  `Read(//home/tharpeboxadmin/ergane-ops/**)`. In Claude Code's path rules, an
  absolute path takes two leading slashes. There is no `.claude/settings.json`
  in the checkout.
- **The bounds.** `operator/bounds.yaml`'s `allowed_unattended` actions are
  `observe`, `escalation_buttons`, `answer_spec_interpretation_questions` and
  `keep_records`.
- **The store's choices.** The verification store's `escalations.choices` is a
  JSON list. The three latest rows each offered
  `["KILL", "PAUSE_EPIC", "KILL_EPIC"]`, with no `RETRY`: their ladders had no
  budget left.
- **The CLI's arguments.** `ergane build resolve <epic_id> <escalation_id> <choice>`
  and `ergane build answer <epic_id> <question_id> <text>` take the spec
  directory's name as `epic_id`, the form the store's `epic_id` holds.
- **The worker version.** `temporal worker deployment describe --namespace factory --name ergane-worker`
  prints a text line `CurrentVersionBuildID  <8 characters>`, which every
  dispatch script reads with `awk '$1=="CurrentVersionBuildID"{print $2}'`.
  An epic's `epic_status` gives `worker_revision`, the same 8 characters.
- **The user manager's PATH** holds `~/.local/bin` (`claude`) and `/usr/bin`
  (`gh`, `python3` 3.14.4). systemd is 259.
- **The builders' credential.** `scripts/ergane-env.sh` exports
  `CLAUDE_CODE_OAUTH_TOKEN` for the subscription builders. A turn runs under
  the login's own credentials. Whether the two are one account was not
  measured.

## The spec's pull request

The pull request that lands this trio, not any story:
- appends `D-095` to `docs/decisions.md`;
- moves `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`) up by
  one: 252 once 281's pull request has moved it to 251.

D-095 records Bryan's answers of 2026-12-08:
- Turns run on the Claude subscription, never an API key.
- Ordinary turns stop at 50% of the week's usage, and deadline turns are exempt.
- The caps are 6 an hour, 60 a day, 30 minutes a turn and 10 minutes a deadline
  turn.
- The model is Opus 5.5 at xhigh.
- Running a granted queued row unattended needs a bound, which Bryan lands.
- Telegram for operator asks is a spec of its own.

It also records that the bounds are enforced in `act.py` rather than left to the
model, and that the allowlist is proven by a release check, not a unit test.

## US1 design

**`operator/act.py`.** One file, standard library only. Its module docstring
says:
- it is the only way a turn acts on the floor;
- every action is checked against the bounds in code;
- it never uses `shell=True`, and never puts an argument into a command string.

It always runs as a file from the deployed tree, so it may use `__file__`:
`TREE = Path(__file__).resolve().parents[1]`.

**Constants.**
- `OPS` and `DEFAULT_DB`, the same expressions as `wake.py`'s.
- `DEFAULT_AWAY_LOG = OPS / "away-log.md"`.
- `STORE`: `ERGANE_VERIFICATION_DB_PATH` when it is set, else `wake.py`'s `STORE`, as `CliSources` resolves it.
- `TEMPORAL`, `wake.py`'s expression. `temporal` is on neither the login's
  `PATH` nor the user manager's, so every `temporal` command in this plan runs
  as `str(TEMPORAL)`, never as a bare `temporal`.
- `CHECKOUT = Path(os.environ.get("ERGANE_OPERATOR_CHECKOUT") or Path.home() / "code" / "ergane")`.
- `CENTRAL = ZoneInfo("America/Chicago")`.
- `ID = re.compile(r"^[0-9a-f]{12}$")` for escalation and question ids.
- `MAX_ANSWER = 4000`.
- `KNOWN_REQUIRES = {"no_draining_pinned_epics"}`.
- `QUEUE_BOUND = "run_granted_queued_row"`.

**The runner.** `run(argv, *, env_script=False, extra_env=None, timeout=60) -> subprocess.CompletedProcess`
runs in `CHECKOUT`, with `stdin=DEVNULL` and no `shell=True`. With `env_script`,
the argv becomes
`["bash", "-c", 'eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 && exec "$@"', "_", *argv]`,
exactly as in `run_read`. That fixed string is the only command string
`act.py` holds, and the argv reaches it as positional arguments.
`main(argv, now=None, runner=run)` takes the runner, so tests record every argv
and answer from a table.

**The factory CLI.** `ergane(*args)` is the argv
`[str(TREE / ".venv" / "bin" / "ergane"), *args]`, the deployed tree's own
console script. Not `python -m factory.cli.main`: the runner's working
directory is `CHECKOUT`, and `-m` puts the working directory first on
`sys.path`, so the checkout's `factory` package would shadow the tree's. It
runs with `env_script=True` and `ERGANE_VERIFICATION_DB_PATH` set to the store
path, so it reads the store the worker writes.

**Inside a turn.** When `ERGANE_TURN_DIR` is set, a turn started `act.py`:
- **Paths.** `--db`, `--store` and `--away-log` exit 2, and every path comes
  from `OPS` and `STORE`. The check is on the parsed values, not on argv
  tokens: the parser is built with `allow_abbrev=False`, the three options
  default to `None` and are resolved to `OPS` and `STORE` after parsing, and
  any of them not `None` inside a turn exits 2. A token scan would miss
  `--db=x` and a prefix such as `--away`.
- **The caller's name.** `run-row` takes `--by` only as
  `daemon turn <Path(ERGANE_TURN_DIR).name>`, and any other value exits 1.

A turn can then neither write a file it names nor run another turn's row.

**Paths passed on.** Outside a turn, `act.py` passes its resolved `--db` and
`--away-log` to every `rows.py` call it makes, so both scripts write one
database. Inside a turn it passes neither: both then resolve under `OPS`,
which the turn's `ERGANE_OPS_DIR` names.

**Verbs.** Outside a turn, every verb takes `--db`, `--store` and `--away-log`.
The write verbs `press`, `answer`, `run-row` and `defer` also take a required `--by`.

| Verb | Arguments | Checks, then runs |
| --- | --- | --- |
| `press` | `ESCALATION_ID CHOICE --by` | the target and choice checks below. Runs `ergane("build", "resolve", epic_id, escalation_id, choice)`. |
| `answer` | `QUESTION_ID TEXT --by` | the store row exists and is unresolved; a `question_new` event whose `subject` is its `workflow_id` has target `ergane`; the text, stripped, is 1 to 4000 characters. Runs `ergane("build", "answer", epic_id, question_id, text)`. |
| `run-row` | `QUEUE_ID --by` | the checks below. Runs the row's argv, then `rows.py finish`. |
| `defer` | `ID --reason --by` | only inside a turn (exit 2 outside). An unresolved escalation whose `choices` hold `RETRY` or `KILL` cannot be deferred: it exits 1, `press it`. The bounds give it an answer, so a turn may not leave it to expire. The reason, stripped, is 1 to 400 characters. Writes `<ERGANE_TURN_DIR>/handled.json` as `{"id": ID, "reason": …}`, which the wake's reap reads as handled. Runs nothing. |
| `status` | `EPIC_ID` | runs `ergane("build", "status", epic_id)` and prints it. |
| `pending` | | prints the store's unresolved escalations and questions, read-only. |
| `show` | `ID` | prints the escalation with that id (epic, node, choices, `expires_at`, `history_summary`), or else the question (epic, node, attempt, `expires_at`, `question_text`). An id that is neither exits 1. |

**The target check for `press`.**
- **The row and its event.** The store row must exist and be unresolved. An
  `events` row of kind `escalation_pending` must have the row's `workflow_id`
  as its `subject`.
- **A known target.** If that event's target is `ergane`, the check passes.
- **An unknown target.** If it is `unknown`, `act.py` resolves the target
  itself, as spec 280's `resolve_targets` does:
  - The `epic_status` query of `epic-<epic_id>` gives its `target_repo`, read
    with `temporal workflow query` under the env wrapper.
  - `git -C <target_repo> remote get-url origin` gives that repository's
    origin, and the same command in `CHECKOUT` gives the checkout's.
  - Both are compared with `normalize_remote`, which `act.py` loads from
    `TREE / "operator" / "wake.py"` with `importlib.util.spec_from_file_location`,
    lazily, inside this branch only, so that importing `act.py` loads nothing
    but the standard library (US1-S8).
  - Equal passes. Anything else, a failed read included, exits 1.

The target of a recorded event never changes after its first wake (spec 280
inserts with `INSERT OR IGNORE`), so `press` must be able to settle an
`unknown` one.

**The choice rule.** It is the `escalation_buttons` bound, in code:
- `CHOICE` must be `RETRY` or `KILL`, or the call exits 2.
- With `RETRY` in the row's `choices`, only `RETRY` is allowed.
- With `RETRY` absent and `KILL` present, only `KILL` is allowed.
- Anything else exits 1: `the bounds allow RETRY while it is offered, and KILL only when it is not`.

`KILL` here is the node-only kill. `KILL_EPIC` and `PAUSE_EPIC` can never be
pressed through `act.py`.

**`run-row`, in order.** Each refusal exits 1, names its reason, runs nothing
and leaves the claim as it was:
1. **The claim.** The `claims` row for the queue id exists, has no outcome,
   and its `claimed_by` equals `--by`.
2. **The row.** The queued row is `claimed`, its `expires_at` is after `now`,
   and its grant is `active`.
3. **The landed bounds.**
   - `gh api repos/{owner}/{repo}/contents/operator/bounds.yaml?ref=ergane-buildout --jq .content`
     is base64-decoded.
   - The `allowed_unattended:` block runs from that line to the next line that
     starts in column 0.
   - It must hold a line that, stripped, is `- action: run_granted_queued_row`.
   - A failed read refuses, too.
4. **The worker version.** `temporal worker deployment describe --namespace factory --name ergane-worker`
   runs under the env wrapper. The second field of its `CurrentVersionBuildID`
   line is the current version: 8 characters, used verbatim.
5. **`requires`.** Every entry is in `KNOWN_REQUIRES` and holds.
   `no_draining_pinned_epics` holds when every running `EpicWorkflow`'s
   `epic_status` gives a `worker_revision` equal to the current version. The
   running epics come from
   `temporal workflow list --namespace factory --query "ExecutionStatus='Running' AND WorkflowType='EpicWorkflow'" -o json`.
6. **The environment and argv.**
   - In `env`, `@landing_tip` becomes the landing tip's full sha, read with
     `gh api repos/{owner}/{repo}/branches/ergane-buildout --jq .commit.sha`.
   - `@current_worker` becomes the current version from step 4.
   - Any other value starting with `@` refuses, and so does any argv element
     starting with `~`: with no shell, nothing would expand it.
7. **The ran marker.** Before anything runs, `act.py` creates the row's
   marker, making its parent directories as needed, with
   `os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)`. The marker's path
   has one rule, which `act.py`, the reap and `due_rows` all use:
   `Path(db_path).resolve().parent.parent / "turns" / "ran" / queue_id`,
   that is `<ops>/turns/ran/<queue_id>`. `run-row` therefore takes only a
   `--db` named `<dir>/operator/operator.db`, as `wake.py --act` does, and
   any other `--db` exits 2. Inside a turn the database is
   `<ERGANE_OPS_DIR>/operator/operator.db`. If the marker
   already exists, the row has run before: `run-row` exits 1 with
   `already ran`, and runs nothing. Any other error creating it exits 3 and
   runs nothing. The marker is never removed, and it sits under `turns/`, not
   beside the database (trap 7). It makes "the argv started" durable before
   the argv starts, because the outcome can still be lost afterwards: a
   `finish` that meets a wake's write transaction can fail with exit 3 after
   its 10-second wait, and the unit's 1800-second limit can stop a turn whose
   1200-second argv is still running.
8. **Running it.** The argv runs with `os.environ` updated by `env`, with a
   1200-second timeout.
   - Exit 0 is `done`.
   - Any other exit, or the timeout, is `failed`, with the note `exit <n>` or
     `timeout`.
   - An argv that cannot start (a missing executable, or an `OSError` or
     `ValueError` from `subprocess`) is `failed`, with the note
     `not started: <error>`. It still goes on to step 9.
9. **Recording it.** `python3 -I <TREE>/operator/rows.py finish --id <queue_id> --by <by> --outcome …`,
   with `--db` and `--away-log` outside a turn (see "Paths passed on"),
   records the outcome, and its exit status becomes `act.py`'s.

**The away-log.** Each write appends one line, in `rows.py`'s form:
`- <time> (<by>): act <verb> <id>: <summary>`. As in `rows.py`, every run of
whitespace in the line, newlines included, becomes one space, and the line is
cut to 400 characters and ends with one `\n`. A `--by`, reason or answer can
therefore never add a second, forged line.
- **When.** After the action, whether it succeeded or failed.
- **How.** With `O_APPEND` and one `os.write`.
- **The summaries:**
  - `press`: `<epic_id>/<node_id> <choice>: exit <n>`.
  - `answer`: `<epic_id>/<node_id> exit <n>: <first 200 characters of the text>`.
  - `run-row`: `<script> exit <n>`. `<script>` is the base name of the first
    argv element ending in `.sh` or `.py`, or else of `argv[0]`.
  - `defer`: `deferred: <reason>`.

**Exit status.**
- 0: done.
- 1: refused by a check, or the command it ran failed.
- 2: a usage error, including a path flag inside a turn.
- 3: a store or database could not be read, or `run-row`'s ran marker could
  not be created for a reason other than its existing already.

`run-row`'s own exit is the exit of its `finish` call (step 9), unless step 8
failed: then it is 1, after `finish` recorded `failed`. Its away-log summary
uses `not started` in place of `exit <n>` for an argv that could not start.
- 5: the action ran, but its away-log line could not be appended.

## US2 design

**`operator/turn-settings.json`.** A JSON template with three placeholders,
`{tree}`, `{checkout}` and `{ops}`, filled in by plain `str.replace` before it
is parsed. Each is an absolute path. A rule `Read(/{ops}/…)` renders to
`Read(//home/…/…)`, which is Claude Code's form for an absolute path. Nothing
else in the file uses braces, except `{}`.

```json
{
  "permissions": {
    "defaultMode": "dontAsk",
    "allow": [
      "Bash(python3 -I {tree}/operator/act.py press *)",
      "Bash(python3 -I {tree}/operator/act.py answer *)",
      "Bash(python3 -I {tree}/operator/act.py run-row *)",
      "Bash(python3 -I {tree}/operator/act.py defer *)",
      "Bash(python3 -I {tree}/operator/act.py status *)",
      "Bash(python3 -I {tree}/operator/act.py pending *)",
      "Bash(python3 -I {tree}/operator/act.py show *)",
      "Bash(python3 -I {tree}/operator/rows.py ask *)",
      "Bash(python3 -I {tree}/operator/rows.py work *)",
      "Bash(python3 -I {tree}/operator/rows.py close-work *)",
      "Read(/{ops}/away-log.md)",
      "Read(/{ops}/operator/**)",
      "Read(/{ops}/turns/**)",
      "Read(/{checkout}/**)"
    ],
    "deny": [
      "Write", "Edit", "NotebookEdit", "Agent", "Skill", "WebFetch", "WebSearch",
      "EnterWorktree", "ExitWorktree",
      "Bash(bash *)", "Bash(sh *)", "Bash(uv *)", "Bash(git *)", "Bash(gh *)",
      "Bash(temporal *)", "Bash(systemctl *)", "Bash(systemd-run *)",
      "Bash(python3 -I {tree}/operator/rows.py grant *)",
      "Bash(python3 -I {tree}/operator/rows.py close-grant *)",
      "Bash(python3 -I {tree}/operator/rows.py answer *)",
      "Bash(python3 -I {tree}/operator/rows.py import-packet *)",
      "Bash(python3 -I {tree}/operator/rows.py queue *)",
      "Bash(python3 -I {tree}/operator/rows.py claim *)",
      "Bash(python3 -I {tree}/operator/rows.py finish *)",
      "Bash(python3 -I {tree}/operator/rows.py expire *)"
    ]
  },
  "enableAllProjectMcpServers": false,
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup",
        "hooks": [
          {
            "type": "command",
            "command": "python3 -I {tree}/operator/session-brief.py --checkout {checkout}",
            "timeout": 45
          }
        ]
      }
    ]
  }
}
```

Why each piece:
- **`dontAsk`.** With `--permission-prompts none` (US3), it denies anything not
  allowed, and there is nobody to prompt.
- **Fixed prefixes.** Claude Code matches a `Bash` prefix rule against each
  command of a compound line separately, so `act.py press x; rm y` is not
  allowed by the `press` rule. Whether the matcher also refuses command
  substitution inside an argument cannot be shown by a unit test; it is a
  release check (trap 8).
- **What a turn may write.** It may record an ask and track its own work. It
  may never record or close a grant, close an ask, queue or expire a row, or
  claim or finish anything. The wake claims and finishes, and `act.py run-row`
  finishes a queued row.
- **No path flags.** `rows.py` and `act.py` refuse `--db` and `--away-log`
  inside a turn. Without that, `rows.py ask … --away-log ~/.bashrc` would
  append a line a login shell runs.
- **Narrow reads.** The reads are the away-log, the operator's own files, the
  turns' files and the checkout. The rest of `~/ergane-ops` holds builder
  transcripts and archives that a turn has no reason to read.
- **No MCP rule.** MCP servers are kept out by `--strict-mcp-config` with an
  empty config (US3), not by a rule. A rule whose form is not valid would make
  the whole file silently ignored.
- **No edit tools.** A turn that could edit a script it may run could run
  anything.

**`operator/turn.md`.** At most 6000 characters, appended to the system prompt.
It says, in this order:
1. You are an Ergane operator turn, started by the wake for one event, with
   nobody watching.
2. You act on the floor only through `act.py`. You record asks with
   `rows.py ask`, and half-done work with `rows.py work`. Everything else is
   denied. A denial means you stop and record an ask, not that you try another
   way.
3. **A deadline turn presses or answers first, and reasons after.**
   - For an escalation, run `act.py show`, then `act.py press` with `RETRY` if
     it is offered, else `KILL`.
   - For a question near expiry, answer it if it is about what the spec means.
     If it asks to widen scope, record an ask with `rows.py ask`, then run
     `act.py defer <question_id> --reason "<the ask id>"`, so the wake knows the
     turn handled it.
4. **An ordinary turn** reads what it needs with `act.py status`,
   `act.py pending` and `act.py show`. It does what the bounds allow. For
   anything else it records an ask, then runs `act.py defer` for its event.
5. You never record a grant. Grants come only from Bryan's words in a session
   he is in.
6. The wake claimed your event or queued row before starting you, under the
   name in your prompt. Run a queued row with
   `act.py run-row <queue_id> --by "<that name>"`, in the foreground, and
   wait for it. Do not claim anything else.
7. Stop when your event is handled. Your last message says, in one or two
   lines, what you did and what is left.

**`rows.py` inside a turn.** Spec 281 builds its parser in `parser()`, where
every verb is a subparser with its own `--db` and `--away-log`. There:
- every subparser is built with `allow_abbrev=False`
  (`verbs.add_parser(verb, allow_abbrev=False)`), because the top-level
  parser's setting does not reach a subparser;
- `--db` and `--away-log` default to `None`.

In `main`, after parsing and before `open_rows`, they are resolved to
`DEFAULT_DB` and `DEFAULT_AWAY_LOG`. When `ERGANE_TURN_DIR` is set and either
parsed value is not `None`, `main` returns 2 with
`rows: refused: no path flags inside a turn` and writes nothing. With
`ERGANE_TURN_DIR` unset, every spelling 281's tests use behaves as before.

**The seat check goes.** In `operator/session-brief.py`:
- `seat` is replaced by `operators()`. It returns two sentences: there is no
  seat, so every session in this checkout acts within the bounds below; and
  queued actions are claimed through `rows.py`, so two sessions never run one.
- `main`'s `section("Seat", …)` becomes `section("Operators", operators)`, in
  the same place.
- Nothing in the brief reads the packet's `ownership` any more. The packet is
  still read by spec 281's asks fallback, until the import.

**`operator/README.md`.**
- It gets entries for `act.py`, `turn-settings.json` and `turn.md`.
- Its three mentions of this checkout's seat change:
  - the opening "These files are for the operator seat:" becomes "These
    files are for an operator session:";
  - in the `session-brief.py` entry, "the seat," becomes "the operators,";
  - in `## Rows`, "The seat check still reads the packet's `ownership` until
    phase 2 removes it." is replaced with: "There is no seat: every operator
    session acts within the bounds. Turns started by the wake are headless, and
    act only through `act.py`."
  "The plate-solver seat's drops" stays: that seat is another repository's.
- A new section, `## Turns`, says:
  - what each lane does;
  - that enabling a lane is an Operator step on Bryan's word;
  - that the bound `run_granted_queued_row` must land in `bounds.yaml` before
    the `queue` lane can run anything;
  - that the installed launcher is a copy, so a lane takes effect only once the
    landed `wake-current.sh` has been copied again and `ERGANE_OPERATOR_LANES`
    is set in the service.

## US3 design

**`operator/turns.py`.** One file, standard library only, run from the deployed
tree. `wake.py` loads it with `importlib.util.spec_from_file_location` from
`Path(__file__).parent / "turns.py"` when `--act` is given. Run as `-c` source,
`wake.py` has no `__file__`, so `--act` there exits 2:
`wake: --act runs only from the deployed file`.

**Constants.**
- `DEADLINE_S = 600`, `ORDINARY_S = 1800`, `DEADLINE_LEASE_MIN = 12` and
  `ORDINARY_LEASE_MIN = 35`.
- `CAP_HOUR = 6` and `CAP_DAY = 60`.
- `USAGE_CEILING = 50`, `USAGE_TIMEOUT_S = 20` and `USAGE_REUSE_S = 600`.
- `FRESH_S = 3600`, the oldest wake whose events can start a turn.
- `MAX_TURNS_PER_CLAIM = 2`. It is per claim id, so one question can get up to
  four turns: two for its `question_new` event and two for its later
  `question_near_expiry` event.
- `CLAUDE = Path(os.environ.get("ERGANE_CLAUDE_BIN") or Path.home() / ".local/bin/claude")`.
- `TEMPORAL`, `wake.py`'s expression, for every `temporal` command `turns.py`
  runs.
- `MODEL = "claude-opus-5-5"` and `EFFORT = "xhigh"`.
- `LANES = ("queue", "deadline", "judgment")`.
- `USAGE_LINE = re.compile(r"Current week \(all models\): (\d+)% used")`.

**One database.** With `--act`, `wake.py`'s `--db` must name
`<dir>/operator/operator.db`, and `<dir>` is passed to `act_on` as `ops`. Any
other `--db` exits 2. The wake, `rows.py`, `act.py` and every turn, through
`ERGANE_OPS_DIR=<ops>`, then use one database. Every `rows.py` call
`turns.py` makes passes `--db <db_path> --away-log <ops>/away-log.md`: the
wake runs outside any turn, so `rows.py` would otherwise fall back to its own
default.

**Its tables**, in `operator.db`, with their own version table:

```sql
CREATE TABLE IF NOT EXISTS turns_schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS turns (
    turn_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    lane         TEXT NOT NULL CHECK (lane IN ('deadline', 'ordinary')),
    claim_id     TEXT NOT NULL,             -- the event_id or queue_id the wake claimed
    claimed_as   TEXT NOT NULL,             -- 'daemon turn <turn_id>'
    unit         TEXT NOT NULL,
    session_id   TEXT NOT NULL,             -- the uuid passed with --session-id
    started_at   TEXT NOT NULL,
    ended_at     TEXT,
    outcome      TEXT NOT NULL CHECK (outcome IN ('starting', 'running', 'done', 'failed', 'killed', 'unhandled')),
    note         TEXT NOT NULL DEFAULT '',
    denials      INTEGER,
    input_tokens INTEGER, output_tokens INTEGER, cache_read_tokens INTEGER, cache_write_tokens INTEGER
);
CREATE TABLE IF NOT EXISTS holds (
    subject  TEXT PRIMARY KEY,              -- the event_id or queue_id held
    reason   TEXT NOT NULL,                 -- 'held: cap 6/h', 'held: usage 53%', …
    first_at TEXT NOT NULL,
    last_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage_reads (
    read_at TEXT NOT NULL,
    percent INTEGER                         -- NULL when unreadable
);
```

A `holds` row is deleted when a turn starts for its subject.

**`act_on(db_path, now, lanes, *, runner=run, ops=OPS, tree=TREE, checkout=CHECKOUT, store=None, transcripts=None) -> None`.**
`store` defaults to `ERGANE_VERIFICATION_DB_PATH`, or the runtime store, and is
opened read-only, as `store_pending` opens it.
`runner(argv, *, env_script=False, timeout) -> subprocess.CompletedProcess` runs
an argv list and never raises on a nonzero exit. With `env_script` it uses the
same fixed wrapper as `act.py`'s runner; every `temporal` read runs that way. `systemctl --user is-active` exits 3 for a
stopped or collected unit, and that is an answer, not an error.
`transcripts` defaults to
`Path.home() / ".claude" / "projects" / str(checkout).replace("/", "-")`.
In order:

1. **Reap.** For each turn in `starting` or `running`:
   - **Still running.** `systemctl --user is-active <unit>` printing `active` or
     `activating` means it is still running. A `starting` row whose unit is not
     active, and that is more than 5 minutes old, never started: it is `killed`,
     with the note `never started`.
   - **The result.** Otherwise `<ops>/turns/<turn_id>/result.json` is read.
     - A missing or unparseable file is `killed`.
     - A JSON object with `is_error` true is `failed`, with its `subtype`.
     - With `is_error` false, the turn is `done` only if its claim was handled:
       - an `escalation_pending`, `question_new` or `question_near_expiry`
         event is handled when its store row has a resolution other than
         `EXPIRED`, or when
         `<ops>/turns/<turn_id>/handled.json` names its subject;
       - a queued row is handled when its claim has an outcome;
       - any other event is handled.
     - A turn that was not handled is `unhandled`.
   - **What is recorded.** `ended_at`, the token counts from `usage`, and the
     length of `permission_denials` as `denials`.
   - **The transcript.** `<transcripts>/<session_id>.jsonl`, if it exists, is
     copied to `<ops>/turns/<turn_id>/transcript.jsonl`.
   - **The claim.**
     - **`done`.** The event's claim is finished `done`, with
       `rows.py finish --by "daemon turn <turn_id>"`. A queued row's claim was
       finished by `act.py run-row`, and is left alone.
     - **Ran, outcome lost** (added by US4; it runs in every reap). A queued row whose
       claim is unfinished but whose ran marker exists (US1's `run-row`
       step 7) is finished `failed` with the note `ran, outcome not recorded`,
       by the turn's own name, and held as
       `held: ran, outcome not recorded`. It is never retried, and the two
       bullets below do not apply to it.
     - **Not done.** The claim is left unfinished, so its lease lapses and a
       later wake can reclaim it.
     - **Out of turns.** When this claim id now has `MAX_TURNS_PER_CLAIM` turns
       that were not `done`, not counting those noted `never started`, the claim
       is finished `failed`, with `--by "daemon turn <turn_id>"`, the reaped
       turn's own name, which holds the claim. A queued row's note
       is `turn ended without run-row`; an event's is the last outcome. The
       subject is held as `held: 2 turns did not handle it`.
2. **Candidates.**
   - **Which events.** Every event of class `deadline` or `needs_judgment`
     whose wake's `taken_at` is within `FRESH_S` of `now`, oldest first. Its
     claim must be absent, or lapsed and unfinished, and it must have fewer than
     `MAX_TURNS_PER_CLAIM` turns not noted `never started`, the same count the
     reap uses.
   - **Target `ergane`.** These are candidates.
   - **Target `unknown`.** Only `escalation_pending` events are candidates,
     because `act.py press` settles their target. Every other such event is held
     as `held: target unknown`.
   - **No longer pending.** A `deadline` or question event whose subject is not
     in the escalations or questions of the latest stored snapshot is skipped,
     with no hold: something already answered it. The latest stored snapshot is
     the last `ok` wake whose `snapshot` is not NULL.
3. **Deadline lane** (`deadline` in `lanes`). Every `deadline` candidate gets a
   turn, whatever else runs, with no cap and no usage reading.
4. **Ordinary lane** (`judgment` in `lanes`, and from US4 `queue`). At most one
   ordinary turn is in `starting` or `running`. A candidate is held, with its
   `holds` row written, when:
   - an ordinary turn is running (`held: an ordinary turn is running`);
   - 6 ordinary turns started in the last 60 minutes (`held: cap 6/h`);
   - 60 started in the last 24 hours (`held: cap 60/24h`);
   - the usage reads 50% or more (`held: usage <n>%`), or cannot be read
     (`held: usage unreadable`).

   **Reading the usage.** It is read only when an ordinary turn would otherwise
   start.
   - **Reuse.** A `usage_reads` row less than `USAGE_REUSE_S` old is reused.
   - **Reading.** Otherwise it runs
     `claude -p /usage --setting-sources "" --strict-mcp-config --mcp-config '{"mcpServers":{}}' --permission-mode dontAsk --permission-prompts none --no-session-persistence`
     with `USAGE_TIMEOUT_S`.
   - **Recording.** The first `USAGE_LINE` match is recorded. No match, or a
     timeout, records NULL.
5. **Start.** `start_turn(lane, claim_id, prompt)`:
   1. **Insert.** It inserts and commits the `turns` row with outcome
      `starting`, so the next step's subprocess does not wait on an open
      transaction.
   2. **Claim.** It claims `claim_id` through
      `python3 -I <tree>/operator/rows.py claim --id <claim_id> --by "daemon turn <turn_id>" --lease-min <12 or 35>`,
      with no `--pid`. Exit 1 is a refusal: another session got there first,
      so the row is deleted and nothing starts. Exit 5 means the claim
      committed and only its away-log line failed: the claim is held, so the
      turn goes on. Any other exit deletes the row, starts nothing, and holds
      the subject as `held: claim exit <n>`. For a reclaim, 281's `claim` passes a
      lapsed, unfinished claim to the new name.
   3. **Render.** It renders `<tree>/operator/turn-settings.json` to
      `<ops>/turns/<turn_id>/settings.json`.
   4. **Run.** It runs the command below, then sets the row to `running`, or to
      `failed` with the `systemd-run` error.

```
systemd-run --user --quiet --collect --unit <unit> \
  --property RuntimeMaxSec=<600|1800> --working-directory <checkout> \
  --setenv ERGANE_OPS_DIR=<ops> --setenv ERGANE_TURN_DIR=<ops>/turns/<turn_id> \
  --setenv BASH_DEFAULT_TIMEOUT_MS=1800000 --setenv BASH_MAX_TIMEOUT_MS=1800000 \
  -- /bin/sh -c 'exec "$0" "$@" >"$ERGANE_TURN_DIR/result.json" 2>"$ERGANE_TURN_DIR/stderr.txt"' \
  <CLAUDE> -p <prompt> --model claude-opus-5-5 --effort xhigh \
  --permission-mode dontAsk --permission-prompts none --setting-sources "" \
  --settings <ops>/turns/<turn_id>/settings.json \
  --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  --append-system-prompt-file <tree>/operator/turn.md \
  --max-turns 40 --output-format json --session-id <uuid>
```

  The `/bin/sh -c` string is fixed. The prompt and every path reach it as
  positional arguments, so none is parsed by a shell. The unit is
  `ergane-operator-turn-<turn_id>-<first 8 of the uuid>`. A transient unit
  outlives the wake's oneshot, whose cgroup systemd stops when it ends
  (trap 2). The unit's `RuntimeMaxSec` is the turn's hard clock.

**The prompt.** Plain text, at most 2000 characters:

```
Lane: <deadline|ordinary>. Claimed as: daemon turn <turn_id>.
Event: <class> <kind> <subject> (target <target>), recorded <Central time>.
Detail: <the event's detail JSON>
```

US4 adds a queued row's form.

**`wake.py`'s `main`.**
- **`--act`.** It takes `LANES`, a comma-separated subset of `LANES`, and is
  accepted in place of `--dry-run`. `main` records the wake exactly as before,
  through the unchanged `wake()`. It then calls `turns.act_on` with the lanes,
  unless the wake was `unavailable`.
- **No flag.** With neither flag, it exits 2 with
  `wake: give --dry-run, or --act with lanes from queue,deadline,judgment`,
  and writes nothing.
- **Bad input.** An unknown lane exits 2.
- **Errors.** `act_on`'s errors are printed and give exit 6. The wake row is
  already committed. Exit 4 is taken: `wake-current.sh` exits 4 when no
  version or no `wake.py` was found, and nothing ran.

**`wake-current.sh`.** When `ERGANE_OPERATOR_LANES` is set and nonempty, it
runs `wake.py --act "$ERGANE_OPERATOR_LANES"` in place of `--dry-run`, with the
same `--checkout`. Otherwise it runs exactly as before. Installing that
variable in the service is an Operator step.

**The 90-second budget.** The installed service stops the wake after 90
seconds:
- **The wake's own reads** take up to 15 seconds each.
- **Acting** adds the reap, at most one usage read (20 seconds, or none when a
  recent one is reused), and one claim, render and `systemd-run` per turn
  started.
- **Requirements.** With the `queue` lane and a due row that has `requires`,
  the worker version, the running epics and each running epic's status are
  read once per wake, at up to 15 seconds each, and shared by every due row.
- **Order.** `start_turn` commits before each subprocess, so a wake stopped
  midway leaves a `starting` row that the next wake reaps (step 1).

**The brief.** When a `turns` table exists, `wake_lines`
(`operator/session-brief.py:172`), which builds the section's lines, adds one
line straight after its `Last 24 h:` counts line:
`Turns: <R> running; last 24 h: <lane> <outcome> <n>, …; latest hold: <reason> (<age> ago).`
- **Empty parts.** The parts with nothing to say are left out.
- **Lengths.** A hold's `reason` is cut to 80 characters when it is written,
  since a `requires` entry has no length limit. The turns line is cut to 300
  characters.
- **The limit.** The section's 700-character limit stands. `wake_daemon`
  stops at the first line that would overflow, and the turns line comes
  straight after the counts, so at 300 characters it always fits and only
  event lines are lost.
- **The title.** It stays `Wake daemon (dry-run)`, because spec 280's US3 test
  asserts that title in `main`'s source. The turns line is what says turns run.

## US4 design

**`due_rows(db_path, now) -> list[dict]`** in `operator/turns.py`. It reads
every queued row whose `expires_at` is after `now` and returns two kinds:
- **Pending.** A `pending` row whose `when` is met by an event whose wake's
  `taken_at` is later than the row's `created_at`.
- **To retry.** A `claimed` row whose claim has lapsed with no outcome, whose
  `claimed_by` starts with `daemon turn `, which has no ran marker, and which
  has fewer than `MAX_TURNS_PER_CLAIM` turns not noted `never started`. A
  claim an operator session took by hand is never retried by the daemon.
  Its `when` was met when it was first claimed, so it is not checked again.
  Spec 281's `claim` moves a row to `claimed`, and only `finish` moves it on,
  so without this a row whose turn ended unhandled would never be due again.

With each pending row, `due_rows` returns the event that met its `when`.

A queued row's `when` is stored in the `when_json` column. The forms of `when`:

| `when` | Met by |
| --- | --- |
| `{"epic": E, "status": "COMPLETED"}` | an `epic_completed` event whose `detail.epic` is `E` |
| `{"epic": E, "node": N, "state": "MERGED"}` | a `node_merged` event whose `detail.epic` is `E` and `detail.node` is `N` |
| `{"landing_tip_moved": true}` | a `landing_tip_moved` event |

A `when` with any other key, value or combination is never due.
`known_when(when) -> bool` says whether a form is one of these three. With the
`queue` lane, a `pending` row whose `when` fails it is held as
`held: unreadable when`, and is never claimed.

**Expiry.** With the `queue` lane:
- every `pending` row past its `expires_at` goes through
  `python3 -I <tree>/operator/rows.py expire --id <queue_id> --by daemon`;
- every `claimed` row past its `expires_at` whose claim has lapsed with no
  outcome is finished `failed`, with the note `expired while claimed`,
  through `rows.py finish --id <queue_id> --by <the claim's claimed_by>`.
  `finish` checks the holder's name, not the lease or the expiry, so the
  name of the turn that last held the claim can finish it. A reclaim would be
  refused once the row is past its expiry.

**`rows.py expire --id`**, added by this story, is a new verb on spec 281's
script, with its rules and away-log line. In one `BEGIN IMMEDIATE` transaction:
- the row must be `pending` and past its `expires_at`;
- it becomes `expired`, with `updated_at`;
- the away-log summary is `expired at <expires_at>`.

Otherwise the call is refused with exit 1, and writes nothing. The README's
`## Rows` verb list gets `expire`.

**Running a due row.** With the `queue` lane:
- **Requirements first.** Before a due row is claimed, `turns.py` checks its
  `requires`, with the same rule and the same reads as `act.py run-row`
  step 5. Those are the `CurrentVersionBuildID` line, the running
  `EpicWorkflow`s and their `worker_revision`, run through `turns.py`'s own
  runner. A row whose entry fails is held as `held: requires <entry>`. A row
  whose entry is unknown is held as `held: requires unknown <entry>`. Either
  way it is not claimed and keeps its state, as the design says (a draining
  worker version can last hours). `act.py run-row` keeps its own check as the
  second guard.
- **Candidates.** Each due row whose grant is `active` and whose requirements
  hold is an ordinary-lane candidate, after the `needs_judgment` events, under the same one-at-a-time
  rule, caps and usage ceiling.
- **The claim.** Its claim id is the queue id, and it is retried as US3's reap
  describes.
- **The prompt:**

```
Lane: ordinary. Claimed as: daemon turn <turn_id>.
Queued row <queue_id> is due: its condition <when> was met by <kind> <subject>.
Grant <grant_id>: <action>: <scope>.
Run it with: python3 -I <tree>/operator/act.py run-row <queue_id> --by "daemon turn <turn_id>"
```

For a row to retry, the second line is instead
`Queued row <queue_id> is due again: an earlier turn ended before run-row, and nothing ran.`

- **An inactive grant.** A due row whose grant is not `active` starts nothing,
  is held as `held: grant <state>`, and keeps its state until it expires.

**The brief.** Spec 281's queue section gets one label, `due`, straight after
the state of a `pending` row that is due and has no turn running for it.
- **Its own copy.** The hook runs the brief as `-c` source, with no
  `__file__`, so it cannot import `turns.py`. `session-brief.py` carries its
  own copy of the three `when` forms and the pending-row due rule. US4's test
  asserts that the brief and `due_rows` agree on pending rows over the same
  fixtures. Rows to retry are `claimed`, and the brief already shows their
  holder and lease.
- **One connection.** The due check runs inside `queue_section`'s existing
  `rows_reader` connection, never a second one. Spec 281's test renames the
  database to a name holding `?` and `#`, and requires every connection to be
  a `file:` URI with `?mode=ro`.
- **Missing tables.** With no `events` or `wakes` table, no row is due, and the
  section is exactly as spec 281 left it. With no `turns` table, no turn is
  running, which happens under `--dry-run`. Spec 281's queue tests
  build their rows with no `events` table and with `when` forms such as
  `{"ready": true}`, and assert whole lines, so they pass unedited.
- **No label for an unknown form.** An unknown `when` gets no label in the
  brief: it would change those whole lines. It is held as
  `held: unreadable when` instead, which the turns line can show as the
  latest hold.

## Named traps

1. **`wake()` stays as it is.** `tests/test_280_us1_a_wake_records_the_floor.py`
   asserts the exact, ordered list of commands two wakes run. Every new read
   (bounds, usage, units, worker versions, targets) lives in `act.py` or
   `turns.py`, behind their own runners, and runs after `wake()` returns. Do not
   add a method to `CliSources`, and do not call anything new from `wake()`.
2. **A oneshot kills its children.** The wake runs as a oneshot service with
   `RuntimeMaxSec=90`, and systemd stops every process in its cgroup when it
   ends. A turn started with `Popen` would die with it. Start every turn with
   `systemd-run --user` as its own transient unit.
3. **Load no host settings.** `--setting-sources ""` keeps `~/.claude/settings.json`
   (`defaultMode: auto`) and the checkout's local file out. The rendered
   template is the whole surface.
4. **A broken template fails closed, silently.** Under `-p`, a settings file
   that fails validation is ignored. Every turn then has nothing allowed, does
   nothing and ends without an error. That is why `done` needs the event to be
   handled (US3 design, reap). US2's test parses the rendered template and
   checks its keys. The release check (trap 8) runs one real turn.
5. **Old events are not news.** The `events` table keeps every event since the
   timer was installed in dry-run. A turn starts only for an event whose wake
   is at most `FRESH_S` old, so enabling a lane does not replay history.
6. **The local origin ref is stale.** `session-brief.py`'s `bounds` reads
   `origin/ergane-buildout`, which moves only on a fetch. `act.py` reads the
   landed bounds through `gh api`, which needs no fetch.
7. **Three writers share one database file.** The wake, `rows.py` and
   `turns.py` all write `operator.db`. Connect with `timeout=10`, keep the
   default rollback journal (no WAL), and never hold a transaction open across a
   subprocess that writes. Spec 280's tests forbid any file beside the
   database. Turn files, the ran markers included, go under `<ops>/turns/`,
   never under `<ops>/operator/`.
   - **The Bash tool's own limit.** A turn runs `act.py` through Claude Code's
     Bash tool, which stops a command after 120 seconds by default and never
     allows more than 600. `run-row` may run an argv for 1200 seconds, so
     every turn's unit sets `BASH_DEFAULT_TIMEOUT_MS` and
     `BASH_MAX_TIMEOUT_MS` to 1800000, the ordinary turn's own limit, as the
     `systemd-run` command shows. That leaves room for `run-row`'s reads and
     its `finish` around the 1200-second argv.
     Both names are in the installed `claude` 2.1.330.
8. **The allowlist is proven only by a real turn.** No unit test runs `claude`.
   After landing, before any lane is enabled, the Operator runs one turn under
   the rendered template. It asks the turn to try each of these, and each must
   be denied:
   - a forbidden command;
   - an edit;
   - a read outside the allowed paths;
   - a compound line after an allowed prefix;
   - an allowed prefix with `$(…)` in an argument;
   - `rows.py ask … --away-log /tmp/x`.

   The same turn shows that the brief's hook ran under `--setting-sources ""`.
9. **Never touch the real ops directory, store or units in a test.** Every
   test passes temporary paths. Every test of `turns.py` uses a hybrid runner:
   - it records `systemd-run`, `systemctl`, `claude`, `gh` and `temporal`, and
     answers them from a table;
   - it runs `rows.py` for real against the temporary database, with
     `ERGANE_OPS_DIR` set to a temporary directory.
   - **The database's place.** Every test builds its database at
     `tmp_path / "operator" / "operator.db"`, so that `<ops>` is `tmp_path`
     and the ran markers land in `tmp_path / "turns" / "ran"`, never in
     pytest's shared base directory.
10. **Later stories must not break earlier tests.** US3 and US4 add to files US1
    and US2 wrote. Do not assert a full list of verbs, sections or functions.
    Assert counts before and after, never that a table is empty.
11. **Spec 280's and 281's tests are not yours to edit, except where this plan
    says so.**
    - **What this spec changes.** US2 replaces `section("Seat", …)` and edits
      the README and `rows.py`'s `main`. US3 adds a branch to
      `wake-current.sh` and a line to the wake section.
    - **If a landed test fails on these.** That covers an assertion on the
      `Seat` section, the seat sentences in the README, the full list of
      `main`'s sections, `wake-current.sh`'s argv, or the wake section's exact
      lines. Stop and ask.
    - **The Operator's part.** It re-anchors this spec against the tip once 280
      and 281 have landed. It lists each such assertion as a `replace` before
      flipping the spec to ready.
    - **Listed at the re-anchor (2026-12-08, at `6cce3b55`).** Besides the
      no-flag message assertion in `tests/test_280_us1_a_wake_records_the_floor.py`,
      which US3 replaces (T023), one landed assertion breaks, and US2
      replaces it:
      `tests/test_281_us3_the_brief_reads_rows.py`'s
      `test_readme_describes_rows_the_operator_import_and_the_remaining_seat_check`
      asserts the `## Rows` seat-check sentence. Its `replace` is in US2's
      record below. These were checked and survive unedited:
      - that module's landed-source test stubs `seat` by name, which is harmless
        once `seat` is gone, and `operators` reads nothing outside the file;
      - its `main`-order test lists no `Seat` section;
      - spec 280's wake-section tests build `operator.db` from `wake.py`'s
        `SCHEMA`, which has no `turns` table, so the turns line never appears
        in them;
      - spec 280's launcher tests pass the launcher an explicit environment
        without `ERGANE_OPERATOR_LANES`, so it still runs `--dry-run`;
      - spec 281's queue tests (`test_queue_keeps_holder_lease_and_past_expiry_before_a_long_condition`
        and `test_queue_cuts_labels_at_170_only_when_labels_alone_are_too_long`)
        survive because the brief labels no unknown `when` form and their rig
        has no `events` table, so no row is due (US4's brief design);
      - spec 280's README test pins "acts on nothing" in `## Limits` and
        `## The wake (dry-run)`. Leave both sections as they are: the dry-run
        wake still acts on nothing. `## Turns` says what changes once a lane
        is installed.
12. **The account behind the ceiling.** The 50% ceiling reads the usage of the
    account the login's credentials name. The subscription builders use
    `CLAUDE_CODE_OAUTH_TOKEN`. Do not pass that token to a turn, and do not read
    it. Which account each uses is a release measurement, not a story.
13. **The hosted timing coverage floor.** This spec adds four test modules. If
    `tests/test_251_balanced_shards.py` fails on coverage at your handoff, do
    not edit it or the hints file. Ask.
14. **Temporary directory names.** `_ergane_residue` flags any directory under
    the temp root whose name contains `ergane` and holds `specs/`. Never create
    a `specs/` directory in a test.
15. **The judge sees only the diff, within a byte limit.** Paste the failing
    control and the passing runs into
    `specs/282-the-operator-acts-in-bounded-turns/artifacts/usN-evidence.md`,
    as `pytest -q` output only. US1 and US3 are the largest stories. Keep their
    evidence short, so the judge's input stays well under its 98,304-byte
    refusal.
16. **Specs 280 and 281 are at your base.** `operator/wake.py`,
    `wake-current.sh`, `wake_daemon`, `operator/rows.py` and its `claim` and
    `finish` verbs must already exist. If they do not, stop and ask. Never
    recreate them.
17. **The launcher's mode is tested.** `tests/test_280_us3_the_brief_shows_the_wake.py`'s
    `test_the_launcher_is_an_executable_posix_shell_script` asserts that
    `operator/wake-current.sh` has mode exactly `0755` in the working tree.
    Spec 281's US2 failed its first gate on that test. After editing the
    launcher in US3, check that `stat -c %a operator/wake-current.sh` prints
    `755`, and that `git diff` shows no mode change.

## Refinement Record

```yaml
version: 1
reviewed_revision: 6cce3b5564bc06a8f107f1af41e77b8d27bdcf82
stories:
  US1:
    tests:
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: new
      disposition: add
      assertion: press runs build resolve only for an unresolved escalation with an escalation_pending event whose target is ergane or resolves to the checkout's repository, allowing RETRY only while offered and KILL only when RETRY is not, and refusing every other choice; answer runs build answer with the text as one argument only for an unresolved question with an ergane question_new event and a 1 to 4000 character answer; status, pending and show run only reads and write nothing; run-row runs a claimed row's argv with @landing_tip and @current_worker replaced only when the caller holds the claim, the grant is active, the row is unexpired, the landed bounds list run_granted_queued_row and every requires entry is known and holds, and records the outcome through rows.py finish, creating the ran marker under the ops turns directory before the argv runs, taking only a --db named <dir>/operator/operator.db, refusing a row already marked, and recording an argv that cannot start as failed, while any failed check, a ~ argv element or an unknown @ value runs nothing and leaves the claim held; no call uses shell=True; with ERGANE_TURN_DIR set every path flag in any spelling exits 2 and run-row accepts only that turn's claim name; defer writes handled.json only inside a turn and refuses an escalation the bounds can answer; each write appends exactly one away-log line of at most 400 characters, with whitespace collapsed; the module imports only the standard library.
      decision: spec.md FR-001 to FR-004 and FR-013; docs/decisions.md D-095
    preserved_behavior:
    - operator/wake.py, operator/rows.py, operator/session-brief.py and operator/bounds.yaml are unchanged.
    - Spec 280's and 281's test modules pass unedited.
    checks:
      development:
      - uv run pytest -q tests/test_282_us1_a_turn_acts_through_one_script.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; act.py runs only inside turns, which start once a lane is installed on Bryan''s word.'
    writes:
    - operator/act.py
    - tests/test_282_us1_a_turn_acts_through_one_script.py
    - specs/282-the-operator-acts-in-bounded-turns/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: new
      disposition: add
      assertion: The rendered template parses as JSON, sets dontAsk, allows exactly the listed act.py and rows.py verbs and the four absolute reads, with every Bash rule a fixed act.py or rows.py prefix, denies the edit, agent, skill, worktree and web tools, the raw shell verbs and the rows.py verbs a turn may not use, sets only the brief's SessionStart hook and turns project MCP servers off; turn.md is at most 6000 characters and carries the seven stated points; rows.py with ERGANE_TURN_DIR set refuses --db and --away-log in any spelling with exit 2 and writes nothing, and without it behaves as before; the brief for any session id has an Operators section where Seat was, tells no session it is not the seat, and never reads the packet's ownership; the README lists the new files and says the seat is gone.
      decision: spec.md FR-005, FR-006 and FR-014; docs/decisions.md D-095
    - path: tests/test_operator_bounds.py
      status: existing
      disposition: preserve
      assertion: The bounds parse with every section, and the brief injects nothing outside the operator checkout, including as the landed copy run with -c.
      decision: spec.md FR-006
    - path: tests/test_281_us3_the_brief_reads_rows.py
      status: existing
      disposition: replace
      assertion: 'test_readme_describes_rows_the_operator_import_and_the_remaining_seat_check asserts that `## Rows` holds "There is no seat: every operator session acts within the bounds." and no longer holds "The seat check still reads the packet''s `ownership`", in place of its seat-check sentence; its other assertions and every other test in the module are unchanged.'
      decision: spec.md FR-006; docs/decisions.md D-094 (phase 2 removes the seat check) and D-095
    preserved_behavior:
    - Every brief section but Seat, its order, MAX_CHARS and the landed-copy behavior are unchanged.
    - Every rows.py verb behaves as before when ERGANE_TURN_DIR is unset.
    checks:
      development:
      - uv run pytest -q tests/test_282_us2_a_turns_tools_are_closed.py tests/test_operator_bounds.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; one real turn under the rendered template proves each denial (plan trap 8) before any lane is enabled.'
    writes:
    - operator/turn-settings.json
    - operator/turn.md
    - operator/rows.py
    - operator/session-brief.py
    - operator/README.md
    - tests/test_282_us2_a_turns_tools_are_closed.py
    - tests/test_281_us3_the_brief_reads_rows.py
    - specs/282-the-operator-acts-in-bounded-turns/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: new
      disposition: add
      assertion: A fresh deadline event is recorded as a turn, claimed with a 12-minute lease and started as a transient unit with RuntimeMaxSec 600 even while an ordinary turn runs, with no cap and no usage read; a needs_judgment event is held while an ordinary turn runs, at 6 in 60 minutes, 60 in 24 hours, usage at or above 50% or unreadable, with the reason recorded, starts at 49%, reuses a reading under 10 minutes old, and starts on a later wake once nothing holds it; the started argv carries the model, effort, dontAsk, no prompts, no setting sources, the rendered settings, no MCP servers, turn.md, JSON output, a session id and the two Bash timeout variables at 1800000; a stopped turn whose event was handled, or deferred through handled.json, records done with its session id, tokens and denials, finishes the claim done and copies the transcript, while one with no result, an error or an unhandled event records killed, failed or unhandled, leaves the claim to lapse, is retried once, not counting a turn that never started, and then finished failed and held; events older than an hour, of target unknown other than escalation_pending, or no longer pending start nothing; wake.py --act records the wake as --dry-run does and then acts, while an unknown lane, no flag, --act from -c source, or --act with a --db not named <dir>/operator/operator.db exits 2 and writes nothing; the brief's wake section shows the turns line under an unchanged title.
      decision: spec.md FR-007 to FR-010 and FR-012; docs/decisions.md D-095
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: replace
      assertion: Without --dry-run or --act, wake.py exits 2, its message names both flags, and it writes nothing; every other assertion in the module is unchanged.
      decision: spec.md FR-010; docs/decisions.md D-095
    - path: tests/test_280_us2_a_change_becomes_an_event.py
      status: existing
      disposition: preserve
      assertion: Classification, targets and event identity are unchanged, because wake() is unchanged.
      decision: spec.md FR-010
    preserved_behavior:
    - wake() and CliSources are unchanged, and the commands a wake runs are exactly those spec 280's US1 test lists.
    - --dry-run and wake-current.sh without ERGANE_OPERATOR_LANES behave as before.
    - US1's and US2's test modules pass unedited.
    checks:
      development:
      - uv run pytest -q tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_280_us2_a_change_becomes_an_event.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; lanes are enabled one at a time on Bryan''s word, deadline first, by setting ERGANE_OPERATOR_LANES for the installed service, after the trap 8 turn and the trap 12 account measurement.'
    writes:
    - operator/turns.py
    - operator/wake.py
    - operator/wake-current.sh
    - operator/session-brief.py
    - operator/README.md
    - tests/test_280_us1_a_wake_records_the_floor.py
    - tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
    - specs/282-the-operator-acts-in-bounded-turns/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: new
      disposition: add
      assertion: due_rows returns a pending unexpired row only when an epic_completed, node_merged or landing_tip_moved event from a wake later than the row's creation meets its when, and never for another form; with the queue lane an expired pending row is expired through rows.py expire and starts nothing, a due row with an active grant is claimed and starts an ordinary turn whose prompt holds the exact act.py run-row command with the claim's name and which counts against the ordinary caps and ceiling, a due row whose grant is not active or whose requires fails is not claimed and keeps its state with its hold recorded, a claimed row whose daemon-turn claim lapsed unfinished with no ran marker is due again and is retried once, then finished failed as turn ended without run-row, a claimed row with a ran marker is finished failed and never retried, a claim taken outside a daemon turn is never retried, and a claimed row past its expiry with a lapsed claim is finished failed as expired while claimed, and without the queue lane nothing starts and the brief labels the row due through its one read-only connection, agreeing with due_rows on pending rows over the same fixtures; rows.py expire refuses a row that is not pending or not past its expiry; a pending row with an unknown when form is held as unreadable and never claimed, and gets no label in the brief.
      decision: spec.md FR-011; docs/decisions.md D-095
    preserved_behavior:
    - rows.py's other verbs, their exit statuses and their away-log lines are unchanged, and spec 281's test modules pass with no edit from this story.
    - US3's lanes, caps, ceiling and retries are unchanged, and its test module passes unedited.
    checks:
      development:
      - uv run pytest -q tests/test_282_us4_a_queued_action_runs_once.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the queue lane runs nothing until Bryan lands run_granted_queued_row in bounds.yaml.'
    writes:
    - operator/turns.py
    - operator/rows.py
    - operator/session-brief.py
    - operator/README.md
    - tests/test_282_us4_a_queued_action_runs_once.py
    - specs/282-the-operator-acts-in-bounded-turns/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
