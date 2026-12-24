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

One kind of evidence is left out, and only where the repository says so: the
contents of a file it declares machine-written (`generated_paths`, D-139).
`elide_generated` takes them out of the patch itself, before anything weighs or
reads it, so the size check and the judge cannot disagree about what was left.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Sequence

from factory.verify.evidence_bounds import first_named
from factory.verify.models import (
    DiffAbridgement,
    DiffFileSize,
    DiffSizeRefusal,
    GeneratedFiles,
)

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

#: The same line, read to its end. A file's name may hold a space, so a match that
#: stops early could take `x.lock b/x.lock evil.py` for `x.lock`.
_WHOLE_FILE_HEADER_RE = re.compile(r"diff --git a/(\S+) b/(\S+)\n")

#: What stands in for a generated file's changes. Git puts a character of its own
#: before every line of a file, and `worktree.diff` puts it before every line it
#: makes out of one, so nothing a node writes can look like this.
_ELIDED = "[generated file: {added} lines added, {removed} removed, {size} bytes not shown]"
_ELIDED_RE = re.compile(
    r"(?m)^\[generated file: (\d+) lines added, (\d+) removed, (\d+) bytes not shown\]$"
)


@dataclass(frozen=True)
class DiffSection:
    """One file's slice of a unified diff, with its own stat line.

    `not_shown` is how many bytes of a generated file's changes `text` no longer
    holds. The line counts are the real ones either way.
    """

    path: str | None
    text: str
    added: int
    removed: int
    not_shown: int = 0

    @property
    def size(self) -> int:
        return len(self.text.encode("utf-8"))


def elide_generated(diff_text: str, generated_paths: Sequence[str]) -> str:
    """`diff_text` with the changes of each generated file cut down to one line.

    Git's own header stays, so a new, deleted, renamed or re-moded file still says
    so, and its `index` line still names the contents by hash. A renamed file is
    generated only when both of its names are: otherwise a node could move code
    out of sight. A name git has to quote is not matched, and is shown whole.

    `diff_text` must be git's own text, where git's character starts every line a
    node wrote. Turning a bare carriage return into a new line breaks that, unless
    the character is put there again, as `worktree.diff` does.
    """
    if not generated_paths:
        return diff_text
    return "".join(
        _without_changes(chunk) if _is_generated(chunk, generated_paths) else chunk
        for chunk in _SECTION_SPLIT_RE.split(diff_text)
    )


def _is_generated(chunk: str, generated_paths: Sequence[str]) -> bool:
    header = _WHOLE_FILE_HEADER_RE.match(chunk)
    return header is not None and all(
        any(_path_matches(name.split("/"), glob.split("/")) for glob in generated_paths)
        for name in header.groups()
    )


def _path_matches(path: list[str], glob: list[str]) -> bool:
    """Whether the whole path matches, where only `**` crosses a directory.

    A node chooses how deep its paths go, so this follows every place in the pattern
    that could come next, one directory at a time, and never recurses.
    """

    def reached(places: set[int]) -> set[int]:
        for place, part in enumerate(glob):
            if part == "**" and place in places:
                places.add(place + 1)
        return places

    places = reached({0})
    for name in path:
        places = reached(
            {
                place if glob[place] == "**" else place + 1
                for place in places
                if place < len(glob)
                and (glob[place] == "**" or fnmatchcase(name, glob[place]))
            }
        )
    return len(glob) in places


def _without_changes(section: str) -> str:
    header, hunk, changes = section.partition("\n@@ ")
    if not hunk:
        # A pure rename, a mode change or a binary file: git sent no contents.
        return section
    added, removed = count_changes(section)
    size = len(changes.encode("utf-8")) + len("@@ ")
    return f"{header}\n{_ELIDED.format(added=added, removed=removed, size=size)}\n"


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
        # Only before the first hunk, where no line is a node's.
        elided = _ELIDED_RE.search(chunk.partition("\n@@ ")[0])
        counts = map(int, elided.groups()) if elided else count_changes(chunk)
        sections.append(DiffSection(header.group(1), chunk, *counts))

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
        f"  {section.path} | +{section.added} -{section.removed}"
        + (f" (generated: {section.not_shown} bytes not shown)" if section.not_shown else "")
        for section in named
    ]
    return "\n".join(lines) + "\n\n"


def generated_files(sections: Sequence[DiffSection]) -> GeneratedFiles | None:
    """What `elide_generated` left out of these sections, or None when nothing was."""
    left_out = sorted(
        (section for section in sections if section.not_shown),
        key=lambda section: section.not_shown,
        reverse=True,
    )
    if not left_out:
        return None
    return GeneratedFiles(
        files=len(left_out),
        total_bytes=sum(section.not_shown for section in left_out),
        largest_files=[
            DiffFileSize(path=section.path or "", size_bytes=section.not_shown)
            for section in first_named(left_out, lambda section: section.path or "")
        ],
    )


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
    """Bounded contributors from the same sections used for assembled size.

    A generated file is never one: its changes were not counted.
    """
    named = sorted(
        (section for section in sections if section.path and not section.not_shown),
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
