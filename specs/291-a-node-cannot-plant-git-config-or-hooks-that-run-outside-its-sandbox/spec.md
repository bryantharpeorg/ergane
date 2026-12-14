---
state: landed
depends_on_landed: []
fixes:
- hardening/a-node-can-plant-git-config-or-hooks-that-run-outside-its-sandbox
- hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file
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
he said "Yes" to drafting it now. At about 10:11 PM he said "Yes" to filing a
second defect the drafting measured and adding it to this spec's `fixes:`:
`hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file`
(critical). At about 11:18 PM he said "Yes" to filing a third, which this spec
leaves out of reach:
`hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`
(critical).

This spec makes three changes:

1. **A node's sandboxes cannot change the target's git configuration or
   hooks.** The agent sandbox and the gate sandbox give the node the target's
   git directory as a throwaway overlay: a node can write into it, but nothing
   it writes there outlives the sandbox. Only the object store, the refs, the
   reflogs and the node's own worktree metadata are the real directories. The
   worktree's `.git` file and the two files that link its metadata back to it
   are read-only. Both sandboxes check that link before they mount anything,
   and the agent sandbox also checks it against the epic's declared target
   clone. Any symbolic link a node leaves in the real git paths it can write is
   removed when each of its sandbox runs starts, and when it ends if its link
   still checks out. The target's
   `packed-refs` and the node's own `config.worktree` are read-only too, and
   the configuration seeded into the node's home turns its automatic
   maintenance off.
2. **The worker's git runs no planted fsmonitor or hook.** Every git command
   the worker's own code runs in a target clone or a node worktree carries
   `core.fsmonitor=false` and `core.hooksPath=/dev/null` at command scope, and
   runs no automatic maintenance.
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

### Why a throwaway overlay, and not two read-only files

Bryan's answer names `.git/config` and the hooks. Making only those two
read-only does not close the hole, because git reads configuration through
other files in the same directory: measured with git 2.53.0 (plan, "Measured
facts"), a `commondir` file written into a repository's `.git` makes git read
configuration from wherever the file points. Making the whole directory
read-only closes it, but then git cannot delete the pseudorefs it removes on
every commit, checkout, stash and reset, so each of them prints an error and
an aborted cherry-pick or rebase stays half-aborted.

So the sandbox gives the node the target's `.git` as bwrap's temporary
overlay: the real directory underneath, a fresh in-memory layer on top, and
the layer thrown away when the sandbox exits. Measured with bwrap 0.11.1:
every ordinary git operation a node does ran cleanly (commit, amend, a new
branch, stash, reset, an aborted cherry-pick), and a configuration line, a
`commondir` file and a hook the node wrote inside the sandbox were all gone
from the real directory afterwards. Its commits and branches land because the
object store, the refs, the reflogs and the node's own worktree metadata are
real directories mounted over the overlay. One consequence: a node that
deletes or renames a ref git keeps in `packed-refs` changes only its overlay,
so the change does not persist.

The overlay has one hazard of its own. `packed-refs` sits directly in the
`.git` directory, so in the overlay it would live in the throwaway layer,
while the loose refs it supersedes live in the real `refs`. When git packs
refs, as its automatic maintenance or a plain `git gc` does, it writes the new
`packed-refs` and then deletes the loose files it packed. Review 3 measured
that emptying the target clone: every branch that was loose, `main` and the
salvage refs included, was gone when the sandbox exited. So both sandboxes
bind the real `packed-refs` read-only over the overlay, and the worker creates
one holding only git's header line first when the clone has none. Git then fails to replace it and
deletes nothing: review 4 measured `git gc` exiting 0 with all 33 refs intact
and `git pack-refs` failing outright. A node that deletes or renames a packed
ref sees that fail too, though git still removes that ref's reflog. The
configuration the factory seeds into the node's home also turns automatic
maintenance off, which keeps its commits quiet unless the clone's own
configuration turns it back on. A node that runs `git worktree add` itself
leaves a branch in the real refs and a checkout in its own worktree, while the
new worktree's metadata vanishes with the overlay; salvage then commits that
checkout as plain files, which the diff and the judge both show.

The other direction stays open in code: a host that packs refs while a node's
sandbox runs leaves that node reading stale refs, and review 4 measured its
next commit dropping its earlier ones. The worker's own git runs with
maintenance off (change 2). The operator's own git in a target clone, which
for plate-solver is the operator's checkout, does not; turning maintenance off
in each target clone's own configuration is a condition of the deploy (plan,
"Operator steps after landing"). No code sets or checks it, so a target
onboarded or re-cloned later needs the same setting before its first node
starts; a running sandbox keeps the configuration it started with.

### Why the link is checked, and against what

A node could write its worktree's `.git` file before this spec deploys, so
neither sandbox may take a mount source from that file alone. Git records the
link three times: the worktree's `.git` file names
`<git directory>/worktrees/<name>`, that directory's `gitdir` file names the
worktree's `.git` file back, and its `commondir` names the git directory
again. A sandbox mounts from the link only when all three agree and the git
directory is a directory named `.git`. A target whose git directory is not
`<target>/.git`, such as a clone made with `--separate-git-dir`, is refused.

The agent sandbox also requires the git directory to be the `.git` of the
epic's declared target clone. Constitution IX says which repository owns a
directory is read from its declaration, never from the files in front of you,
and the agent sandbox already has that declaration. The gate sandbox is not
given one, and it checks the link's three halves only. That is enough in
production: every gate runs after an agent attempt in the same worktree on the
same worker build, that attempt's sandbox compared the link with the
declaration, and from then on no node can change any half of the link.

Before this spec deploys, a node could also have replaced a file in the real
directory with a hard link or a symbolic link into a path it can still write,
such as the object store. So a sandbox also refuses a link whose
configuration, hooks, link files, object store, refs or reflogs are symbolic
links or have a second name, and one whose git directory holds a `commondir`
file of its own.

Both plate-solver's clone and `~/code/ergane` set `extensions.worktreeConfig`
(review 3), so git also reads a `config.worktree` file in each linked
worktree's metadata, which for a node is its own writable `worktrees/<name>`.
So both sandboxes bind an empty read-only file over it, which the worker
creates when it is missing, and a sandbox refuses a link whose
`config.worktree` is anything but an empty regular file. `git worktree add`
copies the main worktree's own `config.worktree` into every new worktree, so
a target whose main worktree holds a non-empty one would have every node
refused; the deploy check requires it absent or empty.

The files the check reads must be regular files, since a FIFO in their place
hangs whatever opens it, and the target's `config` must exist. A target that
keeps its refs in git's reftable format is refused: its refs live directly in
the `.git` directory, so inside the overlay a node's commits would never reach
its branch (review 5).

A refused link fails the attempt before the agent process or the gate command
starts, the way a missing tool does today, and names the worktree and the
reason for the operator.

### Why symbolic links are removed, and how far that reaches

A node can still create symbolic links in the real paths: its own
`worktrees/<name>`, the refs, the reflogs and the object store. Git writes
`COMMIT_EDITMSG`, `MERGE_MSG` and every reflog by opening them in place, and
writes loose objects into whatever folder `objects/<xx>` names, so the
worker's own git writes through such a link to any file the worker can write.
Git never creates a symbolic link in those paths itself. So each sandbox run
removes every one it finds there when it starts, and when it ends if the
node's link still checks out, and names each in the worker log.

That makes one guarantee: a link in a node's own `worktrees/<name>` is gone
before the worker's git touches that node, as long as the node's link still
checks out at the end of its run. It does not cover the paths every
node of a target clone shares. A link one running node plants in the shared
refs, reflogs or object store can be written through before that node's run
ends: by another node's salvage or merge, by the fetch the worker runs before
preparing a node, or by the operator's own git in that clone. What is written
is git's own record, a reflog line or a loose object, not configuration the
node chooses, and review 2 found no code execution through it, but it can
damage any file the account can write. Closing it needs each node to stop sharing those paths. This spec
leaves that out of reach (plan, question 1).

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

The worker's environment also turns git's automatic maintenance off, for the
reason the overlay section gives. The operator scripts' runners do not carry
it: each target clone's own configuration turns maintenance off before this
spec deploys, which covers them and the operator's own git alike.

### What stays out of reach of this spec

- **A repository a node makes inside its worktree.** A node can create a
  nested repository, stage it as a submodule, and plant a clean filter in that
  repository's own configuration. The worker's `git status`, `git diff` and
  `git add` in the worktree can then run that filter outside the sandbox. No
  command-scope setting stops it, because a `.gitmodules` file the node writes
  overrides `diff.ignoreSubmodules`. A submodule's own git directory can also
  sit in the node's writable metadata, under `worktrees/<name>/modules/`.
  It is filed as
  `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`.
- **Links in the shared refs, reflogs and object store**, as the previous
  section says.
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
  named in configuration. Once no node can change the target's
  configuration, a node cannot name one there. The two settings stay as the
  brief asked: fsmonitor and hooks are the two that run on the commands the
  worker and the brief already run.
- **Refs.** A node can still write any ref in the target clone, its own
  branch among them, which is how its commits land.
- **What the worker's git reports about history.** A node can write files
  into the real refs and object store that change what git reports without
  changing any object: a replace ref, a commit-graph file, an alternates file.
  Reviews 2 and 3 measured a replace ref and a commit-graph each changing the
  diff the worker computes, which is the evidence the judge scores. That is a
  different defect from this spec's, and its fix is its own (plan, question
  3).
- **Claude Code's own git.** An interactive session or a turn runs Claude
  Code, which runs git itself. Change 1 covers those calls: no node can change
  the target's configuration or hooks, or point git at configuration anywhere
  else.

## User Scenarios & Testing

### User Story 1 - A node's sandboxes cannot change the target's git configuration or hooks (Priority: P1)

As the Operator, I can run any node knowing that nothing it does inside its
agent sandbox or its gate sandbox changes the target's git configuration or
hooks or points git at configuration somewhere else, and that no link it
leaves in its own worktree metadata outlives its run, while its own commits
still land on its branch.

**Independent Test**: Build a target clone with a linked node worktree, and run
the agent stub and a gate inside the real sandboxes. The stub's git work
succeeds; the configuration, `commondir` file and hook it writes are absent
from the real directory afterwards; its rewrites of the link files fail; and a
symbolic link it leaves in its own git paths is gone when the run ends. A
worktree whose link does not check out is refused before the sandbox starts.

**Acceptance Scenarios**:

1. **Given** a linked node worktree of a target clone that is the epic's
   declared target, **When** the agent sandbox's argv is built, **Then** it
   mounts the target's `.git` directory as a temporary overlay
   (`--overlay-src <common> --tmp-overlay <common>`), binds exactly its
   `objects`, `refs` and `logs` directories and the node's own
   `worktrees/<name>` directory read-write, and binds that directory's
   `commondir`, `gitdir` and `config.worktree` files and the worktree's `.git`
   file read-only, `config.worktree` being an empty file. **And** it binds
   the target's `packed-refs` read-only. **And** no `--bind` names the `.git`
   directory itself. **And** the gate
   sandbox's argv carries the same git mounts.
2. **Given** that worktree and a host with a working bwrap, **When** the agent
   stub runs inside the agent sandbox, **Then** each of these exits 0: adding
   and committing a file, amending the commit, creating a branch and switching
   back, stashing and popping, a soft reset, reading status and the log, and a
   conflicting cherry-pick followed by `git cherry-pick --abort`, after which
   `git rev-parse -q --verify CHERRY_PICK_HEAD` exits nonzero. **And** its last
   commit is the node branch's tip in the target clone. **And** after the
   attempt, the real `.git` holds none of what the stub wrote there: a
   `core.fsmonitor` line in its `config`, a `commondir` file, a
   `hooks/post-checkout`. **And** the stub's rewrites of the worktree's `.git`
   file and of its `worktrees/<name>/commondir` and `worktrees/<name>/gitdir`
   each fail, and all three are byte-identical afterwards. **And** in a
   clone set to git's geometric maintenance strategy and holding 30 loose
   refs, every ref the clone held before the attempt still resolves after the
   stub commits and runs `git gc`, while the stub's `git pack-refs --all`
   exits nonzero.
3. **Given** the same worktree, **When** a gate command inside the gate
   sandbox makes the same three writes into the `.git` directory and the same
   three rewrites, **Then** the writes are absent from the real `.git` after
   the gate, and the rewrites fail and leave their files byte-identical.
4. **Given** a worktree whose link fails a check, **When** an agent attempt
   starts, **Then** it fails with `AdapterError` naming the worktree and the
   reason before the agent process starts, and a gate in that worktree
   returns an outcome marked never started, naming the same reason. The checks
   are:
   - a `gitdir` file that does not name this worktree's `.git` back;
   - a `.git` file naming a directory that is not under a `.git/worktrees`
     directory;
   - a `commondir` that does not name the same `.git`;
   - a `commondir` file directly in the target's `.git`;
   - a target `config`, `packed-refs`, `hooks`, `objects`, `refs` or `logs`, a
     hook, or a link file that is a symbolic link, or a file among them with
     more than one name;
   - a `config.worktree` in the node's own metadata that is not an empty
     regular file;
   - a link file, or the target's `config` or `packed-refs`, that is not a
     regular file, or a target with no `config`;
   - a target that keeps its refs in reftable format;
   - a symbolic link as the worktree's `.git`;
   - for the agent only, a link into any `.git` but the declared target
     clone's, or no declared target at all.
5. **Given** a worktree whose `.git` is a directory and not a symbolic link,
   **When** either argv is built, **Then** its git binds are what they were
   before this story.
6. **Given** a target clone with no `.git/logs` directory, **When** either
   argv is built, **Then** the directory is created first and bound writable.
7. **Given** a symbolic link that a node's agent attempt or gate creates while
   it runs, in its own `worktrees/<name>`, the target's `refs`, its `logs` or
   its `objects`, **When** that attempt or gate ends, however it ends while
   the worker lives,
   **Then** the link is gone, the file or folder it pointed at is unchanged,
   the worker log names the removed path, no regular file there was touched,
   and the only change to a folder is its owner regaining full access. **And** a link already present when a sandbox's argv is
   built is removed the same way first. **And** the removal never follows a
   symbolic link, and runs only for a link that passes the checks of US1-S4.

### User Story 2 - The worker's git runs no planted fsmonitor or hook (Priority: P1)

As the Operator, I can let the worker prepare, inspect and salvage node
worktrees in any target clone knowing that a `core.fsmonitor` or a hook
planted in that clone does not run, and that the worker never repacks refs
under a node's running sandbox.

**Independent Test**: Plant a `core.fsmonitor` command and hooks, each of
which leaves a marker file, in a scratch target clone. Run the worker's git
helpers against it, from preparing a node worktree to salvaging it. No marker
appears. Plain git in the same clone leaves the markers.

**Acceptance Scenarios**:

1. **Given** the new module `factory/git_safety.py`, **When** `safe_git_env()`
   is called, **Then** it returns a new dictionary holding exactly
   `GIT_CONFIG_COUNT=4`, `GIT_CONFIG_KEY_0=core.fsmonitor`,
   `GIT_CONFIG_VALUE_0=false`, `GIT_CONFIG_KEY_1=core.hooksPath`,
   `GIT_CONFIG_VALUE_1=/dev/null`, `GIT_CONFIG_KEY_2=maintenance.auto`,
   `GIT_CONFIG_VALUE_2=false`, `GIT_CONFIG_KEY_3=gc.auto` and
   `GIT_CONFIG_VALUE_3=0`.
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
   `GIT_TERMINAL_PROMPT=0` and the extra entries, plus the nine entries, and
   no extra entry can replace one of the nine.

### User Story 3 - The operator scripts' git runs no planted fsmonitor or hook (Priority: P1)

As the Operator, I can open a session or let a turn run in any repository's
checkout knowing that a `core.fsmonitor` or a hook planted in it does not run
when the brief, the wake, `act.py` or the session hook runs git there.

**Independent Test**: Plant both in a scratch checkout. Run git through each
script's own runner in that checkout. No marker appears. Plain git leaves both.

**Acceptance Scenarios**:

1. **Given** `operator/session-brief.py`, `operator/wake.py`,
   `operator/act.py` and `operator/session-hook.py`, **When** each is read,
   **Then** each defines `SAFE_GIT_ENV` holding exactly `GIT_CONFIG_COUNT=2`,
   `GIT_CONFIG_KEY_0=core.fsmonitor`, `GIT_CONFIG_VALUE_0=false`,
   `GIT_CONFIG_KEY_1=core.hooksPath` and `GIT_CONFIG_VALUE_1=/dev/null`, and
   each still imports only the standard library.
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
  target's git directory and the git mounts both sandboxes use. It MUST remove
  `_resolve_target_git_dir`. `BwrapBackend` MUST use that function in place
  of its own `_resolve_target_git_dir`, which MUST be removed.
- **FR-002**: For a worktree whose `.git` is a file, the function MUST accept
  the link only when the file is one `gitdir: <path>` line; `<path>` resolves
  to `<common>/worktrees/<name>`, where `<common>` is a directory named
  `.git`; `<path>/gitdir` resolves to this worktree's `.git` file;
  `<path>/commondir` resolves, against `<path>`, to `<common>`; `<common>` is
  the declared target clone's `.git` when one is given; `<common>` holds no
  `commondir` file; `<path>/config.worktree`, when it exists, is an empty
  regular file; none of `<common>/config`, `<common>/packed-refs`,
  `<common>/hooks`, the entries
  in `<common>/hooks`, `<common>/objects`, `<common>/refs`, `<common>/logs`,
  `<path>/commondir`, `<path>/gitdir` and `<path>/config.worktree` is a
  symbolic link; and
  `<common>/config`, `<common>/packed-refs`, every file in `<common>/hooks`,
  `<path>/commondir`, `<path>/gitdir` and the worktree's `.git` file each have
  exactly one name; `<common>/config`, `<path>/commondir`, `<path>/gitdir` and
  the worktree's `.git` file exist and are regular files, and so are
  `<common>/packed-refs` and `<path>/config.worktree` when they exist; and
  `<common>/reftable` does not exist.
  Otherwise, and when any of those files or folders cannot be examined, read
  or decoded, or a path cannot be resolved, it MUST
  raise `GitLinkError`, a subclass of `ToolchainError`
  (`factory/verify/toolchain.py:165`), naming the worktree and the reason. A
  worktree whose `.git` is a symbolic link MUST be refused the same way.
- **FR-003**: For an accepted link, the mounts MUST be: `<common>` as a
  temporary overlay; `<common>/objects`, `<common>/refs` and `<common>/logs`
  read-write; `<common>/worktrees/<name>` read-write;
  `<common>/worktrees/<name>/commondir`, `<common>/worktrees/<name>/gitdir`,
  `<common>/worktrees/<name>/config.worktree` and the worktree's `.git` file
  read-only, and `<common>/packed-refs` read-only. The function MUST create
  `<common>/logs`, a `<common>/packed-refs` holding only git's header line,
  and an empty
  `<common>/worktrees/<name>/config.worktree` when they are missing. The git
  configuration the factory seeds into a node's home MUST set
  `maintenance.auto` to `false` and `gc.auto` to `0`. Each sandbox MUST keep
  its own read-only
  bind of the target's working tree, under the rule it applies today.
- **FR-004**: For a worktree whose `.git` is a directory and not a symbolic
  link, and for one with no `.git`, the binds MUST be what they are today.
- **FR-005**: `ordered_binds` MUST emit a temporary-overlay entry as
  `--overlay-src <source> --tmp-overlay <destination>`, ordered by its
  destination's depth like every bind, so that each deeper bind overlays the
  shallower mount that contains it. Every other entry MUST be emitted as
  today.
- **FR-006**: An agent attempt whose link is refused MUST fail with
  `AdapterError` before the agent process starts, and a gate whose link is
  refused MUST return an outcome marked never started. Both MUST come from the
  existing `ToolchainError` handling, unchanged.
- **FR-007**: `AgentInvocation` MUST carry the declared target clone, and the
  agent sandbox MUST refuse a linked worktree when it carries none.
- **FR-008**: When each sandbox's argv is built, and after every agent attempt
  and every gate run in a linked worktree however it ends while the worker
  lives, the worker MUST
  remove every symbolic link under `<common>/worktrees/<name>`,
  `<common>/refs`, `<common>/logs` and `<common>/objects`, never following a
  symbolic link, and only when the worktree's link passes FR-002. It MUST
  first give its owner full access to each real folder it descends into, so
  a folder a node made unreadable hides nothing, and MUST reach each folder
  only through its parent's descriptor, or back through `..` from a child it
  holds with its identity checked, so a folder swapped for a link mid-walk is
  never followed; it MUST touch nothing else there, MUST log a
  warning naming each removed path, and MUST go on past any folder it cannot
  read. When climbing back to a folder it has left fails or lands elsewhere,
  it MUST log that and stop that one path, and MUST still sweep the next. A failure at argv build time MUST refuse the attempt as FR-006 does.
  After a run, a worktree whose link no longer passes FR-002 is not swept,
  and the refusal is logged.
- **FR-009**: A new module, `factory/git_safety.py`, MUST provide
  `safe_git_env()`, returning a new dictionary with exactly the nine entries of
  US2-S1, and nothing else.
- **FR-010**: Every git process started by `factory/workgraph/worktree.py`,
  `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`,
  `factory/verify/worktree_snapshot.py` and `factory/verify/git_evidence.py`
  MUST receive `safe_git_env()`'s entries, applied after every other entry of
  its environment. Each environment MUST otherwise hold what it holds today;
  git_evidence's `_git`, which passes no environment today, MUST pass the
  parent's environment plus the nine entries.
- **FR-011**: `operator/session-brief.py`, `operator/wake.py`,
  `operator/act.py` and `operator/session-hook.py` MUST each define
  `SAFE_GIT_ENV` with the five entries of US3-S1, and the brief's `run`, the
  wake's `run_read`, `act.py`'s `run` and the session hook's `run` MUST start
  every command with the parent's environment, then any entries the caller
  adds, then `SAFE_GIT_ENV`.
- **FR-012**: Each script under `operator/` that this spec changes MUST still
  import only the standard library, and no other operator script.
- **FR-013**: Every test that drives the real bwrap MUST skip by its existing
  guard when bwrap is unavailable. Every argv-level, refusal and post-run test
  MUST run without it, standing in for the binary where a sandbox checks for
  it first, and no test MUST assert the text of a message git prints.

## Out of scope

- **A repository a node makes inside its worktree**, **links in the shared
  refs, reflogs and object store**, **what the worker's git reports about
  history**, and **the candidate manifest parser**, as the Assumptions say.
- **The command-line tools.** `ergane` commands an operator types, such as
  `worker deploy`, `init`, `install`, `uninstall`, `status`, `spec` and
  `build`, keep their git calls as they are. They run only when an operator
  runs them, and change 1 already stops a node from changing what they would
  read.
- **Turns' environment.** A turn's `systemd-run` argv is pinned by several
  tests and is unchanged; the Claude Code it runs is covered by change 1.
- **Any live host change.** Deploying the worker, re-checking the targets and
  resolving the findings are release steps (plan, "Operator steps after
  landing").

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-013]
  consumes: {}
US2:
  depends_on: []
  implements: [FR-009, FR-010]
  consumes: {}
US3:
  depends_on: []
  implements: [FR-011, FR-012]
  consumes: {}
```
