---
state: draft
depends_on_landed: []
fixes:
- hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox
- hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file
- hardening/a-node-can-rewrite-its-targets-origin-and-change-whose-epic-the-operator-thinks-it-is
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
he said "Yes" to drafting it now. At 10:11 PM he said "Yes" to filing a second
defect the drafting measured and adding it to this spec's `fixes:`:
`hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file`
(critical).

This spec makes three changes:

1. **A node's sandboxes write only the git paths a commit needs.** The agent
   sandbox and the gate sandbox mount the target's git directory read-only,
   except its object store, its refs, its reflogs and the node's own worktree
   metadata. The worktree's `.git` file and the two files that link its
   metadata back to it are read-only too. Both sandboxes check that link in
   both directions, and the agent sandbox also checks it against the epic's
   declared target clone. Any symbolic link a node leaves in the git paths it
   can write is removed after every sandbox run, before the worker's own git
   runs. Git's automatic maintenance is off for the node's own git, so its
   commits print no error.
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
  is, so the next attempt runs in the same directory. A node that rewrites the
  line to `gitdir: <some directory>/x/y` makes the next attempt's sandbox bind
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
reset, rebase, cherry-pick and status all ran under the new mounts. What no
longer works inside a sandbox is every operation that writes directly into the
read-only directory: deleting or renaming a branch, deleting a tag, writing
the repository's configuration, `git worktree add` and `git gc`. The plan
lists them (measured fact 4).

### Why the link is checked, and against what

A node could write its worktree's `.git` file before this spec deploys, so
neither sandbox may take a mount source from that file alone. Git records the
link twice: the worktree's `.git` file names `<git directory>/worktrees/<name>`,
and that directory's `gitdir` file names the worktree's `.git` file back.
`<name>/commondir` names the git directory again. A sandbox mounts from the
link only when all three agree.

The agent sandbox also requires the git directory to be the `.git` of the
epic's declared target clone. Constitution IX says which repository owns a
directory is read from its declaration, never from the files in front of you,
and the agent sandbox already has that declaration. The gate sandbox is not
given one, and it checks the link's three halves only. That is enough in
production: every gate runs after an agent attempt in the same worktree on the
same worker build, that attempt's sandbox compared the link with the
declaration, and from then on no node can change any half of the link, because
all three are read-only in both sandboxes.

A file inside the read-only git directory that a node hard-linked from a
writable path before this spec deploys stays writable through that other name.
So a sandbox also refuses a link whose configuration, hooks or link files have
more than one name.

Anything else refuses the attempt before the sandbox starts, the way a missing
tool does today, and names the worktree and the reason for the operator.

### Why symbolic links are removed after every sandbox run

A node can still create symbolic links in the paths that stay writable: its
own `worktrees/<name>`, the refs and the reflogs. Git writes several files
there by opening them in place, not by writing a new file and renaming it:
`COMMIT_EDITMSG`, `MERGE_MSG` and every reflog. When the worker's own git
commits or merges in that worktree afterwards, it writes through the link to
any file the worker can write. The review of this spec measured it overwriting
the target's own `.git/config`. Git never creates a symbolic link in those
paths itself, so every sandbox run ends by removing any it finds there, and
names each one in the worker log. Node code runs only inside a sandbox, so the
worker's git never meets one.

### Why the settings travel in the environment

Git reads `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>`
as command-scope configuration, the same scope `-c` gives, and command scope
overrides every configuration file. Measured: with the two settings in the
environment, neither a planted `core.fsmonitor` nor a planted `post-checkout`
hook ran, and without them both did. The environment is used rather than `-c`
because every worker git helper already builds the environment it passes,
while many tests pin the exact argv the helpers build and none pins this
environment. Git has read these variables since 2.31. A parent's own
`GIT_CONFIG_*` entries are replaced, deliberately: nothing on the worker host
sets any.

### What stays out of reach of this spec

- **A repository a node makes inside its worktree.** A node can create a
  nested repository, stage it as a submodule, and plant a clean filter in that
  repository's own configuration. When git checks whether the submodule is
  dirty, the worker's `git status` and `git diff` in the worktree can run that
  filter outside the sandbox. The review measured it doing so with this spec's
  two settings in place. No command-scope setting stops it, because a
  `.gitmodules` file the node writes overrides `diff.ignoreSubmodules`. This
  is a separate mechanism, configuration in a repository the node owns, and
  its fix is a design of its own (plan, question 1).
- **The candidate manifest parser.** For a target whose worktree carries
  `factory/verify/factory_yaml.py`, which today means Ergane's own,
  `run_gates` runs that worktree's own Python on the host, outside every
  sandbox. That Python can write anything the worker can. Until the open
  critical finding
  `hardening/candidate-manifest-parser-executes-worktree-python-on-the-host`
  is fixed, this spec's guarantees hold for targets without that parser,
  plate-solver among them, and not for Ergane's own target.
- **Other commands a configuration can name.** Filters, diff drivers, merge
  drivers, a signing program, `core.sshCommand` and others also run commands
  named in configuration. Once the target's configuration is read-only to
  every node, a node cannot name one there. The two settings stay as the brief
  asked: fsmonitor and hooks are the two that run on the commands the worker
  and the brief already run.
- **Refs.** A node can still write any ref in the target clone, its own branch
  among them. That is how its commits land today, and narrowing it is not this
  spec.
- **Claude Code's own git.** An interactive session or a turn runs Claude
  Code, which runs git itself. Change 1 covers those calls: no node can write
  the target's configuration or hooks, or point git at configuration anywhere
  else.

## User Scenarios & Testing

### User Story 1 - A node's sandboxes write only the git paths a commit needs (Priority: P1)

As the Operator, I can run any node knowing that nothing it does inside its
agent sandbox or its gate sandbox can change the target's git configuration or
hooks, point git at configuration somewhere else, or leave a link the worker's
own git writes through, while its own commits still land on its branch.

**Independent Test**: Build a target clone with a linked node worktree, and run
the agent stub and a gate inside the real sandboxes. The stub commits quietly;
every attempt to write the target's configuration, hooks, a `commondir` file,
the worktree's `.git` file or its link files fails, and a symbolic link the
stub leaves in its own git paths is gone when the run ends. A worktree whose
link does not check out is refused before the sandbox starts.

**Acceptance Scenarios**:

1. **Given** a linked node worktree of a target clone that is the epic's
   declared target, **When** the agent sandbox's argv is built, **Then** it
   binds the target's `.git` directory read-only and exactly its `objects`,
   `refs` and `logs` directories and the node's own `worktrees/<name>`
   directory writable, and binds that directory's `commondir` and `gitdir`
   files and the worktree's `.git` file read-only. **And** no bind makes the
   `.git` directory itself, its `config` or its `hooks` writable. **And** the
   gate sandbox's argv carries the same git binds.
2. **Given** that worktree and a host with a working bwrap, **When** the agent
   stub runs inside the agent sandbox, **Then** it can add and commit a file,
   amend the commit, create a branch and switch back, stash and pop, reset
   softly, and read status and the log, its commits print no `error:` line,
   and its last commit is the node branch's tip in the target clone. **And**
   each of these fails and leaves no trace: appending to the target's
   `.git/config`, creating `.git/commondir`, creating
   `.git/hooks/post-checkout`, rewriting the worktree's `.git` file, and
   rewriting its `worktrees/<name>/commondir` or `worktrees/<name>/gitdir`.
3. **Given** the same worktree, **When** a gate command inside the gate
   sandbox tries the same five writes, **Then** each fails and leaves no
   trace.
4. **Given** a worktree whose link fails a check, **When** an agent attempt
   starts, **Then** it fails with `AdapterError` naming the worktree and the
   reason before any process starts, and a gate in that worktree returns an
   outcome marked never started, naming the same reason. The checks are: a
   `gitdir` file that does not name this worktree's `.git` back; a `.git` file
   naming a directory that is not under a `.git/worktrees` directory; a
   `commondir` that does not name the same `.git`; a target `config`, a hook,
   or a link file with more than one name; a symbolic link as the worktree's
   `.git`; and, for the agent only, a link into any `.git` but the declared
   target clone's, or no declared target at all.
5. **Given** a worktree whose `.git` is a directory and not a symbolic link,
   **When** either argv is built, **Then** its git binds are what they were
   before this story.
6. **Given** a target clone with no `.git/logs` directory, **When** either
   argv is built, **Then** the directory is created first and bound writable.
7. **Given** a symbolic link in the node's own `worktrees/<name>` directory,
   in the target's `refs` or in its `logs`, **When** an agent attempt or a
   gate in that worktree ends, however it ends, **Then** the link is gone, the
   file it pointed at is unchanged, the worker log names the removed path, and
   no regular file there was touched. **And** a link already present when a
   sandbox's argv is built is removed the same way first.

### User Story 2 - The worker's git runs no planted fsmonitor or hook (Priority: P1)

As the Operator, I can let the worker prepare, inspect and salvage node
worktrees in any target clone knowing that a `core.fsmonitor` or a hook
planted in that clone does not run.

**Independent Test**: Plant a `core.fsmonitor` command and hooks, each of
which leaves a marker file, in a scratch target clone. Run the worker's git
helpers against it, from preparing a node worktree to salvaging it. No marker
appears. Plain git in the same clone leaves the markers.

**Acceptance Scenarios**:

1. **Given** the new module `factory/git_safety.py`, **When** `safe_git_env()`
   is called, **Then** it returns a new dictionary holding exactly
   `GIT_CONFIG_COUNT=2`, `GIT_CONFIG_KEY_0=core.fsmonitor`,
   `GIT_CONFIG_VALUE_0=false`, `GIT_CONFIG_KEY_1=core.hooksPath` and
   `GIT_CONFIG_VALUE_1=/dev/null`.
2. **Given** a scratch target clone with the plants live (plain `git status`
   and plain `git worktree add` leave the markers), **When** `worktree.ensure`
   prepares a node worktree in it, and `_is_dirty`, `_git`, `_git_bytes`,
   `_has_commit`, `_is_ancestor`, `_commits_behind`, `_branch_exists`,
   `_has_remote` and `_repo_identity` run against it, and `worktree.salvage`
   commits a change, **Then** no marker exists.
3. **Given** the same clone, **When** diffcheck's `_git`, worktree_snapshot's
   `_git`, the detector's `_git` and git_evidence's `_git` each run a git
   command in it, **Then** no marker exists.
4. **Given** the five modules this story changes, **When** their source is
   read, **Then** every `subprocess` call that starts git passes an
   environment, and in every expression that builds one of those
   environments, `safe_git_env()` is the last entry merged.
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
  a node worktree and, optionally, its declared target clone, returns the
  target's git directory and the git binds both sandboxes use. It MUST remove
  `_resolve_target_git_dir`. `BwrapBackend` MUST use that function in place
  of its own `_resolve_target_git_dir`, which MUST be removed.
- **FR-002**: For a worktree whose `.git` is a file, the function MUST accept
  the link only when the file is one `gitdir: <path>` line; `<path>` resolves
  to `<common>/worktrees/<name>`, where `<common>` is a directory named
  `.git`; `<path>/gitdir` resolves to this worktree's `.git` file;
  `<path>/commondir` resolves, against `<path>`, to `<common>`; `<common>` is
  the declared target clone's `.git` when one is given; and `<common>/config`,
  every file in `<common>/hooks`, `<path>/commondir`, `<path>/gitdir` and the
  worktree's `.git` file each have exactly one name. Otherwise, and when any
  of those files cannot be read or decoded, it MUST raise `GitLinkError`, a
  subclass of `ToolchainError` (`factory/verify/toolchain.py:165`), naming the
  worktree and the reason. A worktree whose `.git` is a symbolic link MUST be
  refused the same way.
- **FR-003**: For an accepted link, the binds MUST be: `<common>` read-only;
  `<common>/objects`, `<common>/refs` and `<common>/logs` read-write;
  `<common>/worktrees/<name>` read-write; `<common>/worktrees/<name>/commondir`,
  `<common>/worktrees/<name>/gitdir` and the worktree's `.git` file read-only.
  The function MUST create `<common>/logs` when it is missing. Each sandbox
  MUST keep its own read-only bind of the target's working tree, under the
  rule it applies today.
- **FR-004**: For a worktree whose `.git` is a directory and not a symbolic
  link, and for one with no `.git`, the binds MUST be what they are today.
- **FR-005**: Each sandbox MUST let `ordered_binds` order the git binds, so
  that each deeper bind overlays the shallower one that contains it.
- **FR-006**: An agent attempt whose link is refused MUST fail with
  `AdapterError` before any process starts, and a gate whose link is refused
  MUST return an outcome marked never started. Both MUST come from the
  existing `ToolchainError` handling, unchanged.
- **FR-007**: `AgentInvocation` MUST carry the declared target clone, and the
  agent sandbox MUST refuse a linked worktree when it carries none.
- **FR-008**: After every agent attempt and every gate run in a linked
  worktree, however it ends, and before each sandbox's argv is built, the
  worker MUST remove every symbolic link under `<common>/worktrees/<name>`,
  `<common>/refs` and `<common>/logs`, MUST touch nothing else there, and
  MUST log a warning naming each removed path.
- **FR-009**: The git configuration the factory seeds into a node's home MUST
  also set `maintenance.auto` to `false` and `gc.auto` to `0`.
- **FR-010**: A new module, `factory/git_safety.py`, MUST provide
  `safe_git_env()`, returning a new dictionary with exactly the five
  settings of US2-S1, and nothing else.
- **FR-011**: Every git process started by `factory/workgraph/worktree.py`,
  `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`,
  `factory/verify/worktree_snapshot.py` and `factory/verify/git_evidence.py`
  MUST receive `safe_git_env()`'s entries, applied after every other entry of
  its environment. Each environment MUST otherwise hold what it holds today;
  git_evidence's `_git`, which passes no environment today, MUST pass the
  parent's environment plus the five settings.
- **FR-012**: `operator/session-brief.py`, `operator/wake.py`,
  `operator/act.py` and `operator/session-hook.py` MUST each define
  `SAFE_GIT_ENV` with the five settings, and the brief's `run`, the wake's
  `run_read`, `act.py`'s `run` and the session hook's `run` MUST start every
  command with the parent's environment, then any entries the caller adds,
  then `SAFE_GIT_ENV`.
- **FR-013**: Each script under `operator/` that this spec changes MUST still
  import only the standard library, and no other operator script.
- **FR-014**: Every test that drives the real bwrap MUST skip by its existing
  guard when bwrap is unavailable. Every argv-level and refusal test MUST run
  without it, standing in for the binary where a sandbox checks for it first.

## Out of scope

- **A repository a node makes inside its worktree**, and **the candidate
  manifest parser**, as the Assumptions say.
- **The command-line tools.** `ergane` commands an operator types, such as
  `worker deploy`, `init`, `install`, `uninstall`, `status`, `spec` and
  `build`, keep their git calls as they are. They run only when an operator
  runs them, and change 1 already stops a node from writing what they would
  read.
- **Turns' environment.** A turn's `systemd-run` argv is pinned by several
  tests and is unchanged; the Claude Code it runs is covered by change 1.
- **Refs and the object store's `info/alternates`**, as the Assumptions say.
- **Any live host change.** Deploying the worker, re-checking the targets and
  resolving the findings are release steps (plan, "Operator steps after
  landing").

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-014]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-010, FR-011]
  consumes: {}
US3:
  depends_on: []
  implements: [FR-012, FR-013]
  consumes: {}
```
