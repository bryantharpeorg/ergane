# US3 evidence

## Historical reproduction

- Archived US2 admission `09b44e0addfac4c49bc61be3cc853a1661fe8bf5` failed the original ownership assertion at `tests/test_237_combined_pipeline.py:352` when an inert `.us3-outer-future-work.tmp` was present. The refusal included that marker and the admitted planning paths; no historical failure was rewritten.
- Retained US3 return `dcd68cd8e03a9228f9ee0c2eba87ec6f2e495c1d` failed its owned outer-state assertion at `tests/test_237_combined_pipeline.py:499` with the same pre-existing marker. This stopped return had no native, Kimi, or delivery acceptance.

## Correction proof

- The test-local helper validates the pinned commits, trees, and historical plan blob before cloning, then materializes historical end `b2d5368624ed8cd782a2c34bff564e34f760f4de` and compares its index tree to that commit. It reads US1 ownership from the same pinned plan, never from live checkout files.
- The positive control preserves the original owner, required-path, and complete binary-patch assertions. Reversing the binary patch restores the exact tree of original base `0662a44e82760b81196c4e90d4cd3514a4dd7964`.
- Fresh good fixtures precede each negative control. A staged foreign inner file, restoration of a required path to its base version, and a tampered inverse input all refuse. A source without pinned objects refuses before clone with no live-HEAD fallback.
- A separately owned outer Git source has a pre-existing `.us3-outer-future-work.tmp`, an owned later-work file, and unchanged HEAD/index identities. The historical fixture excludes both outer files and preserves their bytes, modes, and the outer identities byte-for-byte. The real repository status is unchanged across the control.
- The unchanged focused test passed normally and also passed in an owned clone containing the independently pre-existing collision marker; the marker's bytes and mode were preserved.

## Verification

- Focused test: PASS (`tests/test_237_combined_pipeline.py::test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse`).
- Target module: PASS, 22 collected IDs in 418.90 seconds.
- Exact output preflight before the expensive gate: PASS, 17,170 / 98,304 bytes.
- Complete parallel builder: PASS with fresh inventory SHA-256 `ec81913bcab0e8696bbab58c3cf6856fdfc26fc525e00eb65c85437b27e8869d`.
- Builder inventory: 8,585 nodes; 8,527 passed, 58 skipped, 0 failed/errored, 0 xfailed/xpassed. Four workers exited 0 after 1,999.89 s, 1,898.52 s, 527.67 s, and 108.59 s. All raw process records say `completed`; aggregate errors and cancellation are empty. The local builder's `cost_usd` is `null` (unknown, not zero).
- Raw aggregate phase projection: 25,702 phase outcomes, 25,644 passed and 58 skipped. Full worker evidence remains under ignored `.cache/recovery-08/us3-parallel-builder`.
- Final exact output and ordinary review-input assembly preflight: PASS, 20,851 / 98,304 bytes, with no hygiene violation or size refusal.

## Pending

- Independent native, Kimi, protected PR/merge/push, and attestation results are pending until actually observed; none is claimed here.
- US2 remains released only by the genuine US3 merge edge. This correction supplies no pilot, deployment, maintenance-fix completion, or release credit.
