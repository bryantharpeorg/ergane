# Shared CI and bounded release contracts

Original source review: `6f6ce13150e91f921eff953bc37226275b829e0e`, remote `ergane-buildout`,
2026-09-22. Cited symbols and anchors were rechecked against accepted
`283464e0c2154205146857f261a7cbe452ee312d` on 2026-09-23. This document is implementer context for proposed
218–222, not an admitted release graph or an execution grant. The approved
milestone ledger is `/home/admin/ergane-ops/0.7/release-milestones-0.7-0.8.md`.
Its source hash is recorded in this package's provenance evidence.

## Ownership and staging

218 owns evidence schemas, serial recording, imports/accounting and profiling.
219 owns measured validator optimization and independent semantic comparison.
The separately approved September 27 continuation adds 219-US4's measured test-lane
policy and exact-candidate complete-regression prerequisite. Its implementation
must follow actual accepted US3 and protected planning acceptance; conditional
automatic US4-only dispatch still requires Sol qualification and a safe worker boundary.
220 owns partitioning, worker/aggregate correctness and opt-in shadow workflow.
221 owns pilot evaluation, inert activation/rollback preparation and containment.
222 owns the smaller-candidate manifest, bounded qualification and final report.
Reuse requires a landed producer; frontmatter landing prerequisites and story merge
edges encode actual consumption. The September 26 refinement lets 220 consume
accepted 218 independently of 219. Its generic inventory, recorder and aggregate
need no unfinished 219 API. 221 joins accepted 219, 220 and corrected 224. Within
221, US1 (evaluation) and US2 (inert patch preparation) run independently; US3 joins
both. Shared workflow/decision-log writes remain serialized through 220-US4 and
222-US3. These are candidate future dependencies, not changes to a live graph.

A ready declaration records planning readiness; it does not admit the trio
to the approved release DAG. The sole Operator accepts prerequisites,
selects exact revision/evidence and obtains admission/dispatch authority. CI-A
starts only after accepted 195 and 205. CI-B additionally requires accepted
CI-A profiling evidence and a pinned evidence-selection addendum before its
compiled epic. The future measured result is an execution input, not a product
choice to fabricate during refinement. If the selected optimization differs
from the narrow planned seam, re-refine the unstarted trio.

`221` landing is deliberately inert. Normal factory PASS proceeds to landing;
it is not a hold-before-merge mechanism. A workflow activation patch is therefore
an artifact, not a change to the active workflow in 221. Only separately approved
pilot application changes active gating. Keep-active authority must be explicit: the pilot approval may conditionally
authorize retention if all thresholds pass, or a later decision may grant it.
Either way, actual passing measurements precede retained activation. The user's
September 26 direction supersedes the serial-release fallback: 222 requires active
concurrent PR/native merge-group verification, the actual accepted 221 pilot meeting
all three speed/cost thresholds, and explicit retention authority. Serial rollback
remains a protected recovery but leaves performance/release qualification HOLD.
Landing evaluation/preparation tools or a shadow result cannot complete that goal.

## Proposed local interfaces

Use repository-only Python modules under `scripts/ci_evidence/` and
`scripts/release_07/`; they are not newly installed Ergane CLI product commands.
Invoke with `uv run python -m scripts.ci_evidence.<module>` or the corresponding
release module from an explicit candidate checkout. Each module offers a pure
importable core and a thin argument parser. Existing standard library, pytest
and PyYAML suffice. Do not add a generic service, database or scheduler.

| Owner | Module / proposed command contract | Inputs and result |
| --- | --- | --- |
| 218-US1 | `record_serial --identity FILE --output DIR -- COMMAND...` | Explicit identity, actual subprocess, append-only phase file plus final sealed JSON; mirror process failure. |
| 218-US2 | `delivery --cohort FILE --inputs DIR --output DIR` | Frozen exported local/forge pages; normalized delivery and cost JSON plus readable summary. |
| 218-US3 | `profile_validator --target PATH --specs-root PATH --output DIR` | Enumerated corpus; cProfile, read/parse counts and reproducibility summary. |
| 219-US2 | `compare_validator --reference PATH --candidate PATH --corpus PATH --output DIR` | Separate processes and identical corpus overlay, independent full-channel comparisons. |
| 219-US4 | `test_lanes inventory/select/verify --repo PATH ...` | Fresh complete role inventory, event/revision-bound fixed selection, and exact-candidate complete-regression verification; detailed proposed flags are in the 219 plan and actual landed interfaces must be rechecked. |
| 220-US1 | `partition --inventory FILE --timings FILE --groups FILE --output FILE` | Fresh complete inventory and timing/group policy; deterministic membership manifest. |
| 220-US2 | `run_partition --manifest FILE --partition ID --identity FILE --output DIR` | Exact assignment; phase evidence and terminal status. |
| 220-US3 | `aggregate --manifest FILE --expected-identity FILE --job-results FILE --inputs DIR --output DIR` | Independent expected identity/job conclusions; complete success or named refusal. |
| 221-US1 | `evaluate_pilot --baseline DIR --candidate DIR --cohort FILE --output DIR` | Frozen five-or-more matched pairs plus full cost cohorts; PASS/HOLD with arithmetic. |
| 221-US2 | `prepare_activation --base PATH --correctness FILE --output DIR` | Exact workflow/policy hashes; inert forward/inverse patches and review packet. |
| 221-US3 | `pilot_preflight --approval FILE --proposal DIR --evidence DIR` | Verify exact explicit authority/evidence/window fields; no application side effect. |
| 222-US1 | `candidate --selection FILE --evidence DIR --target PATH --output DIR` | Candidate, accepted dependencies and retained-CI identity; frozen manifest or HOLD. |
| 222-US2 | `qualify --candidate FILE --target PATH --output DIR` | Isolated actual-caller checks; bounded per-case results. |
| 222-US3 | `package --candidate FILE --target PATH --output DIR` | Disposable portable builds and installed checks; exact artifact/payload proof. |
| 222-US4 | `report --candidate FILE --qualification DIR --ci DIR --output DIR` | Immutable JSON/Markdown PASS/HOLD; never release actions. |

No module evaluates command strings from evidence. Only `record_serial` accepts
an explicit caller-supplied argv after `--`; no shell parsing. Commands emit valid
JSON summaries, a nonzero exit for invalid/incomplete/failing required evidence,
and deterministic error codes/messages. PASS is evidence, never authority.
Exact duplicate output is idempotent; differing output at the same destination
refuses. Stage temporary output and atomically seal only after complete writes.
Do not overwrite prior packets or accepted evidence.

## Identity and completeness schema

218-US1 owns version 1 of the execution identity and recording format. Consumers
must import/reuse its parser, not produce incompatible parallel schemas. Closed
fields include schema version; repository identity; declared checkout commit
and tree; lock SHA-256; event type; PR source-head SHA when applicable; synthetic
PR merge SHA when applicable; merge-group event SHA when applicable; workflow
path/revision; GitHub run id and run attempt; job/partition id; runner class,
image/tool versions; collection/selection policy digest; collection inventory
SHA-256; start/end boundaries and outcome coverage. Unavailable local-only
fields use explicit unavailable reasons, not placeholder zero ids.

For PR events use the actual default synthetic merge checkout used by the
existing actions/checkout job; retain the source head separately. For native
merge-group events the expected revision is the event's merge-group head SHA.
For push it is the pushed SHA. The checkout's actual `git rev-parse HEAD` must
match the independently derived expectation. Collectors derive expectations
from the current event/run and pre-worker collection, never worker assertions.
Bind workflow revision too: a result using another verification policy cannot
qualify the current candidate. Rerun-partial jobs cannot reuse old-attempt
artifacts; require a complete fresh execution set for the new attempt.

The collection inventory is an ordered list of node ids with marker/skip/xfail
and selection policy. Record collect failures and deselections. Every executed
node has setup, call (where applicable) and teardown reports, with actual
phase outcome and duration. A setup failure legitimately lacks a call but makes
the run fail; expected skip semantics must be explicitly matched to the serial
control. Preserve current xfail strictness and expected skip policy; unexpected
skip/deselection/xfail changes are a qualification failure. Capture pytest
process return code independently of plugin reports and GitHub job conclusion
independently of artifact payloads. Complete collection, exit 0 and valid policy
are all necessary; a summary line alone is insufficient.

A partition manifest binds the exact inventory, group rules, timings, selection,
checkout, lock and schema. It contains 1–4 nonempty ordered assignments. Their
union equals the full inventory and intersections are empty. No duplicate control
execution is assumed; if later required it needs a separately explicit policy
with correct inventory/cost treatment. Unknown timing gets a conservative
estimated weight, never removal. New tests are enumerated each run and inherit their module group unless explicitly
refused for unresolved coupling. An explicit reviewed rule may split dynamically
parametrized corpus-member cases only with proved temporary-root/store/state isolation;
complete inventory and coupled controls remain mandatory. Report the largest group,
planned/observed partition imbalance and startup/collection/aggregate costs. A large
indivisible case is a named performance blocker, never a reason to omit coverage.

Use bounded streaming inputs: up to 100,000 inventory ids, 128 KiB UTF-8 per id,
64 MiB decoded JSON per file, 256 MiB total packet inputs, 1,000,000 phase rows,
4 worker outputs, 1 MiB rendered summary and at most 8 KiB committed story
summary. Refuse over-limit inputs with the bound and omitted source identified;
do not truncate into a complete verdict. Reject duplicate mapping keys, NaN,
infinity, unexpected schema/fields, path traversal and symlink escapes. Artifact
archive extraction uses an explicit allowlist and rejects traversal, links and
oversized decoded content. These are defensive refusal bounds, not acceptance
permission to omit a large suite. Re-refine limits if a measured corpus needs it.
Do not emit auth headers/tokens, environment dumps, hidden reasoning or prompts.
Full logs remain in attributable external files/artifacts referenced by hash.

The Operator approved the per-ID increase from 16 KiB on 2026-09-27 after a
fresh real pytest collection found an existing parametrized spec-198 bounds
test with a 70,098-byte node ID. Preserve that exact ID and every test; do not
rename, abbreviate, truncate or exclude it to satisfy a smaller planning bound.
All other limits above are unchanged. The planner, worker and aggregate must
share the same UTF-8 byte boundary, with a real oversized-ID refusal control.
This input-bound amendment grants no hosted activation or release authority.

## Correctness sequence and host envelope

The limit is **four concurrent workers per workflow run**, clarified by the user
in this task on 2026-09-22. It is not four across the repository. Existing native
queue may build up to five groups; no queue rule change is proposed. Cost and
queue measurements still include contention among separate runs.

CI-C preserves the required serial `test` job exactly. Use the explicit repository
variable `CI_SHADOW_QUALIFICATION=enabled` as the opt-in; absence or any other value
leaves all shadow jobs disabled. Only the separately authorized Operator sets it.
The opt-in applies to each shadow job, including its always-run result collector.
Its correctness path is `test -> serial-control -> collect -> partition[1..4] -> shadow-result`.
The extra serial-control uses 218 instrumentation; it avoids changing required
test's exact command/steps to obtain phase evidence. This duplicate control is
one-time qualification cost. Collection and aggregator do not overlap the four
workers. Each hosted partition selects one internal parity execution worker; no
nested four-by-four pool is permitted. Standalone parity comparison may explicitly
select one to four workers, with one as its unchanged serial default. A failed serial/control/collection refuses the shadow result; never
skip the failed prerequisite into a green shadow verdict. The non-required
shadow may finish after PR landing; the Operator cannot accept correctness
until it finishes and all exact identities agree.

CI-D's inert active template on PR/merge-group uses
`collect -> partition[1..4] -> test`; pushes use the unchanged full serial
`test`. Under the separately proposed 219-US4 policy, the collector first proves
the complete role inventory, then independently verifies the exact routine-plus-live
and required targeted execution envelope and its permitted deselection complement.
Fresh 220 collection binds that actual selection/configuration; never post-filter a
sealed manifest or count omitted extended nodes as executed. Routine admission is
unconditional; missing/ambiguous event or base/head identity, unknown path class or
policy drift selects every extended family. The exact candidate checkout and both
diff revisions must be locally available and checked independently of artifacts.
The activation patch removes/disables shadow execution so the shadow and
active worker paths cannot run together, even if the opt-in variable was left set. Every event has exactly one unambiguous required `test` check. Use
`always()` at aggregation with explicit expected dependency statuses; absence,
skip, failure, cancellation, timeout, upload/download or collector failure cannot
be green. Matrix `fail-fast: false` preserves complete failure evidence. Do not
use `continue-on-error` to turn a failure into a successful dependency. No
path filter omits required work. No `cancel-in-progress` policy may mix PR and
merge-group work; retaining the current no-cancellation policy is acceptable.

Proposed artifact transport uses run/attempt/partition-specific immutable
artifacts and hash checks, no cross-run pattern downloads or cross-attempt reuse.
Pin a deterministic unique job display name per partition in the workflow. The
collector reads current-attempt job metadata and requires exactly one matching
terminal job per expected partition; matrix outputs alone do not enumerate all
workers. Ignore unrelated jobs only by the frozen declared role map, and reject
ambiguous duplicate names or unexpected partition jobs. Bind the actual numeric
job ids to each result. Keep all result timestamps within the corresponding run
attempt; a previous identity never becomes current merely because SHA matches.
Upload/download errors fail the job. Final job conclusions come from trusted
`needs`/GitHub job metadata, not just the uploaded packet. Four workers plus a
collector is five jobs over time, never five simultaneous jobs.

Qualification compares full serial and partition signatures at the same tree,
lock, environment and selection policy. Inspect `tests/conftest.py` session
store isolation, live-tier skipping and host-service fixtures before declaring
module groups independent. Verify repeated serial and partition runs, an
order-coupled fixture that detects unsafe splitting, a session-state fixture,
and a controlled combined-change failure seen only at the speculative merge.
Keep coupled modules grouped; if one unavoidable group dominates time, report
that limitation instead of weakening it. New modules are assigned or refused.
All real hosted controls and artifact transfer need post-return qualification.

Before 221 activation, repeat matched serial/partition correctness for the
complete inventory and every routine/targeted envelope the policy can select.
Complete deterministic regression remains unfiltered on the exact candidate;
routine or targeted admission alone is not final qualification. The proposed
219-US4 reusable/scheduled/manual route is read-only, not a required PR check;
its tag-only prerequisite cannot grant publication authority. 222 consumes the
accepted verifier and retained raw node/phase, terminal/exit, candidate/tree,
policy and workflow-attempt evidence. Missing, failed, incomplete, newly skipped,
stale or foreign evidence holds even when routine admission passed. Expected
live-tier non-execution is reported separately. Existing full serial push and
local gates remain unchanged.

The queue ruleset currently allows 60 minutes for required response. Scheduling,
collection, startup, execution, upload, download and aggregation all consume
that interval; four separate 60-minute job declarations do not prove it. Retain
job `test` timeout policy, record end-to-end queue response and hold a pilot
that cannot reliably finish within that allowance. Do not silently widen it.

## Evidence selection for CI-B

Before 219 dispatch, 218 must supply exact baseline revision, corpus inventory,
raw-read and parse call counts/time, command/tool/lock identity, repeated-run
spread and source hashes. Freeze the selected hotspot and repair in
`specs/219-validator-optimization-preserves-fresh-evidence/evidence-selection.md`
before compilation. That addendum exists and selects the bounded pure-parser seam from a small refinement probe; accepted CI-A evidence must confirm it before dispatch. The author/refiner owns this
pre-dispatch addendum; factory implementation does not select a new product
behavior while an epic is in flight. If measurements do not support the planned
pure-frontmatter reuse seam, do not dispatch it unchanged.

For that seam, fresh read_roadmap enumeration and current file bytes on every
operation remain mandatory. Only pure parse intermediates may be reused, keyed
by complete bytes and parser semantics with bounded storage and defensive copies.
Do not retain mutable findings/entries, cache exceptions with wrong path attribution,
cache a layer verdict, or share cached expected/actual answers. Ensure monkeypatches
at existing seams remain effective. Compare old/new full diagnostics, not just
success totals. Preserve layer invocation order and CLI/library channels exactly.

## Pilot measurement and containment

Freeze baseline/candidate cohorts, matching dimensions, finite attempt limit,
expiry, timing boundary and cost cutoff before starting. Each selected pair has
like workload, prerequisites and standard runner class. Record exact differing
production revisions; use the same tree for serial/partition correctness. At
least five successful comparable pairs are necessary, but failed/held/cancelled
work remains in the full cohort and cost denominator. Do not replace difficult
pairs or choose only fastest runs after seeing outcomes.

Elapsed delivery = authoritative implementation-return time to GitHub merged_at.
If return is unavailable, label verification-start to merged_at as a proxy on
both sides; do not compare return on one side with proxy on the other. Retain
local gate/judge/output checks, PR creation, queue entry, run/attempt/job boundaries,
merge and factory recognition separately. Never infer last edit from commit time
or sum overlapping phases as elapsed.

All three conditions are necessary on the same predeclared cohort:

- Median(candidate GitHub PR created_at to merged_at) <= 900 seconds.
- Median(candidate comparable complete delivery elapsed) / median(baseline) <= 0.70.
- Hosted runner-minute cost ratio <= 1.20, as defined below.

PR creation is independently sourced and cannot be replaced by gate completion,
verification start, queue entry or the time a successful rerun began. Equality
passes; any exceeded or missing threshold holds. Tests exercise frozen arithmetic
(899/900/901 seconds and both ratio boundaries), never wall-clock performance on
arbitrary unit-test hosts. Five matched actual successful pairs remain the minimum.
Cost side = all actual hosted job-attempt seconds / 60 / merged PR count for
that frozen cohort, with ratio candidate / baseline <= 1.20. Include startup,
collection, workers, aggregator, retries, merge-group rebuilds and resulting
push work, including unsuccessful work. A shared merge-group run is counted
once across the cohort, with fractional attribution summing to one if per-PR
rows are shown. Freeze a rule for mixed-cohort groups before measurement and
retain non-cohort share explicitly. Zero merges or zero/unknown baseline cost
makes the ratio undefined and HOLD. Record billed metrics separately if available;
unknown billed time cannot be silently represented as zero measured consumption.

One-time shadow/fault-injection qualification is separate; recurring active
checks and every pilot retry are not relabelled one-time. The 30–40 minute
estimate is a target, not a test guarantee. Five pairs do not establish tails.
Shadow times prove only correctness and plausible benefit while serial gates.

Approval packet must name the protected target, workflow/policy/rollback hashes,
accepted correctness packet, finite maximum attempts, UTC expiry, cohort, current
protection snapshot and approving human provenance. No approval is inferred
from passing tests, a ready spec or expired wait. Safety failure immediately
stops new pilot admission; other already admitted work is preserved under normal
protection. Missing threshold evidence at bound/expiry ends the pilot with HOLD.
Use prepared protected rollback; if it cannot pass, preserve the hold and seek
an explicitly approved repair, never bypass. Do not retry an unchanged failed
required check automatically. A passing pilot requests explicit retention;
promotion/tag/publication remain independent.

## Bounded Q-0.7 case catalogue

198: assembled builder prompt preserves declared handoff/independent checks;
refinement record through actual CLI/preflight rejects unresolved questions,
unsafe references and unordered writes; canonical skill ships in wheel and
sdist-rebuilt wheel with portable compatibility references.

201: read-only runtime bindings preserve precedence and no store creation;
receipt construction and direct/JSON/journal readback reject unknown/malformed
scope and identity; stale static evidence invalidates while dynamic ownership
is freshly checked; real collector does not invent a remote worker identity.

202: exact batch membership/history and amendments; durable intent before effect,
duplicate/in-doubt action reconciliation; unchanged wait remains model/notification
quiet and gap/restart/delivery failure stays honest. No claim of complete batch
supervisor/client control, which remains deferred.

195: actual builder/scorer boundary and activity execution identity with wrong
host/revision, duplicate delivery and unavailable scorer controls. Preserve
legacy replay and compatible inactive scorer activation while 194 is deferred.
Require all six selected identities US4/US5/US6/US7/US8/US9 and preserve the
accepted merge order US4 -> US7 -> US8 -> US9 -> US5 -> US6. The US8 executable
identity and US9 versioned-deployment receipt controls are part of the actual
activity boundary. Consume exact accepted evidence; do not infer it from
frontmatter, a count or physical ancestry alone.

205: preserve original US1/US2 suites and both corrective identities, US3 for
local context and US4 for Hindsight. Require these nine independent controls on
both exact corrective candidate and landing trees:

1. Project/operator context isolation with colliding identifiers.
2. UTF-8 persisted chunk <=16 KiB.
3. Hard page <=100 messages and <=256 KiB with truthful older-available state.
4. Targeted deletion leaves unrelated conversations/retains untouched.
5. Whole serialized brief <=32 KiB including required headers/conflict metadata.
6. Hindsight OpenAPI dialect distinguished from actual API `info.version` 0.10.0.
7. Strict operator/project/bank/scope recall provenance.
8. Pending operations poll with bounded real backoff to terminal/honest deadline.
9. Partial sync cannot advance a complete cursor or claim complete coverage.

The baseline nine-control file is a dated lead, not current acceptance. Do not
execute or modify the live Operator harness or accepted stores during tests.
Use actual landed caller APIs with disposable fixtures, retain exact failure
controls and candidate/landing identities. Missing future correction test names
are resolved from the prerequisite tree; they are not invented existing symbols.

Build wheel and sdist-rebuilt wheel; install both outside source with PYTHONPATH
cleared and isolated runtime/credential roots. Exercise installed help/version,
read-only applicable commands, persona/skill payloads and applicable producer
APIs; never use help alone as capability proof. Preserve upgrade/legacy fixtures
and required release-path protections. The candidate's explicit 0.7 identity
must be set by the normal authorized release-identity change before final proof;
current 0.6.0 cannot silently pass as 0.7. No Docker publication or new host support
claim. Source-only CI utilities need not be installed product commands.

Candidate manifest includes complete commit/tree and source-diff inventory,
accepted story/evidence identities, deferred capability claims, artifact hashes,
lock and workflow policy. Relabeling a spec 0.8 does not remove its bytes. Require
an explanation of every unaccepted candidate change; never attest it here.
Final PASS requires exact final source/package/PR/native merge-group/full-push
proof plus accepted retained CI and the accepted 219-US4 complete-regression
packet for that same final candidate. Routine/targeted admission does not replace
that packet; recomputed identity, complete node/phase execution and expected-skip
policy must agree with its raw status, terminal and retained hashes. New candidate changes invalidate affected proof.
Require the exact active hosted workflow/policy, measured pilot with all three
thresholds and explicit keep-active authority. Optimized serial, shadow-only,
inert preparation, rollback or unavailable performance proof yields HOLD even
when safety evidence passes. Local serial verification remains mandatory. A
changed final candidate, corpus/grouping, lock, runner or workflow requires the
Operator to reconcile and refresh affected proof before final qualification.

D39 and the full 199/216/217 qualification move with the deferred integrated
features to 0.8 through a new immutable assignment decision. This does not waive
that behavior, nor make the CI pilot its substitute. Spec 200 stays deferred.

## September 26 future-dispatch adoption boundary

This refinement was requested after read-only diagnosis at accepted buildout
`b1081f20b832cfbc5a46824c31aba7fd53330846`. The user then clarified that the next
agent should do only the performance amendment. It is therefore fresh 219-US3,
merge-dependent on US2, not an expanded US2 contract. Preserve current verification
and all US1/US2 criteria, requirement mappings and task slices. Freshly reconcile
actual landings before deriving a US3-only delta; no checklist completion or raw
ancestry substitutes for the existing landing/fingerprint contract. The proposed
selection becomes 12 specs / 39 stories while the previous 38-story admission is
preserved as history; this local package does not update the live Operator ledger.
US3 measures its implementation/evidence delta from US2 rather than expanding the
near-limit US2 diff. Refresh the actual predecessor test/API references before its
dispatch. No live shadow/pilot, worker refresh or release is approved here.
