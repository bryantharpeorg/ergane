# Develop and verify Ergane

Ergane develops through specifications, factory implementation, verification,
and landing. Start with [operator orientation](../AGENTS.md),
[architecture](architecture.md), and the [glossary](../CONTEXT.md). The
[constitution](../.specify/memory/constitution.md) is the normative standards
document; this guide describes how to work with the repository.

## Prepare an isolated checkout

Use Python 3.11 or newer, Git, and uv. From a checkout of the revision you intend
to change:

```bash
uv sync --locked
uv run ergane --help
```

The checkout's environment imports its source. An installed `ergane-cli` tool
may import a different release and persona payload. Use `uv run` for development
commands and check paths when comparing installed and source behavior.

Preserve other work in a dirty checkout; use a separate branch/worktree for
unrelated changes. Never modify the checkout a live worker is importing while
an attempt is in flight. Deployment is a separate action through the
[versioned worker path](cli/worker.md).

## Find the relevant boundary

| Area | Entry points |
| --- | --- |
| Command parsing and rendering | `factory/cli/`, especially `nouns/` and shared errors |
| Spec validation and graph derivation | `factory/spec/`, `factory/workgraph/derive.py` |
| Durable scheduling | `factory/roadmap/`, `factory/workgraph/workflow.py` |
| Process execution and worker readiness | `factory/workgraph/adapter.py`, `factory/supervision/` |
| Gates, judgment, and durable evidence | `factory/verify/`, `factory/activities/` |
| Landing and forge integration | `factory/mergequeue/` |
| Usage, notification, and findings | `factory/usage/`, `factory/notify/`, `factory/doctor/` |
| Operator contracts and evidence | `factory/operator/` |

Keep workflow decisions deterministic and side effects in activities or the
existing service seams. Extend the owner of a behavior rather than copying its
resolution or parsing rules into another caller. [Extension contracts](extensions.md)
describe adapter boundaries; [configuration](configuration.md) identifies the
declarations they consume.

## Run development checks without opting into live work

Prefer focused tests for the changed behavior first. This example checks the
front-door documentation without dispatching a build:

```bash
uv run pytest -q tests/test_readme.py tests/test_operator_instructions.py
```

The current non-live selection is:

```bash
uv run pytest -q -m 'not live_proxy and not live_telegram and not live_epic and not live_merge and not live_capacity and not live_onramp'
```

Read the marker declarations in [pyproject.toml](../pyproject.toml) when updating
this command. It excludes the registered live tiers at the documented source
baseline; it is not a universal network sandbox. Ordinary tests can still use
local subprocesses, temporary Git repositories, local test servers, and test
dependencies such as Temporal's test server.

Run development tests from a shell without production provider, Telegram, or
forge credentials. Do not evaluate the live operator environment helper as a
test prerequisite. A live marker can enable real effects when its prerequisites
are present, and tests may inspect those prerequisites during collection before
fixtures run. Review explicit live tests separately.

The autouse fixtures in [tests/conftest.py](../tests/conftest.py) redirect runtime,
verification, usage, config, and registry paths into pytest temporary storage.
They pin selected host probes and preserve a deliberately separate opt-in route
for live credentials. Keep those boundaries intact; unit tests should construct
temporary targets rather than open the operator's real stores. The
[fixture guide](../tests/fixtures/README.md) explains valid and deliberately
invalid corpora. Changing a negative fixture to look like current prose can
remove the failure it exists to prove.

## Verification at each boundary

| Boundary | What to establish |
| --- | --- |
| Development | A focused regression reproduces the issue, passes with the change, and preserves unrelated behavior. |
| Factory handoff | Run the target's declared gates; a smaller development selection does not replace them. |
| Independent verification | Use the declared output checks and judge policy with their actual evidence and unavailable/skipped readings. |
| Integration | Required merge-group checks validate the speculative merge. A PR-head check alone is insufficient. |
| Release | Qualify the built artifacts, installed behavior, and support boundary separately from source tests. |

Ergane currently declares `uv run pytest -q` as its test gate in
[ergane.yaml](../ergane.yaml). Run that gate in the intended environment before
handoff. The suite reports which registered live tiers ran or remained
unexercised; a green ordinary run is not evidence that live qualification occurred.
Do not supply real credentials merely to eliminate skips.

[CI](../.github/workflows/test.yml) runs the gate for pull requests, merge groups,
and pushes to the declared branches. Its required job identity is part of the
forge contract. [CI measurement](ci/measurement.md) explains provenance, node-ID
coverage, durations, and skipped/degraded evidence. A future partitioned plan
or CI experiment is not automatically the protected gate used for landing.

## Test behavior at the real seam

Use temporary Git repos for worktree/landing behavior, fake transports for
provider failure paths, and controlled subprocesses for termination and evidence
capture. A success-shaped stub cannot prove that the public command imports,
parses, or calls the intended implementation. Exercise the CLI boundary when
that is what changed.

Pair refusal tests with a positive control. For changes that preserve behavior,
keep the old assertion or name its accepted replacement in the
[Refinement Record](spec-authoring.md). Do not weaken a test solely to satisfy a
new implementation. Timeouts, cancellation, retry identity, unknown measurements,
and repeated calls often expose different contracts from the happy path.

Use the [on-ramp exercise](onramp-exercise.md) only when its actual external
effects, scratch repository, runner, and credentials are authorized. Its
qualification does not automatically establish another runner or deployment
route. Subscription judging and worker deployment have separate evidence needs.

## Documentation and packaging changes

Update the current guide that owns a changed behavior and link to it from the
[documentation index](README.md). Keep historical decisions and qualifications
as records of their original evidence. Validate executable examples against the
actual parser/configuration loader; do not execute a publishing, reset, or
dispatch example merely to check its syntax.

Documentation checks cover README/setup, instruction aliases, the historical
on-ramp, gateway examples, release support claims, and packaged skill payloads.
Run the tests relevant to the pages changed, then the declared gate. An alias
such as `CLAUDE.md` is a compatibility entry point; its canonical source remains
`AGENTS.md`. Packaged skill changes must survive source, wheel, and source-
distribution routes, including compatibility paths.

For a documentation change, check current links, reference drift, and the
executable examples with:

```bash
uv run python scripts/docs_audit.py
uv run python scripts/docs_cli_reference.py --check
uv run pytest -q tests/test_documentation_reference.py
```

The engineering overview has a generated portable HTML copy. After editing its
Markdown or rendering sources, regenerate it with
`python3 docs/engineering-overview/render.py` and verify parity with
`python3 docs/engineering-overview/render.py --check`. The renderer requires
Python-Markdown in its rendering environment; that is not a new Ergane runtime
dependency. Its [editing guide](engineering-overview/README.md) owns the
diagram and asset workflow.

For packaging changes, build into a fresh output directory and validate those
artifacts, not an old `dist/` left by another run. Follow the
[release process](release-process.md) for wheel/sdist content, install and
identity checks. Building artifacts locally does not publish them.

## Handoff and landing

Record the source revision, intended target/landing branch, checks actually run,
skips, and limitations. Review the resulting diff for unrelated changes and
secret material. A local test run over an edited checkout cannot prove a
different commit passed; qualify the exact candidate used for landing.

For operator pushes on this repository, [the hook guide](../scripts/hooks/README.md)
describes `scripts/gate-commit` and its exact-commit pass record. Follow the
declared PR/merge-queue process and separate authorization for commits, pushes,
landing, and deployment. Neither a green gate nor a documentation refresh grants
permission to publish or restart services.

[Documentation index](README.md) · [Spec authoring](spec-authoring.md) · [Release process](release-process.md)
