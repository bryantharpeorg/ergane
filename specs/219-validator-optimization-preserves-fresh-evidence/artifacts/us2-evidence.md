# US2 evidence

Tree `04348ac89ee31cc22af00f70d0c314ad80308cdd`, uncommitted. Ref `787ba8503855dca30a5b67c39feca463d0663666` model `1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`; candidate model `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d`.

`P=tests/test_219_validator_parity.py`; `uv run pytest -q $P::test_scenario_1_full_corpus_repeats_without_mutation` 0, 1 passed; `uv run pytest -q $P -k 'not scenario_1_full_corpus_repeats_without_mutation'` 0, 5 passed; `uv run pytest -q` 0, 7480 passed, 58 skipped, 21 warnings.

Parity 209 fresh, agreed, SHA-256 `efcd1aa9c37355e9a6b8d65f6330fabee3b28b358439c533a33575ab72d307a1`.

Profiles 2×3 matched; parses `[12,12,12]`/`[10,10,10]`; raw reads 30; max symbol seconds ref/cand `[0.001024229,0.001006661]`/`[0.000831891,0.000815923]`; variance ranges ref/cand `7.736–8.784e-6`/`7.984–9.04e-6`; parse/time reductions true, raw-read false; SHA-256 `a611ed477aa63ce0009e1a4b91c2d3b71cd06a3bf04b1b341a16806ad591c33a`.

Qualification passing releases; combined holds retain `RuntimeError: call/setup/teardown boom` + readiness timeout; collection holds `collection-error:test_control.py`; opaque holds.

Canonical `judge_input` + `assembled`: 65511; phantom `.cache/us1_evidence.py` 5581; no hosted/landing claim.
