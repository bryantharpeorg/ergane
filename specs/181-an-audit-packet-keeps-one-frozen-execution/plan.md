# Implementation Plan: an audit packet keeps one frozen execution

## Landed baseline and exact seams

Originally refined against exact spec-167 landing
`f1bad9a1912b704e9cd7675ba541b09d008ce339`. The current dependency-complete
base `086911a11ce5573a1f1ab7af2cc720538ff52ff6` includes landed 181 US1–US3;
those seams now state the behavior later stories must preserve. Re-read these
symbols from each story's base; line numbers are hints, never substitutes for
the named boundary.

- `factory/workgraph/workflow.py:1945` — `EpicWorkflow._run_node` now snapshots
  criteria, prepares the pinned worktree and threads its proven revision beside
  the separate content fingerprint.
- `factory/workgraph/workflow.py:2961` — `EpicWorkflow._teardown` now carries the
  normalized launch outcome and bounded available reason on every teardown.
- `factory/workgraph/workflow.py:3171` — `EpicWorkflow._judge` now records the
  real HTTP scoring boundary and frozen effective route without claiming a
  registry compatibility CLI actually ran.
- `factory/activities/agent_activities.py:337` — `resolve_persona` now retains
  the persona route while preserving old payload defaults.
- `factory/activities/usage_activities.py:299` — `issue_attempt_key` now records
  launch identity with explicit zero-versus-absence ladder ordinal semantics.
- `factory/attestation/journal.py:185` — `record_launch` now refuses frozen
  identity drift while `link_usage` and `set_launch_outcome` remain the separate
  monotonic lifecycle operations.
- `factory/attestation/journal.py:329` — `record_usage_observation` now preserves
  source ownership and permits only declared same-owner enrichment.
- `factory/attestation/usage.py:36` and `factory/attestation/usage.py:173` —
  `complete_token_total` and `_metrics` now preserve per-metric completeness and
  distinguish known subtotals from complete totals.
- `factory/attestation/archive.py:172` — `show_subject` and
  `factory/attestation/archive.py:364` — `export_packet`
  — `show_subject` and `export_packet` join evaluations through selected launch
  invocation IDs, but currently qualify a launch by sanitized target equality;
  distinct raw targets that normalize to the same filename can still collide.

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
the only ownership root. Qualify a launch by exact raw target identity; compare
that identity before `_safe_target` or any other filename normalization, because
distinct targets such as `org/repo` and `org-repo` deliberately collide there.
Build an invocation-ID set from only those launches and include only
`JudgeEvaluationRecord` values whose invocation belongs to it. Apply the same
rule to `show_subject` revision resolution and `export_packet`; never fall back
to an alias prefix or a sanitized target comparison. Update archive fixtures to
record the judge launches their evaluations name so tests represent the
production relationship.

In `show_subject`, finish the selection before making any cardinality or
revision decision. The no-subject guard is `not selected_launches`, ambiguity
is `len(selected_launches) > 1`, revision matching iterates only selected
launches and their evaluations, and both returned `launches` and
`latest_launch` come from that same set. Never use journal-wide `launches` for
one of those post-selection decisions. Prove both asymmetric cases directly:
one selected launch plus one foreign launch is not ambiguous, while one foreign
launch and no selected launch raises the typed no-subject error without an
`IndexError`.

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
9. **Aliases and sanitized targets are not global identities.** Cross-target
   ownership starts with exact raw target identity and then selected launch
   invocation IDs; string-prefix similarity and filesystem-safe equality prove
   nothing.
10. **Tests must model the join.** An evaluation fixture with no corresponding
    judge launch can accidentally force the implementation back to guessing.
11. **Selection must govern its own guards.** Computing `selected_launches`
    does not isolate a subject if later absence, ambiguity or indexing still
    consults the journal-wide launch collection.
12. **A TIMEOUT may hide a red assertion.** Inspect bounded tails for prior
    failures and preserve behavioral and runtime evidence separately.
13. **Size before the full gate.** Measure assembled code, tests and compact
    evidence for every story; split under new IDs rather than trim coverage near
    65,536 bytes.
14. **No live qualification here.** Synthetic correctness does not authorize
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
