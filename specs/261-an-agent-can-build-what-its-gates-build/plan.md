# Plan: An agent can build what its gates build

## Reviewed source

Reviewed at `492050b7` on `ergane-buildout`. The line numbers are hints. Resolve
every anchor by its symbol at your assignment base.

**Where the caches are read and composed today**

- `factory/verify/factory_yaml.py:955` — `_read_caches` (parses `caches:` and refuses a path outside `Path.home()`; unchanged)
- `factory/verify/models.py:257` — `CacheDeclaration` (`path`, `env`; frozen; unchanged)
- `factory/verify/models.py:399` — `FactoryConfig` (its `caches` field, defaulting to `()`)
- `factory/verify/factory_yaml.py:1475` — `load_loop_config` (the dispatch-time pin, and its docstring's argument for pinning)
- `factory/verify/factory_yaml.py:1516` — `load_packet_policy` (the precedent for a second pinned value read beside the loop config)
- `factory/verify/gates.py:663` — `BwrapGateExecutor.__init__` (takes `caches`)
- `factory/verify/gates.py:1014` — `BwrapGateExecutor._cache_binds` (the uv bind first, then each declared cache that exists, writable, paired with its variable)
- `factory/verify/gates.py:1522` — `_resolve_gate_executor` (the gate side: `BwrapGateExecutor(caches=boundary.caches)`)

**The dispatch pin (US1)**

- `factory/activities/roadmap_activities.py:885` — `ReadLoopConfigResult`
- `factory/activities/roadmap_activities.py:910` — `read_loop_config`
- `factory/roadmap/workflow.py:1467` — the child `EpicInput` (`packet_policy=loop_config.packet_policy`)
- `factory/cli/nouns/build.py:953`: the `ergane build` read of `load_loop_config` and `load_packet_policy`
- `factory/cli/nouns/build.py:1014` — `_start_epic` (its `EpicInput` is built further down, after the complete-input grant)
- `factory/workgraph/workflow.py:665` — `EpicInput` (add the field beside `packet_policy`)
- `factory/workgraph/models.py:501` — `AttemptContext` (its docstring: the field set is closed, and a new field is a new thing the workflow is trusted to assemble)
- `factory/workgraph/workflow.py:2729` — the `AttemptContext` that `_run_node` builds
- `factory/workgraph/workflow.py:5776` — the `AttemptContext` that `_recovery_attempt` builds

**The agent boundary (US2)**

- `factory/workgraph/adapter.py:329` — `AgentInvocation` (carries `standards_path` to every backend; the precedent for carrying `caches`)
- `factory/workgraph/adapter.py:1649` — `SharedAttemptPolicy._invocation` (both `AgentInvocation` constructions)
- `factory/workgraph/adapter.py:675` — `BwrapBackend._build_argv` (`gate_boundary = BwrapGateExecutor()`, the "No declared caches are passed" comment, `_cache_binds()`, and the `--setenv` loop that follows)

**The system tree (US3)**

- `factory/verify/toolchain.py:248` — `system_tree_argv` (`/usr` read-only plus the mirrored symlinks)
- `factory/verify/gates.py:995` — `BwrapGateExecutor._resolver_binds` (the only `/etc` paths today, and the rule "never `/etc` wholesale")
- Callers of `system_tree_argv`: `factory/workgraph/adapter.py:615`, `factory/verify/gates.py:778`, `factory/supervision/demo_driver.py:228` and `factory/controlplane/verify.py:287` (`_bwrap_probe_argv`). All four get the new entry, which is intended: the probe mirrors the production shape.

**Tests to copy, not edit**

- `tests/test_023_us2_dispatch_pin.py:636` — the `_read_loop_config_runner` seam and the real `read_loop_config` activity
- `tests/test_092_manifest_threshold.py:210` — `test_the_declared_threshold_reaches_the_output_check` (a declared manifest value read by `load_loop_config`, threaded through `run_epic`, read off a `ScriptedWorld` recording)
- `tests/test_interpreter.py:890` — `ScriptedWorld` (its `attempts` list records every `AttemptContext`)
- `tests/test_interpreter.py:2045` — `run_epic` (keyword overrides become `EpicInput` fields)
- `tests/test_builder_reasoning_effort.py:120` — `test_legacy_payload_has_no_invented_effort` (a pre-field payload decoded through `DataConverter.default`)
- `tests/test_us2_seam.py:85` — `FakeAgentBackend`
- `tests/test_us2_seam.py:101` — `test_fake_backend_receives_parity_invocation`
- `tests/test_101_declared_caches.py:61` — the `host` fixture, `_manifest`, `_caches_block`, `_entry`, `_bound`, `_setenv`, `_plant`
- `tests/test_sandbox_mount_set.py:191` — `_fake_root`
- `tests/test_sandbox_mount_set.py:232` — `_agent_argv`
- `tests/test_sandbox_mount_set.py:247` — `_gate_argv`
- `tests/test_164_us2_sandbox_launch.py:207` — a real `BwrapBackend.launch` under a `BWRAP_PRESENT` skip guard with a named reason
- `BWRAP_PRESENT` (`tests/test_us5_gates.py:46`): the skip guard
- `tests/test_us5_gates.py:327` — `_build_nested_worktree_repo`

## US1 design

1. Add `load_boundary_caches(repo_root) -> tuple[CacheDeclaration, ...]` beside
   `load_packet_policy`, through the same `load_factory_config_with_name` read. Leave
   `load_loop_config`'s three-tuple alone, because a dozen callers unpack it.
2. Add `caches: tuple[CacheDeclaration, ...] = ()` to:
   - `ReadLoopConfigResult`, filled by `read_loop_config` from `load_boundary_caches`
     in the same `try`, so a broken manifest still refuses as `FactoryConfigError`;
   - `EpicInput`, beside `packet_policy`;
   - `AttemptContext`, after the last existing field.
3. Thread the value through:
   - the roadmap: `caches=loop_config.caches` on the child `EpicInput`;
   - `ergane build`: read beside `load_packet_policy`, add a `caches` parameter to
     `_start_epic`, and pass it to its `EpicInput`;
   - the workflow: `caches=request.caches` in both `AttemptContext` constructions.
4. No `workflow.patched` marker. An optional field with a default on an activity input
   follows the `reasoning_effort` and `builder_requirements` precedent: an epic
   started before the deploy decodes `()` and runs as today.

Prove it in a new `tests/test_261_us1_caches_pinned_at_dispatch.py`:

- **Scenario 1.** A target repo whose manifest declares two caches under a monkeypatched
  `HOME`, one with `env` and one without. Run the real `read_loop_config` activity
  through `ActivityEnvironment` (copy `test_023_us2_dispatch_pin.py`). Assert
  `result.caches == load_factory_config(...).caches`.
- **Scenario 2.**
  - Roadmap path: script `_read_loop_config_runner` to return the two declarations,
    and read the `EpicInput` the roadmap starts.
  - Build path: drive `ergane build`'s `_start_epic` with a fake client that records
    `start_workflow`'s input.
- **Scenarios 3 and 4.** `run_epic(env, script, graph=..., caches=declared)`:
  - Read `script.attempts` for the implementer attempts.
  - The first attempt is scripted to fail. Its side effect rewrites the target
    repo's `ergane.yaml` to declare a third cache, and the next attempt's context must
    still carry two.
  - For the recovery rung, copy the landing-rejection script the existing recovery
    tests in `tests/test_interpreter.py` use.
- **Scenario 5.** `asdict` an `EpicInput` and an `AttemptContext`, pop `caches`, and
  decode each through `DataConverter.default`. Assert `()`. Then encode and decode a
  context that carries two declarations, and assert they are equal.
- **Scenario 6.** A manifest with no `caches:` gives `()` on both dispatch paths.

**Writes**:
- `factory/verify/factory_yaml.py`
- `factory/activities/roadmap_activities.py`
- `factory/roadmap/workflow.py`
- `factory/cli/nouns/build.py`
- `factory/workgraph/workflow.py`
- `factory/workgraph/models.py`
- `tests/test_261_us1_caches_pinned_at_dispatch.py`
- `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us1-evidence.md`

**Development**: `uv run pytest -q tests/test_261_us1_caches_pinned_at_dispatch.py tests/test_023_us2_dispatch_pin.py tests/test_092_manifest_threshold.py tests/test_101_declared_caches.py tests/test_builder_reasoning_effort.py`

## US2 design

1. Add `caches: tuple[CacheDeclaration, ...] = ()` to `AgentInvocation`, after
   `scratch`.
2. Set `caches=context.caches` in both constructions in `_invocation`.
3. In `BwrapBackend._build_argv`, construct `BwrapGateExecutor(caches=invocation.caches)`.
   Nothing else in the method changes. `_interpreter_binds` and `_resolver_binds`
   ignore caches, and `_cache_binds` already emits the uv bind first, skips an absent
   declared directory with a warning, and returns each variable for the `--setenv`
   loop that exists.
4. Replace the "No declared caches are passed" comment. Say the caches are the
   epic's dispatch pin, carried on the invocation and composed by the gate
   boundary's own helper so that the two mount sets cannot drift.

`_resolve_backend` does not change. The adapter must not gain a `caches:` read:
`_standards_path` reads the manifest at attempt time, and copying it would make the
boundary a worktree's to widen.

Prove it in a new `tests/test_261_us2_agent_boundary_carries_caches.py`:

- **Scenarios 1–4.** Use the `host` fixture from `tests/test_101_declared_caches.py`,
  imported rather than copied, and build `AgentInvocation`s like `_agent_argv`.
  - Scenario 2 reduces both argvs with `_bound(argv, "--bind")` filtered to cache
    paths, plus `_setenv` filtered to cache variables.
  - Scenario 3 compares whole argvs. The scratch lease and the inspection `/tmp`
    must be equal across the two builds, so build both from one invocation via
    `dataclasses.replace`.
- **Scenario 5.** Copy `test_fake_backend_receives_parity_invocation`.
  - The context carries two caches. The target repo and the worktree each commit an
    `ergane.yaml` declaring a third.
  - Assert `fake.invocations[0].caches` is the two.
- **Scenario 6.** Copy the execution half of `test_164_us2_sandbox_launch.py` under
  its skip guard. The planted runner is a shell script that runs the probe line. The
  pinned cache is a directory under the planted home, with `env: PROBE_CACHE`.
  - Assert the log reads `built`.
  - Assert the file exists on the host.

**Writes**:
- `factory/workgraph/adapter.py`
- `tests/test_261_us2_agent_boundary_carries_caches.py`
- `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us2-evidence.md`

**Development**: `uv run pytest -q tests/test_261_us2_agent_boundary_carries_caches.py tests/test_101_declared_caches.py tests/test_sandbox_mount_set.py tests/test_us2_seam.py tests/test_164_us2_sandbox_launch.py tests/test_adapter.py`

## US3 design

In `system_tree_argv`, after the mirrored-path loop:

- if `host_root / "etc/alternatives"` is a directory (`is_dir()` follows a symlink,
  which is correct, because bwrap binds what the path resolves to), append
  `["--ro-bind", str(that), "/etc/alternatives"]`;
- otherwise append nothing and refuse nothing.

Name the destination in a module constant beside `MIRRORED_SYSTEM_PATHS`. Extend the
docstring by one paragraph:

- `/usr/bin/cc` on Debian and Ubuntu is a two-hop link through this directory;
- it is read-only link metadata, not configuration, so `_resolver_binds`' "never
  `/etc` wholesale" still holds.

Prove it in a new `tests/test_261_us3_alternatives_resolve.py`:

- **Scenarios 1–4.** Import `_fake_root`, `_agent_argv`, `_gate_argv` and the
  `planted` fixture from `tests/test_sandbox_mount_set.py`. Plant `etc/alternatives`
  as a directory, as a file, or not at all, after `_fake_root` builds the layout.
  - Scenario 2's expected token list is written out in the test for each layout.
  - Scenario 4 asserts that the only `/etc` destinations in each argv are
    `/etc/alternatives` plus whatever `_resolver_binds()` returns on this host.
- **Scenario 5.**
  - Precondition: skip, naming the missing precondition, unless both
    `BWRAP_PRESENT` and `Path("/etc/alternatives/cc").exists()` hold.
  - Expected value: `os.path.realpath("/usr/bin/cc")` on the host.
  - Gate half: `run_gates` through `BwrapGateExecutor()` on `_build_nested_worktree_repo`, with the gate command `readlink -e /usr/bin/cc`.
  - Agent half: reuse US2's real-launch helper only if US2 has landed at your base;
    otherwise launch `BwrapBackend` the way `test_164_us2_sandbox_launch.py` does.

**Writes**:
- `factory/verify/toolchain.py`
- `tests/test_261_us3_alternatives_resolve.py`
- `specs/261-an-agent-can-build-what-its-gates-build/artifacts/us3-evidence.md`

**Development**: `uv run pytest -q tests/test_261_us3_alternatives_resolve.py tests/test_sandbox_mount_set.py tests/test_toolchain_discovery.py tests/test_controlplane_verify_bwrap_us1.py tests/test_gate_runner_inside_system_tree.py tests/test_us5_gates.py`

**For every story**:
- Any path not listed under **Writes** requires refinement.
- Existing tests named under **Development** pass unedited.
- **Handoff**: unchanged `declared_gates`.
- **Independent**: unchanged `declared_pipeline`, the judge and the protected landing.

## Named traps

1. **This is a hole in a verification boundary.**
   - Caches reach the agent only from the dispatch pin. Don't read `ergane.yaml` from
     the worktree, the target repo or the environment in `factory/workgraph/adapter.py`.
   - Don't add a second validation path. The home bound is enforced once, by
     `_read_caches`, at dispatch.
2. **Byte-identical means byte-identical.** US2-S3 and US3-S2 compare whole token
   lists. Don't reorder existing binds or `--setenv`s, and don't emit an empty
   `--setenv`.
3. **US2 writes no file of US1's.** If `AttemptContext.caches` is missing at your
   base, US1 has not merged. Stop and say so rather than adding the field.
4. **US3 edits a function four callers share.** Don't move the entry into one
   boundary. The probe and the demo driver must keep mirroring production.
5. **Hosted CI may have no bwrap, and may have no `/etc/alternatives/cc`.** Each real
   scenario skips with a reason naming the missing precondition, never with a
   catch-all.
6. **Set `HOME` and the environment with `monkeypatch`.** `_read_caches` resolves
   against `Path.home()`, and a leaked `HOME` moves every later test's home bound.
7. **The judge sees only the diff and the criteria.** Paste each story's failing
   control, then its passing focused run, into its evidence file, including every
   real-bwrap scenario's PASS or named skip.
