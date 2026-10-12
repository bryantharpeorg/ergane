---
state: ready
---

# Heavy test modules split across balanced shards

## Scope and authority

Approved by the Operator on 2026-10-12 as one of the two remaining 0.7 stories (with 235); see D-069. The required `test` check already runs every collected test across eight hosted partitions. Its wall time is set by the slowest partition, and the partitions are badly uneven. On push run 38281192433, test time per partition was 18.1 / 4.0 / 2.4 / 27.5 / 8.0 / 6.6 / 6.8 / 18.9 minutes: 92.3 minutes in total, about 27–30 minutes wall.

There are two causes:

- **Splitting:** grouping is whole-module, and the only way to split a module (`corpus_splits`) requires an isolation proof bound to the exact checkout and source hashes. That proof goes stale on every commit, so the split list has stayed empty. Three modules alone carry 51.8 test-minutes: `test_219_validator_parity` (23.8, 240 tests), `test_237_combined_pipeline` (15.6, one test 11.9) and `test_233_activation_stage_regression` (12.4, two tests ~6.1 each).
- **Timing hints:** the committed hints in `groups.json` `timing_history` cover too few current modules. Unknown modules are charged the largest observed group cost, so packing is close to arbitrary.

Replaying run 38281192433's own per-test timings through largest-first assignment on 8 shards shows what this story can reach. Whole-module grouping floors at 23.8 minutes. Per-test splitting of the three modules reaches 11.9 minutes, the single longest test.

This story balances the shards. It removes no test from the required check, adds no skip, and changes no gate, deadline, runner profile, workflow job graph or required-context name. Moving heavy tests to a separate lane is out of scope.

## User Scenarios & Testing

### User Story 1 - The slowest shard is close to the ideal share (Priority: P1)

As an Operator, a code-change PR's required `test` check finishes in roughly half today's wall time, while still running every collected test exactly once.

**Independent Test**: Run the production planner (`prepare_activation full-plan --profile hosted-8`, or `partition.build_plan` with the committed policy) against this repository at the story's own head, using the committed timing hints. Read the predicted per-partition estimate. Then run the existing completeness and refusal controls. No hosted run is needed for acceptance; post-landing wall time is an Operator observation.

**Acceptance Scenarios**:

1. **Given** the committed group policy and timing hints, **When** the production planner builds the hosted-8 plan for the repository at this story's head, **Then** every currently collected node id is assigned to exactly one partition and the largest predicted partition estimate is at most 780 seconds. The plan output, with all eight predicted totals, is pasted into `specs/251-heavy-test-modules-split-across-balanced-shards/artifacts/us1-evidence.md`.
2. **Given** a module declared splittable in the reviewed group policy, **When** the planner runs, **Then** each of its tests, parametrized or not, is its own scheduling group weighted by its own recorded duration. A module not declared splittable stays one whole-module group, and an undeclared non-parametrized split still refuses.
3. **Given** a split declaration that names an unknown module, a node id appearing in two groups, or a split module that is also a member of a coupled group, **When** the planner runs, **Then** it refuses with the existing kind of attributable `PartitionError`, and the remaining completeness, duplicate and coupled-group refusals behave as before.
4. **Given** the JUnit XML files of a completed hosted run, **When** the Operator runs the documented regeneration command, **Then** a hosted timing observation is produced in a form that `timing_history.estimates` accepts. It covers at least 95% of currently collected modules, with per-test durations for the declared split modules. Regenerating from the same inputs is byte-identical.

## Functional Requirements

- **FR-001**: The reviewed group policy MUST be able to declare whole modules as per-test splittable without a per-commit execution proof. The declaration lives in `scripts/ci_evidence/groups.json` and is reviewed through the normal PR. The commit-bound `_split_isolation` evidence requirement no longer gates declared module splits.
- **FR-002**: `test_219_validator_parity`, `test_237_combined_pipeline` and `test_233_activation_stage_regression` MUST be declared splittable. Members of the existing `exclusive-process-supervision` coupled group MUST keep their coupling.
- **FR-003**: Committed hosted timing hints MUST be refreshed from a real hosted run's JUnit timings, by a committed, documented, deterministic command, so the planner weights the current suite rather than charging unknown modules the largest group cost.
- **FR-004**: The predicted largest hosted-8 partition MUST be at most 780 seconds. Every collected test MUST still run exactly once, under the unchanged required `test` context, aggregate completeness checks and job graph.
- **FR-005**: Existing meaningful refusal controls MUST remain: unknown node, duplicate grouping, coupled-group integrity, malformed or stale timing records, and completeness. Tests that pinned the removed commit-bound proof are replaced by controls for the declared-module rule, not deleted without replacement.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```
