# Implementation Plan: Provider switching and outage continuity

**Checked source**: `7cfa628139718fe79b13624b1f157d01c166c994`
**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md)

## Assignment and prerequisite contracts

This package is one independently dispatchable portion of the accepted 0.7
behavior. Implement only its assigned story slices, with the complete original
acceptance strength, required tests and preserved runtime boundaries.

| Local story | Previous planning identity | Deliverable |
| --- | --- | --- |
| US2 | 197-US2 | One fenced switch restores the same authorized work |
| US3 | 197-US3 | All-provider outage stays quiet and resumes only current authority |
| US4 | 197-US4 | Installed controls expose provider state and actual outcomes |

Required landed packages:

- [212: Qualified operator provider eligibility](../212-operator-provider-eligibility-is-qualified-and-read-only/spec.md).
- [193: Live progress consumers](../193-a-live-attempt-proves-progress-or-names-its-wait/spec.md).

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
| US2 | New `factory/operator/provider_transition.py`;192 `session_owner.py` transition binding;162 action-journal use and context restoration | `tests/test_197_us2_switch.py`: real owner with disposable native programs and crash boundaries |
| US3 | New `factory/activities/operator_provider_activities.py`;162 `host_workflow.py`; `factory/worker.py` registration; durable availability/pause state | `tests/test_197_us3_outage.py`: Temporal time-skipping and actual host owner |
| US4 | Existing `factory/cli/nouns/operator.py`, operator status/LAN projection and `docs/cli/operator.md`; provider capability rows in `docs/agents/capabilities.md` | `tests/test_197_us4_controls.py`: real installed CLI, shared read model, no effects on read |

## US2: durable switch transaction and sticky fallback

`ProviderTransition` is versioned and contains exact Ergane session/work/
authority generation, transition id, prior native invocation/provider, reason
evidence, frozen provider order, chosen candidate, existing holds, prior-effect
references, context revision and new native identity. States distinguish
requested, reconciling, stopping, stopped, starting, active, held and outcome-unknown.

Run through 162's journal:
1. Confirm qualified outage/explicit switch and current operator-role authority.
2. Reconcile every in-doubt owned action and operation result.
3. Call192's `stop_owned` for the exact old generation; record confirmed stop/
   terminal receipt and preserved work. A timeout or signal send alone is not proof.
4. Choose the first fresh eligible configured alternative, excluding the current
   failed provider. Reserve transition and new invocation identity before launch.
5. Create a fresh provider-native session, passing192's bounded current brief and
   visible-history pointers. Never reuse the old provider's native conversation id.
6. At actual start recheck195 route/capability/ownership and all independent holds.
   Commit active-provider/native-id outcome only from the owner receipt.
7. Emit one provider-change outcome with exact source/reason and preserved history.

No dual execution across an acknowledgement loss. Confirmed non-start retains
one transition intent and uses its bounded startup handling; uncertain start
requires native owner reconciliation. A memory pause/explicit stop prevents
start even if the fallback itself is eligible. Native history and usage remain
attributed to each actual provider; summaries do not relabel old work.

D37: once active, the fallback stays selected for this Ergane session. Preferred
provider recovery only updates status. A new explicitly created session may
re-evaluate preference; a transport reconnect is not a new session.
An explicit provider switch uses the same transaction/fences, requires an exact
current session revision and does not silently clear holds or expand task scope.

## US3: quiet outage and automatic authorized recovery

When no configured provider is eligible, persist one unavailable episode and
one logical actionable notice. Include affected operator roles, unavailability/
unknown reasons, preserved work and available deterministic monitoring.
Delivery failure remains visible and may use the existing bounded notification
transport retry with the same id; it must not produce a new question on each tick.
This episode is not a new reply-required hold by itself (D38).

Use bounded read-only checks with30/60/120/300-second backoff while unchanged.
A known provider retry-after/reset postpones checks until its valid boundary;
do not perform early model probes. Cap each status activity at5 seconds and
one in flight per provider/session scope, coalescing concurrent subscribers
under the host owner. Persist due times and status versions across restart;
changed evidence resets cadence, not authority or recovery counters.

Recovery evidence must come from a qualified current status/update. An expired
authoritative quota-reset time permits the next **authorized work attempt** if
account/route remains qualified; it is not proof a probe succeeded. Label this
retry eligibility distinctly and immediately retain any renewed limit without
spinning. Unknown transport status without a qualified recovery reading remains
unknown; elapsed time alone cannot mark it healthy. Auth refresh/login remains
an operator action, not automatic repair.

Before auto-resume, reconcile transition/old execution, current work identity,
authority and every independent hold. Preserve192 memory pause,194 review pause,
196 recovery hold when present, explicit stop, consumed coding credit and
D29 admission rules. Missing/unknown hold state refuses continuation.
Use a versioned generic blocked-reason projection already owned by 192/162;
196 registers its later hold type, avoiding a reverse implementation dependency.

Available deterministic supervision and pending-decision access continue without
a model or provider-specific session. If a recovered provider starts work,
end the outage episode and emit its changed outcome once. D43 means a detached
authorized session can resume; lack of a terminal does not grant new work or
answer any pending decision.

Replay supports absent legacy provider policy and preserves frozen session
order/status/episode identity for opted-in histories. New activities/payload
fields deploy before activation. Register cancellation/heartbeat/timeouts in the
actual worker and keep native owned execution independent of a dropped UI socket.

## US4: controls, visibility and qualification

Extend `ergane operator status` and shared LAN read projection with current
actual provider/model/route, status age/source, unavailable episode, last
transition outcome, next permitted check and independent blocked reasons.
No private account/credential data or raw exception/URL is displayed.
Read commands never launch a process, refresh a token or perform a model probe.

Add `ergane operator switch --session <id> --provider <id> --revision <n>`
using the same transition service and effect id as automatic selection. Expose
only the configured supported operator providers; refuse builder/judge scopes.
Report accepted/stopping/in-doubt/active outcomes distinctly. Preserve existing
guarded CLI/LAN control rules; this spec does not create a new public control port.

Document common settings, initial selection, sticky fallback, one-alert outage,
auto-resume and independent holds. Installation preserves current provider
profiles; there is no hidden login step. Verify built wheel/rebuilt sdist outside
the source checkout.199 later requires real-version/account/route/control proof
for both native clients on declared hosts. A stub proving the state machine
cannot prove a real subscription entitlement.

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
implementation+tests/evidence: 212-US1 30–45KiB, US2 35–50KiB, US3 30–45KiB,
US4 20–35KiB. Split by actual owner if the configured diff bound is threatened.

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
