# Author and refine a specification

A specification is the assignment the factory will execute. Write a small,
testable change, review all three documents together, and validate against the
target tree before declaring it ready. Start with [configuration](configuration.md)
if the target has no manifest or persona registry.

| Document | What it must tell the implementer |
| --- | --- |
| `spec.md` | User outcomes, acceptance scenarios, functional requirements, and story dependencies. |
| `plan.md` | Approach, current implementation context, preserved behavior, known hazards, and review evidence. |
| `tasks.md` | Concrete work grouped under the story that owns it, with scenario coverage and intended file writes. |

The [committed templates](../.specify/templates/) are authoring aids. Optional
Spec Kit helpers and the packaged `refine-spec` skill do not replace the parser
or grant dispatch authority. [CLI reference](cli/spec.md) covers scaffolding,
validation, derivation, and landing inspection.

## A complete small example

This example adds a pure function to an existing Python target whose declared
test gate runs pytest. Put these three files in a new numbered directory such
as `specs/001-greeting/`. Use an unused number in a real corpus. The example
declares new files; it does not assume they already exist.

### `spec.md`

````markdown
---
state: draft
---

# Feature Specification: A deterministic greeting

## Requirements

### Functional Requirements

- **FR-001**: The greeting function MUST return `Hello, <name>!` for a nonempty name and `Hello!` for an empty name.

### User Story 1 - Greet a supplied name (Priority: P1)

As a caller, I want a deterministic greeting without network or filesystem access.

**Acceptance Scenarios**:

1. **Given** the name `Ada`, **When** the greeting function is called, **Then** it returns `Hello, Ada!`.
2. **Given** an empty name, **When** the greeting function is called, **Then** it returns `Hello!`.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001]
```
````

### `plan.md`

````markdown
# Plan

Add `greet(name: str) -> str` in a new `src/greeting.py` module. Preserve the
supplied name exactly; the empty string alone selects the unnamed greeting.
Use the Python standard library and the target's existing pytest gate.

## User Story 1 - Greet a supplied name

Create `tests/test_greeting.py` with assertions for both scenarios, then add
the function. Import it as `from src.greeting import greet` in this target.
Run the focused tests during development and the declared gates at handoff.

Trap — implicit normalization: stripping spaces changes the contract. Include
an assertion that a nonempty name containing spaces is preserved verbatim.

## Refinement Record

```yaml
version: 1
reviewed_revision: HEAD
stories:
  US1:
    tests:
      - path: tests/test_greeting.py
        status: new
        disposition: add
        assertion: named and empty greetings are exact and spaces are preserved
        decision: spec.md:FR-001
    preserved_behavior:
      - no existing application entry point or dependency is changed
    checks:
      development:
        - uv run pytest tests/test_greeting.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
        - release owner reviews the declared gate and integration evidence
    writes:
      - src/greeting.py
      - tests/test_greeting.py
    shared_writes: []
    open_questions: []
```
````

### `tasks.md`

```markdown
# Tasks

## Phase 1: User Story 1 - Greet a supplied name

- [ ] T001 [US1-S1] Create `tests/test_greeting.py`; assert the named greeting and preservation of spaces, and observe failure before implementation.
- [ ] T002 [US1-S2] Add the empty-name assertion to `tests/test_greeting.py` and observe failure before implementation.
- [ ] T003 [US1-S1] [US1-S2] Create `src/greeting.py` with `greet`; run the focused tests and the target's declared gates.
```

`HEAD` is valid only when it resolves in the declared target repository. For a
durable real review, replace it with the exact reviewed commit. A resolving
revision establishes a reference; it does not prove that somebody reviewed it.
Adapt imports, paths, checks, and preserved behavior to the actual target.

## Keep the grammar and the dependencies explicit

Story headings use `### User Story <n> - <title> (Priority: P<m>)`.
Scenarios live under `**Acceptance Scenarios**:` and use numbered, bold
`Given`/`When`/`Then` steps. Functional requirements have unique `FR-###` keys
and say `MUST` or `SHALL`. Every story belongs in the Work Graph exactly once;
its `implements` entries name declared requirements. Tasks cover scenario IDs
such as `[US1-S2]`, inside a phase heading that names User Story 1.

Use `depends_on` when a predecessor only needs to pass verification. Use
`depends_on_merged` when the new worktree needs its landed code. For example,
`US2: {depends_on_merged: [US1], implements: [FR-002]}` waits for US1 to land.
Shared file writes can add ordering during derivation; inspect the resulting
graph instead of assuming that independent story headings guarantee parallelism.
Cross-spec dependencies belong in `depends_on_landed` frontmatter and name
spec directories, not story IDs. See the [glossary](../CONTEXT.md).

Write acceptance criteria the configured verifier can actually prove. A desired
live deployment observation needs an explicit qualification owner and evidence
path; stating it in a scenario does not cause the diff-based judge to visit a
running service. Keep development subsets, declared handoff gates, independent
verification, and release qualification separate.

For changes to Ergane itself, [constitution principle VIII](../.specify/memory/constitution.md#viii-acceptance-criteria-are-provable-from-the-diff-non-negotiable)
still requires diff-provable criteria and a 64 KiB story budget including
committed evidence. Treat that as the current planning obligation until it is
amended. The implementation now supplies gate measurements to the judge and
distinguishes prompt abridgment from configurable output refusal; 64 KiB is
not a universal runtime rejection claim. The proposed reconciliation is listed
in [instruction amendments](instruction-amendments.md), without changing the
binding document in this refresh.

## Refine against current evidence

Resolve source citations by their symbols and check the actual target revision.
Name reusable functions and the behavior they already provide. Put relevant
lessons into the plan as traps with a concrete prevention check. Read tasks for
shared writes, especially immutable decision logs, rather than relying solely
on the summary in the plan.

A Refinement Record is optional for legacy trios. Once present, it must cover
every story and pass its structural/reference checks. Existing tests use
`status: existing` with `preserve` or `replace`; replacement names its accepted
decision and replacement assertion. New tests use `new` with `add`. Empty test
or write lists need `no_test_change_reason` or `no_write_reason` respectively.
Unresolved choices go in `open_questions` and refuse validation. Shared writes
declare `merge_order`, `integration_owner`, or cross-spec `concurrent`; those
declarations must agree with the actual graph and ownership.

Use the packaged [review-record format](../.agents/skills/refine-spec/references/review-record.md)
and [refinement procedure](../.agents/skills/refine-spec/SKILL.md) for the full
contract. The validator does not approve the semantic truth of a review record
or the authority of its citations.

## Validate, review, then authorize execution

Run these from the target repository root, substituting your feature directory:

```bash
ergane spec validate specs/001-greeting --target-repo "$PWD" --specs-root specs
ergane spec validate specs/001-greeting --target-repo "$PWD" --specs-root specs --json
```

Validation is read-only. A refusal exits 1; advisories, informational notes, and
skipped layers need review even when the exit code is 0. Pass the target path
explicitly so unavailable target-dependent checks are not mistaken for success.

Derivation writes a compiled artifact; it does not dispatch:

```bash
ergane spec derive specs/001-greeting --target-repo "$PWD" --specs-root specs
```

Inspect the graph, persona requirements, target path, and dependency types.
For partially landed work, use `--delta` and re-derive against the current
landing baseline immediately before dispatch. Landed story numbers stay fixed;
new work takes new story numbers. A spec edit changes a future epic, not the
graph already compiled into a running one.

Keep the spec `draft` until its review and dispatch decision are complete.
Changing it to `ready` can cause a running roadmap to dispatch it without a
manual `build start`. Manual dispatch and roadmap admission are alternative
ways to start work; coordinate them to avoid a duplicate execution. Follow
[operations](operations.md) for the supervised execution and evidence review.

[Documentation index](README.md) · [Configuration](configuration.md) · [Development](development.md)
