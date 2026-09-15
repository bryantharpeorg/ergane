# Implementation Plan: an attempt number says what it counts

This plan deliberately remains a post-0.6 refinement placeholder. It records
the relevant source boundaries without selecting an absolute launch ceiling.

- `factory/workgraph/workflow.py:2065` projects the attempt about to run.
- `factory/verify/store.py:214` stores the verified attempt key; later schema
  comments distinguish dispatch identity from the attempt number it shares.
- `factory/cli/status.py:738` assembles measured attempt pace and
  `factory/cli/status.py:960` renders it.
- `factory/notify/messages.py:271` renders retained verification history.

Refinement must inventory every current dashboard, CLI, notification and
attestation consumer before choosing names. Define one vocabulary and source
identity for launch/span ordinal, ordinary ladder consumption, continuation,
promotion/debugger cycle, story and workflow run. Use spec 185 as the
six-launch/two-ordinary-attempt control and specs 180/181 as multi-story and
replacement-run controls.

The implementation must be additive and historical: do not rewrite stored
identities or reinterpret old rows. If the operator later wants an absolute
launch ceiling, refine it as explicit policy with its own configuration,
counted-event definition, exhaustion state, escalation behavior and migration
tests. No value or enforcement rule is inferred here.

## Traps

1. An agent launch is not necessarily a ladder-consuming verification attempt.
2. A question continuation is not a new ordinary rung merely because a client
   displays a higher launch ordinal.
3. Promotion and debugger budgets are separate configured dimensions.
4. Story and immutable workflow identities are part of every aggregate key.
5. Renaming a view must not rewrite history.
6. This deferred spec authorizes no runtime policy or absolute ceiling.
