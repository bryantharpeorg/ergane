---
state: landed
depends_on_landed: []
---

# A builder leaves the full suite to the factory

## Scope and authority

Bryan asked for this on 2026-12-06: slim down "multiple rounds of full
regression tests in the pipeline". He wants it refined and ready by the time
spec 275's build finishes, so it can be built next.

The Operator proposed keeping two full runs per story: the factory's own local
gate, and the merge-queue build that actually gates landing. Bryan answered
"Yes, draft it here".

**This spec removes the builder's own full run.** The builder runs its story's
development checks and stops. The factory runs the full declared gates on its
worktree right after, as it already does. Then the pull request's hosted CI
runs them, and the merge-group build runs them a final time and gates landing.

**Where this draft departs from the proposal.** The proposal also cut the pull
request's hosted full run. Refinement found that cut is a separate change, with
a far larger blast radius:
- `.github/workflows/test.yml` must equal `docs/ci/activation-template.yml`
  byte for byte. A sha256 of the whole workflow is frozen in
  `scripts/ci_evidence/prepare_activation.py`. Six test modules pin its job
  list, triggers and route table.
- On `pull_request`, CI checks out GitHub's synthetic merge commit, so nothing
  in CI computes the pull request head's tree today.
- The workflow has no token and no `statuses` permission.
- The factory's `Forge` has no way to post a status.
- The factory throws away the tree its gates ran on.
- A free rebase pushes a head that no gate ever ran on.

A defect there breaks the required `test` check for every pull request,
including the factory's own landings. It is left out of scope as its own spec.

D-090 lands with this spec's pull request. It supersedes 198 FR-001's advice
that a builder run "the complete declared handoff gates" before it stops.

## What was measured

A story's full regression runs, as of 2026-12-06:

| Run | Where | Time | Source |
| --- | --- | --- | --- |
| Builder's own `parallel_gate` | the worker host, inside the attempt | ~10 min of a ~23 min Sol attempt; 46 of ~50 min for Haiku on 142, which ran it twice | 270 US1 on 2026-11-01; 142 on 2026-11-24 |
| Factory gate (`ergane.yaml` `gates.test`) | the worker host, `local-8` | ~10–11 min | 270 US1 on 2026-11-01 |
| Pull request CI, route `active` | 8 hosted runners | ~21 min | #942's first run on 2026-12-06 |
| Merge-group CI, route `active` | 8 hosted runners | ~16–18 min | the last three `merge_group` runs before 2026-12-06 |

The builder's run sits on the critical path of every attempt and contends for
the worker host's CPU with every other node's gate, including other
repositories'. The pull request run delays queue entry for every story.

**What the builder's run buys.** On 142 US1 it caught a test that pinned an
enum's members before the factory gate did, which saved an attempt. Without
it, a miss like that costs a failed factory gate and a retry. This spec
accepts that trade. SC-003 measures it.

**What the pull request run buys.** It runs the same tests as the factory gate
on the same tree, on hosted runners instead of the worker host. The merge-group
build runs them again on the speculative merge, and that is the build that
gates landing. Cutting it is the follow-up named under Out of scope.

## User Scenarios & Testing

### User Story 1 - The builder stops after its development checks (Priority: P1)

As the Operator, I want a builder to run its story's focused development
checks and stop, and leave the full declared gates to the factory's run that
follows. Then an attempt no longer spends its own time and the host's CPU on a
full suite the factory runs again minutes later.

**Independent Test**: Assemble attempt prompts with `build_attempt_prompt` for
representative trios and read the text. No model call and no gate run.

**Acceptance Scenarios**:

1. **Given** any attempt prompt, **When** its inner loop is read, **Then** it advises focused development checks while editing and the story's development command before stopping. **And** it says the factory runs the complete declared gates on the worktree after the builder stops, and does not tell the builder to run them.
2. **Given** a task slice that tells the builder to run the declared gates, **When** the prompt is assembled, **Then** the inner loop says that the factory's run after the builder stops satisfies that task.
3. **Given** an attempt prompt with an output check command, **When** its exact output preflight is read, **Then** it tells the builder to run the check after its development command passes and again immediately before return, and no longer mentions running the complete declared handoff gates.
4. **Given** any attempt prompt, **When** its outer loop is read, **Then** it is unchanged: the gates run again after the builder stops, and required handoff gates and merge-group checks remain outside the builder's control.
5. **Given** every existing prompt suite, **When** it runs, **Then** it passes, except the three assertions the plan marks `replace`.

---

### User Story 2 - Refinement and scaffolds end a story at its development command (Priority: P1)

As the Operator, I want new specs to stop telling builders to run the full
gate. Then the guidance a builder gets from its task slice agrees with its
prompt, and the two do not argue (198's original complaint).

**Independent Test**: Scaffold trios with `scaffold_spec`, with and without
findings, and read the refine-spec skill's text. Then rerun the scaffold and
refine-spec suites unedited.

**Acceptance Scenarios**:

1. **Given** `scaffold_spec` for a new spec, **When** its `tasks.md` is built, **Then** its `## Verification` task reads `- [ ] Development command passes green; the factory runs the declared gates after you stop.` **And** the text `Final gate command passes green` appears nowhere in it.
2. **Given** `scaffold_spec` built from findings, **When** its `tasks.md` is built, **Then** each implementation task reads ``- [ ] T<NNN> Implement the fix for `<key>` and run its focused tests.``, and its `## Verification` task is the line US2-S1 names.
3. **Given** a demonstration scaffold, **When** its `tasks.md` is built, **Then** it is exactly what it was before this spec.
4. **Given** the refine-spec skill's `SKILL.md`, **When** its `## Separate checks by boundary` section is read, **Then** it says that `checks.handoff` names the declared gates the factory runs on the worktree after the builder stops. **And** it says a story's last task runs `checks.development`, and no task tells the builder to run the declared gates.
5. **Given** a refinement record, **When** it is validated, **Then** `checks.handoff` must still be the literal `declared_gates`, and `checks.independent` the literal `declared_pipeline`.

### Edge Cases

- A ready spec drafted before this one ends its slice with "Run the unchanged
  `declared_gates`". US1-S2's sentence tells the builder the factory's run
  satisfies that task, so no ready spec needs editing.
- A builder may still run the full gate on its own. Nothing forbids it, and
  nothing about the outer loop changes if it does.
- A story whose development command is the full suite in all but name still
  runs it. Refinement owns the size of `checks.development`.
- The output preflight (`ergane check output`) is not a gate. The builder still
  runs it before it stops.

## Functional Requirements

- **FR-001**: The attempt prompt's inner loop MUST advise focused development checks while editing and the story's development command before stopping, and MUST state that the factory runs the complete declared gates on the worktree after the builder stops.
- **FR-002**: The attempt prompt MUST NOT tell the builder to run the complete declared gates, and MUST state that a task asking for them is satisfied by the factory's run.
- **FR-003**: The exact output preflight MUST still be run before stopping and again immediately before return.
- **FR-004**: The outer loop, the gate boundary section, the judge's evidence and every verification step after the builder stops MUST be unchanged.
- **FR-005**: A scaffolded `tasks.md` MUST end a story at its development command, and MUST NOT tell the builder to run the gate command. A demonstration scaffold MUST be unchanged.
- **FR-006**: The refine-spec skill MUST say that `checks.handoff` is the factory's run after the builder stops, and that a story's last task runs `checks.development`.
- **FR-007**: The refinement record's `checks.handoff` and `checks.independent` rules MUST be unchanged.

## Success Criteria

- **SC-001**: After deploy, a builder transcript from the next Ergane epic shows no `parallel_gate` run started by the builder.
- **SC-002**: Median builder time per attempt on that epic falls by at least the gate's ~10 minutes, against 270 US1's ~23 minutes on Sol.
- **SC-003**: First-attempt factory-gate pass rate over the next ten Ergane stories is at least 70%, against a lifetime first-attempt pass of 77%. Below that, the Operator reports it to Bryan.
- **SC-004**: Every existing suite the plan lists passes, except the assertions the Refinement Record marks `replace`.

## Out of scope

- **The pull request's hosted full run.** It is a separate spec, for the
  reasons under Scope and authority. Its refinement starts from this spec's
  plan, "Follow-up: the pull request's run".
- The factory gate (`ergane.yaml` `gates.test`) and its `local-8` profile.
- The merge-group build, the route table and every CI file.
- Editing any other spec's `tasks.md`.
- The personal copy of the refine-spec skill under `~/.claude/skills`. The
  Operator reinstalls it with `ergane skills install` after landing.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-005, FR-006, FR-007]
  consumes: {}
```
