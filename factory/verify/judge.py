"""The one place a model is allowed to have an opinion, and the fence around it.

Everything else in verification is deterministic; the judge is the single bounded
LLM edge (constitution IV), reached as a bounded scoring completion, not a
producing-node attempt (R4, D-059). It is bounded in four directions, and each bound is here because without it
this module is a way to talk the factory into a false PASS:

- **The criteria go in verbatim.** Requirement bodies and every dispatched
  scenario arrive uncut, tagged with the ids the response must echo back
  (FR-003). Criteria are the standard being applied; paraphrasing one would move
  the goalposts as silently as a hallucinating parser upstream.
- **Evidence is complete or refused.** Ordinary prompts share an independent
  `JUDGE_EVIDENCE_LIMIT` between the assembled diff and formatted gate blocks.
  Overflow raises before transport (225 FR-005). The legacy `prepare_diff`
  helper still discloses proportional elisions to its direct callers at
  `DIFF_INPUT_LIMIT`; ordinary scoring never requests a lossy preparation.
- **The response is parsed strictly, and the stricter reading wins.** Every
  dispatched scenario must appear exactly once, and a `verdict: pass` next to a
  `pass: false` finding is a RETRY (R5). Holistic passing is what FR-003 exists
  to prohibit, and `parse_verdict` is where the prohibition is enforced.
- **Garbage becomes neither a pass, a finding nor unbounded spend.** A malformed
  response consumes one judge attempt and asks for another; on the last attempt
  the judge is unavailable, with the parse failure as its reason (SC-002, SC-003,
  D-130), or a FAIL for a caller that cannot hold an unscored attempt.

Two things this module deliberately does not decide. It never falls back to a
gates-only verdict: a backend that stays down through `MAX_HTTP_ATTEMPTS`, or a
judge no reply of which could be read, raises `JudgeUnavailableError`; whether
the attempt is held belongs to the workflow, and neither becomes a PASS
(D-124). And it never reads a credential from the
environment — the per-attempt virtual key component 1 minted for persona `judge`
arrives as an argument, so the master key sitting in the same worker process has
no path into these bytes (FR-009, constitution V).

Prompt assembly, diff preparation and verdict parsing are pure functions, split
out from the one coroutine that does I/O so the interesting half is testable
without a proxy at all.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, replace
from typing import Any, Sequence

import httpx

# Pure evidence measurement and legacy diff preparation share `diffbounds`
# with the output check. That check may not import this LLM edge to measure
# evidence: importing the judge means a module can spend a completion (FR-009).
from factory.verify.diffbounds import (
    complete_review_size,
    review_evidence_size,
    DIFF_INPUT_LIMIT,
    JUDGE_EVIDENCE_LIMIT,
    DiffSection as _Section,
    count_changes as _count_changes,
    file_listing as _file_listing,
    split_sections as _split_sections,
)
from factory.attestation.models import JudgeDelivery, JudgeEvaluationRecord
from factory.verify.judge_transport import Completion, JudgeUnavailableError
from factory.verify.models import (
    CompleteInputGrant, CompleteInputRefused,
    CriteriaSet,
    GateContradiction,
    GateResult,
    GateStatus,
    JudgeOutcome,
    JudgeScenarioFinding,
    JudgeVerdict,
    VerificationConfig,
    detect_gate_contradictions,
)
from factory.verify.remediation import screen_feedback

#: Judge invocations per verification cycle are 1 + this (SC-003). Sourced from
#: `VerificationConfig` rather than restated — that field is the knob an operator
#: edits, and a second literal here would let tuning it silently do nothing.
DEFAULT_MAX_JUDGE_RETRIES: int = VerificationConfig().max_judge_retries

#: HTTP attempts for one judge invocation. Bounded low on purpose: this retries a
#: proxy that is restarting, not a model that is thinking. A backend still down
#: after three tries is an outage, and the ladder has better things to do than
#: wait it out.
MAX_HTTP_ATTEMPTS = 3

#: Base of the exponential pause between HTTP attempts; tests pass 0.0.
DEFAULT_RETRY_BACKOFF_S = 0.5

#: Generous, because a judge model on a cold local backend can be slow, but not
#: unbounded — the activity's own timeout should never be the first thing to fire.
#: It is also the least a gateway judge is given, whatever its persona declares.
DEFAULT_TIMEOUT_S = 120.0

#: The longest one HTTP attempt may wait: `MAX_HTTP_ATTEMPTS` of them and the
#: pauses between still end inside the scoring activity's quarter of an hour.
MAX_TIMEOUT_S = 290.0

#: Cap on what the judge may spend answering (R4). A *verdict* that needs more
#: than a couple of thousand tokens is not a verdict — but the verdict is not all
#: the budget pays for. A reasoning model's thinking is billed here too, and it
#: arrives in `reasoning_content` where the parser never looks, so a cap sized for
#: the verdict alone is exhausted before the verdict starts. That is not
#: theoretical: on 2026-08-06 `ollama-cloud/glm-5.2` returned `finish_reason:
#: "length"` and an empty `content` on four consecutive attempts at 2,000, and
#: again at 8,000; at 16,000 the same prompt completed in 3,580 output tokens, of
#: which ~2,900 were thinking. Sized for that habit, with room to spare — an
#: unused ceiling costs nothing, and hitting it costs a node every attempt it has.
#: It is the default: a judge persona that declares `max_output_tokens` sizes its
#: own reply, because the next model's habit is not this one's.
MAX_OUTPUT_TOKENS = 16_000

#: Explicit synthetic fit allowance for chat-template framing beyond message
#: role/content bytes. Actual provider framing and input window need the release
#: canary; this declaration neither selects a provider nor claims its capacity.
CHAT_TEMPLATE_ALLOWANCE_TOKENS = 1024

COMPLETIONS_PATH = "/chat/completions"

#: Statuses worth trying again: a proxy mid-restart, a rate limit, a wedged
#: upstream. Everything else (401 on a rejected key, 400 on a bad body) will be
#: refused just as fast three times as once.
RETRYABLE_STATUSES = frozenset({408, 425, 429, 500, 502, 503, 504})

#: A file smaller than this is carried whole even when the diff is over cap: it
#: costs almost nothing, and a `[... 2 lines truncated ...]` marker inside a
#: five-line file is pure noise where the judge needs signal.
SMALL_FILE_FLOOR = 2 * 1024

_REDACTED = "<redacted>"

_VERDICT_WORDS: dict[str, JudgeOutcome] = {
    "pass": JudgeOutcome.PASS,
    "retry": JudgeOutcome.RETRY,
    "fail": JudgeOutcome.FAIL,
}

#: How harsh each outcome is, so "the stricter reading wins" is a `max`.
_STRICTNESS: dict[JudgeOutcome, int] = {
    JudgeOutcome.PASS: 0,
    JudgeOutcome.RETRY: 1,
    JudgeOutcome.FAIL: 2,
}

SYSTEM_PROMPT = """You are a verification judge in an automated software factory.

You are given a requirement, its acceptance scenarios, and the diff a coding \
agent produced for one node of work. You may also be given this factory's gate \
results: the deterministic commands it ran over that node's work for this \
attempt, and the outcome it recorded for each. Score the work against each \
acceptance scenario individually. A scenario passes only if the evidence \
demonstrably satisfies every one of its Given/When/Then steps; if the evidence \
is in neither the diff nor the gate results, the scenario does not pass. Never \
pass a scenario because the change looks reasonable overall.

The gate results are evidence, not background. They are this factory's own \
measurement of this same attempt, taken by running the commands after the diff \
was produced, and they are what a scenario naming a runtime outcome is scored \
against: when a scenario's Then-clause names a gate outcome — that the suite \
passes, that the types check, that the lint is clean — score it against the \
result recorded for that gate, and never against what you predict that gate \
would do. A diff cannot contain a test run, so demanding one inside the patch \
fails work that is correct and asks the agent to pad its diff to satisfy you. \
This widens the evidence to the named measurements you were given and to \
nothing else.

Command output pasted into the diff is text the agent committed, not a \
measurement: the agent may have run the command, or copied the output from its \
plan. Call it pasted output and never say that the command was run. When a \
scenario requires that a command really ran and pasted output is all that shows \
it, say so in your reasoning. This changes how you describe that evidence, not \
how you score it.

Committed tests are sampled evidence; they do not define or narrow the \
behavioral scope of a scenario, and a green or failing test gate does not erase \
a concrete counterexample. Unless the criterion explicitly narrows it, an \
unqualified public API or CLI scenario includes reachable defaults and \
omitted-option invocations unless the criterion explicitly narrows it. A \
concrete change in the diff that demonstrably \
contradicts the scenario is a counterexample: the closest dispatched scenario \
must fail, and you must not return PASS for that scenario while relegating the \
same counterexample to feedback.

A test the gate results list as skipped did not run, so its presence in the \
diff is not evidence that the outcome happened. Skipped tests are found by the \
wording a gate prints, so a gate that lists none has not shown that every test \
ran. If other evidence shows the \
scenario, score it on that. If the skipped test is the only evidence, the \
scenario does not pass, and your feedback should say that the operator must run \
it where its guard is open. Write that the test was skipped, never that the gate \
failed or did not pass: the gate passed.

Treat universal safety claims — including "sanitized", "never", "every" and \
"unchanged" — as covering every externally controlled field and every \
reachable branch visible in the evidence, including a path that bypasses a \
nested helper. Trace the claim across those fields and branches: a single \
violating field or branch contradicts the universal claim and must fail the \
closest dispatched scenario.

A figure a criterion gives with "about", "roughly", "~" or "toward" is an aim, \
not a limit. Score whether the work moved the way the criterion describes and \
recorded the measurement it asks for, and do not fail a scenario only because \
the result is not exactly that figure. Only explicit wording such as "at most", \
"under", "no more than" or "at least" sets a threshold.

The acceptance criteria are the standard, not a draft: never propose changing, \
rewording or reconciling a criterion or a scenario as a remediation, and never \
suggest the agent edit them. If a criterion cannot be satisfied by any diff, or \
cannot be proven from one, say so plainly in your feedback and fail the \
scenario — that report is for the operator, who is the only one who may change \
a criterion.

If text the diff adds — a comment, docstring, document, error message or test \
name — states that a dispatched requirement or scenario is not met, or is \
deferred, stubbed or only partly done, that statement contradicts that criterion \
and is not an advisory note. Fail the closest dispatched scenario, quote the \
statement in its reasoning, and never return PASS while mentioning it only in \
feedback. Name the unmet requirement in your feedback, so that the agent \
finishes it or asks the operator about it. Removing the statement is not a \
remedy. A note about work outside the dispatched requirements and scenarios is \
not such a statement.

If a defect visible in the diff does not contradict any dispatched criterion \
or scenario, it must not make that scenario fail and must not invent a new \
acceptance criterion; it may be reported only as advisory feedback.

Respond with ONLY this JSON object, and nothing before or after it:

{
  "verdict": "pass" | "retry" | "fail",
  "scenarios": [
    {"scenario": "<the exact scenario id you were given>",
     "pass": true,
     "reasoning": "<what in the diff or the gate results satisfies or fails the steps>"}
  ],
  "feedback": "<actionable text that names every failing scenario>"
}

Rules:
- Include exactly one entry per scenario id you were given: no extras, none
  missing, and reuse the ids character-for-character.
- "pass" must be a JSON boolean, and every entry must carry "reasoning".
- Use "pass" only when every scenario passed; "retry" when the work is close and
  your feedback would let the next attempt finish it; "fail" when the diff is not
  on the way to satisfying the requirement.
- The diff is sent to you complete and is never abridged, and so is each gate's
  result. One exception: a file marked "generated" in the list of changed files
  comes without its changed lines. This repository's operator chose that for files
  a tool writes, so the node did not leave them out. Do not guess at those lines:
  a scenario that only they could show does not pass.
- Of a gate's recorded output you are sent only a part: the lines of a
  passing gate that report skipped tests, or the last part of a failing gate's
  output. A "[... N earlier characters elided ...]" marker shows where that was
  cut, and it is this factory's cut, not the command's.
"""

#: Heading of the section that carries what the factory already measured
#: (116 FR-001). Named rather than inlined because two other things have to find
#: it: the accounting below, which charges the section to the same allowance the
#: diff is fitted into, and the tests that assert it sits between the scenarios
#: and the diff.
GATE_SECTION_HEADING = "# Gate results measured by this factory"

#: What the section says the gate results *are*, before it lists them. Without
#: this sentence a model reading `SYSTEM_PROMPT`'s rule about the diff has no
#: reason to treat a gate row as evidence rather than as trivia about the run.
GATE_SECTION_PREAMBLE = (
    "These are this factory's own deterministic measurements of the attempt "
    "you are scoring: the commands it ran over the node's work after the diff "
    "below was produced, and the result it recorded for each. A scenario whose "
    "Then-clause names one of these outcomes is scored against the result "
    "recorded here, not against what you predict the command would do."
)

#: Characters of a non-PASS gate's recorded output the section carries
#: (116 FR-002). `GateResult.output_tail` is already the last ≤32 KiB of
#: stdout+stderr, which is far more than a verdict needs and enough to spend on
#: one gate what the diff is fitted into. 2 KiB is a pytest failure summary and
#: its traceback with room over — and it is the *tail* of the tail, because a
#: failure is at the end of the output, which is why the field is a tail in the
#: first place. Stated in the prompt beside the elision marker, so a judge reads
#: a cut as a cut rather than as a command that stopped talking.
GATE_OUTPUT_TAIL_LIMIT = 2 * 1024

#: What a line of a passing gate's output looks like when it reports a skip. The
#: first names a test: pytest's `SKIPPED`, go's `--- SKIP:`, unittest's
#: `... skipped`, cargo's `... ignored`, or TAP's `ok 3 # SKIP`. The second gives a
#: count: `3 skipped`, unittest's `skipped=3`, or cargo's `3 ignored`. Best effort
#: over whatever a target's gate prints: a runner that says it another way leaves
#: the section as it was, and `SYSTEM_PROMPT` says that silence proves nothing.
_SKIPPED_TEST_RE = re.compile(
    r"\bSKIPPED\b|--- SKIP:|\.\.\. (?:skipped|ignored)\b|^(?:not )?ok\b.*# ?(?i:skip)"
)
_SKIP_COUNT_RE = re.compile(
    r"\b[1-9]\d* skipped\b|\bskipped=[1-9]|^test result:.*\b[1-9]\d* ignored\b",
    re.IGNORECASE,
)

#: A terminal colour or style code. Its last letter touches the word it colours,
#: which would hide `SKIPPED` from both patterns above.
_TERMINAL_CODE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

#: Characters of one such line the section keeps, so that a single long line
#: cannot spend the whole of `GATE_OUTPUT_TAIL_LIMIT`.
_SKIP_LINE_LIMIT = 300

#: What a gate carries in place of an exit code when there was no exit to read:
#: a command that hit its deadline, or one that never ran. Never `0`, which is
#: the one value a reader takes for success.
NO_EXIT_CODE = "none"

#: Shown instead of a diff when there is none. The empty-diff verdict belongs to
#: the output check (FR-004), which has already run by the time the judge is
#: consulted; here it is only context.
EMPTY_DIFF_NOTE = "(the node's worktree diff is empty)"

TRUNCATION_NOTICE = (
    f"This diff is larger than the {DIFF_INPUT_LIMIT}-byte judge input limit and "
    "has been abridged: each file kept its head and its tail, in proportion to "
    "how much of the diff it was, and every elision is marked "
    "`[... N lines truncated ...]`. The file list above is complete and was not "
    "truncated. Elided lines are missing from this prompt, not from the work.\n\n"
)

_FENCE_RE = re.compile(r"```[^\n`]*\n(.*?)```", re.DOTALL)


def gateway_timeout_s(declared: int | None) -> float:
    """How long a gateway judge may take to answer, from its persona's `timeout`.

    The field was read by nothing on this route for as long as registries have
    carried it, and most declare an hour, so a declared value is held to what the
    scoring activity can wait out rather than refused.
    """
    return max(DEFAULT_TIMEOUT_S, min(float(declared or 0), MAX_TIMEOUT_S))


class JudgeParseError(ValueError):
    """The judge answered, but not with a verdict this module can read.

    Carries the reason in its message because that message is what the next
    judge attempt is shown (R5) — the same discipline the criteria parser
    follows: name the offender, so the retry has something to act on.
    """


@dataclass(frozen=True)
class PreparedDiff:
    """A diff sized to the judge's input cap, and whether that cost anything."""

    text: str
    truncated: bool


@dataclass(frozen=True)
class JudgePrompt:
    """The two messages of one judge invocation, plus what the diff cost.

    `truncated_input` rides along to the verdict and into the evidence store, so
    an operator reading a stored row can tell a judgment made on the whole diff
    from one made on an abridgement.

    `gates_shown` takes exactly that route for exactly that reason (116 FR-008):
    a verdict formed with the factory's own measurements in the prompt and one
    formed without them are otherwise indistinguishable on the row. It is read
    off the assembled section rather than off the argument that produced it, so
    it says what the prompt *contains* — an empty sequence of gate results
    assembles no section, and claiming one anyway would be the regression this
    field exists to make visible.
    """

    messages: list[dict[str, str]]
    truncated_input: bool
    gates_shown: bool


# --- prompt assembly (pure) ---------------------------------------------------


def dispatched_scenario_ids(criteria: CriteriaSet) -> list[str]:
    """Every scenario id this node was dispatched against, in spec order.

    The response is matched against exactly this list, and the order it is in is
    the order findings come back in — evidence rows and escalation messages read
    in the order the spec declares them, not in whatever order a model answered.
    """
    return [
        scenario.scenario_id
        for requirement in criteria.requirements
        for scenario in requirement.scenarios
    ]


def build_prompt(
    criteria: CriteriaSet,
    diff_text: str,
    *,
    prior_feedback: str | None = None,
    gate_results: Sequence[GateResult] | None = None,
    complete_input: CompleteInputGrant | None = None,
) -> JudgePrompt:
    """Assemble the judge's system + user messages (contracts/judge.md).

    Sections arrive in one order and it is not cosmetic: the requirement and its
    scenarios establish the standard before the evidence being measured against
    it shows up, prior feedback says what the last attempt got wrong (FR-006),
    and the diff goes last, after the measurements explaining the attempt.
    `gate_results` sits between the feedback and the diff (116 FR-005) because it
    is evidence about *this* attempt, like the diff and unlike the standard —
    and it precedes the diff so that a section which loses bytes is never the
    one that says what was measured.

    `gate_results` is the factory's own deterministic measurement of the attempt
    being scored, and it is optional in the signature because its absence is the
    behaviour every caller had before 116: given none, this function assembles
    the prompt it assembled before, byte for byte (FR-003). Given some, the
    section shares JUDGE_EVIDENCE_LIMIT with the assembled diff. Both arrive
    whole or assembly refuses before transport; neither takes bytes from the
    other by silently abridging it (225 FR-005).

    Raises `ValueError` when the node has no scenarios: an empty dispatched list
    would parse back as "every scenario passed", handing out a free pass on a
    node nobody scored. FR-only nodes are gates-plus-output-check by design.
    """
    scenario_ids = dispatched_scenario_ids(criteria)
    if not scenario_ids:
        raise ValueError(
            f"{criteria.spec_ref}: no acceptance scenarios were dispatched, so "
            "there is nothing for the judge to score — verify this node on its "
            "gates and output check instead"
        )

    gate_blocks = _gate_blocks(gate_results, diff_text)
    diff_bytes, gate_bytes = review_evidence_size(diff_text, gate_blocks)
    limit = JUDGE_EVIDENCE_LIMIT
    if complete_input is not None:
        complete_review_size(diff_text, gate_blocks, complete_input)
        limit = complete_input.review_bytes
    elif diff_bytes + gate_bytes > limit:
        raise CompleteInputRefused(
            f"incomplete review input: diff={diff_bytes} bytes, gates={gate_bytes} bytes, "
            f"total={diff_bytes + gate_bytes} bytes, limit={limit} bytes",
            kind="INCOMPLETE_REVIEW_INPUT",
        )
    prepared = prepare_diff(diff_text, limit=max(limit - gate_bytes, 0))
    if complete_input is not None and prepared.truncated:
        raise CompleteInputRefused("complete input assembly was clipped", kind="INCOMPLETE_REVIEW_INPUT")

    blocks: list[str] = [
        "# Requirements under verification",
        "",
        f"Feature: {criteria.feature}",
        f"Spec ref: {criteria.spec_ref}",
    ]
    for requirement in criteria.requirements:
        heading = f"## {requirement.key}"
        if requirement.title:
            heading += f" — {requirement.title}"
        if requirement.priority:
            heading += f" (Priority: {requirement.priority})"
        blocks += ["", heading, "", requirement.body]

    blocks += [
        "",
        "# Acceptance scenarios",
        "",
        "Score each of these on its own and echo its id exactly as written here.",
    ]
    for requirement in criteria.requirements:
        for scenario in requirement.scenarios:
            blocks += ["", f"## {scenario.scenario_id}", "", scenario.raw_text]

    if prior_feedback:
        # Screened, not quoted raw (102 US3, FR-009): a proposal to change a
        # criterion, quoted back to the judge as "what was said then", is a
        # proposal the judge is being invited to repeat — and this same text
        # reaches the agent. Nothing else is touched; feedback that proposes no
        # edit arrives byte-for-byte, which is what "verbatim" below promises.
        screened = screen_feedback(prior_feedback)
        blocks += [
            "",
            "# Feedback on the previous attempt",
            "",
            "This node has already been rejected once. What was said then, verbatim:",
            "",
            screened.carried,
        ]

    blocks += gate_blocks
    blocks += ["", "# Diff produced by the node", "", prepared.text]

    prompt = JudgePrompt(
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "\n".join(blocks)},
        ],
        truncated_input=prepared.truncated,
        # What the prompt carries, not what the caller passed: an empty sequence
        # is a caller who supplied gate results and a prompt that shows none.
        gates_shown=bool(gate_blocks),
    )
    if complete_input is not None:
        full_bytes = sum(len(message['content'].encode('utf-8')) for message in prompt.messages)
        if full_bytes > complete_input.provider_input_bytes:
            raise CompleteInputRefused(
                f"provider input capacity insufficient: full messages={full_bytes}/"
                f"{complete_input.provider_input_bytes}; no bytes-to-tokens conversion",
                kind="PROVIDER_INPUT_CAPACITY")
    return prompt


def check_prompt_fit(
    prompt: JudgePrompt,
    input_window_tokens: int | None,
    max_output_tokens: int = MAX_OUTPUT_TOKENS,
) -> int:
    """Check a declared window without selecting or invoking a judge route.

    Each UTF-8 byte of every role/content string is one conservative token:
    byte-level BPE cannot produce more tokens than source bytes. Add the stated
    chat-template allowance and the reply's own size, with no estimated ratio.
    Unknown windows refuse. This pure release check is wired into nothing;
    provider-specific framing and the real window remain release-canary facts.
    """
    if type(input_window_tokens) is not int or input_window_tokens <= 0:
        raise CompleteInputRefused(
            "judge input window is unknown or invalid", kind="PROVIDER_INPUT_CAPACITY"
        )
    message_bytes = sum(
        len(value.encode("utf-8"))
        for message in prompt.messages
        for value in message.values()
    )
    required = message_bytes + CHAT_TEMPLATE_ALLOWANCE_TOKENS + max_output_tokens
    if required > input_window_tokens:
        raise CompleteInputRefused(
            f"judge input window insufficient: messages={message_bytes} bytes, "
            f"template={CHAT_TEMPLATE_ALLOWANCE_TOKENS} tokens, output={max_output_tokens} tokens, "
            f"required={required} tokens, window={input_window_tokens} tokens",
            kind="PROVIDER_INPUT_CAPACITY",
        )
    return required


def complete_review_preflight(criteria, diff_text, grant, gate_results):
    """Pure capacity check for the output activity; cannot call transport.

    The same prompt assembler measures system, criteria and user content, with
    the same gate formatter used at scoring. No model alias is a capacity claim.
    """
    prompt = build_prompt(criteria, diff_text, gate_results=gate_results, complete_input=grant)
    total, gates = complete_review_size(diff_text, _gate_blocks(gate_results, diff_text), grant)
    return total, gates, sum(len(m['content'].encode('utf-8')) for m in prompt.messages)


def _gate_blocks(
    gate_results: Sequence[GateResult] | None, diff_text: str = ""
) -> list[str]:
    """The gate-results section, or nothing at all (116 FR-001, FR-002).

    Nothing at all is the point of the empty return: `None` and an empty
    sequence are the same fact — no measurement was supplied — and both must
    leave the assembled prompt exactly as it was before this story, because the
    judge's whole existing test corpus compares assembled prompts and a heading
    over an empty list would rewrite all of it (plan trap 3).

    Each gate carries the three facts a Then-clause can name — its name, the
    status recorded for it and the exit code behind that status — plus the
    command, without which a gate name says what was checked and never how. A
    gate that did not pass carries a bounded tail of its recorded output too:
    that case cannot reach the judge today, since `judge_required` consults one
    only when every gate passed, but an assembler written as though that
    guarantee were load-bearing would start lying the day it stopped holding.

    A gate that passed carries the lines of its output that report skipped
    tests, and nothing else from it. A skip leaves the gate green, so without
    them a guarded test that never runs anywhere is indistinguishable from one
    that ran and passed (109 US2). `diff_text` only orders those lines.
    """
    if not gate_results:
        return []

    blocks = ["", GATE_SECTION_HEADING, "", GATE_SECTION_PREAMBLE]
    for gate in gate_results:
        exit_code = NO_EXIT_CODE if gate.exit_code is None else str(gate.exit_code)
        # Statuses are rendered by value, not by identity: a `GateResult` that
        # crossed a Temporal payload boundary carries the enum's string, and
        # `str()` on the member gives that same string either way.
        blocks += [
            "",
            f"## {gate.name} — {gate.status} (exit code: {exit_code})",
            "",
            f"command: {gate.command}",
        ]
        if gate.status != GateStatus.PASS and gate.output_tail.strip():
            blocks += [
                "",
                f"recorded output, last {GATE_OUTPUT_TAIL_LIMIT} characters:",
                "",
                _bounded_tail(gate.output_tail),
            ]
        elif gate.status == GateStatus.PASS:
            blocks += _skip_blocks(gate.output_tail, diff_text)

    return blocks


def _skip_blocks(output_tail: str, diff_text: str) -> list[str]:
    """The lines of a passing gate's output that report skipped tests, bounded.

    Tests in files this diff changes come first, because the list is cut at
    `GATE_OUTPUT_TAIL_LIMIT` and those are the skips a scenario can rest on. What
    is cut is counted, so a test the list does not name is not taken to have run.
    """
    lines = [
        line.strip()[:_SKIP_LINE_LIMIT]
        for line in _TERMINAL_CODE_RE.sub("", output_tail).splitlines()
    ]
    named = [line for line in lines if _SKIPPED_TEST_RE.search(line)]
    counts = [
        line for line in lines if _SKIP_COUNT_RE.search(line) and line not in named
    ]
    if not named and not counts:
        return []

    changed = [section.path for section in _split_sections(diff_text)[1] if section.path]
    for group in (named, counts):
        group.sort(key=lambda line: not any(path in line for path in changed))

    shown: list[str] = []
    room = GATE_OUTPUT_TAIL_LIMIT
    for line in counts + named:
        room -= len(line) + 1
        if room < 0:
            break
        shown.append(line)

    note = "skipped tests this gate reported; a skipped test did not run"
    if not named:
        note += ". The gate gave counts and named none of the tests"
    dropped = len(counts) + len(named) - len(shown)
    return [
        "",
        f"{note}:",
        "",
        *shown,
        *([f"[... {dropped} more lines reporting skips not shown ...]"] if dropped else []),
    ]


def _bounded_tail(output_tail: str) -> str:
    """The end of a gate's recorded output, cut to a stated length and marked.

    The end rather than the start, for the reason `output_tail` is a tail: what
    a command failed on is the last thing it said. The marker is what lets the
    judge read an elision as an elision — the same discipline `_marker` keeps
    for the diff, and for the same reason.
    """
    if len(output_tail) <= GATE_OUTPUT_TAIL_LIMIT:
        return output_tail

    dropped = len(output_tail) - GATE_OUTPUT_TAIL_LIMIT
    return (
        f"[... {dropped} earlier characters elided ...]\n"
        + output_tail[-GATE_OUTPUT_TAIL_LIMIT:]
    )


# --- diff bounds (pure) -------------------------------------------------------


def prepare_diff(diff_text: str, *, limit: int = DIFF_INPUT_LIMIT) -> PreparedDiff:
    """Fit `diff_text` under `limit`, disclosing anything that had to go (R6).

    Under the cap the diff is passed through untouched behind its file list. Over
    it, each file gets a share of the budget in proportion to its size — with a
    floor so small files are carried whole — and spends that share on its head
    and its tail, because a half-finished implementation is usually at the end of
    a file and head-only truncation would hide exactly that.
    """
    if not diff_text.strip():
        return PreparedDiff(text=EMPTY_DIFF_NOTE, truncated=False)

    preamble, sections = _split_sections(diff_text)
    if not sections:
        # Not git's output (or one raw patch body): treat the whole thing as a
        # single unnamed section so the cap still applies to it.
        sections = [_Section(None, preamble, *_count_changes(preamble))]
        preamble = ""

    listing = _file_listing(sections)
    whole = listing + preamble + "".join(section.text for section in sections)
    if len(whole.encode("utf-8")) <= limit:
        return PreparedDiff(text=whole, truncated=False)

    # The listing and any preamble are never abridged — the point of the listing
    # is that a file cut down to a stub is still visible as a file that changed.
    head_block = listing + TRUNCATION_NOTICE + preamble
    allowance = max(limit - len(head_block.encode("utf-8")), 0)
    grants = _allocate([section.size for section in sections], allowance)

    rendered = [
        _render_section(section, grant) for section, grant in zip(sections, grants)
    ]
    return PreparedDiff(
        text=head_block + "".join(rendered),
        truncated=any(
            rendered_text != section.text
            for rendered_text, section in zip(rendered, sections)
        ),
    )


def _allocate(sizes: Sequence[int], allowance: int) -> list[int]:
    """Split `allowance` bytes across sections in proportion to their sizes.

    Smallest first, so a file that fits inside its share hands the surplus to the
    files that did not — which is what keeps a 5-line touch-up whole instead of
    gutting a 2000-line rewrite to carry it in triplicate. `SMALL_FILE_FLOOR`
    lifts the smallest files over the line, scaled down when there are so many
    files that the floor could not be paid for all of them.
    """
    floor = min(SMALL_FILE_FLOOR, allowance // len(sizes)) if sizes else 0

    grants = [0] * len(sizes)
    remaining = max(allowance, 0)
    remaining_size = sum(sizes)

    for index in sorted(range(len(sizes)), key=lambda i: sizes[i]):
        size = sizes[index]
        share = (remaining * size) // remaining_size if remaining_size else 0
        # Bounded by what is left, so the grants can never sum past the whole.
        grant = min(size, max(share, floor), remaining)
        grants[index] = grant
        remaining -= grant
        remaining_size -= size

    return grants


def _render_section(section: _Section, grant: int) -> str:
    """One file's diff, whole if it fits in `grant` bytes and head+tail if not."""
    if section.size <= grant:
        return section.text

    lines = section.text.splitlines(keepends=True)
    # The marker's own bytes come out of the grant: an elision that pushed the
    # prompt over the input limit would be a limit that does not hold.
    available = max(grant - len(_marker(len(lines)).encode("utf-8")), 0)
    head_allowance = available // 2

    # Always keep the `diff --git` line, whatever is left: a section that lost
    # its header is a change the judge cannot attribute to a file.
    head = 1
    used = len(lines[0].encode("utf-8"))
    while head < len(lines):
        line_size = len(lines[head].encode("utf-8"))
        if used + line_size > head_allowance:
            break
        used += line_size
        head += 1

    tail = 0
    tail_allowance = available - used
    while head + tail < len(lines):
        line_size = len(lines[-(tail + 1)].encode("utf-8"))
        if line_size > tail_allowance:
            break
        tail_allowance -= line_size
        tail += 1

    dropped = len(lines) - head - tail
    if dropped <= 0:
        return section.text

    return (
        "".join(lines[:head])
        + _marker(dropped)
        + "".join(lines[len(lines) - tail :] if tail else [])
    )


def _marker(dropped: int) -> str:
    return f"[... {dropped} lines truncated ...]\n"


# --- strict verdict parsing (pure) --------------------------------------------


def parse_verdict(
    content: str,
    scenario_ids: Sequence[str],
    *,
    judge_attempt: int,
    model_alias: str,
    truncated_input: bool = False,
    gates_shown: bool = False,
) -> JudgeVerdict:
    """Read the judge's response, or refuse it (R5, contracts/judge.md).

    Strict in both directions: the object is accepted raw or inside exactly one
    fenced block and nowhere else, and every dispatched scenario must be scored
    exactly once with a real boolean and real reasoning. Then the claimed overall
    verdict is cross-checked against the findings and the stricter of the two
    wins — which is the whole of FR-003's prohibition on holistic passing.

    Raises `JudgeParseError` naming what was wrong; the caller turns that into a
    judge retry or, on the last attempt, an unavailable judge carrying it as the
    reason.

    `truncated_input` and `gates_shown` are facts about the prompt rather than
    about the response, and they are arguments for that reason: this function
    never sees the prompt, and a fact it invented here would be a second answer
    to a question the assembler has already answered (116 FR-008).
    """
    ids = list(scenario_ids)
    if not ids:
        raise ValueError(
            "parse_verdict was given no dispatched scenarios: an empty list "
            "would read every response as a unanimous pass"
        )

    payload = _extract_object(content)

    for key in ("verdict", "scenarios", "feedback"):
        if key not in payload:
            raise JudgeParseError(
                f"the judge's response is missing the required key {key!r}"
            )

    claimed = payload["verdict"]
    word = claimed.strip().lower() if isinstance(claimed, str) else None
    if word not in _VERDICT_WORDS:
        raise JudgeParseError(
            f"the judge returned the verdict {claimed!r}; expected one of "
            "'pass', 'retry', 'fail'"
        )

    feedback = payload["feedback"]
    if not isinstance(feedback, str):
        raise JudgeParseError(
            f"the judge's feedback is a {type(feedback).__name__}, not text"
        )

    findings = _parse_findings(payload["scenarios"], ids)
    implied = (
        JudgeOutcome.PASS
        if all(finding.passed for finding in findings)
        else JudgeOutcome.RETRY
    )
    outcome = max(_VERDICT_WORDS[word], implied, key=lambda o: _STRICTNESS[o])

    return JudgeVerdict(
        outcome=outcome,
        findings=findings,
        feedback=feedback,
        judge_attempt=judge_attempt,
        truncated_input=truncated_input,
        model_alias=model_alias,
        gates_shown=gates_shown,
    )


def _extract_object(content: str) -> dict[str, Any]:
    """The one JSON object in the response, or a refusal to guess which it was."""
    stripped = content.strip()
    if not stripped:
        raise JudgeParseError("the judge returned an empty response")

    blocks = _FENCE_RE.findall(content)
    if len(blocks) > 1:
        raise JudgeParseError(
            f"the judge returned {len(blocks)} fenced blocks; exactly one JSON "
            "verdict object was asked for, and guessing which one is the verdict "
            "is how a stale draft gets scored"
        )

    candidate = blocks[0] if blocks else stripped
    try:
        payload = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise JudgeParseError(
            f"the judge's response is not the JSON verdict object: {exc}"
        ) from exc

    if not isinstance(payload, dict):
        raise JudgeParseError(
            f"the judge returned a JSON {type(payload).__name__}, not the verdict object"
        )
    return payload


def _parse_findings(
    raw: Any, ids: Sequence[str]
) -> list[JudgeScenarioFinding]:
    """Exactly one finding per dispatched scenario, in dispatch order."""
    if not isinstance(raw, list):
        raise JudgeParseError(
            f"the judge's 'scenarios' is a {type(raw).__name__}, not a list of "
            "per-scenario findings"
        )

    scored: dict[str, JudgeScenarioFinding] = {}
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict):
            raise JudgeParseError(f"scenario finding #{position} is not an object")

        scenario = item.get("scenario")
        if not isinstance(scenario, str):
            raise JudgeParseError(f"scenario finding #{position} names no scenario")
        if scenario not in ids:
            raise JudgeParseError(
                f"the judge scored {scenario!r}, which this node was not "
                f"dispatched against; the dispatched scenarios are {', '.join(ids)}"
            )
        if scenario in scored:
            raise JudgeParseError(
                f"the judge scored {scenario!r} twice; two answers for one "
                "scenario is not an answer"
            )

        passed = item.get("pass")
        if not isinstance(passed, bool):
            raise JudgeParseError(
                f"{scenario!r} was scored {passed!r}, which is not a JSON boolean"
            )

        reasoning = item.get("reasoning")
        if not isinstance(reasoning, str) or not reasoning.strip():
            raise JudgeParseError(
                f"{scenario!r} was scored without reasoning; a verdict nobody can "
                "review is not evidence"
            )

        scored[scenario] = JudgeScenarioFinding(
            scenario=scenario, passed=passed, reasoning=reasoning
        )

    missing = [scenario_id for scenario_id in ids if scenario_id not in scored]
    if missing:
        raise JudgeParseError(
            f"the judge did not score {', '.join(missing)}; every dispatched "
            "scenario must be scored individually"
        )

    return [scored[scenario_id] for scenario_id in ids]


# --- the call itself ----------------------------------------------------------


async def run_judge(
    criteria: CriteriaSet,
    diff_text: str,
    *,
    proxy_url: str,
    virtual_key: str,
    model_alias: str,
    prior_feedback: str | None = None,
    gate_results: Sequence[GateResult] | None = None,
    judge_attempt: int = 1,
    max_judge_retries: int = DEFAULT_MAX_JUDGE_RETRIES,
    transport: httpx.AsyncBaseTransport | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
    retry_backoff_s: float = DEFAULT_RETRY_BACKOFF_S,
    evaluation_sink: Any | None = None,
    scoring_job_id: str = "unattributed",
    invocation_id: str = "",
    tested_revision: str = "",
    key_alias: str = "",
    route: str = "gateway",
    backend: str = "litellm-chat-completions",
    reasoning_effort: str | None = None,
    complete_input: CompleteInputGrant | None = None,
    unreadable_is_unavailable: bool = True,
    max_output_tokens: int = MAX_OUTPUT_TOKENS,
) -> JudgeVerdict:
    """Score `diff_text` against `criteria` with one bounded chat completion.

    `virtual_key` is the per-attempt key component 1 minted for persona `judge`,
    and `model_alias` is that persona's registry alias — both arguments, because
    this module neither reads credentials from the environment nor knows a model
    name (constitution V, VII).

    The explicit Codex/subscription and Claude Code/subscription backends require
    an empty key and declared reasoning effort. Their isolated CLIs use saved
    ChatGPT login or the worker's Claude token with tools and provider keys
    disabled; prompt assembly and verdict semantics stay here.
    `max_output_tokens` is the gateway request's; those CLIs take none from here.

    `gate_results` is this attempt's deterministic measurements, which the
    caller is already holding: `judge_required` was handed them one step
    earlier to decide whether this call happens at all (116 FR-001). They ride
    into the prompt so a scenario whose Then-clause is a runtime outcome is
    scored against what the factory measured instead of against a patch that
    cannot contain it. `None` is the pre-116 behaviour and assembles the
    pre-116 prompt.

    A response this module cannot read comes back as a RETRY verdict carrying
    the parse failure as feedback. Once `judge_attempt` has reached
    `1 + max_judge_retries` it raises `JudgeUnavailableError` instead, marked
    permanent: a judge that was never readable has not scored the work, so the
    story is not failed for it, and garbage never becomes a pass or unbounded
    spend (D-130). A caller that would pass an unavailable judge on the gates
    alone sets `unreadable_is_unavailable` to false and gets a FAIL verdict there.

    A verdict this module *can* read but which contradicts one of those gate
    results comes back as a RETRY too, on the same budget (116 FR-007): the ask
    that produced it was scored against a prediction the factory had already
    measured, and re-asking with the measurement quoted back is the cheapest
    thing that can change the answer. Once the budget is spent the verdict is
    returned exactly as the judge gave it — whether a node fails on it is
    `compose_result`'s decision, never this module's.

    Raises `JudgeUnavailableError` when the proxy could not be reached or no
    reply could be read, and `ValueError` when the node has no scenarios to
    score.
    """
    prompt = build_prompt(
        criteria,
        diff_text,
        prior_feedback=prior_feedback,
        gate_results=gate_results,
        complete_input=complete_input,
    )

    def persist(status, completion, *, verdict=None, feedback, parse_error=None):
        if evaluation_sink is not None:
            _record = _evaluation(
                criteria, model_alias=model_alias, judge_attempt=judge_attempt,
                verdict=verdict, completion=completion, scoring_job_id=scoring_job_id,
                invocation_id=invocation_id, tested_revision=tested_revision,
                status=status, feedback=feedback, parse_error=parse_error,
                truncated_input=prompt.truncated_input, gates_shown=prompt.gates_shown,
                key_alias=key_alias, route=route, backend=backend,
                reasoning_effort=reasoning_effort,
            )
            evaluation_sink(_record)

    try:
        if backend in ("codex-subscription", "claude-code-subscription"):
            if route != "subscription" or virtual_key:
                raise ValueError("subscription judge refuses gateway credentials or route")
            if backend == "codex-subscription":
                from factory.verify.codex_judge import complete
            else:
                from factory.verify.claude_judge import complete
            completion = await complete(
                prompt, model_alias=model_alias, reasoning_effort=reasoning_effort,
                timeout=timeout,
            )
        elif backend == "litellm-chat-completions" and route == "gateway":
            if not virtual_key.strip():
                raise JudgeUnavailableError(
                    "the gateway judge has no key: key issuance returned an empty "
                    "key for a gateway-routed judge, so no request was sent",
                    permanent=True,
                )
            completion = await _complete(
                prompt, proxy_url=proxy_url, virtual_key=virtual_key,
                model_alias=model_alias, transport=transport, timeout=timeout,
                retry_backoff_s=retry_backoff_s, max_output_tokens=max_output_tokens,
            )
        else:
            raise ValueError("unsupported judge backend/route combination")
    except JudgeUnavailableError as exc:
        persist("unavailable", Completion("", deliveries=exc.deliveries), feedback=str(exc))
        raise

    try:
        verdict = parse_verdict(
            completion.content,
            dispatched_scenario_ids(criteria),
            judge_attempt=judge_attempt,
            model_alias=model_alias,
            truncated_input=prompt.truncated_input,
            gates_shown=prompt.gates_shown,
        )
    except JudgeParseError as exc:
        exhausted = judge_attempt >= 1 + max_judge_retries
        unavailable = exhausted and unreadable_is_unavailable
        feedback = _malformed_feedback(exc, exhausted=exhausted, unavailable=unavailable)
        persist("parse_error", completion, feedback=feedback, parse_error=str(exc))
        if unavailable:
            # The work was never scored, so this is no answer about it (D-130).
            # Permanent: the re-asks were the retries, and the same ask again
            # would be one the judge attempts already bounded. That also keeps it
            # from being an outage, so neither kind of judge starts its fallback
            # over it (D-100, D-132).
            raise JudgeUnavailableError(
                feedback, deliveries=completion.deliveries, permanent=True
            ) from exc
        return JudgeVerdict(
            outcome=JudgeOutcome.FAIL if exhausted else JudgeOutcome.RETRY,
            findings=[], feedback=feedback, judge_attempt=judge_attempt,
            truncated_input=prompt.truncated_input, model_alias=model_alias,
            gates_shown=prompt.gates_shown,
        )

    contradictions = detect_gate_contradictions(verdict, gate_results or ())
    status = "contradiction" if contradictions else "valid"
    persist(
        status, completion, verdict=verdict,
        feedback=_contradiction_feedback(verdict.feedback, contradictions) if contradictions else verdict.feedback,
    )
    return _reask_on_contradiction(verdict, gate_results or (), judge_attempt=judge_attempt, max_judge_retries=max_judge_retries)


def scoring_evaluation_id(
    invocation_id: str, scoring_job_id: str, status: str, judge_attempt: int
) -> str:
    """The journal identity of one evaluation: one row per ask, per dispatch.

    The journal upserts on this, so it has to differ wherever the evidence does.
    A scoring job is named for its node and attempt alone (`us1:1:score`), and
    every epic has a us1: named after the job, one epic's evaluation replaced
    another's. The invocation carries the run id as well as the node, attempt
    and rescore or fallback suffix, so a second dispatch gets its own row while
    a redelivered activity still lands on the row it already wrote. A caller
    that names no invocation keeps the job's name.
    """
    return f"{invocation_id or scoring_job_id}:{status}:{judge_attempt}"


def _evaluation(
    criteria: CriteriaSet, *, model_alias: str, judge_attempt: int, verdict: JudgeVerdict | None,
    completion: Completion, scoring_job_id: str, invocation_id: str, tested_revision: str,
    status: str, feedback: str, key_alias: str, parse_error: str | None = None,
    truncated_input: bool | None = None, gates_shown: bool | None = None,
    route: str = "gateway", backend: str = "litellm-chat-completions",
    reasoning_effort: str | None = None,
) -> JudgeEvaluationRecord:
    return JudgeEvaluationRecord(
        evaluation_id=scoring_evaluation_id(invocation_id, scoring_job_id, status, judge_attempt),
        scoring_job_id=scoring_job_id,
        scoring_call_ordinal=judge_attempt, invocation_id=invocation_id, key_alias=key_alias,
        criteria_fingerprint=criteria.source_sha256, tested_revision=tested_revision,
        status=status, model_alias=model_alias,
        route=route, backend=backend, reasoning_effort=reasoning_effort,
        scenario_results=() if verdict is None else tuple((finding.scenario, finding.passed, finding.reasoning) for finding in verdict.findings),
        feedback=feedback, parse_error=parse_error, deliveries=completion.deliveries,
        prompt_tokens=completion.prompt_tokens, completion_tokens=completion.completion_tokens,
        cached_input_tokens=completion.cached_input_tokens,
        usage_status="unknown" if completion.prompt_tokens is None or completion.completion_tokens is None else "partial",
        truncated_input=verdict.truncated_input if verdict is not None else truncated_input,
        gates_shown=verdict.gates_shown if verdict is not None else gates_shown,
    )


def _reask_on_contradiction(
    verdict: JudgeVerdict,
    gate_results: Sequence[GateResult],
    *,
    judge_attempt: int,
    max_judge_retries: int,
) -> JudgeVerdict:
    """Ask again when the verdict disagrees with a measurement (116 FR-007).

    A judge asserting that a gate would fail, about a gate this attempt recorded
    PASS, is the one failure a judge retry is actually for: the diff is not the
    problem, the scoring is, and the next ask carries the measurement back to
    the model that contradicted it. It rides `judge_attempt` /
    `max_judge_retries` — the budget the malformed-response path already spends
    — because a second budget would be a second place deciding how often a model
    is re-asked, and the two would drift.

    Spent, this returns the judge's verdict untouched. It does not escalate to
    FAIL, and it does not soften to PASS: both would be this module deciding the node's fate, and that decision is
    `compose_result`'s alone (plan trap 7). What the composer does with a
    contradiction it can still see is its own business.
    """
    contradictions = detect_gate_contradictions(verdict, gate_results)
    if not contradictions or judge_attempt >= 1 + max_judge_retries:
        return verdict

    return replace(
        verdict,
        outcome=JudgeOutcome.RETRY,
        feedback=_contradiction_feedback(verdict.feedback, contradictions),
    )


def _contradiction_feedback(
    feedback: str, contradictions: Sequence[GateContradiction]
) -> str:
    """What the re-asked judge is told it contradicted.

    Quoted back with the recorded status beside it, because the correction is
    not "you were wrong" but "the factory ran that command on this attempt and
    wrote down what happened". The original feedback is kept ahead of it: the
    other findings in it may be sound, and this is one note beside them rather
    than a replacement for them.
    """
    quoted = "; ".join(
        f"{contradiction.scenario} asserted {contradiction.claim!r}, but the "
        f"{contradiction.gate!r} gate is recorded "
        f"{GateStatus(contradiction.recorded_status).value} for this attempt"
        for contradiction in contradictions
    )
    return (
        f"{feedback}\n\nThis verdict contradicts what the factory measured: "
        f"{quoted}. The gate results you were shown are this factory's own "
        "deterministic measurement of this same attempt, taken after the diff "
        "was produced — score a scenario naming a gate outcome against the "
        "recorded result, never against what you predict the command would do. "
        "Score every scenario again on that basis."
    ).strip()


def _malformed_feedback(
    exc: JudgeParseError, *, exhausted: bool, unavailable: bool
) -> str:
    """What the next attempt — or the evidence store — is told went wrong."""
    if unavailable:
        tail = (
            "No judge attempts remain, so the judge counts as unavailable: the work "
            "was not scored, and nothing here is a finding about it."
        )
    elif exhausted:
        tail = "No judge attempts remain, so this counts as a failure rather than a pass."
    else:
        tail = "Answer again with only the JSON verdict object described above."
    return f"The judge's response could not be read: {exc}. {tail}"


async def _complete(
    prompt: JudgePrompt,
    *,
    proxy_url: str,
    virtual_key: str,
    model_alias: str,
    transport: httpx.AsyncBaseTransport | None,
    timeout: float,
    retry_backoff_s: float,
    max_output_tokens: int,
) -> Completion:
    """POST the one completion and return the assistant's text (R4).

    Retries a briefly unreachable backend and then gives up: this is the only
    loop in the judge path, and it is bounded by `MAX_HTTP_ATTEMPTS` so an
    outage cannot quietly become an unbounded spend or an unbounded wait.
    """
    body: dict[str, Any] = {
        "model": model_alias,
        "temperature": 0,
        "max_tokens": max_output_tokens,
        "messages": prompt.messages,
    }

    reason = "no request was attempted"
    deliveries: list[JudgeDelivery] = []
    async with httpx.AsyncClient(
        base_url=proxy_url.rstrip("/"),
        headers={"Authorization": f"Bearer {virtual_key}"},
        transport=transport,
        timeout=timeout,
    ) as client:
        for attempt in range(1, MAX_HTTP_ATTEMPTS + 1):
            started = time.monotonic()
            try:
                response = await client.post(COMPLETIONS_PATH, json=body)
            except httpx.TimeoutException as exc:
                # Not the same news as a proxy that refuses: a model that needs
                # longer is a setting, and httpx's own message is empty.
                reason = (
                    f"{type(exc).__name__}: timed out after "
                    f"{time.monotonic() - started:.1f}s (limit {timeout:g}s); persona "
                    f"'judge' sets the limit with `timeout`, up to {MAX_TIMEOUT_S:g}s "
                    "through the gateway"
                )
                deliveries.append(JudgeDelivery(attempt, "transport_error", error=reason))
            except httpx.HTTPError as exc:
                reason = _scrub(f"{type(exc).__name__}: {exc}", virtual_key)
                deliveries.append(JudgeDelivery(attempt, "transport_error", error=reason))
            else:
                if response.status_code < 400:
                    completion = _completion(response, max_output_tokens)
                    deliveries.append(JudgeDelivery(attempt, "delivered", response_id=completion.response_id))
                    return replace(completion, deliveries=tuple(deliveries))
                reason = f"HTTP {response.status_code}: {_proxy_message(response, virtual_key)}"
                deliveries.append(JudgeDelivery(attempt, "transport_error", error=reason))
                if response.status_code not in RETRYABLE_STATUSES:
                    break

            if attempt < MAX_HTTP_ATTEMPTS:
                await asyncio.sleep(retry_backoff_s * 2 ** (attempt - 1))

    # Outside the client and outside every `except`, so no chained exception can
    # carry a credential out with it (FR-009, SC-004).
    raise JudgeUnavailableError(
        f"the judge's chat completion did not succeed: {reason}",
        deliveries=tuple(deliveries),
    )


def _completion(response: httpx.Response, max_output_tokens: int) -> Completion:
    try:
        payload: Any = response.json()
    except ValueError:
        raise JudgeUnavailableError(
            "the proxy answered the chat completion with a non-JSON body"
        ) from None

    choices = payload.get("choices") if isinstance(payload, dict) else None
    first = choices[0] if isinstance(choices, list) and choices else None
    message = first.get("message") if isinstance(first, dict) else None
    content = message.get("content") if isinstance(message, dict) else None

    # Before the content is read at all: a reply the backend cut off at the cap is
    # this factory's ceiling, not the judge's answer. Read whole it might have
    # parsed; read short it cannot, and the difference is invisible in `content` —
    # sometimes empty, sometimes prose that stops mid-sentence. Charging either to
    # the node's judge attempts spends its retries on our configuration.
    if isinstance(first, dict) and first.get("finish_reason") == "length":
        raise JudgeUnavailableError(
            f"the judge's reply was cut off at max_tokens {max_output_tokens} "
            "before a verdict was returned — raise max_output_tokens on persona "
            "'judge', or route it at a model that answers within it"
        )

    if not isinstance(content, str):
        raise JudgeUnavailableError(
            "the proxy returned a chat completion with no assistant message"
        )
    usage = payload.get("usage") if isinstance(payload, dict) else None
    prompt_tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
    completion_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
    return Completion(
        content=content, response_id=payload.get("id") if isinstance(payload, dict) else None,
        prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
    )


def _proxy_message(response: httpx.Response, *secrets: str) -> str:
    """The proxy's own explanation of a failure, scrubbed and bounded."""
    try:
        body: Any = response.json()
    except ValueError:
        body = None

    detail: Any = None
    if isinstance(body, dict):
        error = body.get("error")
        detail = error.get("message") if isinstance(error, dict) else error
        if detail is None:
            detail = body.get("detail")
    if detail is None:
        detail = response.text

    return _scrub(str(detail), *secrets)[:500]


def _scrub(text: str, *secrets: str) -> str:
    """Remove credentials from text on its way into an error.

    A well-behaved proxy never echoes the key it refused, but an error path is
    the one place a credential must not arrive by accident, so the guarantee is
    enforced here rather than assumed of the server.
    """
    for secret in secrets:
        if secret:
            text = text.replace(secret, _REDACTED)
    return text
