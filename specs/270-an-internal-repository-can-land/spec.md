---
state: landed
depends_on_landed: []
---

# An internal repository can land

## Scope and authority

Bryan set this as the Operator's goal on 2026-11-01: "the way the repo is
configured today, it doesnt support github internal repos. only public and
private", then "supporting internal repos is primary goal right now". An
organization-owned internal repository becomes an eligible target at both
places the factory judges eligibility: readiness at every epic start, and
`ergane init`'s wiring. The constitution's Environment Constraints are amended
to match (2.21.0, D-082). The amendment and D-082 land with this spec's pull
request. The code change is this spec's one story.

262 to 267 are earmarked by the 2026-10-16 cleanup plan. 268 and 269 have
landed.

## What happened

**GitHub has three visibilities.** `gh repo view --json visibility` reports
`PUBLIC`, `PRIVATE` or `INTERNAL`. GitHub offers internal visibility only to
organizations owned by an enterprise account, and its merge queue is available
to the repositories of an Enterprise Cloud organization. An internal repository
is therefore always organization-owned and always on a plan that can host the
queue.

**Readiness refuses it.** `_readiness_visibility_finding` passes `PUBLIC`, and
`PRIVATE` in an organization whose plan reads `enterprise`. Every other value
fails. An internal repository is refused at every epic start, even in an
Enterprise Cloud organization. `describe_repository` reads the organization's
plan only for `PRIVATE`.

**Wiring refuses it.** `repository_can_host_merge_queue` admits an
organization-owned `PUBLIC` repository and nothing else. Its refusal for an
organization-owned internal repository tells the Operator to make the
repository public or move to Enterprise Cloud, where it already is.

**Measured on 2026-11-01**, by calling both functions on the operator checkout.
Neither file has changed since 2026-09-16.

| visibility | organization-owned | plan read | readiness | wiring |
| --- | --- | --- | --- | --- |
| PUBLIC | yes | none | pass | eligible |
| PRIVATE | yes | `enterprise` | pass | not eligible |
| PRIVATE | yes | none | fail | not eligible |
| INTERNAL | yes | none | fail | not eligible |
| INTERNAL | yes | `enterprise` | fail | not eligible |

`bryantharpeorg` is owned by an enterprise account. Its plan reads `enterprise`
and its members may create internal repositories, so the factory's own
organization can host a live proof.

**Why the visibility finding can safely admit internal.** It is a fast refusal
for a repository that can never have a queue. It is not the proof that one
exists. Readiness still reads the queue rule, the required checks, autonomous
landing and the landing title on the landing branch, and wiring still creates
the queue through GitHub's rulesets API. A repository that cannot host a queue
still fails those questions.

## User Scenarios & Testing

### User Story 1 - An internal repository is eligible at both doors (Priority: P1)

As an Operator, I want an organization-owned internal repository to pass
readiness at epic start and to be wired by `ergane init`, the way an
organization-owned public repository is. Then the factory can build and land in
internal code without anyone making that code public.

**Independent Test**: Judge GitHub repository models of every visibility through
the real `GithubForge` and `onboard_target_repo`, and wire `FakeGitHub` models
through the real `wire_repo`. Then rerun the existing readiness and wiring
suites, unedited.

**Acceptance Scenarios**:

1. **Given** a GitHub repository model reporting visibility `INTERNAL` and `isInOrganization: true`, whose organization plan cannot be read, **When** `onboard_target_repo` judges it through `GithubForge`, **Then** its first finding is `Finding("visibility", True, "repo is internal, which GitHub offers only to enterprise-owned organizations")`, the profile passes, and no organization plan is read. **And** the same holds for visibility spelled `internal`.
2. **Given** a repository model reporting `INTERNAL` with `isInOrganization` false, or absent, **When** it is judged, **Then** its `visibility` finding fails and the profile does not pass.
3. **Given** `FakeGitHub` reporting `INTERNAL` and organization ownership, **When** `wire_repo` runs, **Then** it returns its `merge queue` step and creates the queue ruleset. It makes exactly one `gh repo view` call and no `orgs/` read.
4. **Given** `FakeGitHub` reporting `INTERNAL` and user ownership, **When** `wire_repo` runs, **Then** it refuses before any ruleset call. The refusal names organization ownership and names neither public visibility nor GitHub Enterprise Cloud.
5. **Given** the repositories readiness and wiring judge today (public; private under an `enterprise` plan; private otherwise; user-owned), **When** they are judged after this change, **Then** every verdict, finding detail, refusal headline and remedy is unchanged. `tests/test_forge_readiness.py`, `tests/test_wiring_us2.py`, `tests/test_wiring_us3.py`, `tests/test_ergane_init_wiring.py`, `tests/test_onboard.py` and `tests/test_190_us3_governance.py` pass with no edit from this story.
6. **Given** the `factory.mergequeue.wiring` module docstring and `docs/getting-started.md`, **When** they are read, **Then** the docstring still quotes GitHub's availability sentence verbatim and its eligibility table has a row for an organization-owned and for a user-owned internal repository. `docs/getting-started.md` names public and internal repositories owned by an organization as able to host the queue.

## Functional Requirements

- **FR-001**: Readiness MUST pass the `visibility` finding for a repository the forge reports as internal, in any letter case, when the forge also reports it organization-owned. The detail MUST be scenario 1's. Readiness MUST NOT read the organization's plan for it.
- **FR-002**: Readiness MUST fail the `visibility` finding for an internal repository whose organization ownership the forge reports as false or does not report. Ownership is observed, never inferred from the visibility (Principle IX).
- **FR-003**: `repository_can_host_merge_queue` MUST return true for an organization-owned internal repository and false for a user-owned one. `wire_repo` MUST then wire an organization-owned internal repository exactly as it wires an organization-owned public one, with no additional `gh` call.
- **FR-004**: A wiring refusal for a user-owned internal repository MUST name organization ownership as what is missing. It MUST NOT offer public visibility or GitHub Enterprise Cloud as a remedy.
- **FR-005**: Every existing cell MUST keep its verdict and its exact finding, headline and remedy text. That covers readiness for a public repository whatever its ownership, a private repository under an `enterprise` plan, and every other private repository (D-007's remedy). It covers wiring for user-owned public and private repositories, the organization-owned private refusal, and D-049's four predicate cells.
- **FR-006**: The `factory.mergequeue.wiring` module docstring MUST keep GitHub's availability sentence verbatim and add the two internal rows to its eligibility table. `docs/getting-started.md` MUST name organization-owned public and internal repositories as able to host the queue.

## Out of scope

- **Subscription builders and scorers (Principle XI).** `_CODEX_OWNER_TARGETS`
  names exact repositories. An internal repository in any other organization
  cannot run on the Codex subscription route without its own amendment, and its
  builders run on the gateway until it has one. `bryantharpeorg/ergane` still
  requires observed private visibility, so making Ergane itself internal would
  refuse its subscription builders. `bryantharpeorg/plate-solver`'s visibility is
  not checked (D-080), so plate-solver could become internal with no route
  change. The subscription judge's private requirement is unchanged. Today's
  judge runs on the gateway.
- **Private repositories at the wiring door.** Wiring refuses a private
  repository even in an Enterprise Cloud organization that readiness has
  admitted since #607 (2026-09-16). That is a separate defect, and fixing it
  would change cells this spec holds fixed.
- **An organization plan the token cannot read.** GitHub returns an
  organization's plan only to its owners, or to a token with `admin:org`. A
  private repository in an Enterprise Cloud organization whose Operator is
  neither is refused with the "upgrade the organization" remedy. An internal
  repository needs no plan read, so this spec avoids the problem without fixing
  it for private repositories.
- **Which host `gh` addresses.** The factory reads `gh`'s configured host, and
  nothing here changes it.
- **Creating an internal repository, or changing one's visibility.** Each is an
  Operator action on Bryan's word.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006]
```
