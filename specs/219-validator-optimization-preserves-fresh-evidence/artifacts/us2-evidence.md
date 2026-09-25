# US2 evidence — independent validator comparison and benefit

## Identity

```json
{
  "baseline_revision": "787ba8503855dca30a5b67c39feca463d0663666",
  "baseline_models_sha256": "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e",
  "candidate_revision": "5fcf019776e02bd7c5096a72ffd3b8a44db7f1b9",
  "candidate_models_sha256": "711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d",
  "uv_lock_sha256": "399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44"
}
```

## Commands

```text
uv run pytest -q tests/test_089_validate_checks_fixes.py tests/test_102_unprovable_criteria.py tests/test_133_us3_validate_spec_composition.py tests/test_133_us4_corpus_parity.py tests/test_219_validator_freshness.py tests/test_219_validator_parity.py
uv run pytest -q
uv run python scripts/ci_evidence/compare_validator.py --mode profile --candidate-root . --target . --specs-root specs --work-dir /tmp/219-profile-evidence-4 --observations 3 --output /tmp/219-profile-evidence-4.json
```

Focused controls exited `0` with **40 passed, 9 warnings in 187.70s (0:03:07)**.
The complete handoff gate exited `0` with **7479 passed, 58 skipped, 22
warnings in 802.02s (0:13:22)**. Its environment-only live tiers were skipped;
warnings came from unavailable local Temporal endpoints in those tests.

## Parity

`tests/test_219_validator_parity.py::test_scenario_1_all_channels_agree_over_enumerated_corpus`
passed in **115.31s**. It executed the pinned reference and the committed
candidate in separate processes and trees, with separate corpus/target overlays
and `ERGANE_ROOT` stores. Both workers enumerated the same fresh, dynamically
globbed 206-member corpus; each member drove the real library and the real CLI.
The comparison reported no diffs across refusals, advisories, information,
skipped, checked order, findings, judge evidence, CLI JSON, stdout, stderr, or
exit status. Scenario-2 controls each failed for severity flip, missing checked
layer, invented finding, and removed corpus member; the shallow one-commit
baseline-object regression passed.

## Profile

The profile command exited `0` and emitted `/tmp/219-profile-evidence-4.json`
of 125,442 bytes, preserved outside the judged diff at
`.cache/219-profile-evidence-4.json` with SHA-256
`75f98384c35e775d3a25cc0425485bc85f4ccc8759d0a26e6a320ae780eeb347`.

```json
{
  "matched": {"corpus": true, "environment": true, "dependency_lock": true},
  "baseline_raw_file_reads": 48689,
  "candidate_raw_file_reads": 48689,
  "baseline_yaml_parses": 44052,
  "candidate_yaml_parses": 1410,
  "raw_file_reads_unchanged": true,
  "baseline_yaml_parse_seconds": [112.329028737, 114.055542307, 113.403570072],
  "candidate_yaml_parse_seconds": [8.324336879, 8.414883735, 8.40567494],
  "baseline_monotonic_seconds": [132.264753604, 134.007928047, 133.380663137],
  "candidate_monotonic_seconds": [28.516116225, 28.538085344, 28.70142192],
  "baseline_yaml_parse_variance": 0.5067284425809544,
  "candidate_yaml_parse_variance": 0.0016554905782307154
}
```

Raw reads stayed unchanged; YAML parses fell from 44,052 to 1,410. Median YAML
parse time fell from 113.403570072s to 8.40567494s, and variance from
0.506728443 to 0.001655491. This supports only the selected YAML parse-work
reduction. The later 30–40 minute delivery target remains **not measured**; no
fixture savings claim is authorized.

## Qualification hold

Scenario 4 passed. A focused pass beside an incomplete, timed-out serial packet
left optimization held and retained the earlier failed call together with
process-timeout, session-absent, and call-failed terminal evidence.

## Source hashes

```text
scripts/ci_evidence/compare_validator.py=1ab3fd0888428e500a82a2590d4d5dc3d9c392fbd0260bb9754710dd8e282787
docs/ci/validator-qualification.md=fd7f0b651fd12cddbf7e7045581598376e406fd2d23c69f85360c574bf125a9f
tests/test_219_validator_parity.py=4354cdaf7b34e6dd6062e2f50250af9fccd34ee6002f88dff746a66c2cec7f77
```
