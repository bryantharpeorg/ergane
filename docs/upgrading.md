# Upgrading from 0.7

This page takes an Ergane 0.7.0 installation to 0.9.0. Ergane has no update
command yet, so each step is done by hand. The same steps take an installation
to a later tag: use that tag wherever this page says `v0.9.0`, and read its
release notes too.

The [0.8.0](releases/0.8.0.md) and [0.9.0](releases/0.9.0.md) notes list
everything that changed. This page covers only what an installation has to do.

## What changes for an installation

- **No store migrates.** The findings, usage, verification and attestation
  stores keep their schema versions. 0.9.0 reads the files 0.7.0 wrote, and
  0.7.0 still opens them after 0.9.0 has written to them. One kind of new
  row is the exception, under [Rollback](#rollback).
- **No file is renamed.** `~/.config/ergane/config.toml`, the persona registry
  and each repository's `ergane.yaml` keep their names and formats. The legacy
  `factory.yaml` name is still honored, with the same warning as in 0.7.0.
- **No verb is renamed or removed.** 0.9.0 adds one verb, `attestation intake`.
- **The units and schedules do not change.** `ergane worker install` writes the
  same units as in 0.7.0, and the roadmap schedule that `ergane init` created
  takes the same input. There is nothing to reinstall.
- **Three steps are yours.** Reinstall the CLI from git, deploy a new worker
  version, and refresh the operator skills if you installed them.

> **Codex on a subscription runs one builder at a time per host.** Every epic
> on the host whose builder is Codex on a ChatGPT subscription shares one
> Codex owner, whatever repository it builds. A second Codex builder waits
> until the first returns, so several repositories' epics on Codex run one
> after another, not side by side, and each waits as long as the builders
> ahead of it take. Ergane does not yet say so when a builder is waiting: in
> `ergane build status` the waiting story still reads `PENDING` at attempt 0,
> with its persona and base already filled in. To keep repositories moving in parallel, give some stories
> a builder that is not Codex, such as a gateway persona, and keep Codex for
> the stories that need it. On a repository other than
> `bryantharpeorg/ergane` or `bryantharpeorg/plate-solver`, a Codex
> subscription builder also needs a launch allowance; see
> [Deploy the worker](#deploy-the-worker).

## Before you start

1. **See what is running.**

   ```bash
   ergane status
   ergane escalations list
   ergane roadmap status <specs-root>
   ```

2. **Stop new work.** Pause each roadmap and each running epic. Nodes already
   in flight finish.

   ```bash
   ergane roadmap pause <specs-root>
   ergane build pause <epic-id>
   ```

3. **Let running epics finish.** A versioned deploy keeps each epic on the
   version it started on, so this is not strictly needed. But an epic running
   across this upgrade was not rehearsed, and a quiet floor is the simple case.
   Answer open escalations or let them expire.

4. **Back up the stores and config.** Copy them while nothing is writing, and
   copy each SQLite file together with its `-wal` and `-shm` files.

   | What | Where by default | What it holds |
   | --- | --- | --- |
   | Control-plane config | `~/.config/ergane/` | `config.toml`, `personas.yaml` and any `personas.d/` |
   | Runtime root | `ERGANE_ROOT`, else `.ergane/` (or the legacy `.factory/`) where Ergane runs | `doctor.db` (findings), `ledger.db` (usage), `verification.db` (verdicts and escalations), `attestation.db` and the attestation packets |
   | State home | `~/.local/state/ergane/` | the repository registry, the skills manifest, the worker deployments, and the history of a Temporal that `ergane install` manages |

   The usage ledger and the verification store can live elsewhere, through
   `ERGANE_LEDGER_PATH` and `ERGANE_VERIFICATION_DB_PATH`. `ergane env --sources`
   shows where this shell looks. The worker reads its own environment, from the
   `--env-command` given to `ergane worker install`, so check that too.

   For example, with your own paths:

   ```bash
   B=~/ergane-backup-0.7
   mkdir -p "$B"
   cp -a ~/.config/ergane "$B/config"
   cp -a <runtime-root> "$B/runtime"
   tar -C ~/.local/state -czf "$B/state.tgz" --exclude=ergane/supervision/deployments ergane
   ```

   The deployments are left out because a deploy rebuilds them from git. A
   managed Temporal writes its history while it runs, so that copy is only
   consistent with Temporal stopped.

## Get access to the repository

0.9.0 is not on PyPI (D-096), so `uv tool upgrade ergane-cli` does not reach
it. An installation pinned with `ergane-cli==0.7.0` does not move at all.

The repository is private. The host needs `git` and read access to the
repository. For example, with the GitHub CLI:

```bash
gh auth login
gh auth setup-git
```

Check: this prints one line, for the tag.

```bash
git ls-remote https://github.com/bryantharpeorg/ergane refs/tags/v0.9.0
```

Do not put a token in a URL, a unit file or a file in git.

## Upgrade the CLI

```bash
uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.9.0"
```

`--force` replaces the 0.7.0 tool, whether it came from PyPI or from git.

Check:

```bash
ergane --version
uv tool list
```

The first line reads `ergane 0.9.0 (unknown)`. An installation from git carries
no revision, so the part in parentheses reads `unknown`. `uv tool list` shows
`ergane-cli v0.9.0`.

## Deploy the worker

The worker runs from an Ergane checkout, not from the CLI package. A wheel has
no commit to freeze, so the installed `ergane` cannot deploy. Run the deploy
from the checkout, with the checkout's own environment:

```bash
cd <ergane-checkout>
git fetch --tags origin
git switch --detach v0.9.0
uv run ergane worker deploy v0.9.0
```

The deploy starts a versioned worker beside the 0.7.0 one and makes it
current. New epics start on 0.9.0. An epic still pinned to 0.7.0 keeps its
worker until it closes, and then that version is reaped.

Check: the deploy report names the new build as current, and its unit runs.

```bash
systemctl --user status ergane-worker@BUILD_ID.service --no-pager
ergane status
```

Check the worker's environment for two things that matter more in 0.9.0:

- **The Codex owner.** If the environment sets `ERGANE_CODEX_OWNER_PATH` or
  `ERGANE_CODEX_BOOTSTRAP_SOURCE`, it must set both, as absolute paths. With
  only one, an epic with a Codex subscription builder is refused at dispatch.
  Once the worker declares an owner, ordinary dispatch takes it from the
  worker. A Codex subscription attempt with no launch allowance is then refused
  unless its target is `bryantharpeorg/ergane` or `bryantharpeorg/plate-solver`
  (D-077, D-080). On any other target, arm a launch allowance for those epics
  (252).
- **The gate width.** `ERGANE_LOCAL_PROFILE` now reaches the factory gate (259).
  If the environment sets it, make sure it names a width this host can carry.

A host that still runs the pre-versioning `ergane-worker.service` retires it
with `ergane worker migrate` once its epics have closed. This is unchanged from
0.7.0.

## Refresh the operator skills

Skip this step if you never ran `ergane skills install`.

Installed skills are copies, and they do not change when the package does.
After the upgrade, `ergane skills status` reports them `stale`, or `absent` for
a skill the new version adds a file to. On 0.9.0 the Claude entry for an updated
skill, `refine-spec` for one, may read `modified` or `broken-alias` although you
changed nothing; later versions give both clients the same answer.

```bash
ergane skills status
ergane skills install
```

Install rewrites the files it owns and leaves alone files you changed. Keep
any local change you want before you run it.

Check: `ergane skills status` reports `current-filesystem` for every skill.

## Check the installation

Nothing migrates, so these are reads. Each should show what it showed before
the upgrade.

```bash
ergane findings list
ergane usage --by epic
ergane env --sources
ergane spec list <specs-root>
ergane init <repo-path> --check
ergane doctor
```

To read a store's schema version directly, if `sqlite3` is installed:

```bash
sqlite3 <runtime-root>/doctor.db 'select version from schema_version'
```

Both 0.7.0 and 0.9.0 use findings 2, usage 4, verification 13 and attestation 1.

Then resume what you paused:

```bash
ergane roadmap resume <specs-root>
ergane build resume <epic-id>
```

## Behavior that changed

These need no action unless you want the old behavior.

- **Overlapping slices run in parallel.** Two stories whose task slices name
  one file are no longer ordered by default. Derivation names the overlap and
  leaves them parallel. To order them, declare `slice_contention: order` in a
  version 2 `ergane.yaml`, or in a spec's frontmatter (272).
- **Size limits are separate.** A change above 65,536 bytes is admitted with a
  warning. One above 98,304 bytes is refused unless `diff_refusal_bytes` says
  otherwise. The judge reads up to 131,072 bytes (225).
- **A story cannot edit its own spec, plan or tasks.** Such a change is refused
  before it lands (137).
- **Builders stop at their development checks.** The factory runs the declared
  gates after the builder returns, and a builder gets no factory CLI (269, 276).
- **A long forge outage pages.** `--forge-unavailable-after-s` sets how long,
  30 minutes by default (256).

## Wait before you use new manifest keys

The worker parses a node's `ergane.yaml` with its own parser. A 0.7.0 worker
refuses a key it does not know, such as `slice_contention`, and so does a 0.7.0
CLI. Its roadmap refuses an unknown spec frontmatter key the same way. Add a
new key only once no 0.7.0 worker serves an open epic.

## New and opt-in

The upgrade turns none of these on.

- **Claude subscription builders.** They pass builder readiness, and may
  declare `reasoning_effort` (D-085). See [builder effort](builder-reasoning-effort.md).
- **Antigravity builders.** Google's `agy` is a third runner (275). The worker
  host needs `agy` 1.5.25 or newer, `xdg-dbus-proxy` and an unlocked desktop
  keyring. See [Antigravity as a builder](antigravity-builder.md).
- **Per-target personas.** A file at `personas.d/<repo-dir>.yaml` beside the
  persona registry replaces each persona it names, whole, for the repository
  whose directory has that name (D-079). Other repositories see the registry
  unchanged. 0.7.0 ignores the folder.
- **Internal repositories.** An organization-owned internal repository can be a
  target (270).
- **Edges that name what they carry.** A spec may name what each dependency
  edge consumes (272). A spec that names none is read as before.
- **Landed-story evidence.** With packets on, Ergane attaches a landed story's
  CI evidence and rolls up a landed spec (274). The `attestation intake` verb
  collects the evidence by hand.
- **The operator.** In 0.9.0 the stateless operator (280 to 282) is repository
  tooling, not part of the package, and it serves the Ergane repository only.
  Spec 286 makes it serve every repository Ergane builds, ships its session
  scripts in the package and adds an `operator install` verb that wires a
  repository. `ergane operator --help` lists `install` once your installation
  has it. See [operator tooling](../operator/README.md).

## Past 0.9.0

A later tag carries more. Commits after 0.9.0 already add these:

- Agent homes are kept under the runtime root, in `homes/<epic>/<node>`. They used
  to be made in the directory the worker was started from, whatever `ERGANE_ROOT`
  said, and went away with the worker version that made them. Now they stay until
  you delete them, so watch the disk.
- A worker started from an installed package, with no `ERGANE_ROOT` or a relative
  one, refuses to start. Its stores and agent homes were inside `site-packages`,
  where an upgrade deletes them. Before you upgrade such an installation, stop the
  worker and move the `.ergane` directory out of `site-packages`. Then set
  `ERGANE_ROOT` to its new absolute path in the output of the environment command
  you give to `ergane worker install`. The refusal names the directory.
- `ergane worker deploy` keeps `deployments/current`, a link to the build it
  last made current, and the reaper spares that build (286).
- `ergane operator run <script>` runs the operator scripts packaged with the
  CLI (286).
- A factory node's diff that touches `operator/bounds.yaml` is refused, in
  every repository Ergane builds (286).
- The findings store moves to schema 3 the first time a command opens it for
  writing. Each event then keeps its own refs, and `ergane findings list --repo`
  reads them. 0.9.0 still opens and writes that store.
- The stack probe watches the worker version that gets new work, so a host with
  only versioned workers reads as healthy when they are. It asks about a Temporal
  unit only where the host has one.
- A version 2 `ergane.yaml` may list its generated files, such as a lockfile, under
  `generated_paths`, so that they no longer count against the size limit (D-139).
  Deploy the worker and let every epic you started before that deploy finish, and
  only then land the key: those epics keep the older worker, which refuses it and
  then runs no gate. See [files a tool writes](getting-started.md#files-a-tool-writes).
- `ergane build start` and `ergane build ship` refuse a graph that holds a story
  already on the landing branch, unless its spec text has changed. They print the
  `--delta` command to use instead, and `--rebuild-landed` starts the graph
  anyway. See [`ergane build`](cli/build.md#ergane-build-start).
- A packaged engine names its build by version. If you upgrade one from 0.8.0 or
  earlier past 0.9.0, end any open roadmap run first: a run recorded that long ago
  can stop replaying.
- A reaped worker version's usage ledger, verdicts and transcripts are moved to
  `reaped-evidence/` under the supervision home before its checkout is removed.
  See [`ergane worker`](cli/worker.md).
- A Codex subscription builder needs a declared owner (D-137). A worker that sets
  neither `ERGANE_CODEX_OWNER_PATH` nor `ERGANE_CODEX_BOOTSTRAP_SOURCE` used to
  run one on the login in `$CODEX_HOME` or `~/.codex`. It now refuses the launch
  and names both variables, and no builder uses that login. A judge on a Codex
  subscription is not changed: it still runs on the worker account's own login.
- An expired Claude login is noticed. A worker with no `CLAUDE_CODE_OAUTH_TOKEN`
  that finds an interactive login whose access token has expired refuses each
  Claude subscription attempt before it starts, without charging the story, and
  names both remedies. Earlier versions could not read the expiry and launched
  the attempt to fail. A worker that has the token is not affected.
- A sandboxed builder can ask a question and carry on (D-134). Its question used to
  stay in the sandbox, so every question ended the attempt. A builder now waits up
  to 30 minutes for the answer before it does that. `ergane build answer` also
  reaches a builder that is still waiting. When the attempt that asked is over and
  did not end on that question, the question is closed and an answer is refused.
- An attempt whose provider refused every request for a limit (429) no longer
  spends one of the story's attempts. After several in a row the operator is
  asked, and silence pauses the epic instead of ending the story.
- A Claude Code or Codex builder whose account runs out of its usage window no
  longer fails its story. The work so far is kept, `ergane build status` says when
  the next attempt starts, and no attempt is charged. The fourth such stop in a row
  asks the operator, and silence pauses the epic. A gateway model's limit reached in
  the middle of an attempt still counts as an ordinary failure.
- A builder that has gone quiet says so. When its output, its session files and the
  CPU time of its processes have not moved for 15 minutes, `ergane build status`
  shows it, and after 30 minutes the operator gets one message for that attempt. A
  hung agent used to read as running until its time limit. Nothing ends it earlier
  than before.
- Builder readiness looks for the executable each runner starts, so a Claude Code
  builder needs `claude` on the worker's `PATH`. It used to look for one named
  `claude-code`, which does not exist. If you made a `claude-code` link to get
  past that, you can remove it once no older worker version is running.

## Known gaps

- There is no update command yet. Each upgrade is this page, by hand.
- An installation from git reports its revision as `unknown`.
- In 0.9.0 the stack probe still watches only `ergane-worker.service`. A host
  with only versioned workers reads as degraded while they are healthy.
- These steps were rehearsed in a container with no Temporal, systemd, GitHub
  access or gateway. The rehearsal installed 0.7.0, wrote its config, a joined
  repository, skills and all four stores, upgraded, read everything back and
  rolled back. It did not deploy a worker, run an epic across the upgrade, or
  use the container engine.
- Docker/container operation is still not supported.

## Rollback

The stores need no rollback: 0.7.0 opens what 0.9.0 wrote. One kind of row
is new. 0.9.0 records a gate that never started as `NEVER_STARTED`, a gate
status 0.7.0 does not know, so 0.7.0 cannot read that attempt's evidence, for
example in `ergane build attempts <epic-id>`. Restore the backup if 0.7.0 must
read it.

1. **The CLI.** Reinstall 0.7.0.

   ```bash
   uv tool install --force "git+https://github.com/bryantharpeorg/ergane@v0.7.0"
   ```

2. **The worker.** Deploy 0.7.0 again from the checkout. New epics then start
   on 0.7.0, and an epic started on 0.9.0 stays there until it closes. This
   step was not rehearsed.

   ```bash
   cd <ergane-checkout>
   git switch --detach v0.7.0
   uv run ergane worker deploy v0.7.0
   ```

3. **The config.** Before 0.7.0 reads them, remove what it does not know:
   new `ergane.yaml` and spec frontmatter keys such as `slice_contention`,
   `agent: antigravity` personas, and `reasoning_effort` on a Claude persona.

4. **The skills.** Run `ergane skills install` again. It puts back 0.7.0's
   copies, and `ergane skills status` then reports `current-filesystem`.

5. **Last resort.** Stop Ergane and restore the backup.
