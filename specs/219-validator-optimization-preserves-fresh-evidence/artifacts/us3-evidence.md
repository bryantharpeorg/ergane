# US3 recovery evidence — matched local qualification

Accepted predecessor/base: `7f265953023dfc009eecc5a6bb5086ffe0356258`.
The returned draft in salvage `06fae64628e4d6a55b89626ede4cd89c3fda0f5d`
was not accepted. Its earlier timing table is superseded: the real corpus was
not independently collected, success-only case packets could pass, process IDs
were misattributed, and longest-batch timing actually measured one member.

## Regression-first recovery

Cheap controls ran before renewed full-corpus qualification. Genuine subprocess
packets were corrupted independently, rather than building success-only stubs.
The initial focused run reported:

```text
14 failed, 4 passed, 8 deselected in 19.85s
```

Those failures included wrong combined ordering; accepting failed rows, absent
report channels, changed reports/streams/exit status, foreign identity and corpus
membership; omitted/duplicate expected members; zero real collected cases; and
wrong worker process IDs. The sixteen positive/negative merge controls then gave:

```text
16 passed, 10 deselected in 9.31s
```

The real staging cleanup control previously failed after global Git pruning
deleted a hidden sibling's registration; exact-owned worktree removal gave
`1 passed in 0.48s`. Later controls observe actual child launches and overlapping
pipe use, full-batch timing, current same-size/restored-mtime input reads, mutable
result isolation, and independent real pytest collection.

Review caught an import-order regression in the recovery refactor itself.
A real child-source identity assertion failed; promoting the declared stage to
the first import path and checking the child's loaded model path/hash produced:

```text
1 failed, 29 deselected in 3.08s
1 passed, 29 deselected in 3.63s
```

The preceding 209-case green run is **not** qualification because it preceded
that source-identity fix.
Duplicate requested work also had a real red-to-green refusal, and hosted
execution now proves no nested pool and complete child cleanup after a failure.

The first matched comparison then exposed a real diagnostic-path difference:
isolated per-member/per-face store roots replaced the predecessor's declared
`findings-store/` root. A real old/new library-and-CLI regression failed twice.
Normalizing only the exact declared store prefix, while retaining actual store
paths in execution metadata, gave two passing controls in 5.97s. Foreign paths,
filenames, severity and ordering remain distinguishable; no diagnostic is dropped.

The corrected hash-bound focused run completed on 2026-09-26 at 23:28:15Z:
44 cheap/predecessor controls passed in 120.60s, then all 209 separately
collected real-corpus cases passed in 348.88s. The eight accepted US2 controls
remain present, including the three-observation-per-side profile comparison,
two-hop shallow transport/config exclusion, corruption and phase-failure checks.
Legacy 089/102/133 tests and accepted US1/US2 criteria/evidence are unchanged.

## Matched repeated full-corpus measurements

The run completed at 23:53:46Z. Each observation uses the same immutable normal
Git fixture, 209 freshly enumerated members, pinned reference model revision,
dependency lock, Python 3.13.12 and Linux aarch64 environment. The predecessor
controller is the accepted US2 driver, not a synthetic serial approximation.
Actual `Popen` observations count library and CLI launches independently of
the driver's own metadata. Each row below includes **418 real CLI launches**.

| Observation | Controller | Total seconds | Library launches |
| --- | --- | ---: | ---: |
| 1 | US2 | 538.939 | 418 |
| 2 | US3, one worker | 348.302 | 2 |
| 3 | US3, four workers | 92.127 | 8 |
| 4 | US3, four workers | 91.820 | 8 |
| 5 | US3, one worker | 348.283 | 2 |
| 6 | US2 | 538.658 | 418 |

The first US2 observation was retained from the failed comparison and revalidated
against its exact output, launch trace, fixture revision/tree, all 2,020 tracked
input files, lock and runtime identities. The failed US3 observation is preserved
but excluded; it did not pass the semantic comparison. Both US2 observations and
all four corrected US3 observations have identical complete ordered library
reports and real CLI stdout/stderr/status projections, not just equal PASS flags.
Staged input manifests agree except for their explicitly declared absolute roots.
All measured source/test/doc bytes and fixture inputs remained unchanged.

US3 records its phases and every member duration, in seconds:

| Observation | Startup | Member phase | Merge | Longest whole batch | Member median / maximum |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2 | 0.960 | 346.964 | 0.002393 | 346.964 | 1.589 / 2.691 |
| 3 | 1.030 | 90.032 | 0.002692 | 90.031 | 1.618 / 2.739 |
| 4 | 1.032 | 89.822 | 0.002976 | 89.821 | 1.613 / 2.762 |
| 5 | 1.037 | 346.751 | 0.002779 | 346.751 | 1.583 / 2.672 |

Total includes controller work outside those instrumented phases. Startup covers
staging/transport/process creation; lazy first-request imports remain in member
time. Longest batch measures the entire worker interval. The predecessor did not
record those phase subdivisions; they are unavailable, not reconstructed. The
roughly 35% serial and 83% four-worker reductions are local measurements of this
matched parity workload, not a hosted delivery guarantee or test threshold.

## Retained identities and evidence

Raw evidence is outside the implementation diff at
`/home/admin/ergane-ops/0.7/219-us3-draft-review/`:

- `store-prefix-fixed-focused.json`: SHA-256
  `980feae681fa6159e636eb84448062e538e04b14e8a050cabce1b569d746ece2`.
- `matched-store-fixed.json`: SHA-256
  `f92da5a7648d848eddda41285f632deb9349eff9b879784f8b608e3e37f75b16`;
  binds all six output/manifest hashes, raw launch traces and unchanged inputs.
- Prior failed `matched-six-run.json`: SHA-256
  `13195485ad95286b7a3816369d35f6f55c2ec2b902a15443a1267321c96ca0b9`.
- Matched semantic projection: SHA-256
  `e36dbb4f5964bcf9a14d1e4d97d1f1d9c148fff6e736000e02cc13ba815bd34d`.
- Normal fixture revision `6cb6b09a83fddb4987e00cf74357fcbaff1468d4`, tree
  `25a44da04c272b2feefe9875805ca0aa7c09e93b`; normalized staged-input identity
  `1b6a40081e02c44f9535901038e4215981da9b0e4fd4d8e60bbebb2322fdfc68`.
- Accepted US2 driver SHA-256
  `21bffcb8f03288e5a558588bb3b08a6b9ca61f54055f0f1716492070a89df592`;
  measured US3 driver SHA-256
  `5a395d696f419535e0343b259f5ad82136483e70627415743d9f5e5957617f70`.

## Complete gate and post-return boundary

Focused checks and timings do not replace `uv run pytest -q` or its unchanged
1800-second local deadline. The exact committed five-path delta is checked by
`factory.verify.diffbounds.assembled`, and the complete declared gate plus output
check must pass on that same unchanged head. Their retained `final-gates-<head>.json`
is supplied directly to the independent judge; these measurements alone cannot
authorize it. Complete judge input must fit without truncation.

Independent judge, exact-head hosted check, native speculative merge-group proof
and actual landing are separate acceptance requirements. No hosted pilot, release
acceptance, US4 inclusion, routing change or workflow activation is claimed here.

## Protected landing and attribution correction — 2026-09-27

PR #690 merged at `2026-09-27T01:59:02Z`. Its landing commit
`948542ec1f6b9385faac341388fe60cc23629f36` has the sole parent
`7f265953023dfc009eecc5a6bb5086ffe0356258` and tree
`d80ebf6994cc83205c48455e61616d52d544b6d0`, exactly matching reviewed head
`ddb4e4be070cc97c7a40764c5f48ccb04e4da634`.

The exact-head local gate passed 7,724 tests (57 skipped), and the unchanged
gateway judge passed all four US3 scenarios with the complete, untruncated diff.
GitHub head run `36283743339` and native merge-group run `36285366689` both
completed successfully. The latter tested the actual landing commit above.

That squash commit has a prose title and no `Rescue:` trailer. The supported
`ergane spec landed` scan of `ergane-buildout` therefore reports US1 and US2,
but not US3. This follow-up adds only this evidence paragraph and uses the
existing story-attribution grammar. It records an already-reviewed landing;
it does not rebuild US3, change production or test code, amend any acceptance
criterion, rewrite the original commit, or attest the whole spec. The original
recovery branch and all failed evidence remain preserved. The new attribution
is not effective until this follow-up itself passes the protected merge queue.

US4 remains a separate planning-only continuation. No US4 compilation,
dispatch, model switch, worker refresh, pilot, or release acceptance is implied.
