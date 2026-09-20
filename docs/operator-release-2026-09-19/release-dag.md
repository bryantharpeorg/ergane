# Ergane 0.7 release DAG

Status: **refined**. 27 execution specs across 10 feature areas; 58 stories, 239 scenarios, 346 tasks.

Default capacity: two active epics, two stories per epic. **28 planned rounds**, versus 47 in the previous serial plan (40.4% fewer). Dependency-only lower bound: 27 rounds. This valid schedule is not a proved optimum.

Budget 25–35% less elapsed build time; actual savings depend on story duration, retries, review and landing. A hypothetical 10-day build would become about 6.5–7.5 days; this is a ratio example, not a duration forecast.

```mermaid
flowchart TD
  E198["198: Coherent refinement and testing<br/>3 stories"]
  E201["201: Runtime and readiness foundations<br/>3 stories"]
  E195["195: Actual builder and scorer readiness<br/>2 stories"]
  E202["202: Batch records and quiet observation<br/>3 stories"]
  E205["205: Context storage and Hindsight<br/>2 stories"]
  E209["209: Review candidate and delivery foundations<br/>2 stories"]
  E217["217: Qualification evidence and accounting<br/>1 stories"]
  E162["162: Host ownership and batch lifecycle<br/>5 stories"]
  E204["204: Event journal and native capture<br/>3 stories"]
  E203["203: CLI and LAN batch controls<br/>2 stories"]
  E124["124: Workflow events and isolated webhooks<br/>2 stories"]
  E207["207: Progress rules and uncertainty clock<br/>3 stories"]
  E206["206: Native owner and terminal results<br/>2 stories"]
  E208["208: Recovery policy and shared holds<br/>2 stories"]
  E192["192: Native bindings, memory pause and delegation<br/>5 stories"]
  E210["210: Preserved factory-agent recovery<br/>1 stories"]
  E211["211: Guarded decisions across channels<br/>1 stories"]
  E193["193: Live progress consumers<br/>1 stories"]
  E212["212: Qualified operator provider eligibility<br/>1 stories"]
  E197["197: Provider switching and outage continuity<br/>3 stories"]
  E213["213: Bounded evidence interpretation<br/>1 stories"]
  E214["214: Guidance grants and factual answers<br/>2 stories"]
  E215["215: Preserved Operator-agent recovery<br/>1 stories"]
  E196["196: Recovery integration and activation<br/>1 stories"]
  E194["194: Pending review in all factory callers<br/>2 stories"]
  E216["216: Review controls and final activation<br/>1 stories"]
  E199["199: Combined qualification and pilot evaluation<br/>3 stories"]
  E198 --> E195
  E201 --> E195
  E201 --> E202
  E201 --> E205
  E201 --> E209
  E201 --> E217
  E195 --> E162
  E202 --> E162
  E202 --> E204
  E162 --> E203
  E162 --> E124
  E204 --> E124
  E204 --> E207
  E195 --> E207
  E124 --> E206
  E205 --> E206
  E207 --> E208
  E209 --> E208
  E206 --> E192
  E203 --> E192
  E124 --> E210
  E208 --> E210
  E203 --> E211
  E208 --> E211
  E192 --> E193
  E210 --> E193
  E192 --> E212
  E207 --> E212
  E212 --> E197
  E193 --> E197
  E212 --> E213
  E208 --> E213
  E213 --> E214
  E211 --> E214
  E193 --> E214
  E197 --> E215
  E214 --> E196
  E215 --> E196
  E214 --> E194
  E194 --> E216
  E196 --> E216
  E216 --> E199
  E217 --> E199
```

Redundant transitive arrows are omitted only from the drawing. Every declared dependency remains in JSON and scheduling. Spec 200 is deferred and excluded.

| Active epics | Stories per epic | Planned rounds |
| ---: | ---: | ---: |
| 1 | 1 | 58 |
| 1 | 2 | 52 |
| 2 | 1 | 31 |
| 2 | 2 | 28 |
| 3 | 2 | 27 |
| 4 | 2 | 27 |

| Spec | Stories | Local rounds at 2 | Starts after |
| --- | ---: | ---: | --- |
| [198: Coherent refinement and testing](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/spec.md) | 3 | 2 | Independent root |
| [201: Runtime and readiness foundations](../../specs/201-runtime-bindings-and-readiness-evidence-are-reusable/spec.md) | 3 | 2 | Independent root |
| [195: Actual builder and scorer readiness](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/spec.md) | 2 | 2 | 198, 201 |
| [202: Batch records and quiet observation](../../specs/202-batch-records-and-quiet-observation-have-durable-identity/spec.md) | 3 | 2 | 201 |
| [205: Context storage and Hindsight](../../specs/205-operator-context-and-memory-retain-scope-and-provenance/spec.md) | 2 | 2 | 201 |
| [209: Review candidate and delivery foundations](../../specs/209-review-candidates-and-transports-have-exact-identity/spec.md) | 2 | 1 | 201 |
| [217: Qualification evidence and accounting](../../specs/217-qualification-inputs-and-accounting-freeze-their-evidence/spec.md) | 1 | 1 | 201 |
| [162: Host ownership and batch lifecycle](../../specs/162-away-mode-has-one-owner-and-an-explicit-policy/spec.md) | 5 | 5 | 195, 202 |
| [204: Event journal and native capture](../../specs/204-bounded-native-events-have-one-journal/spec.md) | 3 | 3 | 202 |
| [203: CLI and LAN batch controls](../../specs/203-batch-controls-use-one-service-in-cli-and-lan/spec.md) | 2 | 2 | 162 |
| [124: Workflow events and isolated webhooks](../../specs/124-the-factory-emits-what-it-just-did/spec.md) | 2 | 2 | 162, 204 |
| [207: Progress rules and uncertainty clock](../../specs/207-progress-evidence-distinguishes-loops-from-legitimate-waits/spec.md) | 3 | 2 | 204, 195 |
| [206: Native owner and terminal results](../../specs/206-native-session-ownership-consumes-terminal-results-once/spec.md) | 2 | 2 | 124, 205 |
| [208: Recovery policy and shared holds](../../specs/208-recovery-policy-and-shared-holds-preserve-authority/spec.md) | 2 | 2 | 207, 209 |
| [192: Native bindings, memory pause and delegation](../../specs/192-one-launch-restores-the-operators-working-context/spec.md) | 5 | 4 | 206, 203 |
| [210: Preserved factory-agent recovery](../../specs/210-factory-recovery-preserves-the-original-coding-contract/spec.md) | 1 | 1 | 124, 208 |
| [211: Guarded decisions across channels](../../specs/211-all-decision-channels-settle-the-same-guarded-hold/spec.md) | 1 | 1 | 203, 208 |
| [193: Live progress consumers](../../specs/193-a-live-attempt-proves-progress-or-names-its-wait/spec.md) | 1 | 1 | 192, 210 |
| [212: Qualified operator provider eligibility](../../specs/212-operator-provider-eligibility-is-qualified-and-read-only/spec.md) | 1 | 1 | 192, 207 |
| [197: Provider switching and outage continuity](../../specs/197-an-operator-session-survives-a-subscription-outage-without-paid-fallback/spec.md) | 3 | 3 | 212, 193 |
| [213: Bounded evidence interpretation](../../specs/213-bounded-interpretation-produces-evidence-without-authority/spec.md) | 1 | 1 | 212, 208 |
| [214: Guidance grants and factual answers](../../specs/214-guidance-and-factual-answers-use-current-evidence/spec.md) | 2 | 2 | 213, 211, 193 |
| [215: Preserved Operator-agent recovery](../../specs/215-operator-agent-recovery-preserves-native-owner-fences/spec.md) | 1 | 1 | 197 |
| [196: Recovery integration and activation](../../specs/196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/spec.md) | 1 | 1 | 214, 215 |
| [194: Pending review in all factory callers](../../specs/194-independent-review-stays-pending-until-it-actually-approves/spec.md) | 2 | 2 | 214 |
| [216: Review controls and final activation](../../specs/216-review-controls-and-activation-preserve-retained-holds/spec.md) | 1 | 1 | 194, 196 |
| [199: Combined qualification and pilot evaluation](../../specs/199-the-operator-release-proves-less-waste-with-the-same-quality/spec.md) | 3 | 3 | 216, 217 |

- Whole-epic prerequisites come from current spec frontmatter; story edges come from the actual task-aware deriver.
- Two active epics and two concurrent stories per epic are the default model. A started epic holds its slot until complete.
- Each equal-duration unit includes implementation, verification and landing. Retries, differing story size, credential contention and queue delays are excluded.
- Global schedules use a validated longest-path-priority heuristic, not an asserted exact optimum. The dependency-only path is a lower bound.
- 25–35% elapsed savings is a planning estimate, not measured release performance. The 40% round reduction is the idealized model comparison.
- Additional splitting can be slower with only one epic slot; use the capacity controls to see the tradeoff.
- Worker refresh requires operator approval. Actual installed capacity and provider constraints must pass preflight.
- 200 remains deferred stretch. Actual implementation, activation and pilot qualification are future work.

[Interactive view](release-dag.html) · [Story lineage](story-allocation.md) · [Concurrency review](concurrency-review.md)
