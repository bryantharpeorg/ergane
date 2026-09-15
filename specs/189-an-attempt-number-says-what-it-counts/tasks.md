# Tasks: an attempt number says what it counts

This spec is deferred until after 0.6. Do not dispatch it before full
refinement and the operator's separate decision on whether an absolute launch
ceiling exists.

## User Story 1 — Name every accounting unit

- [ ] [US1-S1] Inventory dashboard, CLI, notification, evidence and attestation
      counters and map each to its immutable source identity.
- [ ] [US1-S2] Add the retained spec-185 six-launch/two-ordinary-attempt
      projection plus specs 180/181 multi-story and multi-run controls.
- [ ] [US1-S3] Define and test labels for launch/span ordinal, ordinary
      ladder-consuming attempt, question continuation, promotion/debugger cycle,
      story and workflow run.
- [ ] [US1-S4] Prove detail and aggregates reconcile without renumbering or
      collapsing historical records.
- [ ] [US1-S5] Obtain and encode the separate operator decision for any absolute
      ceiling, including counted events and exhaustion behavior; if declined,
      retain observability only.
- [ ] [US1] Implement the refined additive accounting contract and run its
      consumer, compatibility and full-gate regressions.

## Verification

- [ ] All displayed counters reconcile to independently computed immutable
      source sets.
- [ ] Existing ladder configuration and historical records remain unchanged.
- [ ] No runtime ceiling exists unless the separately specified decision and
      tests are present.
