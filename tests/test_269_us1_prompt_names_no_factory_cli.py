"""269 US1: builders receive measurement facts without a factory command."""

import hashlib

import pytest

from factory.workgraph.prompt import OutputCeiling
from tests.test_238_complete_review_input import (
    EpicInput,
    cell,
    dispatched_prompt,
    factory_yaml,
)
from tests.test_prompt import build, section_of


CEILING_MARKER = "attempt-output-ceiling-v1"
PREFLIGHT_MARKER = "attempt-output-preflight-v1"
GRANTED_MARKER = "attempt-granted-output-preflight-v1"


def test_output_ceiling_states_facts_without_a_factory_command():
    prompt = build(output_ceiling=OutputCeiling("a" * 40, "worktree", 98304))
    section = section_of(prompt, "## Output size")
    assert "a" * 40 in section
    assert "worktree" in section
    assert "98304" in section
    assert "96 KiB" in section
    for phrase in (
        "measures your assembled change itself",
        "After you return",
        "the only one that counts",
        "not given the factory's CLI",
        "must not\nlook for one",
        "`PATH`",
        "host cache",
        "deployment tree",
        "another\ncheckout",
        "this worktree's own\ncopy",
        "Never remove a required test or\nnegative control to make room",
        "fit comfortably",
        "ask the operator (below) rather than trimming",
    ):
        assert phrase in section
    assert (
        prompt.index("## What does not survive to gate time")
        < prompt.index("## Output size")
        < prompt.index("## If you are blocked, ask the operator")
    )
    assert "## Exact output preflight" not in prompt
    assert "ergane check output" not in prompt


def test_neither_input_preserves_the_original_prompt_bytes():
    prompt = build()
    # Captured before production changes, using the unedited fixture builder.
    assert hashlib.sha256(prompt.encode()).hexdigest() == (
        "4a023e78fbe3d6bfe6ad120d349c0965a8d040962027c823c9f7d7d6aaf27c49"
    )
    assert "## Output size" not in prompt
    assert "## Exact output preflight" not in prompt
    assert "ergane check output" not in prompt


def test_ceiling_takes_precedence_over_a_legacy_command():
    prompt = build(
        output_ceiling=OutputCeiling("a" * 40, "worktree", 98304),
        output_check_command="ergane check output legacy-command",
    )
    assert prompt == build(output_ceiling=OutputCeiling("a" * 40, "worktree", 98304))


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
@pytest.mark.parametrize(
    "ordinary,granted,patches,expected",
    [
        (98304, False, {CEILING_MARKER}, 98304),
        (32768, False, {CEILING_MARKER}, 32768),
        (98304, True, {CEILING_MARKER, GRANTED_MARKER}, 524288),
        (98304, True, {CEILING_MARKER}, 98304),
        (98304, True, {CEILING_MARKER, PREFLIGHT_MARKER, GRANTED_MARKER}, 524288),
    ],
    ids=["ordinary", "declared-ordinary", "granted", "grant-marker-absent", "both-markers"],
)
async def test_production_attempt_uses_its_frozen_ceiling(
    cell, monkeypatch, recovery, ordinary, granted, patches, expected
):
    frozen = None
    if granted:
        frozen = factory_yaml.load_complete_input_grant(
            cell.path,
            cell.graph,
            workflow_id=cell.grant.workflow_id,
            worker_revision=cell.grant.worker_revision,
        )
    request = EpicInput(
        cell.graph, "", complete_input=frozen, diff_refusal_bytes=ordinary,
        builder_requirements={"diff_bound": ordinary},
    )
    prompt, patch_calls = await dispatched_prompt(
        cell, monkeypatch, request, recovery=recovery, patches=patches
    )
    section = section_of(prompt, "## Output size")
    assert f"base `{cell.base}`" in section
    assert "write scope `worktree`" in section
    assert f"{expected} bytes\n({expected // 1024} KiB)" in section
    assert prompt.count("## Output size") == 1
    assert "## Exact output preflight" not in prompt
    assert "ergane check output" not in prompt
    assert ("## Landing rejection" in prompt) == recovery
    # A new run records the new marker first, never the legacy one.
    output_markers = [name for name in patch_calls if name in {
        CEILING_MARKER, PREFLIGHT_MARKER, GRANTED_MARKER,
    }]
    assert output_markers == [CEILING_MARKER] + ([GRANTED_MARKER] if granted else [])


@pytest.mark.parametrize("recovery", [False, True], ids=["node", "recovery"])
@pytest.mark.parametrize("legacy_command", [False, True], ids=["no-command", "command"])
async def test_legacy_production_prompt_keeps_original_bytes(
    cell, monkeypatch, recovery, legacy_command
):
    frozen = factory_yaml.load_complete_input_grant(
        cell.path, cell.graph, workflow_id=cell.grant.workflow_id,
        worker_revision=cell.grant.worker_revision,
    )
    request = EpicInput(
        cell.graph, "", complete_input=frozen,
        builder_requirements={"diff_bound": 98304},
    )
    patches = {PREFLIGHT_MARKER, GRANTED_MARKER} if legacy_command else set()
    prompt, patch_calls = await dispatched_prompt(
        cell, monkeypatch, request, recovery=recovery, patches=patches
    )
    assert "## Output size" not in prompt
    output_markers = [name for name in patch_calls if name in {
        CEILING_MARKER, PREFLIGHT_MARKER, GRANTED_MARKER,
    }]
    assert output_markers == [CEILING_MARKER, PREFLIGHT_MARKER] + (
        [GRANTED_MARKER] if legacy_command else []
    )
    if legacy_command:
        command = (
            f"ergane check output . --base-ref {cell.base} "
            "--write-scope worktree --diff-size-limit 524288"
        )
        # Original section captured verbatim; also covered by the unedited 238 cases.
        expected = f"""## Exact output preflight

Run the factory's exact read-only output-size and hygiene check before the
complete declared handoff gates, and run it again immediately before return:

```bash
{command}
```

Do not substitute a raw `git diff`, change its pinned inputs, drop required
tests or negative controls, or raise the ceiling to make it pass. A refusal is
feedback to reopen the story's decomposition or correct its measurement. Keep
full logs outside the judged patch and remove only duplicated scaffolding or
verbose committed evidence that is not part of the required behavior."""
        assert section_of(prompt, "## Exact output preflight").rstrip() == expected
    else:
        assert "## Exact output preflight" not in prompt
        assert "ergane check output" not in prompt
