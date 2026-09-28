---
state: ready
depends_on_landed: []
---

# Diff admission and judge evidence have independent bounded budgets

## Authority and release boundary

The Operator approved these requirements and assigned this one-story change to
release 0.8 on 2026-09-25. It changes no model route and adds no judge pass,
file-type exemption, unrelated release feature or broad refactor. D-062 separately
authorizes a narrow incident correction during 0.7: base-seeded scratch measurement,
Ergane's output-first verification order with a post-gate recheck, and the identical
implementer preflight. This story consumes that landed baseline rather than
reimplementing it. Preferred warnings, independent complete-evidence capacity,
no-abridged-PASS controls and their activation remain in the future 0.8 boundary.

The governing values are exact bytes: 65,536 preferred assembled bytes, 98,304
hard assembled bytes for Ergane, and 131,072 bytes for the judge's complete
diff-plus-gate evidence. Repositories without a manifest override retain the
65,536-byte refusal default.

## User Scenarios & Testing

### User Story 1 - Bounded larger changes receive one complete review before expensive work (Priority: P1)

As an Operator, I can admit a readable Ergane change above the preferred size
without byte-shaving, while an actual oversize change fails early and every
admitted change reaches the existing judge with complete evidence.

**Independent Test**: Exercise the production manifest loader, scratch-index
worktree reader, early verification seam and actual prompt builder at exact
65,536, 65,537, 98,304 and 98,305-byte assembled boundaries, including an
untracked file, an unchanged base-tracked ignored file, bounded and overflowing
gate evidence, and the currently declared judge model and route.

**Exclusions**: No multi-pass judge, alternate model, route or persona change,
file-type exemption, generated-file carve-out, new service, release-scope
change, live-worker edit, active-attempt restart or cosmetic code compression.

**Acceptance Scenarios**:

1. **Given** no `diff_refusal_bytes` override, or Ergane's explicit override, **When** configuration is loaded, **Then** the default hard ceiling is 65,536 bytes, Ergane's is 98,304 bytes, the 131,072-byte judge evidence budget is independent, and neither value imposes the old `refusal >= judge budget` relationship.
2. **Given** tracked and untracked work at exact byte boundaries plus an unchanged base-tracked path that current ignore rules match, **When** size policy is evaluated through the production scratch-index reader, **Then** the canonical assembled diff including file listing and headers is measured once, the unchanged tracked path is not fabricated as a deletion, the untracked work is included, at or below 65,536 is ordinary, 65,537 through 98,304 emits an actionable warning, and 98,305 refuses with actual bytes, applicable limit and largest contributing files.
3. **Given** an attempt above its hard ceiling, **When** verification begins, **Then** the cheap size refusal occurs before any expensive gate or judge call; an admitted warning does not skip gates or change the final verdict path.
4. **Given** an assembled diff admitted under Ergane's 98,304-byte ceiling and complete gate evidence, **When** the existing judge prompt is assembled, **Then** the full diff and full gate evidence are present within the 131,072-byte evidence budget and no admitted review is marked complete after abridging either source.
5. **Given** complete diff-plus-gate evidence that cannot fit 131,072 bytes, **When** prompt assembly is attempted, **Then** the attempt reports the actual evidence size and budget explicitly and no judge PASS or complete-review claim is possible.
6. **Given** the unchanged current judge route and model, **When** the maximum admitted Ergane evidence and worst supported criteria/instruction envelope are checked, **Then** the resulting complete prompt fits the model's current context declaration without changing routing, and focused regressions preserve existing small-diff, hygiene, retry and receipt behavior.

## Functional Requirements

- **FR-001**: The preferred assembled size, repository refusal ceiling and judge evidence-input budget MUST be separate named values with no parser invariant requiring the refusal ceiling to equal or exceed the judge budget.
- **FR-002**: The undeclared repository refusal default MUST remain 65,536 bytes; `ergane.yaml` MUST explicitly declare 98,304 bytes; the judge's complete evidence budget MUST be 131,072 bytes.
- **FR-003**: Warning and refusal MUST use the existing canonical assembled-diff measurement and scratch-index worktree semantics, including untracked files, headers and the complete file listing; the scratch index MUST preserve unchanged base-tracked paths even when current ignore rules match them rather than fabricating deletions.
- **FR-004**: The size policy MUST run before expensive gates, warn only above 65,536 through the applicable ceiling, refuse above the ceiling, and report actual bytes, the relevant limit and bounded largest-file contributors without exemptions.
- **FR-005**: Every diff admitted under Ergane's 98,304-byte ceiling MUST reach the judge unabridged; complete gate evidence MUST share the independent 131,072-byte evidence budget, and overflow MUST be explicit and incapable of producing a complete-review PASS.
- **FR-006**: A committed check MUST prove the complete maximum prompt fits the current judge model declaration while preserving the exact configured model and route.
- **FR-007**: The implementation MUST preserve readable code, necessary focused tests and documentation; it MUST NOT add another judge pass, broad refactor, release change or advice to evade limits through cosmetic shrinking.

## Work Graph

```yaml
US1:
  depends_on: []
  implements:
  - FR-001
  - FR-002
  - FR-003
  - FR-004
  - FR-005
  - FR-006
  - FR-007
```

## 0.8 qualification and activation

When 0.8 schedules this story, factory acceptance requires the focused boundary
matrix, complete declared gate and existing judge. The Operator separately
proves exact candidate bytes, head CI, native merge-group CI, landed content and
a fresh empty-floor boundary. Only then may the supported worker deployment make
the exact landed revision current. Release 0.7 does not dispatch or activate the
independent-budget policy, and no running attempt is restarted to inherit it. The
D-062 correction has its own landing and safe worker-activation boundaries.
