# US1 gate host profile evidence

## Failing controls before the production change

Base: `f37725cf81a15a83b44e50cb3384914103008354`. `factory/verify/gates.py` was unchanged. Verbatim excerpts from
`uv run pytest -q tests/test_259_gate_sees_host_profile.py`:

```text
E       AssertionError: LITELLM_MASTER_KEY=[<unset>]
E         TELEGRAM_BOT_TOKEN=[<unset>]
E         LITELLM_PROXY_URL=[<unset>]
E         PATH=[/home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1/.venv/bin:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1/.codex/tmp/arg0/codex-arg0YPGJGL:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/bin:/home/tharpeboxadmin/.local/bin:/usr/bin]
E         HOME=[/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1]
E         PWD=[/tmp/pytest-ergane-u7z8lk9x/test_subprocess_gate_sees_host0/env-probe-worktree]
E         --- exported environment ---
E         declare -x HOME="/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1"
E         declare -x LANG="en_US.UTF-8"
E         declare -x LC_ALL="C.UTF-8"
E         declare -x LC_CTYPE="C.UTF-8"
E         declare -x OLDPWD
E         declare -x PATH="/home/tharpeboxadmin/code/ergane/.factory/worktrees/259-the-gate-sees-its-hosts-profile/us1/.venv/bin:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/.local/state/ergane/supervision/deployments/252adaaa/tree/.ergane/homes/259-the-gate-sees-its-hosts-profile/us1/.codex/tmp/arg0/codex-arg0YPGJGL:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/codex-path:/home/tharpeboxadmin/ergane-ops/0.7/model-defaults-glm53-sol61-20261003/codex-0.159.1-glm-compatible/bin:/home/tharpeboxadmin/.local/bin:/usr/bin"
E         declare -x PWD="/tmp/pytest-ergane-u7z8lk9x/test_subprocess_gate_sees_host0/env-probe-worktree"
E         declare -x SHLVL="1"
E         declare -x TERM="dumb"
E         
E       AssertionError: profile=[<unset>]
E         local-4 4
E         
E       AssertionError: assert ('PATH', 'HOM...C_CTYPE', ...) == ('PATH', 'HOM...C_CTYPE', ...)
E         
E         Right contains one more item: 'ERGANE_LOCAL_PROFILE'
E         
FAILED tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials
FAILED tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12
FAILED tests/test_259_gate_sees_host_profile.py::test_allowlist_adds_exactly_the_host_profile_and_scrubs_hostile_mapping
============================== 3 failed in 0.26s ===============================
```

## Development run after the allowlist addition

Command: `uv run pytest -q tests/test_259_gate_sees_host_profile.py tests/test_gates.py tests/test_us5_gates.py tests/test_253_local_gate_width.py`.

Verbatim result excerpts:

```text
tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials PASSED [  0%]
tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12 PASSED [  1%]
tests/test_259_gate_sees_host_profile.py::test_bwrap_gate_sees_host_profile_in_nested_worktree_without_key FAILED [  2%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[unset] PASSED [  3%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[exported-empty] PASSED [  4%]
tests/test_259_gate_sees_host_profile.py::test_gate_refuses_unknown_profile_without_silent_fallback PASSED [  5%]
tests/test_259_gate_sees_host_profile.py::test_allowlist_adds_exactly_the_host_profile_and_scrubs_hostile_mapping PASSED [  6%]
E       AssertionError: bwrap: No permissions to create a new namespace, likely because the kernel does not allow non-privileged user namespaces. See <https://deb.li/bubblewrap> or <file:///usr/share/doc/bubblewrap/README.Debian.gz>.
=========================== short test summary info ============================
FAILED tests/test_259_gate_sees_host_profile.py::test_bwrap_gate_sees_host_profile_in_nested_worktree_without_key
FAILED tests/test_gates.py::test_a_noisy_failing_gate_keeps_its_last_32_kib
FAILED tests/test_gates.py::test_demo_passing_manifest_runs_every_declared_gate
FAILED tests/test_gates.py::test_demo_failing_gate_reports_its_exit_code_and_both_streams
FAILED tests/test_gates.py::test_demo_hanging_gate_times_out_and_the_next_gate_still_runs
FAILED tests/test_gates.py::test_a_gate_subprocess_never_sees_the_factorys_credentials
FAILED tests/test_us5_gates.py::test_gate_reading_outside_worktree_fails_inside_boundary
FAILED tests/test_us5_gates.py::test_boundary_gate_outcomes_match_host_for_existing_suite
FAILED tests/test_us5_gates.py::test_boundary_gate_failure_matches_host - Ass...
FAILED tests/test_us5_gates.py::test_boundary_hanging_gate_times_out_and_kills_children
FAILED tests/test_us5_gates.py::test_gate_can_write_in_its_own_nested_worktree_inside_the_boundary
FAILED tests/test_us5_gates.py::test_a_gate_that_commits_is_not_asked_who_it_is
================== 12 failed, 96 passed, 1 skipped in 24.19s ===================
```

The required bwrap scenario FAILED, rather than skipped: `/usr/bin/bwrap` exists, but this attempt cannot create a user namespace. The six other new cases passed. All twelve failures report the same namespace refusal. The existing test files and skip guards remain unedited. Full logs remain under ignored `.cache/259-us1/`. This is blocked verification evidence, not a passing development run.

## Exact preflight before declared gates

`ergane check output . --base-ref f37725cf81a15a83b44e50cb3384914103008354 --write-scope worktree --diff-size-limit 98304`:

```text
output: PASS
has_diff: yes
patch_bytes: 11073
limit_bytes: 98304
```

## Unchanged declared gates

Ran `factory.verify.gates.run_gates(Path.cwd())` with the committed `ergane.yaml`, its declared runtime and command, and no executor override:

```text
test: FAIL exit=1
command: uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
bwrap: No permissions to create a new namespace, likely because the kernel does not allow non-privileged user namespaces. See <https://deb.li/bubblewrap> or <file:///usr/share/doc/bubblewrap/README.Debian.gz>.
```

The declared gate could not launch for the same namespace reason. No full-suite PASS or later worker deployment reading is claimed.

## Attempt 2 verification

The prior implementation and test-first controls were preserved unchanged.
Re-ran the complete development command above. Verbatim result excerpts:

```text
tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials PASSED [  0%]
tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12 PASSED [  1%]
tests/test_259_gate_sees_host_profile.py::test_bwrap_gate_sees_host_profile_in_nested_worktree_without_key FAILED [  2%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[unset] PASSED [  3%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[exported-empty] PASSED [  4%]
tests/test_259_gate_sees_host_profile.py::test_gate_refuses_unknown_profile_without_silent_fallback PASSED [  5%]
tests/test_259_gate_sees_host_profile.py::test_allowlist_adds_exactly_the_host_profile_and_scrubs_hostile_mapping PASSED [  6%]
================== 12 failed, 96 passed, 1 skipped in 20.85s ===================
```

All twelve failures again report the namespace refusal. A direct diagnostic,
`/usr/bin/bwrap --ro-bind / / --unshare-user /usr/bin/true`, exits 1:

```text
bwrap: No permissions to create a new namespace, likely because the kernel does not allow non-privileged user namespaces. See <https://deb.li/bubblewrap> or <file:///usr/share/doc/bubblewrap/README.Debian.gz>.
```

The required bwrap scenario remains a FAIL. Its presence guard has not been
broadened, and no existing tests, harness, manifest or executor were changed.
Full retry logs are in ignored `.cache/259-us1/*attempt-2.log`.

The exact pinned output check passed immediately before the retry's unchanged
declared gates:

```text
output: PASS
has_diff: yes
patch_bytes: 16613
limit_bytes: 98304
```

Then `run_gates(Path.cwd())`, with no executor or manifest override, returned:

```text
test: FAIL exit=1
command: uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
bwrap: No permissions to create a new namespace, likely because the kernel does not allow non-privileged user namespaces. See <https://deb.li/bubblewrap> or <file:///usr/share/doc/bubblewrap/README.Debian.gz>.
```

Verification remains blocked on a namespace-capable runner. The configured
`ATTEMPT_ARCHIVE` directory is absent in this session, so writing its `question`
file failed with `FileNotFoundError`; no ferry question was delivered.

## Attempt 3 verification after the host namespace correction

The implementation, test file, executors and skip guards remain unchanged.
The earlier blocked runs above are retained as the pre-fix record.

Command: `uv run pytest -q tests/test_259_gate_sees_host_profile.py tests/test_gates.py tests/test_us5_gates.py tests/test_253_local_gate_width.py`.

Verbatim result excerpts:

```text
tests/test_259_gate_sees_host_profile.py::test_subprocess_gate_sees_host_profile_without_credentials PASSED [  0%]
tests/test_259_gate_sees_host_profile.py::test_gate_resolves_declared_local_12 PASSED [  1%]
tests/test_259_gate_sees_host_profile.py::test_bwrap_gate_sees_host_profile_in_nested_worktree_without_key PASSED [  2%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[unset] PASSED [  3%]
tests/test_259_gate_sees_host_profile.py::test_gate_sees_no_empty_profile_and_resolves_local_4[exported-empty] PASSED [  4%]
tests/test_259_gate_sees_host_profile.py::test_gate_refuses_unknown_profile_without_silent_fallback PASSED [  5%]
tests/test_259_gate_sees_host_profile.py::test_allowlist_adds_exactly_the_host_profile_and_scrubs_hostile_mapping PASSED [  6%]
tests/test_us5_gates.py::test_a_gate_can_launch_the_agent_runner_inside_the_boundary SKIPPED [ 61%]
======================= 108 passed, 1 skipped in 21.07s ========================
```

The required nested-worktree bwrap scenario ran and passed. The complete log is
in ignored `.cache/259-us1/development-attempt-3.log`.

### Exact preflight and unchanged declared gates

The pinned `ergane check output . --base-ref f37725cf81a15a83b44e50cb3384914103008354 --write-scope worktree --diff-size-limit 98304`
ran with the worktree's existing `.venv/bin` on `PATH`, before the full gate:

```text
output: PASS
has_diff: yes
patch_bytes: 18990
limit_bytes: 98304
```

Ran `run_gates(Path.cwd())` with the committed manifest and no overrides.
Verbatim gate result:

```text
test: FAIL exit=1
command: uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-39f8725dc36d4f08a604a5bae7f85208
{"status": "FAIL", "errors": ["worker 0: failed: ['exit-1', 'call-failed:tests/test_distribution_install.py::test_clean_install_version_reports_built_version', 'call-failed:tests/test_distribution_install.py::test_clean_install_registry_resolves_inside_package', 'call-failed:tests/test_distribution_install.py::test_clean_home_skill_status_reports_installed_release', 'call-failed:tests/test_distribution_install.py::test_installs_alongside_unrelated_ergane_distribution']", "worker 1: failed: ['exit-1', 'call-failed:tests/test_198_us3_refinement_delivery.py::test_source_wheels_sdist_rebuild_and_installer_preserve_refine_spec']"]}
```

Verbatim summaries from the four workers, in worker-index order:

```text
4 failed, 2621 passed, 11 skipped, 7 warnings in 836.35s (0:13:56)
1 failed, 3357 passed, 25 skipped, 14 warnings in 953.59s (0:15:53)
2846 passed, 8 skipped, 25 warnings in 843.21s (0:14:03)
274 passed, 12 skipped in 76.48s (0:01:16)
```

All seven new profile cases also passed in the full gate's worker-1 call events.
The five failures above each occur when an existing test invokes
`sys.executable -m venv`. A diagnostic rerun of the refinement-delivery test
through the unchanged `BwrapGateExecutor` reproduced the failure at
`tests/test_198_us3_refinement_delivery.py:302`.

Interpreter inspection returned:

```text
base executable: /usr/bin/python3.14
base prefix: /usr
ensurepip available: False
```

A separate real bwrap diagnostic created its own temporary directory and
invoked that interpreter's `-m venv`. Verbatim output excerpt:

```text
exit=1
The virtual environment was not created successfully because ensurepip is not
available.  On Debian/Ubuntu systems, you need to install the python3-venv
package using the following command.

    apt install python3.14-venv

You may need to use sudo with that command.  After installing the python3-venv
package, recreate your virtual environment.
```

The namespace blocker is resolved; complete verification is now blocked by the
runner's missing venv support. Provisioning a system package would write outside
this node's worktree. No package, manifest, executor, skip guard or existing test
was changed. `ATTEMPT_ARCHIVE` is not an available directory, so no ferry question
was written. Full gate and diagnostic logs remain in ignored `.cache/259-us1/`
and the parallel record directory above. No full-suite PASS or worker deployment
reading is claimed.
