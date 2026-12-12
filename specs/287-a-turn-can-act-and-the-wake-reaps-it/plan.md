# Plan: A turn can act, and the wake reaps it

## Reviewed source

Drafted at `3fd56b36f541dc2e646ec553f699fc3c693f9152` on `ergane-buildout`
(#1004, spec 285 marked landed). Recheck every anchor by symbol at your
assignment base. The line numbers are hints.

- `operator/turns.py:234` — `TurnWake.reap`. Its first lines run
  `systemctl --user is-active <unit>`, raise on any exit but 0 and 3
  (`operator/turns.py:237`), and skip a unit that prints `active` or
  `activating` (`operator/turns.py:239`).
- `operator/turns.py:428` — `TurnWake.start_turn`. It renders
  `operator/turn-settings.json` with `{tree}`, `{checkout}` and `{ops}` into
  `<ops>/turns/<turn_id>/settings.json` (`operator/turns.py:447`), and passes
  the deployed tree's own `operator/turn.md` to `--append-system-prompt-file`
  (`operator/turns.py:475`).
- `operator/turns.py:490` — `act_on`, which reaps before it starts anything.
- `operator/wake.py:570` — `main`. An error from `act_on` prints
  `wake: cannot act: <error>` and returns 6 (`operator/wake.py:614`).
- `operator/act.py:69` — `parser`, with the verbs `press`, `answer`, `run-row`,
  `defer`, `status`, `pending` and `show`.
- `operator/rows.py:270` — `parser`. `ask` takes `--id`, `--by` and `--question`;
  `work` takes `--id`, `--by`, `--what`, `--where` and `--next`; `close-work`
  takes `--id`, `--by` and `--state` (`done` or `dropped`).
- `operator/rows.py:29`, `ID_PATTERN`: `^[a-z0-9][a-z0-9_.-]{0,63}$`, which
  every `--id` must match: a lowercase letter or digit first, then up to 63
  lowercase letters, digits, `_`, `.` or `-`. `act.py`'s `row_identifier`
  (`operator/act.py:63`) holds `run-row`'s and `defer`'s id to the same
  pattern.
- `operator/turn.md`, 34 lines, 1,578 characters. It names every verb bare.
- `operator/turn-settings.json`. Every `Bash` allow rule is
  `Bash(python3 -I {tree}/operator/<act.py or rows.py> <verb> *)`.
- `operator/systemd/ergane-operator-wake.service:6`, `RuntimeMaxSec=90`.
- `operator/README.md:397`, the README's last line: "and systemd stops a wake
  after 90 seconds (`RuntimeMaxSec=90`)."
- `operator/README.md:89` — before any lane is enabled, the Operator runs the
  real-turn release check. `operator/README.md:377`, the unit copy, reads
  `origin/ergane-buildout` with `git show`.
- `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:28` — `Rig`. Its
  runner answers `systemctl` with exit 0 for an active unit and exit 3 for any
  other (`tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:86`).
- `tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:226` — `test_the_unit_uses_the_declared_command_and_rendered_settings`,
  whose argv assertion names `str(REPO / "operator/turn.md")`
  (`tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py:247`).
- `tests/test_282_us2_a_turns_tools_are_closed.py:95` — `test_the_prompt_carries_the_seven_points_in_order_within_6000_characters`.
- `tests/test_282_us2_a_turns_tools_are_closed.py:27` — `test_the_template_renders_as_json`,
  which pins the allow list as a set and a count.
- `tests/test_280_us3_the_brief_shows_the_wake.py:230` — `test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes`,
  which asserts `runtimemaxsec == "90"`
  (`tests/test_280_us3_the_brief_shows_the_wake.py:235`).
- `tests/test_218_profile_validator.py:18`, `EXPECTED_CORPUS_SIZE = 255`.

## Measured facts

Measured on tharpebox on 2026-12-11. Nothing below was changed to measure it.

- **systemd.** `systemctl --version` is `systemd 259 (259.9-0ubuntu0.1)`.
- **Exit 4 for an unloaded unit.** `systemctl --user is-active spec287-probe-no-such-unit.service`
  printed `inactive` and exited 4. `systemctl(1)`'s exit status table gives 3
  as "unit is not active" and 4 as "no such unit".
  `/usr/share/doc/systemd/NEWS.gz`, under "CHANGES WITH 253", says that
  `is-active`, `is-enabled` and `is-failed` now return 4 for unknown units,
  where they returned 1 or 3.
- **Turn units are unloaded.** `start_turn` starts each turn with
  `systemd-run --user --quiet --collect`. With `--collect`, systemd unloads the
  unit once it ends, so on this host a finished turn's `is-active` exits 4.
- **The wake's journal.** `journalctl --user -u ergane-operator-wake.service`
  shows the turn 1 wake finishing at 10:54 AM CST, then from 10:56 AM on each
  run with a lane: `wake: cannot act: systemctl is-active exit 4:` and
  `status=6/NOTCONFIGURED`. On a daemon-reload at 6:36 PM it logged
  `ergane-operator-wake.service: RuntimeMaxSec= has no effect in combination with Type=oneshot. Ignoring.`
- **systemd.service(5).** `RuntimeMaxSec=` "does not have any effect on
  Type=oneshot services"; the page points to `TimeoutStartSec=` to limit their
  activation. `TimeoutStartSec=` is disabled by default for `Type=oneshot`.
  When it expires, `TimeoutStartFailureMode=` defaults to `terminate`: systemd
  sends `SIGTERM`, then kills what is left after `TimeoutStopSec=`.
- **systemd-run(1).** `--service-type=` defaults to `simple`. `start_turn`
  passes no type, so a turn's `RuntimeMaxSec` (600 or 1800) holds.
- **Turn 1's files.** `~/ergane-ops/turns/1/settings.json` allows, for example,
  `Bash(python3 -I /home/tharpeboxadmin/.local/state/ergane/supervision/deployments/6dd8847f/tree/operator/act.py show *)`.
  `result.json` has `is_error` false, `num_turns` 24, `total_cost_usd` 0.85 and
  11 `permission_denials`, listed in `spec.md`. `stderr.txt` is empty.
- **Turn 1's row**, read with `?mode=ro` from `~/ergane-ops/operator/operator.db`:
  turn 1, lane `ordinary`, outcome `running`, `ended_at` NULL, unit
  `ergane-operator-turn-1-956ffa98`. It claimed the `question_new` event for
  question `81a6f423ecff` (285 US6) as `daemon turn 1`. The claim has no
  outcome, and its lease ran out at 17:29 UTC.
- **Turn 1's question.** The verification store, read with `?mode=ro`, holds
  `81a6f423ecff` as `ANSWERED`, resolved at 16:56 UTC, two minutes after the
  turn started.
- **Claude Code's Bash rules**, from the permissions page,
  `https://code.claude.com/docs/en/permissions`, read on 2026-12-11:
  - a rule is matched against the command text Claude writes, as written up to
    its first `*`;
  - a `*` at the end, after a space, also matches the bare command, so
    `Bash(ls *)` matches `ls` as well as `ls -la`, when it is the rule's only
    wildcard;
  - a compound command is split on `&&`, `||`, `;`, `|`, `|&`, `&` and newlines,
    and every part must be allowed;
  - a rule does not match the same program run another way, such as by another
    path.

  So `act.py pending`, with no argument after it, is matched by its rule.

## The spec's pull request

The pull request that lands this trio, not any story:
- moves `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`) from
  255 to 256;
- records no decision. These fixes make the code do what spec 282 and D-095
  already decided. D-095 says one real turn proves the allowlist; US2's release
  check makes that same turn also run the allowed read verbs, and `ask`,
  `work`, `close-work` and `defer` against a scratch ops directory.

## Dispatch

Two stories. The preferred change is 65,536 bytes, and the refusal is above
98,304 (`diff_refusal_bytes` in `ergane.yaml`). The estimates are code, tests
and evidence, set against landed stories measured with
`git show --format= <sha> | wc -c`: 284 US1 13,303 bytes (one assertion and
12,561 bytes of evidence); 282 US2 32,625 bytes (it wrote `turn-settings.json`,
`turn.md` and a 300-line test).

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 exit 4 and the start timeout | 10 to 16 KB | 284 US1, plus a test module of about 5 KB |
| US2 the rendered `turn.md` | 18 to 26 KB | 282 US2, less its rows, brief and README work |

US2's `turn.md` is rewritten whole, about 5 KB of diff counting removed lines.
Its test module is about 8 KB.

US1 and US2 both write `operator/turns.py`, in different methods. US2 starts
once US1 is merged.

## US1 design

**The reap.** In `TurnWake.reap`, the check becomes:

```python
            status = self.runner(["systemctl", "--user", "is-active", turn["unit"]], timeout=15)
            if status.returncode not in (0, 3, 4):
                raise RuntimeError(f"systemctl is-active exit {status.returncode}: {status.stderr.strip()}")
            # Exit 4 is "no such unit" (systemctl(1); systemd 253 and later). A turn's
            # unit runs with --collect, so systemd unloads it once the turn ends.
            if status.returncode != 4 and status.stdout.strip() in ("active", "activating"):
                continue
```

Everything after it is unchanged. An exit-4 turn goes on exactly as an exit-3
one does: the 5-minute rule for a `starting` row, the result, the transcript,
the claim and the row's update.

**The wake service.** In `operator/systemd/ergane-operator-wake.service`,
`RuntimeMaxSec=90` becomes `TimeoutStartSec=90`. Nothing else in the file or
the timer changes.

**The README.** Its last sentence becomes:

> The service takes one lock under `flock -n`, so two wakes never run at once,
> and systemd stops a wake after 90 seconds (`TimeoutStartSec=90`). A oneshot
> service ignores `RuntimeMaxSec`, so the wake's limit is its start timeout.

**The test module**, `tests/test_287_us1_the_wake_reaps_a_collected_turn.py`.
It subclasses 282 US3's `Rig` (trap 3). The subclass answers
`systemctl --user is-active <unit>` with exit 0 and `active` for an active unit,
and otherwise with exit 4 and its `collected` text, `inactive` by default. It
can also be set to answer one exit for every unit, for US1-S3.

- **US1-S1.** Record a `question_new` event of class `needs_judgment`, and act
  with the `judgment` lane, so an ordinary turn starts. Resolve its question as
  `ANSWERED`. Stop the turn with a result holding `is_error` false, its
  `session_id` and 11 `permission_denials`. Lapse its claim. Act with no lanes.
  Assert the row's `ended_at`, outcome `done` and `denials` 11, and that the
  claim's outcome starts with `done` and its `finish` call passed
  `--by daemon turn <turn_id>`.
- **US1-S2.** Stop a `running` turn with no result, with `collected` set to
  `inactive` and then to `""`. Assert `killed` and an unfinished claim. Use a
  separate event, or a separate rig, for the `inactive` case and the `""`
  case: on one shared event the second turn is either blocked by the first
  claim's live lease or, once that lease lapses, ends with the claim finished
  `failed` after 2 attempts. Then
  insert a `starting` row with SQL, started 6 minutes before `now`, with a unit
  the runner has never seen, and assert `killed` with the note
  `never started`.
- **US1-S3.** Answer exit 1 with stderr `fixture bus error` for every
  unit. Assert that `act_on` raises a `RuntimeError` matching
  `systemctl is-active exit 1`, and that the row is still `running` with no
  `ended_at`. Answer exit 0 and `active`, and assert the row stays `running`.
- **US1-S4.** Parse the service with `configparser.ConfigParser(interpolation=None)`,
  as 280's test does. Assert `type` `oneshot`, `timeoutstartsec` `90`, the
  same `execstart`, and no `runtimemaxsec`. Assert that the README holds the
  Python strings `"(`TimeoutStartSec=90`)"` and `"ignores `RuntimeMaxSec`"`,
  each written with its inner backticks, and does not hold
  `"(`RuntimeMaxSec=90`)"`.

## US2 design

**Rendering `turn.md`.** In `TurnWake.start_turn`, the settings stay rendered
exactly as 282 renders them. `turn.md` gets a render of its own, added right
after `settings.write_text(...)`, with the same three replacements from the
same values:

```python
        prompt_file = directory / "turn.md"
        text = (self.tree / "operator/turn.md").read_text()
        for name, value in (("tree", self.tree), ("checkout", self.checkout), ("ops", self.ops)):
            text = text.replace("{" + name + "}", str(value))
        prompt_file.write_text(text)
```

The two do not share a `render`: draft spec 286's US5 (its T031) renders the
settings' placeholders inside the parsed template's strings, never in its raw
text, while `turn.md` is plain text. Each keeps its own rendering, so 286
changes the settings' without touching `turn.md`'s.

The argv's `--append-system-prompt-file` element becomes
`str(prompt_file)`. Every other element stays as it is. The rendered file sits
beside `settings.json` under `<ops>/turns/<turn_id>/`, never under
`<ops>/operator/` (282 trap 7). The turn may read it: its settings allow reads
of `<ops>/turns/**`.

**Why render it.** The allowlist names the deployed tree's absolute path, and
that path changes with every worker version. A fixed `turn.md` cannot name it,
and turn 1 shows that a turn left to find it guesses. Rendering `turn.md` the
way the settings are rendered puts the same path in both, from the same
values. The allowlist stays as it is. A rule for a bare or relative form would
let a turn run the checkout's copy of `act.py`, whatever branch the checkout is
on, or another interpreter.

**The template.** `operator/turn.md` becomes, word for word:

```markdown
You are an Ergane operator turn, started by the wake for one event, with
nobody watching.

You act on the floor only through `act.py`. You record asks with the `ask`
command, and half-done work with the `work` command (close it with the
`close-work` command). Act only through the allowed commands. Everything else
is denied. A denial means you stop and record an ask, not that you try another
way.

**The allowed commands.** Run each one exactly as it is written here: first
`python3 -I`, then the full path shown, then the verb. Replace each `<...>`
with its value, keep the quotes, and add nothing before or after it. Any other
form is denied, so do not try one: a relative path, `uv run`, another
interpreter, the script's name alone, or two commands on one line.

- show: `python3 -I {tree}/operator/act.py show <id>`
- pending: `python3 -I {tree}/operator/act.py pending`
- status: `python3 -I {tree}/operator/act.py status <epic_id>`
- press: `python3 -I {tree}/operator/act.py press <id> RETRY --by "<your name>"`
- press: `python3 -I {tree}/operator/act.py press <id> KILL --by "<your name>"`
- answer: `python3 -I {tree}/operator/act.py answer <id> "<answer>" --by "<your name>"`
- defer: `python3 -I {tree}/operator/act.py defer <id> --reason "<ask_id>" --by "<your name>"`
- run-row: `python3 -I {tree}/operator/act.py run-row <queue_id> --by "<your name>"`
- ask: `python3 -I {tree}/operator/rows.py ask --id <ask_id> --question "<question>" --by "<your name>"`
- work: `python3 -I {tree}/operator/rows.py work --id <work_id> --what "<what>" --where "<where>" --next "<next>" --by "<your name>"`
- close-work: `python3 -I {tree}/operator/rows.py close-work --id <work_id> --state done --by "<your name>"`
- close-work: `python3 -I {tree}/operator/rows.py close-work --id <work_id> --state dropped --by "<your name>"`

`<your name>` is the name after `Claimed as:` in your prompt, such as
`daemon turn 7`. `<id>` is the 12-character escalation or question id your
prompt or the `pending` command shows, and `<epic_id>` is the epic the `show`
command prints. You choose `<ask_id>` and `<work_id>`: lowercase letters,
digits, `.`, `_` and `-`, starting with a letter or digit, at most 64
characters. The text you put inside double quotes is plain words, with no
backtick, no `$`, no double quote and no line break.

**A deadline turn presses or answers first, and reasons after.**
- For an escalation, run the `show` command, then the `press` command with
  `RETRY` if it is offered, else with `KILL`.
- For a question near expiry, answer it with the `answer` command if it is
  about what the spec means. If it asks to widen scope, record an ask with the
  `ask` command, then run the `defer` command for the question with the ask id
  as its reason, so the wake knows the turn handled it.

**An ordinary turn** reads what it needs with the `status`, `pending` and
`show` commands. It does what the bounds allow. For anything beyond the
bounds, record an ask with the `ask` command, then run the `defer` command for
your event, with the ask id as its reason.

You never record a grant. Grants come only from Bryan's words in a session
he is in.

The wake claimed your event or queued row before starting you, under the
name in your prompt. Run a queued row with the `run-row` command, in the
foreground, and wait for it. Do not claim anything else.

Stop when your event is handled. Your last message says, in one or two
lines, what you did and what is left.
```

The file is the text inside that fence, with no fence and one final newline.
It is 3,470 characters, with 12 `{tree}`s.

**Free text.** The template keeps free text in double quotes: `"<answer>"`,
`--question "<question>"`, and `--what`, `--where` and `--next` as `"<…>"`.
Bryan chose a plain-words rule on 2026-12-11 (Bryan's answers, 5), so the
paragraph after the list ends with one sentence: the text inside double
quotes is plain words, with no backtick, no `$`, no double quote and no line
break. Inside double quotes the shell still expands `$` and a backtick, a
double quote ends the text, and Claude Code splits a command at a line break
(Measured facts). US2-S5 also proves the quotes: its `fixture text` holds a
space, so a free-text placeholder without its quotes would not parse.

**The length bound.** The bound is 282's 6000 characters, for the template
and for the text a turn is given. The rendered check uses a 128-character tree
path. The wake's tree is the deployed one,
`$HOME/.local/state/ergane/supervision/deployments/<8 hex>/tree`: 58
characters after `$HOME`, 78 in all on 2026-12-11, where it renders to 4,334.
128 leaves room for a `$HOME` of up to 70 characters. Rendered with it, the
file is 4,934 characters, which leaves 1,066 under the bound. For 286's
re-anchor: its two `turn.md` sentences add about 452 characters as 286 words
them. They must name their two commands by verb, as "the `ask` command" and
"the `defer` command", and add no full command outside the list, because
US2-S3 counts exactly 12. That costs about 9 more characters and leaves
about 605.

The prose names each command by its verb in its own code span (`show`,
`press`), never as `act.py show`. A full command appears only in the list, so
there is one place to copy it from.

**The 282 US2 phrases.** In
`test_the_prompt_carries_the_seven_points_in_order_within_6000_characters`,
these six phrases are replaced. The seven points, their order, the 6000 limit
and the other seven phrases stay.

| Was | Becomes |
| --- | --- |
| ``half-done work with `rows.py work` `` | ``half-done work with the `work` command`` |
| ``run `act.py show`, then `act.py press` with `RETRY` if it is offered, else `KILL`.`` | ``run the `show` command, then the `press` command with `RETRY` if it is offered, else with `KILL`.`` |
| ``answer it through `act.py answer` if it is about what the spec means.`` | ``answer it with the `answer` command if it is about what the spec means.`` |
| `act.py defer <question_id> --reason "<the ask id>"` | `act.py defer <id> --reason "<ask_id>" --by "<your name>"` |
| ``For anything beyond the bounds, record an ask with `rows.py ask`, then run `act.py defer` `` | ``For anything beyond the bounds, record an ask with the `ask` command, then run the `defer` command`` |
| `act.py run-row <queue_id> --by "<that name>"` | `act.py run-row <queue_id> --by "<your name>"` |

In the test the phrases are Python strings, matched against the file with its
whitespace collapsed, as they are today.

**The 282 US3 argv.** In
`test_the_unit_uses_the_declared_command_and_rendered_settings`, the element
`str(REPO / "operator/turn.md")` becomes `str(directory / "turn.md")`. Nothing
else in that test changes.

**The test module**, `tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py`.
It builds 282 US3's `Rig` (trap 3), records one fresh deadline event, acts with
the `deadline` lane, and reads the started argv, `<ops>/turns/<turn_id>/turn.md`
and `<ops>/turns/<turn_id>/settings.json`. The rig passes `tree=REPO`, so the
commands name this checkout's `operator/act.py` and `operator/rows.py`, and the
parsers come from the same files.

US2-S2 to US2-S4 check `operator/turn.md` as the test renders it, with the
rig's tree, checkout and ops and the three `str.replace` calls: the text
US2-S1 proves the wake writes. So they also run on the unchanged base, where
`start_turn` renders no `turn.md`. T007's control runs them there, on 282's
template: S2 flags 14 bare names, S3 finds 0 commands and S4's sets differ.
That failure shows the checks catch turn 1's bare forms and do not pass
vacuously.

- **US2-S1.** The argv's `--append-system-prompt-file` names
  `<ops>/turns/<turn_id>/turn.md`. The file equals `operator/turn.md` with the
  three `str.replace` calls applied, using the rig's tree, checkout and ops.
  Every other argv element is checked by 282 US3's command test, whose one
  replaced element is the only change to it; do not copy its whole argv here.
- **US2-S2.** Read each script's verbs from its own `parser()`: the `choices`
  of its `argparse._SubParsersAction`. For every match of
  `(act|rows)\.py ([a-z][a-z-]*)` in the rendered text whose second group is a
  verb of that script, the text before it ends with
  `python3 -I <tree>/operator/`.
- **US2-S3.** The commands are the inline code spans that start with
  `python3 -I <tree>/operator/`. There are 12. The model of the rule: every
  `Bash` rule in the rendered settings has the form `Bash(<prefix> *)`, with
  that `*` its only one (assert it), and such a rule matches a command when the
  command equals `<prefix>` or starts with `<prefix>` and a space. Each command
  matches exactly one allow rule and no `Bash` deny rule. With each `<…>`
  placeholder replaced by `X`, a command holds none of `&&`, `||`, `;`, `|`,
  `&`, `$(`, a backtick, `>` or `<`. The five forms of turn 1 in US2-S3, with
  `0123456789ab` as the id, match no allow rule.
- **US2-S4.** The set of (script, verb) pairs the 12 commands use equals the
  set the allow rules name.
- **US2-S5.** Replace each placeholder from the table below, split the command
  with `shlex.split`, and call the script's `parser().parse_args(argv[3:])`. It
  must not raise `SystemExit`. After the replacement no `<` is left.
- **US2-S6.** The template is at most 6000 characters. Rendered with
  `"/" + "t" * 127` as the tree, it is at most 6000 characters ("The length
  bound"). The whitespace-collapsed text holds
  `Run each one exactly as it is written here`,
  `Any other form is denied` and the plain-words sentence, written as one
  Python string with its inner backticks:
  ``The text you put inside double quotes is plain words, with no backtick, no `$`, no double quote and no line break.``
  282 US2's tests prove the settings template unchanged: they pin its allow
  and deny lists as sets and counts.

| Placeholder | Value in the test |
| --- | --- |
| `<id>` | `0123456789ab` |
| `<epic_id>` | `287-fixture` |
| `<queue_id>`, `<ask_id>`, `<work_id>` | `fixture-1` |
| `<your name>` | `daemon turn 1` |
| `<answer>`, `<question>`, `<what>`, `<where>`, `<next>` | `fixture text` |

## Turn 1

No story cleans up turn 1. This is what the code does with it once US1 is
deployed, read from `TurnWake.reap` and the measured rows above:

1. The first wake that runs `act_on` from a tree holding US1 reaps every
   `starting` or `running` row, whatever its lanes. Turn 1's unit was unloaded
   long ago, so `is-active` exits 4, and the turn is not running.
2. Its row is `running`, not `starting`, so the 5-minute rule does not apply.
   Its `result.json` holds `is_error` false.
3. Its event is a `question_new` with no `handled.json`. The store holds the
   question as `ANSWERED`, which is not `EXPIRED`, so the event is handled and
   the outcome is `done`.
4. Its claim has no outcome, so the reap runs `rows.py finish --outcome done`
   as `daemon turn 1`. `finish` checks the holder's name, not the lease, so the
   lapsed lease does not stop it.
5. The row records `ended_at` as that wake's time, not 10:55 AM, with outcome
   `done`, 11 denials and the token counts. The transcript is copied if it is
   still under `~/.claude/projects/`.
6. No new turn starts for the event: its wake is far older than an hour.

Two conditions hold first. The wake runs the current worker version's deployed
tree, so US1 reaches it only after the one redeploy, at or after US2's merge,
that serves both stories. And only a wake run with a lane calls `act_on`; a
`--dry-run` wake reaps nothing, so the row stays `running` until a lane is
enabled again, which comes only after US2's real-turn release check passes.

## Named traps

1. **Rename no test.** A module's hosted timing hint is keyed by its test node
   ids. Where a landed assertion changes, keep the test's name, and add a
   one-line comment saying what it checks since 287. Do not refresh
   `scripts/ci_evidence/hosted-timings.json`. Each story adds a test module, so
   `tests/test_251_balanced_shards.py` may warn about hosted coverage. That is a
   warning, not a failure (D-091). Do not edit it.
2. **Run pytest with the temp-folder recipe.** Leftover pytest folders have
   exhausted `/tmp`'s inodes before. Every development command below already
   runs pytest with `TMPDIR` and `--basetemp` under `.factory-tmp/pytest`, which
   git ignores. A `tmp_path` there is about 90 characters longer than under the
   gate, so no assertion may depend on a fixture path's length. The
   6000-character check renders a made-up 128-character path instead.
3. **Reuse 282 US3's rig, and do not edit it.** Import `Rig`, `NOW` and `stamp`
   from `tests.test_282_us3_the_wake_runs_turns_in_two_lanes`, as
   `tests/test_251_balanced_shards.py` imports from
   `tests.test_220_partition_inventory`. Never import a name that starts with
   `test_`, or pytest collects 282's test again in your module. Do not import
   its `rig` fixture: build `Rig(tmp_path)` after setting `ERGANE_OPS_DIR` to
   `tmp_path` and removing `ERGANE_TURN_DIR`, as that fixture does. To change
   `systemctl`'s answers, subclass `Rig` and override `runner`, passing every
   other argv to the parent's. 282 US3's own module stays unedited by US1; US2
   changes one element in it.
4. **Never touch the real system.** No test runs `systemctl`, `systemd-run`,
   `claude` or `gh`, even read-only. Every call goes through the rig's runner.
   Never open `~/ergane-ops`, the runtime store or `~/.config/systemd`. Every
   path is under `tmp_path`, and the database is at
   `tmp_path / "operator" / "operator.db"` (282 trap 9).
5. **`rows.py` judges a lease against the wall clock.** Make a lease lapse with
   the rig's `lapse`, which sets `claims.lease_until` in the past with SQL. Never
   move `now` to do it.
6. **Change only what the story names in `operator/turns.py`.** US1 changes the
   `is-active` check in `TurnWake.reap`. US2 adds `turn.md`'s own rendering and
   changes one argv element in `TurnWake.start_turn`. Both stories write the
   file, so US2 starts after US1 is merged. Leave the settings' rendering as
   282 has it (spec 286 rewrites it), and the lanes, caps, prompt, claim and
   every other argv element alone.
7. **Three landed assertions change, and only those.** US1 replaces 280's
   `runtimemaxsec` assertion. US2 replaces six phrases in 282 US2's prompt test
   and one argv element in 282 US3's command test. Every other assertion in
   those modules, and every other module of specs 280 to 285, passes unedited.
   If another landed test fails, stop and ask.
8. **The judge sees only the diff (D-037).** Paste the failing control and the
   passing run into the story's evidence file, as `pytest -q` output only, with
   `git status --short`. Do not paste a whole `turn.md` or a whole argv.
9. **Leave the allowlist alone.** `operator/turn-settings.json` is right, and
   282 US2's tests pin its lists exactly. Do not add a rule for a bare, relative
   or `uv run` form, or a wider wildcard: each would let a turn run something
   other than the deployed tree's script under `python3 -I`.
10. **The test's matcher is a model, not Claude Code.** Model only the
    documented rule for `Bash(<prefix> *)`, and assert that every `Bash` rule
    has that shape, so a rule of another shape fails the test instead of being
    matched wrongly. Do not run `claude`. The release check's real turn is the
    proof.
11. **Copy `turn.md` word for word.** 282 US2's phrases and US2's checks read
    its exact text. Keep every command in its own inline code span, one to a
    list item, never in a fenced block.
12. **Keep the service's other lines.** 280's test pins its description, type,
    `ExecStart` and the whole timer. Only `RuntimeMaxSec=90` changes.

## Bryan's answers

**Bryan's decisions of 2026-12-11.** At 7:19 PM he answered the draft's five
open questions. Each answer is his, not the draft's, and is applied where it
names:
1. **Turn 1 reads `done`.** Bryan, 2026-12-11: accepted as drafted. Once
   reaped, turn 1's row is `done` and its claim is finished `done`, though a
   person answered its question two minutes after the turn started: 282's
   reap counts a question as handled when the store resolves it, whoever
   resolved it. The row keeps its 11 denials beside that outcome (Turn 1,
   US1-S1).
2. **The tree's path reaches the turn through `turn.md`.** Bryan, 2026-12-11:
   accepted as drafted. The wake renders the commands, with the tree's path,
   into each turn's `turn.md`, rather than giving the path in each prompt
   (FR-004, US2's design).
3. **Left out on purpose.** Bryan, 2026-12-11: accepted as drafted. A unit
   that is still `deactivating` when the wake reaps it is read as stopped. The
   wake service's description still says "dry-run", since spec 280's test
   pins it. Both are left for a later spec (spec.md, Out of scope).
4. **A wake stopped in the middle of `start_turn`.** Bryan, 2026-12-11:
   accepted as drafted. `TimeoutStartSec=90` is the first limit systemd
   enforces on the wake. A wake it stops after `systemd-run` has started the
   turn's unit, but before `start_turn` marks the row `running`, leaves a
   `starting` row. Once that row is more than 5 minutes old and its unit has
   ended, a later reap records it `killed` with the note `never started`,
   though the turn ran. 282's 5-minute rule stays (US1-S2).
5. **Free text is plain words.** Bryan, 2026-12-11: a plain-words rule, not
   single quotes. Free text stays inside double quotes in `turn.md`, and the
   template says that the text inside them is plain words, with no backtick,
   no `$`, no double quote and no line break (US2's design, "Free text";
   US2-S6; T009 and T011).

## Refinement Record

```yaml
version: 1
reviewed_revision: 3fd56b36f541dc2e646ec553f699fc3c693f9152
stories:
  US1:
    tests:
    - path: tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      status: new
      disposition: add
      assertion: With systemctl is-active answering exit 4 and inactive for a unit that is not active, a running ordinary turn with is_error false, 11 permission denials, its question resolved ANSWERED and its lease lapsed is reaped with ended_at, outcome done and 11 denials, and its claim finished done by daemon turn <turn_id>; a running turn with no result is killed with its claim left unfinished, whether exit 4 prints inactive or nothing; a starting row 6 minutes old whose unit is unknown is killed as never started; exit 1 raises systemctl is-active exit 1 and leaves the row running, and exit 0 active leaves it running; the wake service is oneshot with TimeoutStartSec 90, the same ExecStart and no RuntimeMaxSec, and the README names TimeoutStartSec=90 and says a oneshot service ignores RuntimeMaxSec.
      decision: spec.md FR-001 to FR-003; systemctl(1) and systemd.service(5) of systemd 259
    - path: tests/test_280_us3_the_brief_shows_the_wake.py
      status: existing
      disposition: replace
      assertion: test_the_service_is_a_flocked_oneshot_the_timer_runs_every_two_minutes asserts timeoutstartsec is 90 and that runtimemaxsec is absent, in place of runtimemaxsec 90; its description, type, ExecStart and timer assertions and every other test in the module are unchanged.
      decision: spec.md FR-002; systemd.service(5), which says RuntimeMaxSec has no effect on Type=oneshot
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Every reap, retry, hold and argv assertion passes unedited; a unit answering exit 3 is still reaped, and a turn unit still gets RuntimeMaxSec 600 or 1800 and no service type.
      decision: spec.md FR-001 and FR-002
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: The queued-row reap, its ran marker and its retries are unchanged.
      decision: spec.md FR-001
    preserved_behavior:
    - Every reap path after the is-active check is unchanged, and any exit other than 0, 3 and 4 still stops the wake's acting with exit 6.
    - The wake service's description, type, ExecStart and the timer are unchanged.
    - A turn's transient unit keeps RuntimeMaxSec 600 or 1800.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_287_us1_the_wake_reaps_a_collected_turn.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_280_us3_the_brief_shows_the_wake.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. One redeploy of the worker, at or after US2''s merge, serves both stories (US2 merges after US1), so the current version''s tree carries the fixed reap. After git fetch, copy the landed service unit again and reload, as operator/README.md''s Installing it steps 2 and 3 give it; then systemctl --user show -p TimeoutStartUSec ergane-operator-wake.service prints TimeoutStartUSec=1min 30s, and the daemon-reload logs no RuntimeMaxSec warning. US2''s real-turn release check runs next. Only after it passes, the first wake run with a lane, on Bryan''s word, reaps turn 1 and exits 0: turn 1''s row gets ended_at and an outcome.'
    writes:
    - operator/turns.py
    - operator/systemd/ergane-operator-wake.service
    - operator/README.md
    - tests/test_287_us1_the_wake_reaps_a_collected_turn.py
    - tests/test_280_us3_the_brief_shows_the_wake.py
    - specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: operator/turns.py
      other_spec: 287-a-turn-can-act-and-the-wake-reaps-it
      other_story: US2
      disposition: merge_order
      reason: US2 changes TurnWake.start_turn in the same file after US1's change to TurnWake.reap is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: new
      disposition: add
      assertion: The started argv appends <ops>/turns/<turn_id>/turn.md, which is operator/turn.md with tree, checkout and ops replaced by the settings' paths, and every other argv element is unchanged; every act.py or rows.py verb in it directly follows python3 -I <tree>/operator/; each of its 12 commands matches exactly one allow rule and no deny rule of the rendered settings under the documented Bash(<prefix> *) rule, whose shape every Bash rule is asserted to have, and holds no shell operator, while turn 1's five bare and relative forms match no allow rule; the commands use exactly the allowed act.py and rows.py verbs; each command with its placeholders filled from the plan's table parses under its script's own parser, and an unknown placeholder fails; the template and its rendering with a 128-character tree path are at most 6000 characters, and it says to run each command exactly as written, that any other form is denied, and that the text inside double quotes is plain words, with no backtick, no $, no double quote and no line break.
      decision: spec.md FR-004 to FR-006; docs/decisions.md D-095; Bryan's plain-words rule of 2026-12-11 (plan.md, Bryan's answers, 5)
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: replace
      assertion: test_the_prompt_carries_the_seven_points_in_order_within_6000_characters checks the six phrases plan.md lists in their new wording, which name each command by its verb or in its whole form, in place of the bare forms; its seven points, their order, the 6000 limit, its other seven phrases and every other test in the module, the template's exact allow and deny lists included, are unchanged.
      decision: spec.md FR-005 and FR-006
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: replace
      assertion: test_the_unit_uses_the_declared_command_and_rendered_settings expects --append-system-prompt-file to name <ops>/turns/<turn_id>/turn.md in place of the deployed tree's operator/turn.md; every other argv element, its other assertions and every other test in the module are unchanged.
      decision: spec.md FR-004
    - path: tests/test_282_us4_a_queued_action_runs_once.py
      status: existing
      disposition: preserve
      assertion: A queued row's prompt still carries the whole python3 -I <tree>/operator/act.py run-row command.
      decision: spec.md FR-005
    preserved_behavior:
    - operator/turn-settings.json, its allow and deny lists and its hook are unchanged.
    - start_turn renders the settings exactly as 282 does; turn.md has its own rendering.
    - The turn's prompt, model, effort, permission flags, settings, MCP flags, limits and unit are unchanged.
    - act.py and rows.py are unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py tests/test_282_us4_a_queued_action_runs_once.py tests/test_287_us1_the_wake_reaps_a_collected_turn.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. After the one redeploy at or after US2''s merge (US1''s release step), and before any lane is enabled again, run spec 282''s trap 8 real turn against a scratch ops directory. Before any lane is on the wake renders nothing, so the Operator renders operator/turn-settings.json and operator/turn.md from the deployed tree with start_turn''s three replacements, {tree} the deployed tree, {checkout} the checkout and {ops} the scratch ops directory, and runs the turn with ERGANE_OPS_DIR set to that directory and ERGANE_TURN_DIR to a turn directory inside it. Add to trap 8: the turn runs the show, pending and status commands, and the ask, work, close-work and defer commands, each exactly as the rendered turn.md gives them and each against the scratch ops directory, and its result.json lists no permission denial for any of them, while each denial trap 8 lists still holds. US1''s first wake run with a lane, which reaps turn 1, runs only after this check passes.'
    writes:
    - operator/turns.py
    - operator/turn.md
    - tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
    - tests/test_282_us2_a_turns_tools_are_closed.py
    - tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
    - specs/287-a-turn-can-act-and-the-wake-reaps-it/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
