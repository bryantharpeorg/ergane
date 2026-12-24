"""What the operator reads, and what one button press encodes.

Pure rendering: text in, text out, no I/O and no clock. The activity that sends
the escalation and the bridge service that receives the press both build their
Telegram payloads from here, so the message an operator answers and the message
they see after answering are assembled by the same code.

Five decisions carry the weight:

- **`callback_data` carries the escalation id, never the workflow id** (R11).
  Telegram rejects a callback payload over 64 bytes outright, and workflow ids
  are arbitrarily long — encoding one would work on a toy epic and make the
  button undeliverable on a real one. `esc:<12-hex>:<CHOICE>` is 49 bytes at its
  widest, so the limit is honored by construction rather than by hoping. That is
  also why `callback_data` raises on a malformed id: the failure belongs at
  construction, not at send time against the Bot API.
- **Parsing validates shape, not authority.** `parse_callback_data` accepts any
  choice spelling that fits the grammar and hands back a plain string; whether
  that choice was ever *offered* is a fact about the stored row, which only the
  bridge can look up. A press for `PAUSE_EPIC` on an escalation that offered only
  RETRY and KILL has to be refused with a notice, and a button from another
  feature — or another deployment — has to be answered rather than raised on,
  because the bridge is one long-lived process.
- **The history is every attempt, clipped only where evidence is huge (SC-005).**
  `render_history` walks the attempts in order and quotes gate output and judge
  feedback *verbatim* — no per-line prefixes, no reflowing — because the operator
  is being asked to judge the same evidence the retry prompts carried (FR-006).
  When a gate dumps a 32 KiB tail, the *last* `EVIDENCE_TAIL_LINES` lines are
  kept: the last lines are the failure, the first lines are the banner.
- **Only `escalation_message` and `resolution_notice` know about Telegram's
  4096-character cap**, and when it bites they say so. The store keeps the
  summary in full; a message silently clipped would read as a complete history
  that happens to end early, which is worse than one that admits it was cut.
- **A message names what every offered press will do, before it is pressed**
  (079-US4, FR-015). `render_blast_radius` spells out both halves — the node and
  the epic — for each choice on the keyboard, and it rides in the footer so the
  clip takes evidence rather than consequence. The button faces cannot carry it:
  "⏸️ Pause the epic" was the gentlest label on the keyboard and the widest
  press, ending the node and every node waiting on it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Sequence

from telegram import InlineKeyboardButton, InlineKeyboardMarkup

from factory.mergequeue.models import CheckFailure, Landing, ObservedOutcome, QueueOutcome
from factory.notify.adapter import MessageAction
from factory.verify.models import (
    EscalationChoice,
    EscalationRecord,
    GateResult,
    GateStatus,
    GeneratedFiles,
    OutputCheck,
    OverallVerdict,
    QuestionRecord,
    VerificationResult,
)
from factory.verify.remediation import screen_feedback
from factory.verify.store import EXPIRED
from factory.workgraph.worktree import _NON_FAST_FORWARD

#: The Bot API's hard ceiling on `callback_data`, in bytes.
CALLBACK_DATA_LIMIT = 64

#: The Bot API's ceiling on a message body, in characters.
MESSAGE_LIMIT = 4096

#: What this component's buttons are stamped with, so the bridge can tell a press
#: it owns from a press belonging to some other handler on the same bot.
CALLBACK_PREFIX = "esc"

#: How many lines of one evidence block survive. Enough to carry a stack trace
#: and the assertion above it; short enough that three attempts of gate output
#: still leave room for the rest of the message.
EVIDENCE_TAIL_LINES = 20

#: The store's token shape (`secrets.token_hex(6)`): 12 lowercase hex digits. One
#: spelling only — the id is a primary key, and `0123456789AB` is a different
#: string from `0123456789ab` to SQLite.
_ESCALATION_ID_RE = re.compile(r"^[0-9a-f]{12}$")

#: Every `EscalationChoice` value is uppercase with underscores; anything else in
#: that position was not written by `callback_data`.
_CHOICE_RE = re.compile(r"^[A-Z_]{1,32}$")

#: One spelling of "evidence was elided here" across the component — the judge's
#: diff truncation writes the same marker.
_TRUNCATION_MARKER = "[... {dropped} lines truncated ...]"

#: One spelling of "the queue history was empty" across the component.
_NO_LANDING_HISTORY = "The node's PR never left the queue; no landing outcome was recorded."

_HISTORY_TRUNCATED = (
    "[... earlier history truncated for Telegram; "
    "the verification store keeps it in full ...]\n"
)

_NO_HISTORY = "No verification attempts were recorded for this node."

#: Button faces, one per choice. Distinct on sight, because the operator is
#: usually reading them on a phone with a failing build in the message above.
#:
#: 068 FR-008: `KILL` and `KILL_EPIC` are the pair the story separates, so they
#: get different verbs as well as different emoji. Two faces differing only in
#: their last word would satisfy the enum and still be one button to a thumb.
_CHOICE_LABELS = {
    EscalationChoice.RETRY: "🔁 Retry the node",
    EscalationChoice.KILL: "🛑 Kill the node",
    EscalationChoice.PAUSE_EPIC: "⏸️ Pause the epic",
    EscalationChoice.KILL_EPIC: "💥 End the whole epic",
}

#: What one press does — to this node, and to the epic's other work (079-US4,
#: FR-015). One line per offered choice, rendered into the message *before* the
#: press rather than discovered after it.
#:
#: A label is four words on a phone, and four words cannot carry a blast radius.
#: "⏸️ Pause the epic" read as the gentlest button on the keyboard and was the
#: widest: it ended the node and, until US4, every node waiting on it — three at
#: once on 2026-08-19. Both halves are named for every choice because the halves
#: are what distinguish the buttons from each other: `KILL` and `PAUSE_EPIC` do
#: the same thing to the node and opposite things to everything else, and an
#: operator reading only the node half cannot tell them apart.
#:
#: Written as literal prose rather than derived from the interpreter, because a
#: message that computed its own promises could only ever agree with itself.
#: `tests/test_pause_is_not_a_kill.py` asserts the effects against the epic these
#: sentences describe; if a press stops doing what its line says, that is where
#: it fails.
_CHOICE_EFFECTS = {
    EscalationChoice.RETRY: (
        "node: one more attempt, on the tree this one left behind; fixes landed "
        "since it started do not reach it, except the standards document (only "
        "a recovery cycle after a rejected landing merges the landing branch). "
        "epic: unchanged — it keeps dispatching."
    ),
    EscalationChoice.KILL: (
        "node: ends KILLED, its branch preserved. "
        "epic: keeps dispatching, but every node that needs this one's work is "
        "locked out and ends KILLED with it, undispatched. One that waits only "
        "because both change the same file is released and runs."
    ),
    EscalationChoice.PAUSE_EPIC: (
        "node: ends parked, not killed, and every node waiting on it stays "
        "undispatched with it. "
        "epic: stops dispatching until you resume it; the nodes that do not wait "
        "on this one run then. Resuming does not restart this one: to rebuild it, "
        "`ergane build kill`, then start the epic again with --delta."
    ),
    EscalationChoice.KILL_EPIC: (
        "node: ends KILLED, its branch preserved. "
        "epic: ends with it — nothing else dispatches, and any other node's "
        "open page is cancelled unanswered."
    ),
}

#: The heading the effect block renders under. Spelled once so the message and
#: the test that reads it back cannot disagree about where the block starts.
_BLAST_RADIUS_HEADING = "What each button does:"


@dataclass(frozen=True)
class CallbackPress:
    """One decoded button press: which escalation, and what was pressed.

    `choice` is a raw string rather than an `EscalationChoice` on purpose — it is
    whatever came back over the wire, and promoting it to a member here would
    make an unoffered choice look like an offered one.
    """

    escalation_id: str
    choice: str


def callback_data(escalation_id: str, choice: EscalationChoice | str) -> str:
    """Encode one button's payload: `esc:<12-hex>:<CHOICE>`.

    Raises `ValueError` on an id or choice that would not round-trip through
    `parse_callback_data`, which is the only way the ≤64-byte guarantee can be
    kept by construction (R11).
    """
    if not _ESCALATION_ID_RE.match(escalation_id):
        raise ValueError(
            f"escalation id must be 12 lowercase hex digits, got {escalation_id!r}"
        )

    value = _value(choice)
    if not _CHOICE_RE.match(value):
        raise ValueError(f"escalation choice must be UPPER_SNAKE, got {value!r}")

    return f"{CALLBACK_PREFIX}:{escalation_id}:{value}"


def parse_callback_data(data: str | None) -> CallbackPress | None:
    """Decode a press this component wrote, or None for anything else.

    None covers a button from another handler, a payload from a deployment whose
    format has moved on, and outright garbage. The caller answers the callback
    and moves on; a long-polling bridge that raised here would stop serving every
    other escalation.
    """
    if not data or len(data.encode("utf-8")) > CALLBACK_DATA_LIMIT:
        return None

    parts = data.split(":")
    if len(parts) != 3:
        return None

    prefix, escalation_id, choice = parts
    if prefix != CALLBACK_PREFIX:
        return None
    if not _ESCALATION_ID_RE.match(escalation_id) or not _CHOICE_RE.match(choice):
        return None

    return CallbackPress(escalation_id, choice)


def escalation_actions(record: EscalationRecord) -> tuple[MessageAction, ...]:
    """One offered choice per action, in the order the workflow offered them.

    The transport-neutral half of `escalation_keyboard` (041 FR-001): a face
    the operator reads and the payload a press carries back. Rendering stays
    here rather than moving into an adapter, because an adapter that composed
    the button faces would make what the operator is asked a property of the
    transport — swap the messenger and the question quietly changes.

    Actions map 1:1 onto `record.choices` (FR-008): a button the workflow would
    refuse to honor is a button that should never have been rendered.
    """
    return tuple(
        MessageAction(
            label=_CHOICE_LABELS.get(EscalationChoice(choice), _value(choice)),
            payload=callback_data(record.escalation_id, choice),
        )
        for choice in record.choices
    )


def actions_keyboard(
    actions: Sequence[MessageAction],
) -> InlineKeyboardMarkup | None:
    """Telegram's view of `actions` — and ``None`` when there are none.

    ``None`` rather than an empty markup, because a question sends with no
    `reply_markup` at all (008 FR-008) and an empty `InlineKeyboardMarkup` is a
    different payload on the wire from no keyboard.
    """
    if not actions:
        return None

    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton(action.label, callback_data=action.payload)]
            for action in actions
        ]
    )


def escalation_keyboard(record: EscalationRecord) -> InlineKeyboardMarkup:
    """One button per offered choice, in the order the workflow offered them.

    Buttons map 1:1 onto `record.choices` (FR-008): a button the workflow would
    refuse to honor is a button that should never have been rendered.

    Kept as the Telegram spelling of `escalation_actions` so the two cannot
    drift: the adapter transports the actions, and this renders the same list.
    """
    return actions_keyboard(escalation_actions(record)) or InlineKeyboardMarkup([])


@dataclass(frozen=True)
class UnansweredAttempt:
    """An attempt that ended in a question nobody answered, for `render_history`.

    It was charged and has no `VerificationResult`. Both stamps are the factory's
    own, spelled as a result's are: when the attempt began, and when its question
    expired.
    """

    attempt: int
    question: str
    started_at: str
    finished_at: str


def render_history(
    results: Sequence[VerificationResult],
    *,
    unanswered: Sequence[UnansweredAttempt] = (),
) -> str:
    """Every attempt, oldest first, with its evidence quoted verbatim (SC-005).

    This is what `send_escalation` stores as `history_summary` and what the
    message body is built from. Gate output and judge feedback are reproduced
    unmodified — no indentation, no prefixes — because the operator is checking
    the same text the retry prompts fed back to the agent (FR-006, SC-004); only
    an oversized block is clipped, and then it keeps its tail and says how much
    it dropped.

    US4 (FR-011/FR-012): each attempt's line states its elapsed time, and a
    history of more than one attempt closes with the span from the first start
    to the last finish. Both come from the stored timestamps alone. The span is
    the last block on purpose: `_compose` clips the history from the front, so
    the one line that sums the whole history is the one that survives a clip.

    `unanswered` is each attempt that ended in a question nobody answered. Such an
    attempt was charged and has no result, so without it here the page counts
    attempts its history does not show. It is timed and spanned like the others.
    """
    if not results and not unanswered:
        # Blank reads as "no failures". An escalation with an empty body is the
        # one message shape that actively misleads.
        return _NO_HISTORY

    attempts = sorted([*results, *unanswered], key=lambda item: item.attempt)
    blocks = [
        _render_unanswered(item) if isinstance(item, UnansweredAttempt)
        else _render_attempt(item)
        for item in attempts
    ]
    drifted = [result for result in results if result.criteria_drift]
    if drifted:
        # Once, and near the end: every attempt shares the node's one snapshot, and
        # the clip that fits this page to Telegram takes the front of it.
        blocks.append(criteria_drift_line(drifted[-1]))
    if len(attempts) > 1:
        span = _span_line(attempts)
        if span is not None:
            blocks.append(span)
    return "\n\n".join(blocks)


def render_landing_history(landing: Landing) -> str:
    """The queue history a rejected landing carries, oldest first, with recovery.

    This is what the landing escalation stores as `history_summary` and what its
    message body is built from. Every `ObservedOutcome` is reproduced in order
    with its timestamp, because the operator deciding whether to retry, kill, or
    pause is asking "how many times did the queue kick this PR, and why" — and
    `recovery_cycles` is named so the cost of the recovery ladder (FR-006) is
    visible rather than implied by counting the outcomes themselves.
    """
    if not landing.outcomes:
        return _NO_LANDING_HISTORY

    lines: list[str] = []
    for outcome in landing.outcomes:
        line = f"{_value(outcome.outcome)} at {outcome.at}"
        if outcome.failing_checks:
            names = ", ".join(outcome.failing_checks)
            line += f" (failing checks: {names})"
        lines.append(line)
    if landing.recovery_cycles:
        lines.append(f"Recovery cycles: {landing.recovery_cycles}")
    return "\n".join(lines)


def manual_intervention_notice(record: EscalationRecord) -> str:
    """The notify-only message when a PR is closed by a human, no buttons.

    A human closing the PR is a fact to be told, not a decision to be asked: the
    workflow will not honor a choice it did not offer, so a notice that rendered
    buttons would present options the bridge would have to refuse. FR-007's
    escalation stays the only message shape with a keyboard.
    """
    return _compose(
        _header("⚠️ Manual intervention", record),
        record.history_summary,
        "\n\nThe PR was closed without the factory merging it. "
        "The node branch is preserved and reachable (FR-008).",
    )


#: What `roadmap_spec_failure` puts in front of a failure's own text.
_SPEC_FAILURE = re.compile(r"\A\w+\((?P<spec_dir>[^()\s]+)\) failed: ")


def roadmap_spec_failure(activity: str, spec_dir: str, detail: str) -> str:
    """One spec's read, failed: which read, which spec, and why.

    Written here and nowhere else, because `roadmap_failure_cause` takes it apart
    again.
    """
    return f"{activity}({spec_dir}) failed: {detail}"


def roadmap_failure_cause(failure_text: str) -> str:
    """What a failure text says once the spec it happened to is left out.

    A fault under every spec's read — a fetch the clone refuses, say — arrives as
    one text per spec. Those are one event to an operator, and this is what makes
    them equal; the text itself is still what the operator is sent. Any other
    failure is its own cause.
    """
    prefix = _SPEC_FAILURE.match(failure_text)
    if prefix is None:
        return failure_text
    return failure_text[prefix.end() :].replace(prefix["spec_dir"], "<spec>")


def roadmap_failure_notice(roadmap_id: str, failure_text: str, count: int) -> str:
    """The notify-only message when a roadmap pass fails.

    A scheduler pass failure is a fact to be told, not a decision to be asked:
    there is no inline keyboard, no offered choice, no response deadline, and
    no pending escalation row. The message carries the failure text verbatim
    and the consecutive count; the durable fact lives in the `roadmap_failures`
    record written before any send.
    """
    header = f"⚠️ Roadmap failure\nroadmap: {roadmap_id}\n\n"
    count_word = "run" if count == 1 else "runs"
    body = f"Roadmap {roadmap_id} failed ({count} consecutive {count_word}): {failure_text}"
    return _compose(header, body, "")


def roadmap_recovery_notice(roadmap_id: str, prior_count: int) -> str:
    """The notify-only message when a roadmap pass succeeds after prior failures.

    Recovery is a fact to be told, not a decision to be asked: there is no
    inline keyboard, no offered choice, and no response deadline. The message
    names the prior consecutive-failure count so the operator knows the
    scheduler is healthy again.
    """
    header = f"✅ Roadmap recovery\nroadmap: {roadmap_id}\n\n"
    count_word = "failure" if prior_count == 1 else "failures"
    body = f"Roadmap {roadmap_id} recovered after {prior_count} consecutive {count_word}."
    return _compose(header, body, "")


def render_blast_radius(choices: Sequence[EscalationChoice | str]) -> str:
    """What each *offered* choice will do, to the node and to the epic (FR-015).

    Driven by `choices` rather than by the enum, for the reason 079-US1 landed:
    what an escalation offers is computed per node, and a block rendered from the
    vocabulary would describe a retry button that is not on the keyboard.

    A choice this module has no sentence for still gets its line — the name and
    an admission — because an offer whose effect nobody wrote down is precisely
    the case an operator must not read as "no effect".
    """
    lines = [_effect_line(choice) for choice in choices]
    return "\n".join([_BLAST_RADIUS_HEADING, *lines])


def _effect_line(choice: EscalationChoice | str) -> str:
    """One offered choice: its name, its face, and what pressing it does."""
    value = _value(choice)
    try:
        member = EscalationChoice(value)
    except ValueError:
        return f"{value} — effect not documented; do not press."
    label = _CHOICE_LABELS.get(member, value)
    effect = _CHOICE_EFFECTS.get(member, "effect not documented; do not press.")
    return f"{value} ({label}) — {effect}"


def _render_ref_conflict(record: EscalationRecord) -> str:
    """126-US3: the body for a non-fast-forward push refusal escalation.

    Names the ref, its tip, and whether that tip is archived. Carries the
    clearing command only when the tip is archived; an unarchived tip is a
    data-loss risk, so the message says so and offers no command (FR-011).
    """
    info = record.ref_conflict
    assert info is not None
    lines: list[str] = [
        "The node cannot land because a stale ref blocks the push.",
        "",
        f"ref: {info.ref}",
        f"tip: {info.tip}",
        f"archived: {'yes' if info.archived else 'no'}",
    ]
    if info.archived:
        lines.extend(["", f"Clear it with: {info.clearing_command}"])
    else:
        lines.extend(
            [
                "",
                "This tip is not held by any archive ref of this node. "
                "The ref is not cleared automatically; removing it would risk losing work.",
            ]
        )
    return "\n".join(lines)


def escalation_message(record: EscalationRecord) -> str:
    """The message an operator is paged with: what failed, and what each press does.

    The blast radius rides in the *footer*, not the body (079-US4, FR-015).
    `_compose` reserves header and footer and lets the history absorb the clip,
    so the thing the operator is deciding *from* survives a gate that dumped 32
    KiB — a consequence pushed off the end of the message by evidence would be
    missing exactly when the epic is in the most trouble. It costs the history a
    few hundred characters of the 4096, which is the trade this story makes
    knowingly: the evidence is kept whole in the store, and the effect of a press
    is not recorded anywhere the operator's thumb can reach.

    095-US3 (FR-008): the ladder's bound rides in the footer for the same
    reason, and for one more. `_compose` lets the history absorb the clip from
    the front, so a line placed above 32 KiB of gate output is the first thing
    to disappear — and "which of the three bounds ended this node" is exactly
    the sentence a long history makes harder to work out, not easier. It is
    printed verbatim: the ladder composed it beside the decision that produced
    it, and a renderer that reformatted `dial` and `value` here would be a
    second derivation to keep in step (095 plan trap 5). Absent for every
    escalation with no exhausted ladder behind it, and then nothing is printed
    — this function never works one out for itself.

    126-US3 (FR-011/FR-012): a non-fast-forward push refusal gets a body that
    names the blocking ref, its tip, and whether that tip is archived, using the
    `_NON_FAST_FORWARD` marker already in the history_summary. The clearing
    command travels only when the tip is archived. Escalations for every other
    cause keep today's body unchanged.
    """
    if _NON_FAST_FORWARD in record.history_summary and record.ref_conflict is not None:
        body = _render_ref_conflict(record)
    else:
        body = record.history_summary
        if record.check_evidence:
            body += "\n\n" + _render_check_evidence(record.check_evidence)
    default = record.default_choice or EscalationChoice.KILL
    bound = f"\n\n{record.exhausted_bound}" if record.exhausted_bound else ""
    return _compose(
        _header("⚠️ Verification escalation", record),
        body,
        f"{bound}"
        f"\n\n{render_blast_radius(record.choices)}"
        f"\n\nNo answer by {record.expires_at} applies the default: "
        f"{_value(default)} the node.",
    )


#: How much of one failing line a page quotes. The evidence is the end of the body
#: and the clip takes the front, so one endless line would push out the history.
_FAILING_LINE_SHOWN = 400


def _render_check_evidence(evidence: tuple[CheckFailure, ...]) -> str:
    """US2: one line per failing check, with URL and failing test line when known."""
    lines: list[str] = []
    for check in evidence:
        lines.append(f"- {check.name}: {check.url}")
        if check.log_tail:
            # Quote the last line that names a failing test identifier, when present;
            # otherwise quote the last non-empty line of the tail.
            failing_line = _last_failing_test_line(check.log_tail)
            if len(failing_line) > _FAILING_LINE_SHOWN:
                failing_line = failing_line[:_FAILING_LINE_SHOWN] + " …"
            lines.append(f"  failing line: {failing_line}")
        if check.note:
            lines.append(f"  {check.note}")
    return "Failing check evidence:\n" + "\n".join(lines)


def _last_failing_test_line(tail: str) -> str:
    """The last line of `tail` that names a failing test, or the last line."""
    for line in reversed(tail.splitlines()):
        if "FAILED" in line or "failed" in line.lower():
            return line
    return tail.splitlines()[-1] if tail else ""


def question_message(record: QuestionRecord) -> str:
    """The message an operator is paged with when an agent asks (008-US1, FR-002).

    The mirror of `escalation_message` with the two deltas that make a question a
    question: no keyboard (the operator types a reply rather than pressing a
    button — `send_question` sends with no `reply_markup`), and the body is the
    marker text the detector extracted, shipped verbatim (FR-002). The header
    attributes the question to its epic and node the same way an escalation's
    does, so the operator knows which node is parked and waiting.
    """
    header = f"❓ Operator question\nepic: {record.epic_id}\nnode: {record.node_id}\n\n"
    footer = (
        f"\n\nReply to this message with your answer (attempt {record.attempt}). "
        f"No answer by {record.expires_at} lets the node proceed as a FAIL."
    )
    return _compose(header, record.question_text, footer)


def resolution_notice(
    record: EscalationRecord, resolution: EscalationChoice | str
) -> str:
    """The message text once the decision is in — the same body, a new footer.

    The evidence stays on screen after the buttons are gone: an operator
    scrolling back a day later is asking "what did I decide, and why", and a
    replacement message that answered only the first half would send them to the
    database for the second.
    """
    value = _value(resolution)
    if value == EXPIRED:
        title = "⏱️ Escalation expired"
        default = record.default_choice.value if record.default_choice is not None else "KILL"
        footer = f"\n\nNo answer within the hour ({EXPIRED}) — applying the default: {default}."
    else:
        title = "✅ Escalation resolved"
        # Not how it was answered: a press and `ergane build resolve` leave the
        # same row.
        footer = f"\n\nResolved: {value}."

    return _compose(_header(title, record), record.history_summary, footer)


def closed_notice(record: EscalationRecord) -> str:
    """The message text once nothing is waiting on a decision nobody made.

    Stopping an epic ends its escalation and leaves the row unanswered, so there
    is no resolution to name and no default was applied.
    """
    return _compose(
        _header("⏹️ Escalation closed", record),
        record.history_summary,
        "\n\nClosed: no answer is needed any more.",
    )


# --- rendering internals ----------------------------------------------------


def _render_attempt(result: VerificationResult) -> str:
    """One attempt: a verdict line, a line per gate, then the failing evidence.

    The verdict line names the attempt's elapsed time when its stored timestamps
    can be read (FR-011). When they cannot, the clause is omitted and nothing
    else on the line changes: this renderer sits on the paging path.
    """
    lines = [_attempt_head(result, _value(result.verdict))]
    blocks: list[str] = []

    for gate in result.gate_results:
        lines.append(_gate_line(gate))
        if _value(gate.status) != GateStatus.PASS.value and gate.output_tail:
            # Only a gate that failed gets its output quoted: nobody was paged
            # over a passing suite's log, and the message has a length budget.
            blocks.append(f"── {gate.name} output ──\n{tail(gate.output_tail)}")

    if not result.output_check.passed:
        lines.append(f"  {output_check_line(result.output_check)}")

    if result.judge is not None:
        lines.append(f"  judge: {_value(result.judge.outcome)}")
        if result.judge.feedback:
            blocks.append(f"── judge feedback ──\n{tail(result.judge.feedback)}")
            blocks += _remediation_blocks(result.judge.feedback)

    return "\n".join([*lines, *blocks])


def _render_unanswered(asked: UnansweredAttempt) -> str:
    """One attempt that only asked: its timed verdict line, then the question."""
    head = _attempt_head(asked, OverallVerdict.FAIL.value)
    return f"{head}, asked this and nobody answered:\n{tail(asked.question)}"


def _attempt_head(item: VerificationResult | UnansweredAttempt, verdict: str) -> str:
    """`Attempt 2 — FAIL, elapsed 3m 07s`, or without the clause if unreadable."""
    head = f"Attempt {item.attempt} — {verdict}"
    elapsed = _elapsed_text(item.started_at, item.finished_at)
    return head if elapsed is None else f"{head}, elapsed {elapsed}"


def _span_line(attempts: Sequence[VerificationResult | UnansweredAttempt]) -> str | None:
    """The span across a history of more than one attempt, or None if unreadable.

    It runs from the first attempt's start to the last attempt's finish, which
    is the order `render_history` documents. Either end unreadable omits the line.
    """
    elapsed = _elapsed_seconds(attempts[0].started_at, attempts[-1].finished_at)
    if elapsed is None:
        return None
    return (
        f"Span across {len(attempts)} attempts: {_format_elapsed(elapsed)}, "
        "from the first start to the last finish"
    )


def _elapsed_text(started_at: object, finished_at: object) -> str | None:
    """The human elapsed for one attempt, or None when either stamp is unreadable."""
    elapsed = _elapsed_seconds(started_at, finished_at)
    return None if elapsed is None else _format_elapsed(elapsed)


def _elapsed_seconds(started_at: object, finished_at: object) -> int | None:
    """Whole seconds from one stored stamp to another, or None if either is unreadable.

    Both values are read off the record and nothing else. A stamp that is not a
    string, does not parse, or carries no offset is unreadable, and so is a
    finish before its start: a negative span is not a duration an operator can
    act on, so it is omitted rather than printed.
    """
    start, end = _instant(started_at), _instant(finished_at)
    if start is None or end is None:
        return None
    seconds = int((end - start).total_seconds())
    return seconds if seconds >= 0 else None


def _instant(stored: object) -> datetime | None:
    """A stored timestamp as a zone-aware instant, or None if it cannot be read.

    The factory writes `YYYY-MM-DDTHH:MM:SSZ`, and the `Z` is spelled `+00:00`
    before parsing so the offset is explicit. Naive stamps are refused, because
    a naive value cannot be subtracted from an aware one, and a raise here would
    be a page that never arrives.
    """
    if not isinstance(stored, str):
        return None
    try:
        moment = datetime.fromisoformat(stored.replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment if moment.tzinfo is not None else None


def _format_elapsed(seconds: int) -> str:
    """`7s`, `3m 07s`, or `1h 05m 00s` — the form an operator reads off a page at a glance."""
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    if minutes:
        return f"{minutes}m {secs:02d}s"
    return f"{secs}s"


def _remediation_blocks(feedback: str) -> list[str]:
    """The two things in judge feedback that are the operator's business alone
    (102 US3, FR-009/FR-010).

    Both sentences are already in the feedback quoted above this, and that is
    exactly why they are repeated under their own headings: an operator asking
    why an epic struggled is reading a wall of verdicts, and "the judge wanted
    the bar moved" and "the judge says this criterion cannot be met at all" are
    the two lines in it that no agent can act on. The first was withheld from the
    retry prompt and would otherwise leave no trace anywhere the operator looks;
    the second is the defect this whole spec exists to catch earlier, and it is
    an authoring defect, so the operator is the only one who can fix it.
    """
    screened = screen_feedback(feedback)
    blocks: list[str] = []
    if screened.proposals:
        blocks.append(
            "── judge proposed changing a criterion (withheld from the retry) ──\n"
            + tail("\n".join(screened.proposals))
        )
    if screened.unsatisfiable_reports:
        blocks.append(
            "── judge reports a criterion cannot be satisfied ──\n"
            + tail("\n".join(screened.unsatisfiable_reports))
        )
    return blocks


def _gate_line(gate: GateResult) -> str:
    status = _value(gate.status)
    exit_code = "no exit" if gate.exit_code is None else f"exit {gate.exit_code}"
    line = f"  gate {gate.name}: {status} ({exit_code}, {gate.duration_s:.1f}s)"
    # The contention marker (007 FR-005): a non-zero count says this gate ran
    # alongside neighbours, so a slow verdict is auditable in the escalation
    # message an operator actually reads — not only in the evidence store.
    if gate.concurrent_gates:
        line += f" [contended: {gate.concurrent_gates} peer(s)]"
    # The writes marker (084 FR-008), for the same reason one line up: a
    # `DIRTIED_WORKTREE` gate exited 0, so the output tail quoted below this
    # line reads as a clean run and answers none of the operator's question.
    # The paths are the answer, and they are named here or nowhere the operator
    # looks. Both markers render when both were recorded — a gate can be
    # contended and dirty, and neither fact substitutes for the other.
    if gate.worktree_writes:
        written = gate.worktree_writes
        total = gate.writes_counted
        line += f" [wrote {total} path(s): {paths_marker(written, total)}]"
    return line


#: How many written paths the operator's gate line names, and how many refused
#: ones the output check line does, before each counts the rest. A `compileall`
#: gate over a repository writes hundreds, and these lines share `MESSAGE_LIMIT`
#: with every attempt's evidence — the history the RETRY/KILL decision actually
#: turns on. Three is enough to recognise the shape of what was written, which is
#: what the operator reads the line for; the fuller list is in the evidence store
#: and in the next attempt's prompt.
GATE_WRITES_NAMED = 3


def paths_marker(paths: Sequence[str], total: int) -> str:
    """The first few written or refused paths, the remainder counted rather than cut.

    Silent truncation would read as "that is all of them", which is the one
    thing a marker may not say — so the clip names itself, the way `_tail`
    names the lines it dropped. `total` counts the paths the record itself left
    out as well.
    """
    named = paths[:GATE_WRITES_NAMED]
    remaining = total - len(named)
    return ", ".join(named) + (f", +{remaining} more" if remaining > 0 else "")


#: How much of a refusal's rule the line quotes: enough for the reason, which every
#: rule states first, and not for the remedy some of them end with.
REFUSAL_RULE_SHOWN = 160


def _refused_for(rule: str) -> str:
    return rule if len(rule) <= REFUSAL_RULE_SHOWN else rule[:REFUSAL_RULE_SHOWN] + " …"


def generated_files_line(left_out: GeneratedFiles) -> str:
    """The changes a record's sizes leave out and the judge did not read (D-139)."""
    names = [each.path for each in left_out.largest_files]
    return (
        f"{left_out.files} generated file(s), {left_out.total_bytes} bytes: "
        f"{paths_marker(names, left_out.files)}"
    )


def output_check_line(check: OutputCheck) -> str:
    """Why the output check refused an attempt, on one line.

    FR-004's failure reads as "everything passed" in gate output alone — the node
    produced nothing and the suite was green about it — and a diff refused for
    its size or for a path it carries reads the same way. The operator has to be
    told, or the history looks like an inexplicable failure. Public so `ergane
    build why` and `ergane build attempts` say it in the page's own words.

    Every recorded cause is named, because one attempt can carry several and the
    first alone sends the operator back for the next. A refused path carries its
    rule, because a path alone does not say whether the file is ignored, somebody
    else's or still in conflict. The numbers are the record's: a refusal has to be
    read under the limit it was refused by. The size also names the commit it was
    measured from, because the wrong base and an honest overrun give one number.
    """
    causes: list[str] = []
    if not check.has_diff:
        causes.append(
            f"no diff in the {check.write_scope} write scope; the node produced nothing"
        )
    if check.artifacts_present is False:
        expected = ", ".join(check.expected_artifacts) or "(none declared)"
        causes.append(f"expected artifacts missing or empty: {expected}")
    if check.hygiene_violations:
        carried = [
            f"{each.path} ({_refused_for(each.rule)})" for each in check.hygiene_violations
        ]
        total = sum(each.paths for each in check.hygiene_violations)
        causes.append(
            f"the diff carries {total} path(s) it may not: {paths_marker(carried, total)}"
        )
    if check.size_refusal is not None:
        size = check.size_refusal
        base = size.base_sha[:12] if size.base_sha else "a base nobody recorded"
        cause = (
            f"the diff is {size.total_bytes} bytes against a {size.limit_bytes}-byte "
            f"limit ({size.total_bytes - size.limit_bytes} over), measured from {base}"
        )
        if size.largest_files:
            largest = [f"{each.path} ({each.size_bytes} bytes)" for each in size.largest_files]
            cause += f", largest: {paths_marker(largest, len(largest))}"
        if check.generated is not None:
            cause += f", not counting {generated_files_line(check.generated)}"
        causes.append(cause)
    if not causes:
        return "output check: FAILED"
    return "output check: FAILED — " + "; ".join(causes)


def criteria_drift_line(result: VerificationResult) -> str:
    """That a change to spec.md did not reach this node, and what would carry it.

    A node is held to the criteria as they stood when it started (002 FR-010). An
    operator who lands a fix to them has to be told so, or waits for an attempt
    that cannot see it. The flag is about the whole file and covers the node's own
    copy too, so the line names both and does not claim that a criterion changed.
    """
    return (
        "criteria drift: spec.md changed after this node started, or the node "
        "edited its own copy. Verification used the snapshot taken at the start "
        f"({result.criteria_sha256[:12]}). A changed criterion reaches this story "
        "only through a reset and a new dispatch."
    )


def tail(text: str) -> str:
    """The last `EVIDENCE_TAIL_LINES` lines, verbatim, with what was dropped named.

    Public since 127-US3 (FR-009): `ergane build why` clips a gate's
    `output_tail` through this same clipper rather than writing a second one —
    `GateResult.output_tail` is up to 32 KiB, and one print of it whole is half
    a story's diff budget. Every production importer of this module took public
    names before that story, so the name it was promoted from had no importer
    to keep; the behaviour and the bound are unchanged.
    """
    lines = text.splitlines()
    if len(lines) <= EVIDENCE_TAIL_LINES:
        return text

    dropped = len(lines) - EVIDENCE_TAIL_LINES
    marker = _TRUNCATION_MARKER.format(dropped=dropped)
    return "\n".join([marker, *lines[-EVIDENCE_TAIL_LINES:]])


#: The private spelling this was promoted from, kept so the four call sites
#: below this line and any test reaching for `_tail` read the same function.
_tail = tail


def _header(title: str, record: EscalationRecord) -> str:
    return f"{title}\nepic: {record.epic_id}\nnode: {record.node_id}\n\n"


def _compose(header: str, body: str, footer: str) -> str:
    """Header + history + footer, clipped to what Telegram will accept.

    The header names the node and the footer states the consequence, so both
    survive intact and the history absorbs the clip — from the front, keeping the
    most recent attempts, which are the ones the decision turns on.
    """
    room = MESSAGE_LIMIT - len(header) - len(footer)
    if len(body) > room:
        keep = max(room - len(_HISTORY_TRUNCATED), 0)
        body = _HISTORY_TRUNCATED + (body[-keep:] if keep else "")

    # Last resort for a pathologically long id in the header: a rejected send is
    # an escalation nobody sees, and the truncated tail still names the node.
    return (header + body + footer)[:MESSAGE_LIMIT]


def _value(item: Any) -> str:
    """The wire spelling of an enum member — or of the string it arrived as.

    A value that crossed a Temporal payload boundary comes back as a plain
    string, and `f"{GateStatus.FAIL}"` renders as `GateStatus.FAIL` since 3.11.
    Both roads lead here.
    """
    return item.value if isinstance(item, Enum) else str(item)
