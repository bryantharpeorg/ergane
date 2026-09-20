# 0.7 cross-spec integration review

Reviewed 2026-09-20 against `7cfa628139718fe79b13624b1f157d01c166c994`.
This is refinement evidence. The implementation, installed-client qualification
and release pilot have not run. All identified product choices are resolved through D47.

## One owner at each boundary

| Boundary | Producer and consumer contract | Required negative case |
| --- | --- | --- |
| Current runtime and capability | 201 supplies immutable observed receipts; every actual launch rechecks current host, route and inputs. A receipt is evidence, not authority. | Correct local CLI configuration with a stale or wrong-host worker refuses before effect. |
| Batch authority | 162's host workflow serializes grants, membership, stop and deadline; existing roadmap/epic workflows retain scheduling. | A lost grant acknowledgement, removal racing admission or client reconnect cannot create another execution. |
| Preserved continuation | 162-US10 retains batch/work identity across a new mandate and any linked closed-epic continuation. 196 rebinds existing hold generations;194 rechecks its candidate. | Fresh approval does not answer a review/memory hold, reset cause history or replenish extra coding credit. |
| Native Operator-agent ownership | 206-US1 owns process/session generations and typed inspect/stop/resume receipts. 193 observes;197 switches provider;196 restarts qualified owned work. | Two control requests cannot replace the same unfenced process. A signal or timeout is not proof it stopped. |
| Delegated interpretation | 192-US7 supplies owned read-only child submit/inspect/stop;212 qualifies the subscription;213-US1 owns bounded request/result validation;196-US7 registers it. | An unchanged fingerprint or uncertain prior launch cannot spend another model turn. The model cannot execute its proposal. |
| Progress evidence | 124 publishes bounded structural events. 207 separates liveness, activity, useful progress, wait and incomplete coverage. | Silence, expected repetition, provider backoff and lost event coverage cannot establish a confirmed loop. |
| Recovery | 196 retains per-cause history at a blocked step; positive step completion alone resets it. Physical restart is distinct from coding allowance. | A renamed symptom, restart, partial progress, new provider or batch resume cannot reset a cause budget. |
| Independent review | 194 owns candidate-bound pending review and one retry owner. 208 supplies the guarded hold and exact reply protocol. | No outage becomes PASS, a coding failure, another landing recovery or an automatic retry after the pause. |
| Channels | 203 supplies shared CLI/LAN authority;196 uses the same guarded decision service for Telegram, CLI and LAN. | A stale or duplicate reply cannot execute again; uncertain notification delivery is not a second decision. |
| Context and providers | 192 pauses all affected Operator-agent work on required-memory failure. 197 may resume provider-outage work only when every independent hold permits it. | A recovered provider or memory service cannot clear the memory/review/recovery hold. |
| Qualification | 199 reads owner evidence and evaluates the frozen case catalogue and 6–10-story cohort. | Missing, held or failed work remains in the denominator; lower interruption counts cannot conceal lost work or weaker review. |

The shared [hold contract](../../specs/196-delegated-recovery-stops-at-its-authority-and-reports-the-outcome/contracts/hold-interface.md)
now explicitly covers memory, uncertainty attention and fresh-approval rebinding.
216-US1 includes the actual rebind/late-result/unchanged-input cases. Bounded
interpretation has its own213-US1 slice so that the coding-grant story does not
silently acquire an unimplemented model runner.

## Common settings and distinct clocks

| Governing value | Owning configuration or recorded policy | Consumer |
| --- | --- | --- |
| Quiet-state reconciliation | Common `supervision.reconciliation_interval_s`, default30 seconds, range5–300 | 162 |
| Inconclusive running work | Known inner operation deadline; otherwise common `supervision.uncertainty_alert_after_s`, default600 seconds | 193, exposed by195 receipt |
| Confirmed recovery non-start | One recorded300-second startup window for that action | 196 |
| Reviewer outage | Common `review.unavailable_attention_after_s`, default900 seconds | 194 |
| Gate reuse age | Common `review.gate_evidence_max_age_s`; omitted gates have no invented age-only expiry | 194 |
| Required-memory calls | Existing common `memory.timeout_s`, default5 seconds | 192 |
| Bounded background interpretation | Common `operator.interpretation_timeout_s`, default60 seconds, range1–120 | 212 parser,213-US1 execution |
| Optional batch deadline | Explicit mandate snapshot; absence is valid | 162 |

New configuration is captured in a versioned policy snapshot. Editing a default
does not silently rewrite an active clock. Reconnect and repeated errors do not
start fresh windows. Attention time, inference time, recovery startup time and
batch authority expiry are distinct; no common fallback may override a known
inner operation deadline or revive a held action.

## Dependency and shared-source review

The former ten-epic serial chain is superseded by 27 implementation packages
under D47. [Concurrency review](concurrency-review.md) explains the producer
boundaries and retained shared-file ordering. The actual graph comes from each
spec's frontmatter and task-aware story derivation; see [DAG](release-dag.md).
All 58 story acceptance texts are preserved, with explicit identity mapping.
The validated two-epic/two-story schedule uses 28 rounds; the lower bound is 27.

## Sizing and qualification limits

Each plan gives an implementation-plus-tests-plus-compact-evidence estimate
below the existing64KiB story-diff refusal boundary. Highest-risk slices are
162's actual admission/stop/LAN integration,192's owned native process and memory
binding,194-US3's pending scheduler, and210-US1's preserved physical restart.
Their contracts name actual caller proof and preserve essential negative cases.
196's interpretation runner was separated intoUS8 to keep it out of the
guidance-grant slice.

These estimates are not measured future diffs. At the implementation handoff,
recheck the new prerequisite tree and revise an oversized slice before dispatch;
do not drop tests/evidence or discover the64KiB refusal after spending an attempt.
Native hook fields, redraw/reattach, subscription status and Hindsight compatibility
need the real supported-version matrix during implementation. Unsupported clients
must report an explicit unavailable capability rather than claim prompt-based
enforcement. Synthetic fixtures establish deterministic behavior, not deployed
client support or a successful pilot.

## Landing and activation are separate

The current staged activation sequence is in [concurrency-review.md](concurrency-review.md).
208-US1 owns the prospective standards change;196 joins the completed recovery
consumers;216 owns final strict-review activation after194 and196. Real-client
qualification, worker refresh approval and the frozen pilot remain execution
obligations. No new policy applies retroactively to running histories.

## Closing result

D46 is implemented in the plan as214-US2: automatic current-evidence factual
answers before a human page, distinct agent provenance, guarded settlement and
actual next-prompt delivery.193's typed recurrence rule and196's existing recovery
prevent unlimited refunded question loops. Conflicts, product choices and broader
authority still reach the human. No product question remains.

All 27 trios pass the repository validator. The same 58 stories now have a valid
28-round schedule at two active epics and two stories each. Planning readiness
is distinct from implementation, installed-client qualification and the pilot.
