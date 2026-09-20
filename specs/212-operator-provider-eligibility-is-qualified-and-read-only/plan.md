# Implementation Plan: Qualified operator provider eligibility

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US1 | 197-US1 | Availability proves the permitted route without changing credentials |

Required landed packages:

- [192: Native bindings, memory pause and delegation](../192-one-launch-restores-the-operators-working-context/spec.md).
- [207: Progress rules and uncertainty clock](../207-progress-evidence-distinguishes-loops-from-legitimate-waits/spec.md).

The dependencies above replace the former whole-feature sequence. Do not
restore that sequence from old research notes. Check actual task paths for
shared writers; a file conflict cannot be removed by omitting its declaration.
The [concurrency review](../../docs/operator-release-2026-09-19/concurrency-review.md)
names the retained integration ordering and producer/consumer boundaries.

## Source and architecture: Reuse and ownership

Reuse192's exact owned-session API and scoped brief/history;162's durable
action journal and host workflow;195's qualified runtime/route receipts;
193's operation/result identity and uncertainty facts. Keep existing
`CredentialStatus` in `factory/workgraph/credential_status.py` as a typed
credential observation, not proof of a complete subscription/availability check.
No import-time network calls or new dependency.

| Story | Owned changes | Actual proof boundary |
| --- | --- | --- |
| US1 | New `factory/operator/provider_models.py`, `provider_status.py`; additive common operator policy in `factory/controlplane/config.py`; status-only native adapter methods in192 provider modules;195 operator readiness integration | `tests/test_212_us1_eligibility.py`: actual adapter/config/last-launch check with versioned native evidence |

## US1: closed policy and qualified read-only status

Common `operator.providers` configuration is an ordered list of explicit
provider ids (`codex|claude`), operator-role model/profile references and enabled
flags. Only entries the operator configured may be selected. An explicit client
selection at launch is the initial preference for that session; remaining enabled
entries retain declared order. Do not infer a fallback from an installed binary
or an available API key. Old configuration has no new automatic provider switch.

This parser also owns common `operator.interpretation_timeout_s`: integer
seconds1–120, default60, excluding booleans and unknown keys. Preserve it through
serialization/readiness snapshots.213-US1 consumes it for bounded background
interpretation; it does not shorten an interactive session or override193's
uncertainty attention rule. Its absence in an old configuration enables no model
activity. Cover effective default, custom value, round-trip and invalid input.

`ProviderAvailability` binds provider/native version, host, declared role/model,
account-owner reference, observed route, evidence source/version, observed time,
validity limit, status, reason and optional authoritative reset/retry-after.
Statuses distinguish eligible, quota-limited, transport-unavailable, unauthenticated,
wrong-route, unsupported, owner-busy, unconfigured and unknown. Role must be
operator-agent or supervisor-interpretation. Builder/judge requests refuse.

Qualify per-provider native read-only status:
- Codex account/rate-limit structured reads where supported, configured not to
  refresh/login. Authentication state must distinguish subscription from API.
  Do not set a forced login method on a shared profile as a probe: the documented
  mismatch path can log the operator out.
- Claude's versioned auth-status/account-type fields plus qualified native limit/
 error events. Console OAuth without an API key is still not Claude.ai subscription.
  Bare mode is not a subscription path. Auth success alone is not quota recovery.
- Scope status/error observations to the actual selected invocation/profile.
  Do not parse arbitrary assistant text as a provider limit. Do not assume Codex
  structured signals exist for Claude.

A status check performs no model inference, refresh, account purchase or
configuration write. Preserve159/180 credential-owner rules; a busy owner is
resource contention and remains queued under its existing bound, not an outage.
Build a least-required environment for the selected native binding. Ambient
API keys/custom endpoints conflicting with a subscription route are refused or
excluded by the qualified binding, never silently inherited into fallback.
Secret values and raw account-status payloads are excluded from logs/receipts.

Default availability receipt validity60 seconds, a common finite positive
`operator.provider_status_max_age_s` setting. Readiness at the actual new
invocation rechecks the current route/owner using195; an old successful receipt
cannot authorize a different profile. Unknown account type is not eligible.
Missing structured coverage means unavailable capability, not a guessed route.

## Preserved checks: Traps and checks

- **No API key means free subscription**: Console OAuth and custom endpoints are
  explicit negative controls.
- **Probe changes credentials**: snapshot protected configuration/profile
  identities and assert no mutation; never print their secret content.
- **Fallback doubles an uncertain action**: success-before-acknowledgement and
  start-before-record crash tests at actual owner/effect boundaries.
- **Reconnect causes failback**: Ergane session identity survives transport
  attachment; only new session/explicit switch reselects preference.
- **Provider recovery clears another hold**: compose actual192 pause and generic
  later-review/recovery consumers; retain every blocked reason.
- **All unavailable means no supervision**: deterministic owner remains alive;
  do not mark factory builders stopped merely because operator models are down.
- **Timer proves availability**: distinguish permitted retry eligibility from
  confirmed healthy execution, with no paid/model probe.
- **Version help proves support**: retain actual later runtime matrix requirement.

Test first; per-story focused tests plus affected credential, owner, workflow
and CLI cases, then full declared gates and independent handoff. Estimated
implementation+tests/evidence: US1 30–45KiB, 197-US2 35–50KiB, 197-US3 30–45KiB,
197-US4 20–35KiB. Split by actual owner if the configured diff bound is threatened.

Rollout lands policy parser/receipts/owner behavior and worker registration before
enabling failover for new sessions. Rollback disables new automatic transitions,
preserves actual active provider/work/history and leaves existing holds intact.
No runtime/account/provider mutation or activation is authorized by this plan.

## Release integration and activation

Use the current [interface review](../../docs/operator-release-2026-09-19/integration-review.md),
[story allocation](../../docs/operator-release-2026-09-19/story-allocation.md) and
[release DAG](../../docs/operator-release-2026-09-19/release-dag.md). Keep runtime
upgrade, explicit worker-refresh approval, policy activation and the final pilot
separate from implementation landing. Rerun affected checks after relevant
edits; complete handoff gates, independent review and merge-group checks remain
required. Recheck implementation plus tests/evidence against the64KiB refusal
bound before dispatch; do not shrink required assertions to fit.
