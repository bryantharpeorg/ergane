---
name: "refine-spec"
description: "Reconcile a Spec Kit trio with current source, tests, accepted decisions and capability evidence, then emit one bounded Refinement Record and a real validator report. Stops at review boundaries; it does not implement, transition readiness, answer escalations, or dispatch."
compatibility: "Requires the ergane CLI and an operator-declared target repository plus specs root"
metadata:
  author: "operator session, 2026-09-21"
  status: "canonical refinement review procedure"
user-invocable: true
disable-model-invocation: false
---

# Refine a specification

## Establish the declared roots

Read all three: `spec.md`, `plan.md`, and `tasks.md`. Before evidence work,
resolve the target declaration, not a checkout guess:

1. Read `ergane.yaml` in the operator-declared target repository.
2. Read `factory.yaml` in the same target when it is the runtime/gate
   declaration. `ergane.yaml` is the manifest name in new text; honor the
   resolver's legacy `factory.yaml` compatibility when that is what the target
   provides.
3. Set `TARGET_REPO` and `SPECS_ROOT` explicitly. Never infer either from the
   current working directory, checked-out branch, or inherited environment.

## Reconcile current evidence

Read the relevant current behavior, current tests, domain vocabulary, accepted
decision sources, and task slices. A factual answer is traceable to a current
file, command output, or landed decision. An unresolved product choice is
different: do not infer it from history, remembered preferences, or authority.
Expose it as a concrete question in `open_questions`, and let the validator
block readiness.

Recall available cross-session memory. Write every applicable lesson into the
plan as a named plan trap, with its mechanism and the check that prevents a
repeat. Do not turn a lesson into approval, implementation, or dispatch.

## Check the criteria against each other

No validator does this. A story whose criteria conflict cannot pass, however it
is built, and the conflict shows only after an attempt has been spent. Compare
every pair of scenarios that share a Given state: one implementation must be able
to produce both outcomes. Then read each requirement and success criterion
against the others, across stories as well as within one. Put any conflict in
`open_questions`, naming both keys, instead of choosing a side.

## Write tests and preserved behavior

For every story, list concrete test files and assertions. An existing test
preserved by the story must state the invariant it still proves. A replacement
must state the replacement assertion and cite a nonempty accepted decision.
A new test pairs with `add`; an existing test pairs with `preserve` or
`replace`. Never delete a test merely because it conflicts with a proposed
behavior. Preserve quality and the applicable selector, renderer, lifecycle,
timeout, credential-exclusion, and no-residue checks. If a gate timed out,
preserve both the earlier failed assertions and the timeout fact.

When a story proves a test by breaking the code and watching the test go red, its
tasks say what counts as a result. With pytest:

1. Run the exact test ids on the unbroken code first. They must pass, and the
   count must not be zero.
2. Only exit status 1, with the named test reported FAILED, shows the test caught
   the break. These prove nothing: 2 (a collection error, such as a break that
   stops the module importing), 4 (test id not found), 5 (nothing collected), and
   an ERROR in a fixture.
3. Clear `__pycache__`, then run each break with `PYTHONDONTWRITEBYTECODE=1`.
   Otherwise Python can run the old bytecode and the break never happens.
4. Restore the code, including files git does not track, and see the same tests
   pass again.

When two stories of one spec print to, or assert on, the same output (one
command's stdout, one report, one file), each assertion reads only its own section
or marker, never the whole stream. Otherwise one story can print the phrase the
other asserts, and that test then passes whatever its own code does. Name this as
a trap in both stories' plan text; each can satisfy it alone. The worked example,
in the Ergane repository, is `tests/test_ergane_init_wiring.py:wiring_report`. Do
not add an ordering edge for it. After both have landed, the operator breaks the
first story's production line in a scratch checkout of the landing branch and
watches its test go red. Neither parallel story can do that, so do not assign it
to one.

## Write criteria the builder can produce

A builder works in a sandbox. Do not write a criterion that needs something the
sandbox lacks: a credential, an authenticated `gh`, a Docker daemon, a live
service. The judge sees only the diff and the gate results, so "paste the real
output" of such a command is met by copying the output from the plan, and the
judge cannot tell a copy from a run.

Ask for a committed fixture that the operator recorded, say who recorded it, and
ask for a test that parses it. A check that only the operator's environment can
run belongs in `checks.release`, with the operator as its evidence owner. A test
that skips wherever the factory runs it is such a check.

State a threshold as a threshold: "at most 3 minutes", "no test at 15 s or
more". A Then clause with an approximate figure ("toward ~2m40s", "about 5
minutes") can be read as a limit. Keep an aim in the Success Criteria prose.

## Separate checks by boundary

The record separates development, handoff, independent verification, and
release qualification:

- `checks.development` contains focused commands useful while editing.
- `checks.handoff` is the literal `declared_gates`: the gates the factory runs
  on the worktree after the builder stops. No development subset is the
  handoff boundary. No task tells the builder to run the declared gates; a
  story's last task runs `checks.development`.
- `checks.independent` is the literal `declared_pipeline`; no local run is the
  independent boundary.
- `checks.release` names the applicable release requirements and evidence
  owner. Selector/renderer/lifecycle checks remain in release if they apply.

A green run is evidence, not the verdict. Rerun a relevant check after the
code, tests, spec, plan, tasks, or skill changes or after a failure.

## Derive ownership from the actual task text

Use actual task text, not a paraphrase, when classifying writes. Inspect the
actual derived graph. Inferred edges exist only where the target declares
`slice_contention: order`. Under the default, advice, order a shared write with a
declared `depends_on_merged`, or declare the matching ownership; do not remove a
path from tasks to hide contention.

Assign each requirement to the story whose diff will contain its code. The judge
scores a story only on its own diff, so a requirement that a dependency builds
can never pass where it is assigned. Leave the Work Graph entry of a landed story
as it is: changing it reopens the story under `--delta`.

Do not add an edge for caution. Two stories that only share a file stay
parallel; order them only when one consumes what the other lands.

No task tells a builder to change another spec's `spec.md`, `plan.md` or
`tasks.md`. The output check refuses that diff (D-131 in Ergane's decision log).
Name the edit in the review instead: the operator makes it in a pull request of
its own.

A story that changes the target's gate manifest (`ergane.yaml`) lists it in its
`writes`. The output check refuses the edit otherwise, whatever the prose says.

For append-only decision logs, name one integration writer, preserve landed entries byte-for-byte, and compare candidate
epics in the release DAG: an intra-epic graph says nothing about another epic's
writers. Cross-spec concurrency is advisory only.

Never write a concrete decision number or constitution version for an entry that
does not exist yet. Other work takes it before the builder starts, and the
builder then follows a stale plan into a collision. Write "the next free id, read
from the decision log at build time" instead, and "the next version" for the
constitution.

## Use capability evidence honestly

Keep declared, available, and executed capabilities distinct. Declared skill
metadata, filesystem availability, a fixture replay, and observed client
follow-through are not the same fact. Use the capability table in
`references/capability-evidence.md`; do not claim execution that did not occur.

Read one unchanged version per working context. Refresh the read when skill
changes, a newer version appears, or the client loses that context.

## Complete the review

Fill the format in `references/review-record.md`, then run:

```bash
uv run ergane spec validate "$SPEC_DIR" \
  --target-repo "$TARGET_REPO" \
  --specs-root "$SPECS_ROOT" \
  --json
```

Do not execute review command strings from the record. End with a review record
plus the exact validator report. Preserve missing-target, missing-corpus,
legacy-absence, and skipped states; exit status alone is not release readiness.

## Authority boundary

This skill reviews; it does not implement, transition readiness, or answer
escalations. It does not grant implementation, readiness, or operational
authority. It does not dispatch an attempt. It adds no approval for already
authorized refinement.
