# Implementation Plan: a dispatch assertion compares command tokens

## Exact seam and reproduced mechanism

Refined against base `752cb595ec07120e4f61b2bcede4357e611dc61d`
and 180 US1 candidate `5cf28074efd9d90cd511f9c22cc1cc5a849c0dd4`.
Re-resolve these anchors on the dependency-complete dispatch base:

- `tests/test_110_us1_demo_first_boot.py:178` — `FakeCli` records each complete
  argv vector without executing it.
- `tests/test_110_us1_demo_first_boot.py:446` — the refusal test drives the real
  `run_prepare_phase` seam with an injected probe and CLI recorder.
- `tests/test_110_us1_demo_first_boot.py:477` — the exact verb assertion already
  proves the recorder saw only `install`.
- `tests/test_110_us1_demo_first_boot.py:472` — the faulty second assertion
  joins every token and searches for `ship`, so any argument containing
  `ownership` produces a false positive.
- `factory/supervision/demo_driver.py:330` — runtime behavior under observation;
  it is out of edit scope for this test-only repair.

The feedback loop is the one failing test. From a disposable checkout whose
parent path contains `ownership`, it fails in about 0.2 seconds on both base and
candidate. The same commits pass 3/3 from neutral parent paths. Preserve this
path differential as evidence while making the committed test deterministic on
every checkout path.

## Implementation

1. Give the refusal case an injected answers-file path containing
   `subscription-ownership`. The fake install runner needs only to record that
   path; do not add filesystem, subprocess or live-service behavior.
2. Replace the arbitrary substring search with an exact structural comparison
   for the `build` noun and `ship` verb. Keep the existing exact `install`
   assertion and every refusal/remedy/sentinel assertion.
3. Add a small negative control over representative recorded argv vectors: a
   real `build ship` vector is detected, while `install --from-file
   /tmp/subscription-ownership/answers.toml` is not. Prefer a local test helper
   if that avoids duplicating the predicate; do not add a production helper for
   a test-only concern.
4. Run the focused test first from a disposable path containing `ownership`,
   then the complete `test_110_us1_demo_first_boot.py` module and the declared
   full gate. Record the exact counts and ensure no test is skipped or selected
   out to manufacture green.

## Traps

1. **Arguments are data.** A command name must be recognized at its declared
   token positions; filenames, repository names and remedies may contain any
   ordinary substring.
2. **Do not delete the proof.** The exact-verb assertion and the absence of the
   dispatch sentinel are independent behavioral evidence and remain required.
3. **Make the path adversarial in the committed test.** A fix that only happens
   to run from a neutral spec-182 worktree would not prevent recurrence.
4. **No runtime fix exists here.** `run_prepare_phase` behaved correctly and
   must not change to accommodate an erroneous assertion.
5. **No waiver or retry trick.** Do not mark the known false failure expected,
   alter gate selection, rename the epic, or special-case spec 180.
6. **Keep the patch microscopic.** Only the owning test module should need to
   change. If another file appears necessary, stop and justify the widened seam
   in the story evidence before editing it.

## Verification and landing

The node works test-first, commits compact evidence, and runs the repository's
declared deterministic gate. The normal judge and merge queue remain required.
After landing, the operator reruns the exact path differential on the landed
head, then uses the supported reset/retry path for terminal 180 so its worktree
is rebuilt from a base containing this repair. No live 180 worktree is edited or
rebased by hand.
