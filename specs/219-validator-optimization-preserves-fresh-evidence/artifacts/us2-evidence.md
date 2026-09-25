# US2 evidence — independent parity and measured validator benefit

revision: `a6b0aa28ded9e431ed4791f49a822b79e0fcab7f`
branch: `factory/219-validator-optimization-preserves-fresh-evidence/us2`
tools: CPython 3.12.3, pytest 9.1.1, uv-managed `.venv`

## Story sources

`compare_validator.py` `4aceec4c1d5abba353f979abf8e7dde2077f83256d2bc73325cd18475a2cecc8`;
`test_219_validator_parity.py` `23899b3509fea2dd7d3c1f4e16b67eb3c210f5dc6369d634b0aa9a7e23264873`;
`validator-qualification.md` `1213b3626d253ae5e56c8a9ef2a2854910eae11006f0451ae1bc2a738d243aa8`.

## Identities and locks

| identity | value |
| --- | --- |
| baseline revision | `787ba8503855dca30a5b67c39feca463d0663666` |
| baseline `factory/roadmap/models.py` | `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e` |
| returned candidate revision | `a6b0aa28ded9e431ed4791f49a822b79e0fcab7f` |
| returned `factory/roadmap/models.py` | `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d` |
| dependency lock | `399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44` |
| full corpus | 207 members; profile digest `46e10732a7363c3c4fbc5673bfdea31d4cf3c5540880af65a2890a9fafe35619`; parity digest `91d767d228d9954457ff624023e6675f46db0024da198b079089fae2cbbac8b6` |

The sandbox worktree is the returned candidate above; no hosted/landed
qualification is claimed. The 207 count and digest are read from the retained
profile export, not copied from another summary. Parity stages the same complete
target context beneath each tree; only the reference execution tree retains the
pinned parser implementation. The context digest shared by both parity sides was
`e6d6a25caf6d5932bef5e0821b636ae6e1c59f47e65a2a8632008f2895a2de96`.

## Commands and exits (exact)

| command | exit | verbatim summary |
| --- | --- | --- |
| `uv run pytest -q tests/test_089_validate_checks_fixes.py tests/test_102_unprovable_criteria.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us4_corpus_parity.py tests/test_219_validator_parity.py` | 0 | `36 passed, 9 warnings in 86.84s (0:01:26)` |
| `uv run pytest -q` (declared handoff gate) | 0 | `7480 passed, 58 skipped, 21 warnings in 1235.66s (0:20:35)` |
| `... compare_validator.py profiles --observations 3` | 0 | `.factory-tmp/us2-final-profile/profiles.json` |
| `... compare_validator.py parity ...` (all 207) | 0 | `.factory-tmp/us2-final/full-parity.json` |
| repeat parity invocation (first 3 members) | 0 | `.factory-tmp/us2-final/parity-repeat.json` |

The focused set preserved 089, 102, 133 US3 and 133 US4. Full gate logs and
raw parity/profile exports remain outside the diff. The complete serial gate
was rerun after the final source changes.

## Profile evidence

The profile pair used 3 matched observations per side, the full 207-member
corpus, the pinned baseline, and the returned candidate. Both sides retained
the same corpus source digest and 48,689 raw file reads. YAML parses were
44,052 on every reference observation and 1,410 on every candidate observation.

| distribution | reference | candidate |
| --- | ---: | ---: |
| elapsed median s | 134.049601613 | 28.990685923 |
| elapsed mean s | 133.664483800 | 29.004400936 |
| elapsed variance s² | 0.481471555841 | 0.002420209123 |
| selected-symbol median s | 110.105269722 | 5.081102340 |
| selected-symbol mean s | 109.775237821 | 5.092673388 |
| selected-symbol variance s² | 0.307307311297 | 0.001296664894 |

The pair export reported `reduction.yaml_parses: true`,
`raw_file_reads: false`, and `target_claim: later delivery target remains
unclaimed`. No 30 percent delivery claim is made. All observations and their
identity, corpus, lock, side and revision fields were evaluated; the profile
export hash is `508b311602b02d20c44466fa0d03e820e244da70884ad582b348776deeb34bdd`.

## Independent comparison controls

The parity command dynamically enumerated and compared all 207 members with a
nested `.factory-tmp/us2-final` work directory. It reported `agreement: true`,
equivalent streams, separate trees/anchors/stores and distinct library process
IDs. The full output hash was
`e2caa47bf8ec65470806da67694386a33c651d9652d35ed90c54561645faf4b0`; the repeat
used the first three members and hashed to
`b6a693fef19ae9692fd32f1d818538480ff78a7e038ca138fe977d66c13ae738`. Its
context digest matched the full run's shared
`e6d6a25caf6d5932bef5e0821b636ae6e1c59f47e65a2a8632008f2895a2de96`.

No recursive `.factory-tmp` existed beneath either staged tree. The source
sentinels `factory/roadmap/models.py` and `factory/spec/layers.py` remained
`711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d` and
`6aa7913ad2c71b52b44a0adda32f71e1f863e8fefb6af2a7386738e5c21e2e60`.

Each deliberate corruption failed as intended:

- severity: `severity: independent reports disagree — 001-usage-tracking: library-report`
- missing layer: `missing-layer: independent reports disagree — 001-usage-tracking: library-report`
- invented finding: `invented-finding: independent reports disagree — 001-usage-tracking: library-report`
- removed member: `removed-member: corpus count 207 does not match 206 compared executions`
- later candidate profile row: `later candidate observation has corpus identity mismatch; not two views of one cached object`
- later reference profile row: `later reference observation has corpus identity mismatch; not two views of one cached object`

## Qualification and boundaries

`tests/test_219_validator_parity.py` retained genuine recorder evidence for
call, setup and teardown failures and a readiness-armed timeout. The held
report has `optimization_released: false` and `complete_passing_control:
false`, retains each failed test/phase/assertion, and includes the timeout
row. A complete passing packet alone returned `optimization_released: true`.

No legacy corpus test or generic runtime configuration was modified. Focused
timing does not replace the unchanged serial gate; no future hosted or landed
qualification is claimed.
