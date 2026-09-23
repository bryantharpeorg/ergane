# US5 scorer boundary evidence

## Source and commands

- Source revision: `e2a5e4d0ca16898d9469fe3d2e0fbc0ad25f374d`.
- Command:
  `uv run pytest
  "tests/test_195_us5_scorer_boundary.py::test_epic_kill_cancels_provider_and_retains_one_owner_fence"
  "tests/test_195_us5_scorer_boundary.py::test_workflow_refusal_returns_unavailable_and_teardown" -q`.
- Bounded cancellation and pre-provider refusal result: `2 passed, 1 warning
  in 1.74s`.
- Command:
  `uv run pytest tests/test_195_us5_scorer_boundary.py
  tests/test_verify_activities.py tests/test_subscription_judge_workflow.py
  tests/test_attestation_archive.py tests/test_attestation_judge_history.py
  tests/test_workgraph_models.py tests/test_temporal_payload_shape.py -q`.
- Focused result: `304 passed, 6 warnings in 10.03s`.
- Command: `uv run pytest -q`.
- Full handoff result: `7431 passed, 58 skipped, 21 warnings in 850.84s
  (0:14:10)`. The logged Temporal client retries after the suite are teardown
  noise from test-owned servers; no deterministic test failed.

## Readiness contract

`RunJudgeInput` now carries the frozen target, candidate fingerprint,
criteria fingerprint, and versioned scorer requirements. The workflow enriches
the requirements with the exact scoring job, invocation, route, backend, model
alias, reasoning effort, diff bound, and candidate fingerprint at each scoring
command boundary. Legacy payloads keep `scoring_requirements: null` and the old
activity behavior.

At the real `run_judge` activity boundary, before either provider call, the
actual Temporal execution identity and worker boot facts are observed. The
receipt validates target, scoring job, invocation, delivery, candidate,
criteria, routing, strict scoring, pending-review capability, owner admission,
and actual host before persistence. The judge-scope receipt is written to the
existing readiness-receipt journal. A refusal records
`readiness_unavailable` and raises `JUDGE_UNAVAILABLE`; it never returns a
verdict or changes route.

## Proof and negative controls

- Gateway and subscription fixtures prove readiness precedes the provider
  request and bind the receipt to the exact job, invocation, candidate,
  criteria, role, route, backend, model, and host.
- The subscription fixture uses a fake provider, a private-target workflow
  profile, and a fake free/admitted owner. No live provider or Temporal server
  is contacted.
- Inactive legacy scoring runs twice without writing a receipt or changing the
  old provider behavior.
- Duplicate delivery invokes the fake provider twice, rechecks owner admission,
  and records exactly one launch/receipt/evaluation pair.
- Epic kill cancels the fake provider within 1.5 seconds, preserves one judge
  teardown, and retains the judge receipt. The pre-provider refusal control
  ends promptly without opening a landing PR or calling the provider.
- A pending-review fake consumer treats the typed `UNAVAILABLE` result as
  pending review; it does not read it as approval.
- Strict-review and pending-review capability controls both refuse activation
  before provider execution and persist the distinct readiness-unavailable
  evaluation.
- Route/backend combinations, fingerprint types, and capability types are
  validated as closed requirements rather than coerced.

## Remaining activation prerequisite

Strict scoring activation remains gated on the landed 194 pending-review
policy and on 199 providing the real supported-client/worker qualification.
The fixtures here use explicit fakes and do not claim a deployed capability.

## Candidate size

At the time of this artifact, the implementation, tests, and artifact diff
measured `48641` bytes with
`git diff --no-ext-diff -- factory/activities/verify_activities.py
factory/workgraph/workflow.py | wc -c` plus
`git diff --no-ext-diff --no-index /dev/null
tests/test_195_us5_scorer_boundary.py | wc -c` plus this artifact. It is below
the 65,536-byte refusal bound.
