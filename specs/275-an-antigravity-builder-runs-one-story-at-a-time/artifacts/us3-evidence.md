# 275-US3 evidence: the sandbox reaches the keyring and nothing else on the bus

Base: `e8caf73111cf14b275447b90917a76459ff24242`. Every run below was made in
this worktree, with no real `agy`, bus, keyring or `xdg-dbus-proxy` (plan trap
14). The proxy is a script written into `tmp_path` that binds an empty socket
under a bare name; `bwrap` is a stand-in that records its argv and then becomes
`tests/stub_agy.py`.

## The failing tests first (T014)

`tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py`, run against the
base's `factory/`, before any file of this story existed under `factory/`:

```
$ uv run pytest -q -o addopts= tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
ImportError while importing test module '.../tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py'.
tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py:29: in <module>
    from factory.workgraph import session_bus
E   ImportError: cannot import name 'session_bus' from 'factory.workgraph'
!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!
1 error in 0.07s
```

The same run with `factory/workgraph/session_bus.py` present and the base's
`adapter.py`, which is the state after T015 and before T016:

```
7 failed, 15 passed in 1.35s
FAILED ...::test_a_proxy_that_cannot_be_started_refuses_the_attempt_before_agy
FAILED ...::test_a_sandboxed_attempt_holds_the_proxy_for_exactly_the_childs_life[agent-error]
FAILED ...::test_a_sandboxed_attempt_holds_the_proxy_for_exactly_the_childs_life[completed]
FAILED ...::test_the_bus_is_bound_read_only_at_the_users_path_only_when_a_socket_is_handed_over[antigravity]
FAILED ...::test_the_bus_is_bound_read_only_at_the_users_path_only_when_a_socket_is_handed_over[claude]
FAILED ...::test_the_bus_is_bound_read_only_at_the_users_path_only_when_a_socket_is_handed_over[codex]
FAILED ...::test_the_host_backend_launches_the_agent_alone
```

The 15 passes are the tests of `session_bus.py` itself and the controls this
story must keep true: an attempt on the host backend starts no proxy, with a
proxy waiting on `PATH`.

## The development check (T017)

US3's development command from the plan, with the seven existing modules it
names unedited:

```
$ uv run pytest -q tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_sandbox_mount_set.py tests/test_164_us2_sandbox_launch.py tests/test_190_us2_confinement.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
1130 passed, 1 warning in 40.31s
```

This first run was made before the missing-executable test was corrected
(below); the same command was run again on the final tree, under "The declared
gate".

The 22 tests of this story cover the six scenarios:

- US3-S1: `test_the_proxy_argv_is_exactly_the_declared_list`,
  `test_the_bus_is_bound_read_only_at_the_users_path_only_when_a_socket_is_handed_over`
  (claude, codex, antigravity) and
  `test_a_sandboxed_attempt_holds_the_proxy_for_exactly_the_childs_life`.
- US3-S2: that last test, for a completed and for a failed child, and
  `test_the_proxy_is_stopped_and_its_socket_removed_however_the_body_ends`
  (a body that ends, raises and is interrupted).
- US3-S3: `test_a_missing_proxy_executable_is_refused_by_name`,
  `test_a_socket_that_does_not_appear_in_time_is_refused_by_name` (silent,
  late) and `test_a_proxy_that_cannot_be_started_refuses_the_attempt_before_agy`.
- US3-S4: the bind test's claude and codex cases. It asserts that the argv
  built without a socket contains no bus path, and that the argv built with
  one is exactly that argv plus `--ro-bind <socket> /run/user/<uid>/bus`, with
  no `--setenv` naming the bus.
- US3-S5: `test_an_attempt_on_the_host_backend_starts_no_proxy` and
  `test_the_host_backend_launches_the_agent_alone`.
- US3-S6: `test_the_host_bus_is_the_declared_one_or_the_users_own` and
  `test_without_a_declared_address_the_proxy_is_offered_the_users_own_bus`.

**One limit.** The "socket within 10 seconds" case is proved on
`keyring_bus` with a shortened wait, not through the adapter, which always
uses the declared `PROXY_READY_S` of 10.0 seconds.

## What the tests are worth (mutations)

Each mutation was applied to one file under `factory/`, the test module was
run against it, and the file was restored afterwards.

| Mutation | Result |
| --- | --- |
| No bus bind in the bwrap argv | 5 failed, 17 passed |
| No proxy is ever started | 3 failed, 19 passed |
| The proxy is given the whole bus (no `--filter --talk=`) | 7 failed, 15 passed |
| The proxy and its socket are left behind | 9 failed, 13 passed |
| The launch does not wait for the socket | 7 failed, 15 passed |
| The declared address is ignored | 6 failed, 16 passed |
| The sandbox bind is writable | 5 failed, 17 passed |
| A refused proxy is not turned into a launch failure | 1 failed, 21 passed |
| The timeout refusal does not name `xdg-dbus-proxy` | 2 failed, 20 passed |
| The missing-executable refusal drops its own words `xdg-dbus-proxy` | 1 failed, 21 passed |

Every mutation is caught.

The last row needed one correction to the test. Its first version started the
proxy under the name `xdg-dbus-proxy`, so the name reached the refusal through
`FileNotFoundError`'s own text as well as through the message, and the mutation
passed all 22 tests. The test now tries an executable whose path does not
carry the name, so only the refusal's own words can supply it.

## The declared gate

The unchanged gate command from `ergane.yaml`:

```
$ uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600
parallel gate records: .cache/parallel-137d43ac77cb45128eef2507098aba7e
{"status": "PASS", "errors": []}
EXIT=0
```

The gate's own record (`aggregate.json`) holds 9928 outcomes. All 22 tests of
this story passed, and so did every test of the modules the plan names as
preserved: `test_sandbox_mount_set.py` (9), `test_164_us2_sandbox_launch.py`
(3), `test_190_us2_confinement.py` (8), `test_adapter.py` (64),
`test_160_us2_codex_attempt_evidence.py` (15), `test_workgraph_sweep.py` (144)
and `test_final_sweep.py` (865).

This run preceded one edit. Afterwards the missing-executable test was
tightened as described above; no file under `factory/` changed. The
development command was run again on the final tree:

```
1130 passed, 1 warning in 39.79s
```

The full gate was not run again after that edit to the test.

## What this diff covers

- `factory/workgraph/session_bus.py`: `host_bus_address`, `sandbox_bus_path`,
  `proxy_argv`, `keyring_bus`, `SessionBusError`, and a stop that escalates
  from a request to a kill after `PROXY_STOP_S`.
- `factory/workgraph/adapter.py`: the `session_bus` field, the read-only
  bind, `_keyring_bus` and the `needs_keyring_bus` flag.
- `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py`.

The live proof, a sandboxed `agy` reaching a real keyring, is the
qualification run after deploy, which is outside this diff.
