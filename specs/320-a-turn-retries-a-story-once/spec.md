---
state: landed
depends_on_landed: [289-each-repository-acts-under-its-own-bounds-and-limits]
fixes:
  - operator/an-automatic-turn-presses-retry-on-every-page-so-a-spent-ladder-never-stops
---

# An automatic turn retries a story once

## Scope and authority

Bryan asked for this spec and for its build on 2026-12-24 (D-142). It has one story.

Words used here:

- A **turn** is the automatic operator. The wake starts one for each page, and it acts
  only through `operator/act.py`.
- A **page** is an escalation: the factory asks what to do with a story and offers
  buttons.
- A page's **silent answer** is what the factory does when nobody answers in time. The
  store holds it as `default_choice`, and an empty value means `KILL`. `KILL` ends the
  story with its work saved.
- A **run** is one execution of an epic. An epic that is started again is a new run.
- A story's **newest result** is its latest row in the store's `verification_results` that
  belongs to the current run. Each attempt that was checked has a row.
- An attempt **waits for its judge** when its checks ran and the judge could not be
  reached. Its row says `judge_unavailable`.

## What happens today

A story has a fixed number of attempts. When they are used up, the factory stops and
raises a page. `RETRY` on that page buys one more attempt, and when that one fails the
next page offers `RETRY` again. The factory leaves the limit to the person who answers.

A turn is told to press `RETRY` on every page that offers it. So nothing stops the
story. On 2026-12-24 the one story of epic 317 used its four attempts and stopped. Turns
then pressed `RETRY` on five pages in a row, each within two and a half minutes of the
page. Five more attempts ran, 19 to 33 minutes each. The code had not changed since
the first attempt, and the tests that failed were not the story's.

## The rule

1. `act.py press` gives a story one `RETRY` in each run of its epic. Any `RETRY` on
   record counts: one that a person pressed, and one that only asked the judge again.
2. It gives another one only while the story waits for something outside itself. That is
   so in two cases:
   - Its newest result is an attempt that waits for its judge, and the page's silent
     answer is not `KILL`.
   - Its newest result passed, the page's silent answer is `KILL`, and the page was sent
     at least ten minutes after the last `RETRY`. The story is done and waits to land,
     for example because GitHub does not answer. A page that comes back sooner waits for
     nothing: the merge queue refuses the story each time.
3. On any other page the turn records an ask and defers. The page stays open for Bryan
   until it expires, and then its silent answer applies.

A turn never presses `KILL` on a page that offers `RETRY`, as today. The plan has a table
of every page and what a turn does with it.

## User Scenarios & Testing

### User Story 1 - A turn gives a story one RETRY and then leaves it to Bryan (Priority: P1)

As the owner, I want the automatic operator to retry a story at most once, so that a
story that cannot pass stops and waits for me.

**Why this priority**: without it, a story that cannot pass keeps running all night.

**Independent Test**: in-process, with the operator test rig that spec 282 and spec 289
share: a real store, a recorder in place of every command, and no Temporal.

**Acceptance Scenarios**:

1. **Given** an open page that offers `RETRY`, and no earlier `RETRY` for its story in the store, **When** a turn presses `RETRY`, **Then** `ergane build resolve` runs once with `RETRY` and the epic's start is not read. **And** this holds for a turn of Ergane and for a turn of another repository.
2. **Given** an open page that offers `RETRY` and whose silent answer is `KILL`, a newest result that failed, and one or three earlier pages of the same story answered `RETRY` in this run, **When** a turn presses `RETRY`, **Then** `act.py` exits 1, says that the story has had its one RETRY, and runs no `ergane` command. **And** pressing `KILL` on that page is refused as today.
3. **Given** the page of scenario 2, **When** the turn runs `defer`, **Then** the deferral is recorded and exits 0.
4. **Given** the five pages and the attempts of epic 317 with the times in the plan's table, **When** a turn presses `RETRY` on each page with only the earlier rows in the store, **Then** the first press goes through and the other four are refused.
5. **Given** a story that already had three `RETRY`s in this run, and each case of the plan's table "Still pressed", **When** a turn presses `RETRY`, **Then** the press goes through, and `defer` is refused with "press it".
6. **Given** a story that already had a `RETRY` in this run, and each case of the plan's table "Left to Bryan", **When** a turn presses `RETRY`, **Then** it is refused as in scenario 2, and `defer` is recorded.
7. **Given** an open page whose silent answer is `KILL`, a newest result that failed, and earlier pages that are of another epic, of another story, answered `KILL`, expired, or answered `RETRY` before this run of the epic started, **When** a turn presses `RETRY`, **Then** the press goes through.
8. **Given** the page of scenario 2, and an epic start that cannot be read or is no timestamp, **When** a turn presses `RETRY`, **Then** it is refused, the refusal says that the page is Bryan's and to record an ask and defer, and no `ergane` command runs. **And** `defer` is recorded.
9. **Given** an open page that offers `KILL` and not `RETRY`, and three earlier pages answered `RETRY`, **When** a turn presses `KILL`, **Then** the press goes through and the epic's start is not read.
10. **Given** `operator/turn.md` and `operator/README.md`, **When** they are read, **Then** each holds the text that the plan gives for it, and the rendered `turn.md` stays within its 6000 characters.

## Functional Requirements

- **FR-001**: `act.py press <id> RETRY` MUST be refused when the page's story already had a `RETRY` in the current run of its epic, except as FR-002 says.
- **FR-002**: It MUST be allowed again when the story's newest result has `judge_unavailable` 1 and the page's `default_choice` is `RETRY` or `PAUSE_EPIC`. It MUST be allowed again when that result has `verdict` `PASS`, the page's `default_choice` is empty or `KILL`, and the page's `sent_at` is at least ten minutes after the story's last `RETRY`. A story with no result in the current run is in neither case.
- **FR-003**: When it cannot be told whether an earlier `RETRY` belongs to the current run, the press MUST be refused.
- **FR-004**: `act.py defer` MUST accept a page that FR-001 or FR-003 refuses, and MUST still refuse a page that the turn may answer.
- **FR-005**: The refusal MUST NOT make `KILL` pressable on a page that offers `RETRY`.
- **FR-006**: The epic's start MUST be read only when the story has an earlier `RETRY`.
- **FR-007**: Both refusals MUST say that the page is Bryan's and to record an ask and defer. `turn.md` MUST tell the turn to do that and not to press `KILL`. `README.md` MUST state the rule.

## Success Criteria

- **SC-001**: A story that cannot pass gets at most one attempt from turns after its own attempts are used up.
- **SC-002**: A story whose judge is down is still retried each time. So is a story that passed, when the page would end it and GitHub does not answer, except on a page that comes back within ten minutes.

## Out of scope

- **What Bryan can press.** Telegram and `ergane build resolve` work as today, without a limit.
- **What the factory offers.** A page still offers `RETRY` after the attempts are used up.
- **`operator/bounds.yaml`.** It is Bryan's file. Its scope text already says "RETRY while the ladder has budget".
- **What the factory limits.** A repair of a rejected pull request, and a push over a branch that moved, keep their own limits.
- **Showing who pressed.** The store records a turn's press like a person's.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
  consumes: {}
```
