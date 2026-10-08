# US5 roadmap promotion polling evidence

## Development evidence

The regression uses the real SDK worker and the supplied source-preserving
`_HeldCorpusReadInterceptor`. It holds only the first `read_corpus_activity`,
records an actual empty `roadmap_status` response in the same promotion poll,
asserts that the waiter is still pending, releases the barrier, and then checks
dispatchability plus the final promoted and landed state.

The first focused run exposed a missing `ScriptedEpicWorkflow` import in the new
test-local worker helper and failed in 1.41 seconds. After adding that import,
the frozen eager poll was temporarily restored and the committed regression
failed in 0.46 seconds with:

```text
AssertionError: 001-draft not in roadmap status:
RoadmapStatus(specs=[], running=[], parked=[], max_concurrent_epics=1,
max_concurrent_nodes=1, paused=False)
```

The repaired non-raising row lookup then passed the same test in 1.61 seconds:

```text
tests/test_roadmap_operator_surface.py::test_no_carry_early_promotion_waits_for_the_first_corpus_read PASSED
1 passed in 1.61s
```

The ordinary and delayed promotion paths passed together in 2.99 seconds:

```text
collected 2 items
tests/test_roadmap_operator_surface.py::test_no_carry_early_promotion_dispatches_the_draft PASSED
tests/test_roadmap_operator_surface.py::test_no_carry_early_promotion_waits_for_the_first_corpus_read PASSED
2 passed in 2.99s
```

## Complete affected modules

```text
tests/test_roadmap_operator_surface.py: 17 passed in 21.58s
  (all three authentic history-replay parameters passed)
tests/test_ergane_roadmap.py: 6 passed in 1.88s
tests/test_temporal_payload_shape.py: 160 passed in 0.24s
tests/test_233_activation_stage_regression.py: 33 passed in 322.52s
```

The first complete `tests/test_237_combined_pipeline.py` run was an honest
failure: 21 tests passed and `test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse`
failed because this evidence file had not yet been created. The run cost 426.01
seconds. The focused owner/inverse and negative-refusal guards are rerun after
this document, followed by the complete module.

## Repeated controls

Both controls used the unchanged real SDK fixture and stopped on failure:

```text
ordinary attempts=20 pass=20 total_ms=40047.331
  min_ms=1957.254 max_ms=2052.276 mean_ms=2002.367
delayed attempts=20 pass=20 total_ms=39995.752
  min_ms=1974.096 max_ms=2031.714 mean_ms=1999.788
```

## Inventory and immutable bytes

A fresh-home policy-bound collection reports 8,585 selected IDs and zero
deselected IDs. Compared with the supplied 8,584-ID native inventory, zero IDs
were removed, zero existing entries changed, and the only addition was:

```text
tests/test_roadmap_operator_surface.py::test_no_carry_early_promotion_waits_for_the_first_corpus_read
```

The comparison initially showed one ambient skip-policy difference for the
pre-existing `test_us5_gates.py` runner-presence test. Repeating collection with
that host runner directory hidden reproduced the supplied policy exactly; no
source byte was changed to obtain that control.

`git diff --name-only 12d0b43767ce62ac58f2f305915b965fe76b814b -- factory
tests/fixtures/roadmap_signal_init` is empty, so every factory production byte
and every authentic roadmap history fixture remains unchanged.

The exact output preflight before the complete native gate passed:

```text
output: PASS
has_diff: yes
patch_bytes: 9097
limit_bytes: 98304
```

Raw development, RED/GREEN, collection, replay, repetition, and cleanup outputs
are retained under the ignored `.cache/roadmap-promotion-polling/` directory.
