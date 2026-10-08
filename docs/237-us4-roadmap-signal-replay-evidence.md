# 237 US4 roadmap signal replay evidence

## Scope and fixture identity

- Worktree: `factory/237-roadmap-signal-replay-20261008-01/us4`
- Source checkpoint: `ba605dcd06c6dc4bae71acd7cb48580ac7471e03`
- Review base: `db6748bdb547305bb2a97da0254753b7f64ca102`
- Authentic fixture: `tests/fixtures/roadmap_signal_init/legacy_pause_before_first_task_no_carry.json`
- Fixture SHA256: `eaa28f709989981afe72399f9278af02ba9e2aa89bbec1ba7bada8f61241657f`

## Replay regression

The returned-US3 source produced the required RED before the repair:

```text
$ uv run pytest -q 'tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_pause_before_first_task_no_carry.json]'
temporalio.workflow._exceptions.NondeterminismError: Workflow activation completion failed:
Failure { failure: Some(Failure { message: "[TMPRL1100] Nondeterminism error:
Activity type of scheduled event 'read_corpus_activity' does not match activity type
of activity command 'reset_roadmap_failures'", ... cause: None, ... category:
Unspecified })) , force_cause: NonDeterministicError }
============================== 1 failed in 0.48s ===============================
exit status 1
```

The repaired source produced the required GREEN:

```text
$ uv run pytest -q 'tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_pause_before_first_task_no_carry.json]'
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_pause_before_first_task_no_carry.json] PASSED [100%]
============================== 1 passed in 0.21s ===============================
exit status 0
```

All three authentic histories replayed in the complete operator module:

```text
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_resume_before_first_task.json] PASSED
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_resume_after_first_task.json] PASSED
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_pause_before_first_task_no_carry.json] PASSED
============================== 16 passed in 20.17s ==============================
```

## Real-SDK controls

The three new no-carry controls each asserted signal order before the first
workflow task from the SDK history:

```text
tests/test_roadmap_operator_surface.py::test_no_carry_early_pause_takes_effect_and_survives_restoration PASSED [ 33%]
tests/test_roadmap_operator_surface.py::test_no_carry_early_promotion_dispatches_the_draft PASSED [ 66%]
tests/test_roadmap_operator_surface.py::test_no_carry_early_rescan_wakes_the_idle_roadmap PASSED [100%]
=============================== 3 passed in 4.52s ==============================
```

The existing US3 carried-state/order and no-early-signal controls remained in
the same complete operator run. The carried-order case asserts the exact
sequence `pause_roadmap`, `resume_roadmap`, `promote_spec`,
`unpark_spec`, `rescan` at the SDK history seam.

## Affected modules, payloads, and path controls

The affected-module command collected 244 IDs:

```text
tests/test_ergane_roadmap.py                       6
tests/test_roadmap_scheduler.py                   40
tests/test_temporal_payload_shape.py             160
tests/test_237_combined_pipeline.py               22
tests/test_roadmap_operator_surface.py            16
```

The first complete run produced `243 passed, 1 failed in 448.80s (0:07:28)`.
The sole failure was the composed-owner guard, because this evidence file did
not yet exist and was one of its required paths. Every source, payload, replay,
operator, and negative control in that run passed. After adding this evidence
owner, the exact composed guard and its negative unapproved-path control were
rerun in isolation:

```text
tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse PASSED
tests/test_237_combined_pipeline.py::test_complete_patch_guard_refuses_unapproved_path PASSED
```

Full raw output is retained under the ignored
`.cache/roadmap-signal-replay/us4-affected-modules-payloads-paths.log`; the
focused path-control rerun is retained under
`.cache/roadmap-signal-replay/us4-focused-path-controls.log`.

## Inventory accounting

The complete repository collection after the repair reports:

```text
======================== 8584 tests collected in 8.09s =========================
```

That is the preserved 8,580 existing IDs plus exactly four new US4 IDs: the
new no-carry pause, promotion, and rescan tests, plus the new authentic
replay parameter. No original test ID was renamed or removed.

## Bounded repetition

Both original pause/resume targets ran 100 times on the unchanged real
SDK fixture, stopping on first failure. No failure occurred.

```text
test_pause_roadmap_parks_dispatch_between_epics:
  attempts=100 pass=100 total_ms=359213 min_ms=3538 max_ms=3661 mean_ms=3592.130

test_resume_roadmap_releases_a_parked_roadmap:
  attempts=100 pass=100 total_ms=204292 min_ms=1951 max_ms=2118 mean_ms=2042.920
```

Individual run logs are retained under
`.cache/roadmap-signal-replay/repetitions/pause/` and
`.cache/roadmap-signal-replay/repetitions/resume/`.

## Raw receipts and cleanup

Raw development outputs, source/collection receipts, repetition summaries, and
cleanup receipts are retained under `.cache/roadmap-signal-replay/`. The cache
is ignored and is not additional tracked scope. No development run left an
owned process or unignored residue; the final cleanup receipt records the exact
final worktree status and process audit.
