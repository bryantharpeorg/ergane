# US2 evidence — independent parity and measured validator benefit

revision: `9ba17da19b565dea58f2b7d29ac9260d6bc75121` (sandbox working diff)
branch: `factory/219-validator-optimization-preserves-fresh-evidence/us2`
tools: CPython 3.12.3, pytest 9.1.1, uv-managed `.venv`

## Identities and inputs

| identity | value |
| --- | --- |
| baseline revision | `787ba8503855dca30a5b67c39feca463d0663666` |
| baseline `factory/roadmap/models.py` | `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e` |
| candidate target snapshot | `4d0ab6691d242c02c87e1e1aafc041126b77f4a3` |
| candidate `factory/roadmap/models.py` | `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d` |
| dependency lock | `399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44` |
| dynamically enumerated corpus | 209 members |
| corpus source digest | `3921c76ecbd533804b9e5c2302dc2eedb871c939075ac9b3e2c3714fdaab99b0` |

The independent target snapshot commit maps to sandbox
`9ba17da19b565dea58f2b7d29ac9260d6bc75121` plus the story working tree; both
executions observed the same candidate source hash. The profile and parity
exports are the retained raw results from which the 209 count and digest were
derived. The validator-relevant source hashes remained unchanged through the
final documentation/evidence edits.

## Runs

| command | exit | summary |
| --- | ---: | --- |
| `uv run pytest -q tests/test_219_validator_parity.py` | 0 | `7 passed in 582.60s (0:09:42)` |
| `uv run pytest -q tests/test_089_validate_checks_fixes.py tests/test_102_unprovable_criteria.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us4_corpus_parity.py` | 0 | `31 passed, 9 warnings in 64.45s (0:01:04)` |
| full `... compare_validator.py parity ...` | 0 | 209 agreements, output SHA-256 `280958e9ebbd6c3bbea3d874823c1be651b50798184dacacc04ecac42da337eb` |
| full `... compare_validator.py profiles ... --observations 3` | 0 | output SHA-256 `840a8ee591c4bac123ac2ccda311ed6d13d00eafd38373cbf717cae140d57786` |
| `uv run pytest -q` | 0 | `7481 passed, 58 skipped, 21 warnings in 1262.32s (0:21:02)` |
| `judge_input` + `assembled` against base `9ba17da19b565dea58f2b7d29ac9260d6bc75121` on the final tree | 0 | `97940` bytes, admitted at `98304` |

The focused parity suite repeated parity on the first three members, exercised
the nested `.us2-work` directory, proved equivalent input manifests and absence
of nested staging output, and asserted unchanged source and unrelated paths.
The full invocation manifest SHA-256 is
`e7f3099c7ba1b518017993ebb6325e2f9e19f40eb6b4150fb4a9c56c7dccd961`. The
preserved 089, 102, 133 US3 and 133 US4 controls passed. The declared full
serial gate was run after final source changes.

## Profile evidence

Three matched observations per side covered all 209 members. Every observation
recorded 49,560 raw file reads. Reference YAML parses were 44,897; candidate
YAML parses were 1,425. Selected `read_roadmap`/`_check_frontmatter` cumulative
seconds were 109.291056373, 109.267586599 and 110.131982467 on reference;
4.919048982, 4.905635389 and 4.897472362 on candidate.

| distribution | reference | candidate |
| --- | ---: | ---: |
| elapsed median s | 133.323165814 | 29.004282033 |
| elapsed mean s | 133.496781075 | 28.968865524 |
| elapsed variance s² | 0.10839308738150824 | 0.007137716227668016 |
| selected-symbol median s | 109.377005943 | 4.915032104 |
| selected-symbol mean s | 109.592667522 | 4.937537149 |
| selected-symbol variance s² | 0.14163159117068042 | 0.0017723093238264892 |

The pair export reported reductions in parse count and selected-symbol seconds,
no raw-read reduction, and `target_claim: later delivery target remains
unclaimed`. No 30 percent delivery claim is made. Its validator rejected a later
row whose environment was changed independently on either side, and the focused
suite retained the complete positive and every identity/corpus/lock/side/revision
check.

## Independent comparison and negative controls

The full parity run used 209 equivalent inputs, separate reference/candidate
trees, anchor contexts, stores and process IDs. Every execution agreed across
refusals, advisories, information, skipped coverage, checked order, findings,
judge evidence and CLI stdout/stderr/exit status. The `audit` command exited 0.

The focused suite proved that severity, missing-layer, invented-finding and
removed-member corruptions each fail with their intended mismatch, not two views
of one cached object. It also exercised the default-Git advertised-ref two-hop
relay, proved both shallow hops contain the pinned object/source, preserved
before/after refs and checked-out worktrees, and left no transport ref.

## Qualification and boundaries

Focused controls held optimization for the genuine collection-error packet
(`collection-error:test_control.py`), incomplete packets, and each readiness-armed
call/setup/teardown assertion timeout. Each phase retained its distinctive
assertion in both hash-bound raw child output and the qualification summary. The
complete passing packet alone released the hold.

No legacy corpus test or generic runtime configuration was modified. Focused
timing does not replace the unchanged serial gate; no hosted or landed
qualification is claimed.
