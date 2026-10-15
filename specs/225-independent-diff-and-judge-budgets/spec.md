---
state: landed
depends_on_landed: []
---

# Diff admission and judge evidence have independent bounded budgets

## Authority and release boundary

The Operator approved these requirements and assigned this change to release 0.8
on 2026-09-25. D-076 states 0.8's release scope as the stability plan's R1–R7
plus this spec; nothing here widens it. On 2026-10-14 the Operator ruled that:

- the undeclared refusal default stays at today's 98,304 bytes;
- the early refusal applies where the declared `verify` order runs `diff_check`
  first;
- FR-006 is met by a committed fit check over synthetic declared windows, with
  the real model proven by the Operator's release canary;
- the change splits into two stories, admission and then evidence, with the
  governance amendment landing with evidence.

This spec changes no model route and adds no judge pass, file-type exemption,
unrelated release feature or broad refactor. D-062 authorized a narrow incident
correction during 0.7, and it has landed: base-seeded scratch measurement,
Ergane's output-first verification order with a post-gate recheck, and the
identical implementer preflight (`ergane check output`). Both stories consume
that baseline rather than reimplementing it. D-066's identity-bound
complete-input grant for 237 is a separate admitted path and is not changed.

The governing values are exact bytes:

- 65,536 preferred assembled bytes for every repository;
- a 98,304-byte hard ceiling for repositories that declare none, matching
  D-060 and D-066–D-068;
- Ergane's explicit 98,304-byte declaration;
- 131,072 bytes for the judge's complete diff-plus-gate evidence.

## User Scenarios & Testing

### User Story 1 - An oversized change is refused early and a large one is warned, under independent named limits (Priority: P1)

As an Operator, I can admit a readable change above the preferred size with an
actionable warning instead of byte-shaving, while an actual oversize change is
refused before the expensive suite, and no limit is defined as another.

**Independent Test**: Exercise the production manifest parser, the scratch-index
worktree reader, `check_output`, `ergane check output`, the evidence store and
the real `_verify` order at exact 65,536, 65,537, 98,304 and 98,305-byte
assembled boundaries, including an untracked file and an unchanged base-tracked
file that a new ignore rule matches.

**Exclusions**: No judge prompt change, evidence limit, model or route change,
second preflight, workflow or activity edit, manifest edit, file-type exemption
or cosmetic code compression.

**Acceptance Scenarios**:

1. **Given** a manifest with no `diff_refusal_bytes` and this repository's `ergane.yaml` declaring 98,304, **When** each is loaded by the production manifest parser, **Then** both resolve to a 98,304-byte ceiling, the 65,536-byte preferred size is a separately named value, a declared ceiling of 65,536 (below the judge's 98,304-byte input limit) is accepted, and bool, null, zero and negative values still refuse by rule name, as committed tests assert.
2. **Given** tracked and untracked work assembling to exactly 65,536, 65,537, 98,304 and 98,305 bytes, plus an unchanged base-tracked file that a new ignore rule matches, **When** `check_output` measures each through the production scratch-index reader, **Then** the four results are as follows, as committed tests assert:
   - 65,536 bytes carries no warning;
   - 65,537 and 98,304 bytes pass with a warning naming the total, the 65,536 preferred limit and the largest files;
   - 98,305 bytes fails with a refusal naming the total, the 98,304 limit and at most five largest files;
   - the ignored base-tracked file appears in no patch and no listing.
3. **Given** Ergane's declared order `[diff_check, gates, judge]` and real worktree bytes, **When** the real `_verify` runs with the real output-check activity, **Then** a 98,305-byte attempt records zero `run_gates`, `read_worktree_diff` and `run_judge` calls, and a 98,304-byte attempt keeps its warning through the post-gate recheck and reaches the judge, as a committed workflow test asserts.
4. **Given** an admitted change above the preferred size, **When** `ergane check output` runs with pinned arguments and the stored verification row is read back, **Then** the command prints the warning and exits 0, the row round-trips the warning, a row written before this story decodes with no warning, and `decide_passed` ignores the warning, as committed tests and the pasted command output in `artifacts/us1-evidence.md` show.

### User Story 2 - Every admitted change reaches the judge with complete evidence or is refused before transport (Priority: P1)

As an Operator, I can trust that a verdict on an admitted change was formed over
the whole diff and the whole gate section, that evidence which cannot fit is
refused before any model is called, and that the standards say so.

**Independent Test**: Exercise the production `build_prompt`, the `run_judge`
activity and the workflow's refusal chain with a 98,304-byte assembled diff,
complete gate evidence, exactly 131,072 and 131,073 bytes of evidence, the
largest criteria set in this repository's corpus and the currently declared
judge persona.

**Exclusions**: No multi-pass judge, alternate model, route or persona change,
declared judge context window, change to the D-066 grant branch, new service,
release-scope change, live-worker edit or active-attempt restart.

**Acceptance Scenarios**:

1. **Given** a 98,304-byte assembled diff and complete passing gate evidence, **When** the production `build_prompt` assembles the ordinary judge prompt, **Then** the whole diff and every gate block appear unabridged, `truncated_input` is false, and the counted evidence is within the separately named 131,072-byte judge evidence limit, as committed tests assert.
2. **Given** diff-plus-gate evidence measuring exactly 131,072 bytes and then 131,073 bytes, **When** the ordinary prompt is assembled and the `run_judge` activity is driven, **Then** the first assembles whole, and the second raises before any transport call with the diff, gate, total and limit bytes in its message, as a non-retryable error that is not `JUDGE_UNAVAILABLE` and composes to no PASS, as committed tests assert.
3. **Given** the maximum admitted diff, complete gate evidence and the largest criteria set the production parser renders from this repository's specs, **When** the route-preserving fit check compares the assembled prompt with synthetic declared input windows, **Then** a sufficient window is accepted, an unknown or insufficient window refuses, and the `judge` entry in `personas.yaml` and the judge count are byte-identical, as committed tests assert. The real model's window is proven by the Operator's release canary, outside acceptance.
4. **Given** the assignment base's decision log and constitution, **When** this story's diff is applied, **Then** `docs/decisions.md` gains exactly one new entry after its last entry, Principle VIII states the independent 65,536 preferred, repository hard and 131,072 complete-evidence limits at the next minor constitution version, every earlier entry is byte-identical, and the governance test pins the new version while keeping its prior assertions, as committed tests assert.

## Functional Requirements

- **FR-001**: The preferred assembled size, the repository refusal ceiling and the judge evidence-input limit MUST be separate named values; no parser invariant may require the refusal ceiling to equal or exceed a judge limit.
- **FR-002**: The preferred size MUST be 65,536 bytes for every repository. The undeclared repository refusal default MUST remain 98,304 bytes by its own definition rather than as an alias of a judge limit. `ergane.yaml` MUST keep its explicit 98,304-byte declaration.
- **FR-003**: Warning and refusal MUST use the existing canonical assembled-diff measurement and scratch-index worktree semantics, including untracked files, headers and the complete file listing; the scratch index MUST preserve unchanged base-tracked paths even when current ignore rules match them rather than fabricating deletions.
- **FR-004**: The size policy MUST run before expensive gates wherever the repository's declared `verify` order runs `diff_check` first, as Ergane's does. It MUST warn only above 65,536 bytes up to the applicable ceiling, and refuse above the ceiling. It MUST report actual bytes, the relevant limit and bounded largest-file contributors, without exemptions.
- **FR-005**: Every diff admitted under a 98,304-byte ceiling MUST reach the judge unabridged; complete gate evidence MUST share an independent 131,072-byte evidence limit, and overflow MUST be explicit and incapable of producing a complete-review PASS.
- **FR-006**: A committed check MUST compare the complete maximum prompt with a declared judge input window, accepting a sufficient window and refusing an unknown or insufficient one, while preserving the exact configured model and route; the real current-model fit remains the Operator's release canary.
- **FR-007**: The implementation MUST preserve readable code, necessary focused tests and documentation; it MUST NOT add another judge pass, broad refactor, release change or advice to evade limits through cosmetic shrinking.
- **FR-008**: The constitution and the decision log MUST state the independent preferred, hard and complete-evidence limits in the same landing that makes the judge evidence limit effective, appending rather than editing landed entries.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
  - FR-004
  - FR-007
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements:
  - FR-001
  - FR-005
  - FR-006
  - FR-007
  - FR-008
```

US2 depends on US1's merge. Both stories write `factory/verify/diffbounds.py`,
although in disjoint functions. US2's evidence-limit constant also has to sit
beside US1's named values in that module.

## 0.8 qualification and activation

When 0.8 schedules these stories, factory acceptance requires each story's
focused controls, the complete declared gate and the existing judge. For each
landing, the Operator separately proves:

- exact candidate bytes;
- head CI and native merge-group CI;
- landed content;
- for US2, a real current-model maximum-prompt canary;
- a fresh empty-floor boundary.

Only then may the supported worker deployment make the exact landed revision
current. No running attempt is restarted to inherit the policy. The D-062
correction has already landed under its own boundaries, and this spec does not
re-activate it.
