# Implementation Plan: Combined qualification and pilot evaluation

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US2 | 199-US2 | Known failure cases are proved through actual release boundaries |
| US3 | 199-US3 | Pilot and client evidence determines an honest go or hold result |
| US4 | 199-US4 | One installed command renders a reviewable immutable packet |

Required landed packages:

- [216: Review controls and final activation](../216-review-controls-and-activation-preserve-retained-holds/spec.md).
- [217: Qualification evidence and accounting](../217-qualification-inputs-and-accounting-freeze-their-evidence/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Scope and checked reuse

Add a prospective, read-only qualification package using approved Python/stdlib
dependencies. It evaluates explicit local evidence; it neither runs a pilot nor
starts commands supplied in a packet. Preserve spec190's separate private,
non-landing pilot contract in `factory/workgraph/qualification.py`. Its
`evaluate_qualification_packet` contains target/private-route assumptions that
must not be generalized away for this release.

| Story | Checked existing reference | Owned changes |
| --- | --- | --- |
| US2 | Owning release specs' accepted contracts and implemented caller fixtures; Temporal test environment already used by workflow tests | New `factory/operator_qualification/catalogue.py`, `matrix.py`; `tests/test_199_us2_matrix.py`; `tests/fixtures/operator_qualification/matrix/` |
| US3 | 217-US1 packet types and US2 catalogue; existing190 pure-evaluator pattern without importing its private target policy | New `factory/operator_qualification/evaluate.py`; `tests/test_199_us3_evaluation.py`; `tests/fixtures/operator_qualification/pilot/` |
| US4 | `Noun` and discovery in `factory/cli/nouns/__init__.py` and `factory/cli/main.py`; existing CLI error and wheel/sdist testing patterns | New `factory/operator_qualification/report.py`, `factory/cli/nouns/qualification.py`, `docs/cli/qualification.md`; `tests/test_199_us4_command.py` |

## US2: fixed known-case matrix and actual callers

The shipped catalogue contains case id/version, owning release spec,
operation boundary, supported role/client combinations, input shape, expected
observable outcome and negative control. Bind every result to candidate,
fixture digest, test command/result and exact owner. Fake-provider results are
labelled offline; source reproductions cite the sanitized historical fixture,
and synthetic incident shapes are never called historical reproductions.

Required groups:

| Group | Required case and negative control |
| --- | --- |
| 124 events | Replay/redelivery stable identity; capture gaps/rotation; slow webhook isolation; reject a payload or response claiming permission. Local command listeners are excluded by D42. |
| 162 supervision | Three identical unchanged-wait windows plus a state change; restart/client closure; explicit stop versus deadline admission; same-batch fresh-approval resume. Duplicate ownership/action or stale mandate must fail. |
| 192 context | Exact project/session restoration and retained history; correction/deletion; Hindsight outage loud report and all-operator agent pause. Recovered memory or a fallback provider must not clear the hold. |
| 193 detection | Known loop, completed-process polling, crash, confirmed wedge, legitimate quiet reasoning/live CI/tests/explicit wait and missing telemetry. Silence-only restart and late/dropped-event false progress must fail. |
| 196 factual answers | Actual pre-delivery question owner, current citations and next prompt; no human provenance forgery, conflicting-intent answer or repeated free QUESTION cycle. Qualified recurrence uses the same bounded recovery history. |
| 194 review | Actual candidate-bound pending review through both supported scorer routes; one physical retry owner; 15-minute pause; freshness/reuse and late PASS. Outage-as-approval or coding restart must fail. |
| 195 launch | Wrong store/worker/policy/capability caught at actual launch; route and receipt frozen. Help output or a healthy unrelated runtime must not count. |
| 196 recovery | Two failures per distinct cause; restart/output do not reset; blocked-step completion does; 5-minute startup outage; preservation/stop proof; one guidance-conditioned coding grant; Telegram reply/outcome. Fake reply, duplicate grant or unproved stop must fail. |
| 197 providers | Qualified sticky fallback; all-unavailable alert once and authorized auto-resume; paid/unknown routes refused; builder/judge unchanged. Other holds and stopped mandates survive recovery. |
| 198 refinement | Assembled prompt and installed skill; replacement assertions, shared writes and unresolved record refusals. Reducing required acceptance or bypassing preflight must fail. |

Cross-feature traces explicitly compose memory hold + provider recovery,
review hold + deadline drain, recovery exhaustion + fresh batch approval, and
stop racing with a launch/reply/landing acknowledgement. Count physical effects,
salvaged tracked/untracked content, route identity, hold state and notification
identity from actual boundaries. Use disposable stores/processes and Temporal
time-skipping; do not rely on wall sleeps or a live account.

A case record has `case_id`, catalogue version, role/client matrix key,
candidate, fixture/evidence digests, caller, result
(`pass|fail|missing|unsupported`), negative-control result and coverage.
Missing required cases, unsupported promised clients, duplicate conflicting
results or a negative control that passes unexpectedly produce HELD.
Metadata existence and user-written booleans alone cannot supply an execution
result. The packet checker verifies attributable artifacts and named assertion
results, while reporting that it is not a cryptographic remote attestor.

## US3: pilot and quality evaluation

Freeze cohort, classification rubric and catalogue before the first pilot
execution. Include all selected stories, retries, holds and unfinished outcomes.
Each intervention has stable id, timestamp, target/story/work generation,
trigger/cause/case id, operator action, category, source and classification
provenance. Categories are covered-avoidable, required-decision, unexpected,
informational and unclassified. Deduplicate delivery copies by event identity;
two separate required operator actions remain two interventions.

A repeated covered avoidable intervention means at least two distinct demanded
operator actions caused by the same covered case in the frozen pilot, even
across stories/restarts. Repeated notices without an operator action are a
separate notification defect and still fail that known-case control. An
unclassified material interruption holds evaluation. A single covered
interruption remains a visible defect and requires its failed known-case
control to be corrected/requalified; the evaluator cannot label that case
passing merely because it occurred once. New evidence creates a successor
packet retaining the original failure and cohort, not a favorable replacement
sample. These are deterministic rules; no model classifies the trial invisibly.

Required decisions are checked for timeliness, evidence and correct holds:
memory failure until reply; review after its 15-minute window then paused;
recovery after two failed per-cause actions or 5-minute startup outage; quiet
uncertainty at actual operation deadline or common configured fallback.
A missed/suppressed legitimate decision is a defect, not interruption savings.

Require actual supported Codex CLI and Claude Code version/platform matrices
from 192/195/197 for launch, visible-context restoration, close/reconnect, exact
native identity, owned safe stop, preservation and declared subscription route.
Require actual phone/desktop ordinary-browser control/reply evidence from 162/196.
A version's absent owned control capability is unsupported and blocks its
promised automatic-recovery claim. No desktop-private connector is a shipped
capability. Offline fixtures and help/version output cannot satisfy live cells.

Quality evidence binds exact candidate, acceptance/spec revisions, gate config,
independent verdict, required merge-group result/merged revision, required
release checks and human acceptance only where the target requires it.
Record escaped defects through an explicit finite cutoff. Reuse existing
candidate/input freshness semantics; new code or changed relevant inputs
invalidate incompatible proof. Assertions/counts and lifecycle/renderer
coverage cannot be lowered to improve timing. This tool never answers an
escalation or publishes a release.

Return `PASSED` or `HELD`, ordered reason codes, individual gate results,
coverage and known limitations. Negative controls cover missing/mismatched
identity, approval, gate, preserved work, decision, route or cohort proof.
No forced fixed-duration soak or invented overall savings percentage is added.

## US4: installed local report command

Add `ergane qualification report --input <packet.json> --evidence-root <dir>
--output <new-dir>` using existing noun discovery and CLI errors. It reads,
checks and renders only. JSON and Markdown come from the same evaluation.
Include original/successor identity, accepted pilot rule, every hold reason,
all outcome denominators, baseline comparability and unavailable measurements.
Escape Markdown/control characters and avoid actionable raw URLs from evidence.

Write a complete temporary sibling directory, fsync payload/manifest, then
publish locally without replacing an existing different result. Identical
content is idempotent; output conflict refuses. A completion manifest names
hashes/schema/version and is written last. On interruption only the owned temp
directory may be cleaned; never remove user output or input evidence. The
command makes no provider/network/Temporal calls and executes no input strings.
A PASSED packet is evidence, not permission to dispatch/promote/publish.
Follow existing CLI exit conventions with a stable nonzero held result.

Keep rubric data as Python constants in the package, avoiding a new resource
loader. Prove wheel, sdist rebuild and install outside the source checkout;
do not infer packaging from an editable install.

## Preserved checks: Traps, checks and story size

- **Partial-as-complete**: remembered167/181 defects are leads, not claims about
  this baseline. Negative controls must prove immutable revision, target-scoped
  joins, final launch outcome, source namespaces, zero ordinal and partial usage.
- **Timeout conceals assertions**: preserve failed test evidence before a timeout;
  never classify TIMEOUT as performance-only from the summary verdict.
- **Shared-host residue**: before/after identity sets of owned paths, not global
  directory counts or deletion of unrelated work.
- **Green helper, broken caller**: offline cases exercise real boundaries and
  installed CLI; the future live matrix is additional required release proof.
- **Reclassification improves the score**: preserve frozen rubric and failures.
- **Read-only accidentally migrates**: use explicit read-only connection and
  byte/schema snapshots in negative controls, including missing stores.
- **Publication ambiguity**: local artifact creation is the report operation;
  external sharing/promotion/deployment is never performed.

Test first per constitution. Development runs the owning US test module and
affected existing accounting/CLI/qualification tests. Every story then runs full
declared gates and the independent pipeline with compact artifacts; focused
tests never substitute for the handoff. No live paid calls are required by the
implementation suite. Later pilot/client execution uses separately authorized
qualification work.

Estimated implementation plus tests/evidence: 217-US1 35–50 KiB, US2 35–55 KiB,
US3 30–45 KiB, US4 25–40 KiB. Inspect actual diff against the configured story
bound before dispatch; split a growing matrix by owned caller rather than
dropping negative controls or bundling all runtime implementation into199.
217-US1→US2→US3→US4 are merge dependencies. All nine feature epics must land first,
so their actual API bindings can be rechecked;200 is not a dependency.

Rollout is additive offline reporting, then separately authorized real pilot.
Rollback removes the command from use and retains immutable evidence. No
workflow replay changes, store migration, runtime default flip or service
restart is needed for this reporting package. Bind to the reviewed prerequisite
interfaces and recheck their actual landed symbols before dispatch.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
