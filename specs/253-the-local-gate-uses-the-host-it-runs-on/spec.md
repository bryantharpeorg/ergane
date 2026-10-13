---
state: landed
depends_on_landed: []
---

# The local gate uses the host it runs on

## Scope and authority

Approved by the Operator on 2026-10-13; see D-070. The Operator added it to 0.7 the same day (D-072), as the release's end-to-end epic and its test-speed improvement. It changes the reviewed local execution profile.

The factory's handoff gate is `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600` (D-071 raised it from 2,400 s as a stopgap until this story lands). It is nominally parallel, but every passing run recorded in the two current verification stores (237, 239, 240, 246, 235 and 251 attempts) took 1,713–2,311 s of its 2,400 s budget. Each failed run before tonight's fixes timed out at about 2,400 s, which cost a whole ladder attempt each time (235's first epic, 251's first epic). Hosted CI runs the same tests 8 wide and, after 251, predicts about 739 s.

The local gate is slow for four reasons, all visible in the source:

- **Four lanes on a 20-core, 121 GB host.** The only local profile is `local-4` (`scripts/ci_evidence/execution_profiles.py`). `parallel_gate.run` pins itself to the first four CPUs (`os.sched_getaffinity(0)[:4]`), and `consume` refuses any supervisor worker bound other than 1 or 4.
- **One lane is a serial tail.** The `exclusive-process-supervision` coupled group runs alone after the concurrent wave (`partition._make_plan` reserves the last executor for it). So the gate is three lanes wide, followed by the exclusive group.
- **The local packing has no real weights.** `parallel_gate.run` builds its timing record with `runner_class='local'`, and `timing_history.estimates` matches observations only by runner class. No local observation is committed, so every module gets the fallback estimate. The planner predicts about 82,222 s per local partition, and the real lanes came out at 1,537 / 2,298 / 1,447 s on one run.
- **Whole-module grouping locally.** 251 (FR-006) deliberately kept declared splits out of the local profile, because with no weights, per-test splitting made the packing worse. That leaves `test_219_validator_parity` (about 1,430 s hosted) as one indivisible local group, which floors the local gate at about 24 minutes whatever the width.

## User Scenarios & Testing

### User Story 1 - A story's local gate finishes in about a third of today's time (Priority: P1)

As an Operator, a dispatched story's handoff gate runs every collected test exactly once on this host in roughly 10–15 minutes rather than 30–38. A story attempt no longer loses its ladder slot to a 2,400 s timeout that comes from scheduling, not from the code.

**Independent Test**: Run the production local planner against this repository at the story's head with the committed hints, and read its predicted per-lane totals. Then run the unchanged handoff gate command once on the factory host and paste its supervisor record: lanes, CPU budget, per-worker wall seconds, total wall seconds and outcome.

**Acceptance Scenarios**:

1. **Given** the committed hosted timing observation and no committed local observation, **When** the production planner builds the local plan, **Then** module and per-test weights come from the hosted observation as relative costs rather than the unknown-module fallback. Every collected node is assigned exactly once, and the plan's largest concurrent lane is within 15% of the ideal share.
2. **Given** a worker whose environment declares `ERGANE_LOCAL_PROFILE` as one of the reviewed local profiles (`local-4`, `local-8`, `local-12`), **When** `parallel_gate` runs, **Then** it uses that profile's lane count and a CPU budget of the same size. With no declaration it uses `local-4`. An unknown name, or a profile needing more CPUs than the process's usable CPU set, is refused before any test runs. `consume` accepts exactly the declared profile's bound and still refuses any other. The exclusive coupled group still runs alone after the concurrent wave.
3. **Given** the declared split modules, **When** the local plan is built, **Then** `test_219_validator_parity` and `test_237_combined_pipeline` are split per test, as on the hosted profile. `test_233_activation_stage_regression` stays one whole-module group in both profiles.
4. **Given** the unchanged handoff gate command on the factory host with `ERGANE_LOCAL_PROFILE=local-12`, **When** it runs to completion on this story's head, **Then** it passes, with total wall time at most 1,200 s. The supervisor record and the host's peak memory during the run are pasted into the evidence.

## Functional Requirements

- **FR-001**: The local execution profile MUST be chosen per host from a reviewed, committed set: `local-4` (4 lanes, 4 CPUs), `local-8` (8, 8) and `local-12` (12, 12). The host declares its choice through the worker environment (`ERGANE_LOCAL_PROFILE`), the same way it declares `ERGANE_CODEX_OWNER_PATH`. With no declaration the profile is `local-4`, today's behaviour. Size MUST NOT be derived from the host at run time. A declared profile larger than the usable CPU set MUST be refused rather than oversubscribed, and an unknown name MUST be refused. `consume`'s supervisor-bound check MUST accept exactly the declared profile's values. The factory host declares `local-12`; that unit change is an Operator action after this story lands, not part of this diff.
- **FR-002**: When no local timing observation matches, the local planner MUST weight groups from the committed hosted observation as relative costs. Predicted local totals MUST remain labelled as hints, never as evidence of a pass.
- **FR-003**: Declared split modules MUST apply to the local profile once FR-002 weights are in place, superseding 251's FR-006. `test_233_activation_stage_regression` MUST stay whole in every profile, because its ~270 s module fixture is rebuilt in every process that holds one of its tests.
- **FR-004**: The handoff gate's command, its current D-071 timeout, its exactly-once completeness checks and the exclusive group's isolation MUST NOT change in this story. Only width, CPU budget, weights and grouping change. Reverting D-071's deadline is a separate Operator change after this story lands.
- **FR-005**: Existing refusals MUST remain: foreign or drifted profile, worker count different from the profile, overlapping exclusive allocation, invalid CPU budget, incomplete or duplicate assignment.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```
