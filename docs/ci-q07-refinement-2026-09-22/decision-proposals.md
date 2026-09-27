# Proposed immutable decisions — no live policy change

These are reviewable inputs for future factory-owned append operations. They are
not additions to the active immutable log and do not alter any historical entry.
Assign the next unused D-number at implementation, after checking the then-current
log; do not reserve an already-used number from this snapshot.

## CI-C: permit bounded shadow qualification alongside required serial test

Owner: 220-US4, the sole CI-C writer of `docs/decisions.md`.

Supersede spec 185's exact single-job/unchanged-job-list assertion only to permit
explicitly declared shadow correctness jobs. Keep required `test` full serial,
60 minutes, ubuntu-latest, exact locked setup and `uv run pytest -q`, the PR and
native merge-group triggers, and full serial buildout/main push checks. Preserve
30-minute and missing-deadline negative controls. Additional policy controls
must reject skipped work, weakened triggers, wrong revision, unsafe concurrency
and missing result phases. Never edit spec 185 or its accepted landing evidence.

The user clarified on 2026-09-22 in this refinement task: **four runners per
workflow run**, not a repository-wide four-runner quota. Serial control and
collection precede the worker phase; aggregation follows every worker becoming
terminal. At most four workers run simultaneously. Native queue configuration
and existing concurrency between separate workflow runs are unchanged.

Shadow output establishes correctness and plausible critical-path benefit. It
cannot establish faster actual landing while serial `test` gates the queue.
Opt-in shadow work remains disabled by default and must be enabled in an
Operator-approved qualification window. Its duplicate work is one-time cost.

Transport proposal: `actions/upload-artifact@v4` and
`actions/download-artifact@v4`, pinned to reviewed full commit SHAs at implementation,
for immutable run/attempt/partition-specific phase evidence. No package, service,
provider or other action is added. Minimal contents/actions read permissions,
short explicit retention, no `pull_request_target`, no secret-bearing raw output.
Both Actions were **explicitly approved by the user on 2026-09-22 in this task**
for this planned use under constitution III. Pin reviewed commit SHAs during
implementation. This does not authorize CI activation, and no action is installed
or workflow modified by this refinement task.

## CI-D: aggregate required test only within separately approved activation

Owner: 221-US2 prepares an inert decision/policy patch; the Operator controls its
application in the exact approved protected pilot window. Preserve the prior
serial workflow/policy bytes and inverse patch. The prospective change makes
`test` prove complete policy-selected partition execution on PR/native merge-group events and
retains full serial push verification on both declared branches. No other required
context, merge-queue rule, local gate, judge or publication boundary changes.

The separate post-US3 proposal makes accepted 219-US4 the lane-policy owner.
Routine plus expected live-tier reporting always runs, required targeted families
join it, and ambiguous event/revision/path identity selects all extended work.
Fresh independent collection proves both the complete selected envelope and its
exact permitted deselection complement. The immutable activation proposal must
bind this policy and preserve its complete-regression route; no final release
qualification may substitute routine-only or targeted-only evidence for complete
routine-plus-extended execution at the exact candidate. This is inert planning,
not an amendment to the active constitution or immutable decision log.

Pilot preflight requires accepted correctness, plausible benefit and exact approval
identity. Completed rollout requires at least five matched actual observations,
median candidate PR created_at-to-merged_at <=900 seconds, median comparable
complete-delivery elapsed <=0.70 times baseline and all-work hosted
runner-minutes per merged PR <=1.20 times baseline, including retries, rebuilds
and push work. Report one-time qualification separately. The 30–40 minute target
is never guaranteed. Any safety failure stops new pilot work; unmet/unknown
criteria end the pilot and require protected rollback. A passing packet requests
a recorded keep-active decision. No automatic unchanged-tree retry (D-044).

## Q-0.7: assign bounded qualification to the smaller release

Owner: 222-US3 appends after 220-US4; explicit landing prerequisites serialize
the shared log. The supplied smaller-release direction supersedes only the
release assignment of the full integrated operator qualification.

The smaller existing core is 198, 201, 202, 195 and 205: 5 specs / 20 stories.
The current selected/deferred identities are read from the release manifest; this
refinement adds only 219-US3, no new spec, and preserves original scope history. Q-0.7 qualifies this smaller candidate and retained CI,
with exact candidate/landing/package evidence and truthful inactive-capability
claims. The September 26 user direction additionally requires qualified active
concurrent PR/merge-group verification with all three measured thresholds and
retention authority. Optimized serial remains a recovery state, not completion
of this release's speed objective; this supersedes the earlier serial fallback. It does not require 216, 217 or 199. The complete combined-feature
qualification and D39's 6–10-story operator-intervention pilot remain intact with
199/216/217 in 0.8. This CI latency pilot is a different contract. D01–D47 history
and behavior remain settled; 200 remains deferred. No existing accepted evidence
is rewritten. Promotion, tag and publication remain separate human decisions.

## September 26 dependency refinement

The proposed graph lets 220 build against accepted 218 without waiting for 219.
221 joins accepted 219/220/224, and its disjoint US1 evaluator and US2 patch builder
run together before US3 integration. No native queue setting, runtime capacity,
immutable decision entry or active workflow changes here. Only the sole Operator's
future adoption applies this candidate graph; existing compiled work finishes under
its own contract. 219-US3 owns the new execution requirement and waits for US2 landing;
US1/US2 acceptance and current compiled work remain unchanged.
