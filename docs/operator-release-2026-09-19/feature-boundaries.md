# Accepted feature outcomes and boundaries

These cross-package contracts describe the complete feature. Each spec implements
only its assigned stories. They preserve the original outcome and exclusions;
current dependency and activation order is in concurrency-review.md and the
actual frontmatter. A foundation landing does not claim the whole feature works.

## Feature 124

A bounded live event stream lets supervision react to actual transitions and
qualified agent evidence without rereading transcripts or calling a model on
unchanged work. Isolated outbound webhooks let declared integrations receive
those events. D42 supersedes the briefly accepted D41: **registered local event
commands are outside 0.7** and may be added later.

An event is observation, never permission, a review verdict or proof of useful
progress by itself. Source capture can be incomplete; accepted journal entries
are durable within declared retention; HTTP redelivery is possible. Every layer
reports its own gap, lag or uncertainty. Stable event identity and consumer
deduplication are required; physical exactly-once delivery is not promised.

No inbound event-execution server, local command plugin, in-process arbitrary
callback, raw transcript transport, listener-generated verdict, required remote
service or new model call. Internal fixed collector code is not an extension
registry. New parser/worker support must deploy before manifest activation.
Absent policy and old histories remain supported. Removing a listener stops
future delivery, preserves prior receipts and does not stop a batch.

Source/graph validation is planning evidence. Actual supported-client capture,
isolation and recovery behavior requires the implementation and later199
qualification; an unqualified version remains unavailable rather than inferred.

## Feature 162

The old draft required a deadline, used client wakeups as its owner and treated
deadline expiry as stop. D03–D05 and D28–D31 replace those requirements: one
host supervisor survives client closure and host restart; the operator approves
a named batch on one project/host; a deadline is optional. Explicit stop safely
stops running work and preserves it. A deadline admits no new stories while
already-admitted stories may finish verification and landing. The operator may
explicitly add/remove only unstarted specs.

D40 resumes the remaining work of a stopped/expired batch under the same batch
identity with fresh explicit authority, preserving prior work and consumed grants.

Unchanged waiting must not repeatedly spend model turns or ask the operator.
Temporal remains the factory scheduler. The host owner observes, retains
authority/history and reconciles typed actions; it does not independently select
stories or turn observations into permission.

A batch is not a blanket escalation-answer grant. Promotion, publication,
deployment, credential changes, shared-service restart and arbitrary execution
remain outside its scope. Normal gate/judge/merge checks and actual capacity
remain authoritative. Memory retention belongs to 192's scoped contract and
cannot widen a mandate. No new native macOS factory port is included.

Legacy non-batch workflows keep their original semantics. Version all new
commands/payloads, preserve exact replay and upgrade compatible workers before
enabling batch admission. Do not silently adopt an existing unconstrained
roadmap. Rollback closes new admission while retaining current authority,
reconciliation, pending holds and evidence on compatible workers.

D33 settles the core LAN page: US9 owns packaged status/history, batch controls
and replies using the same authority as CLI. 196 integrates its new hold policies
later through the registered decision boundary. Spec200 remains optional richer
control-room work; core 0.7 needs no custom browser terminal or visual redesign.

## Feature 192

The **Operator agent** helps the human **Operator** research, refine, review and
supervise factory work. The **Host supervisor** independently owns approved
continuation; neither name means a builder or judge.

Launch official Codex CLI or Claude Code on the selected factory host with a
compact current working brief and retrievable visible history. Authorized
operator-agent work survives terminal closure; reconnect attaches to existing
work (D43). Native terminal UI remains the user interface. A host-owned terminal
transport is not a new chat UI or browser terminal.

Retain captured visible history until explicit deletion (D34). Hindsight is the
initial memory backend for scoped preferences, explicit decisions, verified
facts and labelled tentative lessons. A Hindsight failure must be loud, include
a task-specific feasibility recommendation and pause all operator-agent work
until a bound reply (D35/D36). A recovered service/provider cannot clear it.
Separately approved factory batches keep their authority.

No custom chat/browser terminal, new memory-service installation, retrospective
scraping of every conversation, credential store, production coding outside
factory nodes or promotion/publication authority. Native terminal attachment is
a bounded byte transport to the official client on its existing host.

## Feature 193

Recognize the demonstrated no-op and completed-log loops, confirmed crashes and
qualified wedges without treating quiet reasoning, a long test or missing
telemetry as a failure. Consume an owned terminal result once. Keep useful
progress distinct from process liveness and mere activity.

The detector produces an attributable assessment.196 alone authorizes recovery.
D23/D24 require attention at the actual operation's known deadline, otherwise
after600 seconds of unresolved uncertainty by default; the fallback lives in
the common manifest. That alert keeps running work monitored, not terminated.
Recovery limits reset only after the blocked step was passed (D16), not because
the detector saw fresh output.

Current trio compilation and source/size review establish planning readiness.
Actual supported-client, detection latency and recovery outcome proof belongs to
implementation and199 qualification. Q14 affects192's attachment lifetime, not
the invariant that193 may only address an owned, qualified execution.

## Feature 194

A reviewer outage currently either becomes a historical gateway PASS or, on the
strict subscription path, a FAIL that can spend another implementation attempt.
Neither represents code waiting for independent review. Preserve the actual
candidate and test evidence, wait under one bounded retry owner, and require a
matching actual independent PASS where review is required.

Accepted D25–D27: quietly retry temporary review unavailability for fifteen
minutes, then ask and pause further retries until the operator replies. Reuse
passed tests only when the exact candidate and relevant verification inputs are
unchanged and declared validity has not expired. Merge-queue checks remain
required. The reviewer route remains frozen; operator agent subscription failover is not
judge failover. See [decisions](../../docs/operator-release-2026-09-19/decisions.md),
[checked source](../../specs/194-independent-review-stays-pending-until-it-actually-approves/research.md) and [initial triage](../../specs/194-independent-review-stays-pending-until-it-actually-approves/triage.md).

Do not weaken independent judgment, tool isolation, counterexample handling,
gates, merge-group checks, attribution or work preservation. No new reviewer
provider, builder/judge failover, retrospective PASS conversion, automatic
external-completion grant or automatic weakening of evidence validity.

Keep existing PASS/FAIL rows and legacy composition unchanged. Pending lifecycle
is additive and is checked before composition reaches the builder ladder or
landing. New required-review dispatches explicitly capture the new policy;
omission in a historical payload means legacy, never an inferred modern policy.
Rollback cannot make pending candidates eligible or run new histories on an
incompatible worker.

D28's explicit batch stop reaches the review-specific authority-revocation
boundary: fence new calls, safely stop an owned active scorer, retain the
candidate/evidence and refuse late results or replies as authority for new
landing. D29's optional deadline allows already-admitted stories to continue
verification/landing under their existing review policy and reply requirements;
it cannot admit another story. Use 162's shared
[batch contract](../../specs/194-independent-review-stays-pending-until-it-actually-approves/../162-away-mode-has-one-owner-and-an-explicit-policy/contracts/batch-stop.md).
The underlying explicit cancellation path remains covered.

## Feature 195

Known missing tools, unsupported role combinations and runtime identity mismatches
must be reported before expensive work starts. A check on the CLI host cannot
certify a different worker. Show what was checked, where, and under which policy;
bind the final check to the actual builder or scorer.

Use existing launch identity and credential ownership. Readiness performs no host
repair, chooses no new route, spends no recovery allowance and invents no provider
qualification. See [research](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/research.md), [initial triage](../../specs/195-a-launch-proves-its-runtime-policy-and-capabilities/triage.md) and the
[accepted decisions](../../docs/operator-release-2026-09-19/decisions.md).

129, 138 and 145 are drafts, not reusable landed dependencies. US1 narrowly
factors non-creating projection from current selectors. It does not enroll
129's five stories, change root anchoring, relocate data or require manual path
repair for every launch. Broader root unification remains separate.

193 owns the common configurable uncertainty setting; its integration supplies
the resolved value to this receipt. 196 owns the five-minute recovery-start wait
and recovery counts. 192/197 consume role evidence and qualify actual clients.
194 owns same-candidate pending review and its retry policy. No second retry
owner, automatic builder/judge fallback or new provider is added here.

Receipt enforcement is prospective and versioned after the worker/parser upgrade
barrier. Scorer integration may land dark, but activation of new-policy scoring
requires 194's pending handling; before that the new behavior is not advertised
as enabled. This is an activation dependency, not a circular code prerequisite.

No installation, login, credential copying, paid canary, shared-service restart,
store migration, invented endpoint or broad resolver rewrite. Binding standards
and immutable historical decisions are unchanged.

Each story retains compact real caller reports and negative controls. Validate
the trio, review actual task-derived ownership and compare estimates with the
resolved implementation-plus-evidence bound. Document validation is not runtime
qualification. Whole-release integration, deployment barriers and 199's matched
operator trial remain required. Runtime qualification remains future implementation work.

## Feature 196

Recover a confirmed looping, crashed or wedged factory agent or Operator agent
without a routine human interruption when the exact work, preservation, old
execution fence and current authority permit it. Allow two failed automatic
recoveries per distinct cause at the blocked step. Only proof of passing that
step resets its recovery history; restart, output and partial progress do not.

A confirmed temporary non-start does not spend the allowance. Retry startup
within its own five-minute window, then ask. An uncertain start/effect is never
a confirmed non-start. After exhaustion, preserve and hold affected work for an
explicit reply while unrelated eligible work continues. Missing delivery or
elapsed time cannot kill new-policy held work.

Separately, after the normal coding ladder is exhausted, allow one extra coding
attempt only with new relevant Ergane-provided guidance addressing the latest
failure (D32). This is a distinct typed grant, never a forged human RETRY and
never replenished by new wording, session restart or batch resume.

No shared-service restart, tool install, credential repair, acceptance weakening,
discarding useful work, arbitrary model-generated action or automatic answer to
a live operator escalation is authorized by this document. D46 is prospective
factual-answering scope under the new guarded question policy, not permission
for this planning session to answer current factory questions.

## Feature 197

The Operator agent and bounded supervisor interpretation can continue through
a confirmed subscription outage using another configured qualified subscription.
Builder/judge routes remain frozen. No paid API fallback, credential mutation,
new account or model request merely to probe availability is introduced.

After switching, stay on the working provider until a new session or explicit
switch (D37). If all configured operator subscriptions are unavailable, alert
once and automatically resume currently authorized work when one becomes usable
(D38). Reconcile old effects and preserve every independent hold first, including
D36's memory pause. Terminal closure does not revoke D43's authorized work.

## Feature 198

Paper Pelican's audit reports avoidable questions about old tests contradicting
new behavior, contention on shared decision files, and repeated full-suite work
caused by conflicting instructions. The current builder prompt still says to run
full gates and commit after every task. Fix these sources of interruption while
preserving test-first implementation, independent review and complete verification.

The operator approved focused checks while editing, full handoff and independent
verification, explicit compatibility/ownership review, and source-grounded answers
to factual questions. New product choices and unresolved contradictions still
require the operator. Read the [decision register](../../docs/operator-release-2026-09-19/decisions.md),
[source research](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/research.md), and [original triage](../../specs/198-refinement-reconciles-instructions-tests-and-shared-ownership/triage.md).

No Paper Pelican application repair, new test runner, live model probe, new package
or service dependency, general skill executor, automatic gate selector, binding
standards change, immutable decision rewrite, or change to the workflow scheduler.
Historical Paper Pelican selector and renderer fixes become preserved qualification
cases in 199. Scope-specific capability checks remain with 192/195.

New prompt text affects newly assembled attempts. Already archived prompts and
compiled epics are not rewritten. Old plans retain current validation semantics
apart from an explicit skipped-layer note. Refinement records cannot authorize an
operation; their decision citations are evidence for human/agent review only.

All negative and legacy fixtures pass through the real library/CLI and install
boundaries. The release trial in 199 compares repeated full-check work and factual
versus product questions using the same quality requirements. No numeric savings
or actual client compliance is claimed by these deterministic fixtures alone.

## Feature 199

D39 requires the agreed known-failure scenarios to pass and a preselected
6–10-story pilot with no repeated covered avoidable operator intervention.
Unexpected scenarios and explicitly required decisions remain legitimate.
Quality failures, lost work, duplicate actions, missed material decisions,
incorrect approvals and paid fallback remain blocking.

Freeze the pilot cohort and case/classification catalogue before execution.
Include failed, held and unfinished work. Do not select only successful stories,
relabel a covered failure after the fact or claim a universal zero-interruption
result from this finite trial. A verdict describes the evidence; it grants no
authority to start a pilot, change defaults, publish or promote.

A real pilot and provider/account qualification require their later explicit
execution authorization. This planning task runs none. No new web framework,
billing inference, all-store migration, unbounded transcript scan, forced
fixed-duration soak, dashboard redesign or automatic release gate override.
