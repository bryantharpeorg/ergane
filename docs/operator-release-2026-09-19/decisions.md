# Ergane 0.7 — decisions and remaining questions

Updated 2026-09-20 from the supplied feedback, subsequent interview and the
operator's confirmation of the [release understanding](0.7-operator-release-understanding.html).
This current planning register replaces the initial triage questions. It is not
the repository's immutable decision log and grants no live actions. Follow the
[refinement plan](refinement-plan.md) for sequence and completion criteria.

## Accepted product decisions

| ID | Decision | Owning specs |
| --- | --- | --- |
| D01 | 0.7 centers on fewer avoidable operator interventions: detect loops/wedged work, recover routinely within authority, and escalate useful decisions. Unexpected scenarios can still require the operator. | All; qualification 199 |
| D02 | One operator across multiple projects and local/remote factories. Official Codex CLI and Claude Code terminal clients first; desktop optional. Interactive operator agent runs on the selected factory host. | 192/195 |
| D03 | One host supervisor continues approved work independently of client closure; reconnect and restart preserve ownership, pending decisions and history. Temporal retains scheduling authority. | 162/124 |
| D04 | The operator approves a batch of specs. Other ready specs are not automatically admitted. CLI includes previous batches and their final state. Batch is distinct from an epic. | 162/196; 192 attachment |
| D05 | A batch mandate lasts until completion or explicit stop, optionally with a deadline, and survives client/host restart. Normal completion is land and attest through normal gates and merge queue. Promotion, deployment and publication remain separate. | 162/196 |
| D06 | Two failed supervisor recoveries per distinct cause (D18), separate from the builder ladder. Client/provider restart does not reset counts. Counts reset only after getting past the blocked step (D16); evidence-based cause matching and failure classification remain to refine. | 196/193 |
| D07 | Recovery is work-scoped and preserves useful work. Shared-service restarts, installs, credential changes, product-direction changes, discarding work and unknown authority require the operator. | 196/195 |
| D08 | After the two-failure boundary, hold affected work awaiting the operator's reply and continue unrelated approved work. Reconcile prospective behavior with current expiry/kill and broad pause rules explicitly. | 196/162 |
| D09 | Telegram is the initial alert/reply channel. Keep the decision actionable, accept replies bound to that decision, and report the outcome. Notify on changed decisions/urgency/outcomes rather than unchanged status. | 196/124 |
| D10 | Automatic subscription failover covers operator agent and supervisor only. Builder/judge routes remain frozen; preserve their work on outage. No paid API fallback. If no operator subscription is usable, preserve state while available deterministic monitoring continues. | 197/194 |
| D11 | Restore a compact working brief plus retrievable visible history. Automatically share personal preferences across hosts while keeping project decisions/work scoped; refresh live facts on connection. | 192 |
| D12 | Hindsight first using the existing memory direction. Retain explicit decisions, verified facts and labelled tentative lessons with provenance, corrections and reviewable history. Memory cannot grant authority or silently create binding rules. | 192/198 |
| D13 | Operator agent delegation covers research, refinement and review; factory nodes implement production code. Exact initial capability support still needs reconciliation. | 192/198/195 |
| D14 | CLI remains primary. A normal LAN page in the operator's own browser supports batches, outcomes and pending decisions with protected replies. Package the page/server source with Ergane. D33 settles core controls and ownership. | 162 core page; 196 decisions |
| D15 | Spec 200 is stretch for richer control-room work. No native macOS factory port, VM/sandbox rewrite, personal-browser automation or custom browser terminal is implied by core 0.7. | 200 and scope boundaries |
| D16 | Recovery count resets only after the agent gets past the blocked step. A successful restart, fresh output or meaningful partial progress alone cannot reset it. Accepted by multiple-choice reply on 2026-09-20. The exact evidence for each kind of blocked step remains to specify. | 196/193 |
| D17 | If automatic checks cannot distinguish quiet healthy work from a stall, keep the work running and monitor; ask the operator when the agreed wait limit for that kind of work is reached. Inconclusive checks alone do not trigger an immediate interruption. Accepted 2026-09-20; numeric limits and clock semantics remain to refine. | 193/196/162 |
| D18 | Allow two failed recoveries for each distinct cause, including different causes encountered before the same blocked step is passed. The operator selected “Allow 2” in reply to the choice between a shared limit and two per cause. Keep prior cause counts until D16's reset boundary; recognizing another cause does not erase them. Accepted2026-09-20. | 196/193 |
| D19 | Automatically restart a confirmed looping agent within its cause's two-failure limit when its useful work can be preserved and it can be stopped without affecting other work. The operator answered “Yes” to Q04a on2026-09-20. This does not authorize shared-service restart or broader host administration. | 196/193/162 |
| D20 | A recovery which cannot start because a required tool/connection is temporarily unavailable does not consume a failed-recovery allowance. Retry startup only within a bounded wait, separate from executed-remedy failure accounting. The operator answered “No, bounded wait” to Q04b on2026-09-20. | 196/195 |
| D21 | Retry confirmed temporary failures to start an authorized recovery quietly for up to five minutes, then ask the operator. These failed starts do not consume either failed-recovery allowance. This window is distinct from running-work uncertainty and pending-review waiting. Accepted by multiple-choice answer on 2026-09-20. | 196/195 |
| D22 | Automatic isolated recovery covers both the operator agent and factory work agents, for confirmed loops, crashes and wedges. Preserve useful work and prove the old execution stopped before replacement. Existing authority, frozen factory routes and two failed recoveries per cause still apply. Accepted “Both kinds” on 2026-09-20. | 196/193/192/162 |
| D23 | For running work which remains inconclusive after automatic checks, respect its known operation deadline; if none is known, ask after ten minutes of uncertainty. The alert itself does not stop the work. This does not delay recovery of a confirmed loop or restart an existing operation deadline. Accepted by multiple-choice answer on 2026-09-20. | 193/196/162 |
| D24 | The ten-minute uncertainty fallback must be configurable in one common place. Use the active manifest (`ergane.yaml`) and one resolved policy value shared by the supervisor and clients; do not hard-code separate client defaults. A known operation deadline retains precedence. Requested explicitly on 2026-09-20. | 193/162/195 |
| D25 | When the reviewer is temporarily unavailable, retry quietly for fifteen minutes before asking the operator. Preserve the candidate as pending review; an outage is neither approval nor grounds for a rebuild. D26 settles behavior after this alert. Accepted by multiple-choice answer on 2026-09-20. | 194/196 |
| D26 | At the fifteen-minute review attention boundary, pause further review retries until the operator replies and preserve the candidate and evidence. Do not keep retrying in the background while awaiting that reply. Accepted by multiple-choice answer on 2026-09-20. | 194/196/162 |
| D27 | On resuming review, reuse previously passed tests only while the exact candidate and relevant verification inputs are unchanged and no declared validity limit expired. Changed inputs or expired validity require fresh evidence. Required merge-queue checks still run normally. Accepted by multiple-choice answer on 2026-09-20. | 194/199 |
| D28 | Explicitly stopping an approved batch stops new work and safely stops its running agents while preserving their work. It does not authorize running stories to continue through review and landing. Persist revocation and report incomplete stopping honestly; completed effects are reconciled, not erased. Accepted by multiple-choice answer on 2026-09-20. | 162/196/194 |
| D29 | An optional batch deadline stops admission of new stories, while already-running stories may finish through normal verification and landing. Expiry is a drain boundary, unlike D28's explicit stop. The admitted set and continuing authority survive restart; downstream stories do not become admitted merely because dependencies finish. Accepted by multiple-choice answer on 2026-09-20. | 162/196/194 |
| D30 | Each approved batch targets one project on one factory host. The operator can supervise multiple separate batches together; 0.7 does not require a distributed batch spanning projects or hosts. Accepted by multiple-choice answer on 2026-09-20. | 162/192/196 |
| D31 | While a batch is running, the operator may add or remove specs that have not started. Started specs remain members; changing membership is an explicit recorded amendment, not automatic admission of newly ready specs. Accepted by multiple-choice answer on 2026-09-20. | 162/196 |
| D32 | Allow one extra coding attempt for a story only when Ergane supplies new, relevant guidance addressing its latest failure. Generic repetition or context already tried does not qualify. The operator first conditioned the extra attempt on answers/context, then explicitly chose new guidance addressing the latest failure. Preserve one consumed grant across restart; additional context cannot mint repeated extra attempts. This is separate from per-cause recovery failures and cannot bypass an existing operator hold or frozen route. | 196/162/198 |
| D33 | The ordinary core LAN page supports starting, stopping and amending batches using the same guarded rules as CLI, in addition to status/history and decision replies. Spec162 owns the packaged batch page/server and common action boundary; 196 supplies its new hold/reply integration. This is core scope; spec200 remains richer optional control-room work. Accepted by multiple-choice answer on 2026-09-20. | 162/196; 200 stretch |
| D34 | Keep retrievable visible operator agent conversation history until the operator explicitly deletes it. Do not silently age it out after a retention window. This concerns visible conversation history; credentials/hidden reasoning and required factory evidence retain their separate exclusion/retention rules. Accepted by multiple-choice answer on 2026-09-20. | 192 |
| D35 | A Hindsight outage must fail loudly and recommend whether proceeding is feasible/advisable based on the current work. Do not silently fall back or offer a context-free health message. D36 settles post-alert continuation. | 192/195 |
| D36 | After reporting a Hindsight outage and giving the task-specific recommendation, pause all operator agent work until the operator replies. This includes apparently independent operator agent work; service recovery, client reconnect or provider switch cannot silently resume it. Existing separately approved factory work and deterministic host monitoring retain their own authority. Accepted by multiple-choice answer on 2026-09-20. | 192/197; 162 continuity |
| D37 | After automatic operator agent failover, stay on the working fallback until a new session or an explicit operator switch. Recovery of the preferred provider does not cause an automatic mid-session switch back. Frozen builder/judge routes and existing holds are unchanged. Accepted by multiple-choice answer on 2026-09-20. | 197/192 |
| D38 | If all configured operator subscriptions are unavailable, alert once and automatically resume authorized operator-agent work when a qualified provider becomes usable. Deterministic monitoring continues where available. Reconcile in-doubt execution and recheck current authority first; recovery does not clear memory/review/recovery holds or explicit stop. Accepted by multiple-choice answer on 2026-09-20. | 197/192/162 |
| D39 | Before 0.7 is release-qualified, the known failure scenarios must pass and a preselected 6–10-story pilot must have no repeated avoidable operator interruptions covered by this release. Unexpected scenarios may still ask for help; quality and work-preservation failures remain blocking. Freeze/classify the cohort and covered cases before the pilot, including failed/held outcomes; this is not a blanket percentage or universal zero-interruption claim. Accepted by multiple-choice answer on 2026-09-20. | 199/all core |
| D40 | Resume the remaining work of a stopped or deadline-expired batch under the same batch identity with fresh explicit approval. Preserve prior mandate/outcome history, useful work and consumed recovery/coding grants; a new authority generation is not a counter reset or an answer to a separate unresolved decision. Accepted by multiple-choice answer on 2026-09-20. | 162/196/194 |
| D41 | Core lifecycle integrations support registered local commands that run on events, as well as outbound webhooks. Commands require declared execution, containment and outcome contracts; listener failure must not fail/wedge an attempt or manufacture orchestration authority. Accepted by multiple-choice answer on 2026-09-20. Existing D07 authority restrictions remain in force. | 124 |
| D42 | Supersedes D41: 0.7 lifecycle integrations use isolated outbound webhook delivery only. Registered local event commands are deferred to possible later work. The operator explicitly withdrew the extra local-command scope on 2026-09-20. Factory-owned bounded event capture is internal implementation, not a local-command extension surface. | 124 |
| D43 | Authorized interactive-agent research/refinement continues on the selected factory host after the terminal closes; reconnect returns to that existing work. This extends the already accepted independent batch-supervisor lifetime to the authorized agent task itself. Accepted by multiple-choice answer on 2026-09-20. No task scope or authority expands on disconnect. | 192/197 |
| D44 | The system must not call this role a copilot/co-pilot. The operator explicitly rejected that product terminology on 2026-09-20; D45 below records the accepted replacement. Historical source quotations remain attributed history. | 192/all user-facing surfaces |
| D45 | The canonical role name is **Operator agent**. **Operator** means the human; **Host supervisor** remains the durable owner of approved continuation. Apply the term in user-facing system text, planned APIs and current release documentation while preserving attributed source history. Accepted by multiple-choice answer on 2026-09-20. | CONTEXT/192/all core |

| D46 | The Operator agent automatically answers a factory agent’s factual question when current spec/repository evidence clearly supplies the answer, retaining that evidence and agent provenance. Conflicting requirements, new product choices and requests for more authority still reach the human operator. Accepted by multiple-choice answer on 2026-09-20. | 196/192/193 |

## Operational questions remaining

All identified product questions are resolved through D46. The branches remain for traceability;
new material intent questions use the same multiple-choice form, one at a time.

Ask one at a time once dependencies are understood. Recommendations are not
accepted answers. Do not reopen settled decisions merely because an older brief has broader
TBD wording.

| ID | Decision to settle | Current position / next evidence | Owner |
| --- | --- | --- | --- |
| Q01 — resolved | What permits the recovery count to reset? | D16: only getting past the blocked step. Exact per-operation completion evidence belongs in refinement. | 196/193 |
| Q02 — resolved | Do distinct causes within one still-blocked step share the two-failure limit? | D18: two failed recoveries per distinct cause. D16 still governs reset. Define cause matching and failure classification from concrete evidence. | 196 |
| Q03 — resolved | When should unresolved stall uncertainty interrupt the operator? | D17: at the agreed wait limit for the kind of work, while monitoring the running work until then. Specify limits and clock semantics; no silence-only termination. | 193/196 |
| Q03a — resolved | What is the default alert rule for quiet running work? | D23: respect a known operation deadline; otherwise ten minutes of unresolved uncertainty. No stop caused by this alert. Finalize evidence transitions and post-alert behavior in the owning contract. | 193/196 |
| Q04 — resolved direction | Which exact remedies and formal escalation choices are delegated? | D19/D22 isolated recovery; D32 one extra coding attempt only with new relevant guidance addressing the latest failure. Reserved D07 actions remain human. Finalize deterministic action/evidence checks, failure classes and the actual guarded grant caller without reopening the accepted scope. | 196/162 |
| Q04a — resolved | May Ergane automatically restart one confirmed looping agent after preserving its work and proving it can stop that agent without affecting other work? | D19: yes, automatically within the per-cause two-failure limit. | 196/193 |
| Q04b — resolved | Does a recovery which cannot start because its tool/connection is temporarily unavailable consume a failed-recovery allowance? | D20: no; startup retries have a separate bounded wait. | 196/195 |
| Q04c — resolved | How long should a temporary tool/connection failure be retried quietly before asking the operator? | D21: five minutes, without consuming failed-recovery allowances. Separate from running-work uncertainty and pending review. | 196/195 |
| Q04d — resolved | Which agent roles and confirmed failure classes does automatic restart cover? | D22: operator agent and factory work agents; confirmed loops, crashes and wedges, with preservation, confirmed stop and existing authority limits. Qualify each actual owning interface. | 196/193/192 |
| Q05 — resolved | What are review waiting, post-alert and evidence freshness rules? | D25/D26: fifteen minutes, then pause retries pending reply with candidate preserved. D27: reuse unchanged, still-valid gate evidence; changed inputs or expired validity require fresh evidence. Refine exact identity/cleanup/race mechanics in the trio. | 194 |
| Q06 — resolved | How do batch scope, edits, stop and deadline work? | D28: explicit safe stop; D29: deadline drains admitted stories; D30: one project/host; D31: explicitly add/remove only unstarted specs. Finalize durable admission/amendment races and exact continuation authority in the trio. | 162/196 |
| Q07 — resolved product direction | What are context retention and outage behavior? | D34: visible history until deletion. D35/D36: loud memory failure, task-specific recommendation, then pause all operator agent work until reply. Corrections/provenance and supported roles remain as accepted; actual client/memory API coverage belongs in source-backed refinement. | 192/195/198 |
| Q10 — resolved | When should the operator agent return to its preferred provider after automatic failover? | D37: stay on the working fallback until a new session or explicit switch. | 197/192 |
| Q11 — resolved | How should operator-agent work resume after all subscriptions are unavailable? | D38: alert once, then automatically resume currently authorized work when a qualified provider returns. Other holds remain in force. | 197/192/162 |
| Q08 — resolved direction | What proves sufficient reduction in avoidable interventions for release? | D39: known scenarios pass and the preselected 6–10-story pilot has no repeated covered avoidable interventions. Accepted intentional holds and unexpected decisions remain legitimate. Qualification corpus/classification and exact evidence belong in 199's trio. | 199 |
| Q12 — resolved | How should stopped or deadline-expired work be resumed? | D40: same batch, remaining work, fresh explicit approval; preserve prior history and consumed grants. Finalize actual continuation, evidence and hold rebinding in the trio. | 162/196 |
| Q13 — resolved | Should lifecycle integrations only receive outbound events, or also execute registered local commands? | D42 supersedes D41: isolated outbound webhooks only in 0.7; local command listeners are deferred. Define bounded delivery, failure receipts and existing authority restrictions in 124's trio. | 124 |
| Q14 — resolved | Should an authorized interactive-agent research/refinement task continue on its factory host after the terminal closes, or pause until reconnect? | D43: keep authorized work running and reconnect to it later, without extending its scope or duplicating the native session. | 192/197 |
| Q15 — resolved | What should the interactive agent role be called instead of copilot? | D45: Operator agent. Operator remains the human; host supervisor remains the durable continuation owner. | 192/CONTEXT/all user-facing surfaces |
| Q16 — resolved | May the Operator agent answer a factory agent's factual question automatically when the current spec/repository clearly supplies the answer? | D46: answer automatically with current clear evidence. Conflicts, product choices and increased authority remain human decisions; preserve distinct agent provenance. | 196/192 |
| Q09 — resolved | Which batch-changing actions belong on the core LAN page? | D33: start/stop/amend batches through the same guarded actions as CLI, plus status/history and decision replies. Spec162 owns core packaging/surface; 196 integrates new holds. No custom browser terminal or spec200 expansion is implied. | 162/196 |
| Q09a — resolved | Does the requested desktop/mobile questions list concern Codex now, Ergane 0.7, or both? | The operator selected Codex only. This is current-app usability feedback, not an additional 0.7 requirement. The short [pending questions list](pending-questions.md) is a planning aid; Q09's existing release-surface scope is unchanged. | Current Codex guidance; no new release owner |

## Policy and source work for refinement

The concrete proposed wording, legacy/new-policy split and negative evidence
are in [policy-reconciliation.md](policy-reconciliation.md). It is a draft
implementation proposal; the active constitution and immutable log are unchanged.

- Constitution IV: bounded interpretation/proposals at activity boundaries;
  deterministic policy authorizes orchestration. Diagnosis is not authority.
- Constitution VI and existing escalation behavior default expiry to kill after
  salvage. The new hold needs an explicit proposed policy change, versioned
  behavior and replay qualification. Existing histories retain their policy.
- Reconcile 162's client scheduling, escalation and unattended-memory prohibitions
  across its whole trio. Preserve landed story numbers. Reconcile 157's context
  restrictions and current 159/180/191 role/credential contracts.
- Reconcile prompt/test-profile and configured evidence contracts in 198. Changes
  to binding standards need an explicit reviewed proposal and new immutable
  decision entry; this register does not silently change those standards.
- Check official-client interfaces, event coverage, runtime/store identity,
  compatibility, retry ownership and capability freshness against source. These
  are research tasks, not implementation choices to offload onto the operator.

## Exit from refinement

The complete spec/plan/tasks set must state resolved behavior, checked reuse
symbols, independently useful stories, exact merge dependencies, negative
controls, named traps, compatibility and rollback. Size implementation plus
evidence against the real bound and run the repository validator. Report
remaining policy/readiness decisions explicitly. No placeholder trio, dispatch,
attestation or live action is implied by this register.

## D47 — split implementation packages for real concurrency

Accepted by the operator: **Split specs where it improves parallelism.** Preserve
all agreed behavior. The resulting allocation uses27 specs across the same10
feature areas and58 stories. New spec numbers201–217 isolate foundation and
integration slices;200 stays deferred. Whole-spec dependencies and actual
shared-writer ownership remain authoritative. See concurrency-review.md and
story-allocation.md for the reviewed contract and full lineage. This changes
the implementation plan, not production behavior or execution authority.
