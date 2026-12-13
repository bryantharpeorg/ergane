---
state: draft
depends_on_landed: []
fixes:
- hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox
---

# A node cannot plant git config or hooks that run outside its sandbox

## Scope and authority

Spec 289's fifth review found that a node can write git configuration that
runs outside its sandbox. Its review pass measured two cases: a `core.fsmonitor`
line in a target's `.git/config` runs on the next `git status`, and a hook in
`.git/hooks` runs on the next `git worktree add`. The worker, the operator
brief and Claude Code sessions all run git in those repositories, outside any
sandbox. The finding is
`hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox`
(critical).

On 2026-12-12 at 7:22 PM Bryan answered "6. A" to the question of what to do
about it: draft this spec, with the target's `.git/config` and hooks read-only
inside the sandbox and the worker's and the brief's git calls run with
fsmonitor and hooks off. It dispatches before 289, and plate-solver's move onto
rows also waits for it (289's plan, question 4, Bryan's answer "B"). At 9:33 PM
he said "Yes" to drafting it now.

This spec makes three changes:

1. **A node's sandboxes write only the git paths a commit needs.** The agent
   sandbox and the gate sandbox mount the target's git directory read-only,
   except its object store, its refs, its reflogs and the node's own worktree
   metadata. The worktree's `.git` file and the two files that link its
   metadata back to it are read-only too. Both sandboxes find that git
   directory through a link they check in both directions, never by trusting
   the worktree's `.git` file alone.
2. **The worker's git runs no planted fsmonitor or hook.** Every git command
   the worker runs in a target clone or a node worktree carries
   `core.fsmonitor=false` and `core.hooksPath=/dev/null` at command scope.
3. **The operator scripts' git runs no planted fsmonitor or hook.** The same
   two settings reach every git command the brief, the wake, `act.py` and the
   session hook run.

The first change is the fix. The second and third are defense in depth for
what was planted before it deploys, and for any way to write git configuration
that the first misses.

## What happens today

Read at `2a573a7d` on `ergane-buildout`, 2026-12-12.

- **The agent sandbox mounts the whole `.git` writable.** `BwrapBackend._build_argv`
  (`factory/workgraph/adapter.py:591`) reads the worktree's `.git` file through
  `BwrapBackend._resolve_target_git_dir` (`factory/workgraph/adapter.py:783`),
  takes the parent of the named git directory's parent as the target's git
  directory, and binds it read-write ("Git plumbing: whole parent .git
  writable", `factory/workgraph/adapter.py:667`).
- **So does the gate sandbox.** `BwrapGateExecutor._build_argv`
  (`factory/verify/gates.py:774`) does the same through the module function
  `_resolve_target_git_dir` (`factory/verify/gates.py:1138`). Gates run the
  repository's own commands, which the node wrote.
- **The bind source comes from a file the node can write.** Both resolvers
  trust the `gitdir:` line of the worktree's `.git` file. That file sits in
  the node's writable worktree, and `worktree.ensure`
  (`factory/workgraph/worktree.py:443`) returns an existing worktree as it
  is, so a retry runs in the same directory. A node that rewrites the line to
  `gitdir: <some directory>/x/y` makes the next attempt's sandbox bind
  `<some directory>` read-write and its parent read-only.
- **The worker's git reads the repository's configuration.** Its git helpers
  build a scrubbed environment (`scrubbed_env`, `factory/verify/gates.py:463`)
  plus `GIT_TERMINAL_PROMPT=0`, and set no git configuration. They run
  `git worktree add` in the target clone (`worktree.ensure`), `git status` in
  the node worktree (`_is_dirty`, `factory/workgraph/worktree.py:2170`, and
  diffcheck's `_git`, `factory/verify/diffcheck.py:624`) and a commit when
  they salvage an attempt.
- **So do the operator scripts.** `operator/session-brief.py`'s `run` runs
  `git status --porcelain` in the checkout at every session start and in every
  turn. `operator/wake.py`'s `run_read`, `operator/act.py`'s `run` and
  `operator/session-hook.py`'s `run` run git the same way, with the parent's
  environment and no git configuration.
- **Nothing is planted today.** A read-only check on 2026-12-12 at about 4:40
  PM found no risky configuration key and no hook other than git's samples in
  the Ergane target clone or in `~/code/plate-solver`.

## Assumptions

### Why the whole `.git` and not two files

Bryan's answer names `.git/config` and the hooks. Making only those two
read-only does not close the hole, because git reads configuration through
other files in the same directory. Measured with git 2.53.0 (plan, "Measured
facts"): a `commondir` file written into a repository's `.git` directory makes
git read that directory's configuration from wherever the file points, and a
`core.fsmonitor` set there ran on `git status`. So this spec makes the whole
directory read-only and lists the few paths a node must write. A node's own
work still succeeds inside the sandbox: commit, amend, a new branch, stash,
reset and status all ran under the new mounts. The plan names the one thing
that no longer works, deleting a branch, and why.

### Why the link is checked in both directions

A node can write its worktree's `.git` file between attempts, so neither
sandbox may take a mount source from that file alone. Git itself records the
link twice: the worktree's `.git` file names `<git directory>/worktrees/<name>`,
and that directory's `gitdir` file names the worktree's `.git` file back. A
node can rewrite the first, but only the worker's `git worktree add` wrote the
second, and after this spec no node can write either one. A sandbox mounts
from the link only when both halves agree and the git directory is a `.git`
directory holding a `worktrees` directory. Anything else refuses the attempt
before the sandbox starts, the same way a missing tool does today: uncharged,
and named for the operator.

### Why the settings travel in the environment

Git reads `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>`
as command-scope configuration, the same scope `-c` gives, and command scope
overrides every configuration file. Measured: with the two settings in the
environment, neither a planted `core.fsmonitor` nor a planted `post-checkout`
hook ran, and without them both did. The environment is used rather than `-c`
because every worker git helper already builds the environment it passes,
while many tests pin the exact argv the helpers build and none pins this
environment. Git has read these variables since 2.31.

### What stays out of reach of this spec

- **Other commands a configuration can name.** Filters, diff drivers, merge
  drivers, a signing program and others also run commands named in
  configuration. Once the repository's configuration is read-only to every
  node, a node cannot name one. The two settings stay as the brief asked:
  fsmonitor and hooks are the two that run on the commands the worker and the
  brief already run.
- **A repository a node makes inside its worktree.** A node can still create a
  nested repository with its own configuration. Measured: the worker's
  `git status` and `git diff` in the worktree ran neither a nested
  submodule's planted clean filter nor its planted fsmonitor.
- **Refs.** A node can still write any ref in the target clone, its own branch
  among them. That is how its commits land today, and narrowing it is not
  this spec.
- **Claude Code's own git.** An interactive session or a turn runs Claude
  Code, which runs git itself. Change 1 covers those calls: nothing a node runs
  can write the configuration they read.

## User Scenarios & Testing

### User Story 1 - A node's sandboxes write only the git paths a commit needs (Priority: P1)

As the Operator, I can run any node knowing that nothing it does inside its
agent sandbox or its gate sandbox can change the target's git configuration or
hooks, or point git at configuration somewhere else, while its own commits
still land on its branch.

**Independent Test**: Build a target clone with a linked node worktree, and run
the agent stub and a gate inside the real sandboxes. The stub commits; every
attempt to write the target's configuration, hooks, a `commondir` file, the
worktree's `.git` file or its link files fails. A worktree whose link does not
check out is refused before the sandbox starts.

**Acceptance Scenarios**:

1. **Given** a linked node worktree of a target clone, **When** the agent
   sandbox's argv is built, **Then** it binds the target's `.git` directory
   read-only and exactly its `objects`, `refs` and `logs` directories and the
   node's own `worktrees/<name>` directory writable, and binds that
   directory's `commondir` and `gitdir` files and the worktree's `.git` file
   read-only. **And** no bind makes the `.git` directory itself, its `config`
   or its `hooks` writable. **And** the gate sandbox's argv carries the same
   git binds.
2. **Given** that worktree and a host with a working bwrap, **When** the agent
   stub runs inside the agent sandbox, **Then** it can add and commit a file,
   amend the commit, create a branch and switch back, stash and pop, reset
   softly, and read status and the log, and its last commit is the node
   branch's tip in the target clone. **And** each of these fails and leaves
   no trace: appending to the target's `.git/config`, creating
   `.git/commondir`, creating `.git/hooks/post-checkout`, rewriting the
   worktree's `.git` file, and rewriting its `worktrees/<name>/commondir` or
   `worktrees/<name>/gitdir`.
3. **Given** the same worktree, **When** a gate command inside the gate
   sandbox tries the same five writes, **Then** each fails and leaves no
   trace.
4. **Given** a worktree whose `.git` file names a directory whose `gitdir`
   file does not name this worktree's `.git` back, or a directory that is not
   under a `.git/worktrees` directory, **When** an agent attempt starts,
   **Then** it fails with `AdapterError` naming the worktree before any
   process starts, and the attempt is not charged. **And** a gate in that
   worktree returns an outcome marked never started, naming the same reason.
5. **Given** a worktree whose `.git` is a directory, **When** either argv is
   built, **Then** its git binds are what they were before this story.
6. **Given** a target clone with no `.git/logs` directory, **When** either
   argv is built, **Then** the directory is created first and bound writable.

### User Story 2 - The worker's git runs no planted fsmonitor or hook (Priority: P1)

As the Operator, I can let the worker prepare, inspect and salvage node
worktrees in any target clone knowing that a `core.fsmonitor` or a hook
planted in that clone does not run.

**Independent Test**: Plant a `core.fsmonitor` command and a `post-checkout`
hook, each of which leaves a marker file, in a scratch target clone. Run the
worker's git helpers against it, from preparing a node worktree to salvaging
it. No marker appears. Plain git in the same clone leaves both markers.

**Acceptance Scenarios**:

1. **Given** the new module `factory/git_safety.py`, **When** `safe_git_env()`
   is called, **Then** it returns a new dictionary holding exactly
   `GIT_CONFIG_COUNT=2`, `GIT_CONFIG_KEY_0=core.fsmonitor`,
   `GIT_CONFIG_VALUE_0=false`, `GIT_CONFIG_KEY_1=core.hooksPath` and
   `GIT_CONFIG_VALUE_1=/dev/null`.
2. **Given** a scratch target clone with both plants live (plain
   `git status` and plain `git worktree add` leave the markers), **When**
   `worktree.ensure` prepares a node worktree in it, and `_is_dirty`, `_git`,
   `_git_bytes`, `_has_commit`, `_is_ancestor`, `_commits_behind`,
   `_branch_exists`, `_has_remote` and `_repo_identity` run against it, and
   `worktree.salvage` commits a change, **Then** no marker exists.
3. **Given** the same clone, **When** diffcheck's `_git`, worktree_snapshot's
   `_git`, the detector's `_git`, git_evidence's `_git` and refinement's
   `_resolve_revision` each run a git command in it, **Then** no marker
   exists.
4. **Given** the six modules this story changes, **When** their source is
   read, **Then** every function that starts a git process builds its
   environment with `safe_git_env()`, applied after every other entry.
5. **Given** a worker git helper called with `env_extra`, **When** it runs,
   **Then** the child's environment is still the scrubbed allowlist with
   `GIT_TERMINAL_PROMPT=0` and the extra entries, plus the five settings, and
   no extra entry can replace one of the five.

### User Story 3 - The operator scripts' git runs no planted fsmonitor or hook (Priority: P1)

As the Operator, I can open a session or let a turn run in any repository's
checkout knowing that a `core.fsmonitor` or a hook planted in it does not run
when the brief, the wake, `act.py` or the session hook runs git there.

**Independent Test**: Plant both in a scratch checkout. Run git through each
script's own runner in that checkout. No marker appears. Plain git leaves both.

**Acceptance Scenarios**:

1. **Given** `operator/session-brief.py`, `operator/wake.py`,
   `operator/act.py` and `operator/session-hook.py`, **When** each is read,
   **Then** each defines `SAFE_GIT_ENV` holding exactly the five settings of
   US2-S1, and each still imports only the standard library.
2. **Given** a scratch checkout with both plants live, **When**
   `git status --porcelain` and `git worktree add` run through the brief's
   `run`, the wake's `run_read`, `act.py`'s `run` and the session hook's
   `run`, **Then** each command succeeds and no marker exists.
3. **Given** any of those four runners, **When** it starts a command, **Then**
   the child's environment is the parent's environment with `SAFE_GIT_ENV`
   applied last. **And** `act.py`'s `extra_env` entries still reach the child,
   and none of them can replace one of the five.

## Functional Requirements

- **FR-001**: `factory/verify/gates.py` MUST provide one function that, given
  a node worktree, returns the git binds both sandboxes use, and MUST remove
  `_resolve_target_git_dir`. `BwrapBackend` MUST use that function in place of
  its own `_resolve_target_git_dir`, which MUST be removed.
- **FR-002**: For a worktree whose `.git` is a file, the function MUST accept
  the link only when the file is one `gitdir: <path>` line, `<path>` resolves
  to `<common>/worktrees/<name>` where `<common>` is a directory named `.git`,
  and `<path>/gitdir` names this worktree's `.git` file. Otherwise it MUST
  raise `GitLinkError`, a subclass of `ToolchainError`
  (`factory/verify/toolchain.py:165`), naming the worktree and the reason.
- **FR-003**: For an accepted link, the binds MUST be: `<common>` read-only;
  `<common>/objects`, `<common>/refs` and `<common>/logs` read-write;
  `<common>/worktrees/<name>` read-write; `<common>/worktrees/<name>/commondir`,
  `<common>/worktrees/<name>/gitdir` and the worktree's `.git` file read-only.
  The function MUST create `<common>/logs` when it is missing. Each sandbox
  MUST keep its own read-only bind of the target's working tree, under the
  rule it applies today.
- **FR-004**: For a worktree whose `.git` is a directory, and for one with no
  `.git`, the binds MUST be what they are today.
- **FR-005**: Each sandbox MUST let `ordered_binds` order the git binds, so
  that each deeper bind overlays the shallower one that contains it.
- **FR-006**: An agent attempt whose link is refused MUST fail with
  `AdapterError` before any process starts, and a gate whose link is refused
  MUST return an outcome marked never started. Both MUST come from the
  existing `ToolchainError` handling, unchanged.
- **FR-007**: A new module, `factory/git_safety.py`, MUST provide
  `safe_git_env()`, returning a new dictionary with exactly the five
  settings of US2-S1, and nothing else.
- **FR-008**: Every git process started by `factory/workgraph/worktree.py`,
  `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`,
  `factory/verify/worktree_snapshot.py`, `factory/verify/git_evidence.py` and
  `factory/spec/refinement.py` MUST receive `safe_git_env()`'s entries, applied
  after every other entry of its environment. Each environment MUST otherwise
  hold what it holds today; git_evidence's `_git`, which passes no environment
  today, MUST pass the parent's environment plus the five settings.
- **FR-009**: `operator/session-brief.py`, `operator/wake.py`,
  `operator/act.py` and `operator/session-hook.py` MUST each define
  `SAFE_GIT_ENV` with the five settings, and the brief's `run`, the wake's
  `run_read`, `act.py`'s `run` and the session hook's `run` MUST start every
  command with the parent's environment, then any entries the caller adds,
  then `SAFE_GIT_ENV`.
- **FR-010**: Each script under `operator/` that this spec changes MUST still
  import only the standard library, and no other operator script.
- **FR-011**: Every test that drives the real bwrap MUST skip by its existing
  guard when bwrap is unavailable, and every argv-level test MUST run without
  it.

## Out of scope

- **The command-line tools.** `ergane` commands an operator types, such as
  `worker deploy`, `init`, `install`, `uninstall`, `status`, `spec` and
  `build`, keep their git calls as they are. They run only when an operator
  runs them, and change 1 already stops a node from writing what they would
  read.
- **Turns' environment.** A turn's `systemd-run` argv is pinned by several
  tests and is unchanged; the Claude Code it runs is covered by change 1.
- **Refs, the object store's `info/alternates` and nested repositories**, as
  the Assumptions say.
- **Any live host change.** Deploying the worker, re-checking the targets and
  resolving the finding are release steps (plan, "Operator steps after
  landing").

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-011]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-007, FR-008]
  consumes: {}
US3:
  depends_on: []
  implements: [FR-009, FR-010]
  consumes: {}
```
