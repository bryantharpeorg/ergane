"""269-US1: a builder is told the ceiling, not a command.

The prompt that reaches an implementer used to carry a literal
`ergane check output` invocation. A builder has no such CLI: on Ergane it ran
its own unfinished copy, and on any other target there was nothing to run
(spec 269, "What happened"). This module pins the replacement: the prompt
states the base, the write scope and the ceiling the factory will measure
against, and says the factory measures natively after return.

The legacy path stays: a history recorded before this spec has no
`attempt-output-ceiling-v1` marker, so it renders today's prompt byte for
byte. `tests/test_prompt.py` and `tests/test_238_complete_review_input.py` are
that control, imported here and never edited.
"""

import json
import re
import subprocess
from dataclasses import asdict, replace
from pathlib import Path

import pytest

from factory.verify import diffbounds, factory_yaml
from factory.workgraph import worktree
from factory.workgraph.prompt import OutputCeiling
from factory.workgraph.workflow import EpicInput
from tests.test_238_complete_review_input import cell, dispatched_prompt
from tests.test_prompt import build, section_of

BASE = "a" * 40
SCOPE = "worktree"
LIMIT = 98304
GRANTED = 524288


# --- S1: a prompt given a ceiling ---------------------------------------------


def test_a_ceiling_renders_the_output_size_section_and_no_command() -> None:
    """S1: the size section states the facts and names no command to run."""
    prompted = build(
        output_ceiling=OutputCeiling(base_ref=BASE, write_scope=SCOPE, limit_bytes=LIMIT)
    )

    section = section_of(prompted, "## Output size")
    normalized = " ".join(section.split())

    # The three facts the factory will measure against.
    assert BASE in section
    assert SCOPE in section
    assert "98304" in section
    assert "96 KiB" in normalized

    # FR-003: the factory measures, and this measurement is the only one.
    assert "measures your assembled change itself" in normalized
    assert "the only one that counts" in normalized

    # FR-003: no CLI, and no hunting for one.
    assert "not given the factory's CLI" in normalized
    assert "must not look for one" in normalized
    assert "host cache" in normalized
    assert "deployment tree" in normalized
    assert "another checkout" in normalized
    assert "worktree's own copy" in normalized

    # D-062's quality rule survives the move.
    assert "Never remove a required test or negative control to make room" in normalized
    assert "ask the operator" in normalized

    # The section sits where the old one did.
    assert prompted.index("## Output size") < prompted.index(
        "## If you are blocked, ask the operator"
    )

    # No command anywhere in the prompt.
    assert "## Exact output preflight" not in prompted
    assert "ergane check output" not in prompted


def test_a_prompt_with_no_ceiling_and_no_command_is_todays_bytes() -> None:
    """S2: neither input renders exactly today's prompt, with no size section."""
    ordinary = build()

    assert "## Output size" not in ordinary
    assert "## Exact output preflight" not in ordinary
    assert "ergane check output" not in ordinary
    # Explicitly passing the new input as absent is the same input as today.
    assert build(output_ceiling=None) == ordinary
    # And today's command still renders when it is given.
    commanded = build(output_check_command="ergane check output . --base-ref " + BASE)
    assert "## Exact output preflight" in commanded
    assert "## Output size" not in commanded


# --- the estimate a builder can run -------------------------------------------


def _size_section(base: str) -> str:
    return section_of(
        build(output_ceiling=OutputCeiling(base, SCOPE, LIMIT)), "## Output size"
    )


def test_the_size_section_says_which_way_the_estimate_errs() -> None:
    """A builder that trims to the estimate is refused, so it is told it reads low."""
    normalized = " ".join(_size_section(BASE).split())

    assert "always reads low" in normalized
    assert "fair estimate" not in normalized
    # The large error first, with its remedy; then the small one.
    assert "Commit your work first" in normalized
    assert "untracked files" in normalized
    assert "adds a list of changed files" in normalized
    assert "room" in normalized


def test_the_command_in_the_prompt_reads_below_the_factorys_measurement(
    tmp_path: Path,
) -> None:
    """The claim above, measured: the prompt's own command against the real check."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
            cwd=tmp_path, check=True, capture_output=True, text=True,
        ).stdout.strip()

    git("init", "-q")
    (tmp_path / "loans.py").write_text("LOANS = 0\n")
    git("add", "-A")
    git("commit", "-q", "-m", "base")
    base = git("rev-parse", "HEAD")

    command = re.search(r"`(git diff [^`]* \| wc -c)`", _size_section(base))
    assert command, "the size section names no command to estimate with"

    def estimate_and_measurement() -> tuple[int, int]:
        ran = subprocess.run(
            ["bash", "-c", command.group(1)],
            cwd=tmp_path, check=True, capture_output=True, text=True,
        )
        measured, _ = diffbounds.assembled(worktree.diff(tmp_path, base_ref=base))
        return int(ran.stdout), measured

    (tmp_path / "loans.py").write_text("LOANS = 1\n")
    new_file = "".join(f"line {n}\n" for n in range(500))
    (tmp_path / "returns.py").write_text(new_file)

    # Not committed: the new file is missing from the estimate altogether.
    estimate, measured = estimate_and_measurement()
    assert measured - estimate > len(new_file)

    # Committed: what is left is the factory's list of changed files.
    git("add", "-A")
    git("commit", "-q", "-m", "work")
    estimate, measured = estimate_and_measurement()
    assert 0 < measured - estimate < 1024


# --- S4 and S5: the real workflow's markers -----------------------------------


def _request(cell, monkeypatch, *, ordinary=LIMIT, granted=None):
    """An epic request over the fixture cell, with or without an admitted grant."""
    frozen = None
    if granted is not None:
        cell.grant = replace(cell.grant, output_bytes=granted)
        cell.path.write_text(json.dumps(asdict(cell.grant)))
        frozen = factory_yaml.load_complete_input_grant(
            cell.path,
            cell.graph,
            workflow_id=cell.grant.workflow_id,
            worker_revision=cell.grant.worker_revision,
        )
    request = EpicInput(
        cell.graph,
        "",
        complete_input=frozen,
        diff_refusal_bytes=ordinary,
        builder_requirements={"diff_bound": ordinary},
    )
    return request


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
async def test_the_new_marker_renders_the_ceiling_on_node_and_recovery(
    cell, monkeypatch, recovery
) -> None:
    """S4: under the new marker the prompt states the ceiling, granted or not."""
    request = _request(cell, monkeypatch, ordinary=LIMIT, granted=GRANTED)
    prompt, patch_calls = await dispatched_prompt(
        cell,
        monkeypatch,
        request,
        recovery=recovery,
        patches={"attempt-output-ceiling-v1"},
    )

    section = section_of(prompt, "## Output size")
    # The grant is not admitted under its marker, so the ordinary refusal bytes
    # are the ceiling — the same value the old command would have carried.
    assert "98304" in section
    assert "96 KiB" in section
    assert cell.base in section
    assert "worktree" in section
    assert "ergane check output" not in prompt
    assert "## Exact output preflight" not in prompt
    # The new marker is the one consulted; the legacy one never was.
    assert "attempt-output-ceiling-v1" in patch_calls
    assert "attempt-output-preflight-v1" not in patch_calls


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
async def test_a_granted_output_bytes_is_the_ceiling_under_the_new_marker(
    cell, monkeypatch, recovery
) -> None:
    """S4: a granted complete input's output bytes are the stated ceiling."""
    request = _request(cell, monkeypatch, ordinary=LIMIT, granted=GRANTED)
    prompt, _ = await dispatched_prompt(
        cell,
        monkeypatch,
        request,
        recovery=recovery,
        patches={"attempt-output-ceiling-v1", "attempt-granted-output-preflight-v1"},
    )

    section = section_of(prompt, "## Output size")
    assert "524288" in section
    assert "98304" not in section
    assert "ergane check output" not in prompt


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
async def test_a_history_without_the_new_marker_keeps_todays_command(
    cell, monkeypatch, recovery
) -> None:
    """S5: the legacy marker still renders today's preflight section verbatim."""
    request = _request(cell, monkeypatch, ordinary=LIMIT)
    prompt, patch_calls = await dispatched_prompt(
        cell,
        monkeypatch,
        request,
        recovery=recovery,
        patches={"attempt-output-preflight-v1"},
    )

    assert "## Output size" not in prompt
    assert "## Exact output preflight" in prompt
    assert (
        "ergane check output . --base-ref "
        + cell.base
        + " --write-scope worktree --diff-size-limit 98304"
    ) in prompt
    assert "attempt-output-ceiling-v1" in patch_calls
    assert "attempt-output-preflight-v1" in patch_calls
