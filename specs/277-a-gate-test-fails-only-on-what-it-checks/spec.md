---
state: landed
depends_on_landed: []
---

# A gate test fails only on what it checks

## Scope and authority

Bryan asked for this on 2026-12-06, through the session that investigated the
day's recurring failures: "lets do the actual fix as a message to the operator
for refinement". The intent relayed with it: a missing timing should degrade
the shard balance, not the gate. He also adopted two interim habits until this lands: refresh the
hosted timings after a batch of landings, and count a spec's new test modules
at refinement.

Later the same day, after 276's gates failed again, he widened it: "test_234
if its that finicky we should modify it to get the intent, without the
fragility. test_251 - this is what i mentioned earlier we should re-design this
so that it doesnt keep happening". Then, when 276 US2's debugger traced a third
gate failure to the release workflow itself, he added it: "Add to 277 as US3".
So this spec fixes each way a gate test failed correct work on 2026-12-06, and
nothing else. US1 takes test_251's two ways, US2 takes test_234's one, and US3
takes the release path's.

**test_251's first failure: the coverage floor.** `tests/test_251_balanced_shards.py` fails when fewer than 95%
of the collected test modules have an entry in the committed hosted timings,
`scripts/ci_evidence/hosted-timings.json`. On 2026-12-06 that one assertion
failed four pieces of correct work, each at 501 of 528 modules (0.9489):
- 275 US1, in the factory gate;
- 276 US1 and 276 US2, in the factory gate;
- #941, in the pull request's hosted CI.

**Why a refresh does not fix it.** #944 refreshed the timings and landed as
`2751f48d`, taking coverage to 0.998. But a node's worktree base is pinned when
the worktree is made. The 276 nodes were cut from `8d7885a1`, before the
refresh, so they kept failing until their tests were moved into modules that
already had timings. Each of the three nodes that hit it cost a builder
question and an operator answer.

**Why the floor measures age, not quality.** A committed hosted observation is
complete by construction. `ingest_junit` refuses a refresh that is missing any
node of its run's inventory, or that has any failed case. So coverage below
100% only ever means modules collected after the refreshed run. Spec 251's 95%
was a property of a regenerated observation (251 US1-S4), and that property is
still enforced at regeneration. The test made it a standing rule on a committed
file that ages with every new test module.

**Why a missing timing is safe to plan around.** The planner already charges a
module it has no timing for: the hosted unknown-group fallback, the larger of
60 seconds and the 95th-percentile group cost. Every collected test still runs
exactly once. Only the balance of the hosted shards suffers, and the existing
780 s budget flag already reports a slow plan.

**This spec makes the coverage floor a flag**, like the 780 s budget beside it
(Bryan's ruling of 2026-10-15). D-091 lands with this spec's pull request.

**test_251's second failure: a file the index lists and the tree does not
have.** On 2026-12-06, 276 US2's third attempt failed the factory gate in
`test_extra_spec_keeps_hosted_balance_and_live_repository_check` with
`FileNotFoundError`. Its builder had staged
`tests/test_276_us2_scaffolds_end_at_the_development_command.py`, and then moved
those tests into `tests/test_doctor_scaffold.py` on the Operator's answer.
`git ls-files --cached` still listed the file, so the test's scratch copy tried
to copy it. The test means to copy the tree as it stands, including uncommitted
work. A file the tree no longer has is not part of it.

**test_234's failure: a deadline that races its own prefix.**
`tests/test_234_partition_result_capacity.py::test_large_failed_and_interrupted_results_stay_fail_closed`
failed three of the four factory gate runs on 276 that day (US1 attempts 1 and
3, US2 attempt 1), each with `KeyError:
'test_generated_capacity.py::test_interrupted_control'`. It passes alone, six
runs of six, in about 69 seconds.

Its interrupted run executes a generated suite of 6,000 trivial tests, so that
the result passes the old 1 MiB limit, and then a control test that hangs. The
control's entry arms a 5 second timeout, and that timeout is what should
interrupt the run. But the run also carries a 120 second overall deadline. The
recorder writes each of the 18,000 phase events durably. On a host running two
factory gates of eight workers each beside the builders, the prefix outlasts
120 seconds. The overall deadline kills the run after the result has passed
1 MiB, and before the control starts, so the control has no outcome to read.

**What test_234 checks, which US2 keeps.** A failed run and an interrupted run
whose results pass the old 1 MiB limit both stay fail-closed: their terminal
state and process status, no seal, the evidence digests, and the aggregate's
refusal. The interrupted result keeps the control's setup outcome, as the
recorder made it durable before the interruption.

**What US2 removes.** The race. The overall deadline becomes a backstop against
a hang, far above any loaded run, so only the armed timeout interrupts. The test
also checks that the control entered before it reads the control's outcome. A
run the backstop kills then fails by saying so, not with a `KeyError`.

**The release path's failure: a reader that quits before its writer.**
`tests/test_release_path.py` failed two of 276 US2's gate runs (attempts 1 and
4) with exit 141 and a producer that never reached its end. 276 US2's debugger
traced it, and its evidence holds a probe that reproduces it.
`.github/workflows/release.yml` reads the wheel's name with `unzip -p
"${WHEEL}" '*.dist-info/METADATA' | grep -m1 '^Name:'`, under bash's
`pipefail`. `grep -m1` exits at its first match, and `unzip` may still be
writing the rest of METADATA, 10,307 bytes for the current wheel. Its next write
gets SIGPIPE, and the step exits 141. The test's script mirror,
`_RELEASE_DRY_RUN_SCRIPT`, copies that line, so the gate fails when the timing
goes the wrong way. A real release can fail the same way.

The Operator's prototype on 2026-12-06 found a second defect on the same line.
A METADATA with no `Name:` line ends the step at once, because `grep` exits 1
under `pipefail` and `set -e`. The named refusal after it is never reached.

The wheel listing on the next lines already had this fixed: it is captured
whole, its status checked, and then scanned, and two long-listing tests hold it
there. US3 gives the METADATA read the same form, in the workflow and in its
mirror.

## User Scenarios & Testing

### User Story 1 - test_251 passes correct work, whatever the timings' age or the index's state (Priority: P1)

As the Operator, I want a story that adds a test module to pass the declared
gates and CI whether or not the committed hosted timings have been refreshed
since, and whether or not its builder deleted a file it had staged. Then stale
hints cost shard balance and a visible flag, never a failed gate, a builder
question or a moved test.

**Independent Test**: Run `tests/test_251_balanced_shards.py` on the current
tree and on a scratch copy with enough new test modules to bring coverage under
95%. No hosted run, no refresh and no model call.

**Acceptance Scenarios**:

1. **Given** a tree whose committed hosted timings cover fewer than 95% of the collected test modules, **When** the committed-plan check runs, **Then** it raises `HostedCoverageWarning`, naming the covered and collected module counts and the refresh pointer, **And** it passes.
2. **Given** that tree, **When** the hosted and local plans are built, **Then** every collected test is assigned exactly once, each plan validates, and each module added since the refresh carries the hosted unknown-group estimate.
3. **Given** coverage of exactly 95%, or 100%, **When** the coverage flag is checked, **Then** no warning is raised.
4. **Given** a tree that declares no hosted timing observation at all, **When** the committed-plan check runs, **Then** it fails, and the failure says no hosted timing observation is declared.
5. **Given** the unchanged repository, **When** `tests/test_251_balanced_shards.py` runs, **Then** every assertion other than the coverage floor holds as before: exact assignment, plan validation, eight hosted partitions, split-node costs, local whole-module grouping, the extra spec's growth allowance, the grown-module estimates and the 780 s budget flag.
6. **Given** a working tree where a file that git's index still lists has been deleted, **When** the extra-spec test makes its scratch copy, **Then** it leaves that file out, copies every other listed file, including uncommitted and untracked ones, and goes on to its own assertions.

---

### User Story 2 - test_234 interrupts its run only from the control, however busy the host (Priority: P1)

As the Operator, I want test_234's interrupted run to be interrupted only by the
timeout its control arms, never by the clock running out on the prefix. Then a
busy host makes the test slower, not red, and what it checks is unchanged.

**Independent Test**: Run `tests/test_234_partition_result_capacity.py` alone,
and run a small interrupted suite whose backstop expires before its control
enters. No model call and no Temporal server.

**Acceptance Scenarios**:

1. **Given** the generated suite and the hanging control, **When** the large-results test's interrupted run executes, **Then** its overall deadline is a 600 second backstop, and the run is interrupted by the timeout the control's entry arms.
2. **Given** an interrupted run whose backstop expires before its control enters, **When** the test checks the control's entry, **Then** it fails with a message saying the control never entered before the backstop, and no `KeyError` is raised.
3. **Given** the large-results test on an idle host, **When** it runs, **Then** every assertion it makes today still holds: both results pass 1 MiB, the terminal states and process statuses, no seal, the evidence digests, the aggregate's refusal, and the control's setup outcome.
4. **Given** the slow-prefix test, **When** it runs, **Then** it passes exactly as today.

---

### User Story 3 - The release path reads the wheel's name without racing its own pipe (Priority: P1)

As the Operator, I want the release workflow, and the mirror its tests run, to
read the whole of the wheel's METADATA before looking for its name. Then a
release never fails, and a gate never fails, because a reader quit early.

**Independent Test**: Run the release dry-run mirror with a controlled `unzip
-p` that writes the name first and then fills the pipe, one that writes no name,
and one that fails. Read the workflow's validation step and the mirror as text.
No tag, no credential and no publish.

**Acceptance Scenarios**:

1. **Given** a METADATA that names the package early and runs on past a pipe's capacity, **When** the dry run reads the name, **Then** the METADATA producer runs to its end, the name is `ergane-cli`, and the dry run reaches its no-publish `STOP:`.
2. **Given** a METADATA with no `Name:` line, **When** the dry run reads it, **Then** it fails with the existing wrong-name refusal, `VALIDATION-FAIL: wheel name is`.
3. **Given** a METADATA read that exits non-zero, **When** the dry run reads it, **Then** it fails, naming the unzip status.
4. **Given** the workflow's `Validate wheel and source distribution` step and `_RELEASE_DRY_RUN_SCRIPT`, **When** their text is read, **Then** neither pipes `unzip -p` into another command, and both capture METADATA whole before scanning it.
5. **Given** the release workflow's triggers, jobs, permissions, listing check, source distribution check and publish gate, **When** the existing release tests run, **Then** each passes as before.

### Edge Cases

- **A worktree pinned before a refresh.** Coverage counts the base's timings.
  Under 95% it flags, and the gate passes.
- **A renamed or moved module.** It counts as uncovered until the next refresh.
  The planner charges it the unknown-group estimate. It flags if it takes
  coverage under 95%.
- **Hints that rot badly**, for example to 60%. More modules get the fallback
  estimate. The hosted plan balances worse, and the 780 s flag likely fires as
  well. Nothing fails. Bryan's interim refresh habit is the remedy, and the
  flag's text names it.
- **A deleted or emptied hints file.** That is a broken refresh, not an aged
  one. It still fails (US1-S4).
- **A malformed hints file.** `timing_history.declared` and `unpack` still
  refuse it, as today.
- **A staged file that was then moved or deleted.** The scratch copy leaves it
  out, as `git add -A` in the scratch would record its deletion (US1-S6).
- **A broken symlink** in the tree. It exists as a link, so it is still copied
  as a link, as today.
- **A host so slow that the prefix outlasts the backstop.** The large-results
  test fails, saying the control never entered (US2-S2). That takes ten
  minutes, well inside the gate's own one-hour limit.
- **A real recorder hang** in the interrupted run. The backstop still ends it,
  later than before.
- **`ls dist/*.whl | head -n1`**, and the same for the source distribution.
  `ls` writes one short line in one write over a single file, so `head` cannot
  close the pipe on it mid-write. They stay as they are.
- **A METADATA with two `Name:` lines.** The first one counts, as `grep -m1`
  counted it.

## Functional Requirements

- **FR-001**: The committed-plan check in `tests/test_251_balanced_shards.py` MUST NOT fail because the committed hosted timings cover fewer than 95% of the collected test modules. It MUST raise `HostedCoverageWarning` and continue.
- **FR-002**: The warning MUST name the covered module count, the collected module count, the ratio, the 95% floor, and the refresh pointer `scripts/ci_evidence/hosted-timings.json (251 FR-003)`.
- **FR-003**: The committed-plan check MUST still fail when no hosted timing observation is declared.
- **FR-004**: Every other assertion in `tests/test_251_balanced_shards.py` MUST be unchanged, including the 780 s budget flag and the extra spec's growth allowance.
- **FR-005**: The planner, the timing history, the refresh command, `scripts/ci_evidence/hosted-timings.json`, `scripts/ci_evidence/groups.json` and every CI workflow and template MUST be unchanged, except the METADATA read in `.github/workflows/release.yml` that US3 changes.
- **FR-006**: The change MUST add no new test module.
- **FR-007**: The extra-spec test's scratch copy MUST leave out a path that git's index lists and the working tree no longer has, and MUST still copy every other listed path, including uncommitted and untracked ones and symlinks as links.
- **FR-008**: test_234's interrupted runs MUST carry a 600 second overall deadline, so that only the timeout the control's entry arms interrupts them. It MUST stay under the 900 second limit that `_worker` in `tests/test_220_partition_execution.py` puts on the whole subprocess.
- **FR-009**: Before test_234 reads an interrupted run's control outcome, it MUST check that the control entered, and a run the backstop ended MUST fail with a message naming the backstop, not a `KeyError`.
- **FR-010**: Every other assertion in `tests/test_234_partition_result_capacity.py` MUST be unchanged, including the generated suite's size, the 1 MiB checks and the armed 5 second timeout. The helpers in `tests/test_220_partition_execution.py` and the recorder under `scripts/ci_evidence/` MUST be unchanged.
- **FR-011**: The release workflow's validation step MUST capture the wheel's METADATA whole into a variable, check the unzip status, and then scan that variable for the first `Name:` line. It MUST NOT pipe `unzip -p` into another command.
- **FR-012**: A METADATA read that exits non-zero MUST fail the step, naming the unzip status. A METADATA with no `Name:` line MUST reach the existing wrong-name refusal.
- **FR-013**: `_RELEASE_DRY_RUN_SCRIPT` in `tests/test_release_path.py` MUST read METADATA the same way, and a test MUST check that neither the workflow step nor the mirror pipes `unzip -p` into another command.
- **FR-014**: Everything else in `.github/workflows/release.yml` MUST be unchanged: its triggers, jobs, permissions, required-check gate, listing check, source distribution check and publish gate.

## Success Criteria

- **SC-001**: On a scratch copy whose hosted timing coverage is under 95%, `tests/test_251_balanced_shards.py` passes and reports `HostedCoverageWarning`.
- **SC-002**: After this lands, no Ergane node gate and no pull request CI run fails on hosted timing coverage, on test_251's scratch copy, on test_234's large-results test, or on `test_release_path`'s SIGPIPE. The Operator checks the next ten Ergane stories.
- **SC-003**: The pull request changes no file under `scripts/ci_evidence/`, no CI template, and nothing under `.github/` except the METADATA read in `release.yml`'s validation step.

## Out of scope

- **Showing the flag somewhere it is read.** A pytest warning sits in the gate's
  output, which nobody reads unless a gate fails. Surfacing hosted coverage in
  the Operator's session brief or in `ergane findings` is a separate change.
  It is open question 1 in the plan.
- **Automating the refresh**, for example from each green push run. The refresh
  stays the Operator's documented command.
- **The 780 s budget**, already a flag since 2026-10-15.
- **The pull request's hosted run** (276's follow-up) and the frozen CI contract
  (D-067, D-068).
- **Moving tests back.** 275 US1 and 276 US1 placed their tests in modules
  that already had timings. They stay where they are.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-008, FR-009, FR-010]
  consumes: {}
US3:
  depends_on: []
  implements: [FR-011, FR-012, FR-013, FR-014]
  consumes: {}
```
