---
state: landed
depends_on_landed:
- 229-planning-only-changes-run-planning-checks
- 230-required-ci-proves-opened-pr-identity-and-keeps-failures
---

# Planning protects landed identities at the exact event base

## Proposed scope and authority

The Operator approved this exact new corrective scope 236 on 2026-10-04T16:53:04.597802+00:00.
The immutable reviewed trio and approval receipt are retained at `/home/admin/ergane-ops/0.7/pipeline-recovery-review-20261003/stage-b/236-admission-refinement-01/approval.json`.
Review input is protected `ergane-buildout` commit
`3f0bc0583864ae4c8b969a17586a82bb02de2baf`. D-064 and 229-US1-S2/FR-003
require protection of landed story identities. The current router instead
compares every story present in the base spec. Consequently PR784's separately
approved 233-S6 evidence-stage clarification is refused even though the
supported Git reader finds no landed 233 story at that base.

The proposed exception permits fingerprint refinement of existing unlanded
stories after supported planning reconciliation. It does not permit deletion
or renumbering of an existing story, editing a landed fingerprint, new
acceptance credit, or bypassing a failed route. This approval permits normal protected planning admission and factory
implementation; acceptance still requires every declared final gate. The operator prepares
planning and evidence; a factory node writes implementation code.

## User Scenarios & Testing

### User Story 1 - Planning uses actual landing facts at its frozen event base (Priority: P1)

As an Operator, I can refine an unlanded story through normal protected planning
while every genuinely landed story remains immutable at the same frozen base.

**Independent Test**: Execute the production guard and actual rendered router
command against real disposable Git histories for PR, merge-group and protected
push events. Use independent expected landing sets, with attributed,
historical, rescued and attested stories, mixed landed/unlanded stories, shared
requirements and deliberately incomplete or misleading history. Retain every
existing 229/230 protection and literal full fallback.

**Exclusions**: No live workflow, activation template, manifest, selector,
standards, shared landing library, model, credential, service or runtime policy
change; no historical decision or accepted story rewrite; no 233 implementation
change; no test removal, skip, weakened assertion or deadline increase.

**Acceptance Scenarios**:

1. **Given** a complete frozen Git base containing an existing unlanded story and a valid candidate that refines its criterion, **When** the real planning route validates the candidate and its actual corpus/release declarations for all three supported event shapes, **Then** that refinement passes without a false landed-identity refusal or full-suite invocation, while missing existing story keys and invalid trios, counts, hashes, graphs or schedules still refuse.
2. **Given** a story genuinely landed at the frozen base through observed attribution, historical merge, rescue attribution or existing attestation, **When** the candidate changes its criterion, implemented requirement body or Work Graph declaration, or removes the story, **Then** planning refuses the affected landed identity and never turns the refusal into successful fallback or acceptance.
3. **Given** one landed and one unlanded story in the same base spec, **When** a candidate refines only the unlanded story and then independently mutates a requirement shared with the landed story, **Then** the first valid candidate passes and the shared-requirement mutation refuses; a candidate's own state or attestation edits cannot erase base landing facts.
4. **Given** exact event base and tested candidate identities, **When** local or remote landing branches advance, candidate-only landing or attestation commits appear, or an origin ref named after the base SHA resolves elsewhere, **Then** eligibility remains bound to the exact base commit or refuses ambiguous resolution, never silently reading another branch or the tested candidate as the landing baseline.
5. **Given** missing or unreadable commits, incomplete shallow ancestry, a failed landing lookup, malformed returned landing identities or an invalid planning candidate, **When** the production boundary executes, **Then** unavailable history is not treated as a known empty landing set, a named failed check remains failure, and existing routing/full-fallback and command-evidence controls remain meaningful without network writes during fingerprint validation.
6. **Given** the returned correction and truthful completed builder evidence, **When** unchanged complete handoff gates and the independent pipeline evaluate the actual candidate, **Then** compact evidence binds real commands, source identities and positive/negative outcomes, marks future hosted results pending, and claims no acceptance or speed benefit; the Operator later requires actual native full-gate, independent Kimi PASS, protected head/merge-group/push and genuine attestation before acceptance.

## Functional Requirements

- **FR-001**: Fingerprint protection MUST use the supported landing reader against the exact validated event base without fetching, using all existing landing provenances and refusing an unavailable or ambiguous baseline.
- **FR-002**: Every base story key MUST remain present, and every genuinely landed base story MUST retain its criterion, implemented-requirement and Work Graph fingerprint; only unlanded fingerprints may be refined under otherwise valid planning reconciliation.
- **FR-003**: Mixed landed/unlanded specs and shared requirements MUST preserve landed protection, independently of candidate frontmatter, candidate-only history or moving branch refs.
- **FR-004**: Existing event identities, planning allowlist, supported validator, corpus/release/hash/count/edge/schedule checks and full fallback MUST remain; unavailable landing evidence MUST never authorize a planning PASS.
- **FR-005**: Real executable Git/event/command controls MUST preserve every existing relevant protection and independently exercise both allowed refinement and forbidden landed changes, including incomplete history and misleading refs.
- **FR-006**: Evidence MUST distinguish completed builder checks from later independent and hosted delivery receipts; acceptance MUST require every unchanged final gate and genuine per-story attestation, with no implicit activation, pilot, release or speed credit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```

## Post-return qualification

The Operator independently executes the returned command and negative controls
against frozen disposable histories, then proves the exact actual native and
three hosted delivery routes and attestation. Only after accepted 236 can the
unchanged approved 233-S6 wording be reconciled and resubmitted normally.
Its failed PR784 checks and all prior runs remain historical failures.

