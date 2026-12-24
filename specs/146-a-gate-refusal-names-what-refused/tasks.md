# Tasks: a gate refusal names what refused

Read `plan.md` before starting. Two traps decide whether this spec works at all and
neither fails a test you would write by default. Trap 6: a new import in
`factory/workgraph/workflow.py` outside the
`workflow.unsafe.imports_passed_through()` block leaves a green suite and a dead
worker. Trap 7: there are four places an `AttemptRecord` is appended, the commit
you will read as the pattern populated two of them, and the fourth must stay empty
on purpose.

Tests are written first and must fail before the implementation that satisfies
them. Every acceptance scenario is provable from the diff, which is all the judge
sees; runtime evidence is committed as pasted output.

`[P]` marks tasks that may be written in parallel within their phase. Tasks
without it touch a region an earlier task in the same phase is already editing.

## Phase 1: User Story 1 — The gate result records the checks that refused it

### Tests for this story (write FIRST, must fail)

- [ ] T001 [P] [US1] (spec US1-S1, FR-001, FR-002, trap 5) Commit a fixture of
      real failure output from the recognised runner — pasted, not paraphrased —
      and assert that a non-zero-exit outcome carrying it becomes a `GateResult`
      whose recorded names are exactly the checks that summary printed, in the
      order printed.
- [ ] T002 [P] [US1] (spec US1-S2, FR-002, trap 5) **The control that keeps the
      recogniser honest.** Assert that an outcome whose output matches no
      signature produces no names and an `output_tail` unchanged from the
      command's own output. Include at least one line containing the word
      "failed" in prose, so a diff that started guessing fails here.
- [ ] T003 [P] [US1] (spec US1-S3, FR-004) Assert a gate that exited zero and
      passed records no names, even when its output quotes a failure summary — a
      green suite that printed the word refused nothing.
- [ ] T004 [P] [US1] (spec US1-S4, FR-003, trap 3) Given output long enough that
      the recorded tail dropped its earlier lines, assert every recorded name
      appears literally in that result's own `output_tail`. Assert containment per
      name, not a count: the point is that the operator can find each name in the
      evidence the row carries.
- [ ] T005 [P] [US1] (spec US1-S5, FR-005) Assert the names round-trip through
      `factory/verify/store.py:1091` — `_gate_to_dict` and
      `factory/verify/store.py:1105` — `_gate_from_dict`, and that a stored row
      lacking the field reads back as empty with no other field moved.
- [ ] T006 [US1] (spec US1-S6, FR-003, traps 4 and 13) Drive the shipped
      `SubprocessGateExecutor` and one second backend through the same
      `factory/verify/gates.py:1511` — `_run_watched` seam over one failing fixture
      command, and assert both results carry the same names. **Neither half may
      carry `@pytest.mark.skipif(not BWRAP_PRESENT, ...)`**: sixteen bwrap-guarded
      tests already skip on the host this gate runs on
      (`tests/test_sandbox_mount_set.py:156`), so a guarded assertion is a claim
      that never executes. A bwrap-driven assertion may be added beside this pair
      but may not replace it, and a test that calls the recogniser directly cannot
      satisfy this scenario — the claim is about where the derivation is applied.

### Implementation for this story

- [ ] T007 [US1] (FR-001, FR-002, trap 5) Add the recogniser module beside
      `factory/verify/gate_annotation.py`, modelled on
      `factory/verify/gate_annotation.py:113` — `matched_install_signature`: named
      runners and the exact shape each prints, returning an empty result where
      nothing matched. Do not add a runner you cannot paste real output for.
- [ ] T008 [US1] (FR-001, FR-005) Add the defaulted field to
      `factory/verify/models.py:362` — `GateResult` beside `worktree_writes`, with
      the docstring paragraph the neighbouring fields each carry.
- [ ] T009 [US1] (FR-003, traps 3 and 4) Call the recogniser from
      `factory/verify/gates.py:1583` — `_to_result`, over the **final** tail —
      after `factory/verify/gates.py:1652` — `_to_result` folds in the install
      annotation — and only for a non-PASS status. Not in any executor: three of
      them reach this one function.
- [ ] T010 [US1] (FR-005) Add the field to both store codecs with `data.get`
      reading absence as empty, and document that reading the way the codec
      documents `worktree_writes`. No schema migration: this is a JSON codec pair.

### Verification for this story

- [ ] T011 [US1] Paste, as committed evidence, one failing gate's recorded output
      and the names parsed from it, and one failing gate whose output matched no
      signature together with its empty name list and unchanged tail.

## Phase 2: User Story 2 — The operator reads what refused without re-running the suite

### Tests for this story (write FIRST, must fail)

- [ ] T012 [P] [US2] (spec US2-S1, FR-006) Given a verification result whose gate
      refused with two named checks, assert the attempt record's refusal line is
      the exact expected string, naming the gate, its status and both names, and
      that `factory/cli/nouns/build.py:1188` — `_query_status`'s JSON document
      carries it unchanged.
- [ ] T013 [P] [US2] (spec US2-S2, FR-008) Given a gate that refused with no
      recognised names, assert the refusal line still names the gate and its
      status and states that the check names were not recognised. Assert it is not
      empty and not `None`: an empty string reads as "nothing refused".
- [ ] T014 [P] [US2] (spec US2-S3, FR-008) **The control.** Given an attempt whose
      gates passed, assert the record carries no refusal line, so the field marks
      a refusal rather than annotating every row.
- [ ] T015 [US2] (spec US2-S4, FR-007, trap 7) Exercise all three append sites
      that hold a verification result — `factory/workgraph/workflow.py:2096` —
      `_run_node`, `factory/workgraph/workflow.py:2886` —
      `_apply_external_completion_if_present` and
      `factory/workgraph/workflow.py:4018` — `_recovery_attempt` — and assert each
      populates the refusal line, per attempt, on its own record. Not `[P]`: it
      drives three surfaces over one shared fixture.
- [ ] T016 [P] [US2] (spec US2-S5, FR-009, trap 7) Assert a node history recorded
      without the field replays and the status query answers with the refusal line
      absent, raising nothing. `AttemptRecord` is workflow state; an undefaulted
      field presents as a degraded `ergane build status`, not as a red test.
- [ ] T017 [P] [US2] (spec US2-S6, FR-010) Assert the escalation gate line carries
      the named checks as a marker beside the contention and writes markers at
      `factory/notify/messages.py:581` — `_gate_line`, and that a gate with no
      names gains no marker.
- [ ] T018 [P] [US2] (spec US2-S7, FR-007, trap 7) **The site that must stay
      empty.** Assert the unanswered-question FAIL appended at
      `factory/workgraph/workflow.py:2041` — `_run_node` carries no refusal line:
      no gate produced a result there, and a line invented for it would name a
      refusal that did not happen.

### Implementation for this story

- [ ] T019 [US2] (FR-006, FR-008) Add the shared derivation to the module T007
      created: given the attempt's gate results, return the refusal line or
      nothing. One function, spelled once, so the three call sites cannot drift.
- [ ] T020 [US2] (FR-006, FR-009, trap 7) Add the defaulted field to
      `factory/verify/models.py:1245` — `AttemptRecord`, following `model_alias`'s
      own docstring on why a history that predates a field must not be made to
      guess. Do **not** route the refusal through `attempt_note`
      (`factory/cli/nouns/build.py:738` — `_attempt_note_lines`): that is the
      latest attempt's single sentence, not a per-attempt record, and a refusal
      written there is overwritten by the next attempt.
- [ ] T021 [US2] (FR-007, traps 6 and 7) Call the derivation at the three append
      sites that hold a result, and **add its import inside**
      `factory/workgraph/workflow.py:119`'s
      `workflow.unsafe.imports_passed_through()` block. An import at the top of
      that file passes every test and kills the worker at boot. Leave
      `factory/workgraph/workflow.py:2041` — `_run_node` alone.
- [ ] T022 [US2] (FR-010) Append the names marker in
      `factory/notify/messages.py:581` — `_gate_line`, following the two markers
      already there, and keep it bounded the way the writes marker is bounded.

### Verification for this story

- [ ] T023 [US2] Paste, as committed evidence, the `history` entry a refused
      attempt now produces beside the one the ledger row recorded on 2026-08-25
      (`{'attempt': 1, 'judge_outcome': None, ..., 'verdict': 'FAIL'}`), and the
      rendered escalation gate line carrying the marker.

## Verification

- [ ] T044 The full gate command passes green.
- [ ] T045 The operator sequence in `plan.md` § "Verification the operator will
      run" is executed end to end. Step 1 — reading `ergane build status --json`
      for a node the gates refused — is the falsifiable test of this whole spec,
      because it is the 2026-08-25 reading run forwards.
