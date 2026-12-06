# Plan: An Antigravity builder runs one story at a time

## Reviewed source

Reviewed at `a291a655b76ab32d151971b064ab8bd75952acfa` on `ergane-buildout`,
which is the live worker's revision. This spec's own pull request adds D-089.
Recheck every anchor by symbol at your assignment base. The line numbers are
hints.

**Registry (US1)**
- `ROUTE_GATEWAY` (`factory/config.py:155`); `ROUTE_SUBSCRIPTION` (`factory/config.py:157`)
- `CLAUDE_CODE_EFFORTS` (`factory/config.py:166`): the five levels `agy --effort` also takes
- `_AGENT_DERIVATION` (`factory/config.py:178`); `factory/config.py:185` — `derive_agent_and_route` (an agent it does not name derives to the gateway route)
- `factory/config.py:381` — `_build_persona`: the known-agent check reads `_ADAPTERS`, then the route is read or derived, then the model rule, then the effort rule at `factory/config.py:494`, which names `("codex", "claude-code")`

**Adapter (US1, US2, US3)**
- `STDOUT_LOG_NAME` (`factory/workgraph/adapter.py:117`); `CODEX_EVENTS_NAME` (`factory/workgraph/adapter.py:119`); `CODEX_STDERR_NAME` (`factory/workgraph/adapter.py:120`)
- `factory/workgraph/adapter.py:127` — `InvocationOutputPolicy`; `factory/workgraph/adapter.py:329` — `AgentInvocation`
- `PASSTHROUGH_ENV` (`factory/workgraph/adapter.py:140`); `CLAUDE_CODE_OAUTH_TOKEN` (`factory/workgraph/adapter.py:150`); `ATTEMPT_ARCHIVE_ENV` (`factory/workgraph/adapter.py:212`)
- `factory/workgraph/adapter.py:401` — `HostAgentBackend`; `factory/workgraph/adapter.py:432` — `BwrapBackend`; `factory/workgraph/adapter.py:577` — `BwrapBackend._build_argv` (binds collected into `binds`, then `ordered_binds`)
- `factory/workgraph/adapter.py:896` — `adapter_for` (calls the class with no arguments)
- `factory/workgraph/adapter.py:1094` — `_seed_node_home` (the git identity)
- `factory/workgraph/adapter.py:1145` — `attempt_env`; the Claude token is handed over at `factory/workgraph/adapter.py:1186` to every agent but Codex
- `factory/workgraph/adapter.py:1216` — `CredentialStage`
- `factory/workgraph/adapter.py:1250` — `SharedAttemptPolicy`. In `run_attempt`, a subscription stage with no `path` raises `AdapterError` at `factory/workgraph/adapter.py:1360`. The invocation opens at `factory/workgraph/adapter.py:1414`, the backend is resolved at `factory/workgraph/adapter.py:1418`, the prompt is fed at `factory/workgraph/adapter.py:1447`, and `_monitor` returns the termination at `factory/workgraph/adapter.py:1448`.
- `factory/workgraph/adapter.py:1531` — `_resolve_backend`; `factory/workgraph/adapter.py:1585` — `_finish_raw_files`; `factory/workgraph/adapter.py:1609` — `_rotate_raw_files`; `factory/workgraph/adapter.py:1628` — `_open_invocation`; `factory/workgraph/adapter.py:1656` — `_invocation`
- `factory/workgraph/adapter.py:1805` — the one place an exit code becomes `COMPLETED`
- `factory/workgraph/adapter.py:2251` — `CodexAdapter`, the shape to copy: `run_attempt` at `factory/workgraph/adapter.py:2287`, `_argv` at `factory/workgraph/adapter.py:2319`, `_provider_env` at `factory/workgraph/adapter.py:2352`, `_deliver_prompt` at `factory/workgraph/adapter.py:2373`, `_seed_home` at `factory/workgraph/adapter.py:2448`, `_archive_final_message` at `factory/workgraph/adapter.py:2523`, `_turn_happened` at `factory/workgraph/adapter.py:2545`
- `_ADAPTERS` (`factory/workgraph/adapter.py:2664`); `factory/workgraph/adapter.py:2739` — `_feed_prompt` (writes the prompt and closes stdin)

**Evidence (US2)**
- `factory/activities/agent_activities.py:745` — `_classify_auth_failure` (acts only on `AGENT_ERROR` or `PRE_AGENT_FAILURE`; adds `CODEX_STDERR_NAME` to the logs it scans at `factory/activities/agent_activities.py:776`); `factory/activities/agent_activities.py:808` — `_codex_evidence_for_result` (calls any adapter's `_current_evidence`)
- `factory/usage/runner.py:89` — `_codex`; `factory/usage/runner.py:147` — `archive_execution_usage` (Claude and Codex only)
- `factory/attestation/archive.py:278` and `factory/attestation/archive.py:332` — raw transcripts kept out of packets by the words `codex`, `sessions`, `session` and `rollout`
- `factory/verify/question.py:86` — `detect_operator_question` (reads `stdout.log`)

**Lease (US4)**
- `factory/workgraph/workflow.py:931` — `_OwnerBracket` (takes any `release` callable)
- `OWNER_BUSY_WAIT_MAX_S` (`factory/workgraph/workflow.py:447`)
- `factory/workgraph/workflow.py:2634` and `factory/workgraph/workflow.py:5913` — the two places `_acquire_codex_owner` runs before an attempt is charged
- `factory/workgraph/workflow.py:3402` — `_carries_codex_owner`; `factory/workgraph/workflow.py:3409` — `_acquire_codex_owner` (the busy backoff at `factory/workgraph/workflow.py:3457`); `factory/workgraph/workflow.py:3472` — `_release_codex_owner`
- `factory/workgraph/codex_credential.py:970` — `admit_codex_owner`, the activity shape to copy
- `factory/locking.py:53` — `exclusive_lock`; `factory/registry.py:159` — `resolve_state_home`
- `ACTIVITIES` (`factory/worker.py:116`), with the Codex owner activities at `factory/worker.py:137`

**Readiness (US5)**
- `factory/supervision/worker_readiness.py:125` — `freeze_builder_requirements` (puts runner names into `required_tools` at `factory/supervision/worker_readiness.py:182`)
- `factory/supervision/worker_readiness.py:210` — `observed_builder_host` (looks each required tool up on `PATH`)
- `factory/supervision/worker_readiness.py:258` — `_check`; `factory/supervision/worker_readiness.py:275` — `_check_builder`

**Tests**
- `tests/stub_codex.py` — the stand-in CLI to copy for `tests/stub_agy.py`
- `tests/test_adapter.py:440` — `test_every_registered_adapter_keeps_the_one_method_protocol`
- `tests/test_workgraph_sweep.py:1359` — `test_nothing_else_in_the_component_reads_a_process_at_all`
- `ENFORCEMENT_WORDS` (`tests/test_final_sweep.py:470`)

## Dispatch

Build every story with GLM 5.4. The Operator's shared registry has no GLM 5.4
persona today: `glm54-implementer` exists only in plate-solver's overlay. So
dispatch needs one persona change on the worker host, on Bryan's word. The
judge is whatever the host registry's `judge` persona names at dispatch.

## US1 design

**The names.** In `factory/config.py`, beside `CLAUDE_CODE_EFFORTS`, add:
- `ANTIGRAVITY_AGENT = "antigravity"`;
- `ANTIGRAVITY_EXECUTABLE = "agy"`;
- `ANTIGRAVITY_BUS_PROXY = "xdg-dbus-proxy"`;
- `ANTIGRAVITY_EFFORTS = CLAUDE_CODE_EFFORTS`.

These names live in `factory/config.py`, so readiness (US5) can import them
without importing the adapter.

**The registry.** In `_build_persona`, after the model rule, refuse an
Antigravity persona in each of these cases:
- `route` is anything but `subscription`. A missing `route` derives to
  `gateway`, so a missing route is refused too. The refusal says "agent
  'antigravity' runs only on route 'subscription'".
- The model does not start with `gemini-`. The refusal names the model.
- It has a fallback.

In the effort rule at `factory/config.py:494`, accept `antigravity` beside
`codex` and `claude-code`, and check it against `ANTIGRAVITY_EFFORTS`. Keep
the word `reasoning_effort` in every refusal, and keep every Codex and Claude
Code message byte for byte.

**The adapter.** Add `AntigravityAdapter` to `factory/workgraph/adapter.py`,
just above `_ADAPTERS`, and register it there under `ANTIGRAVITY_AGENT`. Copy
`CodexAdapter`'s shape:
- `name = ANTIGRAVITY_AGENT`.
- `__init__(self, *, executable=ANTIGRAVITY_EXECUTABLE, grace_s=DEFAULT_GRACE_S, backend=None)`.
- `run_attempt`, delegating to `SharedAttemptPolicy` exactly as Codex does.
- `_argv(context)` returns `[self.executable, "-p=", "--input-format",
  "stream-json", "--output-format", "stream-json", "--model",
  context.model_alias, *effort, "--dangerously-skip-permissions",
  "--disable-slash-commands", "--print-timeout", "0s"]`. `effort` is
  `["--effort", context.reasoning_effort]` when an effort is declared, and
  empty otherwise. Raise `AdapterError` for an effort outside
  `ANTIGRAVITY_EFFORTS`.
- `_provider_env(env, context)` pops `ANTHROPIC_AUTH_TOKEN`,
  `ANTHROPIC_BASE_URL`, `CLAUDE_CODE_MAX_CONTEXT_TOKENS` and
  `CLAUDE_CODE_OAUTH_TOKEN`, and adds nothing.
- `_deliver_prompt(process, prompt)` awaits `_feed_prompt(process,
  json.dumps({"event": "user", "message": {"content": prompt}}) + "\n")`.
- `_credential(context)` returns `CredentialStage(gateway=False, path=None,
  keyring=True, source="desktop keyring over the session bus")`.
- `_seed_home(home, credential_path, context=None)` calls
  `_seed_node_home(home, None)` and nothing else.
- `_transcripts(...)` returns `[]`. The raw stream is already in the archive.
- `_refusal_markers()` returns `("Authentication required",)`.

US1 does not set `output_policy`. It stays `COMBINED` until US2.

**The keyring stage.** Add a defaulted field `keyring: bool = False` to
`CredentialStage`. At `factory/workgraph/adapter.py:1360`, raise only when the
path is missing **and** the stage is not `keyring`.

**The Claude token.** At `factory/workgraph/adapter.py:1187`, hand the token
to every agent except Codex **and** Antigravity. Nothing else in
`attempt_env` changes.

**The doc.** Add `docs/antigravity-builder.md` covering:
- the persona to add, with an example `antigravity-implementer` entry: `agent:
  antigravity`, `route: subscription`, `model: gemini-4-neon`,
  `reasoning_effort: high`, `write_scope: worktree`, `needs_worktree: true`,
  `timeout: 14400`;
- the one-time interactive `agy` login on the worker host;
- the desktop keyring, which must be unlocked;
- `xdg-dbus-proxy`;
- the one lease;
- the limits wait;
- the terms D-089 cites.

Do not edit `personas.example.yaml` (trap 9).

## US2 design

**Raw files under the runner's own names.**
- Give `AntigravityAdapter`:
  - `output_policy = InvocationOutputPolicy.SEPARATE`;
  - `raw_events_name = "antigravity-events.jsonl"`;
  - `raw_stderr_name = "antigravity-stderr.log"`;
  - `raw_status_name = "antigravity-raw-status.json"`.
- Give `CodexAdapter` the same three attributes, set to its current names:
  `CODEX_EVENTS_NAME`, `CODEX_STDERR_NAME` and `CODEX_RAW_STATUS_NAME`.
- In `_finish_raw_files`, `_rotate_raw_files` and `_open_invocation`, read the
  three names from `self._cli`, defaulting to the Codex constants. Derive the
  rotation prefixes from the names' stems. A Codex archive must come out byte
  for byte as today.

**The final text.** Add `_archive_final_message(env, archive)`:
- read the `result` event from `archive / raw_events_name`;
- write its `response`, followed by a newline, to `stdout.log`;
- write nothing when there is no `result`.

Decode with `read_bytes().splitlines()` and `json.loads` per line, skipping
lines that are not JSON objects (trap 3).

**The turn.** `_turn_happened(context, worktree, env)` is true if and only if
the events hold a `step_update` whose `step_update.step_type` is
`agent_response` or `tool`. The archive comes from `env[ATTEMPT_ARCHIVE_ENV]`.

**The outcome.** Add `_result_unsuccessful(env) -> bool`. It is true when the
events hold no `result`, or when the last `result`'s `result.status` is not
`SUCCESS`. In `SharedAttemptPolicy.run_attempt`, right after `_monitor`
returns, set the termination to `Termination.AGENT_ERROR` when all three hold:
- the termination is `COMPLETED`;
- the CLI has `_result_unsuccessful`;
- it returns true for `{ATTEMPT_ARCHIVE_ENV: str(archive)}`.

Read no exit code there (trap 2).

**Authentication.** In `_classify_auth_failure`, add `archive /
getattr(adapter, "raw_stderr_name", CODEX_STDERR_NAME)` to the scanned logs in
place of the fixed `CODEX_STDERR_NAME`. `agy` writes "Authentication
required." to stderr, so an Antigravity `AGENT_ERROR` then becomes an
`AUTH_FAILURE`. Do not give `AntigravityAdapter` a method named
`_current_evidence` (trap 4).

**Usage.** In `factory/usage/runner.py`, add `_antigravity(events) ->
tuple[AggregatedUsage, bool]`. It reads the last `result` event's
`result.usage` and builds `AggregatedUsage` from:
- `input_tokens`;
- `output_tokens` plus `thinking_tokens`;
- `cache_read_tokens`;
- `None`, `request_count=None`, `spend_usd=0.0`.

It is clean only when that `result` exists with integer counts. In
`archive_execution_usage`, read `[archive / "antigravity-events.jsonl"]` when
`context.agent == "antigravity"`, parse it with `_antigravity`, and add
`conversation_id` to the document for that agent only. Import nothing new at
module level (trap 6).

**Packets.** At `factory/attestation/archive.py:278` and
`factory/attestation/archive.py:332`, treat a path containing `antigravity`
the way a path containing `codex` is treated.

**The stand-in.** Add `tests/stub_agy.py`, a copy of `tests/stub_codex.py`'s
shape:
- record argv, env, cwd and stdin under `.stub-agy/<n>/` in the worktree;
- read `$HOME/stub-agy-control.json` for `events` (a list of objects to print,
  one per line, on stdout), `stderr` (text), `exit_code` and `sleep_s`;
- with no control file, print an `init`, an `agent_response` step and a
  `SUCCESS` result with usage.

## US3 design

**The proxy.** Add `factory/workgraph/session_bus.py`:
- `SECRETS_SERVICE = "org.freedesktop.secrets"`, `BUS_SOCKET_NAME = "bus"`,
  `PROXY_READY_S = 10.0`, and `class SessionBusError(RuntimeError)`.
- `host_bus_address(env) -> str`: return `env["DBUS_SESSION_BUS_ADDRESS"]`
  when it starts with `unix:path=`, else `f"unix:path=/run/user/{os.getuid()}/bus"`.
- `sandbox_bus_path() -> str`: return `f"/run/user/{os.getuid()}/bus"`.
- `proxy_argv(executable, host_address) -> list[str]`: return `[executable,
  host_address, BUS_SOCKET_NAME, "--filter", f"--talk={SECRETS_SERVICE}"]`.
- `keyring_bus(folder, *, env, executable=ANTIGRAVITY_BUS_PROXY,
  ready_s=PROXY_READY_S)` is a synchronous `contextlib.contextmanager`. It:
  - creates `folder`;
  - starts the proxy with `subprocess.Popen(proxy_argv(...), cwd=folder,
    stdin=subprocess.DEVNULL)`, with stdout and stderr appended to
    `folder / "proxy.log"`;
  - waits, polling every 0.05 s with `time.sleep`, until `folder / "bus"`
    exists;
  - yields that path;
  - in a `finally`, terminates the proxy, waits up to 5 s, kills it if it is
    still alive, and removes the socket file.
- It raises `SessionBusError` naming `xdg-dbus-proxy` in two cases:
  `FileNotFoundError` from `Popen`, or no socket after `ready_s`. In the
  second case it stops the proxy first.

The socket is created by its bare name inside `folder`, with `cwd=folder`,
because an absolute path past 108 bytes cannot be bound (trap 7).

**The sandbox.**
- Add a defaulted field `session_bus: Path | None = None` to `AgentInvocation`,
  and pass it through `_invocation` to both constructors.
- In `BwrapBackend._build_argv`, when `invocation.session_bus` is set, append
  `("--ro-bind", str(invocation.session_bus), sandbox_bus_path())` to `binds`
  before `ordered_binds`. Add nothing else, and no `--setenv` (trap 8).
- `HostAgentBackend` ignores the field.

**The lifecycle.** Give `AntigravityAdapter` `needs_keyring_bus = True`. In
`_open_invocation`, resolve the backend with `self._resolve_backend(worktree,
target_repo)`. When the CLI has `needs_keyring_bus` and the backend is a
`BwrapBackend`:
- wrap the method's body in `keyring_bus(archive / "keyring-bus",
  env=os.environ)`;
- hand the yielded socket to `_invocation`;
- convert a `SessionBusError` to `AdapterError`.

Otherwise use `contextlib.nullcontext()`. The proxy then lives exactly as long
as the invocation, which outlives the child.

## US4 design

**The lease.** Add `factory/workgraph/antigravity_lease.py`. Every field of
every record has a default (trap 5).
- `ANTIGRAVITY_LEASE_EXPIRY_S = 6 * 3600`. Every builder timeout in the
  registry is 14400 s or less.
- `ANTIGRAVITY_LIMIT_WAIT_MAX_S = 6 * 3600`.
- `@dataclass AntigravityLeaseInput(epic_id: str = "", node_id: str = "")`.
- `@dataclass AntigravityLease(lease_id: str = "", epic_id: str = "",
  node_id: str = "", expires_at: str = "")`.
- `@dataclass AntigravityAdmission(lease: AntigravityLease | None = None,
  busy_retry_after_s: float = 0.0, limit_bucket: str = "", limit_reset_time:
  str = "", refusal: str = "")`.
- `lease_root() -> Path` is `resolve_state_home() / "antigravity" / "lease"`.

`admit(request, *, now, read_limits) -> AntigravityAdmission` runs under
`exclusive_lock(lease_root() / "transaction", timeout_s=0)`. `LockUnavailable`
returns busy with `1.0`.
- An `active-lease.json` whose `expires_at` is after `now` returns busy with
  `1.0`.
- An expired one is appended to `lease-journal.jsonl` with `replaced_at`, and
  then the admission continues.
- Then call `read_limits()`. A refusal returns `refusal`. A Gemini bucket at or
  below 0 returns `limit_bucket` and `limit_reset_time`, with no lease.
- Otherwise write `active-lease.json` atomically, through a temporary file and
  `replace`. It holds a new `uuid4` lease id, the epic, the node, and
  `expires_at` = `now` plus the expiry. Return the lease.

`release(lease)` deletes `active-lease.json` under the same lock only when its
`lease_id` matches.

The activities are `@activity.defn(name="admit_antigravity_lease")` and
`@activity.defn(name="release_antigravity_lease")`. Each runs the
synchronous call through `asyncio.to_thread`, with `now =
datetime.now(timezone.utc)` and `read_limits=read_antigravity_limits`. Add
both to `ACTIVITIES` in `factory/worker.py`, right after the Codex owner
activities.

**The workflow.** Add `_acquire_antigravity_lease(graph, node_id, persona) ->
_OwnerAdmission`. When the persona's agent is not `ANTIGRAVITY_AGENT`, return
`_OwnerAdmission()` before anything else. Otherwise:
- return `_OwnerAdmission()` unless `workflow.patched("antigravity-lease-v1")`;
- loop, and in each pass:
  - return `_OwnerAdmission(killed_before_attempt=True)` when a kill was
    requested;
  - run the admit activity as `admit_codex_owner` is run;
  - on a lease, return `_OwnerAdmission(result=admission)`;
  - on a refusal, raise `ApplicationError(refusal, type=GRAPH_INVALID,
    non_retryable=True)`;
  - when busy, wait on `self._kill_requested` for `min(retry *
    2**busy_count, OWNER_BUSY_WAIT_MAX_S)` seconds;
  - on a used-up limit, wait on `self._kill_requested` until the reset time,
    measured from `workflow.now()`, capped at `ANTIGRAVITY_LIMIT_WAIT_MAX_S`.
    Wait 3600 s when the reset time does not parse.

Add `_release_antigravity_lease(result)`. It runs the release activity when the
result holds a lease.

At both call sites, after `_acquire_codex_owner` returns:
- when the persona's agent is `ANTIGRAVITY_AGENT`, replace `owner_admission`
  with `await self._acquire_antigravity_lease(...)`;
- build the bracket as `_OwnerBracket(owner_admission,
  release=self._release_antigravity_lease, record=record)`;
- keep every other line.

Codex and Claude nodes run exactly the lines they run today (trap 10).

## US5 design

**The limits.** Add `factory/supervision/antigravity.py`. Every field has a
default.
- `MINIMUM_AGY_VERSION = (1, 5, 25)`.
- `@dataclass(frozen=True) LimitBucket(id: str = "", window: str = "",
  remaining_fraction: float = 0.0, reset_time: str = "")`.
- `@dataclass(frozen=True) AntigravityLimits(buckets: tuple[LimitBucket, ...]
  = (), refusal: str = "")`.
- `parse_antigravity_limits(text) -> AntigravityLimits` is pure. It needs a
  JSON object whose `status` is `SUCCESS`. It keeps every bucket in
  `command.data.groups[].buckets[]` whose `id` starts with `gemini-`. Anything
  else is a refusal that names what it saw and says "run `agy` once
  interactively on the worker host to log in".
- `read_antigravity_limits(executable=ANTIGRAVITY_EXECUTABLE, timeout_s=30.0)`
  runs `[executable, "usage", "--output-format", "json"]` through
  `subprocess.run(capture_output=True, text=True, stdin=subprocess.DEVNULL,
  timeout=timeout_s, check=False)` and parses stdout. `OSError` and
  `TimeoutExpired` are refusals.
- `used_up_bucket(limits) -> LimitBucket | None` returns the first bucket at
  or below 0.
- `read_agy_version(executable=ANTIGRAVITY_EXECUTABLE) -> tuple[int, ...] |
  None` parses the first `N.N.N` in `agy --version`.

**Readiness.**
- In `freeze_builder_requirements`, build `required_tools` from the declared
  tools plus, for each runner, `(ANTIGRAVITY_EXECUTABLE,
  ANTIGRAVITY_BUS_PROXY)` when the runner is `ANTIGRAVITY_AGENT` and the
  runner's own name otherwise. Leave `runners` and `rung_runners` as they are.
- In `_check_builder`, when any frozen runner is `ANTIGRAVITY_AGENT`, add one
  check through `_check`. It fails when `read_agy_version()` is below
  `MINIMUM_AGY_VERSION`, naming the version found, or when
  `read_antigravity_limits()` refuses, naming the refusal. It runs nothing for
  a graph with no Antigravity runner.

## Named traps

1. **Enforcement words.** `tests/test_final_sweep.py` refuses "cap",
   "budget", "quota", "throttle", "breach", "enforce", "exceed" and
   "overspend", with their inflections, in identifiers and strings under
   `factory/`. Docstrings are exempt. Say "limit", "used up" and "reset".
2. **One place reads an exit code.** `tests/test_workgraph_sweep.py` allows
   `returncode`, `communicate` and `check_returncode` only in `adapter.py` and
   `worktree.py`, bans `readline` and `readlines` in `adapter.py`, and pins
   four `Termination` members. Add no member. In
   `factory/workgraph/session_bus.py` and
   `factory/workgraph/antigravity_lease.py`, never name those three
   identifiers. `factory/supervision/antigravity.py` is outside that sweep, so
   `check=False` and reading `.returncode` there are fine.
3. **Read events by splitting bytes.** Use `read_bytes().splitlines()`, never
   `readline`. A line that is not a JSON object is skipped, not fatal.
4. **`_current_evidence` is Codex's name.** `_codex_evidence_for_result`
   calls any adapter's `_current_evidence` and feeds the result to the Codex
   decoder. `AntigravityAdapter` must not define a method with that name. Use
   `_antigravity_events`.
5. **Every payload field has a default.** `tests/test_temporal_payload_shape.py`
   checks every activity input and result.
6. **`factory/usage` may not import `subprocess`, `signal` or `temporalio`.**
   It parses files only. Import adapter names inside the function, as
   `archive_execution_usage` already does.
7. **The 108-byte socket path.** Start the proxy with `cwd=folder` and the bare
   name `bus`. An absolute path under a long archive folder fails with "Address
   already in use".
8. **The mount set is pinned.** `tests/test_sandbox_mount_set.py`,
   `tests/test_164_us2_sandbox_launch.py` and `tests/test_190_us2_confinement.py`
   pin the bwrap argv for existing runners. The bus bind appears only when
   `session_bus` is set. Add no `--setenv`: `agy` finds
   `/run/user/<uid>/bus` by itself.
9. **The example registry is policed.** `tests/test_us2_shipped_registry.py`
   and `tests/test_154_us1_cli_and_route.py` load `personas.example.yaml`.
   Document the persona in `docs/antigravity-builder.md` instead.
10. **Replay.** Consult `antigravity-lease-v1` only for an Antigravity persona.
    Every existing epic test runs without it and must not change.
11. **The protocol is one public method.** `tests/test_adapter.py` allows only
    `run_attempt` as a public callable on an adapter. Every helper starts with
    `_`. Plain attributes such as `executable`, `raw_events_name` and
    `needs_keyring_bus` are fine.
12. **`agy` exits 0 on failure.** A logged-out `agy` prints its `ERROR` result
    and exits 0. That is why US2 reads the result's status. Do not try to fix
    it in `_failure_class`.
13. **You are not given the factory's CLI (D-081).** Do not run `ergane`.
14. **No real `agy`, bus or keyring in tests.** CI has none. Use
    `tests/stub_agy.py`, a stand-in proxy script written into `tmp_path`, and
    recorded JSON. The live proof is the qualification run after deploy.
15. **The judge sees only the diff (D-037).** Every preserved behaviour is
    proved by the unedited suites passing. Paste that run into the evidence,
    and say which modules it covers.

## Refinement Record

```yaml
version: 1
reviewed_revision: a291a655b76ab32d151971b064ab8bd75952acfa
stories:
  US1:
    tests:
    - path: tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py
      status: new
      disposition: add
      assertion: An antigravity persona on route subscription with a gemini- model and a listed effort loads; a gateway or missing route, a non-Gemini model, a fallback and an unlisted effort are each refused with the named text; adapter_for returns AntigravityAdapter with executable agy; the argv is exactly the US1-S6 list with --effort after the model only when declared and the prompt absent; the environment carries no Claude, gateway or Codex variable while a Claude Code subscription attempt still gets CLAUDE_CODE_OAUTH_TOKEN; the seeded home holds the git identity and no credential file; a keyring stage with no path does not raise.
      decision: spec.md FR-001 to FR-004; docs/decisions.md D-089
    - path: tests/test_adapter.py
      status: existing
      disposition: preserve
      assertion: Every registered adapter resolves by its own name and exposes only run_attempt; Claude Code's environment is exactly its allowlist.
      decision: spec.md FR-002, FR-018
    - path: tests/test_154_us2_unknown_agent.py
      status: existing
      disposition: preserve
      assertion: An unknown agent is refused with the known-agent list read from _ADAPTERS.
      decision: spec.md FR-001
    - path: tests/test_155_us1_codex_gateway.py
      status: existing
      disposition: preserve
      assertion: Codex gateway routing, its environment and its home are unchanged.
      decision: spec.md FR-018
    - path: tests/test_155_us3_codex_subscription.py
      status: existing
      disposition: preserve
      assertion: Codex subscription discovery and seeding are unchanged.
      decision: spec.md FR-018
    - path: tests/test_us1_long_lived_token.py
      status: existing
      disposition: preserve
      assertion: The pass-through list keeps its three members and Claude subscription attempts carry the token.
      decision: spec.md FR-003
    - path: tests/test_builder_reasoning_effort.py
      status: existing
      disposition: preserve
      assertion: Codex effort rules and gateway effort refusals are unchanged.
      decision: spec.md FR-001
    - path: tests/test_claude_builder_reasoning_effort.py
      status: existing
      disposition: preserve
      assertion: Claude Code effort acceptance and refusals are unchanged.
      decision: spec.md FR-001
    - path: tests/test_154_us1_cli_and_route.py
      status: existing
      disposition: preserve
      assertion: Shipped manifests load with their explicit and derived routes unchanged.
      decision: spec.md FR-018
    - path: tests/test_us2_shipped_registry.py
      status: existing
      disposition: preserve
      assertion: The packaged example registry is unchanged.
      decision: spec.md FR-018
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: The component's credential, exit-status and process sweeps hold.
      decision: spec.md FR-018
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A Claude Code subscription attempt receives CLAUDE_CODE_OAUTH_TOKEN exactly as before.
    - Every Codex and Claude Code persona loads, and every refusal message they can produce is byte-for-byte unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py tests/test_adapter.py tests/test_154_us2_unknown_agent.py tests/test_155_us1_codex_gateway.py tests/test_155_us3_codex_subscription.py tests/test_us1_long_lived_token.py tests/test_builder_reasoning_effort.py tests/test_claude_builder_reasoning_effort.py tests/test_154_us1_cli_and_route.py tests/test_us2_shipped_registry.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; nothing selects the runner until a persona names it on the worker host, on Bryan''s word.'
    writes:
    - factory/config.py
    - factory/workgraph/adapter.py
    - docs/antigravity-builder.md
    - tests/test_275_us1_a_persona_can_name_the_antigravity_runner.py
    - specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py
      status: new
      disposition: add
      assertion: Through the real adapter and shared policy with tests/stub_agy.py, the child receives one stream-json user line and end of input, including a prompt over 131072 bytes; stdout and stderr land in antigravity-events.jsonl and antigravity-stderr.log with no codex-named file, and the result's response lands in stdout.log; a turn is seen only for agent_response or tool steps; exit 0 with a SUCCESS result is COMPLETED while exit 0 with another status or no result is not; "Authentication required" on stderr with an ERROR result is AUTH_FAILURE; the usage document maps the result's usage, carries the conversation id, and is unknown without a result; a packet excludes antigravity raw files.
      decision: spec.md FR-005 to FR-009
    - path: tests/test_adapter.py
      status: existing
      disposition: preserve
      assertion: Claude Code launch, archive, classification and reaping are unchanged.
      decision: spec.md FR-018
    - path: tests/test_160_us2_codex_attempt_evidence.py
      status: existing
      disposition: preserve
      assertion: Codex raw files keep their names, bounds, rotation and status file.
      decision: spec.md FR-006, FR-018
    - path: tests/test_160_us3_typed_classification.py
      status: existing
      disposition: preserve
      assertion: Codex typed classification is unchanged.
      decision: spec.md FR-008
    - path: tests/test_155_us2_codex_refusal.py
      status: existing
      disposition: preserve
      assertion: The Codex refusal marker still classifies as AUTH_FAILURE.
      decision: spec.md FR-008
    - path: tests/test_codex_usage_evidence.py
      status: existing
      disposition: preserve
      assertion: Codex usage evidence is read as before.
      decision: spec.md FR-009
    - path: tests/test_usage_accounting_repair.py
      status: existing
      disposition: preserve
      assertion: Claude and Codex usage documents are built as before.
      decision: spec.md FR-009
    - path: tests/test_operator_question.py
      status: existing
      disposition: preserve
      assertion: Operator questions are still read from stdout.log.
      decision: spec.md FR-006
    - path: tests/test_attestation_archive.py
      status: existing
      disposition: preserve
      assertion: Packet export and the raw-transcript exclusions for Codex are unchanged.
      decision: spec.md FR-018
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: Exit status is still read in one place and Termination keeps its members.
      decision: spec.md FR-008
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: factory/usage imports nothing that could stop an attempt and spells no enforcement word.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A Codex attempt's archive holds the same file names and contents as before.
    - A Claude Code attempt's archive and classification are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_160_us3_typed_classification.py tests/test_155_us2_codex_refusal.py tests/test_codex_usage_evidence.py tests/test_usage_accounting_repair.py tests/test_operator_question.py tests/test_attestation_archive.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; nothing selects the runner until a persona names it on the worker host, on Bryan''s word.'
    writes:
    - factory/workgraph/adapter.py
    - factory/activities/agent_activities.py
    - factory/usage/runner.py
    - factory/attestation/archive.py
    - tests/stub_agy.py
    - tests/test_275_us2_an_antigravity_attempt_leaves_its_evidence.py
    - specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
      status: new
      disposition: add
      assertion: proxy_argv is exactly the US3-S1 list; host_bus_address prefers a unix:path DBUS_SESSION_BUS_ADDRESS and falls back to /run/user/<uid>/bus; keyring_bus with a stand-in proxy script in tmp_path starts it in the folder with the bare socket name, yields the socket once it exists, and stops it and removes the socket on exit and on an exception; a missing executable or a socket that never appears raises SessionBusError naming xdg-dbus-proxy; the bwrap argv binds the socket read-only at /run/user/<uid>/bus only when session_bus is set; an antigravity attempt on bwrap opens the proxy and one on the host backend does not; Claude Code and Codex bwrap argv are unchanged.
      decision: spec.md FR-010, FR-011
    - path: tests/test_sandbox_mount_set.py
      status: existing
      disposition: preserve
      assertion: The bwrap mount set for existing runners is unchanged.
      decision: spec.md FR-011
    - path: tests/test_164_us2_sandbox_launch.py
      status: existing
      disposition: preserve
      assertion: The sandbox launch and its home binds are unchanged.
      decision: spec.md FR-011
    - path: tests/test_190_us2_confinement.py
      status: existing
      disposition: preserve
      assertion: The declared confinement profile still compares every fact.
      decision: spec.md FR-011
    - path: tests/test_adapter.py
      status: existing
      disposition: preserve
      assertion: Backend resolution and the Claude Code launch are unchanged.
      decision: spec.md FR-018
    - path: tests/test_160_us2_codex_attempt_evidence.py
      status: existing
      disposition: preserve
      assertion: Codex invocations still open their two raw sinks.
      decision: spec.md FR-018
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: No new module in the workgraph package reads an exit status.
      decision: spec.md FR-010
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: The component imports only its approved roster.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - Every Claude Code and Codex bwrap argv is byte-for-byte what it was.
    - A host-backend launch starts no extra process.
    checks:
      development:
      - uv run pytest -q tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_sandbox_mount_set.py tests/test_164_us2_sandbox_launch.py tests/test_190_us2_confinement.py tests/test_adapter.py tests/test_160_us2_codex_attempt_evidence.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the first sandboxed agy launch is the qualification run after deploy, on Bryan''s word.'
    writes:
    - factory/workgraph/session_bus.py
    - factory/workgraph/adapter.py
    - tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
    - specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US4:
    tests:
    - path: tests/test_275_us4_one_antigravity_attempt_at_a_time.py
      status: new
      disposition: add
      assertion: Under a temporary state home, admit writes a lease, a second admit is busy and writes nothing, an expired lease is replaced and journaled, release removes only a matching lease, and a used-up Gemini bucket returns its id and reset time with no lease; an epic run with the activities stubbed by name admits before charging an antigravity attempt, waits without charging on busy and on a used-up limit, ends either wait on a kill, releases after the attempt, never calls them or consults antigravity-lease-v1 for Codex and Claude nodes, and lets a Codex node run while an antigravity node waits.
      decision: spec.md FR-012 to FR-015; docs/decisions.md D-089
    - path: tests/test_interpreter.py
      status: existing
      disposition: preserve
      assertion: Every existing epic run behaves as before.
      decision: spec.md FR-015
    - path: tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py
      status: existing
      disposition: preserve
      assertion: Codex owner leasing and its absence for non-Codex personas are unchanged.
      decision: spec.md FR-018
    - path: tests/test_252_us5_owner_busy_backoff.py
      status: existing
      disposition: preserve
      assertion: The Codex busy backoff is unchanged.
      decision: spec.md FR-018
    - path: tests/test_159_us2_codex_owner.py
      status: existing
      disposition: preserve
      assertion: The Codex owner lease is unchanged.
      decision: spec.md FR-018
    - path: tests/test_180_us2_owner_bracket.py
      status: existing
      disposition: preserve
      assertion: The owner bracket releases and retains as before.
      decision: spec.md FR-014
    - path: tests/test_worker.py
      status: existing
      disposition: preserve
      assertion: Every activity the workflow invokes is registered.
      decision: spec.md FR-014
    - path: tests/test_temporal_payload_shape.py
      status: existing
      disposition: preserve
      assertion: Every boundary field has a default.
      decision: spec.md FR-014
    - path: tests/test_workgraph_sweep.py
      status: existing
      disposition: preserve
      assertion: No new module in the workgraph package reads an exit status.
      decision: spec.md FR-018
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - An epic with no antigravity persona records the same history as before.
    - Codex owner admission, backoff and release are unchanged.
    checks:
      development:
      - uv run pytest -q tests/test_275_us4_one_antigravity_attempt_at_a_time.py tests/test_interpreter.py tests/test_252_us2_ordinary_dispatch_takes_worker_owner.py tests/test_252_us5_owner_busy_backoff.py tests/test_159_us2_codex_owner.py tests/test_180_us2_owner_bracket.py tests/test_worker.py tests/test_temporal_payload_shape.py tests/test_workgraph_sweep.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; the worker runs the lease once it runs the landing commit, on Bryan''s word.'
    writes:
    - factory/workgraph/antigravity_lease.py
    - factory/workgraph/workflow.py
    - factory/worker.py
    - tests/test_275_us4_one_antigravity_attempt_at_a_time.py
    - specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us4-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US5:
    tests:
    - path: tests/test_275_us5_readiness_knows_antigravity.py
      status: new
      disposition: add
      assertion: parse_antigravity_limits keeps the Gemini buckets of a recorded SUCCESS envelope and refuses a non-SUCCESS envelope or non-JSON text with the login advice; read_antigravity_limits through a stand-in executable refuses a non-zero exit, a timeout and a missing executable; read_agy_version parses agy's version line; frozen requirements name agy and xdg-dbus-proxy for an antigravity graph and are unchanged for others; the builder check fails on a version below 1.5.25 or a refused read and runs nothing for a graph without the runner.
      decision: spec.md FR-016, FR-017
    - path: tests/test_claude_subscription_builder_readiness.py
      status: existing
      disposition: preserve
      assertion: Claude Code and Codex builder readiness is unchanged.
      decision: spec.md FR-018
    - path: tests/test_a_rung_on_another_runner_passes_builder_readiness.py
      status: existing
      disposition: preserve
      assertion: A rung on another runner still passes readiness.
      decision: spec.md FR-018
    - path: tests/test_195_us4_builder_boundary.py
      status: existing
      disposition: preserve
      assertion: Frozen builder requirements are unchanged for existing runners.
      decision: spec.md FR-018
    - path: tests/test_195_us8_executable_identity.py
      status: existing
      disposition: preserve
      assertion: Executable identities are observed as before.
      decision: spec.md FR-017
    - path: tests/test_201_us3_readiness_checks.py
      status: existing
      disposition: preserve
      assertion: The runner role table is unchanged.
      decision: spec.md FR-018
    - path: tests/test_final_sweep.py
      status: existing
      disposition: preserve
      assertion: No enforcement word is spelled under factory/.
      decision: docs/decisions.md D-021
    preserved_behavior:
    - A graph with no antigravity runner freezes and checks exactly the requirements it did before.
    checks:
      development:
      - uv run pytest -q tests/test_275_us5_readiness_knows_antigravity.py tests/test_claude_subscription_builder_readiness.py tests/test_a_rung_on_another_runner_passes_builder_readiness.py tests/test_195_us4_builder_boundary.py tests/test_195_us8_executable_identity.py tests/test_201_us3_readiness_checks.py tests/test_final_sweep.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator; readiness reads agy on the worker host once the worker runs the landing commit, on Bryan''s word.'
    writes:
    - factory/supervision/antigravity.py
    - factory/supervision/worker_readiness.py
    - tests/test_275_us5_readiness_knows_antigravity.py
    - specs/275-an-antigravity-builder-runs-one-story-at-a-time/artifacts/us5-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
