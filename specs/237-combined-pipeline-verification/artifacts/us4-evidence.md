# US4 evidence

## Sealed input

- The operator scheduling manifest and all seven declared files matched their recorded byte counts and SHA-256 hashes. Worker 0 and worker 2 raw streams were rebuilt through the unchanged timing-history ingestion and compaction functions; each rebuilt compact module hint exactly equaled its sealed record.
- Both completed workers recorded process status `completed`, exit 0, complete setup/call/teardown phases, immutable source/head/tree/lock/configuration/inventory/raw/run/job/resource identities, and `acceptance: not-evidence-of-current-pass`.
- Original failed parent run `973c810f143d4a47a3bb84f6c1edcc45` remains historical FAIL/cancelled evidence. Worker 0 and worker 2 exited 0; incomplete worker 1 exited 124 and stays diagnostic externally. It was not appended. The recorded parent `cost_usd` is `null` (unknown, not zero).
- Owned controls refused missing input, hash-changed raw input, foreign worker input, and a complete/exit contradiction after the positive rebuild.

## Scheduling correction

- `scripts/ci_evidence/groups.json` retains its original nine history records, order, values, old formatting, grouping declarations, exact exclusive membership, runtime, resources, and non-history policy. Only compact records for completed workers 0 and 2 were appended after the original nine.
- The unchanged focused timing, partition, and parallel controls passed 95 tests in 57.47 seconds.
- Exact output preflight before the expensive suite: PASS at 68,170 / 98,304 bytes.

## Default builder

- The unchanged command `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400` passed on source `1404f2130f93c3721c9492fc6ba6459d78ab2c7b`.
- Fresh inventory contained 8,585 unique original IDs with no deselection or overlap. Four disjoint partitions completed with exit 0: 3,966; 3,433; 900; and 286 IDs. The exclusive group retained exactly 286 IDs and did not overlap any concurrent allocation.
- All four process packets say `completed`; 8,527 passed and 58 skipped, with 0 failed, errored, xfailed, or xpassed. Worker elapsed times were 1,674.02 s, 1,393.82 s, 1,395.16 s, and 107.98 s. Aggregate status is PASS with no cancellation or errors. The builder `cost_usd` is `null` (unknown, not zero).

## Historical boundaries

- Earlier US2 default failures remain historical: the first reached the 2,400 s deadline with two complete partitions, one incomplete worker, and the exclusive partition unstarted; a diagnostic run with timing input passed 8,596 IDs (8,538 passed, 58 skipped); a second default run with only the original nine hints timed out after all three concurrent partitions completed (8,264 passed, 46 skipped across 8,310 IDs) while the 286 exclusive IDs remained unstarted.
- The subsequent native run was genuinely cancelled and remains FAIL; it had no Kimi result and supplies no US2 acceptance. Unknown costs remain unknown and prior records are unchanged.

## Pending

- Independent native, Kimi, protected PR/merge/push, and attestation results are pending until actually observed. This data correction claims no planning admission, maintenance completion, pilot speed, deployment, release, or current PASS from historical observations. US2 retries only after this US4 change genuinely merges.
