# Ergane documentation

Start with the [project README](../README.md) for the purpose and first supervised
trial. This manual serves new users, operators, and developers extending Ergane.
It describes development source **`91213ff31f`**, reviewed on 26 September 2026;
the [release notes](releases/README.md) define what a published version supports.

## Choose a reading path

| Reader | Path |
| --- | --- |
| New user | [Engineering overview](engineering-overview.md) → [operator setup](getting-started.md) → [configuration](configuration.md) → [spec authoring](spec-authoring.md) → [first supervised build](../README.md#try-one-prepared-specification) |
| Factory operator | [Operations and recovery](operations.md) → [CLI reference](cli/README.md) → [data and evidence](data-and-evidence.md) → [release and upgrade process](release-process.md) |
| Developer | [Architecture](architecture.md) → [terminology](../CONTEXT.md) → [development and testing](development.md) → [extension contracts](extensions.md) |

## Development source and released support

| Surface | Boundary |
| --- | --- |
| Published v0.6.0 CLI | Install `ergane-cli`; follow [0.6.0 notes](releases/0.6.0.md) for the released contract. A wheel alone does not supply a supported engine deployment. |
| Native worker | Needs a source checkout, a validated Git revision, Linux execution tools, and configured services. Follow [setup](getting-started.md) and [worker commands](cli/worker.md). |
| Buildout additions | This manual covers the pinned source, including later readiness, evidence, supervision, and refinement interfaces. Source availability is not a statement that an installed v0.6.0 package contains every interface. Compare its help and package identity before using it. |
| Container engine | [Experimental/compatibility documentation](container.md). Docker/container support is excluded from 0.6.0; no matching GHCR image or Compose release asset is published. |
| Subscription execution | Governed by explicit target/role policy and credential admission. See [configuration](configuration.md) and [subscription judging](subscription-judge.md); runner selection alone grants no permission. |
| Visual on-ramp | [Historical v0.5.0 record](onramp.html). Use current setup for a new installation. |

## Reference and task guides

| Topic | Canonical guide and supporting reference |
| --- | --- |
| Commands | [CLI index](cli/README.md), [complete parser options](cli/options.md) |
| Configuration | [Configuration reference](configuration.md), [environment diagnostic](cli/env.md), [Codex gateway setup](codex-gateway-setup.md) |
| Specifications | [Authoring and refinement](spec-authoring.md), [spec commands](cli/spec.md), [templates](../.specify/templates/) |
| Daily operation | [Operations](operations.md), [build commands](cli/build.md), [worker management](cli/worker.md), [operator readiness](operator-readiness.md) |
| Evidence | [Data and evidence](data-and-evidence.md), [attestation packets](attestation-packets.md), [attestation commands](cli/attestation.md), [epic observability bundles](observability-bundle.md), [usage](cli/usage.md) |
| Verification | [Architecture](architecture.md), [subscription judge](subscription-judge.md), [CI measurement](ci/measurement.md) |
| Operator clients | [Operator workflow](agents/workflow.md), [client capabilities](agents/capabilities.md), [skill commands](cli/skills.md) |
| Development | [Development and testing](development.md), [extensions](extensions.md), [fixture guide](../tests/fixtures/README.md), [local hooks](../scripts/hooks/README.md) |
| Releases | [Release history](releases/README.md), [qualification, upgrade, and publication process](release-process.md) |
| Illustrated explanation | [Engineering overview](engineering-overview.md), [portable HTML](engineering-overview.html), [editing instructions](engineering-overview/README.md) |

## Authority and history

The [constitution](../.specify/memory/constitution.md) is normative;
[architecture](architecture.md) describes mechanisms; [CONTEXT](../CONTEXT.md)
defines vocabulary; [decisions](decisions.md) preserve accepted rationale.
[AGENTS](../AGENTS.md) orients an operator. Guides explain procedures without
granting authority to perform them.

The following records are evidence or proposals, not current setup instructions:

- The [spec corpus](../specs/) preserves assignments, plans, research, contracts,
  and per-story evidence. A landed story keeps its identity and historical text.
- Dated qualification reports, transcripts, incident notes, and operational plans
  retain their original paths. The [history index](history.md) provides a readable
  list, and the [complete inventory](audit/inventory.json)
  classifies and indexes every such record; search by path or classification.
- The [queue canary](queue-canary.md) records one historical landing. The
  [on-ramp exercise](onramp-exercise.md) describes a live, effectful scratch-repo
  test and its qualification limits.
- The [operator release review](operator-release-2026-09-19/readiness.md) and
  [CI refinement proposals](ci-q07-refinement-2026-09-22/decision-proposals.md)
  keep their declared review scope. Their existence is not blanket approval.

## Keeping the manual accurate

The [documentation audit](documentation-audit.md) records coverage, corrections,
remaining limitations, and validation. [Instruction amendment proposals](instruction-amendments.md)
are separate from the active standards and packaged instructions. The
[development guide](development.md) explains the checks for future changes.

Update the canonical explanation first, regenerate derived material, and link
from other pages. Retain source revisions and qualification dates; use Ergane's
inspection commands for live state rather than copying status or spend into a guide.
