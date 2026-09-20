# Ergane 0.7 — implementation readiness

**27 ready core trios; no pending product choices.** The same 58 stories,
239 acceptance scenarios and346 tasks cover the accepted operator release.
Spec200 remains deferred. D47 changes package boundaries for real concurrency;
D01–D46 behavior is preserved.

[Overview](release-overview.html) · [Whole-release DAG](release-dag.html) ·
[Story allocation](story-allocation.md) · [Validation](validation.md)

| Spec | Stories | Scenarios | Tasks | Readiness |
| --- | ---: | ---: | ---: | --- |
| [198](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md) | 3 | 13 | 21 | Ready; opening root |
| [201](../../specs/201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md) | 3 | 11 | 16 | Ready; opening root |
| [195](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md) | 2 | 8 | 14 | Ready; awaits actual prerequisites |
| [202](../../specs/202-batch-records-and-quiet-observation-have-durable-identity/spec.md) | 3 | 12 | 16 | Ready; awaits actual prerequisites |
| [205](../../specs/205-operator-context-and-memory-retain-scope-and-provenance/spec.md) | 2 | 8 | 12 | Ready; awaits actual prerequisites |
| [209](../../specs/209-review-candidates-and-transports-have-exact-identity/spec.md) | 2 | 8 | 12 | Ready; awaits actual prerequisites |
| [217](../../specs/217-qualification-inputs-and-accounting-freeze-their-evidence/spec.md) | 1 | 4 | 6 | Ready; awaits actual prerequisites |
| [162](../../specs/162-away-mode-has-one-owner-and-an-explicit-policy/spec.md) | 5 | 22 | 28 | Ready; awaits actual prerequisites |
| [204](../../specs/204-bounded-native-events-have-one-journal/spec.md) | 3 | 12 | 20 | Ready; awaits actual prerequisites |
| [203](../../specs/203-batch-controls-use-one-service-in-cli-and-lan/spec.md) | 2 | 8 | 12 | Ready; awaits actual prerequisites |
| [124](../../specs/124-the-factory-emits-what-it-just-did/spec.md) | 2 | 9 | 13 | Ready; awaits actual prerequisites |
| [207](../../specs/207-progress-evidence-distinguishes-loops-from-legitimate-waits/spec.md) | 3 | 12 | 16 | Ready; awaits actual prerequisites |
| [206](../../specs/206-native-session-ownership-consumes-terminal-results-once/spec.md) | 2 | 9 | 11 | Ready; awaits actual prerequisites |
| [208](../../specs/208-recovery-policy-and-shared-holds-preserve-authority/spec.md) | 2 | 8 | 11 | Ready; awaits actual prerequisites |
| [192](../../specs/192-one-launch-restores-the-operators-working-context/spec.md) | 5 | 20 | 30 | Ready; awaits actual prerequisites |
| [210](../../specs/210-factory-recovery-preserves-the-original-coding-contract/spec.md) | 1 | 5 | 6 | Ready; awaits actual prerequisites |
| [211](../../specs/211-all-decision-channels-settle-the-same-guarded-hold/spec.md) | 1 | 4 | 5 | Ready; awaits actual prerequisites |
| [193](../../specs/193-a-live-attempt-proves-progress-or-names-its-wait/spec.md) | 1 | 4 | 6 | Ready; awaits actual prerequisites |
| [212](../../specs/212-operator-provider-eligibility-is-qualified-and-read-only/spec.md) | 1 | 4 | 5 | Ready; awaits actual prerequisites |
| [197](../../specs/197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/spec.md) | 3 | 12 | 16 | Ready; awaits actual prerequisites |
| [213](../../specs/213-bounded-interpretation-produces-evidence-without-authority/spec.md) | 1 | 4 | 6 | Ready; awaits actual prerequisites |
| [214](../../specs/214-guidance-and-factual-answers-use-current-evidence/spec.md) | 2 | 9 | 13 | Ready; awaits actual prerequisites |
| [215](../../specs/215-operator-agent-recovery-preserves-native-owner-fences/spec.md) | 1 | 4 | 5 | Ready; awaits actual prerequisites |
| [196](../../specs/196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/spec.md) | 1 | 4 | 6 | Ready; awaits actual prerequisites |
| [194](../../specs/194-independent-review-stays-pending-until-it-actually-approves/spec.md) | 2 | 9 | 14 | Ready; awaits actual prerequisites |
| [216](../../specs/216-review-controls-and-activation-preserve-retained-holds/spec.md) | 1 | 4 | 8 | Ready; awaits actual prerequisites |
| [199](../../specs/199-the-operator-release-proves-less-waste-with-the-same-quality/spec.md) | 3 | 12 | 18 | Ready; awaits actual prerequisites |

## Refinement evidence

Every acceptance text is conserved under the explicit story mapping. All task
slices remain assigned and scenario-covered. All27 trios pass the repository
validator with zero refusals, advisories, skipped layers or inferred contention
edges. The declared-path cross-package audit reports no unordered shared writers.
Semantic review covers producer APIs, final actual callers, independent holds,
legacy compatibility, common settings, tests, sizing and activation barriers.

The default schedule is checked independently for all58 stories, exact merged
prerequisites, two active epic slots and two stories per epic. It takes28 rounds;
27 is the dependency-only lower bound. The heuristic does not prove28 optimal.
Declared readiness opens198 and201; no prerequisite is falsely marked landed.

208-US1 owns the prospective standards patch;213-US1 owns bounded interpretation;
214-US2 owns factual answers;196-US7 joins recovery/interpretation on the host;
216-US1 owns final strict-review activation after actual caller integration.
The standards amendment is prepared, not applied. Current routes/catalog and
factory services remain untouched. See integration-review.md for contracts.

## Execution obligations

Before dispatch, integrate the sanitized planning package through the normal
review/merge path and recheck the actual prerequisite tree, source anchors,
provider ownership and implementation-plus-evidence size against the64KiB bound.
Implement and verify all caller/replay/negative cases. Qualify installed native
clients, host reconnect, subscriptions, Hindsight and LAN control. Final199
qualification and the frozen6–10-story pilot require real evidence before calling
0.7 released. Worker refreshes require the human's approval, including idle periods.

The separate monitor handoff is ready to paste into a fresh Codex desktop task.
No monitor, factory epic, worker refresh, commit, push or product release was
started by this refinement. The private planning preview is updated separately.
