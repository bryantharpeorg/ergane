# Ergane in a container

The container tier is the *contained/removable/portable* tier: the same engine
that runs natively under systemd user units, packaged so it can be started and
discarded without touching the host's service state.  On Linux, the native tier
remains the recommended default; choose the container when you want full
encapsulation, or when the host has no usable systemd user session.

It needs a source checkout. Releases publish no engine image, so
`ergane install` builds one from the repository it was installed from. An
install from a wheel has nothing to build: it does not ask about the container,
and it refuses `--engine=container` before it writes anything.

## The port the engine answers on

The engine runs its own Temporal server and publishes it on 127.0.0.1, on the
port your commands dial: the one in `temporal.address`, or 7233 when
`temporal.mode` is `managed`. If something else is already listening there, such
as the native tier's Temporal, `ergane install` refuses before it writes the
compose project. Stop the other server, or answer `external` to the temporal
mode question and give an address on a free port.

## Same-path mounts are the invariant

Every bind mount in the generated compose project must use the **same absolute
path on the host and in the container**.  This is not a convenience: git stores
absolute paths in `.git/worktrees/<name>/gitdir` and in each worktree's `.git`
file.  When those paths are identical on both sides, a worktree created on the
host can receive commits from inside `bwrap` inside the container and read as a
clean checkout on the host immediately afterwards.

The supervisor checks this before starting any child (FR-009,
`factory/supervision/container_supervisor.py:_check_same_path_registry`).  If a
registered repo's recorded path is not a directory, the container refuses and
names both remedies, verbatim (`SAME_PATH_REMEDIES` in that module, quoted here
and held to it by `tests/test_container_supervisor.py`):

```text
remedies: run `ergane init <repo path>` on the host, which regenerates the
engine container's mount list with that repo at its own path and reconciles
the engine; or, if the recorded path is stale rather than merely unmounted,
rebuild the registry with `ergane repo rebuild <repo path> ...`
```

`ergane init` is named first because it is the verb that fixes the case that
actually happens: a repo joined after the engine came up is registered but not
yet mounted, and `ergane init <repo path>` regenerates the project's mount list
and reconciles the engine in one command (spec 104, US6).  Rebuild remains the
remedy for the other case — a recorded path that is stale rather than unmounted,
where no mount would help because the registry is what is wrong.

## Preserve the state and supervision mounts

The Ergane state root normally lives at `/home/<operator>/.local/state/ergane`.
Its `supervision` subdirectory holds generated supervision artifacts and frozen
native-worker deployments. Temporal history is a sibling of that subdirectory,
not a file inside it:

- Native managed Temporal: `<state root>/temporal/dev.db`.
- Generated container project: `<state root>/temporal/engine.db`.

The generated compose project mounts both the state root and supervision home,
plus the resolved configuration directory and registered repositories at their
same absolute paths. Keep those declarations intact. The **state-root** mount
preserves `engine.db` across container recreation; mounting only the supervision
subdirectory does not. Check the actual generated database path and volume
coverage when using non-default locations.

The engine's worktrees and the databases that record its attempts are on that
mount too, in `<state root>/engine-runtime`: `verification.db`, `ledger.db` and
`attestation.db`. That is not the folder a native worker uses, so one host can run
both tiers without either overwriting the other's records. The host's `ergane`
commands read whatever your own shell names, so `ergane install` ends by printing
the four `export` lines that point them at the engine's.

The generated `.env` names all four paths. What it names wins over the same
variables in the shell you run Ergane from, except `HOME`, which the `docker`
command needs. That includes `TEMPORAL_NAMESPACE`, when the config
declares one. An engine first started from a shell that exported another namespace
moves to the configured one at the next `ergane install`: a roadmap or schedule in
the old namespace has no worker from then on, so start it again in the new one.
Where your shell exports another Temporal than the engine's, `ergane install`
prints those `export` lines as well.

The engine's `PATH` is always its image's own, which leads to the interpreter the
factory runs on. Neither your shell's nor one you put in `.env` reaches it. To
change it, [extend the image](#extending-the-image-for-target-toolchains).

If you changed `.env` or `compose.yaml` yourself, `ergane install` keeps your
version. Should the engine then run without one of the four paths, the install
says which lines are missing, in place of the exports.

An engine installed before this was so kept those databases inside the container,
under `/opt/ergane/.factory` and `/opt/ergane/.ergane`, and they are lost when the
container is replaced. So `ergane install` and `ergane init` refuse to replace it
while that container exists, running or stopped, unless you put a mount of your own
over `/opt/ergane/.factory`. Once no build is in flight, copy
both folders out if you want the old rows, from the generated project's directory.
A folder the engine never made is reported as missing. Then remove the container
and install again, which puts the new databases on the mount:

```bash
docker compose cp ergane:/opt/ergane/.factory ./old-engine-factory
docker compose cp ergane:/opt/ergane/.ergane ./old-engine-ergane
docker compose down
ergane install
```

If you edited that `compose.yaml`, `ergane install` keeps your version. Before you
run it, add `ERGANE_ROOT`, `ERGANE_VERIFICATION_DB_PATH`, `ERGANE_LEDGER_PATH` and
`ERGANE_ATTESTATION_DB` to the file's `environment:` list. The install writes their
values to `.env`.

`ergane engine upgrade` does not regenerate the project, so it refuses such an
engine in any case.

The two engine tiers deliberately use different Temporal databases. Switching tiers
does not migrate workflow history. Do not point two running Temporal servers at
one file or copy a live SQLite database as an upgrade step. A history migration
requires a separately planned, quiescent backup/restore and recovery check.

## Remotes: HTTPS to github.com, never an SSH alias

A repository the container builds needs an `origin` that names `github.com` over
HTTPS. The container has no SSH agent and no `~/.ssh`, so an SSH remote cannot
authenticate there. A host alias such as `git@github-personal:owner/repo.git`
fails earlier still: `gh` reads `.git/config` itself, ignores `url.insteadOf`,
and resolves an alias only through a readable `~/.ssh/config`. On the host, in
each registered clone:

```bash
git remote set-url origin https://github.com/<owner>/<repo>.git
```

`ergane init --check`, `ergane repo onboard` and every epic start refuse such a
remote on the `repo_read` line and print this command.

The generated project does not deliver a GitHub credential, and `~/.config/gh` is
not mounted. It does not pass `GH_TOKEN` or `GITHUB_TOKEN` into the engine
either, so exporting one before you start it logs nothing in. A landing needs a
credential twice, for `gh`, which opens and queues the pull request, and for
`git push`. Store one login in the container's own `HOME` and both use it.

That takes three commands. Docker creates the engine's `HOME` and its `.config`
as root while the engine runs as you, so nothing can be stored there until the
first command opens both. With the engine running and the token in a file, run
them on the host, in the generated project's own directory,
`<state root>/supervision/container`:

```bash
docker compose exec -u root ergane sh -c 'mkdir -p "$HOME/.config" && chmod 1777 "$HOME" "$HOME/.config"'
docker compose exec -T ergane env -u GH_TOKEN -u GITHUB_TOKEN gh auth login --hostname github.com --with-token < token.txt
docker compose exec -T ergane gh auth setup-git
```

All of it lasts through a restart, but only as long as this container does.
Upgrading the engine replaces the container, and so does joining another
repository with `ergane init`. Run all three again after either.

A project that does put `GH_TOKEN` or `GITHUB_TOKEN` in the engine's environment,
as `container/compose.demo.yaml` does with the first, logs in `gh` and nothing
else. `ergane install --verify` checks the login with the same environment the
factory's own `gh` calls get, so it passes, but `git push` never sees either
variable and still needs the login and `gh auth setup-git`. Running only
`gh auth setup-git` while `GH_TOKEN` is set looks enough and is not: git then
asks `gh` for a login, and that `gh` cannot see the variable. No gate and no
builder is given any of these: the token goes only to the factory's own `gh`.

## Confinement artifacts

Two files define the container's sandbox contract:

- `container/seccomp-ergane.json` — a vendored copy of the moby default seccomp
  profile (v28.3.3) with the `clone3` ERRNO rule removed and an unconditional
  allow added for `unshare`, `clone`, `clone3`, `mount`, `umount2`,
  `pivot_root`, `setns`.
- `container/ergane-engine.profile` — a moby `docker-default` AppArmor profile
  plus `abi <abi/4.0>` and explicit `userns`, `mount`, and `pivot_root` allows,
  retaining every `/proc` and `/sys` write deny that docker-default carries.

Both files carry a comment naming their upstream base and version.  They are the
reference configuration; hosts where loading a custom AppArmor profile is
unacceptable can fall back to **config F** (`apparmor=unconfined`) documented in
`docs/container-onramp-research-findings.md`, which depends on a host-loaded
`bwrap` stub that the installer must place.

## Gateway and subscription credentials are different paths

Codex gateway builders use per-attempt gateway keys, not a ChatGPT login. See
[Codex gateway setup](codex-gateway-setup.md); an operator's session provider,
the builder's runner/route, and the independent judge remain separate choices.

A copied subscription credential is a separate writable file, **not an
independent login or refresh-token stream**. Copies can still interfere when
the provider rotates a token, and throwing away a refreshed copy loses the
state needed by the next attempt. Do not use file copying as evidence that
concurrent subscription attempts are safe.

Never bind-mount a credential into the engine as a single file. The client
refreshes a login by writing a new file and renaming it over the old one, and a
file mount stays on the file it started with. The engine then reads the login as
it was when the container started, long after it has expired, and nothing in the
container says so.

A Claude subscription persona runs in the engine on the long-lived token alone.
Export it in the shell that runs the install:

```bash
export CLAUDE_CODE_OAUTH_TOKEN="$(cat <your private token file>)"
ergane install
```

`claude setup-token` mints the token. The generated project passes the variable
by name, so its value is in neither `compose.yaml` nor `.env`. Only subscription
builders and the Claude subscription judge receive it, never a gate or a gateway
builder. Without it, `ergane install` names the personas the engine cannot run.
`ergane engine upgrade` and `ergane init` start the engine again from the shell
they run in, so export the token there too. Without it the engine loses the token
it had, and both commands name the same personas.
A Codex or Antigravity subscription persona has no login in the engine at all,
and the install names those too.

OpenAI's [managed-account automation guidance](https://learn.chatgpt.com/docs/auth/ci-cd-auth)
requires preserving the credentials refreshed by Codex and serialized use of
the credential stream on trusted private infrastructure. It is distinct from
the gateway procedure. Credential ownership, host/container delivery and the
applicable target-policy qualification must be established before enabling a
subscription rung; this container guide does not establish them. Do not mount
your interactive operator's writable Codex home into builders.

## Extending the image for target toolchains

The base image ships the factory's own toolchain (Python, uv, Node.js, Git, the
GitHub CLI and agent CLIs). `gh` comes from GitHub's own package repository, and
the image build fails when the one it installed cannot answer the landing
poller. Check the actual image's pinned CLI versions and supported sandbox
layout; a working host CLI is not proof of the container's tools. Repositories
that need system libraries or languages outside that set can extend the image
with:

```dockerfile
FROM ghcr.io/bryantharpeorg/ergane:X.Y.Z
USER root
RUN apt-get update && apt-get install -y libpq-dev
RUN PLAYWRIGHT_BROWSERS_PATH=/usr/local/ms-playwright \
    npx --yes playwright install --with-deps chromium
USER 1000:1000
```

Releases since 0.6.0 publish no engine image. For those, start from the one
`ergane install` built from your checkout: `FROM ergane-local:X.Y.Z`.

Give the result a name of your own and the version it was built from, then
install the engine from it:

```bash
docker build -t my-team/ergane:X.Y.Z .
ergane install --engine-image my-team/ergane:X.Y.Z
```

The name is yours to choose, except the published image's,
`ghcr.io/bryantharpeorg/ergane`. The tag has to be the CLI's version. Later
runs of `ergane install`, `ergane engine install` and `ergane init` keep the
image; `--engine-image ergane-local:X.Y.Z` puts the ordinary one back. After you
upgrade the CLI, rebuild your image from the engine image of the new version and
name it again. `ergane engine upgrade` refuses to replace an image of your own,
because the published one has none of what yours adds.

**An add-on has to live under `/usr`.** The sandbox shows a gate or a builder the
image's `/usr`, read-only, the worktree, the command-line tools the factory
resolves by name, and the `caches:` the target declares. Nothing under `/opt` is
there, although many SDKs install to it: in this image `/opt` holds the factory
itself, which a builder is not given.

**Nothing installed under `HOME` reaches a gate.** Each gate runs with its own
new, empty `HOME` (a tmpfs), which is gone when the gate ends. So a browser, an
SDK or a global package that the image build, the agent or an earlier gate put
there is missing when the gate runs, however often it is installed again. This
is the same on a native worker. Put it in one of three places instead. A browser
that Playwright downloads is the example here.

1. **In the image, under `/usr`,** as the example above does. Name that path in
   the gate command too:
   `PLAYWRIGHT_BROWSERS_PATH=/usr/local/ms-playwright npx playwright test`.
   An `ENV` line in the Dockerfile is not enough, because a gate or a builder is
   passed only a short, fixed list of the worker's variables.
2. **In the worktree, git-ignored.** The worktree does reach the gate. Name the
   path in the gate command here as well. The download is repeated for every new
   worktree.
3. **In a directory the target declares under `caches:`.** The sandbox mounts it
   writable and sets the variable for you, so the gate command stays plain:

```yaml
version: 1
runtime: bwrap
gates:
  test: npx playwright test
caches:
  - path: ~/.cache/ms-playwright
    env: PLAYWRIGHT_BROWSERS_PATH
```

A declared cache has three limits. Its path must be under the home directory of
the user the worker runs as. The directory must already exist there: when it does
not, the gate still runs, without the cache, and only the worker's log says so.
And inside the container it lasts only as long as the container, unless you mount
it.

The tag `X.Y.Z` is always equal to the CLI version. The engine reports the
version of the code installed in its image, whatever the image is called, and
the startup handshake refuses to run a mismatched one and prints both remedies —
the exact `docker pull ghcr.io/bryantharpeorg/ergane:<cli>` command to run, and
`ergane engine upgrade` — plus the absolute path of the stale identity record
to remove if the engine is gone. Both remedies need a published image, and no
release since 0.6.0 has one. Without it, wait until no build is in flight, then
re-run `ergane install` from a source checkout of the CLI's version. That builds
the image locally and replaces the running engine.

**Replacing the engine loses every attempt running in it.** So `ergane install`
and `ergane init` first ask the running engine whether an epic is open. While one
is, or while they cannot read the answer, they do not replace it. Where the
project would change, they refuse and leave it as it was. Where it would not, they
leave the engine running and say so, because Docker replaces a container for
other reasons too: a rebuilt image, a file you edited, or another `TERM` or token
in your shell. Run `ergane install` again once nothing is in flight. To
replace the engine anyway, stop it first with the `docker compose … stop`
command they print. Commands you give to Docker yourself have no such check.

## Verbs the container does not support

Choose and manage the container tier from the host's `ergane install` flow, or
finish an install that saved its answers with `ergane engine install`.
Do not use `ergane worker install` or native `worker deploy` inside the container;
those commands require host systemd-user supervision and a native checkout.
Container-safe configuration/verification paths are separate from installing
host units. Operate the generated compose project, not a newly invented compose
file or an unversioned worker started alongside it.

## The reference compose is a reference

`container/compose.reference.yaml` is the shape the generator emits, checked into
the repository so the drift tests can prove no required key is removed.  Your
operational project is produced by `ergane install` (spec 104), which substitutes
the actual state root, supervision home, registered repos, and per-repo
same-path mounts from the interview answers.

## What the log shows

`docker compose -f <generated compose.yaml> logs ergane` prints the engine's log,
the worker's and the Telegram bridge's lines together. For every story it has one
line when an attempt starts, one when it ends, one for each gate and one for the
judge's verdict:

```text
INFO:factory.activities.agent_activities:042-a-spec/us1 attempt 1: codex starting on the gateway route with model builder; transcript in /…/transcripts/042-a-spec/us1/attempt-1
INFO:factory.activities.agent_activities:042-a-spec/us1 attempt 1: ended completed; transcript in /…/transcripts/042-a-spec/us1/attempt-1
INFO:factory.activities.verify_activities:042-a-spec/us1 attempt 1: gate test FAIL (exit 1) in 41.7s
INFO:factory.activities.verify_activities:epic-042-a-spec: judge PASS from model judge for scoring job us1:2:score
```

What an agent said, what a gate printed and what the judge wrote are not in the
log. The transcript directory those lines name holds the first. For a story that
failed, [`ergane build why <epic> [<node>]`](cli/build.md) prints that directory
with the gates' output and the judge's feedback. A Telegram poll that worked is
left out of the log; one that failed, and every message sent, is in it.

## Upgrading the engine

The intended `ergane engine upgrade` sequence validates the generated project's
ownership, retargets its persisted service image and version to the CLI-matched
published image, then stops the engine, starts that image with the version in
the Compose child's environment, verifies and retains a rollback image. It
refuses open epics unless forced, and refuses changed, unclaimed, missing or
unsupported project artifacts always; force does not bypass ownership.

**Do not use automated container upgrade until its image lifecycle is
qualified.** The repaired boundaries — the persisted project retargeting, the
requested version reaching the Compose child, the pre-stop identity ordering
and the cleanup selection — are covered by committed captured-runner
regressions, and those captures are synthetic: no Docker daemon ran. A real
drained-image upgrade and rollback remains operator qualification before
release. The native versioned-worker deployment path is separate and is not
affected by these specific findings.

**New source under the same version.** The image is built once for each version,
and starting the engine again does not rebuild it. After you update the checkout,
the engine keeps running the code its image was built from. `ergane status` and
`ergane install --verify` say so when the two differ. Once no build is in flight,
rebuild the image, stop the engine and start it again:

```bash
docker compose -f <generated compose.yaml> build
docker compose -f <generated compose.yaml> stop
ergane engine install
```

An image of your own is not built by that file. Rebuild it from a rebuilt engine
image, then run the last two commands.

Before a container upgrade, preserve the resolved configuration and persona
registry, workflow history, verification/usage stores and required attempt
evidence. Record the actual current image reference/digest and intended target.
Do not use `--force` or broad image pruning to get past an unexplained failure.
See the [engine reference](cli/engine.md) for the command's current limits;
an image retained on disk alone is not a tested rollback procedure.
