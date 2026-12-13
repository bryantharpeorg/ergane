# Plan: A node cannot plant git config or hooks that run outside its sandbox

## Reviewed source

Read on 2026-12-12 at `2a573a7d` on `ergane-buildout`, the tip after spec
288's mark-landed commit (#1031). Every anchor below is a tree line at that
revision. Recheck every anchor by symbol at your assignment base; the line
numbers are hints (trap 1).

## Measured facts

Every experiment ran on tharpebox on 2026-12-12 between 9:35 and 10:05 PM, in
throwaway repositories under the operator session's scratchpad, with git
2.53.0, `GIT_CONFIG_NOSYSTEM=1` and a throwaway `HOME`. None touched a live
repository.

1. **A `commondir` file redirects a main repository's configuration.** In a
   repository with one commit, writing `<repo>/.git/commondir` naming another
   directory, whose `config` set `core.fsmonitor` to a command that touched a
   marker, made `git status --porcelain` run that command. So a node that can
   write the `.git` directory can plant configuration without touching
   `.git/config` (spec, Assumptions).
2. **Both forms of the two settings stop both plants.** In a repository whose
   `.git/config` set `core.fsmonitor` to a marker command and whose
   `.git/hooks/post-checkout` touched a marker:
   - plain `git status --porcelain` and `git worktree add` left both markers;
   - with `-c core.fsmonitor=false -c core.hooksPath=/dev/null`, neither ran;
   - with `GIT_CONFIG_COUNT=2`, `GIT_CONFIG_KEY_0=core.fsmonitor`,
     `GIT_CONFIG_VALUE_0=false`, `GIT_CONFIG_KEY_1=core.hooksPath` and
     `GIT_CONFIG_VALUE_1=/dev/null` in the environment, neither ran.
3. **A node's work survives the new mounts.** A target with one commit and a
   linked worktree at `<rt>/worktrees/n1`. Under
   `bwrap --ro-bind / / --dev /dev --proc /proc`, plus the binds FR-003 lists
   (`<wt>` read-write, `<wt>/.git` read-only, `<common>/objects`, `refs` and
   `logs` read-write, `<common>/worktrees/n1` read-write, its `commondir` and
   `gitdir` read-only), these all succeeded in the worktree: add and commit,
   `commit --amend`, `checkout -b` and back, stash and pop then commit,
   `reset --soft HEAD~1` then commit, `status`, `log`, and `gc --auto`. The
   node branch ended at the last commit, three commits deep.
4. **One thing fails under them: deleting a branch.** `git branch -D` of a
   branch the node had just made failed. Deleting any ref takes
   `<common>/packed-refs.lock`, which needs the read-only `<common>` to be
   writable. Nothing in the factory deletes a branch inside a sandbox
   (trap 9).
5. **Every plant fails under them.** Each of these failed and left nothing:
   appending to `<common>/config`; creating `<common>/commondir`; creating
   `<common>/hooks/post-checkout`; creating `<common>/info/attributes`;
   rewriting `<wt>/.git`; deleting `<wt>/.git`; rewriting
   `<common>/worktrees/n1/commondir` and `.../gitdir`; writing
   `<common>/packed-refs`; `git config core.fsmonitor x`; and
   `git config --worktree core.fsmonitor x`.
6. **One write succeeds and does nothing.** Creating
   `<common>/worktrees/n1/config.worktree` succeeded, since that directory
   stays writable. Git reads that file only when `extensions.worktreeConfig`
   is set in `<common>/config`, which no node can write now. Measured:
   `git -C <wt> config --get core.fsmonitor` printed nothing after the file
   set it.
7. **A nested submodule's plants did not run.** A node worktree holding a
   submodule with its own `.git` directory, whose config set a clean filter
   (with `* filter=evil` in its `.gitattributes`) and a `core.fsmonitor`, both
   touching markers, with a stat-dirty file in it. With the two settings in
   the environment, `git status --porcelain --untracked-files=all` (it printed
   ` M sub`) and `git diff --stat HEAD` in the worktree left no marker.
8. **Today's resolvers follow a rewritten `.git` file anywhere.** For a
   scratch worktree whose `.git` file read `gitdir: $HOME/.config/ergane/x`,
   both `factory.verify.gates._resolve_target_git_dir` and
   `BwrapBackend._resolve_target_git_dir` at `2a573a7d` returned
   `$HOME/.config`. That is what each sandbox binds read-write, with `$HOME`
   bound read-only as its "working tree". `worktree.ensure` returns an
   existing worktree as it is (its docstring, `factory/workgraph/worktree.py:443`),
   so the next attempt in that node gets those mounts.
9. **The sandbox tests that exist pass at the base.** `tests/test_us3_boundary.py`,
   `tests/test_us4_boundary.py`, `tests/test_us5_gates.py`,
   `tests/test_a_gate_that_writes_does_not_pass.py`, `tests/test_gates.py`,
   `tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py`,
   `tests/test_164_us2_sandbox_launch.py`,
   `tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py` and
   `tests/test_235_disk_backed_sandbox_temp.py`: 140 passed and 1 skipped
   ("agent runner not installed on this host"), with the real bwrap.
   `test_git_plumbing_succeeds_inside_bwrap_boundary` commits inside the
   agent sandbox in a linked worktree.

## What already exists, and what it saves

- **The refusal path.** Both sandboxes build their argv once before anything
  starts and catch `ToolchainError` (`factory/verify/toolchain.py:165`) from
  that build. The agent backend raises `AdapterError`, which the ladder does not
  charge (its spawn's `except (ToolchainError, ScratchError)` arm,
  `factory/workgraph/adapter.py:844`). The gate executor returns an
  `ExecutionOutcome` with `never_started=True` (`BwrapGateExecutor.run`,
  `factory/verify/gates.py:690`). A `GitLinkError` that subclasses
  `ToolchainError` takes both paths with no new handling.
- **Bind ordering.** `ordered_binds` (`factory/verify/gates.py:168`) sorts
  binds by destination depth, shallowest first, and keeps the caller's order
  for ties. A read-only `<common>` with writable children inside it, and a
  writable worktree with a read-only `.git` file inside it, come out right with
  no ordering code of their own.
- **The two-way link.** `git worktree add` writes both halves: the worktree's
  `.git` file and `<common>/worktrees/<name>/gitdir`. US1 checks them against
  each other rather than recording anything new.
- **The environments.** Every worker git helper already builds the environment
  it passes, so US2 adds one call to each, and every operator runner already
  calls `subprocess.run` in one place.

## The spec's pull request

It adds this trio and moves `EXPECTED_CORPUS_SIZE` in
`tests/test_218_profile_validator.py` from 258 to 259, the number of spec
folders on `2a573a7d` plus this one. Spec 289's pull request (#1032) makes the
same move, so whichever lands second takes 260. Re-take the number from the
landing tip when this spec is rebased for its ready flip.

## Dispatch

Three stories, no dependencies between them and no file in common:

| Story | Writes |
| --- | --- |
| US1 | `factory/verify/gates.py`, `factory/workgraph/adapter.py`, a new test module |
| US2 | `factory/git_safety.py` (new), `factory/workgraph/worktree.py`, `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`, `factory/verify/worktree_snapshot.py`, `factory/verify/git_evidence.py`, `factory/spec/refinement.py`, a new test module |
| US3 | `operator/session-brief.py`, `operator/wake.py`, `operator/act.py`, `operator/session-hook.py`, a new test module |

The persona and the cap are Bryan's (question 3). Spec 289 dispatches after
this spec lands and rewrites parts of `operator/wake.py` and `operator/act.py`.
US3 touches only those scripts' runners, not the lines 289 rewrites. 289's own
plan rechecks its anchors by symbol at its base.

## US1 design

### The shared function

In `factory/verify/gates.py`, next to `ordered_binds`, add `GitLinkError` and
`node_git_binds`, and delete `_resolve_target_git_dir`
(`factory/verify/gates.py:1138`):

```python
class GitLinkError(ToolchainError):
    """A node worktree's `.git` link does not check out both ways (291 US1).

    Raised while a sandbox's argv is built, so both sandboxes refuse the
    attempt by name before anything starts, as they do for a missing tool.
    """


def node_git_binds(worktree: Path) -> tuple[Path | None, list[tuple[str, str, str]]]:
    """The target's git directory and the git binds a node's sandboxes get.

    A linked worktree gets the target's `.git` read-only, with writable holes
    only where a commit writes: the object store, the refs, the reflogs and its
    own `worktrees/<name>`. Its `.git` file and the two files that link that
    directory back to it are read-only, so a node cannot point git at
    configuration anywhere else (291 US1). The link is used only when both
    halves agree: the `.git` file is the node's to write between attempts, but
    `<common>/worktrees/<name>/gitdir` was written by the worker's
    `git worktree add`.

    A worktree whose `.git` is a directory keeps the binds it always had, and
    one with no `.git` gets none.
    """
```

Its body, in this order:

1. `git_file = worktree / ".git"`. If `git_file.is_symlink()`, raise
   `GitLinkError(f"{worktree}: its .git is a symbolic link")`. A symlinked
   `.git` directory would otherwise send the directory case anywhere.
2. If `git_file` does not exist, return `(None, [])`.
3. If it is a directory, return `(resolved, [("--bind", resolved, resolved)])`,
   with `resolved = git_file.resolve()` as a string in the bind. That is
   today's directory case (FR-004).
4. Read the file as UTF-8. On `OSError`, raise `GitLinkError` naming the
   worktree and the error. Its stripped text must be one line starting
   `gitdir: `; otherwise raise `GitLinkError(f"{worktree}: its .git file is not one gitdir line")`.
5. `own = (worktree / raw).resolve()`, where `raw` is the text after
   `gitdir: `. Joining keeps an absolute path absolute and resolves a relative
   one against the worktree, which is how git reads a link written with
   `worktree.useRelativePaths`. `common = own.parent.parent`.
6. Require `own.parent.name == "worktrees"`, `common.name == ".git"` and
   `own.is_dir()`. Otherwise raise `GitLinkError(f"{worktree}: its .git file
   names {own}, which is not a .git/worktrees/<name> directory")`.
7. Read `own / "gitdir"` (an `OSError` raises `GitLinkError`), and resolve
   its stripped text against `own` the same way. It must equal
   `git_file.resolve()`. Otherwise raise `GitLinkError(f"{worktree}: {own}/gitdir
   does not link back to it")`.
8. Require `(own / "commondir").is_file()`, or raise `GitLinkError`.
9. `(common / "logs").mkdir(exist_ok=True)`. bwrap cannot bind a source that
   does not exist (trap 6).
10. Return `common` and these binds, each path a string:

```python
[
    ("--ro-bind", common, common),
    ("--bind", common / "objects", common / "objects"),
    ("--bind", common / "refs", common / "refs"),
    ("--bind", common / "logs", common / "logs"),
    ("--bind", own, own),
    ("--ro-bind", own / "commondir", own / "commondir"),
    ("--ro-bind", own / "gitdir", own / "gitdir"),
    ("--ro-bind", git_file, git_file),
]
```

The worktree's own `index`, `HEAD`, `ORIG_HEAD`, `logs/HEAD` and
`COMMIT_EDITMSG` live in `own`, so they stay writable. The target's `HEAD`,
`index`, `config`, `hooks`, `info`, `packed-refs` and every other file
directly in `common` become read-only, and so does creating anything new
there.

### The two sandboxes

- **Gate sandbox.** In `BwrapGateExecutor._build_argv`
  (`factory/verify/gates.py:774`), replace the "Git plumbing" block
  (`factory/verify/gates.py:810`) with:

  ```python
  target_git_dir, git_binds = node_git_binds(worktree)
  if target_git_dir is not None:
      target_worktree = target_git_dir.parent
      if target_worktree not in (worktree.parent, Path("/")):
          binds.append(("--ro-bind", str(target_worktree), str(target_worktree)))
      binds.extend(git_binds)
  ```

  The skip rule for the working tree is the one that block has today. Rewrite
  its comment to say what the binds now are.
- **Agent sandbox.** In `BwrapBackend._build_argv`
  (`factory/workgraph/adapter.py:591`), replace
  `target_git_dir = self._resolve_target_git_dir(worktree)`
  (`factory/workgraph/adapter.py:601`) with
  `target_git_dir, git_binds = node_git_binds(worktree)`. In the "Git
  plumbing" block (`factory/workgraph/adapter.py:667`), keep the working-tree
  line with its own skip rule `(worktree.parent, home)`, and replace the
  `--bind` of `target_git_dir` with `binds.extend(git_binds)`. Delete
  `BwrapBackend._resolve_target_git_dir` (`factory/workgraph/adapter.py:783`).
  Import `node_git_binds` from `factory.verify.gates` beside the names this
  module already imports from it.

The first argv build in each sandbox's spawn path is the one that raises, and
it is already inside the `try` that catches `ToolchainError` (trap 8).

### Tests

`tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py`:

- **Function level, no bwrap needed** (S1, S4, S5, S6). Build a target with
  `git init` and one commit under `tmp_path`, and a linked worktree at
  `tmp_path/rt/worktrees/<epic>/<node>` with `git worktree add`. Assert
  `node_git_binds` returns the target's `.git` and exactly the eight binds
  above. Assert it raises `GitLinkError` for each of these: a `.git` file
  rewritten to `gitdir: <tmp_path>/home/.config/ergane/x`, where that
  directory exists (measured fact 8); `gitdir` rewritten to name another
  worktree's `.git`; two lines; no `gitdir: ` prefix; a symlinked `.git`; and
  a missing `commondir`. Assert a worktree whose `.git` is a directory gets
  exactly `[("--bind", <its .git>, <its .git>)]`, and one with no `.git` gets
  `(None, [])`. Remove `<common>/logs`, call the function, and assert the
  directory exists again and its bind is present.
- **Both argv builders** (S1, S4). Build the gate sandbox's argv with
  `BwrapGateExecutor()._build_argv(GateInvocation(...))` and the agent
  sandbox's argv the way `tests/test_164_us2_sandbox_launch.py` builds one.
  Assert each contains the eight binds as `ordered_binds` emits them, and
  contains no `--bind` whose destination is `<common>` itself. With a
  rewritten link, assert the gate's `run` returns `never_started=True` with
  the reason in its output. Assert the agent attempt raises `AdapterError`
  before any process starts: patch `asyncio.create_subprocess_exec` to fail
  the test if it is called.
- **Real bwrap** (S2, S3), each test guarded by the module's own copy of
  `tests/test_us3_boundary.py`'s `_bwrap_available` check (trap 4). For the
  agent sandbox, reuse that module's target repository, worktree and stub
  agent scripting, which `test_git_plumbing_succeeds_inside_bwrap_boundary`
  uses, and import its helpers rather than copying them. Script the stub to
  run measured fact 3's operations, then the five plants of US1-S2, each
  printing `ok:<name>` or `refused:<name>`. Assert every operation printed
  `ok`, every plant printed `refused`, the node branch's tip in the target is
  the stub's last commit, and on the host none of the planted files exists
  and the `.git` file and both link files are byte-identical. For the gate
  sandbox, run one `BwrapGateExecutor().run` whose command attempts the same
  five writes and prints the same markers, and assert the same.

Existing tests are preserved as the Refinement Record lists.
`tests/test_us3_boundary.py`'s plumbing test is the one that proves today's
in-sandbox commits still work under the narrower mounts (trap 7).

## US2 design

### The module

`factory/git_safety.py`:

```python
"""The git settings every worker-side git call carries (spec 291).

Command scope outranks every configuration file, so a `core.fsmonitor` or a
hook planted in a target clone or a node worktree does not run when the worker
runs git there. Git reads these variables as command-scope configuration, as
it reads `-c`, since 2.31.
"""

from __future__ import annotations

_SETTINGS: tuple[tuple[str, str], ...] = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
)


def safe_git_env() -> dict[str, str]:
    """A new dict holding the two settings as git's command-scope environment."""
    env = {"GIT_CONFIG_COUNT": str(len(_SETTINGS))}
    for index, (key, value) in enumerate(_SETTINGS):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
```

### The sites

Each site keeps its environment as it is and adds `safe_git_env()` as its last
entry, so no other entry can replace one of the five (trap 10):

| Module | Function | Change |
| --- | --- | --- |
| `factory/workgraph/worktree.py` | `_repo_identity`, `_has_commit`, `_is_ancestor`, `_commits_behind`, `_branch_exists`, `_has_remote` | `env=scrubbed_env() \| {"GIT_TERMINAL_PROMPT": "0"} \| safe_git_env()` |
| `factory/workgraph/worktree.py` | `_git`, `_git_bytes` | `env = scrubbed_env() \| {"GIT_TERMINAL_PROMPT": "0"} \| (env_extra or {}) \| safe_git_env()` |
| `factory/workgraph/detector.py` | `_git_env` | `\| safe_git_env()` on the dict it returns |
| `factory/verify/diffcheck.py` | `_git` | `env = scrubbed_env() \| {"GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"} \| safe_git_env()` |
| `factory/verify/worktree_snapshot.py` | `_git` | `environment = dict(env) \| {"GIT_TERMINAL_PROMPT": "0"} \| dict(index or {}) \| safe_git_env()` |
| `factory/verify/git_evidence.py` | `_git` | pass `env={**os.environ, **safe_git_env()}`, adding `import os`; it passes no environment today |
| `factory/spec/refinement.py` | `_resolve_revision` | `**safe_git_env()` as the last entry of its `env` dict |

At `2a573a7d` those are every git process the six modules start: an AST scan
found eight list literals beginning `"git"` in `worktree.py` and one in each of
the other five, and each sits in a function in the table. Update each
helper's docstring sentence about its environment where it has one.

Two git calls in the worker are deliberately left alone. `factory/worker.py`
and `factory/activities/roadmap_activities.py` each run `git rev-parse` in the
worker's own frozen deployment tree, which no node can write.

### Tests

`tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py`:

- A fixture builds a scratch target with one commit and a remote-tracking
  `origin`, in a `tmp_path` folder, set up the way `tests/target_repo.py`
  builds one. It plants `core.fsmonitor` as
  `touch <markers>/fsmonitor; false` with `git config`, and writes an
  executable `.git/hooks/post-checkout` that touches `<markers>/hook`, and the
  same for `pre-commit` and `post-commit`. A control test runs plain
  `git status --porcelain` and `git worktree add` in a copy and asserts both
  markers appear, so the plants are live (trap 13).
- S1: `safe_git_env()` equals the five entries exactly, and two calls return
  distinct objects.
- S2: `worktree.ensure` prepares a node worktree in the planted target under a
  `tmp_path` factory root. Then call `_is_dirty`, `_git` (`status`),
  `_git_bytes` (`diff`), `_has_commit`, `_is_ancestor`, `_commits_behind`,
  `_branch_exists`, `_has_remote` and `_repo_identity` against it, make a
  change, and call `worktree.salvage`. The marker folder is empty.
- S3: diffcheck's `_git` (`status --porcelain`), worktree_snapshot's `_git`,
  the detector's `_git`, git_evidence's `_git` and refinement's
  `_resolve_revision` each run in the planted worktree or target. The marker
  folder is empty.
- S4: an AST pass over the six modules finds every `subprocess` call whose
  first argument is a list literal starting with `"git"`, and asserts each
  passes `env=`, and that each module names `safe_git_env`.
- S5: with `subprocess.run` patched to record its keyword arguments, `_git`
  called with `env_extra={"GIT_CONFIG_VALUE_0": "true", "X_TEST": "1"}`
  passes an environment with `X_TEST` and `GIT_TERMINAL_PROMPT=0`,
  `GIT_CONFIG_VALUE_0` still `false`, and no name outside the scrubbed
  allowlist, the extras and the five.

## US3 design

### The constant

Each of the four scripts defines the same constant near its other module
constants. They stay four copies, because no operator script imports another
(trap 11):

```python
#: Git's command-scope settings for every command this script runs (spec 291):
#: a core.fsmonitor or hook planted in the checkout does not run.
SAFE_GIT_ENV = {
    "GIT_CONFIG_COUNT": "2",
    "GIT_CONFIG_KEY_0": "core.fsmonitor",
    "GIT_CONFIG_VALUE_0": "false",
    "GIT_CONFIG_KEY_1": "core.hooksPath",
    "GIT_CONFIG_VALUE_1": "/dev/null",
}
```

### The runners

| Script | Function | Change to its one `subprocess.run` |
| --- | --- | --- |
| `operator/session-brief.py` | `run` (`operator/session-brief.py:133`) | add `env={**os.environ, **SAFE_GIT_ENV}` |
| `operator/wake.py` | `run_read` (`operator/wake.py:156`) | add `env={**os.environ, **SAFE_GIT_ENV}` |
| `operator/act.py` | `run` (`operator/act.py:71`) | `env={**os.environ, **(extra_env or {}), **SAFE_GIT_ENV}` |
| `operator/session-hook.py` | `run` (`operator/session-hook.py:29`) | add `env={**os.environ, **SAFE_GIT_ENV}` |

Each runner already sends `gh`, `temporal` and the env-script wrapper through
the same call. The five names change nothing for them, and a git command that
they or `ergane` start inherits the settings. All four scripts already import
`os`.

### Tests

`tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py`:

- Load each script the way its existing tests do:
  `tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py` for the
  brief, `tests/test_280_us1_a_wake_records_the_floor.py` for the wake,
  `tests/test_282_us1_a_turn_acts_through_one_script.py`'s rig for `act.py`,
  and `tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py` for the
  session hook.
- S1: an AST read of each script finds a module-level `SAFE_GIT_ENV` whose
  literal equals the five entries, and every import still names a
  standard-library module.
- S2: a scratch checkout with US2's plants live, its control test included.
  Run `["git", "status", "--porcelain"]` and
  `["git", "worktree", "add", "-q", "<path>"]` through the brief's `run` (with
  its checkout and deadline globals set as its tests set them), the wake's
  `run_read(argv, env_script=False, checkout=<checkout>)`, `act.py`'s `run`
  with `CHECKOUT` the scratch checkout, and the session hook's `run(argv, cwd)`.
  Each returns, and the marker folder is empty.
- S3: with each module's `subprocess.run` patched to record its keyword
  arguments, each runner's `env` holds every `os.environ` entry and the five.
  `act.py`'s `run` with
  `extra_env={"GIT_CONFIG_VALUE_0": "true", "TURN_TEST": "x"}` passes
  `TURN_TEST=x` and `GIT_CONFIG_VALUE_0=false`.

## Deliberately unchanged

- The directory case of `.git`, the target working tree's skip rules, and
  every other bind of both sandboxes.
- `scrubbed_env` and the gate environment. A gate runs the repository's own
  tests inside the sandbox, and those may rely on hooks they create.
- Command-line git calls (`factory/cli/*`, `factory/supervision/deploy.py`,
  `factory/supervision/demo_driver.py`, `factory/doctor/*`), turns'
  `systemd-run` argv, and `factory/cli/operator_hooks.py`.
- The host backend (`HostAgentBackend`), which runs an agent with no sandbox
  by the operator's explicit choice. Nothing in this spec reaches it.

## Operator steps after landing

Each step that changes the host is an ask unless a grant covers it.

1. **Check the targets before deploying.** Read-only, on every target clone on
   the host and every live node worktree:
   - `git config --file <common>/config --get-regexp` for `core.fsmonitor`,
     `core.hooksPath`, `include.`, `includeif.`, `filter.`, `diff.`,
     `core.sshcommand`, `core.pager`, `credential.` and
     `extensions.worktreeconfig`;
   - any file in `<common>/hooks` other than git's `*.sample` files;
   - a `commondir` file directly in `<common>`;
   - each node worktree's `.git` file, checked by US1's rule.

   Report anything found to Bryan before deploying. The 2026-12-12 check
   covered only the first two, on two clones.
2. **Deploy the worker** at the landing tip, with no attempt in flight. The
   brief and the session hook run from the deployed tree through
   `ergane operator run`, and the wake and `act.py` from the deployed tree too,
   so this one deploy carries all three stories.
3. **The first node attempt after the deploy is the live proof.** It commits
   and lands, or it is refused with `AdapterError` naming its worktree's
   link, which step 1 should have caught.
4. **Mark the spec landed** under `mark_spec_landed`. Its pull request names
   the finding `fixes:` resolves.

## Named traps

1. **Recheck every anchor by symbol at your base.** Spec 289 lands after this
   one, and nothing else is expected to move these files, but a line number is
   only a hint.
2. **Run no `ergane`, `claude`, `codex` or `temporal` command**, not even
   `--help`. The tests need none.
3. **Use the temp-folder recipe.** Each story's development command already
   carries it. Do not run the suite with the default temp folder.
4. **Real-bwrap tests skip when bwrap cannot run.** Guard each one the way
   `tests/test_us3_boundary.py` guards its own, and keep every function-level
   and argv-level test free of bwrap, so the hosted runner proves what it can
   (FR-011).
5. **Let `ordered_binds` order the binds.** Do not hand-order or dedupe
   them. Ties keep the caller's order, and no two of the eight binds share a
   destination.
6. **bwrap binds only sources that exist.** The function creates
   `<common>/logs`, and the link check requires `own/commondir` and
   `own/gitdir`. Add no bind whose source can be absent.
7. **Do not touch the `.git` directory case.** FR-004 keeps it as it is, and
   so does its odd read-only bind of the worktree in the agent sandbox. Every
   factory node and every gate runs in a linked worktree, and a node can no
   longer turn its `.git` file into a directory.
8. **Change no `except` clause.** `GitLinkError` subclasses `ToolchainError`,
   which both spawn paths already catch around their first argv build.
9. **Do not "fix" branch deletion** by binding `packed-refs` or `<common>`
   writable. A file git replaces by rename cannot be bound, and `<common>`
   writable is the hole. No test may delete a branch inside a sandbox.
10. **The five settings go last.** In every environment US2 and US3 change,
    `safe_git_env()` or `SAFE_GIT_ENV` is the last entry merged, after
    `env_extra`, `extra_env` and the index entries.
11. **Four copies, on purpose.** Each operator script defines `SAFE_GIT_ENV`
    itself and imports only the standard library
    (`test_module_imports_only_standard_library_and_loads_wake_only_lazily`
    and its peers check this). Do not add a shared module under `operator/`.
12. **Rename no test, and edit no existing test.** The Refinement Record
    preserves every existing module it names, unedited.
13. **Prove each plant is live.** Every planted test has a control that shows
    plain git running the plant. Build the scratch repositories with
    `GIT_CONFIG_NOSYSTEM=1` and a `tmp_path` `HOME`, so the host's own
    configuration neither adds nor removes a plant.
14. **Keep each evidence file to about 4 KB**: the failing-first summary, the
    green summary and `git status --short`.
15. **Do not edit `docs/decisions.md` or `.specify/memory/constitution.md`.**
    This spec changes no recorded decision.

## Open questions for Bryan

1. **File the link finding?** Measured fact 8 is a second defect, separate
   from the finding this spec fixes, and it is not filed. A node that rewrites
   its worktree's `.git` file between attempts makes its next attempt's
   sandboxes bind any directory read-write and that directory's parent
   read-only. Recommended: file it as critical,
   `hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file`,
   and add it to this spec's `fixes:`. US1 already closes it.
2. **Accept that deleting a branch fails inside a sandbox?** Recommended: yes
   (measured fact 4, trap 9).
3. **Who builds, at what cap?** The three stories are independent. Recommended:
   the default `implementer` (Sol) at cap 3, or cap 2 to match 286's run.

## Refinement Record

```yaml
version: 1
reviewed_revision: 2a573a7dee3dd4f179043c7414761474667949d0
stories:
  US1:
    tests:
    - path: tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py
      status: new
      disposition: add
      assertion: For a linked worktree node_git_binds returns the target's .git and exactly the eight binds of plan US1 design; it raises GitLinkError for a .git file naming <tmp>/home/.config/ergane/x, a gitdir file naming another worktree, two lines, no gitdir prefix, a symlinked .git and a missing commondir; a .git directory gets exactly one --bind of itself and no .git gets (None, []); a missing <common>/logs is created and bound; the gate and agent argv each carry the eight binds in ordered_binds order and no writable bind of <common>; a refused link gives the gate never_started with the reason and the agent AdapterError with no process started; with bwrap, the agent stub's commit, amend, branch and back, stash and pop, soft reset, status and log all succeed and its last commit is the node branch tip, and the five plants of US1-S2 fail from the agent and from a gate, leaving no planted file and the .git file and both link files byte-identical.
      decision: spec.md FR-001 to FR-006 and FR-011; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_us3_boundary.py
      status: existing
      disposition: preserve
      assertion: test_git_plumbing_succeeds_inside_bwrap_boundary still adds, commits and diffs inside the agent sandbox in a linked worktree, and every containment test passes unedited.
      decision: spec.md FR-003 and FR-005
    - path: tests/test_us4_boundary.py
      status: existing
      disposition: preserve
      assertion: Every boundary test passes unedited.
      decision: spec.md FR-004
    - path: tests/test_us5_gates.py
      status: existing
      disposition: preserve
      assertion: Gates behind the boundary still run, commit-backed cases included, unedited.
      decision: spec.md FR-003
    - path: tests/test_a_gate_that_writes_does_not_pass.py
      status: existing
      disposition: preserve
      assertion: A gate that writes still does not pass, unedited.
      decision: spec.md FR-003
    - path: tests/test_gates.py
      status: existing
      disposition: preserve
      assertion: Every gate executor test passes unedited.
      decision: spec.md FR-004 and FR-006
    - path: tests/test_adapter.py
      status: existing
      disposition: preserve
      assertion: Every adapter test passes unedited.
      decision: spec.md FR-001
    - path: tests/test_164_us2_sandbox_launch.py
      status: existing
      disposition: preserve
      assertion: The sandbox launch tests pass unedited.
      decision: spec.md FR-005
    - path: tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py
      status: existing
      disposition: preserve
      assertion: The agent's mount set still carries everything the gate's does, unedited.
      decision: spec.md FR-001
    - path: tests/test_235_disk_backed_sandbox_temp.py
      status: existing
      disposition: preserve
      assertion: Real attempts and gates still release their fixtures, unedited.
      decision: spec.md FR-005
    - path: tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py
      status: existing
      disposition: preserve
      assertion: The sandboxed attempt still reaches only its own proxy, unedited.
      decision: spec.md FR-005
    - path: tests/test_142_us1_boundary_never_started.py
      status: existing
      disposition: preserve
      assertion: A boundary that refuses before forking is still marked never started, unedited.
      decision: spec.md FR-006
    preserved_behavior:
    - A linked worktree's commits, amends, branches, stashes and resets still succeed inside the agent sandbox, and gates still run in it.
    - A worktree whose .git is a directory, and one with no .git, get exactly the binds they get today.
    - The target working tree's read-only bind and its skip rule are each sandbox's own and unchanged.
    - A refused attempt is uncharged and named, through the existing ToolchainError paths.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py tests/test_us3_boundary.py tests/test_us4_boundary.py tests/test_us5_gates.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_gates.py tests/test_adapter.py tests/test_164_us2_sandbox_launch.py tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py tests/test_235_disk_backed_sandbox_temp.py tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_142_us1_boundary_never_started.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, each host step on Bryan''s yes (plan, Operator steps after landing). Before the deploy, a read-only check of every target clone and every live node worktree for the plan''s configuration keys, non-sample hooks, a commondir file in a main .git and each worktree''s link, reported to Bryan. One worker deploy at the landing tip with no attempt in flight carries all three stories. The first node attempt after it commits and lands, or is refused naming its link.'
    writes:
    - factory/verify/gates.py
    - factory/workgraph/adapter.py
    - tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py
    - specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py
      status: new
      disposition: add
      assertion: safe_git_env() returns exactly GIT_CONFIG_COUNT=2, GIT_CONFIG_KEY_0=core.fsmonitor, GIT_CONFIG_VALUE_0=false, GIT_CONFIG_KEY_1=core.hooksPath and GIT_CONFIG_VALUE_1=/dev/null, a new dict each call; in a scratch target whose planted fsmonitor and post-checkout, pre-commit and post-commit hooks leave markers under plain git, worktree.ensure, _is_dirty, _git, _git_bytes, _has_commit, _is_ancestor, _commits_behind, _branch_exists, _has_remote, _repo_identity and worktree.salvage, then diffcheck's _git, worktree_snapshot's _git, the detector's _git, git_evidence's _git and refinement's _resolve_revision leave no marker; every subprocess call in the six modules whose argv list starts with git passes env= and each module names safe_git_env; _git with env_extra GIT_CONFIG_VALUE_0=true and X_TEST=1 passes X_TEST, GIT_TERMINAL_PROMPT=0 and GIT_CONFIG_VALUE_0=false and nothing outside the scrubbed allowlist, the extras and the five.
      decision: spec.md FR-007 and FR-008; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: Every worktree test passes unedited.
      decision: spec.md FR-008
    - path: tests/test_worktree_ownership.py
      status: existing
      disposition: preserve
      assertion: Worktree ownership checks pass unedited.
      decision: spec.md FR-008
    - path: tests/test_118_stale_base_is_rebuilt.py
      status: existing
      disposition: preserve
      assertion: A stale base is still rebuilt, unedited.
      decision: spec.md FR-008
    - path: tests/test_landed.py
      status: existing
      disposition: preserve
      assertion: The landed reader still reads through worktree._git, unedited.
      decision: spec.md FR-008
    - path: tests/test_us1_detector.py
      status: existing
      disposition: preserve
      assertion: The detector's git reads pass unedited.
      decision: spec.md FR-008
    - path: tests/test_detector_reports_removals_only.py
      status: existing
      disposition: preserve
      assertion: The detector still reports removals only, unedited.
      decision: spec.md FR-008
    - path: tests/test_diff_size.py
      status: existing
      disposition: preserve
      assertion: diffcheck's measurements pass unedited.
      decision: spec.md FR-008
    - path: tests/test_237_qualification_pair.py
      status: existing
      disposition: preserve
      assertion: The worktree snapshot and git evidence reads pass unedited.
      decision: spec.md FR-008
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: git_evidence's capture passes unedited.
      decision: spec.md FR-008
    - path: tests/test_198_us2_refinement_record.py
      status: existing
      disposition: preserve
      assertion: The refinement record's revision check passes unedited.
      decision: spec.md FR-008
    - path: tests/test_223_delta_refinement_preflight.py
      status: existing
      disposition: preserve
      assertion: The delta refinement preflight passes unedited.
      decision: spec.md FR-008
    preserved_behavior:
    - Every worker git environment keeps the entries it has today, the scrubbed allowlist and GIT_TERMINAL_PROMPT=0 included, and env_extra still applies.
    - The gate environment and scrubbed_env are unchanged.
    - The worker's own frozen-tree git reads in factory/worker.py and factory/activities/roadmap_activities.py are unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py tests/test_worktree.py tests/test_worktree_ownership.py tests/test_118_stale_base_is_rebuilt.py tests/test_landed.py tests/test_us1_detector.py tests/test_detector_reports_removals_only.py tests/test_diff_size.py tests/test_237_qualification_pair.py tests/test_238_complete_review_input.py tests/test_198_us2_refinement_record.py tests/test_223_delta_refinement_preflight.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The same worker deploy as US1 carries this story; it needs no step of its own.'
    writes:
    - factory/git_safety.py
    - factory/workgraph/worktree.py
    - factory/workgraph/detector.py
    - factory/verify/diffcheck.py
    - factory/verify/worktree_snapshot.py
    - factory/verify/git_evidence.py
    - factory/spec/refinement.py
    - tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py
    - specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US3:
    tests:
    - path: tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
      status: new
      disposition: add
      assertion: Each of session-brief.py, wake.py, act.py and session-hook.py defines a module-level SAFE_GIT_ENV equal to the five settings and imports only the standard library; in a scratch checkout whose planted fsmonitor and post-checkout hook leave markers under plain git, git status --porcelain and git worktree add through the brief's run, the wake's run_read, act.py's run and the session hook's run succeed and leave no marker; each runner's env holds every os.environ entry and the five, and act.py's run with extra_env GIT_CONFIG_VALUE_0=true and TURN_TEST=x passes TURN_TEST=x and GIT_CONFIG_VALUE_0=false.
      decision: spec.md FR-009 and FR-010; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: act.py's runner still uses the fixed wrapper with positional argv, its cwd, stdin, timeout and extra_env entries, and the module still imports only the standard library, unedited.
      decision: spec.md FR-009 and FR-010
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: preserve
      assertion: The wake's reads and records pass unedited.
      decision: spec.md FR-009
    - path: tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief still reads its own checkout, unedited.
      decision: spec.md FR-009
    - path: tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief and the hook still run without a checkout, unedited.
      decision: spec.md FR-009
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: The session hook still records and reconciles prompts, unedited.
      decision: spec.md FR-009
    - path: tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
      status: existing
      disposition: preserve
      assertion: The scripts still ship in the package and run from it, unedited.
      decision: spec.md FR-010
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Every turn's argv and every hold pass unedited.
      decision: spec.md FR-009
    preserved_behavior:
    - Each runner's argv, cwd, stdin, timeout, env-script wrapper and error handling are unchanged.
    - act.py's extra_env entries still reach the child.
    - No operator script imports another or anything outside the standard library.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py tests/test_282_us1_a_turn_acts_through_one_script.py tests/test_280_us1_a_wake_records_the_floor.py tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py tests/test_286_us10_the_operator_scripts_ship_in_the_package.py tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The same worker deploy as US1 carries this story, since the brief and the session hook run from the deployed tree through ergane operator run and the wake and act.py from the deployed tree too; the first session start after it is the check that the brief still prints.'
    writes:
    - operator/session-brief.py
    - operator/wake.py
    - operator/act.py
    - operator/session-hook.py
    - tests/test_291_us3_the_operator_scripts_git_runs_no_planted_fsmonitor_or_hook.py
    - specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
