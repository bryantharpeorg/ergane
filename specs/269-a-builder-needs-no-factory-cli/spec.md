---
state: landed
depends_on_landed: []
fixes:
- workgraph/attempt-prompt-tells-builders-to-run-an-ergane-cli-they-do-not-have
---

# A builder needs no factory CLI

## Scope and authority

Bryan asked for this on 2026-10-30, as option A of two the Operator put to him:
"I don't want the builders to have the cli." The prompt stops telling an
implementer to run `ergane check output`. It tells the implementer the base,
the write scope and the ceiling the factory will measure against, and says that
the factory measures natively after return. Constitution Principle VIII is
amended to match (2.20.0, D-081). The amendment and D-081 land with this spec's
pull request, so a factory older than this spec already has a rule for a
prompt that still carries the command. The code change is this spec's one
story.

262 to 267 are earmarked by the 2026-10-16 cleanup plan, and 268 is the roadmap
replay fix.

## What happened

**The instruction (since #709, 2026-09-28).** Every implementer and recovery
prompt carries an `## Exact output preflight` section. Inside it is a literal
command: `ergane check output . --base-ref <ref> --write-scope <scope>
--diff-size-limit <bytes>`. Principle VIII and D-062 rule 4 require the
implementer to run it before the complete suite and again before return.

**What a builder actually has.** The agent sandbox provides no `ergane`.
- On Ergane's own repository the command "works" only because the worktree is
  the CLI's source. The builder runs its own unfinished copy, through `uv run`
  or the worktree's `.venv`. Landed evidence shows 35 such runs.
- On any other target there is nothing to run. On 2026-10-30, plate-solver's
  epic-012 shows both outcomes:
  - **us1 dug.** It found a cached `ergane_cli` 0.8.0 wheel under the host's
    `~/.cache/uv`, which the agent boundary binds so that `uv` works, and ran
    that.
  - **us2 asked**, and parked on question `801e6a4be499`: "The required output
    preflight remains blocked: `ergane` is unavailable."

In neither case was the check the factory's.

**What the factory already does.** Verification runs `check_output` natively,
over the frozen base, the ignore rules, the assembled representation and the
declared ceiling. A target that declares `verify: [diff_check, gates, judge]`,
as Ergane does, has an over-ceiling change refused before any gate runs. The
builder-side run adds early feedback and no safety.

## User Scenarios & Testing

### User Story 1 - A builder is told the ceiling, not a command (Priority: P1)

As an Operator, I want an implementer's prompt to tell it the base, write scope
and ceiling the factory will measure against, with no `ergane` command. Then no
builder, on any target, asks for the factory's CLI or goes looking for one.

**Independent Test**: Assemble a prompt with the new ceiling input and compare it
with today's command input. Then run the epic interpreter with the real
workflow, a first attempt and a recovery attempt. Then rerun test 238's
production prompt cases, whose faked `workflow.patched` reports only the old
markers.

**Acceptance Scenarios**:

1. **Given** a prompt assembled with an output ceiling of base `aaaa…` (40 hex), write scope `worktree` and 98,304 bytes, **When** it is rendered, **Then** it has an `## Output size` section, placed before `## If you are blocked, ask the operator`. That section states the base, the write scope and `98304` bytes (96 KiB), and says the factory measures the change itself after return. It says the implementer is not given the factory's CLI and must not look for one. It says required tests and negative controls are never removed to make room. **And** the prompt contains neither `## Exact output preflight` nor the string `ergane check output`.
2. **Given** a prompt assembled with neither a ceiling nor a command, **When** it is rendered, **Then** it is byte-identical to today's prompt with neither: no size section at all.
3. **Given** an epic run by the real `EpicWorkflow` whose first attempt is refused for size and whose second passes, and an epic whose landing rejection drives a recovery attempt, **When** the attempts' prompts are read, **Then** each carries `## Output size` with that attempt's base and the request's limit, and none contains `ergane check output`.
4. **Given** a granted complete input whose output grant is 524,288 bytes, **When** the attempt's prompt is rendered under the new marker, **Then** its `## Output size` section states `524288`, not the ordinary 98,304.
5. **Given** a history recorded before the new marker, where the old `attempt-output-preflight-v1` marker is present and the new one is absent, **When** that dispatch renders its prompt, **Then** the prompt carries today's `## Exact output preflight` section with today's command, byte for byte. Test 238's six production prompt cases pass unedited.

## Functional Requirements

- **FR-001**: An attempt prompt rendered under the new `workflow.patched` marker MUST carry no `## Exact output preflight` section and no `ergane check output` string, on a first attempt and on a recovery attempt.
- **FR-002**: That prompt MUST carry an `## Output size` section stating the frozen base ref, the write scope and the ceiling in bytes (and KiB). The ceiling MUST be the same value the old command would have carried: the granted output bytes when a complete-input grant is admitted under its marker, otherwise the request's ordinary refusal bytes. The section MUST sit where the old one did: after the gate boundary and before the operator-question section.
- **FR-003**: The section MUST say that the factory measures the assembled change itself after return, and that this measurement is the only one that counts. It MUST say that the implementer is not given the factory's CLI and must not look for one: not on `PATH`, in a host cache, in a deployment tree, in another checkout, nor, on Ergane's own repository, in the worktree's own copy. It MUST keep D-062's quality rule: required tests and negative controls are never removed to make room, and the implementer asks rather than trims when the work cannot fit comfortably.
- **FR-004**: A dispatch without the new marker MUST render exactly today's prompt. That means today's `## Exact output preflight` section and command where `attempt-output-preflight-v1` is present, and no size section where it is absent. A history recorded before this spec therefore keeps its prompt bytes.
- **FR-005**: The factory's native `check_output`, its inputs, its order in `verify`, its refusal and the feedback a refusal returns MUST NOT change.

## Out of scope

- **The host uv cache.** The agent boundary binds `~/.cache/uv` so a uv-based
  target can resolve its own dependencies. That cache also holds Ergane wheels,
  because the host syncs Ergane deployments. This spec makes seeking a CLI there
  a rule violation (FR-003 and Principle VIII). Removing the possibility
  structurally is a separate decision.
- **`ergane check output` itself.** The verb stays: Operators and the release
  process run it.
- **`ergane build answer` with an `epic-` id.** It lists no questions. That is a
  separate defect, filed as
  `cli/build-answer-lists-no-questions-for-an-epic-prefixed-id`.
- **Epics already running.** An epic finishes on the worker version that
  started it (082), so a pinned epic keeps rendering the old section. D-081's
  transitional rule covers Ergane-target attempts. Plate-solver's open epic-012
  follows plate-solver's own standards file, and its Operator answers its
  questions.
- **Verification order.** A target that wants an over-ceiling change refused
  before its suite declares `verify: [diff_check, gates, judge]`. That choice
  belongs to the target.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```
