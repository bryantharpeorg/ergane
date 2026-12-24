"""One number, one decision: `docs/decisions.md` cannot take the same id twice.

An entry is superseded by its number and cited by its number, so a number that
names two entries can be neither superseded nor cited without guessing. It has
happened four times. Those entries are landed and never edited, so they are the
only repeats allowed here, and D-125 says which entry each citation means.

The merge queue builds the merged tree, so this also catches two pull requests
that each took the same number.
"""

from __future__ import annotations

import re
from collections import Counter

import pytest

from tests.page_holds_true import REPO_ROOT

DECISIONS = (REPO_ROOT / "docs" / "decisions.md").read_text(encoding="utf-8")
_HEADING = re.compile(r"^## D-(\d+)\b(.*)$", re.MULTILINE)

#: The numbers that already named two entries when this test was written.
LANDED_TWICE = frozenset({36, 37, 45, 46})


def refuse_a_repeated_number(log: str) -> None:
    """Fail when a decision number outside the four landed repeats is used twice."""
    counts = Counter(int(number) for number, _ in _HEADING.findall(log))
    assert counts, "no `## D-NNN` heading was found; the check read nothing"
    repeated = sorted(number for number, uses in counts.items() if uses > 1)
    new = [f"D-{number:03}" for number in repeated if number not in LANDED_TWICE]
    highest = max(counts)
    assert not new, (
        f"{', '.join(new)} already names another decision in docs/decisions.md. The "
        f"highest number in use is D-{highest:03}: take D-{highest + 1:03}, or the one "
        "above it if an open draft already claims that."
    )


def test_every_decision_number_names_one_entry() -> None:
    refuse_a_repeated_number(DECISIONS)


def test_a_repeated_number_is_refused_and_the_highest_one_is_named() -> None:
    log = "## D-060 · One (decided)\n\n## D-077 · Two (decided)\n\n## D-060 · Three (decided)\n"
    with pytest.raises(AssertionError) as refusal:
        refuse_a_repeated_number(log)
    assert "D-060" in str(refusal.value)
    assert "D-078" in str(refusal.value)


def test_the_landed_repeats_are_exactly_the_four_that_happened() -> None:
    """An entry here that is not in the log, or a third use, would be a free pass."""
    counts = Counter(int(number) for number, _ in _HEADING.findall(DECISIONS))
    assert {number: counts[number] for number in LANDED_TWICE} == dict.fromkeys(LANDED_TWICE, 2)


def test_d125_says_which_entry_each_repeated_number_means() -> None:
    entry = DECISIONS.partition("\n## D-125 ·")[2].partition("\n## D-")[0]
    assert entry, "docs/decisions.md has no D-125 entry"
    entry = " ".join(entry.split())
    titles = [
        rest.strip(" ·").removesuffix(" (decided)")
        for number, rest in _HEADING.findall(DECISIONS)
        if int(number) in LANDED_TWICE
    ]
    assert len(titles) == 8
    missing = [title for title in titles if title not in entry]
    assert not missing, f"D-125 does not name these entries: {missing}"
