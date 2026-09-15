---
state: landed
# Source-attested 2026-09-15: US1 cae2cbe38b88eaae55442265a618709b30f9b06b.
depends_on_landed:
  - 181-an-audit-packet-keeps-one-frozen-execution
fixes:
  - attestation/show-revision-returns-launches-from-other-executions
---

# Feature Specification: a revision selects only its own launches

## Provenance and boundary

Release qualification at exact buildout `5c6d2bb41c1fe9c4b87e47464323464ea5eb35a4`
asked the supported landed CLI to show retained 181/US4 evidence at tested
revision `5ede38e93662e7db8d1646b45af6996ef33d65a1`. That revision belongs to one
judge launch, but the response returned all six same-subject launches from three
epic executions. The result repeated byte-for-byte. `show_subject` builds the
correct filtered list and then serializes the unfiltered list.

The shipped 181-US4 control used one selected-target launch beside one foreign
target launch. It proved target isolation, but could not expose a leak between
two executions of the same target/epic/node. This continuation adds that missing
dimension and makes the existing optional `--revision` contract true.

This is a one-story read-path repair. It changes no launch/journal schema,
packet-export accumulation, attachment, usage, judge, routing, worker, account,
landing, retention, or public-upload behavior. It does not fabricate historical
rows. Spec 167 remains un-attested until this repair lands and the retained
multi-execution probe passes independently.

## User Scenarios & Testing

### User Story 1 - A requested revision excludes other executions (Priority: P1)

As an operator, when I name a revision while reading a story subject, I receive
only the launches that actually match that revision.

**Independent Test**: Populate a temporary real journal with at least two
executions of the same raw target, epic and node. Give each execution distinct
launch outcomes and judge-tested revisions, invoke the real CLI with one
revision, and compare every returned invocation/run identity to independently
selected rows.

**Acceptance Scenarios**:

1. **Given** several launches share the exact target, epic and node but only one
   launch has the requested outcome, **When** `attestation show --revision` runs,
   **Then** the response contains that launch only; earlier and later execution
   identities are absent.
2. **Given** judge launches from several executions have evaluations at distinct
   tested revisions, **When** one tested revision is requested, **Then** only the
   launch whose own invocation has that evaluation is returned; alias similarity
   and another invocation's evaluation cannot establish membership.
3. **Given** more than one launch legitimately matches the same revision,
   **When** it is shown, **Then** every and only matching launch is retained in
   journal order and `latest_launch` is the last member of that filtered set.
4. **Given** same-subject launches exist but none matches the requested revision,
   **When** the read runs, **Then** it returns the existing typed
   `revision ... not found` refusal without an empty-list index or fallback.
5. **Given** the caller omits `--revision`, **When** the subject has multiple
   launches, **Then** the existing ambiguity refusal is unchanged; a single-launch
   subject, target isolation, unsafe-subject refusal, and read-only journal bytes
   remain unchanged.

## Functional Requirements

- **FR-001**: A non-null revision MUST filter the exact target/epic/node launch
  set before launch serialization and before selecting `latest_launch`.
- **FR-002**: A launch matches when its recorded outcome equals the requested
  revision or an evaluation owned by that launch's invocation names the requested
  tested revision; evaluation ownership MUST NOT be inferred from an alias.
- **FR-003**: The filtered result MUST preserve journal order, return every and
  only matching launch, and derive `latest_launch` from that result.
- **FR-004**: An absent match MUST retain the typed refusal. No-revision
  ambiguity, exact raw-target isolation, unsafe-subject handling, and the
  read-only contract MUST remain unchanged.
- **FR-005**: The repair MUST NOT change packet export semantics, stored schemas,
  existing rows, launch acquisition, usage/judge attribution, attachments,
  routing, or publication behavior.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```

## Success Criteria

- **SC-001**: A real CLI fixture with three same-subject executions returns no
  invocation outside the requested revision's independently computed match set.
- **SC-002**: The retained 181/US4 probe that returned six launches for one tested
  revision returns only the matching launch after landing.
- **SC-003**: All 134, 167, 181 and new 188 focused controls remain green; the
  full declared gate and independent judge pass without criteria drift.
- **SC-004**: The implementation and its tests stay well below the 65,536-byte
  judge-input refusal boundary.
