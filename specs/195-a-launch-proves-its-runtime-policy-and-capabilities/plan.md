# Implementation Plan: Actual builder and scorer readiness

**Checked source**: `275c3fd12aedafc8ad69f1bc677062203fd6322c`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US4 | 195-US4 | The builder checks its actual execution environment |
| US5 | 195-US5 | Scoring checks its own contract and reports unavailability honestly |
| US6 | Corrective split of unlanded 195-US5, approved 2026-09-22 | Receipt readback preserves exact provenance without mutation |
| US7 | Corrective follow-up to landed 195-US4, approved 2026-09-22 | Builder receipts bind the real Temporal activity execution |
| US8 | Corrective follow-up to landed 195-US4/US7, approved 2026-09-22 | Builder tool identities cross the JSON boundary without losing provenance |
| US9 | Corrective follow-up to landed 195-US4/US7/US8, approved 2026-09-22 | A versioned builder records a scalar deployment identity |

Required landed packages:

- [198: Coherent refinement and testing](../198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md).
- [201: Runtime and readiness foundations](../201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Approach and standards

These slices preserve existing mechanisms: pure binding inspection, receipt
identity/storage, static capability checks, real builder integration, scorer
integration, and operator readback. Use the standard library, existing SQLite, PyYAML and
Temporal dependencies. No dependency, credential, model or live service is added
by refinement or required by fixture tests. Target standards, test-first work,
salvage and independent verification remain binding.

Do not reinterpret launch receipts as authorization. A check establishes an
observation under named inputs; existing mandate, credential owner and workflow
policies still authorize effects. A cached check never authorizes a later action.

## Source and architecture: Checked reuse and write ownership

| Story | Existing source/symbols | Owned implementation writes | Owned proof |
| --- | --- | --- | --- |
| US4 | `_run_preflight`, `_start_epic` in `factory/cli/nouns/build.py`; `preflight_spec` in `factory/activities/roadmap_activities.py`; `run_agent_attempt` in `factory/activities/agent_activities.py`; `EpicInput`/`EpicWorkflow` in `factory/workgraph/workflow.py`; `AttemptContext` in `factory/workgraph/models.py`; `_worker_revision` in `factory/worker.py` | those caller/payload sources; shared `factory/workgraph/preflight.py`; new `factory/supervision/worker_readiness.py` for boot facts and adapters; relevant existing caller assertions | `tests/test_195_us4_builder_boundary.py`; `artifacts/us4-builder.md` |
| US5 | `RunJudgeInput`/`run_judge` in `factory/activities/verify_activities.py`; scoring caller in `factory/workgraph/workflow.py`; `record_scoring_evaluation` in the attestation journal; worker-local readiness providers introduced by landed US4 | scoring activity/caller, frozen judge binding, judge-scope receipt write and typed unavailability only | `tests/test_195_us5_scorer_boundary.py`; `artifacts/us5-scorer.md` |
| US6 | `show_subject` in `factory/attestation/archive.py`; `_show_command` in `factory/cli/nouns/attestation.py`; receipt projection/rendering in `factory/supervision/readiness_receipt.py`; landed US5 judge receipts | read-only archive/journal projection, exact receipt selection, existing attestation show verb and its documentation | `tests/test_195_us6_receipt_readback.py`; `artifacts/us6-receipt-readback.md` |
| US7 | `run_agent_attempt` in `factory/activities/agent_activities.py`; Temporal SDK 1.31 `activity.Info.workflow_run_id`; `ExecutionIdentity` in `factory/supervision/readiness_receipt.py`; landed US4 activity tests | the execution-identity adapter seam only; preserve receipt schema, routing, key ownership and retry classification | `tests/test_195_us4_builder_boundary.py` or one corrective US7 test file; `artifacts/us7-activity-execution.md` |
| US8 | `observed_builder_host` in `factory/supervision/worker_readiness.py`; `local_executable_identity` in `factory/supervision/readiness_checks.py`; the landed US4/US7 activity boundary | only the executable-observation projection in `factory/supervision/worker_readiness.py`; preserve the shared observer API and all receipt, routing, ownership and retry contracts | `tests/test_195_us8_executable_identity.py` plus the actual activity caller regression where necessary; `artifacts/us8-executable-identity.md` |
| US9 | `_WORKER_BOOT_IDENTITY` in `factory/worker.py`; `resolve_deployment_version` in `factory/versioning.py`; `_validate_value` in `factory/supervision/readiness_receipt.py`; `check_builder_requirements` in `factory/supervision/worker_readiness.py` | the frozen worker boot/projection seam in `factory/worker.py` and the narrow readiness caller only where necessary; preserve typed SDK registration and receipt schema | `tests/test_195_us9_deployment_identity.py` plus an actual activity caller regression; `artifacts/us9-deployment-identity.md` |

## US4: actual builder binding and prospective activation

At worker construction, capture the actual imported revision/deployment and a
boot identity once using the existing worker registration source; expose it to
activities through the small worker-local provider. Do not substitute an
`EngineIdentity` file, today's checkout HEAD or another epic's advertisement
for the actual worker's boot revision.

Add a versioned requirement snapshot to new dispatch payloads, with absence
representing legacy. Both direct build and roadmap paths use the same construction
and preflight helper. Keep every existing preflight layer, including 198's newly
added record check. No additional model call is permitted. Existing gateway
alias/status checks retain their current classification.

Freeze declared requirements/policy at dispatch; observe execution facts freshly
on each delivery. At the real builder activity, collect and persist the receipt
after delivery identity is known and immediately before invoking the selected
adapter. Compare frozen requirements with this host's actual config/bindings,
required capabilities and dynamic credential owner. Missing mandatory evidence
or proven mismatch refuses before the adapter call. Preliminary receipts and a
different delivery's cached observation cannot satisfy this guard.

Carry the structured refusal through existing no-agent-started handling; extend
details without claiming an ordinary builder execution or consumption. Exercise
the workflow caller, not only the activity helper, to prove teardown and retained
owner fences still work. A temporary check failure is input for the recovery
owner's five-minute window (196/D21); this layer performs no autonomous retry,
no shared-host repair and no new recovery counting.

Use deterministic input/version guards at each changed workflow command boundary
and preserve old history behavior. New receipt fields are optional in old
payloads, not fabricated backfills. Capture old/new serialization and replay
fixtures plus duplicate delivery on a different worker. A new effect requires
new delivery evidence while the original invocation identity remains frozen.

## US5: scorer integration

Extend the scoring request with the minimum frozen target/policy and candidate/
criteria binding absent from today's `RunJudgeInput`; defaults identify legacy
rather than guessing a target from cwd. Propagate through every actual scoring
caller. Use the existing job/invocation/route/model/reasoning identity.

Guard immediately before both gateway and subscription scorer execution and
record a judge-scope receipt. Preserve strict private scorer/tool isolation,
actual-PASS parsing, counterexamples and credential-owner cleanup. A readiness
refusal returns typed unavailability, never a fabricated verdict. Keep the
194 integration distinct: its policy consumes unavailability as pending and
decides retries; 195 owns no reviewer timing.

Land collection and typed guarding prospectively, with strict scorer activation
requiring the pending-review policy capability introduced by 194. Test the
inactive legacy path and active guard via an explicit fake consumer, then require
194/199 to qualify the real combined path. Do not enable the new guard on a
legacy composer that might turn unavailability into PASS. Ineligible capability
combinations refuse activation rather than silently weakening review.

US5 stops at the durable judge-scope receipt and typed scoring outcome. It does
not add operator formatting, archive readback, CLI flags or documentation. Those
changes are merge-gated into US6 so the factory judges each bounded slice against
only its own scenarios.

## US6: operator receipt readback

Extend existing attestation text/JSON reads to include receipts using read-only
journal access and exact target/invocation selection. Unknown/old fields remain
unavailable. Read commands must not initialize a missing receipt table. Include
colliding target-local ids and malformed receipt input as negative controls.
The concrete caller is `factory/cli/nouns/attestation.py`, with operator reference
in `docs/attestation-packets.md`; no second receipt command tree is introduced.
Its `_show_command` currently prints JSON from `show_subject` in
`factory/attestation/archive.py`. Add receipt selection to that existing service,
preserving its subject/revision launch filtering. Keep JSON as the default and
add an explicit `--format text` rendering option on the same `show` verb; do not
claim a preexisting text renderer. US6 owns the archive-service change and may
rely only on US5 code already present in its merge-gated base.

## US7: actual Temporal activity execution identity

Correct landed US4 at its one broken boundary: `run_agent_attempt` currently
reads `activity.info().run_id`, but Temporal Python SDK 1.31 exposes the workflow
execution as `workflow_run_id` and has no `run_id` alias. Bind the readiness
receipt to the supported field. If a real activity cannot provide a workflow run
id, refuse before the adapter rather than inventing provenance from the agent's
session id. Preserve the deliberate non-activity fallback used by pure unit
tests, but make the activity-path proof construct the concrete SDK shape (or a
strict fixture derived from its signature) so a fictional alias cannot pass.

Keep this correction narrower than scorer/readback work: no receipt schema,
routing, credential, retry, worker-versioning or service changes. Exercise both
the satisfied path and the existing mismatch/cancellation/redelivery cleanup
through the actual caller seam. US7 is merge-gated on immutable landed US4 and
was the only story authorized under its completed bootstrap routing approval.

## US8: executable identity crosses the JSON boundary

Correct the one reproduced launch boundary in landed US4/US7. The shared
filesystem observer deliberately returns a concrete resolved `Path`; its
consumer must project each successful observation to exactly four JSON-safe
primitive fields: tool name, resolved path string, size and modification time.
Use a named strict projection. Do not add `default=str` or another generic
encoder fallback that could silently admit a future unsupported identity type.

Observe each required tool exactly once per delivery, then branch once on that
single result and serialize it once. Preserve the existing missing-tool
mismatch and all configuration/owner mismatch, cancellation, redelivery,
attribution, cleanup, execution-identity, legacy and no-retry behavior.

The decisive regression must exercise the actual `run_agent_attempt` boundary
with non-null builder requirements and the concrete local identity shape. A
satisfied worker persists a valid receipt and reaches a fake adapter exactly
once. Include a negative mutation or equivalent control proving that restoring
raw `Path` encoding fails before success can be claimed. The helper alone is
not sufficient proof.

Keep this correction narrower than scorer/readback work: no receipt schema,
credential ownership, routing, retry, scorer, readback, service or
manifest-policy changes. US8 is merge-gated on immutable landed US7 and is the
only story authorized on the temporary bootstrap worker.

## US9: versioned deployment identity crosses the receipt boundary

The exact accepted `275c3fd1` worker captures
`versioning.resolve_deployment_version(...)` in
`factory/worker.py:_WORKER_BOOT_IDENTITY`. On a versioned worker that returns a
real `WorkerDeploymentVersion`, while `WorkerBootIdentity.deployment_identity`
declares `str | None` and `readiness_receipt._validate_value` accepts only
scalar receipt values. A fresh 195-US5 run refused before adapter/model launch
with `deployment identity has an unsupported value type`; its archive tree
equals the base, and US6 did not launch. The same boundary would block 205-US3.

Project the exact worker deployment/build version to its supported
`to_canonical_string()` at boot capture, keeping the SDK's typed version for
registration. Resolve once where practical so the receipt and registration
cannot describe different versions. Keep the unversioned case explicitly
unavailable, and reject malformed or unsupported values without `str()`,
`json.dumps(default=str)` or relaxed `ReceiptValue` validation.

The decisive test uses the concrete versioned return type and the actual
`run_agent_attempt` readiness path with non-null frozen requirements, a real
executable observation and a fake adapter. It must persist a valid receipt and
reach that adapter once. A mutation passing the raw version object to the
receipt must fail before launch. Keep existing US4/US7/US8 mismatch,
cancellation, redelivery, owner-fence, provenance and no-retry controls green.
This is a boot/receipt boundary repair; it does not activate scorer policy,
change routes, provision a service or alter the receipt schema.

US9 is merge-gated on immutable landed US8. US5 must be freshly derived only
after US9 has landed and an exact accepted worker refresh is safe. US6 stays
merge-gated on US5. The one approved older-worker bootstrap may dispatch only
US9 after its spec/scope PR lands and a fresh empty-floor/no-escalation check;
it does not reopen US5, US6, 205-US3 or the unrestricted roadmap.

## Preserved checks: Traps

1. **Inspection can create a directory.** The existing root resolver mkdirs when
   neither name exists; use the factored projection for observation.
2. **One root does not prove one store.** Packet, launch, ledger and verification
   bindings have distinct selectors. Compare actual callers.
3. **A duplicate Python definition hides an earlier change.** The build noun
   defines its verification resolver twice; prove the active imported binding.
4. **The checking host may never execute the work.** Bind at the actual adapter
   and scorer boundaries, including a different worker on redelivery.
5. **Boot revision is historical identity.** Do not recompute it from a changed
   checkout or mistake engine version/image for imported source revision.
6. **Owner admission changes after a static check.** Recheck dynamic ownership;
   preserve fences and cleanup when a late guard refuses.
7. **Qualification unavailable is not unsupported or approved.** Preserve those
   states and 191's actual role restrictions.
8. **A timeout can hide earlier assertions.** Retain original failure evidence;
   readiness does not reclassify all slow gates as infrastructure.
9. **Target-local ids collide.** Bind receipt queries and append conflicts to the
   canonical target as well as invocation/delivery; never leak another target.
10. **No guard should create another retry owner.** 194 owns review continuation,
    196 owns recovery startup; cached checks never reset their clocks or counts.
11. **A new manifest key meets an old installed parser.** Land parser first,
    drain/restart through the authorized deployment process, then activate.
12. **A new scorer error can meet an old unavailable-as-PASS composer.** Gate
    strict scoring activation on the combined 194 policy and prove it end to end.
13. **Records can be complete but stale.** Recheck at use; never claim preliminary
    receipt completeness proves actual execution.
14. **Cross-epic shared files need real ordering.** Coordinate parser, workflow,
    preflight, attestation and caller ownership in the final DAG.
15. **A nearly fitting story is still oversized.** Archived attempt-6 candidate
    `d145c549` measured 66,259 bytes against the unchanged 65,536-byte refusal
    bound while its focused and full suites were green. Preserve every scenario
    and negative control across US5/US6; do not compress proof to make one node fit.
16. **A friendly fake can certify an impossible API.** US4's activity tests run
    outside Temporal, so `activity.info()` is absent and the fallback hides a
    nonexistent field. Use the concrete SDK 1.31 contract.
17. **A session id is not a workflow run id.** The non-activity fallback exists
    for pure tests; it is not honest provenance when a real activity reports no
    workflow run id.
18. **A bootstrap worker is not an activation exception.** The completed US7
    bootstrap approval did not authorize release stories or repetition of
    historical `builder_requirements: null` after readiness became accepted
    behavior.
19. **A concrete `Path` is not JSON.** Repair the serialization consumer rather
    than weakening the shared filesystem observation API.
20. **A comprehension can observe twice.** A predicate plus value expression
    may combine different filesystem states; resolve once, branch once and
    serialize once.
21. **`default=str` hides schema drift.** Enumerate and validate the four
    permitted primitive fields instead of blessing every unsupported type.
22. **A helper-only green test proves too little.** The actual activity caller
    with non-null requirements must reach a fake adapter exactly once.
23. **A bootstrap worker has one narrow job.** The prior US8 bootstrap is
    complete. The newly approved exact `6d93f381` route may author only US9
    after its scope lands and a fresh safe-boundary check; it does not reopen
    US5, US6, US3 or the roadmap.
24. **A typed SDK version is not a receipt scalar.** Worker registration needs
    `WorkerDeploymentVersion`; receipt provenance needs its exact canonical
    string. Exercise the real type at the boundary rather than a friendly fake.
25. **A string fallback can hide a broken contract.** Do not relax receipt
    validation or stringify arbitrary objects; unsupported identity must refuse.
26. **A green helper test can miss the worker.** Prove the actual frozen boot and
    activity caller reach the adapter with non-null requirements, and make the
    raw-object mutation fail.
27. **An unbounded cancellation fixture consumes the whole gate.** Two US5
    attempts timed out after 1,800 seconds at
    `test_cancellation_retains_owner_fence_and_reaps_scorer`. Its
    `while not calls: await asyncio.sleep(...)` wait has no deadline: if the
    scorer refuses before the patched provider is called, the test never
    reports that refusal. Bound the wait for the actual scorer activity and
    the workflow result, report the observed state when the bound expires,
    and retain the cancellation, owner-fence, teardown and receipt assertions.
    Make a pre-provider refusal fail this focused test promptly; do not skip
    the test, weaken the assertion, or enlarge the 1,800-second gate deadline.

## Preserved checks: Size, verification and rollout

Measured corrective split: landed US4's behavior remains the contract and US7
owns only its execution-identity defect; US5 owns scorer execution,
workflow, receipt writes and cleanup, while US6 owns receipt readback, formatting,
CLI and documentation. Target US5 at 35–50 KiB and US6 at 15–25 KiB, each including
its meaningful proof; target US7, US8 and US9 at 8–20 KiB each including strict
regression proof.
Recheck the actual candidate size before every handoff;
do not compress tests or skip negative controls.

Use focused temporary-tree, journal, manifest/cache and actual caller tests,
then complete declared handoff gates. Independent verification and merge-group
checks remain unchanged. Evidence states source revision, exact command/result,
negative controls and any unavailable qualification. Fixtures must not contact
real providers, Temporal, Telegram, forge or operator stores.

Roll out additive schema/projection/parser support first. Upgrade workers with a
documented drain/restart barrier; no live code replacement during an attempt.
Enable receipt policy only for new executions after caller and replay checks.
Scoring enforcement waits for the 194 combined-policy barrier. Preserve pending
review eligibility during rollback; disable new admission/activation if needed,
retain receipts and run already-started new-policy histories on compatible code.
Do not roll old code over new-policy histories or rewrite old rows.

Final release review must set exact inter-epic ordering for 193/194/162/196 and
readback consumers. 193 adds its configured timeout to the receipt only after
this schema exists. 199 supplies real supported-client/worker qualification;
the fixtures here do not claim a deployed capability.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.

The prior approved `6d93f381` bootstrap authored US8 and is complete. The
separately approved US9 bootstrap may use that exact previously accepted
revision only after the US9 scope PR lands and a fresh empty-floor/no-escalation
check. Land and prove US9 normally, then use the standing safe-boundary approval
to deploy its exact accepted landing. Do not resume 195-US5/US6 or 205-US3
until that corrected worker is current and both trios are freshly rederived.
