# Implementation Plan: an audit packet keeps one frozen execution

## Landed baseline and exact seams

Refined against exact spec-167 landing
`f1bad9a1912b704e9cd7675ba541b09d008ce339`. The operator reproduced every
promoted mechanism there after all 76 shipped attestation tests passed. Re-read
these symbols from each story's dependency-complete base; line numbers are
hints, never substitutes for the named boundary.

- `factory/workgraph/workflow.py:1871` — `EpicWorkflow._run_node` snapshots
  criteria and prepares the pinned worktree, but builder issuance passes
  `CriteriaSet.source_path` as `spec_revision`.
- `factory/workgraph/workflow.py:2821` — `EpicWorkflow._teardown` receives a
  real `Termination` while constructing `TeardownInput`, but drops the existing
  `_launch_outcome` mapping and every available reason.
- `factory/workgraph/workflow.py:3025` — `EpicWorkflow._judge` issues a scoring
  launch with blank `agent` and no route even though the scoring boundary is the
  HTTP chat-completions backend and the resolved judge snapshot owns its route.
- `factory/activities/agent_activities.py:333` — `resolve_persona` currently
  drops the persona's route while producing `ResolvedPersona`; preserve old
  payload defaults and do not use the registry's CLI-shaped `agent` value as a
  claim that the judge launched that CLI.
- `factory/activities/usage_activities.py:294` — `issue_attempt_key` records a
  launch and uses `request.ladder_ordinal or request.attempt`, turning valid
  first-rung zero into the attempt number.
- `factory/attestation/journal.py:153` — `record_launch` upserts every frozen
  column on `invocation_id` conflict. `link_usage` and `set_launch_outcome`
  already provide the separate mutable lifecycle operations.
- `factory/attestation/journal.py:243` — `record_usage_observation` upserts
  `invocation_id` and all other facts on `source_id` conflict.
- `factory/attestation/usage.py:34` and `factory/attestation/usage.py:160` — a
  token total checks values but not per-metric completeness, while `_metrics`
  labels every non-null value complete even when its source says partial.
- `factory/attestation/archive.py:153` and `factory/attestation/archive.py:393`
  — `show_subject` and `export_packet` select evaluations with only an
  `epic:node:` alias prefix. `JudgeEvaluationRecord.invocation_id` and
  target-qualified `LaunchRecord` rows already carry the stronger join.

The operator's reserved seven-test boundary control and the separate isolated
cross-target probe are qualification evidence, not production files to copy.
Re-express every mechanism as a committed regression at the real owning seam.

## Story implementation

### US1 — Freeze source provenance and lifecycle at the workflow boundary

After `snapshot_criteria` and `prepare_worktree` have both returned, prove in a
bounded Git activity that the pinned base contains the exact dispatched
`spec.md` bytes. Return the already pinned 40-hex object ID only when those bytes
hash to `CriteriaSet.source_sha256`; a dirty/untracked spec, absent spec or
different target-base copy refuses before key issuance. Never run `rev-parse`
inside workflow code, re-read a moving branch during replay, or use the target
base without validating the spec object it contains. Protect any new activity
call with a stable Temporal patch so old histories replay their recorded path.

Thread that proven revision to builder and judge `IssueKeyInput` while retaining
the content fingerprint. Give the judge launch an explicit scoring-backend
identity and the effective route from its frozen persona snapshot. The judge is
one HTTP completion boundary; do not claim its registry compatibility agent was
actually executed and do not alter its model, key or retry policy.

Make `_teardown` construct the existing normalized launch outcome from the
termination on every call, carrying a bounded reason only where the workflow has
one. Cover ordinary attempts, parked questions, kill cancellation, heartbeat
timeout, judge scoring and landing recovery. Redelivery reaches the same launch
and must not create a second outcome or change ladder charging.

### US2 — Make journal ownership immutable and zero explicit

Define the launch fields fixed by first insertion separately from lifecycle
fields. On `invocation_id` conflict, compare every frozen value after canonical
serialization. Return the existing row for an identical delivery and refuse any
drift in one transaction. Do not update identity through the conflict clause;
only `link_usage` and `set_launch_outcome` may advance their respective fields,
and they must not erase an existing non-null fact with null.

Apply the same ownership rule to observations: `source_id` may identify only
one source and invocation. Identical redelivery is idempotent; a different
owner/source or a changed already-observed value refuses atomically. If the
current acquisition contract permits later same-owner enrichment, allow only
null-to-known monotonic additions and prove that no known value can be replaced.

Represent a new launch's ladder ordinal with an explicit optional/sentinel
absence that old payloads can omit. Persist attempt fallback only for that
legacy absence; new ordinal zero remains zero. Add Temporal payload round-trip
and replay controls so changing the Python type does not reinterpret recorded
histories.

### US3 — Make completeness a property of both source and dimension

For gateway and Codex projections, retain non-null values from partial sources
but set their metric completeness false. A complete source makes only its
present authoritative dimensions complete; absent optional fields stay unknown.
`complete_token_total` requires both token dimensions to be present and complete.
Keep known subtotals observable through the existing metrics, and preserve
source labels instead of combining gateway and CLI values.

Keep populated schema-v2 reads byte-for-byte read-only. Their existing explicit
legacy interpretation remains a compatibility case rather than being silently
promoted to current complete source evidence. Exercise current complete,
current partial, Codex partial, legacy populated and mixed-source rows.

### US4 — Join evaluations through selected launches

Use the target-qualified launch selection already performed for the story as
the only ownership root. Build an invocation-ID set from those launches and
include only `JudgeEvaluationRecord` values whose invocation belongs to it.
Apply the same rule to `show_subject` revision resolution and `export_packet`;
never fall back to an alias prefix. Update archive fixtures to record the judge
launches their evaluations name so tests represent the production relationship.

An evaluation with no selected launch is missing/unattributed evidence, not an
invitation to guess. Preserve repeated scoring calls for one selected judge
launch, deterministic ordering, report redaction, manifest stability and
offline verification. The two-target negative control must plant identical
epic/node aliases and prove neither report contains the other's feedback,
delivery IDs, scenarios or usage.

## Traps

1. **A path is not a revision.** `CriteriaSet.source_path` remains useful for
   drift checks but cannot appear in an immutable revision field.
2. **A target base is proof only after a content match.** The PR558 source gap
   showed why a plausible buildout SHA alone does not prove the dispatched spec
   existed there.
3. **Replay does no Git I/O.** Resolve source identity in a bounded activity and
   patch the command; workflow code consumes only recorded results.
4. **The judge does not launch its compatibility CLI.** Name the actual HTTP
   scoring backend and effective route, not blank values and not `claude-code`.
5. **Termination already exists.** Thread it through; do not infer an outcome
   later from packet state, verification or a wall clock.
6. **Identity and lifecycle differ.** An invocation's owner is immutable;
   usage linkage and ending are separate monotonic facts.
7. **Zero is data.** Only explicit absence selects a legacy fallback.
8. **Known is not complete.** A partial source can supply a useful subtotal
   without proving the whole dimension or a complete total.
9. **Aliases are not global identities.** Cross-target ownership comes from
   selected launch invocation IDs; string-prefix similarity proves nothing.
10. **Tests must model the join.** An evaluation fixture with no corresponding
    judge launch can accidentally force the implementation back to guessing.
11. **A TIMEOUT may hide a red assertion.** Inspect bounded tails for prior
    failures and preserve behavioral and runtime evidence separately.
12. **Size before the full gate.** Measure assembled code, tests and compact
    evidence for every story; split under new IDs rather than trim coverage near
    65,536 bytes.
13. **No live qualification here.** Synthetic correctness does not authorize
    account access, worker deployment, packet publication or the held 161 pilot.

## Testing and evidence

Start every story by committing the exact failing negative control at the
production seam, then make it green and rerun the relevant landed 167 modules.
Use owner-only temporary directories and fresh SQLite connections; assert
transactional state, not mocked call counts or source strings. Workflow tests
use time skipping and inspect typed activity requests. Archive tests inspect ZIP
bytes without extraction and verify relocated packets offline.

For each story, run focused tests, measure assembled judge input, then run the
repository's declared full gate. Commit only compact test output or typed sample
rows with synthetic identifiers. The normal judge and native merge queue remain
mandatory; a branch-green PR is not a landing.

After all four stories land, independently rerun the 76-test attestation suite,
the seven reserved controls and the cross-target probe against the exact final
head. Produce the 134/167 packets and resolve only controls that pass. Add 181
as a prerequisite of package-only release spec 175; held spec 161 remains
independent of packet implementation and keeps its separate account/target
approval boundary.
