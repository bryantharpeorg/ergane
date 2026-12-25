# Plan: An automatic turn retries a story once

## Reviewed source

Reviewed at `e4446cbd349e2d661949fd20308734cbf3412d54` on `ergane-buildout`. The symbol
governs and the line is a hint (constitution Principle X).

- `operator/act.py:425` — `press_choice` gives the one choice a turn may press: `RETRY` when the page offers it, else `KILL`. It stays as it is.
- `operator/act.py:460` — `floor_action` runs a press. It checks the page, then the choice, then the landed bounds, and then runs `ergane build resolve`.
- `operator/act.py:514` — `defer` refuses a page that the turn may press.
- `operator/act.py:164` — `read_db` opens a store read-only. `operator/act.py:209` — `read_json` runs a command, and raises `Refused` when it fails or its output is not JSON.
- `operator/act.py:216` — `epic_status` shows how a `temporal` command is built here, and that an epic's workflow id is `epic-` and its epic id.
- `operator/turn.md` holds a turn's instructions. `operator/README.md` has a section "Turns".
- `factory/verify/ladder.py:225` — `next_action` counts each answered page as one more attempt, which is why the next page offers `RETRY` again.
- `factory/workgraph/workflow.py:4957` — `_hold_for_the_judge` raises the pages of a judge that is down: `RETRY` is the silent answer three times, then `PAUSE_EPIC`.
- In `factory/verify/store.py`, `_SCHEMA_DDL` declares both tables. The column `judge_unavailable` of `verification_results` is 1 when the judge could not score the attempt.

A throwaway prototype changed about 60 lines of `operator/act.py`. With it every scenario
passed, and so did all 43 test modules of the operator scripts. It was replayed over the 18
pages in the live store that offered `RETRY`, with each epic's start worked out from its
first result. It refused the last four of epic 317's five and no other page. One other story
had two `RETRY`s: it had passed and waited to land, so the rule presses both.

## Design

**One helper in `operator/act.py`.** It takes the arguments, the page's row and the
runner, and says whether the story has had its `RETRY`:

1. Read from the store the `resolved_at` of every page of this epic and story whose
   `resolution` is `RETRY`. If there is none, the answer is no, and nothing else is read.
2. Read the epic's start: `temporal workflow describe` for `epic-<epic_id>` in namespace
   `factory` with `-o json`, through `read_json`. The start is
   `workflowExecutionInfo.startTime`.
3. If the latest `RETRY` is older than the start, the answer is no.
4. Take the row of `verification_results` for this epic and story with the latest
   `finished_at`, among those that finished at or after the start. If there is none, the
   answer is yes.
5. The answer is no in two cases, and otherwise yes:
   - the row has `judge_unavailable` 1, and the page's `default_choice` is `RETRY` or
     `PAUSE_EPIC`;
   - the row's `verdict` is `PASS`, the page's `default_choice` is empty or `KILL`, and the
     page's `sent_at` is ten minutes or more after the latest `RETRY`. Keep the ten minutes
     in a constant with a name.

Compare the times as aware datetimes. Temporal writes nine digits after the second, and
`datetime.fromisoformat` reads that. A start that cannot be read or is missing, and a time that is
not a timestamp or has no zone, raises `Refused` with this text: `cannot tell whether this story has
had its one RETRY, so the page is Bryan's: record an ask and defer`.

**`floor_action`** asks the helper after the choice check and before `require_bound`, and
only when the choice is `RETRY`. The refusal reads: `this story has had its one RETRY, so
the page is Bryan's: record an ask and defer`.

**`defer`** asks the same helper when `press_choice` gives `RETRY`. When the answer is yes,
or the helper raised `Refused`, it records the deferral and reads no bounds. When the
answer is no, it goes on as today.

**`operator/turn.md`.** In the paragraph on deadline turns, add to the first bullet, after
"else with `KILL`.":

> If act.py says the page is Bryan's, do not press `KILL`: record an ask, run the `defer`
> command with the ask id as its reason, and stop.

**`operator/README.md`.** In the section "Turns", add a paragraph after the one that ends
"not only that its denied ones are blocked.":

> Whatever the bounds allow, a story gets one RETRY from `act.py press` in each run of its
> epic, and a RETRY that a person pressed counts. It gets another one only while it waits for
> something outside itself. Either its newest attempt waits for a judge that is down, or that
> attempt passed, the page would end the story if nobody answered, and the page came at least
> ten minutes after the last RETRY. On any other page the turn records an ask and defers, and
> the page stays open for Bryan until it expires.

### Every page, and what a turn does once the story has had its RETRY

| Page | Silent answer | Newest result | What `RETRY` starts | The turn |
| --- | --- | --- | --- | --- |
| the attempts are used up | `KILL` | failed | a builder | leaves it |
| the gates cannot start, or the agent's login is dead | `PAUSE_EPIC` | failed | a builder | leaves it |
| the account's usage window is spent | `PAUSE_EPIC` | an older one, or none | a builder | leaves it |
| the judge is down | `RETRY` three times, then `PAUSE_EPIC` | waits for its judge | the judge | presses |
| the attempts are used up while the judge is down, in an epic that does not hold for it | `KILL` | waits for its judge | a builder | leaves it |
| GitHub does not answer for 30 minutes, or the queue stands still for two hours | `KILL` | passed | the same wait | presses. When GitHub comes back after more than two hours, a page about the queue can follow the last `RETRY` within ten minutes, and that one is left |
| the queue took the pull request out, for example for a conflict | `KILL` | passed | the same request, with no limit | presses, but leaves one that comes back within ten minutes |
| the queue rejected the pull request, and the repair passed | `KILL` | passed | a repair or the same tree again | the same |
| the branch on GitHub is not the expected one | `KILL` | passed | a push, at most once | the same |
| the queue rejected the pull request, and the repair failed | `KILL` | failed | a repair | leaves it |
| the repair of a rejected pull request could not run | `PAUSE_EPIC` | passed | the repair | leaves it |
| any page that does not offer `RETRY` | `KILL` | any | not offered | presses `KILL`, as today |

When a page's silent answer is `PAUSE_EPIC`, leaving it keeps the story's work, but the epic
stops until Bryan acts.

### Still pressed (US1-S5)

The page was sent an hour after the last `RETRY`, except where the table says otherwise.

| Silent answer | The story's results in this run, oldest first |
| --- | --- |
| `RETRY` | one waits for its judge |
| `RETRY` | one waits for its judge, and the page came two minutes after the last `RETRY` |
| `PAUSE_EPIC` | one waits for its judge |
| `RETRY` | one failed after the last `RETRY`, then one waits for its judge |
| empty | one passed |
| `KILL` | one passed |
| empty | one passed, and the page came exactly ten minutes after the last `RETRY` |
| empty | one failed, then one passed |
| empty | one passed, and another story's failed later |

### Left to Bryan (US1-S6)

The page was sent an hour after the last `RETRY`, except where the table says otherwise.

| Silent answer | The story's results in this run, oldest first |
| --- | --- |
| empty | none |
| `RETRY` | one failed |
| `PAUSE_EPIC` | one failed |
| `PAUSE_EPIC` | none |
| `PAUSE_EPIC` | one passed |
| empty | one passed, and the page came 9 minutes 59 seconds after the last `RETRY` |
| empty | one passed, then one failed |
| `PAUSE_EPIC` | one waits for its judge, then one failed |
| empty | one waits for its judge |
| empty | none, and one of an earlier run that passed |
| `PAUSE_EPIC` | none, and one of an earlier run that waits for its judge |

### Epic 317's pages (US1-S4)

| Page sent | Answered `RETRY` | The attempt after it failed |
| --- | --- | --- |
| 2026-12-24T22:40:59Z | 2026-12-24T22:41:24Z | 2026-12-24T23:00:01Z |
| 2026-12-24T23:00:01Z | 2026-12-24T23:00:55Z | 2026-12-24T23:20:24Z |
| 2026-12-24T23:20:24Z | 2026-12-24T23:22:34Z | 2026-12-24T23:42:11Z |
| 2026-12-24T23:42:11Z | 2026-12-24T23:44:14Z | 2026-12-25T00:06:08Z |
| 2026-12-25T00:06:08Z | 2026-12-25T00:07:32Z | the attempt passed |

The epic started at `2026-12-24T21:16:44.349201055Z`. Attempts 1 to 4 failed before the
first page, the last of them at `2026-12-24T22:40:58Z`. No page had a `default_choice`.

## Traps

1. **A held attempt has a `FAIL` row.** The factory records the attempt before it pages
   about a judge that is down (`factory/workgraph/workflow.py:4875`, in `_verify`), and
   records it again after each new try. The row says `FAIL` and `judge_unavailable` 1. Read
   the flag before the verdict, or a story that waits for its judge is given up.
2. **An empty `default_choice` means `KILL`.** Most pages have none.
3. **Read the start only when there is a `RETRY` to date.**
   `tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py` pins the
   exact commands of a press, and one more read fails it.
4. **Never fall back to `KILL`.** Leave `press_choice` alone. Its answer also decides what
   the refusal says and which bound is asked for.
5. **`defer` and `press` must agree.** If a turn may neither press nor defer a page, the
   wake counts the page as not handled and starts a second turn on it.
6. **Two documents are pinned word by word.** Leave every existing sentence of `turn.md` as
   it is, because `tests/test_282_us2_a_turns_tools_are_closed.py`,
   `tests/test_286_us5_turns_run_in_their_repository.py` and
   `tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py` read them. The last of
   these also reads a run of README sentences in order, so put nothing between them. With a
   long path filled in, `turn.md` has about 80 of its 6000 characters left once the text
   above is added, so use that text as it is.
7. **Do not touch `operator/bounds.yaml`.** The output check refuses a diff that does.
8. **The scripts stand alone.** They run under `python3 -I`: standard library only, and no
   script in `operator/` imports another.
9. **The shared rig answers `workflow describe` as "query".** `Recorder.kind` in
   `tests/test_282_us1_a_turn_acts_through_one_script.py` does not know the word, so set
   `rig.runner.responses["query"]` to the start you want. Its one page has the times `x`
   and an empty `default_choice`, so give it and your own rows real times.
10. **A refusal can be right for the wrong reason.** In each refused case also assert that
    the runner saw no `ergane` command, and check the words of the refusal. The unchanged
    code must fail scenarios 2, 3, 4, 6, 8 and 10, and pass 1, 5, 7 and 9.
11. **Run the development command, not the whole suite.** The factory runs the declared
    gates after you stop. Do not run `ergane`, `temporal`, `claude` or `codex` at any point.
12. **The judge sees only the diff and the gate results.** Each scenario is proved by a test
    in the diff. Name each test after its scenario, for example `test_us1_s2_...`.

The story is about 60 lines of code, 15 lines of text and one test module: 15 to 25 KB with
evidence. If it passes 45 KB, stop and ask rather than trimming.

## Operator's part

The PR that sets this spec to `ready` adds a decision to `docs/decisions.md` under the next
free number, with Bryan as its source. It says that an automatic turn gives a story one
`RETRY` in each run of its epic, in which two cases it gives more, and that any other page is
Bryan's. The story does not edit `docs/decisions.md`.

## Refinement Record

```yaml
version: 1
reviewed_revision: e4446cbd349e2d661949fd20308734cbf3412d54
stories:
  US1:
    tests:
    - path: tests/test_320_us1_a_turn_retries_a_story_once.py
      status: new
      disposition: add
      assertion: The first RETRY of a story goes through and reads no start; a later one is refused with no ergane command and can be deferred, also over epic 317's recorded times; a story whose newest attempt waits for its judge, or passed and waits to land, is retried again, and every other row of the plan's tables is left; answers of other stories, other epics, other kinds and earlier runs do not count; an unreadable start refuses the press and accepts the deferral; a KILL-only page is pressed as before; turn.md and README.md state the rule.
      decision: spec.md FR-001 to FR-007
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: A press validates its choice against what the page offers, and defer refuses a page the turn may press.
      decision: spec.md FR-004, FR-005
    - path: tests/test_282_us2_a_turns_tools_are_closed.py
      status: existing
      disposition: preserve
      assertion: turn.md carries its points in order within 6000 characters.
      decision: spec.md FR-007
    - path: tests/test_286_us5_turns_run_in_their_repository.py
      status: existing
      disposition: preserve
      assertion: turn.md keeps the three sentences on whose bounds bind a turn.
      decision: spec.md FR-007
    - path: tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
      status: existing
      disposition: preserve
      assertion: The operator scripts ship in the package and run without a checkout.
      decision: spec.md FR-001
    - path: tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py
      status: existing
      disposition: preserve
      assertion: Every command turn.md names is one the turn is allowed to run.
      decision: spec.md FR-007
    - path: tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py
      status: existing
      disposition: preserve
      assertion: A press reads the landed bounds of its own repository once, last before the action, and a first press runs exactly the commands it ran before.
      decision: spec.md FR-006
    - path: tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py
      status: existing
      disposition: preserve
      assertion: README's section on turns keeps its sentences in order, and the rendered turn.md stays within 6000 characters.
      decision: spec.md FR-007
    preserved_behavior:
    - A story's first RETRY, a KILL on a page without RETRY, and an answer to a question run the same commands as before.
    - Bounds that lack the entry or cannot be read still refuse every press.
    checks:
      development:
      - uv run pytest -q -p no:cacheprovider tests/test_320_us1_a_turn_retries_a_story_once.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_282_us2_a_turns_tools_are_closed.py tests/test_286_us5_turns_run_in_their_repository.py tests/test_286_us10_the_operator_scripts_ship_in_the_package.py tests/test_287_us2_a_turn_is_told_the_commands_it_may_run.py tests/test_289_us3_a_turn_presses_and_answers_only_as_its_bounds_allow.py tests/test_289_us4_a_queued_row_runs_only_as_its_bounds_allow.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The wake runs the scripts of the current worker version, so this reaches turns only with a later worker deploy, which needs its own yes. After it, the Operator replays epic 317''s pages from a copy of the live store through the deployed helper.'
    writes:
    - operator/act.py
    - operator/turn.md
    - operator/README.md
    - tests/test_320_us1_a_turn_retries_a_story_once.py
    - specs/320-a-turn-retries-a-story-once/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
