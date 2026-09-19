---
state: draft
depends_on_landed: []
---

# Feature Specification: subscription-backed independent judging

## Scope and authorization

On 2026-09-19 the operator selected Sol with high reasoning, prohibited OpenAI
API keys, and explicitly approved native subscription-backed judging before
resuming PaperPelican US4 recovery. This replaces the gateway-only judge rule
for an explicitly selected Codex/subscription judge, not for producing nodes.
No builder route, deterministic gate, acceptance criterion, or landing authority
changes. The public Ergane repository receives code and synthetic tests only;
live subscription scoring is exercised locally against private PaperPelican.
The operator-approved scoring-only amendment is D-059 / Constitution 2.10.0.

## User Scenarios & Testing

### User Story 1 - The selected account judges the exact evidence (Priority: P1)

As an operator, I can select a Codex/subscription judge with declared model,
reasoning effort and timeout without supplying an OpenAI API key.

**Acceptance Scenarios**:

1. **Given** an explicit Codex/subscription judge, **When** scoring starts,
   **Then** the frozen model, effort and timeout reach the local Codex process,
   ChatGPT login is enforced, and no gateway or OpenAI API key is passed or minted.
2. **Given** a diff, criteria snapshot and deterministic measurements, **When**
   Codex scores them, **Then** it receives the same evidence and strict verdict
   contract as the gateway judge, without repository tools or write access.
3. **Given** a malformed, partial or contradictory verdict, **When** it is
   parsed, **Then** the existing per-scenario rules and bounded re-asks apply;
   missing scenarios and failed scenarios cannot become approval.
4. **Given** a timeout, failed CLI, missing login or attempted tool use,
   **When** the invocation ends, **Then** it cannot approve the node, no other
   provider is tried, and the process and its descendants are stopped.
5. **Given** a completed scoring invocation, **When** evidence is recorded,
   **Then** the invocation, exact tested revision, criteria fingerprint, backend,
   model, effort and supported usage counters remain attributable; absent
   account usage and cost stay unknown and credential contents are never logged.
6. **Given** gateway configurations or workflow histories from before this
   change, **When** they execute or replay, **Then** their existing route and
   payload meaning are preserved and deterministic merge gates remain required.
7. **Given** a target not observed private, **When** a subscription judge is
   selected, **Then** the workflow refuses before dispatching a builder or scorer.

## Functional Requirements

- **FR-001**: The registry MUST explicitly select runner, route, model, reasoning
  effort and a positive bounded timeout for subscription judging; no fallback
  model may be configured for that judge.
- **FR-002**: Subscription scoring MUST reuse the current prompt and parser,
  run read-only with tools disabled, enforce ChatGPT login, and exclude inherited
  provider credentials and user/project tool configuration. The declared model
  MUST have a bundled Code-Mode-only interface and support the declared effort;
  any broader or unknown model capability MUST be refused before scoring.
  A subscription judge MUST be refused for a target not observed private.
- **FR-003**: Missing, malformed or unavailable scoring MUST NOT be accepted as
  a successful subscription judge. Retries and process lifetime MUST be bounded,
  and the activity MUST heartbeat so an epic stop reaches and reaps the scorer.
- **FR-004**: Launch and evaluation evidence MUST retain attribution and real
  supported counters, without inventing totals or leaking secrets.
- **FR-005**: Existing gateway judging, producing-node policies, deterministic
  gates, merge-queue discipline and historical workflow replay MUST be preserved.

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005]
```
