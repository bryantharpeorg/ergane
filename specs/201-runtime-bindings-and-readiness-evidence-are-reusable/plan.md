# Implementation Plan: Runtime and readiness foundations

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 195-US1 | Inspection reports the bindings a host actually uses |
| US2 | 195-US2 | Each receipt has precise identity and durable provenance |
| US4 | Corrective 0.7 scope approved 2026-09-20 | Receipt readback enforces the closed receipt contract |
| US3 | 195-US3 | Static readiness is reused without becoming stale authority |

This package has no new-release prerequisite and may start alongside other
independent roots once the existing target/runtime preflight passes.

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Approach and standards

Four slices preserve existing mechanisms: pure binding inspection, receipt
identity/storage, strict receipt readback, and static capability checks. Real
builder integration and scorer integration/readback remain assigned to spec 195.
Use the standard library, existing SQLite, PyYAML and Temporal dependencies. No
dependency, credential, model or live service is added by refinement or required
by fixture tests. Target standards, test-first work, salvage and independent
verification remain binding.

Do not reinterpret launch receipts as authorization. A check establishes an
observation under named inputs; existing mandate, credential owner and workflow
policies still authorize effects. A cached check never authorizes a later action.

## Source and architecture: Checked reuse and write ownership

| Story | Existing source/symbols | Owned implementation writes | Owned proof |
| --- | --- | --- | --- |
| US1 | `resolve_factory_root` in `factory/workgraph/worktree.py`; `resolve_env_path` in `factory/env.py`; `_ledger_path`, `_journal_path` in `factory/activities/usage_activities.py`; `_store_path` in `factory/activities/verify_activities.py`; active `_verification_store_path` in `factory/cli/nouns/build.py` | new `factory/supervision/runtime_bindings.py`; narrowly factored selector in `factory/workgraph/worktree.py`; other store selectors remain unchanged | `tests/test_201_us1_runtime_bindings.py`; `artifacts/us1-bindings.md` under this spec |
| US2 | `LaunchRecord` in `factory/attestation/models.py`; `record_launch`, `journal_path` in `factory/attestation/journal.py`; immutable invocation conflict checks | new `factory/supervision/readiness_receipt.py`; additive receipt persistence in `factory/attestation/journal.py`; exports in `factory/attestation/__init__.py` only if needed | `tests/test_201_us2_receipt.py`; `artifacts/us2-receipts.md` |
| US4 | `deserialize_receipt`, `receipt_from_json`, `_validate_receipt` and `serialize_receipt` in `factory/supervision/readiness_receipt.py`; duplicate/read-only receipt paths in `factory/attestation/journal.py` | close and validate all receipt decode mappings in `factory/supervision/readiness_receipt.py`; change `factory/attestation/journal.py` only if needed to preserve a bounded typed read failure | `tests/test_201_us4_receipt_readback.py`; `artifacts/us4-receipt-readback.md` |
| US3 | `parse_factory_config`, `load_factory_config` in `factory/verify/factory_yaml.py`; `FactoryConfig` in `factory/verify/models.py`; `CredentialStatus` in `factory/workgraph/credential_status.py`; `_require_tool_isolated_model` in `factory/verify/codex_judge.py` | new `factory/supervision/readiness_checks.py`; manifest parser/config types; manifest reference documentation | `tests/test_201_us3_readiness_checks.py`; `artifacts/us3-checks.md` |

## US1: non-creating binding projection

Factor root selection from directory creation in the existing resolver. Supply
an explicit observed host cwd and environment mapping to the projection. Keep
modern-over-legacy environment/name precedence, directory warnings and the
creating wrapper's return shape/behavior. The projection returns absolute paths,
selection/source, existence and unavailable reasons; it does not mkdir, chdir,
open SQLite, fetch git or repair configuration.

Compute an unavailable reason from the same winning selection decision as the
returned path and source. Do not rerun only the default-directory precedence
after an explicit override wins: specifically, when `ERGANE_ROOT` selects an
absent path and both `.ergane` and `.factory` exist, the result must retain the
explicit path/source and explain that selected path is missing, not claim one of
the unselected defaults won.

Ledger, verification, packet and launch-journal bindings are separate named
fields. In particular, usage `_journal_path` is not proof that the launch journal
uses that path. Reuse their actual constants and environment selection, resolving
relative values against the observed process cwd. Do not derive every store from
the runtime root when the existing writers do not do that. A remote host sends
its own projection; a CLI does not guess its filesystem layout.

Compare a known declared expected binding with the actual absolute binding at
execution. Differences are named mismatches. Different categories of store are
not themselves a conflict. Absent expected remote bindings are unavailable,
not a comparison against local CLI paths. Existing deployments require no new
manual path setup when their observed bindings satisfy the contract.

129's broader anchoring/store unification is explicitly excluded. Record the
narrow selector factoring in this spec's evidence so a later 129 refiner can
reuse it; do not mark 129 landed or renumber any story.

## US2: receipt contract and storage

Define immutable version-1 `ReadinessReceipt` and check records. Required fields:

- Receipt id, schema version, observation time and scope (`preliminary` or
  `execution`), observed host id and optional frozen boot/deployment identity.
- Target identity and known target/base/spec revisions, policy version and
  resolved manifest/standards fingerprints; each unavailable value has a reason.
- Role (`builder`, `judge`, `operator agent`, `supervisor`), exact declared
  runner/backend/model/route/reasoning tuple where applicable. Unknown optional
  operator fields are not borrowed from a factory persona.
- Existing invocation, workflow/run/node and activity-delivery identity for
  execution scope; scoring job and candidate/criteria binding for judge scope.
  Preliminary scope may lack invocation fields and cannot be passed as execution
  proof.
- Named absolute bindings, resolved policy values with sources, and check records
  carrying stable check id, `satisfied`/`mismatch`/`unavailable`/
  `not_applicable`, observation/expiry and bounded redacted reasons.
- The resolved diff refusal bound and separately labelled optional refinement
  estimate; never convert absent estimates to zero or estimates to measured size.

Only fingerprints of nonsecret configuration/standards are retained. No auth file
content or credential digest is a receipt key. Use a closed mapping, reject
unknown versions and duplicate check ids, cap serialized receipt size at 128 KiB,
check count at 128 and each reason at 1 KiB after redaction. Oversize observations
become named unavailable results; do not truncate identity or emit success.

Add a versioned receipt table to the existing launch journal, linked to the
canonical target/invocation and delivery/role. Use the existing transactional
pattern: same id plus identical payload is idempotent; same id with different
identity/content refuses. A delivery can have distinct chronological observations;
do not overwrite a previous one. No mutation of old launch records and no rival
launch identity registry. Table creation occurs on an authorized recording path,
never during a read. Old database reads without the table return unavailable.

CLI-only inspection prints a preliminary receipt without opening a store for
write. Runtime receipt recording is part of authorized execution evidence and
uses the actual worker's journal binding. Record failure before a guarded launch
prevents the new-policy effect; it must not masquerade as provider unavailability.

Policy extension values let 193 supply its resolved shared uncertainty setting
and provenance later. 195 does not add that setting's parser or choose its timer
semantics. The receipt reports what the common policy resolver supplies.

## US4: closed receipt deserialization and readback

Treat the receipt schema as closed on both sides of the serialization boundary.
`deserialize_receipt` currently constructs a `Receipt` from selected keys and
returns it without the semantic validation used by `serialize_receipt`; this can
accept a valid schema version with an invalid scope and silently discard unknown
top-level fields. Make every public decode path reject unknown keys at every
receipt-owned mapping level, construct the typed value, and then run the same
complete validation used by canonical serialization before returning it.

Exercise dictionary and JSON decode, the existing identical-duplicate return in
`record_readiness_receipt`, and `read_receipt_store`. Cover unknown top-level and
nested keys, missing/wrongly typed fields, unsupported enums/schema, duplicate
check ids, invalid unavailable-value combinations, bounded text/receipt limits,
and secret-bearing content. Do not validate only the happy-path dataclass shape:
prove that a mutated payload which construction can accept is still rejected by
the shared semantic validator.

Preserve valid version-1 payloads and canonical byte identity. A malformed row
already present in a journal is evidence, not migration input: surface one
bounded `ReceiptValidationError` (or the existing typed unavailable wrapper where
that public read contract already requires it), and do not rewrite, delete,
quarantine, partially return or reinterpret the row. Do not introduce a second
receipt schema, permissive compatibility mode, credential inspection, journal
migration or provider call.

US4 has a merge-edge from the physically landed US2 implementation and owns its
correction under a new immutable story number. US3 has a merge-edge from US4 so
the remainder cannot complete or expose downstream readiness on a base that
lacks strict receipt readback. The already-landed US2 identity is not rewritten
or treated as accepted proof of this correction.

## US3: requirements and bounded static checks

Add optional `readiness` to schema v2 using the existing parser. Its closed keys:

- `required_tools`: at most 32 unique executable names, each 1–128 characters,
  matching `[A-Za-z0-9][A-Za-z0-9._+-]*`; default empty. These are executable
  names, not shell commands or paths. A required browser is declared by its
  installed executable name; no browser is assumed for every story.
- `static_cache_ttl_s`: integer 0–3600, excluding booleans; default 300.
  Zero disables reuse. This bounds static observations, not running work,
  recovery startup or review attention.

Unknown keys and malformed values fail configuration before execution. Omission
preserves existing manifests. Do not put new keys into this repository's active
manifest during the parser story; the worker upgrade precedes opt-in examples.
Document the additive grammar in
`specs/002-verification-gating/contracts/factory-yaml.md` and its current operator
usage in the new `docs/operator-readiness.md`; preserve historical scenarios.

Built-in role checks reuse supported adapters, frozen persona/route rules,
configured runtime requirements, redacted credential status and 191's private
scorer model catalog restriction. Executable lookup is a local filesystem check.
Only fixed, existing read-only version commands for supported clients may be
invoked; no operator-provided arguments, shell evaluation or provider request.
Bound each fixed probe to two seconds and the aggregate collection to ten seconds,
with killed/reaped probe children and explicit unavailable outcomes on timeout.
These probe bounds are implementation limits, not operator-interruption limits.

Unknown provider/account qualification stays unavailable and is labelled advisory
unless the role's existing or explicitly declared requirement makes it mandatory.
Known unsupported combinations and absent mandatory executables refuse. Do not
turn all offline provider uncertainty into a new refusal, or treat unknown as
available. A configured subscription login is not proof of eligible billing or
of the private judge role; 192/197 own their stronger client qualification.

Cache process-locally, bounded to 128 entries, using executable path/file identity,
configuration/standards fingerprints, receipt schema/check version, observed
boot/deployment and credential-owner generation. Use monotonic time for local
expiry and wall-clock timestamps only for display. Missing identity disables
reuse. Re-stat relevant executable/config identity on use. Credential owner-free
and current admission/fence results are never cached; read them at each effect.
Expired/unavailable results cannot become permissions.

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
15. **A correct selected path can carry a false reason.** Cross explicit absent
    overrides with both competing default directories and assert path, source,
    existence and unavailable reason as one internally consistent result.
16. **Write validation is not read validation.** A canonical serializer can be
    strict while a decoder constructs and returns an invalid dataclass or drops
    unknown fields. Mutate serialized payloads and exercise every public readback
    path, not only direct object construction.
17. **A malformed stored row is not migration permission.** Readback must fail
    closed with bounded typed evidence and leave the journal byte-for-byte
    untouched; never repair history as a side effect of observation.

## Preserved checks: Size, verification and rollout

Estimated total implementation plus compact proof: US1 20–35 KiB; US2 25–40 KiB;
US4 8–16 KiB; US3 30–45 KiB. These are estimates, not measured diffs. Split before
dispatch if the resolved bound cannot accommodate the real source and meaningful
evidence; do not compress tests or skip negative controls.

Use focused temporary-tree, journal, manifest/cache and actual caller tests,
then complete declared handoff gates. Independent verification and merge-group
checks remain unchanged. Evidence states source revision, exact command/result,
negative controls and any unavailable qualification. Fixtures must not contact
real providers, Temporal, Telegram, forge or operator stores.

Roll out additive schema/projection/parser support first, with US4's strict
readback correction landed before US3 or any receipt consumer proceeds. Upgrade
workers with a documented drain/restart barrier; no live code replacement during
an attempt. Enable receipt policy only for new executions after caller and replay checks.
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
required. Recheck implementation plus tests/evidence against the 64 KiB refusal
bound before dispatch; do not shrink required assertions to fit.
