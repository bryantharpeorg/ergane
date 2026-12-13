# Plan: A node cannot plant git config or hooks that run outside its sandbox

## Reviewed source

Read on 2026-12-12 at `2a573a7d` on `ergane-buildout`, the tip after spec
288's mark-landed commit (#1031). This revision was reworked after cynical
review 1 (`~/ergane-ops/reviews/291-review-1.md`). Every anchor below is a
tree line at that revision. Recheck every anchor by symbol at your assignment
base; the line numbers are hints (trap 1).

## Measured facts

Facts 1 to 9 ran on tharpebox on 2026-12-12 between 9:35 and 10:05 PM.
Facts 10 to 13 come from review 1, about 10:30 PM. All ran in throwaway
repositories under the operator session's scratchpad, with git 2.53.0,
`GIT_CONFIG_NOSYSTEM=1` and a throwaway `HOME`. None touched a live
repository.

1. **A `commondir` file redirects a main repository's configuration.** In a
   repository with one commit, writing `<repo>/.git/commondir` naming another
   directory, whose `config` set `core.fsmonitor` to a command that touched a
   marker, made `git status --porcelain` run that command.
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
   `bwrap --ro-bind / / --dev /dev --proc /proc`, plus the binds FR-003 lists,
   these all exited 0 in the worktree: add and commit, `commit --amend`,
   `checkout -b` and back, stash and pop then commit, `reset --soft HEAD~1`
   then commit, `status` and `log`. Review 1 added rebase, cherry-pick, tag
   creation, notes, the reflog, `worktree list` and `prune`, and a local
   fetch. The node branch ended at the last commit. Each commit, stash, amend
   and reset also printed
   `error: Unable to create '<common>/packed-refs.lock': Read-only file system`.
   That line comes from git's automatic maintenance, which git 2.53 runs
   detached after those commands. With `maintenance.auto=false` the same
   commit printed nothing.
4. **What fails under them.** These fail, because each writes directly into
   the read-only `<common>`:
   - `git branch -D` and `git branch -m`;
   - `git tag -d`;
   - a local `git config` write;
   - `git worktree add`;
   - `git gc`, which cannot take `gc.pid.lock`.

   Nothing in the factory does any of these inside a sandbox (trap 9).
5. **Every plant fails under them.** Each of these failed and left nothing:
   appending to `<common>/config`; creating `<common>/commondir`; creating
   `<common>/hooks/post-checkout`; creating `<common>/info/attributes`;
   rewriting, deleting or renaming `<wt>/.git`; rewriting
   `<common>/worktrees/n1/commondir` and `.../gitdir`; renaming
   `<common>/worktrees/n1`; writing `<common>/packed-refs`;
   `git config core.fsmonitor x`; `git config --worktree core.fsmonitor x`; a
   hard link to a read-only path (`EXDEV`); and `unshare -Urm` with a
   read-write remount.
6. **Some writes succeed and do nothing.** `<common>/worktrees/n1/config`,
   `.../hooks/` and `.../config.worktree` can be created, because that
   directory stays writable. Git reads none of them: a linked worktree has no
   config or hooks of its own, and `config.worktree` is read only when
   `extensions.worktreeConfig` is set in `<common>/config`, which no node can
   write now. Measured: `git -C <wt> config --get core.fsmonitor` printed
   nothing after `config.worktree` set it.
7. **A nested repository's filter does run (review 1).** A node can create a
   repository inside its worktree, stage it as a submodule, and plant
   `filter.<x>.clean` in that repository's own config with `* filter=<x>` in
   its `.gitattributes`. With the two settings in the environment,
   `git status --porcelain --untracked-files=all` in the worktree and
   `git diff HEAD --stat` both ran that filter. Its planted `core.fsmonitor`
   did not run. `diff.ignoreSubmodules=dirty` at command scope stopped the
   filter until the node also wrote `.gitmodules` with `ignore = none`, which
   overrides it. Only the command-line flag `--ignore-submodules=dirty` held.
   The filter runs only when a file in the nested repository is stat-dirty, so
   a reproduction needs that condition. This spec leaves the mechanism out
   (spec, Assumptions; question 1).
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
   `tests/test_235_disk_backed_sandbox_temp.py`: 140 passed and 1 skipped,
   with the real bwrap. `test_git_plumbing_succeeds_inside_bwrap_boundary`
   commits inside the agent sandbox in a linked worktree.
10. **The worker's own git writes through a planted symbolic link (review 1).**
    Inside the new mounts, a node replaced `<common>/worktrees/n1/COMMIT_EDITMSG`
    with a symbolic link to `<common>/config`. The worker-style salvage commit
    on the host, with the two settings, then overwrote the target's config with
    the commit message, and `git -C <target> status` printed
    `fatal: bad config line 1 in file .git/config`. A planted `MERGE_MSG`
    link did the same to another file during the worker's sync merge, and
    planted links at `worktrees/n1/logs/HEAD` and
    `<common>/logs/refs/heads/<branch>` had a reflog line appended to their
    targets. The written content is the factory's, never the node's.
11. **Three plants made before the deploy survive a structural check
    (review 1).** Each was made under today's mounts, and then ran a planted
    command under the new ones:
    - a `worktrees/n1/commondir` rewritten to name a directory inside the
      worktree, holding a `config` and links to the real `objects`, `refs`
      and `logs`;
    - a whole `<wt>/.v/.git/worktrees/n1/{gitdir,commondir}` built inside the
      worktree, with the `.git` file pointing at it, which satisfies a two-way
      check;
    - a hard link from `<common>/objects/info/keep` to `<common>/config`,
      through which the node could still append to the config. Review 1
      appended `core.sshCommand`, which the worker's `git push` would run.

    Hence FR-002's `commondir` check, the declared-target check and the
    single-name check, plus step 1 of "Operator steps after landing".
12. **`git cat-file -e` consults neither fsmonitor nor hooks (review 1).** So
    refinement's `_resolve_revision`, which runs only that, is left alone.
    `diff-tree`, `diff-index`, `ls-files --others`, `status` and `diff` all
    consult fsmonitor.
13. **Nested bwrap works on this host (review 1).** So the real-bwrap tests
    run inside the builder's sandbox and inside the factory's gate.

## What already exists, and what it saves

- **The refusal path.** Both sandboxes build their argv once before anything
  starts, inside a `try` that catches `ToolchainError`
  (`factory/verify/toolchain.py:165`). The agent backend raises `AdapterError`
  (its first build is `factory/workgraph/adapter.py:844`, and the `except`
  arm follows). The gate executor returns an `ExecutionOutcome` with
  `never_started=True` (`BwrapGateExecutor.run`,
  `factory/verify/gates.py:690`). A `GitLinkError` that subclasses
  `ToolchainError` takes both paths with no new handling.
- **The post-run points.** Every agent attempt, whatever its backend and
  however it ends, passes through the `finally` of `SharedAttemptPolicy.run_attempt`
  (`factory/workgraph/adapter.py:1300`). Every gate run passes through the
  `finally` of `BwrapGateExecutor.run` (`factory/verify/gates.py:722`). Both
  run in the worker, after the sandboxed process is reaped and before control
  returns to any worker git.
- **Bind ordering.** `ordered_binds` (`factory/verify/gates.py:168`) sorts
  binds by destination depth, shallowest first, and keeps the caller's order
  for ties. A read-only `<common>` with writable children inside it, and a
  writable worktree with a read-only `.git` file inside it, come out right with
  no ordering code of their own.
- **The link.** `git worktree add` writes all three halves: the worktree's
  `.git` file and `<common>/worktrees/<name>/gitdir` and `.../commondir`.
  US1 checks them against each other rather than recording anything new.
- **The declaration.** `_invocation` (`factory/workgraph/adapter.py:1755`)
  already receives the epic's `target_repo`, so the agent sandbox can be given
  it without new plumbing.
- **The seeded configuration.** `_seed_node_home`
  (`factory/workgraph/adapter.py:1114`) writes the node home's `.gitconfig`.
  Two more lines there turn maintenance off for every git the node runs.
- **The stand-in binary.** `tests/test_142_us1_boundary_never_started.py`
  points `BWRAP_BACKEND_BINARY` at a planted file, so a refusal test reaches
  `_build_argv` on a host with no bwrap.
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
| US2 | `factory/git_safety.py` (new), `factory/workgraph/worktree.py`, `factory/workgraph/detector.py`, `factory/verify/diffcheck.py`, `factory/verify/worktree_snapshot.py`, `factory/verify/git_evidence.py`, a new test module |
| US3 | `operator/session-brief.py`, `operator/wake.py`, `operator/act.py`, `operator/session-hook.py`, a new test module |

The persona and the cap are Bryan's (question 4). Spec 289 dispatches after
this spec lands and rewrites two of US3's runners (trap 16, question 2).

## US1 design

### The shared functions

In `factory/verify/gates.py`, next to `ordered_binds`, add `GitLinkError`,
`node_git_binds` and `remove_planted_git_links`, and delete
`_resolve_target_git_dir` (`factory/verify/gates.py:1138`):

```python
class GitLinkError(ToolchainError):
    """A node worktree's `.git` link does not check out (291 US1).

    Raised while a sandbox's argv is built, so both sandboxes refuse the
    attempt by name before anything starts, as they do for a missing tool.
    """


def node_git_binds(
    worktree: Path, target_repo: Path | None = None,
) -> tuple[Path | None, list[tuple[str, str, str]]]:
    """The target's git directory and the git binds a node's sandboxes get.

    A linked worktree gets the target's `.git` read-only, with writable holes
    only where a commit writes: the object store, the refs, the reflogs and its
    own `worktrees/<name>`. Its `.git` file and the two files that link that
    directory back to it are read-only, so a node cannot point git at
    configuration anywhere else (291 US1). The link is used only when all three
    halves agree, and, given the declared target, only when it lands in that
    target's `.git` (constitution IX).

    A worktree whose `.git` is a directory keeps the binds it always had, and
    one with no `.git` gets none.
    """
```

`node_git_binds`, in this order:

1. `git_file = worktree / ".git"`. If `git_file.is_symlink()`, raise
   `GitLinkError(f"{worktree}: its .git is a symbolic link")`.
2. If `git_file` does not exist, return `(None, [])`.
3. If it is a directory, return `(resolved, [("--bind", resolved, resolved)])`,
   with `resolved = git_file.resolve()` as a string in the bind. That is
   today's directory case (FR-004).
4. Read the file. Read every file in this function with
   `read_text(encoding="utf-8")`, and turn `OSError` or `UnicodeError` into
   `GitLinkError` naming the worktree, the file and the error. The stripped
   text must be one line starting `gitdir: `. Otherwise raise
   `GitLinkError(f"{worktree}: its .git file is not one gitdir line")`.
5. `own = (worktree / raw).resolve()`, where `raw` is the text after
   `gitdir: `. Joining keeps an absolute path absolute and resolves a relative
   one against the worktree, which is how git reads a link written with
   `worktree.useRelativePaths`. `common = own.parent.parent`.
6. Require `own.parent.name == "worktrees"`, `common.name == ".git"` and
   `own.is_dir()`. Otherwise raise `GitLinkError(f"{worktree}: its .git file
   names {own}, which is not a .git/worktrees/<name> directory")`.
7. Read `own / "gitdir"`, and resolve its stripped text against `own`. It
   must equal `git_file.resolve()`. Otherwise raise
   `GitLinkError(f"{worktree}: {own}/gitdir does not link back to it")`.
8. Read `own / "commondir"`, and resolve its stripped text against `own`. It
   must equal `common`. Otherwise raise
   `GitLinkError(f"{worktree}: {own}/commondir does not name {common}")`.
9. If `target_repo` is given, `common` must equal `(target_repo / ".git").resolve()`.
   Otherwise raise
   `GitLinkError(f"{worktree}: its .git links into {common}, not the declared target {target_repo}")`.
10. Each of `common / "config"`, every regular file directly in
    `common / "hooks"`, `own / "commondir"`, `own / "gitdir"` and `git_file`
    must have `os.lstat(path).st_nlink == 1`. Otherwise raise
    `GitLinkError(f"{worktree}: {path} has another name")` (measured fact 11).
11. `(common / "logs").mkdir(exist_ok=True)`. bwrap cannot bind a source that
    does not exist (trap 6).
12. Call `remove_planted_git_links(worktree)`.
13. Return `common` and these binds, each path a string:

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

`remove_planted_git_links(worktree) -> list[Path]`:

```python
def remove_planted_git_links(worktree: Path) -> list[Path]:
    """Remove the symbolic links a node left where the worker's git writes (291 US1).

    Git writes `COMMIT_EDITMSG`, `MERGE_MSG` and every reflog by opening them
    in place, so a link a node planted there makes the worker's own git write
    to whatever it names. Git never makes a symbolic link in these paths
    itself, so each one found is removed and logged. Regular files are never
    touched, and a worktree whose link does not check out is left to
    `node_git_binds` to refuse.
    """
```

1. If `worktree / ".git"` is not a regular file, or its link fails step 4 to
   8 above, return `[]`. Share the parsing with `node_git_binds` through one
   private helper, so the two cannot disagree.
2. Walk `own`, `common / "refs"` and `common / "logs"` with
   `os.walk(top, followlinks=False)`. For every name in each walk's
   directories and files, `os.lstat` it. When it is a symbolic link, unlink
   it, append it to the result and `logger.warning` the path (trap 17).
3. Return the removed paths.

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
  its comment to say what the binds now are and why the gate passes no target
  (spec, Assumptions). In `BwrapGateExecutor.run`'s `finally`
  (`factory/verify/gates.py:722`), call
  `remove_planted_git_links(Path(invocation.cwd))` after the process is
  reaped, inside a `try` that logs and swallows `OSError`, so a failed
  removal never hides the gate's outcome.
- **Agent sandbox.** Add `target_repo: Path | None = None` as the last field of
  `AgentInvocation`, and set it in both branches of `_invocation`
  (`factory/workgraph/adapter.py:1755`) from its `target_repo` parameter. In
  `BwrapBackend._build_argv` (`factory/workgraph/adapter.py:591`), replace
  `target_git_dir = self._resolve_target_git_dir(worktree)`
  (`factory/workgraph/adapter.py:601`) with:

  ```python
  if (worktree / ".git").is_file() and invocation.target_repo is None:
      raise GitLinkError(f"{worktree}: no declared target repository for its .git link")
  target_git_dir, git_binds = node_git_binds(worktree, invocation.target_repo)
  ```

  In the "Git plumbing" block (`factory/workgraph/adapter.py:667`), keep the
  working-tree line with its own skip rule `(worktree.parent, home)`, and
  replace the `--bind` of `target_git_dir` with `binds.extend(git_binds)`.
  Delete `BwrapBackend._resolve_target_git_dir`
  (`factory/workgraph/adapter.py:783`). Import `GitLinkError`,
  `node_git_binds` and `remove_planted_git_links` from `factory.verify.gates`
  beside the names this module already imports from it.
- **After every attempt.** In `SharedAttemptPolicy.run_attempt`'s `finally`
  (`factory/workgraph/adapter.py:1300`), call
  `remove_planted_git_links(Path(context.worktree_path))`, with the same
  log-and-swallow `try`. `AttemptContext.worktree_path`
  (`factory/workgraph/models.py:537`) names the worktree.
- **Maintenance off.** In `_seed_node_home` (`factory/workgraph/adapter.py:1114`),
  append `"[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"` to the config
  it writes, and say why in its docstring (measured fact 3).

The first argv build in each sandbox's spawn path is the one that raises, and
it is already inside the `try` that catches `ToolchainError` (trap 8).

### Tests

`tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py`.
Every scratch repository sets `maintenance.auto false` (trap 13).

- **Function level, no bwrap needed** (S1, S4, S5, S6, S7). Build a target with
  `git init` and one commit under `tmp_path`, and a linked worktree at
  `tmp_path/rt/worktrees/<epic>/<node>` with `git worktree add`.
  - Assert `node_git_binds(worktree, target)` returns the target's `.git` and
    exactly the eight binds above.
  - Assert it raises `GitLinkError` for each of these: a `.git` file rewritten
    to `gitdir: <tmp_path>/home/.config/ergane/x`, where that directory exists
    (measured fact 8); a `gitdir` that names another worktree's `.git`; a
    `commondir` that names a directory inside the worktree; a fake
    `<wt>/.v/.git/worktrees/<node>/{gitdir,commondir}` with the `.git` file
    pointing at it, given the real target; the real link given another
    repository as the target; a hard link from `objects/info/keep` to
    `config`; two lines; no `gitdir: ` prefix; bytes that are not UTF-8; a
    symlinked `.git`; and a missing `commondir`.
  - Assert a worktree whose `.git` is a directory gets exactly
    `[("--bind", <its .git>, <its .git>)]`, and one with no `.git` gets
    `(None, [])`.
  - Remove `<common>/logs`, call the function, and assert the directory exists
    again and its bind is present.
  - Plant symbolic links at `own/COMMIT_EDITMSG` (to a scratch file),
    `own/logs/HEAD` and `<common>/logs/refs/heads/<branch>`, and a regular
    file `own/MERGE_MSG`. `remove_planted_git_links` returns exactly the three
    links, removes them, leaves the regular file and each link's target
    unchanged, and logs each path (`caplog`).
- **Both argv builders and both refusals, no bwrap needed** (S1, S4). Point
  `BWRAP_BACKEND_BINARY` in both `factory.verify.gates` and
  `factory.workgraph.adapter` at a planted file, as
  `tests/test_142_us1_boundary_never_started.py` does (trap 19).
  - Build the gate sandbox's argv with
    `BwrapGateExecutor()._build_argv(GateInvocation(...))`, and the agent
    sandbox's argv the way `tests/test_164_us2_sandbox_launch.py` builds one,
    with `target_repo` set. Assert each contains the eight binds as
    `ordered_binds` emits them, and no `--bind` whose destination is `<common>`
    itself.
  - With a rewritten link, assert the gate's `run` returns
    `never_started=True` and its output names the worktree and the link
    reason.
  - Assert an agent attempt with a rewritten link, and one with
    `target_repo=None`, each raise `AdapterError` naming the worktree, before
    any process starts: patch `asyncio.create_subprocess_exec` to fail the
    test if it is called.
- **After the run** (S7). With the gate's `subprocess.Popen` patched to a
  process that exits at once, plant a link and call `BwrapGateExecutor().run`;
  the link is gone afterwards. Do the same through an agent attempt with the
  host backend or the stub, and assert the link is gone after `run_attempt`
  returns.
- **Real bwrap** (S2, S3, S7), each test guarded by a copy of
  `tests/test_us3_boundary.py`'s `_bwrap_available` check (trap 4). For the
  agent sandbox, reuse that module's target repository, worktree and
  stub-agent scripting, which `test_git_plumbing_succeeds_inside_bwrap_boundary`
  uses. Import them, and import its autouse fixture `_stub_on_path` and
  `tests/test_235_disk_backed_sandbox_temp.py`'s autouse `disk_state` by name,
  since an autouse fixture applies only where it is imported. Script the stub:
  - run measured fact 3's operations, then the five plants of US1-S2, each
    printing `ok:<name>` or `refused:<name>`;
  - plant a link at `own/COMMIT_EDITMSG` last.

  Assert every operation printed `ok`, no output line starts `error:`, every
  plant printed `refused`, and the node branch's tip in the target is the
  stub's last commit. On the host, assert none of the planted files exists,
  the `.git` file and both link files are byte-identical, and the
  `COMMIT_EDITMSG` link is gone. For the gate sandbox, run one
  `BwrapGateExecutor().run` whose command attempts the same five writes and
  prints the same markers, and assert the same.

Existing tests are preserved as the Refinement Record lists.
`tests/test_us3_boundary.py`'s plumbing test proves that today's in-sandbox
commits still work under the narrower mounts (trap 7).

## US2 design

### The module

`factory/git_safety.py`:

```python
"""The git settings every worker-side git call carries (spec 291).

Command scope outranks every configuration file, so a `core.fsmonitor` or a
hook planted in a target clone or a node worktree does not run when the worker
runs git there. Git reads these variables as command-scope configuration, as
it reads `-c`, since 2.31. They replace any `GIT_CONFIG_*` entries the
caller's environment held.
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

At `2a573a7d` those are every git process the five modules start: an AST scan
found eight list literals beginning `"git"` in `worktree.py` and one in each of
the other four, and each sits in a function in the table. `landed.py`,
`factory_yaml.py`, `agent_activities.py`, `verify_activities.py`,
`preflight.py` and the roadmap's checkout run git through `worktree._git`.
Update each helper's docstring sentence about its environment where it has one.

Three git calls in the worker are deliberately left alone. `factory/worker.py`
and `factory/activities/roadmap_activities.py` each run `git rev-parse` in the
worker's deployment tree, a linked worktree of the operator checkout that no
node targets, and `rev-parse` consults neither fsmonitor nor hooks.
`factory/spec/refinement.py`'s `_resolve_revision` runs only `cat-file -e`
(measured fact 12).

### Tests

`tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py`:

- A fixture builds a scratch target with one commit under `tmp_path`, with
  `maintenance.auto false` (trap 13), and an `origin` remote: a bare
  repository beside it, created with `git init --bare` and pushed to, since
  `tests/target_repo.py` builds none. It plants `core.fsmonitor` as
  `touch <markers>/fsmonitor; false` with `git config`, and writes executable
  `.git/hooks/post-checkout`, `pre-commit` and `post-commit` hooks, each
  touching its own marker. A control test runs plain `git status --porcelain`
  and `git worktree add` in a second copy and asserts the `fsmonitor` and
  `post-checkout` markers appear, so the plants are live (trap 13).
- S1: `safe_git_env()` equals the five entries exactly, and two calls return
  distinct objects.
- S2: `worktree.ensure` prepares a node worktree in the planted target under a
  `tmp_path` factory root. Then call `_is_dirty`, `_git` (`status`),
  `_git_bytes` (`diff`), `_has_commit`, `_is_ancestor`, `_commits_behind`,
  `_branch_exists`, `_has_remote` and `_repo_identity` against it, make a
  change, and call `worktree.salvage`. The marker folder is empty.
- S3: diffcheck's `_git` (`status --porcelain`), worktree_snapshot's `_git`,
  the detector's `_git` and git_evidence's `_git` each run in the planted
  worktree or target. The marker folder is empty.
- S4: an AST pass over the five modules finds every `subprocess` call whose
  first argument is a list literal starting with `"git"`, and asserts each
  passes `env=`. For each such call, it follows the `env=` value to the
  expression that builds it (inline, or the enclosing function's assignment
  to that name, or `_git_env`'s return in the detector) and asserts the
  expression's right-most operand is a call to `safe_git_env`. For a `|` chain
  that is the right operand of the outermost `BinOp`; for a dict display it is
  the last `**` entry.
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

All four scripts already import `os`. Each runner also sends `gh`, `temporal`
and the env-script wrapper through the same call. The five names change
nothing for those, and a git command that they or `ergane` start inherits the
settings. Two consequences of `core.hooksPath=/dev/null` reach further than
the brief's own reads, and both are intended:
- a `git push` that a granted queued row runs through `act.py`'s `run` skips
  the repository's `scripts/hooks/pre-push` gate;
- the worker's own push skips a target's Git LFS `pre-push` upload.

No live target uses Git LFS or a hook today (checked by review 1), and
`~/code/ergane` sets no `core.hooksPath`.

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
- S2: a scratch checkout with US2's plants live, its control test included,
  and `maintenance.auto false`. Run `["git", "status", "--porcelain"]` and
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
  `systemd-run` argv, `factory/cli/operator_hooks.py`,
  `factory/spec/refinement.py`, and the two deployment-tree reads above.
- The host backend (`HostAgentBackend`), which runs an agent with no sandbox
  by the operator's explicit choice. Only the link removal after an attempt
  reaches it.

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
   - every `<common>/worktrees/*/commondir` resolving to its own `<common>`;
   - `find <common> -maxdepth 2 -type f -links +1` printing nothing;
   - `find <common>/worktrees <common>/refs <common>/logs -type l` printing
     nothing;
   - each live node worktree's link passing FR-002, against its own target
     clone.

   Report anything found to Bryan before deploying. The 2026-12-12 check
   covered only the first two, on two clones.
2. **Deploy the worker** at the landing tip, with no attempt in flight. The
   brief and the session hook run from the deployed tree through
   `ergane operator run`, and the wake and `act.py` from the deployed tree too,
   so this one deploy carries all three stories.
3. **The first node attempt after the deploy is the live proof.** It commits
   quietly and lands, or it is refused with `AdapterError` naming its
   worktree's link, which step 1 should have caught.
4. **Mark the spec landed** under `mark_spec_landed`. Its pull request names
   the three findings `fixes:` resolves.
5. **Before 289 is dispatched,** amend 289's trio as question 2 says.

## Named traps

1. **Recheck every anchor by symbol at your base.** Spec 289 lands after this
   one, and nothing else is expected to move these files, but a line number is
   only a hint.
2. **Run no `ergane`, `claude`, `codex` or `temporal` command**, not even
   `--help`. The tests need none.
3. **Use the temp-folder recipe.** Each story's development command already
   carries it. Do not run the suite with the default temp folder.
4. **Real-bwrap tests skip when bwrap cannot run.** Guard each one the way
   `tests/test_us3_boundary.py` guards its own. Keep every function-level,
   argv-level and refusal test free of bwrap, so the hosted runner proves what
   it can (FR-014).
5. **Let `ordered_binds` order the binds.** Do not hand-order or dedupe
   them. Ties keep the caller's order, and no two of the eight binds share a
   destination.
6. **bwrap binds only sources that exist.** The function creates
   `<common>/logs`, and the link check requires `own/commondir` and
   `own/gitdir`. Add no bind whose source can be absent.
7. **Do not touch the `.git` directory case.** FR-004 keeps it as it is, and
   so does its read-only bind of the worktree in the agent sandbox. Every
   factory node and every gate runs in a linked worktree, and a node can no
   longer turn its `.git` file into a directory or a link.
8. **Change no `except` clause.** `GitLinkError` subclasses `ToolchainError`,
   which both spawn paths already catch around their first argv build.
9. **Do not "fix" measured fact 4** by binding `packed-refs` or `<common>`
   writable. A file git replaces by rename cannot be bound, and `<common>`
   writable is the hole. No test may run one of those operations inside a
   sandbox.
10. **The five settings go last.** In every environment US2 and US3 change,
    `safe_git_env()` or `SAFE_GIT_ENV` is the last entry merged, after
    `env_extra`, `extra_env` and the index entries.
11. **Four copies, on purpose.** Each operator script defines `SAFE_GIT_ENV`
    itself and imports only the standard library
    (`test_module_imports_only_standard_library_and_loads_wake_only_lazily`
    and its peers check this). Do not add a shared module under `operator/`.
12. **Rename no test, and edit no existing test.** The Refinement Record
    preserves every existing module it names, unedited.
13. **Prove each plant is live, and keep maintenance quiet.** Every planted
    test has a control that shows plain git running the plant. Build the
    scratch repositories with `GIT_CONFIG_NOSYSTEM=1`, a `tmp_path` `HOME`
    and `maintenance.auto false`. Otherwise the host's own configuration adds
    or removes a plant, and a commit spawns a detached `git maintenance run`
    that races the test's cleanup.
14. **Keep each evidence file to about 4 KB**: the failing-first summary, the
    green summary and `git status --short`.
15. **Do not edit `docs/decisions.md` or `.specify/memory/constitution.md`.**
    This spec changes no recorded decision.
16. **Spec 289 rewrites the brief's and `act.py`'s runners after you.** Its
    draft gives both a `fixed_env` argument, says the brief's `run` "without
    it passes no `env`", and says `act.py`'s fixed environment is "exactly
    that mapping". That contradicts FR-012 once this spec lands. Build FR-012
    as written. The Operator amends 289 before it dispatches (question 2).
    Nothing in this story waits on that.
17. **Remove only symbolic links, and never follow one.** Walk with
    `followlinks=False`, test with `os.lstat`, unlink only what is a link, and
    never touch a regular file or a directory.
18. **A parent's `GIT_CONFIG_*` is replaced on purpose.** Do not merge the
    five into a count a parent already set; nothing on the worker host sets
    one.
19. **Stand in for bwrap in refusal tests.** Both `BwrapGateExecutor.run` and
    `BwrapBackend`'s launch check for the binary before they build an argv.
    On the hosted runner, which has none, a refusal test that does not point
    `BWRAP_BACKEND_BINARY` at a planted file fails for the wrong reason.

## Bryan's answers (2026-12-12)

- **"Yes", at 10:11 PM, to filing the link finding** that measured fact 8
  shows and adding it to `fixes:`. It is filed as
  `hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file`
  (critical). US1 closes it.

## Open questions for Bryan

1. **File the nested-repository finding?** Measured fact 7 is a defect this
   spec leaves out: a repository a node makes inside its worktree, staged as a
   submodule, can run its own planted filter in the worker's `git status`,
   `git diff` and `git add`, outside the sandbox. No command-scope setting
   stops it. Recommended: file it as critical, as
   `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`,
   with a follow-up spec that runs the worker's own git in a node worktree
   inside a sandbox, or refuses a worktree that holds a submodule.
2. **Amend 289 before it dispatches?** Recommended: yes, in two places, by a
   pull request after this spec lands:
   - 289's US6-S2 and FR-024 say the brief's `run` passes no `env` without
     `fixed_env`; they should say it passes the parent's environment plus
     `SAFE_GIT_ENV`;
   - 289's `fixed_env`, which it says is "exactly that mapping", should be
     that mapping plus `SAFE_GIT_ENV`.
3. **Accept measured fact 4?** Recommended: yes. Nothing in the factory runs
   those operations inside a sandbox, and a builder that tries sees git's own
   read-only error.
4. **Who builds, at what cap?** The three stories are independent.
   Recommended: the default `implementer` (Sol) at cap 3, or cap 2 to match
   286's run.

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
      assertion: For a linked worktree of its declared target node_git_binds returns the target's .git and exactly the eight binds of plan US1 design; it raises GitLinkError for a .git file naming <tmp>/home/.config/ergane/x, a gitdir naming another worktree, a commondir naming a directory in the worktree, a fake .git/worktrees structure inside the worktree given the real target, the real link given another target, a hard link to config, two lines, no gitdir prefix, non-UTF-8 bytes, a symlinked .git and a missing commondir; a .git directory gets one --bind of itself and no .git gets (None, []); a missing <common>/logs is created and bound; remove_planted_git_links removes exactly the planted links under own, refs and logs, logs each, and leaves regular files and link targets unchanged; with a stand-in bwrap binary the gate and agent argv each carry the eight binds in ordered_binds order and no writable bind of <common>, a refused link gives the gate never_started naming the worktree and reason, and a refused link or a missing target gives the agent AdapterError with no process started; a link planted before a gate run or an agent attempt is gone after it; with bwrap, the agent stub's commit, amend, branch and back, stash and pop, soft reset, status and log succeed with no error line and its last commit is the node branch tip, the five plants of US1-S2 fail from the agent and from a gate, leaving no planted file and the .git file and both link files byte-identical, and a COMMIT_EDITMSG link the stub plants is gone after the attempt.
      decision: spec.md FR-001 to FR-009 and FR-014; Bryan 2026-12-12 7:22 PM, '6. A', and 10:11 PM, 'Yes'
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
      assertion: Gates behind the boundary still run, unedited.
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
      assertion: Every adapter test passes unedited, the seeded .gitconfig still naming the salvage author and email.
      decision: spec.md FR-001 and FR-009
    - path: tests/test_155_us1_codex_gateway.py
      status: existing
      disposition: preserve
      assertion: The seeded node .gitconfig still names the salvage author and email, unedited.
      decision: spec.md FR-009
    - path: tests/test_config.py
      status: existing
      disposition: preserve
      assertion: The Antigravity home still receives only the seeded .gitconfig, naming Ergane Factory, unedited.
      decision: spec.md FR-009
    - path: tests/test_164_us2_sandbox_launch.py
      status: existing
      disposition: preserve
      assertion: The sandbox launch tests pass unedited.
      decision: spec.md FR-005 and FR-007
    - path: tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py
      status: existing
      disposition: preserve
      assertion: The agent's mount set still carries everything the gate's does, unedited.
      decision: spec.md FR-001
    - path: tests/test_235_disk_backed_sandbox_temp.py
      status: existing
      disposition: preserve
      assertion: Real attempts and gates still release their fixtures, unedited.
      decision: spec.md FR-005 and FR-008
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
    - A worktree whose .git is a directory and not a link, and one with no .git, get exactly the binds they get today.
    - The target working tree's read-only bind and its skip rule are each sandbox's own and unchanged.
    - A refused attempt is named, through the existing ToolchainError paths.
    - The seeded .gitconfig still carries the salvage identity.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us1_a_nodes_sandboxes_write_only_the_git_paths_a_commit_needs.py tests/test_us3_boundary.py tests/test_us4_boundary.py tests/test_us5_gates.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_gates.py tests/test_adapter.py tests/test_155_us1_codex_gateway.py tests/test_config.py tests/test_164_us2_sandbox_launch.py tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py tests/test_235_disk_backed_sandbox_temp.py tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_142_us1_boundary_never_started.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, each host step on Bryan''s yes (plan, Operator steps after landing). Before the deploy, a read-only check of every target clone and every live node worktree for the plan''s configuration keys, non-sample hooks, a commondir file in a main .git, every worktrees/*/commondir, hard links, symbolic links under worktrees, refs and logs, and each worktree''s link against its own target clone, reported to Bryan. One worker deploy at the landing tip with no attempt in flight carries all three stories. The first node attempt after it commits quietly and lands, or is refused naming its link.'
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
      assertion: safe_git_env() returns exactly GIT_CONFIG_COUNT=2, GIT_CONFIG_KEY_0=core.fsmonitor, GIT_CONFIG_VALUE_0=false, GIT_CONFIG_KEY_1=core.hooksPath and GIT_CONFIG_VALUE_1=/dev/null, a new dict each call; in a scratch target with an origin whose planted fsmonitor and post-checkout, pre-commit and post-commit hooks leave markers under plain git, worktree.ensure, _is_dirty, _git, _git_bytes, _has_commit, _is_ancestor, _commits_behind, _branch_exists, _has_remote, _repo_identity and worktree.salvage, then diffcheck's _git, worktree_snapshot's _git, the detector's _git and git_evidence's _git leave no marker; every subprocess call in the five modules whose argv list starts with git passes env=, and the expression building each environment has a safe_git_env() call as its right-most operand; _git with env_extra GIT_CONFIG_VALUE_0=true and X_TEST=1 passes X_TEST, GIT_TERMINAL_PROMPT=0 and GIT_CONFIG_VALUE_0=false and nothing outside the scrubbed allowlist, the extras and the five.
      decision: spec.md FR-010 and FR-011; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: Every worktree test passes unedited.
      decision: spec.md FR-011
    - path: tests/test_worktree_ownership.py
      status: existing
      disposition: preserve
      assertion: Worktree ownership checks pass unedited.
      decision: spec.md FR-011
    - path: tests/test_118_stale_base_is_rebuilt.py
      status: existing
      disposition: preserve
      assertion: A stale base is still rebuilt, unedited.
      decision: spec.md FR-011
    - path: tests/test_landed.py
      status: existing
      disposition: preserve
      assertion: The landed reader still reads through worktree._git, unedited.
      decision: spec.md FR-011
    - path: tests/test_us1_detector.py
      status: existing
      disposition: preserve
      assertion: The detector's git reads pass unedited.
      decision: spec.md FR-011
    - path: tests/test_detector_reports_removals_only.py
      status: existing
      disposition: preserve
      assertion: The detector still reports removals only, unedited.
      decision: spec.md FR-011
    - path: tests/test_diff_size.py
      status: existing
      disposition: preserve
      assertion: diffcheck's measurements pass unedited.
      decision: spec.md FR-011
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: diffcheck's status and diff reads pass unedited.
      decision: spec.md FR-011
    - path: tests/test_237_qualification_pair.py
      status: existing
      disposition: preserve
      assertion: The worktree snapshot and git evidence reads pass unedited.
      decision: spec.md FR-011
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: git_evidence's capture passes unedited.
      decision: spec.md FR-011
    preserved_behavior:
    - Every worker git environment keeps the entries it has today, the scrubbed allowlist and GIT_TERMINAL_PROMPT=0 included, and env_extra still applies.
    - The gate environment and scrubbed_env are unchanged.
    - The deployment-tree git reads in factory/worker.py and factory/activities/roadmap_activities.py, and refinement's cat-file check, are unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py tests/test_worktree.py tests/test_worktree_ownership.py tests/test_118_stale_base_is_rebuilt.py tests/test_landed.py tests/test_us1_detector.py tests/test_detector_reports_removals_only.py tests/test_diff_size.py tests/test_diffcheck.py tests/test_237_qualification_pair.py tests/test_238_complete_review_input.py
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
      decision: spec.md FR-012 and FR-013; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: act.py's runner still uses the fixed wrapper with positional argv, its cwd, stdin, timeout and extra_env entries, and the module still imports only the standard library, unedited.
      decision: spec.md FR-012 and FR-013
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: preserve
      assertion: The wake's reads and records pass unedited.
      decision: spec.md FR-012
    - path: tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief still reads its own checkout, unedited.
      decision: spec.md FR-012
    - path: tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief and the hook still run without a checkout, unedited.
      decision: spec.md FR-012
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: The session hook still records and reconciles prompts, unedited.
      decision: spec.md FR-012
    - path: tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
      status: existing
      disposition: preserve
      assertion: The scripts still ship in the package and run from it, unedited.
      decision: spec.md FR-013
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Every turn's argv and every hold pass unedited.
      decision: spec.md FR-012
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
      - 'release owner: Operator. The same worker deploy as US1 carries this story, since the brief and the session hook run from the deployed tree through ergane operator run and the wake and act.py from the deployed tree too; the first session start after it is the check that the brief still prints. Before 289 dispatches, 289''s trio is amended as plan question 2 says.'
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
