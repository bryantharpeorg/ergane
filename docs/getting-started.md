# Operator setup

This guide covers the gateway-backed setup path, from prerequisites to a dispatched
epic. For the system overview and a first supervised trial, start with the
[README](../README.md). The [installation reference](cli/install.md) covers the
available model routes and engine deployment choices.

For Codex CLI builders using Ollama Cloud through that gateway, follow the
[Codex gateway setup](codex-gateway-setup.md) alongside this guide. Selecting
Codex as a builder does not change the provider used by your operator session
or the independent judge.

Paths in commands and code spans below are relative to the repository root unless
shown as absolute paths. Choose the installation and deployment path that fits
your environment before running its commands.

The same path is also set as a single illustrated page — the supervised demo
with the ladder it climbs, the six steps, and the trap each one hides — at
[`docs/onramp.html`](onramp.html). Open it in a browser rather than on
GitHub, which renders it as markup. That page is the shorter read and a
historical v0.5.0 record; this page is the fuller one.

## What you must already have

### A LiteLLM gateway, backed by a database

In gateway mode, Ergane dispatches through a LiteLLM proxy. This prerequisite most
often looks satisfied when it is not, so it is worth stating exactly.

**The proxy must be database-backed.** Every attempt runs on its own
model-constrained, TTL'd virtual key: Ergane mints one with `POST /key/generate`,
reads what it spent through `GET /key/info` and `GET /spend/logs/v2`, and revokes
it when the attempt ends. Those endpoints exist only when LiteLLM has a
`DATABASE_URL`. A config-only proxy answers `GET /v1/models` and
`POST /v1/chat/completions` perfectly and returns 404 for all of the rest — so it
passes a casual smoke test and then fails at the first dispatch.

**The proxy must serve every gateway-routed alias the persona registry names.**
That includes each `model` and non-null `fallback` in the selected
`personas.yaml` for personas with `route: gateway`. Deterministic personas
(`agent: none`) need no model; subscription-routed personas use a different
credential path and do not turn their model names into gateway aliases. The one
gateway alias such a persona can name is the judge's `fallback`. Run
`ergane install --requirements` to print the exact set for your registry, or
`ergane install --scan` to see what a candidate endpoint actually offers before
you commit to it.

`llm.mode` takes `gateway` or `direct`, and the control plane accepts either. It
names what `direct` costs at the moment you choose it: the declared key is handed
to every attempt unexpiring, the registry's model bindings become a hint rather
than a gate, and spend attribution goes away entirely, because there is no proxy
to read per-key spend from. Two of those three are security properties rather
than bookkeeping. Put a LiteLLM-shaped gateway in front of the provider and
declare `llm.mode = "gateway"` unless you have decided to give them up. In
`direct` mode `ergane install --verify` fails its `llm` check and says why: there
is no gateway to verify, and it sends the provider nothing.

### A Temporal server

Every build is a Temporal workflow, so the worker, and each command that starts or
follows a build, needs a Temporal server it can reach. `temporal.mode` in the
control-plane config says whose server that is, and there are two answers:

- **`external`** — you already run one. Declare its `address` and a `namespace`
  that already exists on it; both are required, and Ergane does not create the
  namespace for you. A server that needs TLS or an API key takes `tls_enabled` and
  `api_key_env` too: see
  [which Temporal server](cli/install.md#which-temporal-server).
- **`managed`** — Ergane runs one for you, on this host. It needs a systemd user
  session. You declare the mode and nothing else: `ergane worker install` writes
  and starts `ergane-temporal.service`, a local development server on
  `127.0.0.1:7233` with the namespace `ergane` and its history in a SQLite file.
  The server program is downloaded the first time it starts, so that first start
  needs network access.

`ergane install --verify` connects to the server in either mode and fails when it
does not answer or the namespace is missing. In managed mode, run it after
`ergane worker install`; before that there is nothing to answer.

### Everything else

- An authenticated `gh` CLI, able to push to and administer the repositories you
  want Ergane to target.
- **A GitHub merge queue you are allowed to enable.** Merge queues are available
  on public and internal repositories owned by an organization, and on private repositories
  only under GitHub Enterprise Cloud. A user-owned repository cannot host one at
  any plan level, so make the target repository organization-owned before you
  wire it.
- **A prepared Spec Kit trio.** Each numbered feature directory under `specs/`
  holds its spec, plan and tasks files. You can author those documents directly
  from the committed `.specify/templates/`; Ergane does not require an authoring
  skill to be installed before it can parse them. Optional
  [Spec Kit](https://github.com/github/spec-kit) helpers belong to your chosen
  authoring client and need that client's installation instructions. This
  repository's templates, shell scripts and standards at
  `.specify/memory/constitution.md` are already committed.
- `bwrap` on `PATH`, used by the default runtime to sandbox agent work.
- `git` and `uv`.
- Python 3.11 or newer.
- The selected agent CLI on the worker host, plus the target's toolchain.
  Ergane's current sandbox toolchain also expects Node.js; a standalone Codex
  executable does not by itself remove that requirement.
- A systemd user session, if you want `ergane worker install` to run managed
  units under your user manager.

See `factory/controlplane/config.py` for the exact control-plane schema, and
`ergane.yaml` for the gate and loop composition this repository declares.
The legacy name `factory.yaml` remains compatibility context; use the manifest
actually selected for your target.

On Ubuntu 23.10 and later, `kernel.apparmor_restrict_unprivileged_userns=1`
denies user namespaces by default. The `apparmor=unconfined` option on the
demo container does not lift it: AppArmor attaches a profile by executable
path on exec, so `bwrap` inside the container is mediated by the *host's*
policy. The profile this repository ships grants `/usr/bin/bwrap` the
`userns` permission. Load it once from a checkout:

```bash
printf '%s\n' \
  'abi <abi/4.0>,' \
  'include <tunables/global>' \
  'profile bwrap /usr/bin/bwrap flags=(unconfined) {' \
  '  userns,' \
  '  include if exists <local/bwrap>' \
  '}' | sudo tee /etc/apparmor.d/bwrap
sudo apparmor_parser -r /etc/apparmor.d/bwrap
```

The profile is at `container/ergane-bwrap.apparmor` and is not installed by any
package; running the two commands above is the operator's deliberate act. An
installed `ergane` carries a copy, and `ergane install --verify` prints its path
when a sandbox is refused.

### If a sandbox starts but not inside another one

Some hosts already load a profile for `bwrap`, from
`/etc/apparmor.d/bwrap-userns-restrict`. It lets a sandbox start and refuses a
second one inside it with `No permissions to create a new namespace`, or, before
bubblewrap 0.11.1, `No permissions to creating new namespace`. Only a repository
whose own gates start a sandbox is affected, as this one's do, and
`ergane install --verify` reports it as a notice without failing. Replace that
profile in this order. Both files define a profile named `bwrap`, so unloading
the first one last would unload Ergane's:

```bash
sudo ln -s /etc/apparmor.d/bwrap-userns-restrict /etc/apparmor.d/disable/
sudo apparmor_parser -R /etc/apparmor.d/bwrap-userns-restrict
# now write /etc/apparmor.d/bwrap as shown above, if it is not there yet
sudo apparmor_parser -r /etc/apparmor.d/bwrap
```

### If a sandbox can reach Temporal

Temporal asks for no login, so Ergane refuses every sandbox a TCP connection to its
ports, 7233 and 8233. The kernel does the refusing, through Landlock, which has rules
for ports since Linux 6.7. On an older kernel, or one with Landlock turned off,
sandboxes still start and can reach Temporal, so a builder or a test it wrote could
signal or stop any factory workflow. `ergane install --verify` then reports a notice
without failing, and the worker's log carries `SANDBOX_PORTS_OPEN` at every launch. A
newer kernel is the remedy.

The refusal is by port number and at every address. A repository whose gates run a
Temporal of their own, or connect to one elsewhere, needs it on another port. It works
the other way round too: if you point Ergane at a Temporal on any other port, sandboxes
can reach it, and nothing reports that.

## Installing Ergane

There are two install paths and they are not interchangeable. Pick by what you
intend to do.

### To run Ergane against your own repositories

Install the published distribution. The PyPI name is `ergane-cli`; the command it
puts on your `PATH` is `ergane`.

```bash
uv tool install ergane-cli
```

### To work on Ergane itself

Install from a checkout, in editable mode.

```bash
git clone https://github.com/bryantharpeorg/ergane.git
cd ergane
uv venv
uv pip install -e .
```

### The difference that will bite you

The two install paths have different final registry fallbacks, but explicit
configuration wins over both. Resolution order is:

1. `ERGANE_PERSONAS_PATH` (or the legacy `FACTORY_PERSONAS_PATH`).
2. The operator registry under the XDG config directory, normally
   `/home/<operator>/.config/ergane/personas.yaml` on Linux (a host path,
   not a file inside the repository).
3. Packaged persona data, or the checkout's root `personas.yaml` when running
   from source without packaged data.

Initial registry seeding preserves an existing file; the interactive interview
can update model choices you deliberately confirm. Where another registry on
this list already names your own models, `--from-file` and `--non-interactive`
write none, and the interview starts from a copy of it; otherwise the shipped
example is written. The interview edits the file an environment variable names
when one is set. Replace placeholder model and fallback aliases
with aliases your gateway serves. Editing a file in the current directory does
not select it, and even an editable checkout can be overridden by an existing
operator registry. `ergane install` reports the resolved registry path;
`ergane env --sources` helps identify environment overrides.

For a source checkout that should use its own registry, declare that choice
explicitly in the environment used by both the CLI and the worker. Registry
changes affect future dispatch configuration, not an already frozen epic;
never edit a running node's copied configuration to switch its route.

**Do not keep changes inside the installed package.** A reinstall or an upgrade
replaces every file in the tool's environment, and says nothing about the edits
it removes. `ergane --version` names the installed files that were edited, so
run it before you reinstall. Keep code changes in a checkout and install from
that. Keep settings and personas in the operator's folder under the XDG config
directory, where step 2 above finds the registry: no reinstall touches it.

## Configuring the control plane

Run the interview and let it write the control-plane config. The interview asks
for environment **variable names**, not values; set those variables in your shell
before running the commands that need them.

```bash
ergane install
```

`scripts/ergane-env.sh` is one operator-specific way to set them, and it is the
way this repository does it. It **prints** `export` lines rather than setting
them, so eval it — sourcing it appears to work and sets nothing:

```bash
eval "$(scripts/ergane-env.sh)"
```

Re-run the verification without the interview whenever the environment changes:

```bash
ergane install --verify
```

If you do not yet know what to point it at, discover first — this writes nothing:

```bash
ergane install --scan
```

## Installing the worker

For native versioned workers, use an Ergane source checkout: the deploy command
needs a Git commit to freeze, not only an installed wheel. In 0.9.0, a
package-only installation does not provide a supported engine deployment; the
[container engine](container.md) is experimental and compatibility context.

Put the bridge and probe under systemd user supervision, then put a worker
version on the floor. Install writes a *versioned* unit template rather than a
worker; `deploy` freezes a commit into a checkout of its own and starts an
instance serving it, so every epic finishes on the code it started with.

```bash
ergane worker install
ergane worker deploy <validated-commit-or-tag>
```

On a host installed before versioning, `ergane worker migrate` retires the old
`ergane-worker.service` — refused while any pre-versioning epic is still open.

## Joining a repository

Join a git repository so Ergane can dispatch against it. `ergane init` resolves
upward to the nearest enclosing repository, which is not always the one you
meant — so when the directory you run it in is not itself the repository root,
it names the root it resolved and asks before enrolling anything. Answer `y` to
proceed, or name the repository outright:

```bash
ergane init
ergane init <repository-root>
```

Under `--non-interactive` there is nobody to ask, so a resolved root that
differs from the invocation directory is refused rather than assumed.

Judge a repository's readiness without writing anything:

```bash
ergane init --check
```

To also wire the repository's GitHub side — enable the merge queue on the
declared landing branch, require one check per declared gate, and scaffold the
workflow that produces them:

```bash
ergane init --wire
```

A repository whose landing branch has no such workflow yet needs two passes. The
first writes the file and leaves the queue off, because a queued branch takes no
direct push and the file has to get there first. Commit what it wrote on the
landing branch, push it, then run the same command again:

```bash
git switch <landing-branch>   # unless it is checked out already
# git add and git commit what the first pass wrote, then:
git push origin <landing-branch>
ergane init --wire
```

The first pass prints these lines filled in for your repository. If your own CI already makes the checks, the queue is
on after one pass, and the commit goes to the landing branch through a pull
request. Such a workflow has to run on `merge_group` as well, which is the event
the queue waits on; when it does not, the report names the file to change.

## Onboarding a target repository

Register the repository with the engine:

```bash
ergane repo onboard <target-repo-path>
```

## Writing gates that catch what you ship

A gate passes when its command exits 0. Ergane does not know what the command
checked, so a gate proves only what the command itself asserts.

Two things apply to both examples below:

- **They need `version: 2` in `ergane.yaml`.** `ergane init` writes `version: 1`
  unless you answer otherwise, and that version allows only the gate names `test`,
  `lint` and `typecheck` and refuses `artifacts:`. Change the number in place: the
  rest of a version 1 manifest means the same in version 2.
- **Your CI does not read the command from `ergane.yaml`.** It runs the copy in a
  workflow file under `.github/workflows/`, such as the one `ergane init --wire`
  writes. When you change a gate's command, change that copy too. A new gate also
  needs a job with its name there, and a required check. `ergane init --wire` adds
  the check when you run it again, but it never overwrites a workflow file, so add
  the job yourself.
  If your CI cannot run the gate, list it under `boundary_only_gates:` instead.
  Ergane then runs it for every story, it needs no job and no check, and the merge
  queue does not test it.

### A gate that may be flaky

Each gate runs once per attempt. A check that fails half the time passes half the
time, and one pass is enough. When you doubt a gate, loop it inside its own
command, which `bash` runs:

```yaml
version: 2
gates:
  smoke: 'for n in 1 2 3; do echo "smoke run $n"; ./smoke || exit 1; done'
timeouts:
  smoke: 1800
```

Every run must now pass, though a check that fails half the time still gets
through three runs one time in eight. Until your CI workflow has the same loop,
the merge queue still runs the check only once.

To Ergane the loop is one gate. Its one `timeouts` value has to cover all the
runs, every attempt pays for them, and a failing run is recorded as a plain FAIL,
which costs the story an attempt. Nothing records that the runs disagreed. The
`echo` is there so that the gate's output shows which run failed.

### A gate for something people look at

The judge reads the acceptance criteria, the diff and the gate results. It never
opens the page and never sees a picture, so when your product draws on a screen,
only a gate can tell a drawn screen from an empty one. Have that gate check three
things:

- **The browser reports the capability your main rendering path needs**, such as
  WebGPU. Without it the page takes its fallback, every run is green, and the
  path your users get has never run. Ask the page, and fail when the answer is
  no. A gate's sandbox shows it no graphics device, even when the host has one,
  so the browser needs a software renderer that offers the same capability. Do
  not pass the page a flag that picks an easier path.
- **The backend the page selected drew something.** Fail unless the selected
  backend is the one you ship and its own draw count is above zero. A counter
  that belongs to another backend can read zero on a good screen. When the
  layout matters too, check that each component lies inside the viewport at the
  widths you support.
- **There is a screenshot, declared as an artifact**, so a person can look at
  what the numbers describe. Have the command fail when it drew none: a missing
  artifact is recorded, but it does not fail the gate.

```yaml
version: 2
gates:
  lint: "rm -f reports/first-screen.jpg && npm run lint"
  visual: "npm run check:visual && test -s reports/first-screen.jpg"
artifacts:
  - {gate: visual, path: reports/first-screen.jpg, type: opaque}
```

The example also needs this line in `.gitignore`:

```gitignore
reports/first-screen.jpg
```

Two parts of it are easy to leave out:

- **Git ignores the picture.** Ergane commits everything an attempt leaves behind
  that git does not ignore. Without that line every story commits its own picture,
  and two stories built side by side conflict over it. Ergane still keeps an
  ignored artifact.
- **An earlier gate deletes the old picture.** There often is one, because a retry
  uses the same worktree and the builder may have run the check itself. When a file
  is at the path as the gate starts and the gate replaces it, Ergane records the
  artifact as `unstable`, without its bytes. Gates run in the order you list them,
  so `lint` clears the path here, and `test -s` then passes only on a picture that
  this run drew.

Ergane keeps at most 64 KiB of an artifact and records a larger one without its
bytes, so save a small image. An `opaque` artifact joins an audit packet only
when you name it: see [gate artifacts](attestation-packets.md#gate-artifacts).

## Files a tool writes

Ergane refuses a story whose diff is over 98,304 bytes, or over your own
`diff_refusal_bytes`, because the judge has to read all of it. A lockfile can pass
that on its own when a story adds one dependency. List such files, and their
changed lines are neither counted nor sent to the judge:

```yaml
version: 2
generated_paths:
  - "**/package-lock.json"
  - "dist/**"
```

A pattern is a path from the repository's root. `*` stays inside one directory and
`**` crosses any number of them, so the first line above matches that file wherever
it is. `**` has to stand alone between slashes, or the manifest is refused. A file
whose path has a space in it, or a character git has to escape, is always counted.

- **Ergane reads the list from the landing branch on `origin`**, each time it
  prepares a story's worktree. A builder's edit to it changes nothing for that
  builder. A clone with no `origin` counts every file.
- **The judge is still told that the file changed**, and by how many lines. It
  cannot see what is in it, and no acceptance criterion can rest on it. List only
  what a tool writes, and have a gate fail when the tool would write something
  else, such as an install that refuses to change the lockfile.
- **`ergane build attempts <epic-id>` says what was left out** of each attempt.

## Dispatching your first epic

For the first supervised trial, validate and dispatch a prepared spec trio:

```bash
ergane spec validate specs/001-example --target-repo "$PWD"
ergane build ship specs/001-example --target-repo "$PWD" --halt-after-pass
```

Replace the example directory with your own spec. `build ship` asks before
dispatch; `--halt-after-pass` stops passing work before landing, not before
agent execution or model cost. Both the target and specs paths must resolve
on the worker host. Review the attempt, gates and judge before authorizing
normal landing. The [build reference](cli/build.md) covers the full lifecycle.

If you already have a freshly derived, validated graph, start it directly:

```bash
ergane build start <workgraph.json>
```

Do not edit a compiled graph by hand or reuse one after changing its source
trio; derive it again through the supported spec commands.

When a later spec replaces what an earlier one describes, say so in the earlier
spec's frontmatter with a YAML comment on a line of its own, such as
`# superseded by NNN`, which the parser ignores: it tells the next reader and
changes nothing Ergane reads. A `supersedes:` key would be refused as unknown.

## Asking the system about itself

Ergane answers questions about its own state, and those answers are live. Prefer
them to anything written down, including this page.

| Question | Command |
| --- | --- |
| What is the whole floor doing right now | `ergane status` |
| What state is every spec in, and what blocks each | `ergane spec list specs` |
| Which of a spec's stories are landed in git | `ergane spec landed <spec-dir>` |
| What is one epic doing right now | `ergane build status <epic-id>` |
| What defects are open | `ergane findings list` |
| What did the work cost | `ergane usage --by epic` |
| Is anything waiting on me | `ergane escalations list` |
| Has an agent asked anything | `ergane questions list` |
| Is the installation healthy | `ergane doctor` |
| What operator skill files are present | `ergane skills status` |

`ergane skills status` reads the packaged resources, destination files and
ownership manifest. Its filesystem report does not establish that a fresh
Codex or Claude session loaded those skills. Skill installation and teardown
are separate changes to the operator's home.

`ergane spec landed <spec-dir>` scans the default branch unless told otherwise,
and a factory does not necessarily land there — pass `--default-branch` whenever
the answer matters.

## Leaving

Choose the scope of removal before changing the host. Preview the full-host
teardown with:

```bash
ergane uninstall --check
```

This read-only command reports the proposed steps without stopping services,
forgetting repositories or removing files. Review the
[uninstall reference](cli/uninstall.md), including evidence export and retained
configuration, before requesting the actual teardown. A preview is not a
verification that the removal preserves every filesystem layout.

To remove a repository from the engine without touching its files:

```bash
ergane repo forget <repo-slug>
```

To remove the worker units, exactly as `ergane worker install` wrote them:

```bash
ergane worker uninstall
```

Full-host uninstall also keeps the control-plane config and its secrets under
your XDG config directory, even with `--purge`. The manifest, gitignore entry
and runtime directory `ergane init` wrote into your repository remain repository
files. Removing either set is a separate, deliberate action.
Removing the package itself is your package manager's job — `uv tool uninstall
ergane-cli`.

## Where the binding documents live

- `.specify/memory/constitution.md` — the standards every node obeys.
- `docs/architecture.md` — how the factory works.
- `docs/cli/` — reference documentation for every `ergane` noun and verb.
- `docs/decisions.md` — the immutable decision log.
- `CONTEXT.md` — the vocabulary this repository uses.
- `scripts/ergane-env.sh` — the shell environment the CLI commands expect.
- `personas.yaml` — the personas, their models and their fallbacks.
- `ergane.yaml` — this repository's own manifest, as `ergane init` writes one.
