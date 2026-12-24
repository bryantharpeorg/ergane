# `ergane init`

> join a git repository to Ergane

Interview the operator and write the Ergane declarations into the repository:
`ergane.yaml`, `.gitignore` entries for both runtime-root names (`.ergane/` and
the older `.factory/`, which some stores still use) and for `.ergane-detector/`,
where the boundary detector keeps its snapshots, and `.ergane/`. A repository
that already commits files under `.factory/` keeps it out of `.gitignore`: that
is another tool's directory, and `init` says it was left alone.

```
ergane init [<path>] [--check] [--wire] [--non-interactive]
```

| argument | default | meaning |
| --- | --- | --- |
| `<path>` | `.` | path inside the repository to initialise |
| `--check` | | judge this repository's readiness and exit; **writes nothing** |
| `--wire` | | also wire the repository's GitHub side to match the declarations |
| `--non-interactive` | | use documented defaults for every question; fields with no safe default cause a refusal |

## It commits nothing

`init` writes files into your working tree and stops. Reviewing and committing
them is your git work — which is the point, because `ergane.yaml` is the
repository's committed statement of how it is built, and a tool that committed
it on your behalf would be writing that statement for you. The `git add` it
prints at the end names what it wrote and nothing git would refuse.

Run it again and it keeps what the repository already declares, including in a
manifest still called `factory.yaml`. Only when your answers change something does
it write a new `ergane.yaml`, which then takes precedence over the old file.

## `--check` first

Read-only. It judges readiness and exits, which is the cheapest way to find out
what a repository is missing before anything is written.

Its `control_plane` line summarises the host's checks, and running it as often as
you like costs nothing: it sends no message on the escalation channel and spends
no model token. The one check that would spend, `llm`, is left out, and the line
says so and names the command that runs it:

```bash
ergane install --verify
```

A repository can therefore read as ready while a model alias is broken. Run that
command when the control plane is new or has changed.

## `--wire`

Wires the GitHub side to match what the declarations say:

- enables the merge queue on the declared landing branch
- requires one check per declared gate
- scaffolds the workflow that produces those checks

The landing branch is the one `ergane.yaml` names, and `main` when it names none.
Builds land on it and onboarding judges it. It does not have to be the
repository's default branch: a repository can land on one branch and promote to
another.

Each job in that workflow checks out the whole history, because the worktree a
gate runs in during a build has it. It then installs what the first word of the
gate's command needs:

| the command starts with | the job gets |
| --- | --- |
| `uv`, `uvx` | `uv` |
| `npm`, `npx`, `node` | Node, then `npm ci` in the project `--prefix` or `-C` names (`npm ci` at the root when the project is a workspace locked there, `npm install` when there is no lockfile, nothing when there is no `package.json`) |
| `npx playwright` | the same, then `npx playwright install --with-deps` |
| anything else | nothing; the job says so, and the report names the gate |

Where the lockfile is another package manager's (pnpm, Yarn, Bun), the job gets
Node and no packages, and the job and the report say so.

Installing a browser is the one prerequisite you satisfy in two different ways. A
step in the workflow works on a runner, whose `HOME` lasts for the whole job.
During a build the same gate runs in a sandbox whose `HOME` is empty, so there
the browsers have to be under the worktree, in `PLAYWRIGHT_BROWSERS_PATH`.

A workflow file you already have is never rewritten: the report says what it
lacks.

The queue is enabled last, because a queued branch takes no direct push. While the
landing branch on GitHub has no job named after every declared gate, `--wire`
writes the workflow, sets what does not depend on it, leaves the queue alone and
prints what to run: commit on the landing branch, push, then `ergane init --wire`
again. A job counts only when its workflow runs on `merge_group`, the event the
queue waits on. If your own CI has the jobs and not that event, the report names
the file to add it to.

On a branch that is queued already, the workflow lands through a pull request:

- **you add a gate**: the queue requires the new check once its job has landed, so
  run `ergane init --wire` again after that
- **you rename or remove one**: the queue changes at once, because the pull request
  that drops the old job could never satisfy it otherwise

The merge queue is not a preference here. The gate that decides whether work
lands is the **merge-group build**, which tests the speculative merge; a pull
request's own green check tests the branch, and those are different trees. A
repository without a merge queue has no such gate.

## `--non-interactive`

Answers every question with its documented default. A field with no safe default
is a **refusal**, not a guess — which makes this usable in a script without it
quietly inventing a landing branch.

## After it

`init` writes no `CLAUDE.md`, installs no skill and adds no hook. It ends by
naming the commands that do, and that write a first spec:

```bash
ergane skills install
ergane operator install <path> --by NAME
ergane spec new <slug> --target-repo <path>
```

Code in the paths your gates check should arrive through a spec, not by hand.
That is advice: nothing `init` writes stops you, or an agent working with you,
from editing the same files.

The repository is not yet registered until its manifest is committed;
[`ergane repo list`](repo.md) reports the manifest's status, and
[`ergane repo rebuild`](repo.md) adopts it.

## See also

- [`ergane repo onboard`](repo.md) — judge a repository before joining it
- [`ergane install`](install.md) — the control plane, which is a host concern rather than a repository one
- [`ergane repo forget`](repo.md) — the reverse
