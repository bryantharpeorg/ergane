# US2 regression checkpoint — blocked before implementation

T007 adds failing controls for growth in compact and node-level observations,
shrunk/replaced/unrecorded modules, and replacement with a larger membership
where recorded IDs are available. The scratch-copy control collects the complete
repository before and after adding `specs/999-251-growth-control/spec.md`, builds
the production hosted-8/local plans with committed hints, and runs the existing
live balance test in both copies. The 780 s bound is unchanged.

Production planner output on the unchanged source with the new tests:

```text
unchanged hosted-8 worker_seconds= [747.0829999999997, 747.083, 747.0829999999999, 747.0830000000007, 747.0829999999996, 747.0830000000002, 747.0829999999992, 747.0829999999999]
largest_predicted_seconds= 747.0830000000007
```

Pasted scratch-copy regression output from
`uv run pytest -q -o addopts= tests/test_251_balanced_shards.py -k extra_spec -s`:

```text
unchanged live check: 1 passed in 5.95s
>       assert max(plans['hosted']['report']['worker_seconds']) <= 780
E       assert 819.1819999999997 <= 780
1 failed, 8 deselected in 26.21s
```

Pasted focused result on the current checkpoint:

```text
$ uv run pytest -q -o addopts= tests/test_237_timing_history.py
9 failed, 27 passed in 0.37s
```

The new cases fail because growth estimates and their diagnostic output are
not implemented; existing timing-history controls pass. Full logs remain in
ignored `.cache/us2/`. No complete handoff PASS is claimed.

## Blocking estimate definition

The plan says to charge each added case the larger of the recorded module mean
and the hosted unknown per-node figure. Today's `unknown_seconds` is 576.786 s
(the largest recorded individual test). Charging that figure for every added
case makes the grown timing-history module alone exceed the live 780 s bound.
The plan supplies no alternative hosted per-node figure.

An operator question was written only to `$ATTEMPT_ARCHIVE/question`; no answer
arrived during the four-minute bounded ferry window. Proposed resolution: a
hosted nearest-rank 95th-percentile per-node estimate, floored at 1 s, for growth
allowances, preserving the existing unknown-group fallback and local estimates.
T008 and the complete T009 handoff await that decision. No hint schema, bound,
module exclusion, workflow, execution profile or gate was changed.
