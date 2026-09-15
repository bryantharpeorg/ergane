---
state: landed
# Source-attested 2026-09-15: US1 ade55145ebc69978aeb290dea3a5054e65fc8035;
# US2 433edfbed6e5d61980c2f19dfe78ac97f7157456; US3
# 885948368b4e71319fdd41011e7358a4b8baa351; US4
# 5c6d2bb41c1fe9c4b87e47464323464ea5eb35a4.
depends_on_landed:
  - 167-each-story-and-spec-keeps-an-audit-packet
  - 185-a-required-ci-gate-has-release-headroom
fixes:
  - attestation/a-redelivered-invocation-rewrites-its-frozen-launch-identity
  - attestation/a-reused-source-id-moves-usage-between-invocations
  - attestation/a-story-packet-includes-another-targets-judge-evaluation
  - attestation/a-zero-ladder-ordinal-is-rewritten-as-the-attempt-number
  - attestation/judge-launches-record-an-unresolved-runner-and-unknown-route
  - attestation/partial-usage-is-labelled-as-a-complete-token-total
  - attestation/the-workflow-never-supplies-launch-outcomes-to-the-journal
  - attestation/the-workflow-records-a-spec-path-as-an-immutable-revision
  - attestation/show-subject-uses-journal-wide-launches-after-target-selection
---

# Feature Specification: an audit packet keeps one frozen execution

**Created**: 2026-09-13

## Why this continuation exists

Spec 167 completed all six factory stories and landed through the normal merge
queue at exact buildout commit
`f1bad9a1912b704e9cd7675ba541b09d008ce339`. Its 76 focused attestation tests
pass on that exact tree. Independent final-head controls nevertheless reproduce
eight audit-integrity defects: seven reserved controls fail deterministically,
and an isolated story export includes a judge evaluation belonging to another
target when both targets reuse the same epic/node alias.

The existing story numbers are immutable, so this continuation receives four
small, merge-ordered stories. It repairs evidence acquisition and selection; it
does not replace the packet feature, repeat 167, or weaken the evidence needed
before the 134/167 packets can be attested for release.

All tests use temporary stores, synthetic identities and captured transports.
This spec authorizes no account access, provider call, registry write, worker
deployment, live route change, Docker operation, release publication or
operator-written production code.

## User Scenarios & Testing

### User Story 1 - Workflow evidence names what actually ran and ended (Priority: P1)

As an operator, I can trace every builder and judge launch to the immutable spec
revision it evaluated, the transport and route it actually used, and the ending
the workflow observed.

**Independent Test**: Run the real `EpicWorkflow` in a time-skipping test
environment through builder success, failure, timeout, cancellation, question,
judge scoring and landing recovery; inspect only the resulting typed issue and
teardown payloads plus the reopened journal.

**Acceptance Scenarios**:

1. **Given** criteria snapshotted for a dispatch, **When** builder and judge keys
   are issued, **Then** both records carry a 40-hex immutable Git object ID that
   is proven to contain those exact spec bytes, plus their existing content
   fingerprint; a filesystem path, current branch guess or unrelated target
   base is refused rather than labelled a revision.
2. **Given** the resolved judge persona and the HTTP scoring boundary, **When**
   its launch and evaluations are recorded, **Then** the journal names the
   actual scoring backend/runner and declared effective route instead of an
   unresolved runner or unknown route, without introducing a CLI process or
   changing judge routing.
3. **Given** every builder, judge and landing-recovery termination path, **When**
   teardown runs or is redelivered, **Then** the matching launch receives the
   normalized completed, agent-error, timeout, cancelled, question or
   pre-agent outcome and any available bounded reason; no ending is invented
   when the workflow does not know one.
4. **Given** an older workflow payload or replay, **When** the additive fields
   are absent, **Then** it remains decodable and follows its recorded legacy
   behavior without reading current Git state, registry state or wall time.

### User Story 2 - Redelivery cannot rewrite frozen ownership (Priority: P1)

As an operator, I can trust one invocation and one provider source identity to
retain the owner and ordinal first recorded for them, even when an activity is
redelivered with conflicting data.

**Independent Test**: Write one real temporary journal row, reopen it through a
fresh connection, redeliver identical and conflicting launch/source payloads,
and compare the complete typed row and database bytes after each transaction.

**Acceptance Scenarios**:

1. **Given** an existing launch invocation, **When** the identical issue payload
   is redelivered, **Then** recording is idempotent and preserves its frozen
   target, spec identity, workflow/run, node, ordinals, routing and ladder while
   separately linked usage/outcome fields remain monotonic.
2. **Given** that invocation with any frozen identity field changed, **When**
   redelivery arrives, **Then** the journal refuses the conflict atomically and
   leaves the original row, usage link and outcome unchanged.
3. **Given** an existing provider `source_id`, **When** an observation is
   redelivered for another invocation or source, **Then** it is refused rather
   than moving usage; an identical same-owner delivery remains idempotent and
   any permitted same-owner enrichment cannot replace an already observed fact.
4. **Given** the first configured ladder rung has ordinal zero, **When** its key
   is issued and the payload round-trips, **Then** zero remains zero; only an
   explicitly absent legacy ordinal may use the historical fallback, never
   Python truthiness.

### User Story 3 - Partial usage remains partial per dimension (Priority: P1)

As an operator, I see known usage values without having incomplete gateway or
Codex evidence presented as a complete token total.

**Independent Test**: Populate real temporary schema-v2 and current stores with
complete, partial and legacy gateway/Codex rows, read them without migration,
and compare each metric's value, completeness and derived totals.

**Acceptance Scenarios**:

1. **Given** a partial source row containing non-null prompt and completion
   values, **When** packet usage is projected, **Then** both values remain
   visible as known subtotals while their completeness is false and
   `complete_token_total` is absent.
2. **Given** a complete source row, **When** all required token dimensions are
   present, **Then** the complete token total is available while absent optional
   cache/request/spend dimensions remain explicitly unavailable.
3. **Given** Codex corroboration marked partial, **When** its non-null token
   values are read beside gateway evidence, **Then** those dimensions remain
   partial and the two sources are not relabelled, joined or summed together.
4. **Given** a populated legacy store, **When** it is read, **Then** existing
   values and explicit unknowns retain their historical interpretation and the
   database bytes remain unchanged.

### User Story 4 - A story packet contains only its selected subject (Priority: P1)

As an operator, exporting one target's story packet cannot disclose or attribute
a judge evaluation from another target merely because both executions reused an
epic and node name.

**Independent Test**: Create one isolated journal with two raw target identities
such as `org/repo` and `org-repo` that collide after filename sanitization,
sharing the same epic/node aliases but using distinct launch/evaluation
invocation IDs and planted markers; export and show each subject, inspect its
report and manifest, and verify both archives offline.

**Acceptance Scenarios**:

1. **Given** two distinct raw targets whose filesystem-safe spellings collide and
   whose executions share the same epic/node alias, **When** one story packet is
   selected, **Then** target ownership is decided by exact raw identity before
   any filename normalization and only evaluations linked to that subject's
   recorded launch invocation IDs appear; the other target's feedback,
   scenarios, delivery IDs and usage never appear in report or manifest bytes.
2. **Given** an evaluation whose alias matches but whose invocation has no
   selected subject launch, **When** export or show runs, **Then** it is excluded
   and any resulting missing evidence is explicit; alias-prefix fallback never
   manufactures ownership.
3. **Given** repeated scoring calls for a selected judge launch, **When** the
   packet is assembled, **Then** every and only that launch's evaluations remain
   ordered and attributable without deduplicating real calls.
4. **Given** unsafe subjects, output collisions, unrelated usage and selected
   revision data, **When** the repaired isolation controls run, **Then** the
   existing containment, no-overwrite, usage isolation and offline integrity
   behavior remains green.
5. **Given** one launch selected for the requested raw target beside any number
   of foreign launches, **When** `show_subject` decides subject absence,
   ambiguity, revision membership or the latest launch, **Then** every decision
   is made from that target-qualified selected-launch set only: one selected
   launch is not ambiguous because a foreign launch exists, and zero selected
   launches raise the typed no-subject error instead of indexing an empty set.

## Functional Requirements

- **FR-001**: Builder and judge launch records MUST carry an immutable Git
  revision proven to contain the snapshotted spec bytes and MUST retain the
  separate content fingerprint; mutable paths and unproved revisions MUST NOT
  be recorded as immutable identity.
- **FR-002**: Every known launch ending MUST reach teardown with its normalized
  outcome and available bounded reason across ordinary, question, kill,
  timeout, judge and landing-recovery paths.
- **FR-003**: Judge evidence MUST name the actual HTTP scoring backend/runner
  and effective declared route without changing routing or inventing a CLI.
- **FR-004**: Launch identity MUST be immutable after first insert; identical
  delivery MUST be idempotent, conflicting identity MUST be refused atomically,
  and usage/outcome updates MUST remain separate monotonic operations.
- **FR-005**: A provider source identity MUST NOT move between invocations or
  sources on conflict; same-owner redelivery MUST preserve every already
  observed fact.
- **FR-006**: Ladder ordinal zero MUST remain a valid first rung; legacy fallback
  MUST depend on explicit absence rather than falsey numeric evaluation.
- **FR-007**: Per-metric completeness and complete totals MUST honor source
  completeness; partial non-null values are known subtotals, not complete
  dimensions.
- **FR-008**: Story show/export MUST select judge evaluations through launch
  invocation identities qualified by exact raw target identity before any
  filesystem-safe normalization; sanitization may name an output path but MUST
  NOT establish target ownership, and a non-target-qualified alias prefix MUST
  NOT be used as ownership evidence. After selection, `show_subject` MUST use
  only the selected-launch set for no-subject refusal, ambiguity, revision
  membership, returned launches and latest-launch selection; journal-wide
  launch count or presence MUST NOT affect those decisions.
- **FR-009**: Existing schema-v2 stores and old Temporal payloads MUST remain
  readable without migration, guessed identity or current-state lookup.
- **FR-010**: Tests MUST exercise real workflow, journal, usage and archive
  seams with temporary stores; source-string assertions alone do not prove a
  repaired lifecycle or isolation boundary.
- **FR-011**: The repair MUST preserve key revocation, ladder charging, judge
  retry policy, usage source separation, packet reproducibility, containment,
  no-overwrite behavior and offline verification.
- **FR-012**: Tests and implementation MUST NOT read real credentials, contact
  providers/registries, alter routes, touch Docker, deploy a worker or publish
  packet/release bytes.
- **FR-013**: Each story's code, tests and compact evidence MUST remain below
  the 65,536-byte judge-input refusal; a timeout tail with prior failures MUST
  be treated as both behavioral evidence and runtime evidence.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-009, FR-010, FR-011, FR-012, FR-013]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-004, FR-005, FR-006, FR-009, FR-010, FR-011, FR-012, FR-013]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-007, FR-009, FR-010, FR-011, FR-012, FR-013]
US4:
  depends_on: []
  depends_on_merged: [US3]
  implements: [FR-008, FR-010, FR-011, FR-012, FR-013]
```

All four stories are merge-ordered because they share journal identities and
their later negative controls must run against the preceding landed repair.
If any assembled code, tests and evidence approach the 64 KiB ceiling, split
the remaining work under new immutable story IDs before dispatch.
