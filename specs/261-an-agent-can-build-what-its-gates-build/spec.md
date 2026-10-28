---
state: ready
depends_on_landed: []
# DRAFTED 2026-10-28 by the operator session, against ergane-buildout at 492050b7
# (worker ergane-worker@492050b7, v0.7.0). Every `file:line` cited in spec.md and
# plan.md was read at that commit with `sed -n 'Np'` and resolves to the symbol
# named. The symbols govern; the numbers are hints (constitution X).
#
# WHERE THIS CAME FROM. Onboarding `bryantharpeorg/plate-solver`, a Rust
# workspace, on 2026-10-28 (its PR #107). That repo is the first Rust target. Two
# defects surfaced, both reproduced on the factory host through the deployed
# tree's own `factory.verify.gates.run_gates`:
#
#   1. The agent boundary ignores a target's declared `caches:`. The gate
#      boundary honours them (101), so a Rust target's gates can run cargo while
#      its implementer cannot.
#   2. On Debian and Ubuntu, `/usr/bin/cc` and `/usr/bin/c++` are links through
#      `/etc/alternatives`, which neither boundary mounts. Inside both, they
#      dangle.
#
# NO LEDGER ROW. `ergane findings list` holds no row for either defect on
# 2026-10-28, so this spec declares no `fixes:`. File rows with the spec if the
# Operator wants recurrence tracked.
#
# APPROVED 2026-10-28 by the Operator (Bryan), relayed through the operator
# session, and flipped to ready. The three open questions in "Out of scope"
# were ruled the way the draft proposed; "Operator rulings" records them.
---

# An agent can build what its gates build

## Scope and authority

259 left the builder sandbox out of scope. That boundary carries credentials, so
widening it was "a separate decision for the Operator". The Operator made that
decision on 2026-10-28, while onboarding plate-solver: Rust support in the agent
sandbox is **required** before plate-solver's specs are flipped to `ready`. This spec
is that decision, carried out, and nothing wider.

The spec has three stories:

- **US1** pins a target's declared `caches:` at dispatch, beside the diff ceiling and
  the packet policy. It carries them on every attempt's context.
- **US2** mounts what US1 pinned into the agent boundary, by the same composition the
  gate boundary already uses.
- **US3** makes the system tree resolve a toolchain link that points through
  `/etc/alternatives`, in both boundaries.

**Operator rulings (2026-10-28).** The Operator approved this spec as drafted and
ruled the three questions it left open:

1. **The gate boundary's own read of `caches:` stays as it is.** It keeps resolving
   the node's committed manifest, within the operator's home. Pinning the gate boundary
   too is not part of this spec.
2. **`PATH` is not widened.** A repository that needs `$CARGO_HOME/bin` on `PATH`
   says so in its own gate commands and standards, as plate-solver does.
3. **The legacy `factory/workgraph/cli.py` door stays as it is.** Epics are started
   through `ergane build`, which pins the caches.

**Byte-identical where nothing is declared.** A manifest that declares no caches
gets an agent boundary byte-identical to today's. A host with no `/etc/alternatives`
gets a system tree byte-identical to today's.

## What happened

**Gate boundary, 2026-10-28.** The setup was:

- plate-solver's `ergane.yaml` declares three caches, `CARGO_HOME`, `RUSTUP_HOME` and
  `CARGO_TARGET_DIR`. They point at a dedicated factory Rust toolchain under
  `~/.cache/ergane/rust/` and a shared target directory under
  `~/.cache/ergane/cargo-target/plate-solver`.
- Its two gates were run through `run_gates` from
  `~/.local/state/ergane/supervision/deployments/492050b7/tree`.

What happened:

1. `cargo` was found through the declared `CARGO_HOME`. That is 101 working.
2. Both gates still failed, in 1.4 s and 0.5 s, with exit 101 and the line
   `error: linker `cc` not found` (`No such file or directory`) for every build script.
3. The cause: `/usr/bin/cc -> /etc/alternatives/cc -> /usr/bin/gcc`. The boundary binds
   `/usr` read-only and nothing under `/etc` except `/etc/resolv.conf` and `/etc/ssl`
   (`factory/verify/gates.py:995` — `_resolver_binds`).
4. With `CC=gcc CXX=g++ CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=gcc` exported in
   the gate commands, both gates passed: `lint` in 9 s and `test` in 26 s, over 31 test
   binaries.

That workaround now sits in a target repo's committed manifest. The factory should
not require it.

**Agent boundary, same day.** `factory/workgraph/adapter.py:680` —
`BwrapBackend._build_argv` says: "No declared caches are passed: this boundary is
built from an agent invocation, which carries no manifest". Three lines later it
composes `BwrapGateExecutor()._cache_binds()` with no caches, which is the uv cache
alone. So a Rust
implementer has no `CARGO_HOME`, no `RUSTUP_HOME`, and no `cargo` on any path it can
reach. It writes Rust without ever compiling it, and learns of every type error from
a failed gate one ladder rung later.

## User Scenarios & Testing

### User Story 1 - The dispatch pins the caches the agent boundary will carry (Priority: P1)

As the Operator, I declare `caches:` once in my target's manifest. Every attempt
in an epic dispatched against that target is then handed exactly that declaration,
read once at dispatch from the operator clone, as the diff ceiling and the packet
policy already are. Nothing a node writes in its worktree can change what later
attempts are handed.

**Why this priority**: US2 needs a governing value to mount. Reading the manifest
again inside the attempt would make that value ambient (constitution IX). Reading
the worktree's copy would hand a node a vote on its own boundary.

**Independent Test**: Drive both dispatch paths (`ergane build` and the roadmap's
`read_loop_config`) against a scripted target whose manifest declares caches. Read
what each `EpicInput` and each `AttemptContext` the workflow assembles carries. Use
the existing workflow test harness with a fake adapter that records its contexts.

**Acceptance Scenarios**:

1. **Given** a target manifest declaring two caches, one with an `env` and one
   without, **When** the roadmap's `read_loop_config` activity runs against it,
   **Then** its `ReadLoopConfigResult` carries both `CacheDeclaration`s, exactly as
   `load_factory_config` parses them. A committed test asserts this.
2. **Given** the same manifest, **When** `ergane build` assembles its `EpicInput` and
   the roadmap starts a child epic, **Then** both `EpicInput`s carry the same two
   declarations in declaration order. A committed test covers each path.
3. **Given** a running epic whose `EpicInput` carries those declarations, **When**
   the workflow assembles an implementer attempt and a recovery-rung attempt,
   **Then** each `AttemptContext` carries the same tuple. A committed workflow test
   reads the contexts a recording fake adapter received.
4. **Given** an epic dispatched with those two declarations, whose target
   repository's `ergane.yaml` is rewritten after dispatch to declare a third cache,
   **When** a node's next attempt is assembled, **Then** its `AttemptContext` still
   carries only the two pinned declarations. A committed test asserts this.
5. **Given** an `EpicInput` and an `AttemptContext` payload serialised before this
   story, with no `caches` field, **When** each is decoded by the workflow's data
   converter, **Then** it decodes with `caches == ()`. A committed test round-trips
   both payloads through the converter, and declarations survive the round trip
   unchanged.
6. **Given** a target manifest declaring no caches, **When** either dispatch path
   runs, **Then** every `EpicInput` and `AttemptContext` carries `()`. A committed
   test asserts this.

---

### User Story 2 - The agent boundary mounts the pinned caches as the gate boundary does (Priority: P1)

As an implementer on a Rust target, I find `CARGO_HOME`, `RUSTUP_HOME` and
`CARGO_TARGET_DIR` set inside my sandbox. They point at writable binds of the
operator's declared directories, exactly as they are in the gate that will judge
my work. So the commands my repository declares as gates run for me too.

**Why this priority**: The Operator ruled it required. Without it, every Rust story
is implemented blind.

**Independent Test**:
- Run an attempt through the adapter with a recording backend, and read the
  `AgentInvocation` it received.
- Build the agent boundary's real argv with `BwrapBackend._build_argv` against a
  `PlantedHost`, once with caches and once without. Compare the cache binds and
  `--setenv` pairs with those of a `BwrapGateExecutor` given the same declarations.
- Where `/usr/bin/bwrap` exists, launch a real agent-boundary process. Its command
  writes a file into a declared cache through the declared variable and reads it
  back.

**Acceptance Scenarios**:

1. **Given** an `AgentInvocation` whose `caches` declares two existing directories
   under the planted home, one naming `CARGO_HOME`, **When** `BwrapBackend` builds
   the agent boundary's argv, **Then** it holds a writable `--bind` for each
   directory at its own path and `--setenv CARGO_HOME <path>`. The uv bind and
   `UV_CACHE_DIR` stay as they were. A committed test asserts this.
2. **Given** the same declarations, **When** the agent boundary's and the gate
   boundary's argvs are each reduced to their cache binds and cache `--setenv` pairs,
   **Then** the two reductions are equal. A committed test asserts this.
3. **Given** an `AgentInvocation` with `caches == ()`, **When** the agent argv is
   built, **Then** it is equal, token for token, to the argv built from an
   `AgentInvocation` constructed with no `caches` argument at all. Every existing test in
   `tests/test_sandbox_mount_set.py` and `tests/test_101_declared_caches.py` passes
   unedited. A committed test asserts the equality.
4. **Given** a pinned declaration whose directory is absent on the host, **When** the
   agent argv is built, **Then** no bind and no `--setenv` is emitted for it, and the
   launch does not fail. This matches the gate boundary's rule. A committed test
   asserts this.
5. **Given** an `AttemptContext` carrying two pinned caches, and a target manifest
   and worktree manifest that each declare a third, **When** the adapter runs the
   attempt through a recording backend, **Then** the `AgentInvocation` it receives
   carries exactly the two pinned declarations, in order. A committed test asserts
   this.
6. **Given** a host where `/usr/bin/bwrap` exists and a pinned cache naming
   `PROBE_CACHE`, **When** a real agent-boundary process runs
   `sh -c 'echo built > "$PROBE_CACHE/probe" && cat "$PROBE_CACHE/probe"'`, **Then**
   it prints `built`, and the file exists on the host afterwards. Without bwrap the
   test is skipped and names the reason. A committed test asserts this.

---

### User Story 3 - A toolchain link through /etc/alternatives resolves in both boundaries (Priority: P1)

As a gate or an agent on a Debian or Ubuntu host, `cc` and `c++` resolve inside my
sandbox as they do on the host. So a Rust build script, the `cc` crate, or any
build that calls the system compiler by its generic name links without a
repository-side workaround.

**Why this priority**: Without it, US2 hands an implementer a cargo that cannot link
a build script. Every Rust target then has to carry plate-solver's workaround in its
manifest.

**Independent Test**:
- Build both boundaries' argvs against a `_fake_root` layout in which
  `usr/bin/cc -> /etc/alternatives/cc` and `etc/alternatives/cc -> /usr/bin/gcc`, and
  against one with no `etc/alternatives`. Compare the system-tree entries.
- Where `/usr/bin/bwrap` and the host's `/etc/alternatives/cc` exist, run
  `readlink -e /usr/bin/cc` inside a real gate boundary and a real agent boundary.

**Acceptance Scenarios**:

1. **Given** a supplied root whose `etc/alternatives` is a directory, **When**
   `system_tree_argv(root)` is called, **Then** it returns today's tokens followed by
   exactly one `--ro-bind <root>/etc/alternatives /etc/alternatives`. A committed test
   asserts this.
2. **Given** a supplied root with no `etc/alternatives`, **When**
   `system_tree_argv(root)` is called, **Then** the result is exactly the `/usr` bind
   followed by that layout's mirrored symlinks, token for token, for each layout the
   existing tests in `tests/test_sandbox_mount_set.py` plant. Those tests pass
   unedited. A committed test asserts the equality.
3. **Given** a supplied root whose `etc/alternatives` is a regular file, **When**
   `system_tree_argv(root)` is called, **Then** no entry is emitted for it and nothing
   is refused, because a non-directory is not a link farm to mount. A committed test
   asserts this.
4. **Given** the same supplied root with `etc/alternatives`, **When** the agent
   boundary's and the gate boundary's argvs are built against it, **Then** both carry
   the same single read-only `/etc/alternatives` entry, and neither binds anything
   else under `/etc` beyond the existing `_resolver_binds` paths. A committed test
   asserts this.
5. **Given** a host where `/usr/bin/bwrap` exists and `/etc/alternatives/cc`
   resolves on the host, **When** a real gate boundary and a real agent boundary each
   run `readlink -e /usr/bin/cc`, **Then** both print the same path the host
   resolves. Otherwise the test is skipped, naming which precondition is missing. A
   committed test asserts this.

---

## Functional Requirements

- **FR-001**: A target manifest's `caches:` MUST be read at dispatch from the
  operator clone, through the same parse and the same home-bounded validation that
  `load_factory_config` applies. It MUST ride `ReadLoopConfigResult` and `EpicInput`
  beside `packet_policy`, on both the `ergane build` path and the roadmap's
  child-epic path. A manifest that fails to parse MUST refuse dispatch exactly as it
  does today.
- **FR-002**: `AttemptContext` MUST gain one field, `caches`, a tuple of
  `CacheDeclaration` defaulting to `()`. Every attempt the workflow assembles,
  implementer and recovery rungs alike, MUST set it from the epic's pinned value, and
  from nothing else. Payloads that predate the field MUST decode with `()`.
- **FR-003**: The agent adapter MUST hand the attempt's pinned `caches` to the launch
  backend on `AgentInvocation`, a new field defaulting to `()`, as it already hands
  the standards path. `BwrapBackend` MUST compose its cache binds and their `--setenv` pairs through
  the same `BwrapGateExecutor._cache_binds` composition the gate boundary uses:
  writable, at the declared path, conditional on the directory existing, and with the
  uv bind first and unchanged. The adapter MUST NOT read `caches:` from the worktree,
  from the target repository at attempt time, or from the process environment.
- **FR-004**: With no caches on the invocation, the agent boundary's argv MUST be
  byte-identical to the argv the unchanged backend builds today. The adapter's
  "No declared caches are passed" comment MUST be replaced by one that states where
  the caches now come from.
- **FR-005**: `system_tree_argv` MUST append exactly one read-only bind of
  `<root>/etc/alternatives` at `/etc/alternatives` when that path is a directory on
  the supplied root. It MUST emit nothing when the path is absent or not a directory.
  Both boundaries MUST receive the entry through their existing call. Nothing else
  under `/etc` is added.

## Out of scope

- **The gate boundary's own read of `caches:`.** `run_gates` resolves its manifest
  from the worktree when no path is given (`factory/verify/gates.py:1423` —
  `run_gates`), and the workflow passes none (`factory/workgraph/workflow.py:978` —
  `_gate_input`). So a
  node's committed `ergane.yaml` decides the gate's cache binds, within the
  operator's home. This spec does not move that read. The Operator ruled on
  2026-10-28 that it stays this way (Operator ruling 1).
- **`PATH`.** No story adds a declared cache's `bin/` to either boundary's `PATH`.
  The container `PATH` stays derived from discovered tools (`container_path`). A
  repository that needs `$CARGO_HOME/bin` on `PATH` says so in its own gate commands,
  as plate-solver does. A declarable `PATH` entry would be a schema change of its
  own.
- **Provisioning a toolchain.** Installing, updating or choosing a Rust toolchain on
  any host is an Operator action. This spec only carries what the Operator declared.
- **Removing plate-solver's workaround.** The `CC`/`CXX`/linker exports in
  plate-solver's manifest are that repository's to drop after US3 reaches the floor.
- **The legacy `factory/workgraph/cli.py` door.** Its `_start_epic`
  (`factory/workgraph/cli.py:704`) pins no manifest value today, not even the diff
  ceiling, so an epic started through it carries `caches == ()`, as it carries the
  default ceiling. Bringing that door level with `ergane build` is its own story.
- **Redeploying the worker.** None of this reaches the floor until a worker deploy at
  the landed commit.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-003, FR-004]
US3:
  depends_on: []
  implements: [FR-005]
```

Each edge has a reason:
- **US2 merges after US1.** It reads `AttemptContext.caches`, which US1 creates; a
  pass-edge would leave US2's worktree without the field.
- **US3 is independent.** It touches `factory/verify/toolchain.py` and its own test
  file, and no file that US1 or US2 writes. It may run beside either.
