# 275-US3 evidence: the sandbox reaches the keyring and nothing else on the bus

Base: `d780d5c29e57860c76e07305cf960710dfb5c09b` when the runs below were first
made. The branch was later merged with the landing branch at
`02ab514a1a243d4a4c0aa394bb582d7f03a8522f`, now the base of this diff, and the
gate and the development command were run again on that merged tree (see
"Rerun after the sync merge"). Every run below was made in
this worktree. No real bus, keyring, `xdg-dbus-proxy` or `agy` was used by any
test (plan trap 14): the proxy is a script each test writes into `tmp_path`,
which creates a plain file where the real one binds a socket.

## The failing tests first (T014)

`tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py` was run against
this base, before any line of `factory/` changed. The base has no
`factory/workgraph/session_bus.py`, so the module cannot be imported:

```
$ uv run pytest -q -o addopts= tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
E   ModuleNotFoundError: No module named 'factory.workgraph.session_bus'
ERROR tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.08s
```

A collection error says nothing about which claim fails. So the same tests
were run once more on a read-only export of the base's `factory/`, `tests/`
and `pyproject.toml` (`git archive d780d5c`), with `factory/workgraph/adapter.py`
exactly the base's and `factory/workgraph/session_bus.py` present and empty.
On import the adapter reported the export's own path, so it was the base's.

```
14 failed, 3 passed in 0.33s
```

| Failing test | Why it failed on the base |
| --- | --- |
| `test_the_proxy_argv_is_exactly_the_keyring_filter` | no `proxy_argv` |
| `test_the_host_bus_address_is_the_declared_unix_path_or_the_users_bus` (4 cases) | no `host_bus_address` |
| `test_the_sandbox_bus_path_is_the_users_bus` | no `sandbox_bus_path` |
| `test_keyring_bus_starts_the_proxy_in_its_own_folder_and_stops_it`, `test_an_exception_inside_the_scope_stops_the_proxy_too` | no `keyring_bus` |
| `test_a_proxy_missing_from_the_path_is_a_named_failure`, `test_a_proxy_that_never_makes_its_socket_is_stopped_and_named` | no `SessionBusError` |
| `test_the_sandbox_binds_the_socket_read_only_at_the_users_bus` | `AgentInvocation` takes no `session_bus` |
| `test_a_sandboxed_antigravity_attempt_runs_behind_its_own_proxy` | `'AgentInvocation' object has no attribute 'session_bus'`: no proxy was started for the attempt |
| `test_a_proxy_that_cannot_serve_stops_the_attempt_before_agy_starts` (`[missing]`, `[never]`) | the same `AttributeError`, reached only after `agy` was launched: the base raises no `AdapterError` for a proxy that cannot serve the attempt |

The three passes are controls. They pass on the base, and they must pass after
this story: a Claude Code sandbox and a Codex sandbox carry no bus bind
(US3-S4), and an Antigravity attempt on the host backend starts no proxy
(US3-S5). On the base the last one holds because nothing ever starts a proxy.
After this story it holds because the host backend is refused one.

## The development check (T017)

US3's development command from the plan, with the seven existing modules it
names unedited (`git diff --stat` on them is empty):

```
$ uv run pytest -q -o addopts= tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_sandbox_mount_set.py tests/test_164_us2_sandbox_launch.py tests/test_190_us2_confinement.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1133 passed in 49.53s
```

The new module alone, at the dial the story declares:

```
$ uv run pytest -q -o addopts= tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
17 passed in 10.62s
```

The ten seconds are one test waiting the real `PROXY_READY_S`, 10.0, for a
socket that never comes (US3-S3). The dial was not shortened for the test.

A wider run, over the modules the development command does not name and that
build an `AgentInvocation`, pin the Codex toolchain, or drive an Antigravity
attempt:

```
$ uv run pytest -q -o addopts= tests/test_155_us4_codex_toolchain.py tests/test_161_us1_deployment.py tests/test_235_disk_backed_sandbox_temp.py tests/test_codex_declared_runtime_wiring.py tests/test_toolchain_discovery.py tests/test_us1_long_lived_token.py tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py tests/test_config.py tests/test_155_us1_codex_gateway.py tests/test_155_us3_codex_subscription.py
206 passed, 1 warning in 4.53s
```

## What each scenario rests on

| Scenario | Test | What it shows |
| --- | --- | --- |
| US3-S1 | `test_the_proxy_argv_is_exactly_the_keyring_filter` | `proxy_argv` is `[xdg-dbus-proxy, <host bus>, bus, --filter, --talk=org.freedesktop.secrets]` |
| US3-S1 | `test_keyring_bus_starts_the_proxy_in_its_own_folder_and_stops_it` | the proxy is started in a folder it creates itself, under a path far past 108 bytes, with the bare name `bus`; its working directory is that folder |
| US3-S1 | `test_the_sandbox_binds_the_socket_read_only_at_the_users_bus` | the one difference an invocation's socket makes to the bwrap argv is `--ro-bind <socket> /run/user/<uid>/bus`; no `--setenv` was added |
| US3-S1 | `test_a_sandboxed_antigravity_attempt_runs_behind_its_own_proxy` | through the real adapter: the proxy's argv, its folder (`<archive>/keyring-bus`), and the real argv's bind |
| US3-S2 | the two tests above, and `test_an_exception_inside_the_scope_stops_the_proxy_too` | on a normal exit and on an exception the socket file is gone and the proxy is no longer running |
| US3-S2 | `test_a_sandboxed_antigravity_attempt_runs_behind_its_own_proxy` | the order is proxy started, child ended, proxy stopped |
| US3-S3 | `test_a_proxy_missing_from_the_path_is_a_named_failure`, `test_a_proxy_that_never_makes_its_socket_is_stopped_and_named` | `SessionBusError` names `xdg-dbus-proxy`; a proxy that made no socket is stopped |
| US3-S3 | `test_a_proxy_that_cannot_serve_stops_the_attempt_before_agy_starts[missing]`, `[never]` | the attempt raises `AdapterError` naming `xdg-dbus-proxy`, and the stand-in `agy` left no record: it was never started |
| US3-S4 | `test_claude_code_and_codex_sandboxes_get_no_bus_bind[claude]`, `[codex]` | no mount destination is under `/run/user/`, and no mount source is a socket named `bus` |
| US3-S5 | `test_an_antigravity_attempt_on_the_host_backend_starts_no_proxy` | with no `xdg-dbus-proxy` on `PATH` the attempt still completes; no `keyring-bus` folder exists |
| US3-S6 | `test_the_host_bus_address_is_the_declared_unix_path_or_the_users_bus` (4 cases) | a `unix:path=` address is taken as declared; none, a `tcp:` one, or a `unix:abstract=` one gives `unix:path=/run/user/<uid>/bus` |

**US3-S4, "exactly what it was before this spec."** The tests above show the
bind is absent. That the argv is the same argv was checked by building it on
the base and on this branch, from the same planted toolchain, and comparing:

```
claude: 72 tokens, identical to the base once tmp run numbers are normalised: True
codex: 72 tokens, identical to the base once tmp run numbers are normalised: True
```

The base's argv came from a read-only checkout of `d780d5c`'s `factory/` and
`tests/`, which reported its own path on import. The run numbers differ
because the two were separate pytest runs.

## What this diff covers

| Module | What it proves |
| --- | --- |
| `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py` | Scenarios 1 to 6 |
| `tests/test_sandbox_mount_set.py`, `tests/test_164_us2_sandbox_launch.py`, `tests/test_190_us2_confinement.py` | The bwrap mount set, the sandbox launch and the confinement profile are unchanged, unedited |
| `tests/test_adapter.py` | Backend resolution and the Claude Code launch are unchanged |
| `tests/test_160_us2_codex_attempt_evidence.py` | A Codex invocation still opens its two raw sinks |
| `tests/test_workgraph_sweep.py` | `factory/workgraph/session_bus.py` names none of `returncode`, `communicate`, `check_returncode` |
| `tests/test_final_sweep.py` | No enforcement word and no unapproved import under `factory/` |

## Two things the tests do not show

- **The live sandbox.** No test here runs `bwrap` or a real `xdg-dbus-proxy`.
  That `--ro-bind` of the proxy's socket lets a sandboxed `agy` reach the
  keyring is the qualification run after deploy, which is the Operator's.
- **A worker killed outright.** The proxy is stopped in a `finally`, which
  covers every end of the attempt that returns to the adapter. It is a plain
  child of the worker process, so a worker killed without unwinding leaves it
  running. That was seen once here, when a test run was killed by hand: one
  stand-in proxy stayed alive and was terminated by its pid. The story does
  not ask for more, and this diff adds nothing for it.

## The declared gate

The unchanged declared gate, run alone on this tree under its default
`local-4` profile (four workers on one VM), with no file edited while it ran:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-10c136f34d874d36a2059429c5807bca
{"status": "PASS", "errors": []}
```

The four workers' own final lines, from the gate's records:

```
worker-0: 2888 passed, 4 skipped, 18 warnings in 840.75s (0:14:00)
worker-1: 3088 passed, 24 skipped, 22 warnings in 1037.90s (0:17:17)
worker-2: 3645 passed, 16 skipped, 6 warnings in 950.01s (0:15:50)
worker-3: 279 passed, 12 skipped in 78.43s (0:01:18)
```

That is 9900 passed and 56 skipped. The gate's event records list all 17
tests of `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py` as
passed.

**One edit was made after this run: this section.** The gate refuses a tree
that changes under it, so its result could not be in the file it tested. A
first run was stopped by that guard for the opposite reason: this file was
being drafted while the gate ran, and the gate stopped itself after 50
seconds with "source tree changed during the run". It tested nothing and is
not the run above. The PASS above is of the tree as returned, apart from
these lines.

## Rerun after the sync merge

The runs above were made on `d780d5c` plus this story's four files. The branch
was then merged with the landing branch at `02ab514`, which brought in other
stories' work and none of this one's. The diff against that base is the same
four files: no line of `factory/` or `tests/` in this story changed after the
runs above. The gate was therefore run again on the merged tree, with nothing
else running and no file edited while it ran:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-7aa24c3663ef4866bbbcf23ea5706fd0
{"status": "PASS", "errors": []}

worker-0: 2797 passed, 19 skipped, 33 warnings in 836.19s (0:13:56)
worker-1: 3856 passed, 7 warnings in 1862.72s (0:31:02)
worker-2: 3022 passed, 25 skipped, 10 warnings in 938.49s (0:15:38)
worker-3: 279 passed, 12 skipped in 78.84s (0:01:18)
```

That is 9954 passed and 56 skipped. The development command, rerun on the
merged tree with the seven existing modules still unedited:

```
$ uv run pytest -q -o addopts= tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_sandbox_mount_set.py tests/test_164_us2_sandbox_launch.py tests/test_190_us2_confinement.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1141 passed in 48.84s
```
