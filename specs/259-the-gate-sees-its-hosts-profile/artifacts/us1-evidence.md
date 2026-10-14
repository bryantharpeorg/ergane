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
