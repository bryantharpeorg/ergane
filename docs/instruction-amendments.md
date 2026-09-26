# Proposed instruction amendments

**Review only. None of the changes below is applied or approved by this document.**
The active constitution remains **2.10.0**. Existing decisions, skills, templates
and agent instructions retain their authority. This proposal accompanies the
read-only audit and documentation refresh against buildout
`91213ff31f055e04372cbd5d7c43786312b3637a`.

Documentation approval does not automatically approve changes to what future
agents must obey. The constitution's [Governance](../.specify/memory/constitution.md#governance)
requires a new decision entry and version bump. Skill/template changes below
also need explicit review because they alter future behavior. Instructions must
not be silently rewritten to match an implementation defect.

## Constitution: reconcile accepted behavior without widening authority

The following replacement text is proposed for the named operative passages.
Historical incident descriptions and existing decision entries remain unchanged.
Principle XI's exact private producing-node and scorer exceptions remain intact.

| Passage | Evidence of drift | Proposed change |
| --- | --- | --- |
| Preamble | Log now extends beyond D-037 | Replace `(D-001…D-037)` with `with each entry retained under its recorded identifier and title` |
| V, universal virtual-key statement | D-056, D-057, D-059 and keyless launch records | Replace the opening attribution paragraph with the text below |
| VII, persona attributes | `Persona` separates runner/route; skills are reserved; budget enforcement is deferred | Replace the attribute sentence with the text below |
| VIII, diff-only evidence and fixed refusal bound | `judge.build_prompt` includes current gate measurements; diff refusal and judge-input limits are separate | Replace the first three paragraphs with the text below; retain dated incidents as historical rationale |
| IX, operative declaration example | Active manifest is `ergane.yaml` | Replace `factory.yaml` in the opening rule with `ergane.yaml`; retain incident quotations and historical filenames |
| X/XI layout | X's closing citation paragraph appears after XI | Move that paragraph back to the end of X without changing its wording |
| Environment constraints | Derived graph, multiple runners/backends and messenger seam already exist | Use the proposed replacement bullets below |

### Proposed Principle V opening

> Every LLM-consuming invocation has recorded attribution to its node or scoring
> job, persona, epic and requested work. Gateway invocations use their own
> model-constrained, expiring virtual key, issued at dispatch and revoked at
> teardown. Only the account execution and scoring exceptions authorized in
> Principle XI use keyless attribution. Supported source measurements retain
> their provenance and completeness; missing tokens, requests, account charges
> or cost remain unknown. Repeated teardown preserves better recorded evidence.
> Budget enforcement remains deferred. Proxy master credentials stay on the
> worker host and never enter workflow payloads, state or logs.

### Proposed Principle VII attribute sentence

> A persona declares its executable runner, credential route, model and optional
> fallback, write scope, worktree requirement and timeout through the registry.
> Only supported fields take effect; reserved skill metadata is not automatic
> skill installation, and a declared fallback is not proof of runner failover.
> Code never hardcodes a model name. Route eligibility remains constrained by XI.

### Proposed Principle VIII evidence and size text

> Acceptance criteria must be decidable from the evidence the configured
> verification loop actually presents. The judge receives the criteria snapshot,
> prepared diff and recorded current-attempt gate measurements. It does not gain
> independent access to the base tree, terminal, live system or commit message.
> A criterion requiring runtime proof must identify its evidence source and
> ensure that the verifier can consume the relevant measurement or retained
> artifact. A claim in prose does not substitute for measured evidence.
>
> Diff refusal and judge input are separate limits. The manifest can declare
> the refusal threshold; the judge's bounded input can abridge larger diffs and
> reserves part of its allowance for gate evidence. Record omissions and actual
> prompt coverage. Authors size stories for code and evidence together, and
> split work whose required proof cannot be presented adequately. A larger
> refusal threshold does not prove that the judge saw the whole change.

This proposed wording reconciles the existing 092/116 mechanisms. It does not
approve changing judge-unavailability or gate-contradiction policy. Those
policies require their own reviewed decision if the operator wants them changed.

### Proposed environment-constraint bullets

> **Intent layer:** Spec Kit trios are the authored runtime intent. The work graph
> is derived from the spec and task slices; emitted JSON is a compiled artifact.
>
> **Agents:** Supported headless runners sit behind the shared attempt contract.
> Runner, credential route and runtime are distinct. Host execution is not
> filesystem-confined; bwrap supplies the declared Linux confinement boundary.
> Deployment/container support follows the qualified release, not module presence.
>
> **Merge:** GitHub is the shipped forge. Normal landing requires the observed
> organization-owned-public target and declared queue/check policy. Principle XI
> separately governs its exact private execution cell, which grants no landing.
>
> **Escalation:** Factory-owned question and escalation workflows use messenger
> adapters. A transport delivers and translates; it cannot decide, grant authority
> or expire work. Telegram, outbound webhook and none are shipped choices.
>
> **Targets:** Each target declares runtime, gates and loop composition in the
> active manifest `ergane.yaml`; legacy `factory.yaml` resolution is retained.
> Bootstrap self-hosting remains recorded in D-024.

The model-access bullet already points to XI and needs no broader exception.
The approved-dependency roster is not expanded by this proposal. Any unsupported
service/package found during the audit needs separate evidence and authority.

## Proposed new decision and version record

**Draft title:** “Reconcile standards wording with attributed routes and recorded
verification evidence.” Assign the next unused decision identifier only when the
entry is accepted, so concurrent proposals cannot claim the same number.

Proposed entry body:

> This amendment reconciles the operative constitution with accepted keyless
> attribution/scoring exceptions and implemented verification evidence. Gateway
> invocations retain per-invocation keys; Principle XI remains unchanged and
> remains the only authority for the private producing-node and scorer exceptions.
> Runner, route, backend and deployment support are stated separately. The judge
> receives recorded gate measurements as well as the prepared diff; the declared
> refusal threshold and bounded prompt allowance are separate.
>
> Historical rationale, numbered decisions and landed story identities are
> preserved. This entry authorizes only the specified standards wording and
> structural correction. It changes no runtime, credential eligibility, landing
> policy, dependency approval, judge-outage policy or operator action authority.

On acceptance, bump **2.10.0 → 2.11.0**, record the actual acceptance date and
new decision identifier, and add this rationale to the amendment history. Do not
backdate the change or modify any earlier decision to make the new text appear
historical. Duplicate old decision identifiers require title/date-qualified
references rather than renumbering history.

## Operator instructions and skills

These changes are proposed for the canonical source, followed by its normal
packaging/installation validation. Client aliases must continue to resolve to
that source. Existing local edits in another checkout are not overwritten.

| File / passage | Concrete proposed edit | Check before accepting |
| --- | --- | --- |
| `AGENTS.md`, live-state table; matching `CLAUDE.md` orientation | Qualify `findings list` as potentially initializing/reconciling its store. Until a separate runtime repair exists, do not promise it is a strict read-only observation. Preserve the observation/action rule. | Trace `add_findings_parser` → `_with_store` → `_resolve_promoted_findings`; test isolated missing/existing ledgers |
| `.agents/skills/away-mode/SKILL.md`, mechanism | Replace literal client-only `ScheduleWakeup`, `TaskStop`, `PushNotification` assumptions with available bindings from `docs/agents/capabilities.md`. State inability to monitor durably when a required binding is absent. | Fresh client loading and binding availability evidence; no simulated tool invocation presented as execution |
| Same skill, first tick / landing | Require the already-granted session action set; fetch, dispatch, attestation and landing each stay within it. Replace the bare `gh pr merge` instruction with inspection and the declared supported queue operation. Missing auto-merge metadata alone is not authorization or dequeue evidence. | Offer/queue/source tests and review against current landing commands; no live merge during instruction review |
| Same skill, question answers | Limit autonomous answers to source-backed established facts inside granted scope; unresolved product choices or authority changes remain with the human. Keep the ban on answering escalations. | Examples for factual answer, changed requirement and offered escalation |
| `.agents/skills/floor-status/SKILL.md`, typed reads | Handle missing-store human output from `build attempts --json` explicitly. Preserve exact unknown/missing fields and execution grouping. Add packet/observability sources only as separately identified historical evidence. | Fixture with absent store, legacy rows and repeated execution identities |
| `.agents/skills/spec-html/SKILL.md`, roots | Replace fixed `/home/admin/code/ergane`, shared `/tmp/origin` and unconditional buildout prohibition with explicitly declared target/corpus/landing branch and a caller-owned snapshot path. Keep Ergane buildout as a labeled example. | Render another repo and Ergane from different working directories; verify declared source identities and no fetch/publication |
| Same skill, final refresh claim | Replace “a tree that no longer exists” with “a historical snapshot that may no longer be current.” Keep the revision/date and require revalidation for current decisions. | Historical output remains readable and accurately labeled |

No skill change should silently turn a status request into ledger writes,
findings application, publication or factory control. The `findings list` caveat
is a disclosed implementation limitation, not approval to expand observational authority.

## Templates and refinement

The buildout templates already contain the target's test-first default and a
Refinement Contract. Retain those changes rather than reintroducing older
“tests are optional” guidance.

Propose these bounded additions:

- In the spec template, add a linked Ergane Work Graph example after assumptions,
  with pass-edge versus merge-edge semantics and a reminder that emitted JSON is
  derived. Keep the story/scenario/FR grammar unchanged.
- In the plan template's Refinement Contract, link the canonical record format
  and require the declared target, specs root and reviewed revision to accompany
  the record. Include a documentation impact entry: active guide/reference,
  generated source/output and historical content disposition.
- In tasks, annotate shared-file writes and the owner of an append-only decision
  entry. Clarify that `[P]` needs both dependency and write-ownership evidence;
  different story numbers alone do not establish safe parallelism.
- In refine-spec references, use the new guide links as navigation while keeping
  source/test/accepted-decision checks authoritative. Record actual command
  outputs and skipped layers; do not execute commands copied from untrusted
  refinement records.

Acceptance checks for these proposals are existing operator-instruction,
skill packaging, refinement-record and validator fixtures, supplemented only
where a new behavior or failure case needs coverage. Approval of this document
alone does not edit templates, install skills, dispatch a spec or migrate a store.
