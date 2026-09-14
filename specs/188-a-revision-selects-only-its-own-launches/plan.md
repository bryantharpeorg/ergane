# Implementation Plan: a revision selects only its own launches

Spec 188 was refined 2026-09-14 against exact buildout
`5c6d2bb41c1fe9c4b87e47464323464ea5eb35a4` after a two-pass retained-journal
reproduction. The mechanism is one unconsumed local selection, not a database or
identity redesign.

## Mechanisms inspected

- `factory/attestation/archive.py:109` — `parse_subject` validates the explicit
  target/epic/node and retains the raw target for exact comparison.
- `factory/attestation/archive.py:153` — `_selected_launches` correctly selects
  exact raw target, epic and node.
- `factory/attestation/archive.py:172` — `show_subject` refuses an ambiguous
  unqualified subject, then builds `selected` from outcomes and evaluations owned
  by each launch invocation.
- `factory/attestation/archive.py:200` — the defect: serialization and
  `latest_launch` use `selected_launches`, ignoring `selected` when a revision was
  supplied.
- `tests/test_181_us4_selected_launch.py:248` — the landed control has one launch
  for the selected raw target and one for a different raw target, so its revision
  assertion cannot expose same-subject cross-execution leakage.
- `factory/cli/nouns/attestation.py:152` — the real `show` command delegates to
  `show_subject`; the regression must exercise this public face as well as the
  pure function.

## Implementation shape

Add a same-subject, multi-execution regression before touching production. The
fixture gives different launches matching through both existing paths: recorded
outcome equality and per-invocation judge evaluation tested-revision equality.
Assert exact invocation order, exact latest launch, typed absent-revision refusal,
unchanged no-revision ambiguity, and unchanged journal bytes after the CLI read.

Then make the chosen launch sequence explicit: use the filtered sequence when a
revision is present and the already selected exact-subject sequence otherwise.
Serialize and select latest from that one sequence. Preserve the existing match
predicate and its per-invocation evaluation grouping.

## Traps

1. **The selected list already exists.** Rewriting the predicate risks changing
   outcome/evaluation semantics; the failure is that its result is discarded.
2. **A foreign target is not the counterexample.** Use multiple executions with
   the same raw target, epic and node or the pre-fix test passes.
3. **One evaluation cannot select its neighbors.** Keep evaluation membership
   joined by invocation ID; do not widen it to run, alias, ordinal or timestamp.
4. **Latest means latest selected.** Filtering the returned list while retaining
   `selected_launches[-1]` would still misreport a later foreign revision.
5. **No revision remains ambiguous.** Do not silently choose the newest launch or
   infer a revision from checkout HEAD or wall clock.
6. **Show is read-only; export is cumulative.** Do not add export selectors,
   rewrite journal rows or change packet content while repairing this reader.

## Verification

Run the new regression red before implementation, then green. Run the existing
`tests/test_181_us4_selected_launch.py`, attestation CLI/archive modules and the
complete 134/167/181 focused matrix. Finally run the declared repository gate and
judge through the normal factory. After landing, repeat the exact retained
181/US4 CLI command against the landed source and compare the result to the
journal's independently counted matching invocation set.

## Sizing and ownership

One merge-ordered story. Expected production change is a few lines in
`factory/attestation/archive.py`; tests and compact evidence remain comfortably
below the 65,536-byte refusal boundary. The factory implementer writes all
production code test-first. The operator writes only this spec, validates it,
and performs post-landing qualification.
