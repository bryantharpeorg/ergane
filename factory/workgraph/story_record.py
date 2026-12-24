"""Where a plan's Refinement Record sits, and the one narrowing of it (D-084).

An attempt is handed the plan whole, byte for byte, except for one cut: its
`## Refinement Record` carries only the node's own story's entry, so a
many-story epic does not pay for every sibling's review metadata on every
attempt. The cut is made on the author's own lines — kept lines are never
re-serialized, reordered, re-indented or summarized, because a record that
`yaml.safe_dump` would parse equal still loses its comments and its quoting.
The parse is only the check that the cut is the projection it claims to be.

This module is a leaf by design. `factory.spec` imports `factory.workgraph.preflight`
eagerly, and the prompt module sits beneath that, so anything the prompt needs
from here may import the standard library, `yaml` and `factory.verify.criteria`
and nothing under `factory.spec` — `factory.spec.refinement` imports the fence
scan from here, never the other way round.
"""

from __future__ import annotations

import re
from typing import Any

import yaml

from factory.verify.criteria import HEADER_RE, mask_fences

SECTION_HEADING = "## Refinement Record"

#: The `stories` key of a block mapping: nothing after its colon but a comment.
_STORIES_LINE_RE = re.compile(r"^stories:[ \t]*(#.*)?$")


def record_span(plan_text: str) -> tuple[int, int]:
    """The record's lines: `plan_text.splitlines()[start:end]`, between its fences.

    `start` is the line after the opening fence and `end` is the closing fence's
    own line. Raises `LookupError` when the plan has no record section and
    `ValueError` for a section the record cannot be read from: more than one,
    a fence never closed, a fence count other than one, or a label other than
    `yaml`/`yml`.
    """
    lines = plan_text.splitlines()
    in_code = mask_fences(lines)
    headings = [
        index
        for index, line in enumerate(lines)
        if not in_code[index] and line.strip() == SECTION_HEADING
    ]
    if len(headings) > 1:
        raise ValueError("plan contains more than one '## Refinement Record' section")
    if not headings:
        raise LookupError("plan has no refinement record")

    start = headings[0]
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if in_code[index]:
            continue
        match = HEADER_RE.match(lines[index])
        if match and len(match.group(1)) <= 2:
            end = index
            break

    fences: list[tuple[str, int, int]] = []
    fence_width = 0
    label = ""
    body_start = 0
    for index in range(start, end):
        stripped = lines[index].lstrip()
        if not fence_width:
            if not stripped.startswith("```"):
                continue
            fence_width = len(stripped) - len(stripped.lstrip("`"))
            label = stripped[fence_width:].strip()
            body_start = index + 1
        elif stripped.startswith("`" * fence_width) and stripped.strip() == "`" * fence_width:
            fences.append((label, body_start, index))
            fence_width = 0
    if fence_width:
        raise ValueError("refinement record fence is not closed")
    if len(fences) != 1:
        raise ValueError(
            f"plan contains {len(fences)} fenced refinement record blocks; exactly one is required"
        )
    label, body_start, body_end = fences[0]
    if label.lower() not in {"yaml", "yml"}:
        raise ValueError("refinement record fence must be labelled yaml")
    return body_start, body_end


def _load(lines: list[str]) -> Any:
    try:
        return yaml.safe_load("\n".join(lines))
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error


def declared_writes(plan_text: str, story_key: str) -> list[str] | None:
    """The files the plan's record says `story_key` writes, or None if it does not say.

    None covers a plan with no record, a record that cannot be read and a story
    it has no entry for. Whoever refuses a bad record does it before dispatch;
    this reads one for advice, and a guess would be worse than no advice.
    """
    try:
        start, end = record_span(plan_text)
        record = _load(plan_text.splitlines()[start:end])
    except (LookupError, ValueError):
        return None
    stories = record.get("stories") if isinstance(record, dict) else None
    story = stories.get(story_key) if isinstance(stories, dict) else None
    writes = story.get("writes") if isinstance(story, dict) else None
    if not isinstance(writes, list) or not all(isinstance(path, str) for path in writes):
        return None
    return writes


def _kept_lines(lines: list[str], story_key: str) -> list[int]:
    """Indices of the record's lines that survive the cut to `story_key`'s entry."""
    heads = [index for index, line in enumerate(lines) if line.startswith("stories:")]
    if len(heads) != 1 or not _STORIES_LINE_RE.match(lines[heads[0]]):
        raise ValueError(
            "`stories` must be a block mapping with one entry per story, "
            "written on a line of its own"
        )
    head = heads[0]
    body_end = next(
        (
            index
            for index in range(head + 1, len(lines))
            if lines[index].strip()
            and lines[index][0] not in " \t#"
        ),
        len(lines),
    )

    indent: int | None = None
    entries: list[tuple[str, int]] = []
    for index in range(head + 1, body_end):
        text = lines[index].lstrip(" ")
        if not text.strip() or text.startswith("#"):
            continue
        width = len(lines[index]) - len(text)
        if indent is None:
            indent = width
        if width == indent:
            entries.append((text.split(":", 1)[0].strip(" '\""), index))
    if not entries:
        raise ValueError("`stories` holds no entry written as a block mapping")

    kept = list(range(entries[0][1]))
    for position, (key, at) in enumerate(entries):
        stop = entries[position + 1][1] if position + 1 < len(entries) else body_end
        if key == story_key:
            kept.extend(range(at, stop))
    kept.extend(range(body_end, len(lines)))
    return kept


def narrow_to_story(plan_text: str, story_key: str) -> str:
    """`plan_text` with its record cut to `story_key`'s entry, or unchanged.

    A plan with no record section is returned as it came. Every other refusal is
    a `ValueError` naming what was wrong, and never a fall back to the whole
    record: no entry for `story_key`, YAML that does not parse, a `stories` that
    is not a block mapping, or a cut that does not re-parse to the full record
    with `stories` reduced to the one entry. Bytes outside the removed lines,
    line endings included, are the plan's own.
    """
    try:
        start, end = record_span(plan_text)
    except LookupError:
        return plan_text

    lines = plan_text.splitlines()[start:end]
    record = _load(lines)
    if not isinstance(record, dict):
        raise ValueError("the record is not a mapping")
    stories = record.get("stories")
    if not isinstance(stories, dict):
        raise ValueError("the record's `stories` is not a mapping")
    if story_key not in stories:
        raise ValueError(f"it has no entry for {story_key}")

    kept = _kept_lines(lines, story_key)
    if _load([lines[index] for index in kept]) != {
        **record,
        "stories": {story_key: stories[story_key]},
    }:
        raise ValueError(
            f"the record does not cut cleanly at {story_key}'s entry; write "
            "`stories` as a block mapping with one entry per story"
        )
    if len(kept) == len(lines):
        return plan_text

    raw = plan_text.splitlines(keepends=True)
    return "".join(raw[:start] + [raw[start + index] for index in kept] + raw[end:])
