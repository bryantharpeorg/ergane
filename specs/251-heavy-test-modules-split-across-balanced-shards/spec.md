---
state: landed
---

# Heavy test modules split across balanced shards

## Scope and authority

Approved by the Operator on 2026-10-12 as one of the two remaining 0.7 stories (with 235); see D-069. The required `test` check already runs every collected test across eight hosted partitions. Its wall time is set by the slowest partition, and the partitions are badly uneven. On push run 38281192433, test time per partition was 18.1 / 4.0 / 2.4 / 27.5 / 8.0 / 6.6 / 6.8 / 18.9 minutes: 92.3 minutes in total, about 27–30 minutes wall.

There are two causes:

- **Splitting:** grouping is whole-module, and the only way to split a module (`corpus_splits`) requires an isolation proof bound to the exact checkout and source hashes. That proof goes stale on every commit, so the split list has stayed empty. Three modules alone carry 51.8 test-minutes: `test_219_validator_parity` (23.8, 240 tests), `test_237_combined_pipeline` (15.6, one test 11.9) and `test_233_activation_stage_regression` (12.4, two tests ~6.1 each).
- **Timing hints:** the committed hints in `groups.json` `timing_history` cover too few current modules. Unknown modules are charged the largest observed group cost, so packing is close to arbitrary.

Replaying run 38281192433's own per-test timings through largest-first assignment on 8 shards shows what this story can reach. Whole-module grouping floors at 23.8 minutes. Per-test splitting of the three modules reaches 11.9 minutes, the single longest test.

This story balances the shards. It removes no test from the required check, adds no skip, and changes no gate, deadline, runner profile, workflow job graph or required-context name. Moving heavy tests to a separate lane is out of scope.

## Refinement 2026-10-12: test_233 stays whole, and the local gate is untouched

The first 251 epic built a correct hosted planner (predicted maximum 771.312 s). Its local full gate then timed out on all three launches. The retained records name two causes:

- `test_233_activation_stage_regression` has a module-scoped `activation_stage` fixture costing about 270 s. Splitting the module rebuilt it once per worker that held any of its tests (271.6 / 270.2 / 270.8 s in three workers).
- The local profile has no usable timing hints (the planner predicts 82,222 s per local partition), so its per-test packing was effectively arbitrary. One concurrent worker reached 2,298 s and left the exclusive group 97 s of the 2,400 s budget.

The Operator replayed the production hosted-8 planner on that epic's archived head (`archive/factory/251-heavy-test-modules-split-across-balanced-shards/us1/4844b36c837f`) with and without `test_233` in `split_modules`. The largest predicted partition was 771.3 s both ways. `test_233` is 742.2 s whole, almost all of it in two tests of about 365 s, so splitting it buys nothing on the hosted shards. The planned precursor story to share that fixture was dropped. This story instead keeps `test_233` whole (FR-002) and leaves local gate grouping exactly as before (FR-006). That archived head may be consulted, but this story's diff stands on its own evidence.

## User Scenarios & Testing

### User Story 1 - The slowest shard is close to the ideal share (Priority: P1)

As an Operator, a code-change PR's required `test` check finishes in roughly half today's wall time, while still running every collected test exactly once.

**Independent Test**: Run the production planner (`prepare_activation full-plan --profile hosted-8`, or `partition.build_plan` with the committed policy) against this repository at the story's own head, using the committed timing hints. Read the predicted per-partition estimate. Then run the existing completeness and refusal controls. No hosted run is needed for acceptance; post-landing wall time is an Operator observation.

**Acceptance Scenarios**:

1. **Given** the committed group policy and timing hints, **When** the production planner builds the hosted-8 plan for the repository at this story's head, **Then** every currently collected node id is assigned to exactly one partition and the largest predicted partition estimate is at most 780 seconds. The plan output, with all eight predicted totals, is pasted into `specs/251-heavy-test-modules-split-across-balanced-shards/artifacts/us1-evidence.md`.
2. **Given** a module declared splittable in the reviewed group policy, **When** the planner runs, **Then** each of its tests, parametrized or not, is its own scheduling group weighted by its own recorded duration. A module not declared splittable stays one whole-module group, and an undeclared non-parametrized split still refuses.
3. **Given** a split declaration that names an unknown module, a node id appearing in two groups, or a split module that is also a member of a coupled group, **When** the planner runs, **Then** it refuses with the existing kind of attributable `PartitionError`, and the remaining completeness, duplicate and coupled-group refusals behave as before.
4. **Given** the JUnit XML files of a completed hosted run, **When** the Operator runs the documented regeneration command, **Then** a hosted timing observation is produced in a form that `timing_history.estimates` accepts. It covers at least 95% of currently collected modules, with per-test durations for the declared split modules. Regenerating from the same inputs is byte-identical.
5. **Given** the committed group policy with its declared split modules, **When** the production planner builds the local-profile plan used by `parallel_gate`, **Then** every declared split module is still one whole-module group in that plan, exactly as if it were not declared, and every collected node is assigned exactly once.

### User Story 2 - Adding a spec does not break the shard-balance check (Priority: P1)

As an Operator, I can land a new spec without the required `test` check failing on 251's own balance bound.

**Independent Test**: Add one throwaway spec directory to a scratch copy of the repository, build the hosted-8 plan with the committed hints, and compare the largest predicted partition with the plan for the unchanged copy. Run `tests/test_251_balanced_shards.py` in both copies.

**Acceptance Scenarios**:

1. **Given** the committed hosted hints and a repository with one more spec directory than the hints were recorded on, **When** the production planner builds the hosted-8 plan, **Then** the largest predicted partition grows by no more than the new cases' own per-node estimates. Every whole module whose membership grew keeps its historical cost plus a per-node estimate for each added node, rather than the unknown-group fallback on top of its history.
2. **Given** that same repository, **When** `tests/test_251_balanced_shards.py` runs, **Then** it passes, and the live-repository bound stays at 780 s.
3. **Given** a module with no historical observation at all, or a module whose membership shrank or was replaced, **When** the planner runs, **Then** it keeps today's unknown-group fallback, so a genuinely new or rewritten module is still charged conservatively.

## Functional Requirements

- **FR-001**: The reviewed group policy MUST be able to declare whole modules as per-test splittable without a per-commit execution proof. The declaration lives in `scripts/ci_evidence/groups.json` and is reviewed through the normal PR. The commit-bound `_split_isolation` evidence requirement no longer gates declared module splits.
- **FR-002**: `test_219_validator_parity` and `test_237_combined_pipeline` MUST be declared splittable. `test_233_activation_stage_regression` MUST stay one whole-module group (see the refinement note below). Members of the existing `exclusive-process-supervision` coupled group MUST keep their coupling.
- **FR-003**: Committed hosted timing hints MUST be refreshed from a real hosted run's JUnit timings, by a committed, documented, deterministic command, so the planner weights the current suite rather than charging unknown modules the largest group cost.
- **FR-004**: The predicted largest hosted-8 partition MUST be at most 780 seconds. Every collected test MUST still run exactly once, under the unchanged required `test` context, aggregate completeness checks and job graph.
- **FR-005**: Existing meaningful refusal controls MUST remain: unknown node, duplicate grouping, coupled-group integrity, malformed or stale timing records, and completeness. Tests that pinned the removed commit-bound proof are replaced by controls for the declared-module rule, not deleted without replacement.
- **FR-006**: Declared splits MUST NOT make the local `parallel_gate` slower. The local execution profile keeps whole-module grouping for declared split modules, so its partition membership matches the policy without the declaration; per-test splitting applies to the hosted profile.
- **FR-007**: A whole module whose current membership is a superset of its recorded membership MUST be estimated as its recorded cost plus one per-node estimate per added node (the module's recorded per-node mean, or the hosted unknown per-node figure if larger), not as the unknown-group fallback plus its history. Shrunk, replaced or unrecorded modules keep the current fallback.
- **FR-008**: The live-repository ≤ 780 s check in `tests/test_251_balanced_shards.py` MUST pass on a repository with additional spec directories, without raising the bound or excluding modules.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
US2:
  depends_on: [US1]
  implements: [FR-007, FR-008]
```
