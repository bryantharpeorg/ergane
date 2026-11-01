# US1 verification evidence

## Failing controls on the unchanged production base

Base: `d4ad09da36b23b8d2e14713b8ca14ed27cf7a541`.
Only the two new tests existed when this command ran; production files were unchanged.
Both organization-owned internal cases were refused.

Command: `uv run pytest -q tests/test_270_us1_internal_repository_is_eligible.py --tb=short`

```text
============================= test session starts ==============================
platform linux -- Python 3.14.4, pytest-9.1.1, pluggy-1.6.0 -- /home/tharpeboxadmin/code/ergane/.factory/worktrees/270-an-internal-repository-can-land/us1/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/tharpeboxadmin/code/ergane/.factory/worktrees/270-an-internal-repository-can-land/us1
configfile: pyproject.toml
plugins: anyio-4.14.2, asyncio-1.4.0
asyncio: mode=Mode.AUTO, debug=False, asyncio_default_fixture_loop_scope=None, asyncio_default_test_loop_scope=function
collecting ... collected 2 items

tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_passes_readiness_without_a_plan_read FAILED [ 50%]
tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_is_wired FAILED [100%]

=================================== FAILURES ===================================
_______ test_internal_organization_passes_readiness_without_a_plan_read ________
tests/test_270_us1_internal_repository_is_eligible.py:32: in test_internal_organization_passes_readiness_without_a_plan_read
    assert profile.findings[0] == Finding(
E   AssertionError: assert Finding(check...ROR: 'ERROR'>) == Finding(check...ROR: 'ERROR'>)
E
E     Omitting 2 identical items, use -vv to show
E     Differing attributes:
E     ['passed', 'detail']
E
E     Drill down into differing attribute passed:
E       passed: False != True...
E
E     ...Full output truncated (5 lines hidden), use '-vv' to show
_____________________ test_internal_organization_is_wired ______________________
tests/test_270_us1_internal_repository_is_eligible.py:43: in test_internal_organization_is_wired
    steps = wire_repo(
factory/mergequeue/wiring.py:292: in wire_repo
    _require_eligible(
factory/mergequeue/wiring.py:437: in _require_eligible
    raise WiringRefused(
E   factory.mergequeue.forge.WiringRefused: acme/app is internal, and GitHub's merge queue for private repositories is available on GitHub Enterprise Cloud — GitHub Team does not include it
E
E     make acme/app public, or
E     move to GitHub Enterprise Cloud (GitHub Team does not cover merge queue for private repositories)
E
E   or do the manual wiring steps yourself:
E     1. gh api -X PATCH repos/acme/app -f squash_merge_commit_title=PR_TITLE
E     2. gh api -X PATCH repos/acme/app -f allow_auto_merge=true
E     3. add a branch ruleset targeting 'main' with the Merge queue
E        rule (Settings -> Rules -> Rulesets), merging by squash
E     4. in that same ruleset, require exactly these checks and no others:
E        test
E     5. commit .github/workflows/ergane-gates.yml, so CI produces a check named after each of them
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
============================= slowest 20 durations =============================
0.02s call     tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_passes_readiness_without_a_plan_read
0.01s setup    tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_passes_readiness_without_a_plan_read

(4 durations < 0.005s hidden.  Use -vv to show these durations.)
=========================== short test summary info ============================
FAILED tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_passes_readiness_without_a_plan_read
FAILED tests/test_270_us1_internal_repository_is_eligible.py::test_internal_organization_is_wired
============================== 2 failed in 0.11s ===============================
```

No factory CLI was invoked. Output admission is left to the factory native check (D-081).

## Passing development checks

The new module covers S1–S6. These existing suites ran unedited:
`tests/test_forge_readiness.py`, `tests/test_wiring_us2.py`,
`tests/test_wiring_us3.py`, `tests/test_ergane_init_wiring.py`,
`tests/test_onboard.py`, `tests/test_190_us3_governance.py` and
`tests/test_final_sweep.py`.

`PYTEST_ADDOPTS='-o addopts='` removes only the configured verbose progress and
slowest-test reporting; test selection and assertions are unchanged. Full output:

```console
$ PYTEST_ADDOPTS='-o addopts=' uv run pytest -q tests/test_270_us1_internal_repository_is_eligible.py tests/test_forge_readiness.py tests/test_wiring_us2.py tests/test_wiring_us3.py tests/test_ergane_init_wiring.py tests/test_onboard.py tests/test_190_us3_governance.py tests/test_final_sweep.py
........................................................................ [  7%]
........................................................................ [ 15%]
........................................................................ [ 22%]
........................................................................ [ 30%]
........................................................................ [ 38%]
........................................................................ [ 45%]
........................................................................ [ 53%]
........................................................................ [ 61%]
........................................................................ [ 68%]
........................................................................ [ 76%]
........................................................................ [ 83%]
........................................................................ [ 91%]
........................................................................ [ 99%]
........                                                                 [100%]
================================== live tiers ==================================
live_capacity   did not run — runs when a server answers at TEMPORAL_ADDRESS/TEMPORAL_NAMESPACE
live_epic       did not run — runs when Tier 1 env is set
live_merge      did not run — runs when FACTORY_SAMPLE_REPO is set and gh is authenticated
live_onramp     did not run — runs when every prerequisite in docs/onramp-exercise.md is present
live_proxy      did not run — runs when LITELLM_PROXY_URL and LITELLM_MASTER_KEY are set
live_telegram   did not run — runs when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set
944 passed in 12.14s
```

## Declared handoff gate

The unchanged `ergane.yaml` gate ran after the implementation checkpoint
`6b5bcdf`. Its fresh inventory contained 9,520 tests. Full command output:

```console
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-26545f384f2246b288cf44317ad56b3b
{"status": "PASS", "errors": []}
```
