# US3 roadmap signal-initialization evidence

This document records bounded, verbatim output from the US3 repair. Full logs are
retained under `.cache/roadmap-signal-repair` and are not part of the judged patch.

## Source identity

```text
HEAD=8552d01facc4709b4feb9eafb53bcc34772a8c3b
branch=factory/237-roadmap-signal-initialization-20261008-03/us3
factory/roadmap/workflow.py=a4fbbd339b64d01c3c6b48d944ba3298d6f576bf
tests/test_roadmap_operator_surface.py=31bb9d0ded9e531571946c8a9acaa64cb1946262
tests/test_ergane_roadmap.py=98ece978c8349b329cd344c9b94620bf101c3fea
tests/test_237_combined_pipeline.py=b4c50bc77f8d151580b40ec49cf1d7deddd4738c
```

The supplied fixture hashes were verified byte-for-byte before copying:

```text
faf62ba40a8ece6d041199a82aa5a6a40e79847540c1aa5be9fb7bb5cd5a6f76  legacy_resume_before_first_task.json
a50262c836d5ce62722b1c58d1d05a046d7e9908fe09ca51a42d70c27fa4aed5  legacy_resume_after_first_task.json
```

## Regression red and green

The RED run used the original `factory/roadmap/workflow.py` implementation and
the new real-server queued-resume test. Startup and the signal-order assertion
succeeded; the workflow failed to complete because carry restoration overwrote
the recorded resume.

```text
$ env USER=admin uv run pytest tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over -vv
Temporal CLI 1.8.2 (Server 1.31.2, UI 2.50.1)
Temporal Server:      localhost:46063
30.09s call     tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over
FAILED tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over - TimeoutError
============================== 1 failed in 30.46s ==============================
```

After the repair, the same target passed under the same finite 30-second
deadline and completed without a second resume:

```text
$ env USER=admin uv run pytest tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over -vv
tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over PASSED [100%]
1.32s call     tests/test_roadmap_operator_surface.py::test_queued_resume_before_the_first_task_wins_over_paused_carry_over
============================== 1 passed in 1.61s ===============================
```

The final fixtures explicitly provide the non-empty `USER` value required by the
pinned CLI on this platform. A local attempt without that required process value
failed server startup with `user: Current requires cgo or $USER set in
environment`; that diagnostic is not test success and is not counted.

## Historical replay

Both immutable histories were replayed by `Replayer` through the repaired
workflow. The explicit patch boundary keeps pre-change histories on the old
initialization path, while newly started runs take the corrected path.

```text
$ uv run pytest tests/test_roadmap_operator_surface.py -k 'queued or authentic or no_early' -q
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_resume_before_first_task.json] PASSED [ 83%]
tests/test_roadmap_operator_surface.py::test_supplied_authentic_histories_replay_deterministically[legacy_resume_after_first_task.json] PASSED [100%]
======================= 6 passed, 6 deselected in 6.11s ========================
```

The focused run also proves ordered pause/resume, promotion, unpark, rescan,
and no-early-signal controls at the real SDK seam.

## Fresh focused and affected modules

```text
$ uv run pytest tests/test_ergane_roadmap.py tests/test_roadmap_operator_surface.py -q
============================= 18 passed in 18.62s ==============================
```

```text
$ uv run pytest tests/test_temporal_payload_shape.py -q
============================= 160 passed in 0.19s ==============================
```

## Bounded repetition

Both original pause/resume targets were run 100 times serially on separate
SDK-owned CLI v1.8.2 dev servers, stopping on the first failure. The recorded
per-run wall durations sum to 115 seconds for A and 204 seconds for B.

```text
target=A tests/test_ergane_roadmap.py::test_pause_parks_dispatch_and_resume_releases_it
SUMMARY target=A requested=100 completed=100 failures=0 backend=TemporalCLI-v1.8.2

target=B tests/test_roadmap_operator_surface.py::test_resume_roadmap_releases_a_parked_roadmap
SUMMARY target=B requested=100 completed=100 failures=0 backend=TemporalCLI-v1.8.2
```

Each test's fixture shutdown was awaited. Scripted epic state was reset before
and after each run. No timeout retry, skip, xfail, fallback, or success-on-
startup-failure path was added.

## Historical evidence boundaries

- Historical A real-server passes and the separate B query-transport timeout are
  operator diagnostics from before this repair, not fresh success claimed here.
- The historical B stall at final `handle.result()` occurred after its paused-state
  assertion and resume signal and is explained by initialization overwriting the
  early signal.
- The original query transport timeout happened before resume; it remains distinct
  from the initialization overwrite and is not claimed fixed by this repair.
- The earlier aarch64/x86 platform mismatch and incomplete real-server diagnostics
  did not qualify native, hosted, attestation, or pilot success.

## Path guard

```text
$ uv run pytest tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse tests/test_237_combined_pipeline.py::test_complete_patch_guard_refuses_unapproved_path -vv
tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse PASSED [ 50%]
tests/test_237_combined_pipeline.py::test_complete_patch_guard_refuses_unapproved_path PASSED [100%]
============================== 2 passed in 0.52s ===============================
```

The guard still uses frozen baseline `0662a44e82760b81196c4e90d4cd3514a4dd7964`,
the binary inverse, every prior owner, and the actual unapproved-path refusal.
The native source diff admits only the reviewed source, fixture, evidence, and
planning owners.

No original test ID was removed or skipped. This story adds six node IDs: four
new real-server functions and two parameterized replay cases.

## Exact output preflight

```text
$ uv run ergane check output . --base-ref 8552d01facc4709b4feb9eafb53bcc34772a8c3b --write-scope worktree --diff-size-limit 98304
output: PASS
has_diff: yes
patch_bytes: 54144
limit_bytes: 98304
```
