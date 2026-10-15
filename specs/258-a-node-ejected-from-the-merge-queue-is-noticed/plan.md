# Plan: A node ejected from the merge queue is noticed

## Reviewed source

Reviewed at `5bcf25ea` on `ergane-buildout` (247 and 255 landed). 256 lands
before this spec dispatches and reworks `_poll_landing` and the enqueue path,
so recheck every anchor by symbol at the assignment base. The line numbers are
hints.

- `factory/mergequeue/gh.py:264` — `poll_pr` (the one `gh pr view` per poll; 247 added a conditional GraphQL read here, which is the pattern to follow)
- `factory/mergequeue/gh.py:277` — `_required_pr_observation` (247's GraphQL read, with its refusal rules)
- `factory/mergequeue/gh.py:187` — `GhClient`
- `factory/mergequeue/github_forge.py:201` — `observe_proposal` (the forge seam's read; no new seam operation)
- `factory/mergequeue/models.py:210` — `PrSnapshot` (defaulted fields added)
- `factory/mergequeue/models.py:264` — `from_gh_json`
- `factory/mergequeue/models.py:136` — `ObservedOutcome` (where the reason is recorded)
- `factory/mergequeue/models.py:80` — `QueueOutcome` (closed vocabulary; no member added)
- `factory/mergequeue/classify.py:55` — `classify`
- `factory/workgraph/workflow.py:5010` — `_poll_landing`
- `factory/workgraph/workflow.py:4349` — `_page_the_operator`
- `factory/workgraph/workflow.py:746` — `NodeStatus`
- `factory/workgraph/workflow.py:1152` — `epic_status`
- `factory/cli/nouns/build.py:522` — `render_status`

`_VIEW_FIELDS` (`factory/mergequeue/gh.py:69`) stays unchanged; trap 1
explains why. `_REQUIRED_PR_QUERY` (`factory/mergequeue/gh.py:77`) is 247's
query, which is the shape the new query follows.

From 256, by name (landed: US1 at `327d6321`, US2 at `7ed40d7a`):
- its page helper for a forge outage, `_page_forge_unavailable`;
- the enqueue re-send it adds for an unconfirmed enqueue;
- its forge-unavailable window.

US1 reuses all three. If 256 named them differently, use what 256 landed.
Do not write a second copy.

## Re-review 2026-10-15 (Operator, before dispatch)

Re-reviewed at `7ed40d7a`, after 256 landed (and 257 and 137). Six anchors were
remapped through the diff, and validate reports 0 refusals. Every 256 name above
exists as written. Two facts about how 256 landed shape this design:

- **The page helper composes its own summary.**
  `factory/workgraph/workflow.py` — `_page_forge_unavailable(graph, record)`
  builds "forge unavailable for … since …: <reason>" from the node's
  `forge_unavailable_since` and `forge_unavailable_reason`, and takes no
  summary. US1's `EJECTED_UNKNOWN` page (`queue removed this PR: <reason>`)
  therefore needs that helper to accept an optional summary. Extend it in
  place; do not write a second page helper.
- **The enqueue re-send is not a separate helper.** It is inline in
  `_poll_landing`: when `classify` returns `None` and
  `landing.enqueue_unconfirmed` is set, `enqueue_landing` is sent again, and a
  success clears the flag. US1 changes what `classify` returns, so its first
  `ARM_LOST` must reach that same re-send, for example by setting
  `enqueue_unconfirmed=True` alongside `rearmed_once=True`. Do not issue a
  second, separate enqueue call.

Since 137, this node's diff may not touch this spec's `spec.md`, `plan.md` or
`tasks.md`. Evidence goes under `artifacts/`.

> **Prior attempt, 2026-10-15 (US1).** The first dispatch, base `17148c14`,
> implemented US1 across two launches. Bryan's fixture ruling, above under
> Tests, came between them. Its handoff was then blocked by a check outside its
> Writes: `tests/test_251_balanced_shards.py` predicted 780.37 s against the
> 780 s bound, because the committed hosted timing hints were stale. The
> Operator refreshed them separately; a node cannot carry that file, because it
> is one 79 KB JSON line. Its commits are on `origin` at `d22d7daa`, branch
> `operator/258-us1-attempt1`:
>
> - `0dc8dd2`: queue ejection detection, with its tests
> - `27895d9`: the queue-poll fixture updates Bryan allowed
> - `1ef765b`: queue decisions carried through the classifier boundary
>
> You may start from them. Skip `c3df8fc`, `2c636b2` and `d22d7da`: they are
> salvage and ferry records. Treat that code as a draft. Your evidence must be
> produced fresh on your own base. Do not edit
> `scripts/ci_evidence/hosted-timings.json`.

## US1 design

**The read.** In `GhClient.poll_pr`, after the `gh pr view` payload is read,
issue one more read only when the payload says `state == "OPEN"`,
`mergedAt` is null and `autoMergeRequest` is null. That read is a GraphQL
query, alongside `_REQUIRED_PR_QUERY`, for:
- `isInMergeQueue`;
- `mergeQueueEntry { state }`;
- `timelineItems(last: 20, itemTypes: [REMOVED_FROM_MERGE_QUEUE_EVENT, AUTO_MERGE_DISABLED_EVENT])`,
  taking `createdAt` and `reason` from each event, plus `reasonCode` from an
  auto-merge-disabled event.

Refuse a GraphQL error, a missing PR or a malformed event list exactly as
`_required_pr_observation` refuses. Carry the result onto `PrSnapshot` as
defaulted fields:
- `in_merge_queue: bool | None = None`, where `None` means "not read";
- `queue_entry_state: str | None = None`;
- `queue_removals: tuple[QueueEvent, ...] = ()`, a small frozen record of
  `kind`, `at` and `reason`.

**The classification.** `classify` reads only events newer than the
landing's `enqueued_at`. If the PR is open, unmerged, unarmed and
`in_merge_queue is False`:

| The latest event since enqueue is | Classify as |
| --- | --- |
| a removal with reason `failed_checks` | `CHECKS_FAILED` |
| a removal with reason `manual` | `DEQUEUED_BY_HUMAN` |
| any other removal reason | a new non-outcome answer, `EJECTED_UNKNOWN` |
| an auto-merge disable with code other than `manually_disabled` or `closed` | `EJECTED_UNKNOWN` |
| none | a new non-outcome answer, `ARM_LOST` |

`EJECTED_UNKNOWN` and `ARM_LOST` are not `QueueOutcome` members. Return them
through a separate small enum, or a tagged result the workflow can tell apart
from an outcome, so `QueueOutcome`'s closed vocabulary and 247's guard stay
intact (trap 3).

In every other case `classify` behaves exactly as today. That includes
STALLED for a PR that really is still in the queue past the window.

**The workflow.** In `_poll_landing`:
- `CHECKS_FAILED` and `DEQUEUED_BY_HUMAN` from an ejection take their
  existing branches unchanged. Record the removal reason on the
  `ObservedOutcome`, for example as a defaulted `detail: str = ""` field, so
  the recovery prompt and the status show it.
- `EJECTED_UNKNOWN` pages once through 256's page helper, with
  `queue removed this PR: <reason verbatim>` as the summary. RETRY re-requests
  the enqueue; the endings are the usual landing endings.
- `ARM_LOST`, the first time for this landing, sends 256's enqueue re-send
  and records `rearmed_once=True` on the `Landing` (a defaulted field). The
  second time, it pages as above.

Gate every new command (the extra enqueue, the page) on one new
`workflow.patched` id (trap 4).

**Tests** in `tests/test_258_us1_ejection_is_noticed.py`:
- **Unit:**
  - `GhClient.poll_pr` with a scripted runner fed recorded payload shapes;
  - `classify` over each row of the table, and the "events older than
    enqueue are ignored" control.
- **Workflow:** the interpreter's scripted world with a `poll_landing` whose
  snapshots carry the new fields, reusing `PollingWorld`. Assert:
  - each route;
  - one page for an unknown reason;
  - exactly one re-arm, then a page;
  - no STALLED for an ejected PR inside the window;
  - a failed read handled by 256's window.
- **Unchanged and must pass unedited:** `tests/test_classify.py`,
  `tests/test_gh_argv_contract.py` and
  `tests/test_landing_poller_failure_is_visible.py`.
- **Fixture-only edits (Bryan, 2026-10-15):** `tests/test_gh_client.py` and
  `tests/test_247_maintenance_boundary.py` script every `gh` call and count
  them, so FR-001's one new GraphQL read fails 12 of their tests unedited. You
  may update their scripted `gh` responses and call-count assertions for that
  read, and nothing else: every behaviour assertion stays, and no test is
  deleted, skipped or weakened. Name each changed fixture in the evidence.

**Evidence** in `specs/258-a-node-ejected-from-the-merge-queue-is-noticed/artifacts/us1-evidence.md`:
the failing control on your base (an ejected shape classifies `None` and
then `STALLED`), then the passing run.

**Writes**:
- `factory/mergequeue/gh.py`
- `factory/mergequeue/models.py`
- `factory/mergequeue/classify.py`
- `factory/workgraph/workflow.py`
- `tests/test_258_us1_ejection_is_noticed.py`
- `tests/test_gh_client.py` (fixture-only; see above)
- `tests/test_247_maintenance_boundary.py` (fixture-only; see above)
- `specs/258-a-node-ejected-from-the-merge-queue-is-noticed/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_258_us1_ejection_is_noticed.py tests/test_classify.py tests/test_gh_client.py tests/test_gh_argv_contract.py tests/test_247_maintenance_boundary.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

## US2 design

Add a defaulted `queue_state: str | None = None` to `NodeStatus`, filled in
`epic_status` from the landing's last snapshot and its `rearmed_once` flag.
The value is one of:
- `<entry state>` when in the queue;
- `armed`;
- `re-armed once`;
- `removed (<reason>)`.

`render_status` prints `queue: <value>` on an ENQUEUED node's line only.
With no value, the line is unchanged.

**Tests** in `tests/test_258_us2_status_names_the_queue_state.py`: render
each value over the JSON round trip, plus the unchanged-line control for a
missing field.

**Writes**:
- `factory/workgraph/workflow.py`
- `factory/cli/nouns/build.py`
- `tests/test_258_us2_status_names_the_queue_state.py`
- `specs/258-a-node-ejected-from-the-merge-queue-is-noticed/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_258_us2_status_names_the_queue_state.py tests/test_ergane_build.py`
**Handoff**: unchanged `declared_gates`.
**Independent**: unchanged `declared_pipeline`, judge and protected landing.

US1 is the larger story, at about 35 to 45 KB with its tests and evidence.
US2 is small. If either passes 60 KB, stop and ask rather than trimming
docstrings to fit.

## Named traps

1. **Don't add a `gh pr view --json` field.** `_VIEW_FIELDS` is checked
   against the installed binary's own allow-list. A field the binary does
   not know fails the whole poll, which is how 078's epic parked. gh 2.98.0
   offers no queue field there. Read queue membership through GraphQL, as
   247 reads requiredness.
2. **Read only when it can matter.** The extra read happens only for an
   open, unmerged, unarmed PR. A queued PR has `autoMergeRequest` null too,
   so the GraphQL answer, not the arm bit, decides. Do not classify from
   `auto_merge_requested` alone: the old auto-merge-absence heuristic
   killed 009/us1 four seconds before GitHub merged it (`701a7f5`).
3. **`QueueOutcome` stays closed.** 247 kept its five-member guard. Map
   ejections onto existing outcomes where one fits (`failed_checks` to
   CHECKS_FAILED, `manual` to DEQUEUED_BY_HUMAN), and carry the two new
   answers outside the enum. Any new persisted field gets a default, and a
   round trip in `tests/test_temporal_payload_shape.py`.
4. **Replay needs the patch.** The re-arm and the page are new commands on
   a path where today's history recorded only a poll timer. A status query
   replays closed workflows, so gate them on one new `workflow.patched` id,
   as 255 and 256 did.
5. **Only events since enqueue count.** A PR requeued by a recovery cycle
   has older removal events in its timeline. Compare each event's
   `createdAt` with the landing's `enqueued_at`, which the requeue path
   resets.
6. **The reason is GitHub's word, verbatim.** It is an undocumented free
   string. The values seen on this repository are `merged`, `failed_checks`
   and `manual`. Map those, page on anything else, and quote it. Never
   pattern-match a new reason into an old one.
7. **A failed read is 256's.** Do not treat a GraphQL error as "not in the
   queue". Route it through 256's forge-unavailable window like any other
   failed read.
8. **The judge sees only the diff.** Paste the failing control and the
   passing run, with the classified outcome for each row of the table.

## Refinement Record

```yaml
version: 1
reviewed_revision: 5bcf25eae1d0a46d05a8161f8bf027fee254e879
stories:
  US1:
    tests:
    - path: tests/test_258_us1_ejection_is_noticed.py
      status: new
      disposition: add
      assertion: An ejected landing is classified from GitHub's removal reason (failed_checks to CHECKS_FAILED, manual to DEQUEUED_BY_HUMAN, unknown pages verbatim), a dropped arm is re-armed once and then pages, older events are ignored, no STALLED for an ejected PR, and a failed queue read is unknown.
      decision: spec.md FR-001 to FR-006
    - path: tests/test_classify.py
      status: existing
      disposition: preserve
      assertion: Every existing classification is unchanged.
      decision: spec.md FR-006
    - path: tests/test_gh_client.py
      status: existing
      disposition: preserve
      assertion: The gh client's argv, refusals and parsing are unchanged for every existing read; only scripted responses and call counts change for FR-001's new read (Bryan, 2026-10-15).
      decision: spec.md FR-006
    - path: tests/test_gh_argv_contract.py
      status: existing
      disposition: preserve
      assertion: The gh pr view field set is unchanged.
      decision: spec.md FR-001
    - path: tests/test_247_maintenance_boundary.py
      status: existing
      disposition: preserve
      assertion: Terminal required-check handling is unchanged; only scripted responses and call counts change for FR-001's new read (Bryan, 2026-10-15).
      decision: spec.md FR-006
    - path: tests/test_landing_poller_failure_is_visible.py
      status: existing
      disposition: preserve
      assertion: A stopped poller is visible and a kill while polling records no reason.
      decision: spec.md FR-006
    preserved_behavior:
    - QueueOutcome's closed vocabulary, the stall window and recovery budgets are unchanged.
    - No extra read for a queued, armed, merged or closed PR.
    checks:
      development:
      - uv run pytest -q tests/test_258_us1_ejection_is_noticed.py tests/test_classify.py tests/test_gh_client.py tests/test_gh_argv_contract.py tests/test_247_maintenance_boundary.py tests/test_landing_poller_failure_is_visible.py tests/test_temporal_payload_shape.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics for the poll to reach the floor'
    writes:
    - factory/mergequeue/gh.py
    - factory/mergequeue/models.py
    - factory/mergequeue/classify.py
    - factory/workgraph/workflow.py
    - tests/test_258_us1_ejection_is_noticed.py
    - tests/test_gh_client.py
    - tests/test_247_maintenance_boundary.py
    - specs/258-a-node-ejected-from-the-merge-queue-is-noticed/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 258-a-node-ejected-from-the-merge-queue-is-noticed
      other_story: US2
      disposition: merge_order
      reason: US2 adds the status field in the same module and is declared depends_on_merged on US1.
    - path: factory/workgraph/workflow.py
      other_spec: 256-a-forge-outage-does-not-discard-verified-work
      other_story: US1
      disposition: merge_order
      reason: 256 reworks _poll_landing and the enqueue path this story reuses; declared in depends_on_landed.
    open_questions: []
  US2:
    tests:
    - path: tests/test_258_us2_status_names_the_queue_state.py
      status: new
      disposition: add
      assertion: An ENQUEUED node's line names its queue state; an older document renders today's line.
      decision: spec.md FR-007
    - path: tests/test_ergane_build.py
      status: existing
      disposition: preserve
      assertion: Every existing status rendering is unchanged.
      decision: spec.md FR-007
    preserved_behavior:
    - Status lines for nodes that are not ENQUEUED are byte-identical.
    checks:
      development:
      - uv run pytest -q tests/test_258_us2_status_names_the_queue_state.py tests/test_ergane_build.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; redeploy the worker between epics'
    writes:
    - factory/workgraph/workflow.py
    - factory/cli/nouns/build.py
    - tests/test_258_us2_status_names_the_queue_state.py
    - specs/258-a-node-ejected-from-the-merge-queue-is-noticed/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
