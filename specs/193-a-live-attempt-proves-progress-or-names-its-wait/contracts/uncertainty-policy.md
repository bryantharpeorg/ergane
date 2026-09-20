> Shared release contract. Its URL is stable; implementation owners are assigned
> in the [current allocation](../../../docs/operator-release-2026-09-19/story-allocation.md).
> Reading this contract does not add the former whole-feature dependency chain.

# Quiet-work uncertainty policy

Planning contract owned by 193, consumed by 162/196 and reported through 195.
Accepted behavior: D17/D23/D24. This is an attention rule, not authority to stop,
restart or reset recovery counts.

## Common configuration

Proposed field: `supervision.uncertainty_alert_after_s` in the active manifest,
`ergane.yaml`, with default 600 seconds. The common manifest parser accepts a
positive integer, rejects booleans/unknown fields/malformed values and resolves
one typed policy value with source provenance. No client or adapter gets a
separate hidden timeout. Omission uses the declared common default.

193 owns the parser/schema addition. Its implementation must follow the worker
parser upgrade barrier and shared-file order with 195/194. This planning task
does not add the field to the live manifest. Effective value and source travel
in the supervised work's policy snapshot and 195's receipt.

## Which deadline applies

Use a known deadline only when it belongs to the actual operation being assessed
and comes from its owning execution contract: for example, the configured test
deadline applied to that running test. Keep the original deadline, not a fresh
duration measured from the latest monitoring check.

A whole-agent/attempt ceiling does not become the deadline of an inner operation
whose identity or completion is uncertain. An unsupported client field or model
claim does not manufacture a trusted deadline. With no usable operation deadline,
apply the shared uncertainty fallback.

## Clock and evidence transitions

- Start the fallback interval when automatic checks first record the operation's
  state as inconclusive; persist its identity, start and policy snapshot.
- Repeated checks, heartbeat/output alone, reconnection, client restart, source
  rotation and provider changes do not restart the same uncertainty interval.
- A trusted completion/failure, a verified relevant progress fact or an explicit
  owned wait can resolve the uncertainty. A source gap cannot be called progress.
  Record the resolving evidence, not only a new health timestamp.
- A later distinct uncertainty interval may have a new start. This does not
  reset recovery counts: 196 still requires proof of passing the blocked step.
- An actual new operation has its own identity and original deadline; renaming
  the same uncertain operation cannot grant another quiet window.
- Workflow orchestration uses durable workflow time. Process-local elapsed
  checks use monotonic time; cross-host wall-clock subtraction cannot invent a
  stall. If an external deadline cannot be mapped reliably, report that gap and
  use the fallback rather than silently extending the wait.
- Retain the resolved policy for the interval. A settings edit applies through
  an explicit new policy snapshot, not a hidden reset of an active timer.

At the applicable boundary, emit one actionable attention transition carrying
the operation, observed evidence, gaps and effective limit. Continue monitoring
the running work. This alert itself does not terminate or restart it. Repeated
unchanged assessments do not generate more alerts or model turns; a material
change or resolution updates the same incident history.

A confirmed loop/crash/wedge follows its separate detection/recovery contract
without waiting for the uncertainty fallback. An existing operation's own timeout
or explicit cancellation retains its execution contract; the attention observer
must not claim to suppress or cause those outcomes.

## Required acceptance cases

1. A quiet test with an actual 30-minute deadline is not interrupted merely
   because ten minutes passed; its own timeout remains in force.
2. An inconclusive operation without a deadline asks after the configured fallback,
   including a nondefault value shared by both supported clients.
3. Repeated heartbeats, reconnect and source rotation cannot extend the interval;
   host clock skew cannot trigger premature attention.
4. A restart or partial progress may change the observation state but cannot
   reset 196's failed-recovery history without blocked-step completion.
5. A multi-hour outer attempt ceiling does not suppress the fallback for an
   unknown inner operation.
6. An unchanged post-alert interval generates no repeated interruption; a trusted
   terminal result resolves the incident while retaining the original evidence.
