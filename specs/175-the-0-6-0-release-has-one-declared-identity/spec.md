---
state: ready
depends_on_landed:
  - 158-operator-skills-report-and-act-by-declared-intent
  - 190-the-codex-deployment-continuation-finishes-qualification
  - 167-each-story-and-spec-keeps-an-audit-packet
  - 174-the-engine-upgrade-continuation-keeps-its-predecessor
  - 180-subscription-ownership-reaches-every-release-boundary
  - 181-an-audit-packet-keeps-one-frozen-execution
  - 186-the-local-gate-measures-only-its-own-residue
  - 188-a-revision-selects-only-its-own-launches
---

# Feature Specification: the 0.6.0 release has one declared identity

**Created**: 2026-09-12

## Provenance and release boundary

The operator selected **0.6.0** and conditionally approved promotion and
publication after the client-neutral migration, subscription deployment and
audit-packet work pass independent qualification. No existing spec owns the
actual package version change or canonical public release notes. This work
package gives those final candidate changes three bounded factory stories.

On 2026-09-13 the operator removed Docker/container support from the 0.6.0
release boundary to ship the client-neutral Python package sooner. Version
0.6.0 therefore publishes the `ergane-cli` wheel/source distribution and
canonical GitHub release notes, but no GHCR image or Compose release asset. It
does not advertise a supported container/engine route. Existing container code
or source resources may remain as compatibility/experimental material, but
their presence is not a support claim. Deferred specs 178 and 179 own the work
required before a future release can restore that claim.

This ready spec remains blocked on continuation 190's
subscription-deployment qualification and 167's audit packets through
immutable continuations 181 and 188. It does not reset or redispatch partial
spec 161, name a private pilot, use a managed account, answer an escalation, promote
`main`, create or push `v0.6.0`, publish a package, or alter a live engine.
Those are separate operator actions and qualifications. A landed story here is
only a package release candidate on `ergane-buildout`.

## User Scenarios & Testing

### User Story 1 - The Python artifacts declare one 0.6.0 identity (Priority: P1)

As the release operator, I receive wheel and source artifacts whose package,
CLI and installed operator skills agree on 0.6.0 before any tag or publication.

**Independent Test**: Build from a detached exact-head checkout, install the
wheel under a disposable home with the checkout absent from `PYTHONPATH`, and
inspect the wheel, source distribution, CLI and skill ownership metadata.

**Acceptance Scenarios**:

1. **Given** the final dependency landings, **When** the candidate is built,
   **Then** `pyproject.toml` declares exactly 0.6.0, generated root metadata is
   reconciled, and runtime consumers derive that installed distribution version
   rather than copying a production literal.
2. **Given** the candidate wheel and source distribution, **When** each artifact
   is inspected outside the checkout, **Then** filenames and metadata name
   `ergane-cli 0.6.0`, canonical operator skills and compatibility aliases are
   present, and a clean installed CLI reports 0.6.0.
3. **Given** tests and fixtures containing 0.5.0 or 0.6.0, **When** the version
   changes, **Then** assertions that mean “current” derive metadata while
   historical, mismatch and upgrade-transition literals remain labelled and
   semantically correct.
4. **Given** every story gate passes and the story lands, **When** repository
   state is inspected, **Then** no main promotion, version tag, release, registry
   upload, image build/push, Docker lifecycle, worker change or provider call
   occurred, and the exact landing SHA remains operator-observable.

---

### User Story 2 - Public notes preserve onboarding and name the support boundary (Priority: P1)

As a user upgrading from 0.5.0, I can understand the major improvements, use
the maintained package onboarding path, and see plainly that Docker/container
support is not included in 0.6.0.

**Independent Test**: Validate structured public notes against the exact delta,
resolve every changed link and documented command, and scan the rendered text
for private evidence, credentials, host paths and unsupported claims.

**Acceptance Scenarios**:

1. **Given** the full v0.5.0-to-candidate delta, **When** a reader opens the
   public 0.6.0 notes, **Then** they receive the supported client-neutral
   operator/Codex path, portable skills, audit packets, resilience fixes,
   compatibility behavior and package upgrade entry points.
2. **Given** Docker/container support was removed from this release, **When**
   public notes and onboarding are parsed, **Then** they make no supported
   container claim, promise no 0.6.0 image or Compose asset, and identify the
   engine path as deferred/experimental until 178 and 179 are completed in a
   future release.
3. **Given** the existing README and onboarding flow, **When** current version
   examples and release links are reconciled, **Then** the software-delivery
   overview and supported package commands remain intact, historical 0.5.0
   observations stay labelled, and every changed link and command resolves.
4. **Given** canonical notes and metadata, **When** their public bytes are
   scanned, **Then** they contain no private packet payload, credential, account
   identity, operator-home path or claim broader than completed qualification.

---

### User Story 3 - The 0.6.0 release path publishes packages, not containers (Priority: P1)

As the release operator, I can exercise one captured release path that validates
and publishes the Python artifacts and canonical notes without invoking any
Docker, GHCR, image-signing or Compose-asset capability.

**Independent Test**: Parse the committed workflow as an executable job graph
and run captured matching/mismatching tag rehearsals with every external child
denied; no workflow is dispatched and no tag or publication occurs.

**Acceptance Scenarios**:

1. **Given** the committed release workflow, **When** a matching `v0.6.0` tag is
   rehearsed locally, **Then** tag/version validation precedes wheel/source
   build and package validation, the PyPI trusted-publisher step is the only
   registry write path, and canonical notes can create the tag-bound GitHub
   release only after package publication succeeds.
2. **Given** a mismatching tag, branch ref or ordinary CI event, **When** the
   release graph is evaluated, **Then** it refuses before PyPI or GitHub release
   mutation and no publishing credential is reachable.
3. **Given** the 0.6.0 release graph, **When** executable jobs, permissions,
   actions and shell commands are expanded, **Then** no Docker setup/build,
   registry login, GHCR package write, cosign, image push or Compose release
   asset is reachable.
4. **Given** the dependency-complete landed tree, **When** final local gates
   pass, **Then** the operator can name one exact package candidate SHA for
   later promotion and publication without any external release side effect
   having occurred inside the factory.

## Functional Requirements

- **FR-001**: `[project].version` MUST change from 0.5.0 to exactly 0.6.0 and
  remain the sole release-version declaration consumed by package behavior.
- **FR-002**: CLI output and installed-skill ownership metadata MUST derive the
  installed distribution version and MUST NOT introduce copied production
  literals.
- **FR-003**: A clean wheel and source distribution MUST carry 0.6.0 metadata,
  canonical skills, compatibility aliases and package data required by the
  supported package installation path.
- **FR-004**: The 0.6.0 release workflow MUST publish only the Python
  distribution and canonical GitHub notes; it MUST NOT build or publish an
  image or Compose release asset.
- **FR-005**: Local release rehearsals MUST prove matching tag/version flow and
  mismatching/non-tag refusal before every external publication side effect.
- **FR-006**: Public release notes MUST summarize the verified
  v0.5.0-to-0.6.0 delta, supported package/operator route, compatibility
  behavior, audit packets and known limitations.
- **FR-007**: Public artifacts and notes MUST state that Docker/container
  support is not included in 0.6.0 and MUST exclude secrets, raw/private
  evidence, operator-home paths and unsupported account or runtime claims.
- **FR-008**: README and package onboarding behavior MUST remain intact;
  current version examples and release links MUST be accurate while historical
  version evidence remains explicitly historical.
- **FR-009**: Tests that mean “the current package version” MUST derive it from
  project or installed metadata; literals retained as old/new fixture data MUST
  be labelled and test a real transition.
- **FR-010**: Every factory story and gate MUST be non-publishing and MUST not
  contact live workers, providers, credentials, Temporal, registries or Docker.
- **FR-011**: Each story diff MUST stay below the 65,536-byte refusal and carry
  compact evidence rather than build outputs or private runtime records.
- **FR-012**: Promotion and publication MUST remain later operator actions
  against the exact independently qualified landing SHA.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-009, FR-010, FR-011]
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-006, FR-007, FR-008, FR-010, FR-011]
US3:
  depends_on: []
  depends_on_merged: [US2]
  implements: [FR-004, FR-005, FR-010, FR-011, FR-012]
```

Publication starts only after all three stories land, independent
qualification names the exact landing head, and the operator separately decides
to promote and spend the version tag.
