# Qualify and publish a release

A source change, a passing integration check, a package publication, and a
running worker deployment are separate events. Qualify the chosen revision and
its artifacts before the operator authorizes publication. This guide describes
the checked-in workflows; it does not declare a release candidate approved.

The current canonical notes are indexed in [releases](releases/README.md).
[0.6.0](releases/0.6.0.md) is a Python package release. It excludes supported
Docker/container delivery and publishes no 0.6.0 GHCR image or Compose release
asset. Container code and rehearsal workflows do not widen that support promise.

## Freeze the candidate and its claims

Choose one committed revision, declared package version, and release-note file.
Record the integration result for the actual candidate and review changes since
the previous release. Keep working-tree drafts and future specs distinct from
landed implementation. Public notes should describe shipped behavior, support
limits, upgrade steps, and known limitations without copying private audit data.

Check [pyproject.toml](../pyproject.toml), CLI version behavior, distribution
metadata, the release-note index, and the publishing workflow together. The
current production workflow explicitly reads `docs/releases/0.6.0.md`; preparing
a later release must update that selected notes path as well as the package
version. Changing only a tag would leave publication inconsistent.

## Build and inspect local artifacts

Run from the chosen source checkout. A fresh temporary directory avoids mixing
the candidate with artifacts from an older build:

```bash
release_dist=$(mktemp -d)
uv build --wheel --sdist --out-dir "$release_dist"
uv run python -m factory.cli.skills validate-release --dist "$release_dist"
```

These commands build and validate local artifacts; they do not publish. Keep
the output path with the qualification record. Inspect both distribution
formats and confirm the distribution name `ergane-cli`, version, CLI entry
point, persona payload, default floor, and canonical/compatibility skill trees.
Skill validation checks source-distribution contents and the wheel rebuilt
from that source distribution as well as the initial wheel.

Install the candidate wheel into a disposable environment outside the source
checkout. Verify that `ergane --help` and `ergane --version` run from the
installed distribution and resolve packaged data without the repository on
the import path. Exercise the configuration/install/read commands appropriate
to the release with isolated state and synthetic credentials. Preserve the
source, wheel, sdist, rebuilt-wheel, and installed identity in the evidence.

Run the [declared gate](development.md), release identity/path/notes tests, and
skill payload qualification. A local source import is not proof that a wheel
contains its required resources. A skipped live qualification remains a gap in
that route; do not recast it as a successful installed or deployed trial.

## What the publishing workflows actually do

| Workflow | Trigger | External effects |
| --- | --- | --- |
| [release.yml](../.github/workflows/release.yml) | Push of a matching `vX.Y.Z` tag | Validates version identity, builds wheel and sdist, validates artifacts, publishes to PyPI using trusted publishing, then creates a GitHub release from the selected canonical notes. |
| [test-release.yml](../.github/workflows/test-release.yml) | Explicit `workflow_dispatch` | Publishes a wheel to TestPyPI **and** builds, pushes, and signs a multi-architecture GHCR rehearsal image; performs image checks. |
| [test.yml](../.github/workflows/test.yml) | Pull request, merge group, or configured branch push | Runs the declared test job; does not publish a package. |

Production publication refuses a tag whose version differs from the package
declaration before uploading artifacts. The PyPI job checks the wheel name,
persona payload, source distribution, and skill release payload. GitHub release
creation depends on the PyPI job and verifies that the tag exists remotely.
These publishing jobs do not replace the separately required integration gate.

TestPyPI rehearsal is publication, not a dry run. Its image job uses registry
write permissions and signs the pushed digest. Authorize both destinations and
their effects before dispatching the workflow. An account/index may reject a
previously used distribution version; the rehearsal's `skip-existing` behavior
does not prove that a new candidate's bytes replaced an existing artifact.

## Review, publish, verify

Before publication, present the exact revision/version, canonical release
notes, support boundary, artifact identities, relevant check results, and any
unqualified route. Keep private [audit packets](attestation-packets.md) separate
from their public projections. A tag push is the production publication trigger;
it is an explicit operator action, not a routine branch push after review.

After authorized publication, verify the package/index and GitHub release
against the qualified version and notes. Test installation of the published
artifact in a fresh environment. Record a publication failure by stage; PyPI
success followed by GitHub release failure is a partial publication, not a
reason to assume neither side changed or to reuse a version blindly.

Deployment follows its own procedure. `uv tool upgrade ergane-cli` changes a
tool installation; a native worker becomes current through the qualified
[versioned deployment](cli/worker.md). Preserve old serving versions and evidence
while workflows still depend on them. A rollback deploys a specifically chosen
compatible version and verifies its serving identity; it does not erase a
published package or rewrite immutable release history.

[Documentation index](README.md) · [Development](development.md) · [Operations](operations.md)
