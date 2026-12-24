"""How big a diff is, how much the judge may be shown, and how much is too much.

Admission and complete judge evidence use independent named limits (225).
`diffcheck.check_output` refuses above the repository threshold; ordinary judge
assembly refuses above its separate diff-plus-gates allowance. Legacy direct
`prepare_diff` callers retain their explicit abridging default. All readers
weigh the same assembled diff, never only the raw patch. They cannot reach the
measurement through `factory/verify/judge.py`: that module is the component's
LLM edge and exactly one module in the component may import it (FR-009, enforced
by `tests/test_verification_sweep.py`). That fence is worth more than the
convenience of a shared constant, and it says something precise — *importing the
judge means you can spend money* — which a pure byte count has no business
weakening.

So the pure half lives here: named limits, unified-diff sections, complete
file listings and byte measurements. Nothing here talks to a model, reads a
credential or knows what a verdict is. The legacy abridgement record remains
available without granting ordinary scoring permission to elide evidence.

"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from factory.verify.models import DiffAbridgement, DiffFileSize, DiffSizeRefusal

#: Legacy default for direct `prepare_diff` and `abridgement` callers (R6).
#: Ordinary prompts instead carry complete evidence under JUDGE_EVIDENCE_LIMIT.
#: This historical 96 KiB value is not a model context-window declaration.
DIFF_INPUT_LIMIT = 96 * 1024

#: Preferred assembled change size for every repository. Larger admitted changes
#: carry an informational warning; this value never decides a refusal.
DIFF_PREFERRED_BYTES = 64 * 1024

#: Default assembled size above which a repository refuses a story unjudged.
#: This admission value has its own definition: changing the judge's input
#: limit must never change the undeclared repository ceiling. A manifest may
#: declare any positive integer independently of the judge's limit.
DIFF_REFUSAL_THRESHOLD = 96 * 1024

#: Independent ordinary judge allowance for the assembled diff and gate blocks.
#: Criteria, instructions and chat framing are measured separately for model fit.
JUDGE_EVIDENCE_LIMIT = 128 * 1024

#: How many of the diff's biggest files an oversize refusal names (045 FR-003).
#: Bounded because this list is quoted verbatim into the next attempt's prompt:
#: a committed session home is eighteen files, and naming every one of them
#: turns the actionable half of the feedback into a wall to read past. The
#: biggest few are what end the hunt.
OVERSIZE_FILES_NAMED = 5

_SECTION_SPLIT_RE = re.compile(r"(?m)^(?=diff --git )")
_FILE_HEADER_RE = re.compile(r"^diff --git a/(\S+) b/(\S+)")


@dataclass(frozen=True)
class DiffSection:
    """One file's slice of a unified diff, with its own stat line."""

    path: str | None
    text: str
    added: int
    removed: int

    @property
    def size(self) -> int:
        return len(self.text.encode("utf-8"))


def split_sections(diff_text: str) -> tuple[str, list[DiffSection]]:
    """Split a unified diff into its leading text and one section per file."""
    preamble = ""
    sections: list[DiffSection] = []

    for chunk in _SECTION_SPLIT_RE.split(diff_text):
        if not chunk:
            continue
        header = _FILE_HEADER_RE.match(chunk)
        if header is None:
            # Only the leading chunk can lack a `diff --git` header; git emits
            # nothing there, but a caller may have prefixed a summary.
            preamble += chunk
            continue
        sections.append(DiffSection(header.group(1), chunk, *count_changes(chunk)))

    return preamble, sections


def count_changes(text: str) -> tuple[int, int]:
    """`(added, removed)` content lines, ignoring the `---`/`+++` file headers."""
    added = removed = 0
    for line in text.splitlines():
        if line.startswith(("+++", "---")):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return added, removed


def file_listing(sections: Sequence[DiffSection]) -> str:
    """The always-complete file list and stat summary that heads the diff."""
    named = [section for section in sections if section.path]
    if not named:
        return ""
    lines = [f"Changed files ({len(named)}):"]
    lines += [
        f"  {section.path} | +{section.added} -{section.removed}" for section in named
    ]
    return "\n".join(lines) + "\n\n"


def assembled(diff_text: str) -> tuple[int, list[DiffSection]]:
    """What this diff would cost the judge's prompt, and what spent it.

    The one measurement both limits are compared against, and the reason it is
    a function rather than a line inside each of them: the refusal, the
    abridgement record and `prepare_diff` all weigh the *assembly* — the
    always-complete file listing, plus the preamble, plus every file's section —
    and two of them weighing something else would disagree exactly at the margin
    where one elides and the other calls the diff whole (092 trap 3).

    A diff with no `diff --git` header at all is one unnamed section, which is
    the reading `prepare_diff` gives it too, so the caps apply to it either way.
    """
    preamble, sections = split_sections(diff_text)
    if not sections:
        sections = [DiffSection(None, preamble, *count_changes(preamble))]
        preamble = ""

    whole = file_listing(sections) + preamble + "".join(s.text for s in sections)
    return len(whole.encode("utf-8")), sections


def abridgement(diff_text: str, *, limit: int = DIFF_INPUT_LIMIT) -> DiffAbridgement:
    """How much of `diff_text` the judge may be shown, recorded either way.

    A record and never `None`, because both outcomes are claims worth making:
    over the budget the judge rules on an abridgement and a PASS has to say so
    (092 FR-007), and under it the row states that the judge read the diff
    whole rather than leaving a reader to infer it from a missing field.
    Whether the abridger will actually cut anything is `total > budget`, the
    same comparison `prepare_diff` makes on the same bytes; nothing here calls
    it, because a measurement taken by running the thing being measured would
    make this record depend on the mechanism it describes.

    `limit` is the judge's attention budget and defaults to `DIFF_INPUT_LIMIT` —
    a property of the model, separate since 092 FR-001 from the refusal
    threshold `size_refusal` compares against. Spelled `limit` rather than
    `budget` for the reason `tests/test_final_sweep.py` enforces: this component
    may not speak enforcement vocabulary in code, because a module that can
    spell a cap is one line from sending one (D-021).
    """
    total, _sections = assembled(diff_text)
    return DiffAbridgement(total_bytes=total, limit_bytes=limit)


def size_refusal(
    diff_text: str, *, limit: int = DIFF_REFUSAL_THRESHOLD, base_sha: str | None = None,
) -> DiffSizeRefusal | None:
    """What `diff_text` would cost the judge, iff that is more than may be spent.

    `None` means this diff is small enough to be judged, which is the case the
    output check must leave untouched — an answer, not an omission. It does not
    mean evidence will fit the independent judge allowance: ordinary prompt
    assembly checks the complete diff-plus-gates separately. Anything else is
    the refusal `check_output`
    records instead of buying a completion it would then have to distrust
    (045 FR-003).

    `limit` is the *refusal threshold* and defaults to it; `prepare_diff` reads
    the attention budget. Two limits, one measurement: the bytes the judge's
    prompt actually carries — the always-complete file listing, plus the
    preamble, plus every file's section. That assembly is what `prepare_diff`
    compares against its own cap, so measuring the raw patch here would
    disagree with it at the margin — the one place a disagreement would matter,
    because it is where one of the two would elide and the other would call the
    diff whole.

    The per-file sizes come out of the same sections, which is what lets the
    refusal name what spent the budget rather than only the total: "your diff is
    2.1 MB" starts a hunt that "`.ergane/homes/chat.json` is 1.4 MB" ends.

    `base_sha` is the commit `diff_text` was read against. Text cannot say, so
    only a caller that knows passes it.
    """
    total, sections = assembled(diff_text)
    if total <= limit:
        return None

    return DiffSizeRefusal(
        total_bytes=total,
        limit_bytes=limit,
        largest_files=largest_files(sections),
        base_sha=base_sha,
    )


def largest_files(sections: Sequence[DiffSection]) -> list[DiffFileSize]:
    """Bounded contributors from the same sections used for assembled size."""
    named = sorted(
        (section for section in sections if section.path),
        key=lambda section: section.size,
        reverse=True,
    )
    return [
        DiffFileSize(path=section.path or "", size_bytes=section.size)
        for section in named[:OVERSIZE_FILES_NAMED]
    ]


def review_evidence_size(diff_text: str, gate_blocks: Sequence[str]) -> tuple[int, int]:
    """Assembled diff bytes and every formatted gate block plus its separator.

    The prompt joins each block with one newline. Both ordinary review and the
    separately admitted complete-input path use this same UTF-8 measurement.
    """
    total, _ = assembled(diff_text)
    gates = sum(len(block.encode("utf-8")) + 1 for block in gate_blocks)
    return total, gates


def complete_review_size(diff_text: str, gate_blocks: Sequence[str], grant) -> tuple[int, int]:
    """Measure the identical UTF-8 assembly and actual formatted gate blocks.

    This pure measurement grants no authority. Activities authenticate the
    operator record before calling it; the prompt applies it again just before
    transport. Refusal never invokes the ordinary lossy abridger.
    """
    from factory.verify.models import CompleteInputRefused
    total, gates = review_evidence_size(diff_text, gate_blocks)
    for name in ('output_bytes', 'review_bytes', 'provider_input_bytes'):
        if type(getattr(grant, name)) is not int or getattr(grant, name) <= 0:
            raise CompleteInputRefused(f"complete input malformed {name}")
    if total > grant.output_bytes or total + gates > grant.review_bytes:
        raise CompleteInputRefused(
            f"complete input capacity insufficient: output={total}/{grant.output_bytes}, "
            f"diff-plus-gates={total + gates}/{grant.review_bytes}", kind="INCOMPLETE_REVIEW_INPUT")
    return total, gates
