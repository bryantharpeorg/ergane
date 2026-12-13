# Plan: A node cannot plant git config or hooks that run outside its sandbox

## Reviewed source

Read on 2026-12-12 at `2a573a7d` on `ergane-buildout`, the tip after spec
288's mark-landed commit (#1031). This revision was reworked after cynical
reviews 1 to 10 (`~/ergane-ops/reviews/291-review-1.md` to
`291-review-10.md`). Every anchor below is a tree line at that revision.
Recheck every anchor by symbol at your assignment base; the line numbers are
hints (trap 1).

## Measured facts

All ran on tharpebox on 2026-12-12 and 2026-12-13, in throwaway
repositories under the operator session's scratchpad, with git 2.53.0, bwrap 0.11.1, kernel
7.0.0-43, `GIT_CONFIG_NOSYSTEM=1` and a throwaway `HOME`. None touched a live
repository. "Review 1" to "review 10" mark facts those reviews measured;
the rest are the drafting session's.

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
3. **A read-only `.git` breaks ordinary git work (review 2).** With the
   target's `.git` read-only and only `objects`, `refs`, `logs` and the
   node's `worktrees/<name>` writable, every commit, checkout, stash and reset
   still exited 0 but printed an error about `<common>/packed-refs.lock`.
   That comes from git deleting the `AUTO_MERGE` pseudoref, which takes that
   lock (strace), and `maintenance.auto=false` does not stop it.
   `rebase --abort`, `cherry-pick --abort`, `revert --abort`, `--quit` and
   `reset --hard` exited 0 but left `CHERRY_PICK_HEAD`, `REVERT_HEAD` or
   `REBASE_HEAD` behind, so `git switch` then refused.
4. **A temporary overlay keeps it clean (drafting session, 11:50 PM, and
   review 2).** These mounts, in this order:
   - `--ro-bind / /`;
   - the worktree read-write and its `.git` file read-only;
   - `--overlay-src <common> --tmp-overlay <common>`;
   - `<common>/objects`, `refs` and `logs` and `<common>/worktrees/n1`
     read-write;
   - that directory's `commondir` and `gitdir` read-only.

   With them, each of these exited 0 with no output: add and commit,
   `commit --amend`, `checkout -b` and back, stash and pop, commit,
   `reset --soft HEAD~1` and commit. Review 2 found aborts complete under the
   same mounts. Inside the sandbox, `git config core.fsmonitor ...`, writing
   `<common>/commondir` and writing `<common>/hooks/post-checkout` all
   succeeded. After the sandbox exited, `git -C <target> config --get
   core.fsmonitor` printed nothing, and neither file existed. Rewriting
   `<common>/worktrees/n1/commondir` or the worktree's `.git` failed. The
   node's commits were on its branch in the target, and a branch it created
   persisted. Review 2 found the overlay also works inside another bwrap, as
   it must for a builder that runs its own gate.
5. **What the overlay does not keep.** A change git makes directly in
   `<common>` lands in the overlay and is discarded. So a node's deletion or
   rename of a ref that sits in `packed-refs` does not persist. A loose ref's
   deletion persists, because `refs` is real.
6. **`config.worktree` is live on both live clones (review 3).**
   `<common>/worktrees/n1/config` and `.../hooks/` can be created, because
   that directory is real and writable, and git reads neither. Git does read
   `.../config.worktree` when `extensions.worktreeConfig` is set in
   `<common>/config`, and `git -C ~/code/plate-solver config --get
   extensions.worktreeConfig` and the same for `~/code/ergane` both print
   `true`. With a node-written `config.worktree` setting a clean filter and
   the extension set, the worker's own `_is_dirty`, with US2's settings, ran
   the filter on the host, and plain git in that worktree also ran its
   fsmonitor. An empty, read-only regular file bound over `config.worktree`
   made the node's write fail while its commit succeeded. Binding `/dev/null`
   there instead broke git inside the sandbox.
7. **A nested repository's filter does run (review 1).** A node can create a
   repository inside its worktree, stage it as a submodule, and plant
   `filter.<x>.clean` in that repository's own config with `* filter=<x>` in
   its `.gitattributes`. With the two settings in the environment,
   `git status --porcelain --untracked-files=all` in the worktree and
   `git diff HEAD --stat` both ran that filter. Its planted `core.fsmonitor`
   did not run. `diff.ignoreSubmodules=dirty` at command scope stopped the
   filter until the node also wrote `.gitmodules` with `ignore = none`, which
   overrides it. The command-line flag `--ignore-submodules=dirty` held for
   `status` and `diff`; `git add` has no such flag. The filter runs only when
   a file in the nested repository is stat-dirty. Filed as
   `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`.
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
    Inside the sandbox, a node replaced `<common>/worktrees/n1/COMMIT_EDITMSG`
    with a symbolic link to `<common>/config`. The worker-style salvage commit
    on the host, with the two settings, then overwrote the target's config with
    the commit message, and `git -C <target> status` printed
    `fatal: bad config line 1 in file .git/config`. Links planted at
    `MERGE_MSG`, `worktrees/n1/logs/HEAD` and
    `<common>/logs/refs/heads/<branch>` were written through the same way.
11. **Shared paths are written through by others too (review 2).** A link one
    node plants in `<common>/logs/refs/heads/<another node's branch>` or
    `<common>/logs/HEAD` was appended to by that other node's salvage, by an
    operator commit in the main worktree, and by a worker-style fetch. A
    dangling link made `git branch` create the file it named. A link at
    `<common>/objects/<xx>` made a salvage `git add -A` write a loose object
    into the folder it named. In every case the text written was the
    factory's or the operator's.
12. **Plants made before the deploy pass a structural check (reviews 1 and
    2).** Each was made under today's mounts, and each then ran a planted
    command or wrote the real config under the new ones:
    - a `worktrees/n1/commondir` rewritten to name a directory inside the
      worktree;
    - a whole `<wt>/.v/.git/worktrees/n1/{gitdir,commondir}` built inside the
      worktree, with the `.git` file pointing at it;
    - a hard link from `<common>/objects/info/keep` to `<common>/config`;
    - `<common>/config` and `<common>/hooks` replaced by symbolic links into
      `<common>/objects/`, which pass a single-name check.

    Hence FR-002's `commondir`, declared-target, single-name and
    symbolic-link checks, and step 2 of "Operator steps after landing".
13. **Node-written history metadata changes the worker's diff (reviews 2 and
    3).** A replace ref a node writes from inside its sandbox makes the
    worker's later diff show the replacement. A commit-graph file it writes
    into the real object store made the worker's diff show no change at all.
    `GIT_NO_REPLACE_OBJECTS=1` stops the first and not the second, and
    `<common>/info/grafts`, which a node could plant before the deploy, is
    honoured even under it. This spec leaves the class out (question 3).
14. **`git cat-file -e` consults neither fsmonitor nor hooks (review 1).** So
    refinement's `_resolve_revision`, which runs only that, is left alone.
    `diff-tree`, `diff-index`, `ls-files --others`, `status` and `diff` all
    consult fsmonitor.
15. **The overlay loses loose refs to git's own packing (review 3).** Inside
    the sandbox, a commit's automatic maintenance ran
    `git pack-refs --all --prune`: the new `packed-refs` went into the
    throwaway layer and the loose files left the real `refs`, so after exit
    the target held no refs at all, `main` included. On git 2.53 this needs
    gc's loose-object threshold; plate-solver's clone sat at 23 of the 28 that
    trigger it, with 356 loose refs. Under the geometric maintenance strategy
    it fired on any commit once more than about 16 refs were loose. The other
    way round, a host `pack-refs` while a node's sandbox ran left the node
    reading its branch at an old value, and its next commit dropped its
    earlier commits, or became a root commit when the branch had never been
    packed. With `maintenance.auto=false` and `gc.auto=0` at command scope in
    the sandbox, all 33 refs survived the same commit.
16. **A configuration denylist misses commands (review 3).** A
    `<common>/config` with `protocol.ext.allow=always` and
    `url."ext::<script> %G".insteadOf=https://github.com/` passed a
    `--get-regexp` over the earlier key list, and a worker-style
    `git fetch --quiet origin` with US2's settings ran the script. So step 2
    of "Operator steps after landing" compares against the keys a clone is
    expected to hold.
17. **A read-only `packed-refs` stops every ref packing (review 4).** With
    `<common>/packed-refs` bound read-only over the overlay, a `git gc` inside
    the sandbox exited 0 and all 33 refs survived, and `git pack-refs --all`
    exited 128. Without the bind, the same `git gc` exited 0 and left 0 refs.
    Every US1-S2 operation still exited 0 with no output under the bind.
18. **Git 2.53's defaults rarely pack (review 4).** Thirty loose branches did
    not trigger packing on a commit with git's default maintenance strategy.
    With `maintenance.strategy geometric` in the clone's config, the same
    commit packed them all away under the old mounts and left them all with
    the protection in place.
19. **A host packing under a running node (review 4).** A host
    `git pack-refs --all` while a node's sandbox ran left the node's `HEAD`
    unborn inside it; its next commit had no parent, and its earlier commit
    was dropped from its branch.
20. **`git worktree add` copies the main worktree's `config.worktree`
    (review 4).** Every new linked worktree got a copy, which this spec's
    link check would then refuse. Neither live clone has one today.
21. **A FIFO passes a regular-file-blind check (review 4).** A FIFO planted at
    `<own>/config.worktree` passed a check that tested only its size and
    links, and host git in that worktree then hung until killed.
22. **Submodule git directories live in the node's metadata (review 4).** For
    a linked worktree, git keeps a submodule's git directory under
    `<common>/worktrees/<name>/modules/`, which the node can write.
23. **FIFOs and races in the check and the sweep (review 5).** A FIFO at
    `own/gitdir`, `own/commondir` or the worktree's `.git` hung a check that
    opened the file (killed by a timeout), and a FIFO `config` passed a check
    that did not test it. A sweep run against a live commit loop raised
    `FileNotFoundError` on a vanishing `tmp_obj_*` in 3 of 300 runs.
24. **Reftable and an empty `packed-refs` (review 5).** In a clone whose refs
    are in reftable format, a node's commit inside the overlay exited 0 and
    the branch never moved, because reftable keeps its tables directly in
    `<common>`. Neither live clone uses reftable. An empty `packed-refs` made
    host `git fsck` and `git refs verify` warn `emptyPackedRefsFile`, both
    still exiting 0; one holding git's header line does not.
25. **A host pack still drops a running node's commits (review 5).** Under
    the final mounts, a host `git pack-refs --all` during a node's run left
    the node's branch unborn and its next commit parentless. A running
    sandbox also keeps the `<common>/config` it started with, so the target
    clone's maintenance setting must be in place before any node starts.
26. **A node can hide a link from a walk with one `chmod` (review 6).** A
    node put a link at `own/logs/HEAD` and ran `chmod 0300 own/logs` inside
    its sandbox. `os.fwalk` with its default `onerror` skipped the folder
    silently, so a sweep removed nothing, while host git, which can still
    traverse a write-and-search folder, appended its reflog line to the
    link's target. With `chmod 0300 own`, `fwalk` raised `PermissionError`
    instead. Restoring the owner's `rwx` on each real folder before reading it
    removed both links.
27. **A path-based walk can be raced (review 7).** A recursive walk that
    reopened folders by path stopped with `RecursionError` on a node's chain
    of 1,100 nested folders, and with `ENAMETOOLONG` on a longer one, never
    reaching a link planted beside the chain, which salvage then wrote
    through. A sibling node that swapped a shared folder for a link with
    `renameat2(RENAME_EXCHANGE)` made a path-based `chmod` widen a worker file
    outside `.git` from mode 0600 to 0777, and a path-based `unlink` delete
    files in an outside folder. An iterative walk over directory descriptors
    opened with `O_NOFOLLOW` changed nothing in 28,051 raced sweeps and removed
    the planted link past the chain.
28. **A level cap hides a link git writes through (review 8).** Inside its
    sandbox, a node ran `git symbolic-ref HEAD refs/worktree/a1/.../a29/z`,
    made the folders, and planted a link at that ref's reflog, more than 32
    levels down. A walk capped at 32 levels removed nothing, the next argv
    build accepted the worktree, and `worktree.salvage`, committing on `HEAD`,
    appended to the link's target; with the target's `.git/config` as the
    target, `git status` then failed with a bad config line. (Review 8 ran
    salvage's two git commands, `add -A` and `commit`, not the function.)
29. **A sibling's `chmod` can break the climb (reviews 9 and 10).** Climbing
    out of a folder needs search access to it, and opening the parent needs
    read access. Against review 7's racer, which mixes `chmod 0o077` with
    folder swaps, an unguarded climb raised in 3,085 of 26,586 sweeps. A
    sibling spinning `chmod 000` on 20 shared folders inside its own bwrap
    refused 12,576 of 12,576 of another node's argv builds. With the climb
    inside a `try` that logs and returns, review 10 measured 0 of 11,094
    refused, and no control link left behind in 10,138 builds.

## What already exists, and what it saves

- **The refusal path.** Both sandboxes build their argv once before the
  sandboxed process starts, inside a `try` that catches `ToolchainError`
  (`factory/verify/toolchain.py:165`). The agent backend raises `AdapterError`
  (its first build is `factory/workgraph/adapter.py:844`, and the `except`
  arm follows). The gate executor returns an `ExecutionOutcome` with
  `never_started=True` (`BwrapGateExecutor.run`,
  `factory/verify/gates.py:690`). A `GitLinkError` that subclasses
  `ToolchainError` takes both paths with no new handling.
- **The post-run points.** Every agent attempt, whatever its backend and
  however it ends while the worker lives, passes through the `finally` of
  `SharedAttemptPolicy.run_attempt` (`factory/workgraph/adapter.py:1300`).
  Every gate run passes through the `finally` of `BwrapGateExecutor.run`
  (`factory/verify/gates.py:722`).
- **Bind ordering.** `ordered_binds` (`factory/verify/gates.py:168`) sorts
  binds by destination depth, shallowest first, and keeps the caller's order
  for ties. One more branch in it emits the overlay entry, and depth ordering
  then puts the real `objects`, `refs`, `logs` and `worktrees/<name>` over the
  overlay, and the read-only link files over those.
- **The overlay.** bwrap's `--overlay-src` and `--tmp-overlay` (bwrap 0.10
  and later, with unprivileged overlayfs, kernel 5.11 and later) give a
  writable layer that vanishes with the sandbox. tharpebox has bwrap 0.11.1
  and kernel 7.0.
- **The link.** `git worktree add` writes all three halves: the worktree's
  `.git` file and `<common>/worktrees/<name>/gitdir` and `.../commondir`.
  US1 checks them against each other rather than recording anything new.
- **The declaration.** `_invocation` (`factory/workgraph/adapter.py:1755`)
  already receives the epic's `target_repo`, and `AttemptContext` carries it
  (`factory/workgraph/models.py:550`), so the agent sandbox and the
  post-attempt sweep can be given it without new plumbing.
- **The stand-in binary.** `tests/test_142_us1_boundary_never_started.py`
  points `BWRAP_BACKEND_BINARY` at a planted file, so a test reaches
  `_build_argv` and the `try` on a host with no bwrap.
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

Bryan chose Sol (question 6), at cap 1 under the interim rule that came
with his answer to question 1. US1 is the largest story;
review 5 estimated its diff at about 45 KB, within the bound.

**A precondition on 289, not an expectation.** Spec 289 is marked ready in
its open pull request (#1032), with no dependency on this spec, and its trio
says the brief's and `act.py`'s runners pass no environment or exactly a fixed
one (trap 16). The roadmap dispatches a ready spec by itself. So before #1032
merges, 289 must gain
`depends_on_landed: [291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox]`
and the `SAFE_GIT_ENV` wording (question 2). #1032 is held today anyway: its
`test` check fails on a frontmatter key, which the same change can remove.

## US1 design

### The shared functions

In `factory/verify/gates.py`, next to `ordered_binds`, add `GitLinkError`,
`node_git_binds` and `remove_planted_git_links`, and delete
`_resolve_target_git_dir` (`factory/verify/gates.py:1138`):

```python
class GitLinkError(ToolchainError):
    """A node worktree's `.git` link does not check out (291 US1).

    Raised while a sandbox's argv is built, so both sandboxes refuse the
    attempt by name before the sandboxed process starts, as they do for a
    missing tool.
    """


def node_git_binds(
    worktree: Path, target_repo: Path | None = None,
) -> tuple[Path | None, list[tuple[str, str, str]]]:
    """The target's git directory and the git mounts a node's sandboxes get.

    A linked worktree gets the target's `.git` as a temporary overlay, so
    nothing a node writes into it outlives the sandbox, with the real object
    store, refs, reflogs and its own `worktrees/<name>` mounted over it so its
    commits land. Its `.git` file and the two files that link that directory
    back to it are read-only (291 US1). The link is used only when all three
    halves agree and nothing in the real directory was replaced by a link, and,
    given the declared target, only when it lands in that target's `.git`
    (constitution IX).

    A worktree whose `.git` is a directory keeps the binds it always had, and
    one with no `.git` gets none.
    """
```

One private helper, `_checked_git_link(worktree, target_repo)`, does steps 1
to 12 and returns `(common, own)`, or `None` for a worktree with no `.git` or
a `.git` directory. `node_git_binds` and `remove_planted_git_links` both use
it, so the two cannot disagree.

`_checked_git_link`, in this order. Every refusal raises `GitLinkError` with a
message naming the worktree and the reason. Examine every path with
`os.lstat` before opening it, never open a file that is not a regular file
(a FIFO would hang the read, measured fact 23), and turn any `OSError` (from
`lstat`, a read, `iterdir` or `Path.resolve`), a `UnicodeError`, the
`ValueError` a NUL byte in a link file raises, or the `RuntimeError` that
`Path.resolve` raises on a symbolic-link loop under Python 3.12, into a
refusal naming the path and the error:

1. `git_file = worktree / ".git"`. If `git_file.is_symlink()`, refuse: "its
   .git is a symbolic link".
2. If `git_file` does not exist, or is a directory, return `None`.
3. `git_file` must be a regular file. Read it, and every file in this helper,
   with `read_text(encoding="utf-8")`. The stripped text must be one line
   starting `gitdir: `. Otherwise refuse: "its .git file is not one gitdir
   line".
4. `own = (worktree / raw).resolve()`, where `raw` is the text after
   `gitdir: `. Joining keeps an absolute path absolute and resolves a relative
   one against the worktree, which is how git reads a link written with
   `worktree.useRelativePaths`. `common = own.parent.parent`.
5. Require `own.parent.name == "worktrees"`, `common.name == ".git"` and
   `own.is_dir()`. Otherwise refuse: "its .git file names <own>, which is not
   a .git/worktrees/<name> directory". This also refuses a target whose git
   directory is not `<target>/.git` (spec, Assumptions).
6. `own / "gitdir"` must be a regular file. Read it, and resolve its stripped
   text against `own`. It
   must equal `git_file.resolve()`. Otherwise refuse: "<own>/gitdir does not
   link back to it".
7. `own / "commondir"` must be a regular file. Read it, and resolve its
   stripped text against `own`. It
   must equal `common`. Otherwise refuse: "<own>/commondir does not name
   <common>".
8. If `target_repo` is given, `common` must equal
   `(Path(target_repo) / ".git").resolve()`. Otherwise refuse: "its .git links
   into <common>, not the declared target <target_repo>".
9. `common / "commondir"` must not exist (`os.path.lexists`). Otherwise
   refuse: "<common> holds a commondir file". `common / "reftable"` must not
   exist either. Otherwise refuse: "<common> keeps its refs in reftable
   format" (spec, Assumptions). `common / "config"` must exist and be a
   regular file. Otherwise refuse: "<common>/config is missing or not a
   regular file".
10. None of these may be a symbolic link (`os.path.islink`): `common/config`,
    `common/packed-refs`, `common/hooks`, every entry directly in
    `common/hooks`, `common/objects`,
    `common/refs`, `common/logs`, `own/commondir`, `own/gitdir` and
    `own/config.worktree`. Otherwise refuse: "<path> is a symbolic link". A
    clone with no `hooks` folder passes: there is nothing in it to check.
11. Each of these files must have `os.lstat(path).st_nlink == 1`:
    `common/config`, `common/packed-refs` when it exists, every regular file
    directly in `common/hooks`, `own/commondir`, `own/gitdir`,
    `own/config.worktree` when it exists, and `git_file`. Directories are not
    checked. Otherwise refuse: "<path> has another name".
12. `own/config.worktree` and `common/packed-refs`, when they exist, must be
    regular files (`stat.S_ISREG(os.lstat(path).st_mode)`), and
    `own/config.worktree` must be empty (`st_size == 0`). Otherwise refuse:
    "<path> is not an empty regular file" or "<path> is not a regular file"
    (measured facts 6 and 21).

`node_git_binds(worktree, target_repo)`:

1. Call `_checked_git_link`. For a `.git` directory, return
   `(resolved, [("--bind", resolved, resolved)])`, with
   `resolved = (worktree / ".git").resolve()`; that is today's directory case
   (FR-004). With no `.git`, return `(None, [])`.
2. Wrap steps 2 and 3 in a `try` that turns any exception into
   `GitLinkError`, so a failure here refuses the attempt by name. `(common / "logs").mkdir(exist_ok=True)`.
   Where they do not exist, create
   `common/packed-refs` holding only git's header line,
   `"# pack-refs with: peeled fully-peeled sorted \n"`, and
   `own/config.worktree` as an empty file, each with `open(path, "x")`,
   ignoring `FileExistsError`. Git reads that `packed-refs` as no packed refs,
   and `git fsck` does not warn about it as it does about an empty one
   (measured fact 24). bwrap cannot bind a source that does not exist
   (trap 6).
3. Call `remove_planted_git_links(worktree, target_repo)`.
4. Return `common` and these entries, each path a string:

```python
[
    ("--tmp-overlay", common, common),
    ("--ro-bind", common / "packed-refs", common / "packed-refs"),
    ("--bind", common / "objects", common / "objects"),
    ("--bind", common / "refs", common / "refs"),
    ("--bind", common / "logs", common / "logs"),
    ("--bind", own, own),
    ("--ro-bind", own / "commondir", own / "commondir"),
    ("--ro-bind", own / "gitdir", own / "gitdir"),
    ("--ro-bind", own / "config.worktree", own / "config.worktree"),
    ("--ro-bind", worktree / ".git", worktree / ".git"),
]
```

`packed-refs` is read-only for the reason the spec's overlay section gives
(measured facts 15 and 17). Inside the sandbox the node can still read it,
and every ordinary operation that does not pack or delete a packed ref
succeeds.

In `ordered_binds` (`factory/verify/gates.py:168`), emit an entry whose flag
is `--tmp-overlay` as `["--overlay-src", source, "--tmp-overlay", dest]`, and
every other entry as today. Say so in its docstring.

`remove_planted_git_links(worktree, target_repo=None) -> list[Path]`:

```python
def remove_planted_git_links(worktree: Path, target_repo: Path | None = None) -> list[Path]:
    """Remove the symbolic links a node left where git writes in place (291 US1).

    Git writes `COMMIT_EDITMSG`, `MERGE_MSG` and every reflog by opening them
    in place, and loose objects into whatever `objects/<xx>` names, so a link
    a node planted there makes the next git to write it, the worker's own
    included, write to whatever it names. Git never makes a symbolic link in
    these paths itself, so each one found is removed and logged. Regular files
    and directories are never touched, no link is followed, and a worktree
    whose link does not check out is left to `node_git_binds` to refuse.
    """
```

1. Call `_checked_git_link(worktree, target_repo)` inside a `try`. If it
   returns `None`, return `[]`. If it raises `GitLinkError`, log the refusal
   as a warning, so a worktree whose link no longer checks out is named after
   its run, and return `[]`.
2. For each of `own`, `common / "refs"`, `common / "logs"` and
   `common / "objects"`, run this walk (trap 17). It works only through
   directory descriptors, each opened with `O_NOFOLLOW` relative to its
   parent, or back through `..` from a child it holds with its identity
   checked, so no link is ever followed even if a sibling node swaps a folder
   for one mid-walk (measured fact 27). It holds one folder open at a time, whatever
   the depth: it keeps each level's listing and identity in memory and climbs
   back through `..`, checking that it reached the folder it left. It goes as
   deep as git itself can write, which is to the system's maximum path
   length, because a node chooses how deep git writes by pointing its own
   `HEAD` at a deep ref (measured fact 28). An error inside one folder is
   logged and the walk goes on to the next entry.

   It needs `Iterator` from `collections.abc`, and `stat`, beside the
   module's imports.

   ```python
   #: Git cannot write a path longer than this, so the walk need go no deeper.
   _PATH_MAX = os.pathconf("/", "PC_PATH_MAX")


   def _listing(fd: int) -> Iterator[tuple[str, bool, bool]]:
       with os.scandir(fd) as entries:
           return iter([(e.name, e.is_symlink(), e.is_dir(follow_symlinks=False))
                        for e in entries])


   def _record_removal(removed: list[Path], path: str, name: str) -> None:
       removed.append(Path(path, name))
       logger.warning("removed a planted git link: %s/%s", path, name)


   def _sweep(folder: Path, removed: list[Path]) -> None:
       try:
           top = os.open(folder, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
       except OSError as error:
           logger.warning("planted-link sweep skipped %s: %s", folder, error)
           return
       fd = -1
       try:
           mode = os.fstat(top).st_mode
           if mode & 0o700 != 0o700:
               # A node can make a folder unreadable to hide a link (fact 26).
               os.chmod(f"/proc/self/fd/{top}", stat.S_IMODE(mode) | 0o700)
           fd = os.open(".", os.O_RDONLY | os.O_DIRECTORY, dir_fd=top)
           here = os.fstat(fd)
           levels = [((here.st_dev, here.st_ino), str(folder), _listing(fd))]
       except OSError as error:
           logger.warning("planted-link sweep skipped %s: %s", folder, error)
           if fd >= 0:
               os.close(fd)
           return
       finally:
           os.close(top)
       try:
           while levels:
               _, path, names = levels[-1]
               entry = next(names, None)
               if entry is None:
                   levels.pop()
                   if not levels:
                       break
                   try:
                       parent = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=fd)
                       os.close(fd)
                       fd = parent
                       back = os.fstat(fd)
                   except OSError as error:
                       # A sibling took search or read access away mid-walk (fact 29).
                       logger.warning("planted-link sweep lost its place under %s: %s",
                                      folder, error)
                       return
                   if (back.st_dev, back.st_ino) != levels[-1][0]:
                       # Only a sibling moving a shared folder mid-walk does this.
                       logger.warning("planted-link sweep lost its place under %s", folder)
                       return
                   continue
               name, is_link, is_dir = entry
               try:
                   if is_link:
                       os.unlink(name, dir_fd=fd)
                       _record_removal(removed, path, name)
                       continue
                   if not is_dir:
                       continue
                   child_path = f"{path}/{name}"
                   if len(os.fsencode(child_path)) >= _PATH_MAX:
                       continue  # git cannot write below here
                   child_mode = os.lstat(name, dir_fd=fd).st_mode
                   if stat.S_ISLNK(child_mode):
                       # Swapped for a link since it was listed (fact 27).
                       os.unlink(name, dir_fd=fd)
                       _record_removal(removed, path, name)
                       continue
                   if not stat.S_ISDIR(child_mode):
                       continue
                   if child_mode & 0o700 != 0o700:
                       os.chmod(name, stat.S_IMODE(child_mode) | 0o700,
                                dir_fd=fd, follow_symlinks=False)
                   child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                                   dir_fd=fd)
                   try:
                       there = os.fstat(child)
                       listing = _listing(child)
                   except OSError:
                       os.close(child)
                       raise
                   os.close(fd)
                   fd = child
                   levels.append(((there.st_dev, there.st_ino), child_path, listing))
               except FileNotFoundError:
                   continue  # a concurrent git's temporary file vanished
               except Exception as error:  # one entry's failure never stops the walk
                   logger.warning("planted-link sweep skipped %s/%s: %s", path, name, error)
       finally:
           os.close(fd)
   ```

   `os.chmod(..., dir_fd=..., follow_symlinks=False)` needs glibc 2.32 or
   later, as tharpebox has. Where it is unavailable it raises, the walk logs
   that folder and goes on, and an unreadable folder there stays unswept and
   named in the log. `own` is reached through the link's resolved path, which
   `_checked_git_link` already proved is a directory under `common/worktrees`;
   `refs`, `logs` and `objects` were refused at step 10 if they were links.
   The walk returns early only when climbing back fails or lands somewhere
   other than the folder it left. A sibling node changing a shared folder
   mid-walk can cause that, inside the shared-path class the spec leaves out,
   and so can running out of descriptors at the moment of the climb, which
   needs a spike elsewhere in the worker. The next top is still swept, since each top is its own call. A node
   cannot do it in its own `worktrees/<name>`, because its processes die with
   its sandbox before the end-of-run sweep (review 9).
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
  its comment to say what the mounts now are and why the gate passes no target
  (spec, Assumptions; "Constitution IX: the gate's one exception" below).
  The gate's environment is unchanged. In `BwrapGateExecutor.run`'s
  `finally`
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
  beside the names this module already imports from it. `adapter.py` has no
  module logger at `2a573a7d`: add `import logging` and
  `logger = logging.getLogger(__name__)` beside its imports for the
  `finally` below.
- **After every attempt.** In `SharedAttemptPolicy.run_attempt`'s `finally`
  (`factory/workgraph/adapter.py:1300`), call
  `remove_planted_git_links(Path(context.worktree_path), Path(context.target_repo) if context.target_repo else None)`,
  with the same log-and-swallow `try`. `AttemptContext.worktree_path` and
  `AttemptContext.target_repo` are at `factory/workgraph/models.py:537` and
  `:550`.
- **Quiet commits.** In `_seed_node_home` (`factory/workgraph/adapter.py:1114`),
  append `"[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n"` to the
  config it writes, and say why in its docstring: with `packed-refs`
  read-only, a pack would fail and print an error after a commit. This is for
  the builder's quiet, not for safety; the read-only bind is the safety.

The first argv build in each sandbox's spawn path is the one that raises, and
it is already inside the `try` that catches `ToolchainError` (trap 8). Before
it, the agent path may already have started work that is not the agent, such
as the detector's git reads or Antigravity's keyring proxy; FR-006 says only
that the agent process does not start.

### Tests

`tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py`.
Every scratch repository sets `maintenance.auto false` (trap 13). No test
asserts the text of a message git prints (trap 20).

- **Function level, no bwrap needed** (S1, S4, S5, S6, S7). Build a target with
  `git init` and one commit under `tmp_path`, and a linked worktree at
  `tmp_path/rt/worktrees/<epic>/<node>` with `git worktree add`.
  - Assert `node_git_binds(worktree, target)` returns the target's `.git` and
    exactly the ten entries above, and that `ordered_binds` emits the first
    as `--overlay-src <common> --tmp-overlay <common>` before the deeper
    entries.
  - Assert it raises `GitLinkError` for each of these: a `.git` file rewritten
    to `gitdir: <tmp_path>/home/.config/ergane/x`, where that directory exists
    (measured fact 8); a `gitdir` that names another worktree's `.git`; a
    `commondir` that names a directory inside the worktree; a fake
    `<wt>/.v/.git/worktrees/<node>/{gitdir,commondir}` with the `.git` file
    pointing at it, given the real target; the real link given another
    repository as the target; a `commondir` file in `<common>`; a non-empty
    `own/config.worktree`; one that is a symbolic link; one that is a FIFO
    (`os.mkfifo`); a FIFO at `own/gitdir`, at `own/commondir`, at the
    worktree's `.git` and at `config`, each refused within a second: run each
    of these cases in a child Python process with `subprocess.run(...,
    timeout=10)`, so a hang fails the test instead of stalling the gate; no `config`; a `<common>/reftable` directory;
    `packed-refs` replaced by a symbolic link; `config`
    replaced by a symbolic link into `objects/`; `hooks` replaced by one; a
    symbolic link inside `hooks`; `objects` replaced by one; a hard link from
    `objects/info/keep` to `config`; two lines; no `gitdir: ` prefix; bytes
    that are not UTF-8; a symlinked `.git`; and a missing `commondir`.
  - Assert a worktree whose `.git` is a directory gets exactly
    `[("--bind", <its .git>, <its .git>)]`, and one with no `.git` gets
    `(None, [])`.
  - Remove `<common>/logs`, call the function, and assert the directory exists
    again and its bind is present. Assert it creates an empty
    `own/config.worktree`, and a `<common>/packed-refs` holding exactly git's
    header line, when there are none.
  - Wrap `os.unlink` so that, for one planted link's name, it removes the link
    itself first and then calls the real `os.unlink`, which raises
    `FileNotFoundError`; `remove_planted_git_links` skips it and still removes
    the others.
  - Build a chain of 1,100 nested folders under `own`, each named `d`, with a
    link at its bottom (one-letter names keep that link under the maximum
    path length), and a second chain whose path exceeds the maximum path
    length, and plant a link at `own/logs/HEAD`. Run the sweep in a child
    process with `RLIMIT_NOFILE` lowered to 64: both links are removed, and
    `remove_planted_git_links` returns normally. A walk that held one
    descriptor per level would fail this.
  - Right after the walk lists a folder under `<common>/refs`, `chmod 000`
    that folder (wrapping `_listing`); the call returns, logs that it lost its
    place, and a link planted in `<common>/logs` is still removed
    (measured fact 29).
  - Make 2,000 empty folders directly under `own` and plant a link at
    `own/logs/HEAD`, and run the sweep with `RLIMIT_NOFILE` lowered to 64
    (`resource.setrlimit` in a child process); the link is removed.
  - Point `own/HEAD` at `refs/worktree/a1/a2/.../a29/z` with
    `git symbolic-ref`, make the matching folders under `own/logs`, where git
    keeps a `refs/worktree` reflog, and plant a link at that ref's reflog; the sweep removes it, and a
    `worktree.salvage` afterwards leaves the link's former target unchanged
    (measured fact 28).
  - Call `remove_planted_git_links` on a worktree whose `.git` file was
    rewritten to a fake link, and assert it logs the refusal (`caplog`) and
    returns `[]`.
  - Wrap `os.scandir` so that, after listing `<common>/refs`, the test swaps
    `<common>/refs/heads` for a link to a scratch folder holding a regular file
    and a folder with mode 0600; after the sweep, the scratch file still
    exists, the scratch folder's mode is still 0600, and the link that took
    `heads`'s place is removed (measured fact 27). Add two injections at the
    narrower windows, a swap between the walk's `lstat` of `heads` and its
    `chmod` (with `heads` at mode 0300), and one between its `chmod` and its
    `open`. In each, the swapped-in link points straight at the 0600 scratch
    folder, and afterwards that folder's mode is still 0600, nothing else
    outside is touched, and the walk logs the folder it skipped; a `chmod`
    that followed the link would fail this. A swap after the walk has opened `heads` is left unremoved
    and unlogged; it can only come from a sibling node in a shared path.
  - Plant links at `own/logs/HEAD` and `own/COMMIT_EDITMSG`, then
    `chmod 0300` first `own/logs` and, in a second case, `own`.
    `remove_planted_git_links` removes both links in each case, and
    `node_git_binds` succeeds afterwards (measured fact 26).
  - Plant symbolic links at `own/COMMIT_EDITMSG` (to a scratch file),
    `own/logs/HEAD`, `<common>/logs/refs/heads/<branch>` and
    `<common>/objects/ab` (to a scratch folder holding a symbolic link of its
    own), and a regular file `own/MERGE_MSG`. `remove_planted_git_links`
    returns exactly the four links, removes them, leaves the regular file, each
    link's target and the link inside the scratch folder unchanged, and logs
    each path (`caplog`). With the `.git` file rewritten to a fake link, it
    removes nothing.
- **Both argv builders, both refusals and both post-run sweeps, no bwrap
  needed** (S1, S4, S7). Point `BWRAP_BACKEND_BINARY` in both
  `factory.verify.gates` and `factory.workgraph.adapter` at a planted file,
  as `tests/test_142_us1_boundary_never_started.py` does (trap 19).
  - Build the gate sandbox's argv with
    `BwrapGateExecutor()._build_argv(GateInvocation(...))`, and the agent
    sandbox's argv the way `tests/test_164_us2_sandbox_launch.py` builds one,
    with `target_repo` set. Assert each contains the ten entries as
    `ordered_binds` emits them, a `--ro-bind` of `<common>/packed-refs`, and
    no `--bind` whose destination is `<common>` itself.
  - With a rewritten link, assert the gate's `run` returns
    `never_started=True` and its output names the worktree and the link
    reason.
  - Assert an agent attempt with a rewritten link, and one with
    `target_repo=None`, each raise `AdapterError` naming the worktree, before
    the agent process starts: patch `asyncio.create_subprocess_exec` to fail
    the test if it is called.
  - Patch the gate executor's `subprocess.Popen` with a function that plants
    a link at `own/COMMIT_EDITMSG`, writes a marker file, and then returns the
    real `subprocess.Popen(["true"], **kwargs)` with the keyword arguments it
    was given, so the executor gets a real `pid`, `returncode` and output
    pipe. A stand-in with `pid = 0` would make the executor signal the test's
    own process group (`factory/verify/gates.py:614`). After
    `BwrapGateExecutor().run`, the marker exists, so the stand-in ran, and
    the link is gone. Do the same through an
    agent attempt on the host backend with the stub agent scripted to plant
    the link, the way `tests/test_us4_boundary.py`'s host-backend test runs
    an attempt, and assert the link is gone after `run_attempt` returns.
  - Assert `_seed_node_home` writes `auto = false` under `[maintenance]` and
    `auto = 0` under `[gc]`, and still names the salvage identity. The link must not
    exist before the run, so a sweep at argv build time cannot be what removed
    it.
- **Real bwrap** (S2, S3, S7), each test guarded by a copy of
  `tests/test_us3_boundary.py`'s `_bwrap_available` check, extended to skip
  when bwrap cannot mount a temporary overlay: run
  `bwrap --ro-bind / / --overlay-src <tmp dir> --tmp-overlay <tmp dir> true`
  once and skip unless it exits 0 (trap 22). For the
  agent sandbox, reuse the stub-agent scripting that
  `test_git_plumbing_succeeds_inside_bwrap_boundary`
  uses: its stub-agent scripting and the attempt context it builds. Import its
  stub scripting helpers and
  `_bwrap_available`, and its autouse fixture `_stub_on_path` and
  `tests/test_235_disk_backed_sandbox_temp.py`'s autouse `disk_state` by name,
  since an autouse fixture applies only where it is imported. Do not reuse its
  `_build_target_repo`, which leaves a folder outside `tmp_path` and leaves
  maintenance on (trap 23): build the target in `tmp_path` here. Give the
  target a second branch whose commit conflicts with the node's file. Script the stub to
  run each operation of US1-S2 and print `ok:<name>` or `failed:<name>` from
  its exit code, then make the three writes into `<common>` and the three
  rewrites, printing their exit codes the same way, and plant a link at
  `own/COMMIT_EDITMSG` last.

  Assert every operation printed `ok`, `CHERRY_PICK_HEAD` does not verify after
  the abort, each rewrite printed `failed`, and the node branch's tip in the
  target is the stub's last commit. On the host, assert `config` has no
  `core.fsmonitor`, neither `commondir` nor `hooks/post-checkout` exists in
  `<common>`, the `.git` file and both link files are byte-identical, and the
  `COMMIT_EDITMSG` link is gone. For the gate sandbox, run one
  `BwrapGateExecutor().run` whose command makes the same writes and
  rewrites and plants the same link, and assert the same.
- **Refs survive** (S2), real bwrap. In a fresh target, set
  `extensions.worktreeConfig true`, `maintenance.strategy geometric` and
  `maintenance.auto true` in the clone's own config, and create 30 loose
  branches (trap 13). First, as the control, run
  `git pack-refs --all --prune` with plain git on a copy of that target
  outside any sandbox and assert its loose branch files are gone, which shows
  what a pack does without the read-only bind (measured fact 18). Then run the
  stub inside the agent sandbox;
  the clone's own maintenance setting outranks the seeded home one, so
  maintenance stays on for it. It commits, runs `git gc`, and runs
  `git pack-refs --all`. Assert the commit exits 0, the pack-refs exits
  nonzero, every branch the target had before still resolves, the stub's try
  to write `own/config.worktree` fails, and `own/config.worktree` on the host
  is still empty. Assert nothing about `git gc`'s own exit code, which depends
  on the git version.

Existing tests are preserved as the Refinement Record lists.
`tests/test_us3_boundary.py`'s plumbing test proves that today's in-sandbox
commits still work under the new mounts (trap 7).

## US2 design

### The module

`factory/git_safety.py`:

```python
"""The git settings every worker-side git call carries (spec 291).

Command scope outranks every configuration file, so a `core.fsmonitor` or a
hook planted in a target clone or a node worktree does not run when the worker
runs git there. Automatic maintenance is off too, so the worker never repacks
refs under a node's running sandbox, whose overlay holds its own view of
`packed-refs`. Git reads these variables as command-scope configuration, as it
reads `-c`, since 2.31. They replace any `GIT_CONFIG_*` entries the caller's
environment held.
"""

from __future__ import annotations

_SETTINGS: tuple[tuple[str, str], ...] = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("maintenance.auto", "false"),
    ("gc.auto", "0"),
)


def safe_git_env() -> dict[str, str]:
    """A new dict holding the four settings as git's command-scope environment."""
    env = {"GIT_CONFIG_COUNT": str(len(_SETTINGS))}
    for index, (key, value) in enumerate(_SETTINGS):
        env[f"GIT_CONFIG_KEY_{index}"] = key
        env[f"GIT_CONFIG_VALUE_{index}"] = value
    return env
```

### The sites

Each site keeps its environment as it is and adds `safe_git_env()` as its last
entry, so no other entry can replace one of the nine (trap 10):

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
(measured fact 14).

### Tests

`tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py`:

- A fixture builds a scratch target with one commit under `tmp_path`, with
  `maintenance.auto false` (trap 13), and an `origin` remote: a bare
  repository beside it, created with `git init --bare` and pushed to, since
  `tests/target_repo.py` builds none. It plants `core.fsmonitor` as
  `touch <markers>/fsmonitor; false` with `git config`, and writes executable
  `.git/hooks/post-checkout`, `pre-commit` and `post-commit` hooks, each
  touching its own marker. A control test runs plain `git status --porcelain`,
  `git worktree add` and a plain commit in a second copy and asserts all four
  markers appear, so every plant is live (trap 13).
- S1: `safe_git_env()` equals the nine entries exactly, and two calls return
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
  allowlist, the extras and the nine.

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
- S3: with `monkeypatch.setenv` giving the parent its own
  `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=x.y` and `GIT_CONFIG_VALUE_0=z`,
  and each module's `subprocess.run` patched to record its keyword
  arguments, each runner's `env` equals `{**os.environ, **SAFE_GIT_ENV}`
  exactly. `act.py`'s `run` with
  `extra_env={"GIT_CONFIG_VALUE_0": "true", "TURN_TEST": "x"}` passes exactly
  `{**os.environ, **extra_env, **SAFE_GIT_ENV}`, so `TURN_TEST=x` and
  `GIT_CONFIG_VALUE_0=false` (trap 18).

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
- `factory/workgraph/confinement.py`'s mount parser, which reads an agent argv
  for tests and does not know the overlay tokens. Review 3's simulation found
  no preserved test that depends on it seeing them.
- Draft spec 077's citations of `_resolve_target_git_dir`. They are a draft's;
  its next refinement re-anchors them.

## Operator steps after landing

Each step that changes the host is an ask unless a grant covers it.

1. **Wait until no epic is open on an older build.** Epics are pinned to the
   build they started on, and an older build's sandboxes still mount the whole
   `.git` writable, so a check made before then can be planted around.
2. **Check the targets before deploying.** Read-only, on every target clone on
   the host and every live node worktree:
   - `git config --file <common>/config --list`, compared against the keys a
     target clone is expected to hold (`core.repositoryformatversion`,
     `core.filemode`, `core.bare`, `core.logallrefupdates`,
     `remote.origin.url`, `remote.origin.fetch`, `branch.*.remote`,
     `branch.*.merge`, `extensions.worktreeconfig`, `user.*`), reporting every
     other key (measured fact 16);
   - every `<common>/worktrees/*/config.worktree`, which must be empty, and
     `<common>/config.worktree`, which must be absent or empty, since
     `git worktree add` copies it into every new worktree (measured fact 20);
   - everything in `<common>/info`, reported;
   - `remote.origin.url`, compared with the repository the operator recorded
     for that target (its `operator_repos` row, or the dispatch's
     `target_repo` and its GitHub name);
   - any file in `<common>/hooks` other than git's `*.sample` files;
   - `find <common> -maxdepth 2 -type l` and
     `find <common> -maxdepth 2 -type f -links +1` printing nothing;
   - a `commondir` file directly in `<common>`;
   - every `<common>/worktrees/*/commondir` resolving to its own `<common>`;
   - `find <common>/worktrees <common>/refs <common>/logs <common>/objects -type l`
     printing nothing;
   - each live node worktree's link passing FR-002, against its own target
     clone.

   Report anything found to Bryan before deploying. The 2026-12-12 check
   covered only hooks and a few keys, on two clones.
3. **Turn maintenance off in every target clone's own configuration:**
   `git -C <target> config maintenance.auto false` and
   `git -C <target> config gc.auto 0`, so neither the operator's own git nor a
   turn repacks refs under a running node (measured fact 19). On
   plate-solver's checkout that is a change on its floor, and Bryan's
   (question 4). Run maintenance by hand only between epics. Every target
   onboarded or re-cloned later needs the same before its first node starts,
   since no code sets or checks it and a running sandbox keeps the
   configuration it started with (measured fact 25). That is a standing duty,
   not a one-time step (question 4).
4. **Confirm the overlay works on the worker host:** bwrap 0.10 or later and
   kernel 5.11 or later, as on tharpebox. Ubuntu 24.04's packaged bwrap is
   0.9.0, which has no overlay.
5. **Deploy the worker** at the landing tip, with no attempt in flight. The
   brief and the session hook run from the deployed tree through
   `ergane operator run`, and the wake and `act.py` from the deployed tree too,
   so this one deploy carries all three stories.
6. **The first node attempt after the deploy is the live proof.** Its git work
   succeeds and lands, or it is refused with `AdapterError` naming its
   worktree's link, which step 2 should have caught.
7. **Mark the spec landed** under `mark_spec_landed`. Its pull request names
   the two findings `fixes:` resolves, and the two open findings that still
   reach the worker's git around this spec:
   `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`
   and `hardening/candidate-manifest-parser-executes-worktree-python-on-the-host`.
   Questions 1 and 3's findings are filed first, or Bryan has declined them.

## Constitution IX: the gate's one exception

Principle IX says which repository owns a directory is read from its
declaration. The agent sandbox does that: it compares the link with the
epic's `target_repo`. The gate sandbox is given no declaration, because
`RunGatesInput` carries no target and `run_gates` threads none, so it checks
only that the link's three halves agree and that nothing in the real
directory was replaced. That is safe because every gate runs after an agent
attempt in the same worktree on the same build, that attempt's sandbox
compared the same link with the declaration, and no node can change any half
of the link afterwards. Threading `target_repo` into the gate would close the
exception, at the cost of a workflow input change and every gate test that
builds a `GateInvocation` by hand. Bryan approved the exception on
2026-12-13 (question 5), so US1 does not thread `target_repo` through
`RunGatesInput`.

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
   argv-level, refusal and post-run test free of bwrap, so the hosted runner
   proves what it can (FR-013).
5. **Let `ordered_binds` order the mounts.** Do not hand-order or dedupe
   them. Ties keep the caller's order, and no two of the ten entries share a
   destination.
6. **bwrap mounts only sources that exist.** The function creates
   `<common>/logs`, and the link check requires `own/commondir` and
   `own/gitdir`. Add no mount whose source can be absent.
7. **Do not touch the `.git` directory case.** FR-004 keeps it as it is, and
   so does its read-only bind of the worktree in the agent sandbox. Every
   factory node and every gate runs in a linked worktree, and a node can no
   longer turn its `.git` file into a directory or a link.
8. **Change no `except` clause.** `GitLinkError` subclasses `ToolchainError`,
   which both spawn paths already catch around their first argv build.
9. **Do not replace the overlay with a read-only bind.** A read-only `<common>`
   makes every commit print an error and every abort stop half-way (measured
   fact 3). Do not bind `<common>` writable either: that is the hole.
10. **The settings go last.** In every environment US2 and US3 change,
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
    trio gives both a `fixed_env` argument, says the brief's `run` "without it
    passes no `env`", and says `act.py`'s fixed environment is "exactly that
    mapping". That contradicts FR-011 once this spec lands. Build FR-011 as
    written. The Operator amends 289 before its pull request merges (Dispatch,
    question 2). Nothing in this story waits on that.
17. **Remove only symbolic links, and never follow one.** Walk only through
    directory descriptors opened with `O_NOFOLLOW` relative to their parent,
    or back through `..` from a child with the identity checked, as `_sweep`
    does; never reopen a folder by its path, and never recurse.
    Unlink only what is a link, never touch a regular file, and change a
    folder only by giving its owner back full access.
18. **A parent's `GIT_CONFIG_*` is replaced on purpose.** Do not merge the
    entries into a count a parent already set; nothing on the worker host sets
    one.
19. **Stand in for bwrap wherever a test needs `run` to reach its `try`.**
    Both `BwrapGateExecutor.run` and `BwrapBackend`'s launch check for the
    binary before they build an argv. On the hosted runner, which has none, a
    refusal or post-run test that does not point `BWRAP_BACKEND_BINARY` at a
    planted file fails for the wrong reason.
20. **Assert exit codes and state, never git's message text** (constitution
    II, D-098). A git operation succeeded when it exited 0; an abort finished
    when `git rev-parse -q --verify CHERRY_PICK_HEAD` exits nonzero.
21. **The read-only `packed-refs` is the safety, not the configuration.**
    With it, a pack inside a sandbox fails before it deletes anything
    (measured fact 17). The seeded maintenance setting only keeps a builder's
    commits quiet, and a gate has no such setting. Only the refs-survive test
    packs refs inside a sandbox on purpose.
22. **Skip where the overlay cannot mount.** A host whose bwrap has no
    temporary overlay fails after the fork, not with a named refusal. The
    real-bwrap tests' guard runs one tiny overlay sandbox and skips unless it
    exits 0; it reads no tool's help text (constitution II).
23. **Do not reuse `_build_target_repo`.** `tests/test_us3_boundary.py`'s
    helper creates its repository with `tempfile.mkdtemp`, outside `tmp_path`,
    and leaves maintenance on. Build each target in `tmp_path`.
24. **No `git worktree add` inside a sandbox.** It writes the new worktree's
    metadata into the overlay, which is discarded, while its branch lands in
    the real `refs` and its checkout in the node's worktree, where salvage
    would commit it as plain files. No test does it, and a builder must not.

## Bryan's answers

- **"Yes", at about 10:11 PM, to filing the link finding** that measured fact
  8 shows and adding it to `fixes:`. It is filed as
  `hardening/a-node-can-point-its-next-attempts-sandbox-mounts-anywhere-by-rewriting-its-worktree-git-file`
  (critical). US1 closes it.
- **"1. Yes", at about 11:18 PM, to filing the nested-repository finding**
  (measured fact 7). It is filed as
  `hardening/a-nested-repository-in-a-node-worktree-can-run-its-own-git-filter-in-the-workers-git`
  (critical), and this spec leaves it out of reach.
- **"2. Yes", at about 11:20 PM, to amending 289 for this spec's runners.**
  Dispatch says when.
- **"1. Yes" to "4. Yes", then "5. Yes" and "6. Sol", at about 7:10 AM on
  2026-12-13, to the six questions below:**
  1. The shared-path finding is filed as
     `hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`
     (critical). Until the follow-up spec lands, one node runs at a time per
     target clone.
  2. 289 is amended inside #1032 as question 2 says, after this spec's pull
     request lands.
  3. The history-metadata finding is filed as
     `verify/a-node-can-change-the-diff-the-judge-scores-by-writing-replace-refs-or-a-commit-graph`
     (critical), with its own spec to come.
  4. Maintenance goes off in plate-solver's clone at its move, and before this
     spec's deploy at the latest, and in every target onboarded later.
  5. The gate's constitution IX exception stands.
  6. Sol builds it. Bryan's "Yes" at about 7:20 AM set the cap at 1.

## Questions for Bryan, all answered (see Bryan's answers)

1. **File the shared-path finding?** Measured fact 11 is a defect this spec
   narrows but does not close: a link a running node plants in a target
   clone's shared refs, reflogs or object store can be written through by
   another node's git, by the worker's fetch or by the operator's own git,
   before that node's run ends. What is written is the factory's or the
   operator's text. Recommended: file it as critical, as
   `hardening/a-node-can-plant-links-in-a-target-clones-shared-git-paths-that-others-git-writes-through`,
   with a follow-up spec that stops nodes sharing those paths: each node's
   writes land in its own layer, and the worker imports only its objects and
   its branch. That spec would also remove measured fact 15's hazard. Until
   then the guarantee holds fully only with one node at a time per target
   clone.
2. **Amend 289 inside #1032, before it merges?** Bryan's "2. Yes" covers
   amending 289 for this spec. Review 2 showed it must happen before 289's
   ready flip merges, since a ready 289 can dispatch first. Recommended: one
   commit on #1032 that:
   - adds
     `depends_on_landed: [291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox]`;
   - makes 289's US6-S2 and FR-024 say the brief's `run` passes the parent's
     environment plus `SAFE_GIT_ENV`;
   - makes `fixed_env` that mapping plus `SAFE_GIT_ENV`;
   - drops `slice_contention: order`, which fails #1032's validator-parity
     check and changes nothing in 289's validated graph.

   #1032 then merges only after this spec's own pull request, so the
   dependency names a spec that exists.
3. **File the history-metadata finding?** Measured fact 13: a replace ref or
   a commit-graph a node writes changes the diff the worker computes, which
   is the judge's evidence, and a grafts file planted before the deploy does
   too. Recommended: file it as critical, as
   `verify/a-node-can-change-the-diff-the-judge-scores-by-writing-replace-refs-or-a-commit-graph`,
   with its own spec (the worker's evidence reads with replace refs, the
   commit-graph and grafts off, or from objects it verified). An earlier
   draft added `GIT_NO_REPLACE_OBJECTS=1` here; it covers one of the three,
   and Bryan did not ask for it, so it is out.
4. **Turn maintenance off in plate-solver's clone before the deploy?**
   Measured fact 19: a ref packing in `~/code/plate-solver`, from git's own
   auto-maintenance after an operator or Claude Code commit, can make a
   running node lose its own commits, a hazard the overlay introduces. Step 3
   of "Operator steps after landing" makes maintenance off in every target
   clone's own config a condition of the deploy. Recommended: yes, and run
   maintenance by hand only between epics. On plate-solver's checkout it is a
   change on its floor, so it is Bryan's. It is also a standing duty: every
   target onboarded or re-cloned later needs it before its first node starts.
   A follow-up could make the operator's install verb set it, so it stops
   depending on memory.
5. **Approve the gate's constitution IX exception?** "Constitution IX: the
   gate's one exception" gives the reasoning. Recommended: yes. Without it,
   US1 also threads `target_repo` through `RunGatesInput` and `run_gates`
   into `GateInvocation`, and the gate tests that build one by hand change.
6. **Who builds, at what cap?** The three stories are independent.
   Recommended: the default `implementer` (Sol) at cap 3. 291's own build runs
   on today's worker, so question 1's limit does not apply to it.

## Refinement Record

```yaml
version: 1
reviewed_revision: 2a573a7dee3dd4f179043c7414761474667949d0
stories:
  US1:
    tests:
    - path: tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
      status: new
      disposition: add
      assertion: For a linked worktree of its declared target node_git_binds returns the target's .git and exactly the ten entries of plan US1 design, creating an empty own/config.worktree and a <common>/packed-refs holding only git's header line when missing, and ordered_binds emits the overlay as --overlay-src <common> --tmp-overlay <common> before the deeper entries; it raises GitLinkError for a .git file naming <tmp>/home/.config/ergane/x, a gitdir naming another worktree, a commondir naming a directory in the worktree, a fake .git/worktrees structure inside the worktree given the real target, the real link given another target, a commondir file in <common>, an own/config.worktree that is non-empty, a symbolic link or a FIFO, a FIFO at own/gitdir, own/commondir, the .git file or config, no config, a <common>/reftable directory, config, packed-refs, hooks or objects replaced by a symbolic link, a symbolic link inside hooks, a hard link to config, two lines, no gitdir prefix, non-UTF-8 bytes, a symlinked .git and a missing commondir; a .git directory gets one --bind of itself and no .git gets (None, []); a missing <common>/logs is created and bound; remove_planted_git_links removes exactly the planted links under own, refs, logs and objects without following a linked folder, logs each, leaves regular files and link targets unchanged, and logs the refusal and removes nothing for a fake link, skips a name that vanishes mid-walk, removes links hidden under a folder chmodded 0300, removes a link at the bottom of a 1,100-level chain and beside a chain past PATH_MAX, and one past 2,000 sibling folders, each under a 64-descriptor limit, returns normally and keeps sweeping logs when a refs folder loses its access mid-walk, removes the link at the own/logs reflog of a 29-level refs/worktree ref own/HEAD names so a later salvage writes nothing through it, and, when <common>/refs/heads is swapped for a link after <common>/refs is listed, touches nothing outside and removes the swapped-in link, and at the lstat-to-chmod and chmod-to-open windows leaves the 0600 folder the link names at 0600; with a stand-in bwrap binary the gate and agent argv each carry the ten entries in ordered_binds order, a read-only packed-refs and no writable bind of <common>, a refused link gives the gate never_started naming the worktree and reason, a refused link or a missing target gives the agent AdapterError with the agent process never started, and a link planted during a gate run, by a stand-in that leaves a marker, or during a host-backend agent attempt is gone after it; _seed_node_home writes maintenance auto = false and gc auto = 0 beside the salvage identity; with bwrap, the agent stub's commit, amend, branch and back, stash and pop, soft reset, status, log and conflicting cherry-pick then abort each exit 0, CHERRY_PICK_HEAD does not verify after the abort, its last commit is the node branch tip, its config line, commondir file and post-checkout hook are absent from the real .git afterwards, its rewrites of the .git file and both link files fail and leave them byte-identical, the same holds for a gate, a COMMIT_EDITMSG link the stub or gate plants is gone afterwards, and in a target with extensions.worktreeConfig, the geometric maintenance strategy and 30 loose branches, where a plain pack-refs on a copy removes the loose files, the stub's commit exits 0, its pack-refs exits nonzero, its config.worktree write fails, and every branch still resolves.
      decision: spec.md FR-001 to FR-008 and FR-013; Bryan 2026-12-12 7:22 PM, '6. A', and about 10:11 PM, 'Yes'; 2026-12-13 about 7:10 AM, '5. Yes' (the gate's IX exception)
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
      assertion: Gates behind the boundary still run, and its direct ordered_binds call still gets triples back as before, unedited.
      decision: spec.md FR-003 and FR-005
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
      decision: spec.md FR-001 and FR-007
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
    - path: tests/test_155_us1_codex_gateway.py
      status: existing
      disposition: preserve
      assertion: The seeded node .gitconfig still names the salvage author and email, unedited.
      decision: spec.md FR-003
    - path: tests/test_config.py
      status: existing
      disposition: preserve
      assertion: The Antigravity home still receives only the seeded .gitconfig, naming Ergane Factory, unedited.
      decision: spec.md FR-003
    - path: tests/test_101_declared_caches.py
      status: existing
      disposition: preserve
      assertion: The declared caches still reach both sandboxes through their own --setenv entries, unedited.
      decision: spec.md FR-003
    - path: tests/test_us1_long_lived_token.py
      status: existing
      disposition: preserve
      assertion: The token's --setenv still follows --clearenv, and no API key appears in factory code, unedited.
      decision: spec.md FR-003
    preserved_behavior:
    - A linked worktree's commits, amends, branches, stashes, resets and aborts still succeed inside the agent sandbox, and gates still run in it.
    - A worktree whose .git is a directory and not a link, and one with no .git, get exactly the binds they get today.
    - The target working tree's read-only bind and its skip rule are each sandbox's own and unchanged.
    - A refused attempt is named, through the existing ToolchainError paths.
    - ordered_binds emits every entry but the overlay exactly as before.
    - The gate's environment is unchanged, and the seeded .gitconfig still carries the salvage identity.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py tests/test_us3_boundary.py tests/test_us4_boundary.py tests/test_us5_gates.py tests/test_a_gate_that_writes_does_not_pass.py tests/test_gates.py tests/test_adapter.py tests/test_164_us2_sandbox_launch.py tests/test_an_agent_reaches_the_toolchain_its_gates_reach.py tests/test_235_disk_backed_sandbox_temp.py tests/test_275_us3_the_sandbox_reaches_only_the_keyring.py tests/test_142_us1_boundary_never_started.py tests/test_101_declared_caches.py tests/test_us1_long_lived_token.py tests/test_155_us1_codex_gateway.py tests/test_config.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, each host step on Bryan''s yes (plan, Operator steps after landing). First, no epic open on an older build. Then a read-only check of every target clone and every live node worktree: its config keys against the expected list, remote.origin.url against the recorded repository, every config.worktree (the main worktree''s absent or empty), <common>/info, non-sample hooks, links and hard links in <common>, a commondir file in a main .git, every worktrees/*/commondir, links under worktrees, refs, logs and objects, and each worktree''s link against its own target clone, reported to Bryan. Then maintenance.auto false and gc.auto 0 in every target clone''s own config, plate-solver''s on Bryan''s word, and for every target onboarded later before its first node. Then bwrap 0.10 or later with kernel 5.11 or later on the worker host. One worker deploy at the landing tip, with no attempt in flight, carries all three stories. The first node attempt after it lands its work, or is refused naming its link.'
    writes:
    - factory/verify/gates.py
    - factory/workgraph/adapter.py
    - tests/test_291_us1_a_nodes_sandboxes_cannot_change_the_targets_git_configuration.py
    - specs/291-a-node-cannot-plant-git-config-or-hooks-that-run-outside-its-sandbox/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
  US2:
    tests:
    - path: tests/test_291_us2_the_workers_git_runs_no_planted_fsmonitor_or_hook.py
      status: new
      disposition: add
      assertion: safe_git_env() returns exactly GIT_CONFIG_COUNT=4, GIT_CONFIG_KEY_0=core.fsmonitor, GIT_CONFIG_VALUE_0=false, GIT_CONFIG_KEY_1=core.hooksPath, GIT_CONFIG_VALUE_1=/dev/null, GIT_CONFIG_KEY_2=maintenance.auto, GIT_CONFIG_VALUE_2=false, GIT_CONFIG_KEY_3=gc.auto and GIT_CONFIG_VALUE_3=0, a new dict each call; in a scratch target with an origin whose planted fsmonitor and post-checkout, pre-commit and post-commit hooks leave markers under plain git, worktree.ensure, _is_dirty, _git, _git_bytes, _has_commit, _is_ancestor, _commits_behind, _branch_exists, _has_remote, _repo_identity and worktree.salvage, then diffcheck's _git, worktree_snapshot's _git, the detector's _git and git_evidence's _git leave no marker; every subprocess call in the five modules whose argv list starts with git passes env=, and the expression building each environment has a safe_git_env() call as its right-most operand; _git with env_extra GIT_CONFIG_VALUE_0=true and X_TEST=1 passes X_TEST, GIT_TERMINAL_PROMPT=0 and GIT_CONFIG_VALUE_0=false and nothing outside the scrubbed allowlist, the extras and the nine.
      decision: spec.md FR-009 and FR-010; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_worktree.py
      status: existing
      disposition: preserve
      assertion: Every worktree test passes unedited.
      decision: spec.md FR-010
    - path: tests/test_worktree_ownership.py
      status: existing
      disposition: preserve
      assertion: Worktree ownership checks pass unedited.
      decision: spec.md FR-010
    - path: tests/test_118_stale_base_is_rebuilt.py
      status: existing
      disposition: preserve
      assertion: A stale base is still rebuilt, unedited.
      decision: spec.md FR-010
    - path: tests/test_landed.py
      status: existing
      disposition: preserve
      assertion: The landed reader still reads through worktree._git, unedited.
      decision: spec.md FR-010
    - path: tests/test_us1_detector.py
      status: existing
      disposition: preserve
      assertion: The detector's git reads pass unedited.
      decision: spec.md FR-010
    - path: tests/test_detector_reports_removals_only.py
      status: existing
      disposition: preserve
      assertion: The detector still reports removals only, unedited.
      decision: spec.md FR-010
    - path: tests/test_diff_size.py
      status: existing
      disposition: preserve
      assertion: diffcheck's measurements pass unedited.
      decision: spec.md FR-010
    - path: tests/test_diffcheck.py
      status: existing
      disposition: preserve
      assertion: diffcheck's status and diff reads pass unedited.
      decision: spec.md FR-010
    - path: tests/test_237_qualification_pair.py
      status: existing
      disposition: preserve
      assertion: The worktree snapshot and git evidence reads pass unedited.
      decision: spec.md FR-010
    - path: tests/test_238_complete_review_input.py
      status: existing
      disposition: preserve
      assertion: git_evidence's capture passes unedited.
      decision: spec.md FR-010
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
      assertion: Each of session-brief.py, wake.py, act.py and session-hook.py defines a module-level SAFE_GIT_ENV equal to the five entries and imports only the standard library; in a scratch checkout whose planted fsmonitor and post-checkout hook leave markers under plain git, git status --porcelain and git worktree add through the brief's run, the wake's run_read, act.py's run and the session hook's run succeed and leave no marker; with the parent carrying its own GIT_CONFIG_COUNT=1, GIT_CONFIG_KEY_0=x.y and GIT_CONFIG_VALUE_0=z, each runner's env equals {**os.environ, **SAFE_GIT_ENV} exactly, and act.py's run with extra_env GIT_CONFIG_VALUE_0=true and TURN_TEST=x passes exactly {**os.environ, **extra_env, **SAFE_GIT_ENV}.
      decision: spec.md FR-011 and FR-012; Bryan 2026-12-12 7:22 PM, '6. A'
    - path: tests/test_282_us1_a_turn_acts_through_one_script.py
      status: existing
      disposition: preserve
      assertion: act.py's runner still uses the fixed wrapper with positional argv, its cwd, stdin, timeout and extra_env entries, and the module still imports only the standard library, unedited.
      decision: spec.md FR-011 and FR-012
    - path: tests/test_280_us1_a_wake_records_the_floor.py
      status: existing
      disposition: preserve
      assertion: The wake's reads and records pass unedited.
      decision: spec.md FR-011
    - path: tests/test_286_us2_a_repository_brief_reads_its_own_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief still reads its own checkout, unedited.
      decision: spec.md FR-011
    - path: tests/test_286_us11_the_brief_and_hook_run_without_a_checkout.py
      status: existing
      disposition: preserve
      assertion: The brief and the hook still run without a checkout, unedited.
      decision: spec.md FR-011
    - path: tests/test_285_us2_each_prompt_is_recorded_and_reconciled.py
      status: existing
      disposition: preserve
      assertion: The session hook still records and reconciles prompts, unedited.
      decision: spec.md FR-011
    - path: tests/test_286_us10_the_operator_scripts_ship_in_the_package.py
      status: existing
      disposition: preserve
      assertion: The scripts still ship in the package and run from it, unedited.
      decision: spec.md FR-012
    - path: tests/test_282_us3_the_wake_runs_turns_in_two_lanes.py
      status: existing
      disposition: preserve
      assertion: Every turn's argv and every hold pass unedited.
      decision: spec.md FR-011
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
      - 'release owner: Operator. The same worker deploy as US1 carries this story, since the brief and the session hook run from the deployed tree through ergane operator run and the wake and act.py from the deployed tree too; the first session start after it is the check that the brief still prints. 289 is amended before its pull request merges (plan, Dispatch).'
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
