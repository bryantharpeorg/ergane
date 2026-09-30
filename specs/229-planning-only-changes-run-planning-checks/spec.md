---
state: landed
# Attested landed 2026-09-30: US1 7b9317f7ce5722e6841684f1e12eff51afd2a440 (#728).
# Required PR/native checks and independent replay passed; factory PASS
# explicitly records judge UNAVAILABLE (ReadTimeout), not judge approval.
depends_on_landed:
- 219-validator-optimization-preserves-fresh-evidence
- 220-hosted-partitions-prove-complete-execution
---

# Planning-only changes run planning checks

## Authority and scope

On 2026-09-29 the Operator approved this bounded correction for 0.7: required
CI on pull requests, native merge groups and protected pushes may use real
planning checks for proven planning-only changes. Code, tests, configuration,
unknown paths and uncertain identity retain the full suite. The required check
is still named `test`. This is one new story, separate from 228's ordinary-code
routing and 221's performance pilot. Neither those scopes nor shadow activation,
worker/model changes, release actions or a local factory-gate change is granted.

## User Scenarios & Testing

### User Story 1 - Required CI validates planning changes without unrelated full-suite work (Priority: P1)

As an Operator, I can land a spec or release-planning change after checks that
validate its actual planning content, without repeatedly running unrelated
runtime tests at every GitHub event.

**Independent Test**: Execute the real routing/check command from the committed
workflow against disposable Git histories and actual small spec trios for all
three event shapes. Independently assert the selected commands and verdicts,
including a plan-plus-DAG patch, invalid planning content, mixed code changes,
native speculative content and deliberately broken routing evidence.

**Exclusions**: No general test-impact engine, dependency, credential, required
context or ruleset change; no marker/assertion removal, local gate reduction,
shadow/pilot activation, historical story rewrite or release permission.

**Acceptance Scenarios**:

1. **Given** exact available base and tested-checkout identities and a complete diff containing only the plan's allowed planning paths, **When** committed controls execute the real workflow route for pull-request, native merge-group and protected-push events, **Then** the required test job runs planning validation without invoking the full pytest suite, and its evidence identifies the actual candidate, base, event, changed paths and checks executed.
2. **Given** changed spec trios or release selection and DAG declarations, **When** the planning route executes supported validation and reconciles the affected corpus and declared graphs, **Then** valid planning passes while missing trios, dangling dependencies, changed landed-story identities, bad trio hashes, inconsistent graph edges, invalid schedules or false counts refuse; existing advisory and semantic-review-unavailable readings remain labelled honestly.
3. **Given** code, test, helper, configuration, governing, unknown or mixed paths, renames or deletions across classes, missing commits, dirty inputs or malformed and stale event identity, **When** the real router evaluates all affected paths and the tested candidate, **Then** it runs the unchanged full suite and reports why the planning exception was unavailable, and neither a partial path list nor a PR source head substituted for a native checkout can authorize the exception.
4. **Given** the committed required workflow and independently mutated command, condition or check outcomes, **When** executable policy controls exercise both routes, **Then** the required test job always exists, a failed or missing planning check cannot become success or silently select no route, a full-suite failure remains failure, and locked setup, event triggers, the 60-minute job deadline, current permissions and dormant shadow protections remain enforced.
5. **Given** the completed implementation and its compact committed evidence, **When** preserved and new focused controls plus the declared factory gate and independent pipeline run, **Then** the artifact names actual commands, candidate and policy identities, positive and negative results and observed timings without claiming a hosted speedup, and a new decision records only the approved planning-only exception to D-063.

## Functional Requirements

- **FR-001**: Required CI MUST classify the complete exact event-bound base-to-tested-checkout diff for pull-request, merge-group and protected-push events, preserving both sides of renames and deletions and refusing ambiguous identity as a planning exception.
- **FR-002**: Only the explicit planning-path allowlist MUST select planning checks; code, tests, shared helpers, standards, configuration, unknown input or mixed changes MUST retain unfiltered `uv run pytest -q`.
- **FR-003**: Planning validation MUST execute the supported validator and reconcile affected trios, corpus references, immutable landed-story identities and release selection/DAG declarations against actual source content; a refusal, missing check or malformed result MUST fail the required check.
- **FR-004**: The required `test` identity, triggers, locked dependency setup, existing job timeout and permissions MUST be preserved; the planning branch MUST not use skipped-job success, failure masking or an absent route as approval.
- **FR-005**: Committed executable controls MUST cover real Git/event/command boundaries and independent negative mutations while retaining compatible existing protections and every full-regression, local factory-gate and shadow-activation boundary.
- **FR-006**: Implementation evidence MUST distinguish observed local validation from hosted qualification, and the decision log MUST append the bounded approved exception without rewriting D-063 or historical acceptance evidence.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```

## Post-return qualification

The Operator independently replays the returned command and corruption controls,
then verifies exact-head and native merge-group checks and protected landed
content. Once implemented, a genuine planning-only follow-up must demonstrate
the hosted route before a hosted latency benefit is claimed. A local fixture
does not establish 221's pilot thresholds or grant release authority.
