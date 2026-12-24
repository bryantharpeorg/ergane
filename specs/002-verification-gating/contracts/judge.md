# Contract: LLM Judge

The judge is one bounded chat completion, not an agent (research R4). It runs only
after all deterministic gates pass (FR-003), on a per-attempt virtual key minted by
component 1 for persona `judge`.

## Transport

```
POST {LITELLM_PROXY_URL}/chat/completions
Authorization: Bearer <judge attempt virtual key>
{
  "model": "<judge persona's registry alias>",
  "temperature": 0,
  "max_tokens": 16000,
  "messages": [ {"role": "system", ...}, {"role": "user", ...} ]
}
```

OpenAI-compatible endpoint — works uniformly across every backend the proxy
fronts. The model alias comes from `personas.yaml`; code never names a model.

## Prompt assembly (pure function, `factory/verify/judge.py`)

**System message** (fixed template): you are a verification judge; score the diff
against each acceptance scenario **individually**; a scenario passes only if the
diff demonstrably satisfies every Given/When/Then step; respond with ONLY the JSON
object described below.

The fixed system message also states that committed tests are sampled evidence and
do not define or narrow behavioral scope; that a green or failing test gate does
not erase a concrete counterexample; that an unqualified public API or CLI
scenario includes reachable defaults and omitted-option invocations unless the
criterion explicitly narrows them; and that a concrete contradiction must fail the
closest dispatched scenario rather than be relegated only to PASS feedback.

A test the gate results list as skipped did not run, so it is not evidence that an
outcome happened. A scenario with other evidence is scored on that evidence; one
resting only on the skipped test does not pass, and the feedback says the operator
must run it where its guard is open. Skips are found by the wording a gate prints, so a
gate that lists none has not shown that every test ran.

Universal safety claims — for example "sanitized", "never", "every" and
"unchanged" — cover every externally controlled field and every reachable branch
visible in the evidence, including a path that bypasses a nested helper. A single
violating field or branch fails the closest dispatched scenario.

A figure given with "about", "roughly", "~" or "toward" is an aim, not a limit. Only
explicit wording such as "at most", "under", "no more than" or "at least" sets a
threshold.

Command output pasted into the diff is described as pasted output, never as a run:
it is text the agent committed, not a measurement this factory made. That changes
the reasoning, not the score.

Text the diff adds that states a dispatched requirement or scenario is not met, or
is deferred, stubbed or only partly done, is a contradiction and not an
advisory note: the closest dispatched scenario fails, and the feedback names the
unmet requirement. A note about work outside the dispatched criteria is not one.

A defect that does not contradict any dispatched criterion or scenario remains
advisory feedback; it must not fail a scenario or invent a new acceptance
criterion.

**User message**, in order:

1. Requirement key(s), title, and full requirement body (verbatim, never truncated).
2. Every acceptance scenario with its steps, verbatim, each tagged with its exact
   `scenario_id` (`US<n>-S<k>`; the response must echo these ids).
3. `prior_feedback` when this is a judge-initiated retry (verbatim, FR-006).
4. This attempt's gate results, when the caller supplies them (116): each gate's
   name, status, exit code and command. A failing gate adds the end of its recorded
   output, cut with an explicit `[... N earlier characters elided ...]` marker. A
   passing gate adds only the lines that report skipped tests, bounded, with the
   tests in files the diff changes first.
5. The diff: unified format, whole, behind its full file list and diffstat.

The diff and the gate results together may not exceed 128 KiB
(`JUDGE_EVIDENCE_LIMIT`). Above that, scoring is refused as
`INCOMPLETE_REVIEW_INPUT` before any request is sent; evidence is never abridged
to fit (225, D-078).

## Response schema (strict)

```json
{
  "verdict": "pass | retry | fail",
  "scenarios": [
    {"scenario": "<exact dispatched scenario_id>", "pass": true, "reasoning": "..."}
  ],
  "feedback": "actionable text; MUST name each failing scenario"
}
```

Parsing rules (`factory/verify/judge.py`, pure):

- Accept the object raw or inside one fenced code block; anything else is
  **malformed**.
- Every dispatched scenario must appear exactly once; extra or missing scenarios →
  **malformed**.
- Cross-check: any `pass: false` forces the overall outcome to `retry` (or `fail`)
  even if `verdict` says `pass` — the stricter interpretation always wins (FR-003;
  holistic passing prohibited).
- Malformed responses consume one judge attempt (spec edge case). After the cap,
  the judge is `JUDGE_UNAVAILABLE` with the parse failure as its reason: the work
  was not scored, and garbage never becomes a pass (SC-002, D-130). A run that
  began before an unscored attempt was held (D-124) records `FAIL` there instead.

## Bounds (SC-003)

- ≤ 1 + 2 judge invocations per verification cycle (`max_judge_retries = 2`),
  within the node's total attempt cap (default 3).
- HTTP failures retry briefly in-activity; persistent unavailability surfaces as
  `JUDGE_UNAVAILABLE` → the attempt is recorded FAIL with
  `judge_unavailable = true` and held for the operator to re-score. It never
  passes on its gates alone (D-124).
- `max_tokens` is sized for a *reasoning* model, not for the verdict: thinking is
  billed to the same output budget and returned in `reasoning_content`, which the
  parser never reads. A reply carrying `finish_reason: "length"` is therefore
  `JUDGE_UNAVAILABLE` — our ceiling, not the judge's answer — and MUST NOT consume
  a judge attempt, whether `content` came back empty or as prose that stops
  mid-sentence. The output allowance must leave room for reasoning on the model
  selected by the persona registry.
- The judge is NEVER invoked from CI or the merge queue (FR-009, D-008) — nothing
  in this contract is reachable from component 3's required checks.

## Attribution (constitution V)

Caller sequence per judge attempt: component 1 `issue_attempt_key(persona=judge)` →
`run_judge` → component 1 `teardown_attempt`. Judge spend therefore lands in the
usage ledger attributed to the node's epic/spec-ref with persona `judge`.
