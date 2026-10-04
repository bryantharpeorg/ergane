---
state: ready
depends_on_landed:
- 198-refinement-reconciles-instructions-tests-and-shared-ownership
- 201-runtime-bindings-and-readiness-evidence-are-reusable
- 202-batch-records-and-quiet-observation-have-durable-identity
- 195-a-launch-proves-its-runtime-policy-and-capabilities
- 205-operator-context-and-memory-retain-scope-and-provenance
- 221-protected-ci-pilot-measures-real-landing
- 220-hosted-partitions-prove-complete-execution
- 234-partition-results-fit-current-suite
- 233-generated-activation-preserves-policy-regression
- 235-sandbox-temporary-files-use-private-disk-storage
---

# Q-0.7 — Bounded smaller-release qualification

## Authority and evidence boundaries

`state: ready` records planning readiness for this trio. Selection in the
approved release graph and dispatch remain separate Operator decisions.
Read [the shared contracts](../../docs/ci-q07-refinement-2026-09-22/contracts.md)
and the story's plan before implementation. The approved selection and deferred ledger are recorded in
`docs/operator-release-2026-09-19/release-packages.json`; its five accepted core
specs contain 20 immutable story identities, separate from the admitted CI and
qualification stories. Use the current approved graph without inferring further admission.

Implementer acceptance is demonstrated by committed code/tests and bounded artifacts.
Future PR, native merge-group, landed-tree and release evidence is collected by the
Operator after the node returns. Never require a future landing as a pre-PR judge
scenario. Historical accepted evidence and landed identities are immutable.

## User Scenarios & Testing

### User Story 1 - The smaller candidate has exact included and deferred evidence (Priority: P1)

As an Operator, I can see precisely which accepted work the smaller 0.7 candidate contains and which capabilities remain inactive.

**Independent Test**: Validate candidate manifests with exact commit ancestry and accepted-evidence fixtures, including physically landed but unaccepted work, deferred capabilities and differing CI retention choices.

**Exclusions**: No attestation, accepted-ledger edit, deleting landed content or full-release pilot substitution.

**Acceptance Scenarios**:

1. **Given** accepted evidence for 198, 201, 202, 195 and 205 plus an exact candidate and retained CI packet, **When** the committed candidate-manifest tests run, **Then** the five existing specs and their 20 current story identities are pinned, every required acceptance is checked and CI configuration has exact revision/policy provenance.
2. **Given** 195 scorer activation requires deferred 194 or 202 foundations have incomplete consumers, **When** capability fixtures are evaluated, **Then** the candidate retains compatible inactive behavior and cannot advertise the deferred end-to-end operator release.
3. **Given** 205 original stories are physically landed but corrective proof is missing, or candidate and landing evidence differ, **When** the acceptance fixtures run, **Then** qualification holds until all nine controls pass on both exact trees and original accepted evidence remains unmodified.
4. **Given** 216, 217, 199, 200 or other deferred work is supplied as a required dependency, **When** the bounded-scope tests run, **Then** it is refused as scope widening; already-present bytes are inventoried honestly rather than claimed removed by a release label.

### User Story 2 - The smaller release proves its actual source boundaries (Priority: P1)

As an Operator, I can verify the accepted smaller capabilities through their actual callers and counterexamples.

**Independent Test**: Run the fixed bounded catalogue through actual landed caller APIs with disposable stores/providers and validate per-case provenance and failure controls.

**Exclusions**: No package build, version change, service call, deferred consumer or full-release 199 pilot.

**Acceptance Scenarios**:

1. **Given** the fixed smaller-release catalogue and exact candidate manifest, **When** committed caller tests run, **Then** 198 prompt/refinement behavior, 201 receipt/readback/readiness, 202 records/journal/quiet observation and 195 builder/scorer/activity identity have complete attributable outcomes.
2. **Given** all nine 205 corrective controls and original suites, **When** the committed qualification harness checks evidence, **Then** every control has exact candidate and landing proof and an independent negative case; physical landing alone cannot satisfy acceptance.
3. **Given** wrong host/revision, malformed receipt, duplicate action, unchanged wait or crossed memory scope, **When** negative controls exercise real boundary fixtures, **Then** each unsafe behavior is detected through its real owner without live mutation, provider calls or synthetic success.
4. **Given** missing caller proof, skipped required cases, absent correction or deferred activation, **When** the packet checker fixtures run, **Then** qualification holds with named gaps and cannot turn a foundation into an enabled deferred end-to-end capability.

### User Story 3 - Portable artifacts match the bounded release claims (Priority: P1)

As an Operator, I can install the smaller candidate away from its checkout and verify exactly the supported package behavior.

**Independent Test**: Build the wheel and sdist-rebuilt wheel in temporary directories, install both outside source, exercise installed commands/payloads and refuse wrong-version or missing-resource controls.

**Exclusions**: No publication workflow, version bump, container release, 199 pilot, service deployment or new product API.

**Acceptance Scenarios**:

1. **Given** a declared 0.7 candidate release identity and the candidate manifest, **When** committed package tests build and install artifacts, **Then** wheel, rebuilt sdist wheel, installed version surfaces, persona/skill payloads and scoped support claims agree with that identity without source-tree imports.
2. **Given** a missing persona or skill reference, stale version surface or source-only import, **When** committed portable-install controls run, **Then** the package check fails through the installed boundary without source-tree fallback or weakened inventory assertions.
3. **Given** legacy installations and required release-path controls, **When** committed upgrade and no-publication tests run, **Then** existing compatibility fixtures and protected manual/tag-only publishing rules are preserved and no broader host/container support is claimed.
4. **Given** historical full-release assignment and current smaller scope, **When** the committed documentation and policy tests inspect the prospective release decision, **Then** a new immutable decision preserves D01-D47 and moves the full 199/216/217 qualification assignment to 0.8 while naming only the smaller candidate claims and preserving history.

### User Story 4 - A final evidence packet distinguishes qualification from permission to release (Priority: P1)

As an Operator, I receive a reviewable PASS or HOLD for the exact smaller candidate without triggering any release action.

**Independent Test**: Run a pure report command over complete, tampered, stale, partial and conflicting candidate/package/CI packets and compare immutable JSON/Markdown results.

**Exclusions**: No promotion, tagging, publication, graph admission or accepted-evidence mutation.

**Acceptance Scenarios**:

1. **Given** complete candidate, package, actual boundary, retained-CI and accepted 219-US4 complete-regression evidence, **When** the committed report fixtures evaluate it, **Then** matching accepted evidence yields qualification PASS only with the exact candidate commit/tree, policy digest, raw node outcomes and complete routine-plus-extended execution, separately reported expected live skips, source hashes, case coverage and limitations; no effectful release action is invoked.
2. **Given** a different landing tree, stale acceptance, failed required check, missing negative control or incomplete artifact, **When** report evaluation runs, **Then** it yields HOLD with the exact reason and cannot substitute nearby candidate evidence or test counts.
3. **Given** serial fallback, shadow-only, inert preparation or qualified active hosted configuration, **When** the CI-retention tests evaluate it, **Then** only active concurrent PR and merge-group verification with exact 221 actual-pilot proof of all three thresholds and keep-active authority can qualify, and every other configuration yields HOLD while preserving its safety evidence.
4. **Given** existing output, changed evidence, interrupted write or malicious report text, **When** the committed output tests run, **Then** identical content is idempotent, conflicting overwrite refuses, incomplete output cannot appear complete and rendering executes nothing; PASS grants no promotion/tag/publication authority.

## Functional Requirements

- **FR-001**: The implementation MUST require accepted 198, 201, 202, 195 and 205 evidence and an exact active concurrent PR/merge-group CI configuration with accepted 221 speed/cost evidence and retention authority, without depending on 216, 217, 199 or 200.
- **FR-002**: The implementation MUST preserve every story identity and accepted evidence, distinguish physical ancestry from acceptance, and expose dark/deferred capabilities and all unexplained candidate changes.
- **FR-003**: The implementation MUST qualify every required bounded source behavior through actual owning callers and independent negative controls, retaining exact case and revision provenance.
- **FR-004**: Require all nine 205 controls on candidate and landing plus original suites; missing or failed source proof MUST hold qualification without changing accepted history.
- **FR-005**: Qualify wheel, rebuilt sdist wheel and installed command/resource boundaries at the explicit candidate identity; wrong identity or missing payload MUST fail.
- **FR-006**: Append a new immutable smaller-release assignment decision without editing historical decisions or activating deferred consumers; published support claims MUST be no broader than tested capabilities.
- **FR-007**: The implementation MUST emit consistent immutable JSON/Markdown qualification verdicts for the exact final candidate, consuming accepted 219-US4 complete-regression verification with exact commit/tree, policy, workflow run/attempt, raw node/phase outcomes, terminal summary, pytest exit and artifact hashes. Routine or targeted admission alone, a neighboring revision, or any absent, failed, incomplete, unexpectedly skipped, stale or foreign evidence MUST yield HOLD.
- **FR-008**: Separate evidence PASS from human release decisions; promotion, tagging and publication MUST remain independently authorized actions.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
US2:
  depends_on: []
  implements:
  - FR-003
  - FR-004
  depends_on_merged:
  - US1
US3:
  depends_on: []
  implements:
  - FR-005
  - FR-006
  depends_on_merged:
  - US1
US4:
  depends_on: []
  implements:
  - FR-007
  - FR-008
  depends_on_merged:
  - US2
  - US3
```

## Post-return qualification and dispatch holds

After Q implementation lands, pin the final smaller candidate and collect its exact source, package, PR, merge-group and push evidence. The candidate release identity must be separately set through the normal authorized release process. Promotion, tagging and publication are separate human decisions.
