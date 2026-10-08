---
state: ready
depends_on_landed: []
---

# Preserve roadmap signals received before the first workflow task

## Scope

One new US3 factory repair on protected base 4c5010cc53cf07158872741948e1a3a60a93940c. Initialization must not overwrite operator signals received before the first workflow task. The two affected integration modules must exercise the real Temporal backend while retaining their existing assertions and deadlines. This specification grants no execution authority; the operator's separate approval and finite admission bind execution.

## User Scenarios & Testing

### User Story 3 - Preserve early operator intent and verify the real workflow transition (Priority: P1)

**Acceptance Scenarios**:

1. **Given** paused carry-over and a resume recorded before the successor's first task, **When** the successor initializes and runs, **Then** resume wins and the workflow completes without a second resume.
2. **Given** carried state and ordered pause, resume, promotion, unpark or rescan signals before the first task, **When** initialization completes, **Then** each signal retains its existing meaning and order without losing carried landings or bounds.
3. **Given** the supplied authentic histories recorded by the old code, **When** the repaired workflow replays them, **Then** replay completes without nondeterminism; newly started runs receive the corrected initialization behavior.
4. **Given** both original pause/resume tests on the real Temporal dev server, **When** focused verification runs, **Then** they pass with all original queries, assertions, test IDs and deadlines intact, and startup/capture failures supply no skip or success.
5. **Given** the complete composed candidate guard, **When** the exact approved new paths are present, **Then** it admits only those paths and retains unapproved-path rejection and the exact inverse to the original historical tree.
6. **Given** the bounded evidence document, **When** reviewed in the diff, **Then** actual red/green regression output, historical replay results and fresh focused results are present and distinguished from the original CI failures and incomplete diagnostic trials.

## Requirements

### Functional Requirements

- **FR-001**: Initialization MUST preserve the ordered effects of pause_roadmap, resume_roadmap, promote_spec, unpark_spec and rescan received before the first workflow task. Carry-over restoration MUST NOT subsequently overwrite those effects. Preserve all carried landings, parked findings, promotions, bounds, query snapshots and existing operator semantics.
- **FR-002**: The repair MUST preserve deterministic replay of supplied pre-change authentic histories. Use an explicit Temporal version/patch boundary where a changed command sequence requires one. Existing payload decoding and direct zero-argument RoadmapWorkflow construction used by query tests MUST remain supported.
- **FR-003**: Add deterministic real-server regression coverage that records signals before starting the worker. The resume case MUST fail against the original implementation before its repair and pass afterward. Cover signal ordering and the other overwritten fields through meaningful runtime controls; avoid arbitrary sleeps as proof of ordering.
- **FR-004**: The repair MUST change only the module-local env fixtures in tests/test_ergane_roadmap.py and tests/test_roadmap_operator_surface.py to the SDK-owned real Temporal CLI dev server, version1.8.2, localhost, random port and UI disabled. Preserve their environment mapping, scripted-state reset, shutdown, existing test bodies, IDs, queries, assertions and deadlines. Require startup success without fallback, new skip/xfail or timeout retry.
- **FR-005**: The repair MUST extend only the exact composed-candidate path guard for the explicitly approved source, historical fixtures, evidence and planning paths. Preserve its original test ID, frozen0662a44 historical baseline, prior required owners, meaningful unapproved-path refusal, binary inverse and historical tree equality. Preserve every selector and landed-decision invariant.
- **FR-006**: The repair MUST commit the two supplied authentic historical fixture files unchanged and bounded exact fresh verification output in docs/237-us3-roadmap-signal-initialization-evidence.md. Distinguish original query transport timeouts, the separately confirmed initialization overwrite, local platform limits and incomplete real-server diagnostics. Claim no fresh native, hosted, attestation or pilot success from historical evidence.

## Work Graph

```yaml
US3:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
  timeout: 3600
  persona: implementer
```
