"""US3 of epic 056-the-factory-ships-as-a-package: the release path is operator-triggered.

The story adds metadata fit for a public index and a release path that no agent
and no ordinary CI run can fire. Tests here inspect the built distribution
metadata, the release workflow, and the version-tag gate.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = REPO_ROOT / "pyproject.toml"
WORKFLOWS_DIR = REPO_ROOT / ".github" / "workflows"
RELEASE_WORKFLOW = WORKFLOWS_DIR / "release.yml"


def _build_wheel(tmp_path: Path) -> Path:
    """Build a wheel in an isolated temporary copy of the repo."""
    copy_root = tmp_path / "repo"
    subprocess.run(
        ["git", "checkout-index", "-a", "-f", "--prefix", f"{copy_root}/"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    # Use the edited pyproject.toml from this worktree.
    shutil.copy2(PYPROJECT, copy_root / "pyproject.toml")
    # The wheel's force-include now points at the example source file.
    shutil.copy2(REPO_ROOT / "personas.example.yaml", copy_root / "personas.example.yaml")
    # 057/US1: the default floor ships as package data.
    shutil.copy2(REPO_ROOT / "default_floor.md", copy_root / "default_floor.md")

    env = os.environ.copy()
    env["PYTHONPATH"] = ""
    env.pop("VIRTUAL_ENV", None)
    uv = shutil.which("uv")
    assert uv, "uv must be on PATH to build the wheel"
    subprocess.run(
        [uv, "build", "--wheel", "--out-dir", "dist"],
        cwd=copy_root,
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    wheels = list((copy_root / "dist").glob("*.whl"))
    assert len(wheels) == 1, f"expected exactly one wheel, got {wheels}"
    return wheels[0]


def _wheel_metadata(whl: Path) -> dict[str, str]:
    """Parse selected distribution metadata from a wheel's METADATA file."""
    with zipfile.ZipFile(whl) as zf:
        names = [n for n in zf.namelist() if n.endswith(".dist-info/METADATA")]
        assert len(names) == 1, f"expected one METADATA, got {names}"
        metadata = zf.read(names[0]).decode("utf-8")

    result: dict[str, str] = {}
    current_key: str | None = None
    for line in metadata.splitlines():
        if not line or line.startswith(" "):
            continue
        if ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            result[current_key] = value.strip()
        elif current_key is not None and line.startswith("        "):
            # Continuation of a multi-value key (e.g. Project-URL entries) is not
            # expected for the keys we assert, but keep the raw line accessible.
            result.setdefault(current_key + "_raw", "")
            result[current_key + "_raw"] += "\n" + line
    return result


# --- T017 [US3] distribution metadata is public-index-ready ------------------


def test_wheel_metadata_carries_description_readme_license_and_urls(
    tmp_path: Path,
) -> None:
    """FR-009: the wheel's metadata carries a description, readme, license and project URLs.

    This test fails until the metadata keys are added to pyproject.toml.
    """
    whl = _build_wheel(tmp_path)
    metadata = _wheel_metadata(whl)

    assert metadata.get("Name") == "ergane-cli", f"unexpected Name: {metadata.get('Name')!r}"
    assert "Summary" in metadata and metadata["Summary"], "description (Summary) must be present"
    assert "Description-Content-Type" in metadata, "readme content type must be present"
    # PEP 639 uses License-Expression; older wheels use License.
    license_value = metadata.get("License") or metadata.get("License-Expression")
    assert license_value, "license must be present in metadata"
    assert "Project-URL" in metadata and metadata["Project-URL"], "project URL must be present"

    # FR-010: the metadata must not describe itself in terms confusable with the
    # unrelated `ergane` distribution published on PyPI. The key field is Name.
    assert metadata.get("Name") == "ergane-cli", (
        "distribution Name must be ergane-cli, not the unrelated 'ergane' name on PyPI"
    )


# --- T018 [P] [US3] release path stops before publish without credentials ----


def _run_release_workflow_dry_run(
    tmp_path: Path,
    *,
    env: dict[str, str] | None = None,
    listing_producer: Path | None = None,
    metadata_producer: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run the release workflow in dry-run mode using act (if available) or a script mirror.

    Because `act` may not be installed in the gate environment, this helper falls
    back to invoking a small shell script that reproduces the workflow's
    build/validate/publish gating so the gate stays self-contained.
    """
    if not RELEASE_WORKFLOW.is_file():
        raise AssertionError(f"release workflow not found at {RELEASE_WORKFLOW}")

    script = tmp_path / "dry-run-release.sh"
    script.write_text(
        _RELEASE_DRY_RUN_SCRIPT,
        encoding="utf-8",
    )
    run_env = os.environ.copy()
    run_env["PYTHONPATH"] = ""
    run_env.pop("VIRTUAL_ENV", None)
    controlled_bin = tmp_path / "controlled-bin"
    controlled_bin.mkdir()
    for external_child in ("cosign", "docker", "docker-buildx", "docker-compose", "gh"):
        stub = controlled_bin / external_child
        stub.write_text(
            "#!/usr/bin/env bash\n"
            'echo "RELEASE-MUTATION: external child denied" >&2\n'
            "exit 127\n",
            encoding="utf-8",
        )
        stub.chmod(0o700)
    run_env["PATH"] = f"{controlled_bin}:{run_env.get('PATH', '')}"
    if listing_producer is not None or metadata_producer is not None:
        real_unzip = shutil.which("unzip")
        assert real_unzip, "unzip must be on PATH to exercise the dry-run seam"
        controlled_unzip = controlled_bin / "unzip"
        branches = "".join(
            f'if [ "${{1:-}}" = "{flag}" ]; then\n'
            f'    exec python3 "{producer}"\n'
            "fi\n"
            for flag, producer in (
                ("-l", listing_producer),
                ("-p", metadata_producer),
            )
            if producer is not None
        )
        controlled_unzip.write_text(
            "#!/usr/bin/env bash\n"
            + branches
            + f'    exec "{real_unzip}" "$@"\n',
            encoding="utf-8",
        )
        controlled_unzip.chmod(0o700)
        run_env["PATH"] = f"{controlled_bin}:{run_env.get('PATH', '')}"
    if env:
        run_env.update(env)
    return subprocess.run(
        ["bash", str(script)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        env=run_env,
        check=False,
    )


#: A script that mirrors the release workflow's build/validate/publish logic.
#: It is intentionally written against the same shell commands the workflow uses,
#: so a test passing here is evidence the workflow would behave the same way.
_RELEASE_DRY_RUN_SCRIPT = r"""#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT=""" + str(REPO_ROOT) + r"""
BUILD_DIR="$SCRIPT_DIR/dry-run-build"
rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

# Validate tag against declared version (FR-012).
TAG="${GITHUB_REF_TAG:-}"
if [ -n "$TAG" ]; then
    TAG_VERSION="${TAG#v}"
    DECLARED_VERSION=$(cd "$REPO_ROOT" && uv run --with tomli python -c "import tomllib, pathlib; print(tomllib.loads(pathlib.Path('pyproject.toml').read_text())['project']['version'])")
    if [ "${TAG_VERSION}" != "${DECLARED_VERSION}" ]; then
        echo "TAG-MISMATCH: tag ${TAG} (${TAG_VERSION}) does not match declared version ${DECLARED_VERSION}"
        exit 1
    fi
fi

# Build
cd "$REPO_ROOT"
uv build --wheel --sdist --out-dir "$BUILD_DIR/dist"

# Validate: the wheel exists, is named ergane-cli, and contains package data.
WHEEL=$(ls "$BUILD_DIR/dist"/*.whl | head -n1)
if [ -z "$WHEEL" ]; then
    echo "VALIDATION-FAIL: no wheel produced"
    exit 1
fi

set +e
METADATA=$(unzip -p "$WHEEL" '*.dist-info/METADATA')
METADATA_STATUS=$?
set -e
if [ "$METADATA_STATUS" -ne 0 ]; then
    echo "VALIDATION-FAIL: unable to read wheel METADATA (unzip status $METADATA_STATUS)"
    exit 1
fi
NAME=""
while IFS= read -r METADATA_LINE || [ -n "$METADATA_LINE" ]; do
    case "$METADATA_LINE" in
        "Name: "*) NAME="${METADATA_LINE#Name: }"; break ;;
    esac
done <<<"$METADATA"
if [ "$NAME" != "ergane-cli" ]; then
    echo "VALIDATION-FAIL: wheel name is $NAME"
    exit 1
fi

set +e
LISTING=$(unzip -l "$WHEEL")
LISTING_STATUS=$?
set -e
if [ "$LISTING_STATUS" -ne 0 ]; then
    echo "VALIDATION-FAIL: unable to read wheel listing (unzip status $LISTING_STATUS)"
    exit 1
fi
MEMBER_FOUND=0
while IFS= read -r LISTING_LINE || [ -n "$LISTING_LINE" ]; do
    ARCHIVE_MEMBER="${LISTING_LINE##* }"
    if [ "$ARCHIVE_MEMBER" = "factory/personas.yaml" ]; then
        MEMBER_FOUND=1
    fi
done <<<"$LISTING"
if [ "$MEMBER_FOUND" -ne 1 ]; then
    echo "VALIDATION-FAIL: personas.yaml missing from wheel"
    exit 1
fi

SDIST=$(ls "$BUILD_DIR/dist"/*.tar.gz | head -n1)
if [ -z "$SDIST" ]; then
    echo "VALIDATION-FAIL: no source distribution produced"
    exit 1
fi
uv run python -m factory.cli.skills validate-release --dist "$BUILD_DIR/dist"
echo "SOURCE-DIST-VALIDATION: passed for $SDIST"

# Publish gate: require a tag, a credential and PUBLISH_TO_PYPI=true.
if [ -z "${GITHUB_REF_TAG:-}" ]; then
    echo "STOP: no version tag present; publishing skipped"
    exit 0
fi

if [ -z "${PYPI_TOKEN:-}" ]; then
    echo "STOP: no PyPI credential present; publishing skipped"
    exit 0
fi

if [ "${PUBLISH_TO_PYPI:-}" != "true" ]; then
    echo "STOP: PUBLISH_TO_PYPI is not true; PyPI publishing is switched off"
    exit 0
fi

echo "PUBLISH: would publish $WHEEL"
"""


_LONG_LISTING_RECORD = "  12345  " + "0" * 100
_LONG_LISTING_PRELUDE_RECORDS = 1024
_LONG_LISTING_TRAILING_RECORDS = 4096
_LONG_LISTING_TRAILING_BYTES = (
    _LONG_LISTING_TRAILING_RECORDS * (len(_LONG_LISTING_RECORD) + 1)
)


def _write_long_listing_producer(tmp_path: Path, *, member_present: bool) -> Path:
    """Create a producer that emits its match before a pipe-filling suffix."""
    producer = tmp_path / "controlled-listing.py"
    prelude = "\n".join(
        _LONG_LISTING_RECORD
        for _ in range(_LONG_LISTING_PRELUDE_RECORDS)
    )
    member = (
        "  12345  factory/personas.yaml"
        if member_present
        else "  12345  backup/factory/personas.yaml.old"
    )
    body = (
        "import pathlib\n"
        "import signal\n"
        "import sys\n"
        "import time\n"
        "\n"
        "signal.signal(signal.SIGPIPE, signal.SIG_DFL)\n"
        f"sys.stdout.write({prelude!r})\n"
    )
    if member_present:
        body += f"sys.stdout.write({member + chr(10)!r})\n"
    body += (
        "sys.stdout.flush()\n"
        "time.sleep(0.1)\n"
        "for _ in range(4096):\n"
        f"    sys.stdout.write({_LONG_LISTING_RECORD + chr(10)!r})\n"
        "sys.stdout.flush()\n"
        "pathlib.Path(__file__).resolve().parent.joinpath('listing-eof').write_text('LISTING-EOF\\n')\n"
    )
    producer.write_text(body, encoding="utf-8")
    producer.chmod(0o700)
    return producer


def test_long_listing_with_present_member_reaches_the_no_publish_stop(
    tmp_path: Path,
) -> None:
    """A successful early match must not become an upstream SIGPIPE failure."""
    producer = _write_long_listing_producer(tmp_path, member_present=True)
    assert _LONG_LISTING_TRAILING_BYTES > 4 * 64 * 1024

    result = _run_release_workflow_dry_run(tmp_path, listing_producer=producer)

    listing_eof = (tmp_path / "listing-eof")
    assert listing_eof.read_text() == "LISTING-EOF\n", (
        f"controlled producer did not reach EOF:\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )
    assert result.returncode == 0, (
        f"present member was falsely refused:\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )
    assert "personas.yaml missing from wheel" not in result.stdout
    assert "PUBLISH:" not in result.stdout
    assert "STOP:" in result.stdout


def test_long_listing_without_member_fails_with_named_missing_member(
    tmp_path: Path,
) -> None:
    """A substring match is not membership, and the refusal stays named."""
    producer = _write_long_listing_producer(tmp_path, member_present=False)

    result = _run_release_workflow_dry_run(tmp_path, listing_producer=producer)

    listing_eof = (tmp_path / "listing-eof")
    assert listing_eof.read_text() == "LISTING-EOF\n"
    assert result.returncode != 0, result.stdout
    assert "VALIDATION-FAIL: personas.yaml missing from wheel" in result.stdout
    assert "PUBLISH:" not in result.stdout


_LONG_METADATA_LINE = "Description: " + "0" * 100
_LONG_METADATA_LINES = 4096
_LONG_METADATA_TRAILING_BYTES = _LONG_METADATA_LINES * (len(_LONG_METADATA_LINE) + 1)


def _write_long_metadata_producer(
    tmp_path: Path,
    *,
    name_present: bool,
    exit_status: int = 0,
) -> Path:
    """Create a producer that emits METADATA: its name early, then a pipe-filling body."""
    producer = tmp_path / "controlled-metadata.py"
    body = (
        "import pathlib\n"
        "import signal\n"
        "import sys\n"
        "import time\n"
        "\n"
        f"if {exit_status}:\n"
        f"    sys.exit({exit_status})\n"
        "signal.signal(signal.SIGPIPE, signal.SIG_DFL)\n"
        "sys.stdout.write('Metadata-Version: 2.4\\n')\n"
    )
    if name_present:
        body += "sys.stdout.write('Name: ergane-cli\\n')\n"
    body += (
        "sys.stdout.flush()\n"
        "time.sleep(0.1)\n"
        f"for _ in range({_LONG_METADATA_LINES}):\n"
        f"    sys.stdout.write({_LONG_METADATA_LINE + chr(10)!r})\n"
        "sys.stdout.flush()\n"
        "pathlib.Path(__file__).resolve().parent.joinpath('metadata-eof').write_text('METADATA-EOF\\n')\n"
    )
    producer.write_text(body, encoding="utf-8")
    producer.chmod(0o700)
    return producer


def test_long_metadata_with_an_early_name_reaches_the_no_publish_stop(
    tmp_path: Path,
) -> None:
    """A reader that quits at the name must not cut the METADATA producer short."""
    producer = _write_long_metadata_producer(tmp_path, name_present=True)
    assert _LONG_METADATA_TRAILING_BYTES > 4 * 64 * 1024

    result = _run_release_workflow_dry_run(tmp_path, metadata_producer=producer)

    metadata_eof = (tmp_path / "metadata-eof")
    assert metadata_eof.read_text() == "METADATA-EOF\n", (
        f"controlled producer did not reach EOF:\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )
    assert result.returncode == 0, (
        f"ergane-cli was falsely refused:\nstdout={result.stdout}\n"
        f"stderr={result.stderr}"
    )
    assert "PUBLISH:" not in result.stdout
    assert "STOP:" in result.stdout


def test_metadata_without_a_name_is_refused_by_name(tmp_path: Path) -> None:
    """A nameless METADATA is read whole, then refused by name."""
    producer = _write_long_metadata_producer(tmp_path, name_present=False)

    result = _run_release_workflow_dry_run(tmp_path, metadata_producer=producer)

    assert (tmp_path / "metadata-eof").read_text() == "METADATA-EOF\n"
    assert result.returncode != 0, result.stdout
    assert "VALIDATION-FAIL: wheel name is" in result.stdout
    assert "PUBLISH:" not in result.stdout


def test_an_unreadable_metadata_is_refused_with_its_status(tmp_path: Path) -> None:
    """A failed METADATA read is refused, naming the unzip status."""
    producer = _write_long_metadata_producer(
        tmp_path, name_present=True, exit_status=9,
    )

    result = _run_release_workflow_dry_run(tmp_path, metadata_producer=producer)

    assert result.returncode != 0, result.stdout
    assert "unzip status 9" in result.stdout
    assert "PUBLISH:" not in result.stdout


def test_neither_release_read_pipes_unzip_into_another_command() -> None:
    """The workflow step and its mirror capture METADATA whole before scanning it."""
    workflow = _load_release_workflow()
    step = next(
        step
        for step in workflow["jobs"]["build-and-publish"]["steps"]
        if step.get("name") == "Validate wheel and source distribution"
    )
    for label, text in (
        ("release.yml", step["run"]),
        ("_RELEASE_DRY_RUN_SCRIPT", _RELEASE_DRY_RUN_SCRIPT),
    ):
        piped = [
            line for line in text.splitlines()
            if "unzip -p" in line and "|" in line
        ]
        assert piped == [], f"{label} pipes unzip -p into another command: {piped}"
        assert "METADATA=$(unzip -p" in text, (
            f"{label} does not capture METADATA whole before scanning it"
        )


def test_release_path_builds_validates_and_stops_without_pypi_credentials(
    tmp_path: Path,
) -> None:
    """FR-011/S2: with no index credential, the release path builds and validates, then stops.

    No PYPI_TOKEN and no tag are present, so the script must stop before publishing.
    """
    result = _run_release_workflow_dry_run(tmp_path)
    assert result.returncode == 0, (
        f"dry-run release failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "VALIDATION-FAIL" not in result.stdout, "artifact validation must pass"
    assert "PUBLISH:" not in result.stdout, "must not reach publish step without credentials"
    assert "STOP:" in result.stdout, "must report why it stopped"


# --- T019 [P] [US3] mismatched version tag is refused before upload -----------


def test_mismatched_version_tag_is_refused_before_upload(
    tmp_path: Path,
) -> None:
    """FR-012: a tag that disagrees with the declared version is refused before any upload."""
    declared = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]
    # Simulate a tag event whose version does not match pyproject.toml.
    bad_tag = "v99.99.99"
    env = {"GITHUB_REF_TAG": bad_tag}
    result = _run_release_workflow_dry_run(tmp_path, env=env)

    assert result.returncode != 0 or "TAG-MISMATCH" in result.stdout or "STOP:" in result.stdout, (
        f"mismatched tag must be refused before upload:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "PUBLISH:" not in result.stdout, "must not upload when tag disagrees with declared version"
    assert bad_tag in result.stdout or declared in result.stdout, (
        "refusal must name the tag or the declared version"
    )


# --- T020 [P] [US3] no branch/PR/merge-group workflow can publish ------------


def _push_is_tag_only(push_config: Any) -> bool:
    """Return True if the push trigger is filtered to tags and never to branches."""
    if push_config is None or push_config is True:
        return False
    if isinstance(push_config, str):
        return False
    if not isinstance(push_config, dict):
        return False
    # A tag-only push trigger must list tags and must not list branches.
    if "tags" not in push_config or not push_config["tags"]:
        return False
    if "branches" in push_config and push_config["branches"]:
        return False
    if "branches-ignore" in push_config and push_config["branches-ignore"]:
        return False
    return True


def _can_publish(workflow_text: str) -> bool:
    """Whether a workflow names anything that could put a file on a package index.

    By word, by index, by uploader, or by the OIDC permission that trusted
    publishing exchanges for a credential.
    """
    return (
        re.search(
            r"\bpublish\b|pypi|\btwine\b|id-token:\s*write", workflow_text, re.IGNORECASE
        )
        is not None
    )


def _workflow_is_operator_tag_trigger_only(workflow_text: str) -> bool:
    """Return True if every trigger in the workflow's `on:` block is an operator's act.

    Permitted triggers are:
    - ``push`` with a tag-only filter (e.g. ``on: push: tags: ["v*.*.*"]``)
    - ``workflow_dispatch`` (explicit operator invocation)

    Everything else is refused, named here or not: a schedule or a
    ``workflow_run`` publishes with no operator in the loop as surely as a
    branch push does. A trigger block this cannot read is refused too.
    """
    try:
        workflow = yaml.safe_load(workflow_text)
    except yaml.YAMLError:
        # If we cannot parse it, treat it as suspicious.
        return False
    if not isinstance(workflow, dict):
        return False

    # YAML 1.1, which PyYAML reads, makes an unquoted `on` the boolean True.
    on_block = workflow.get("on", workflow.get(True))
    if isinstance(on_block, str):
        on_block = [on_block]
    if isinstance(on_block, list):
        on_block = dict.fromkeys(on_block)
    if not isinstance(on_block, dict) or not on_block:
        return False

    return all(
        event == "workflow_dispatch" or (event == "push" and _push_is_tag_only(config))
        for event, config in on_block.items()
    )


@pytest.mark.parametrize(
    "trigger",
    [
        pytest.param("on:\n  push:\n    branches: [main]\n", id="branch-push"),
        pytest.param("on:\n  push:\n    branches: [main]\n    tags: ['v*']\n", id="branch-and-tag-push"),
        pytest.param("on:\n  push:\n", id="unfiltered-push"),
        pytest.param("on: push\n", id="unfiltered-push-as-a-string"),
        pytest.param("on: [push]\n", id="unfiltered-push-in-a-list"),
        pytest.param("on: pull_request\n", id="pull-request"),
        pytest.param("on: [pull_request, workflow_dispatch]\n", id="pull-request-beside-a-dispatch"),
        pytest.param("on:\n  merge_group:\n  workflow_dispatch:\n", id="merge-group-beside-a-dispatch"),
        pytest.param("on:\n  push:\n    tags: ['v*']\n  schedule:\n    - cron: '0 4 * * 1'\n", id="schedule-beside-a-tag-push"),
        pytest.param("on:\n  workflow_call:\n", id="called-by-another-workflow"),
        pytest.param("on:\n  workflow_run:\n    workflows: [test]\n", id="after-another-workflow"),
        pytest.param("'on':\n  push:\n    branches: [main]\n", id="quoted-key-branch-push"),
        pytest.param("", id="no-trigger-block"),
        pytest.param("on:\n", id="empty-trigger-block"),
    ],
)
def test_the_publish_guard_refuses_every_trigger_no_operator_fired(trigger: str) -> None:
    """The guard has to be able to say no.

    PyYAML reads an unquoted `on:` as the boolean `True`, so the guard once found
    no trigger block in any real workflow and permitted all of them. Each text
    here is written the way a workflow file writes it.
    """
    text = f"name: publish\n{trigger}jobs: {{}}\n"
    assert _workflow_is_operator_tag_trigger_only(text) is False


@pytest.mark.parametrize(
    "trigger",
    [
        pytest.param("on:\n  push:\n    tags: ['v[0-9]+.[0-9]+.[0-9]+']\n", id="tag-push"),
        pytest.param("on: workflow_dispatch\n", id="dispatch-as-a-string"),
        pytest.param("on: [workflow_dispatch]\n", id="dispatch-in-a-list"),
        pytest.param("on:\n  workflow_dispatch:\n", id="dispatch"),
        pytest.param(
            "'on':\n  push:\n    tags: ['v*']\n  workflow_dispatch:\n",
            id="quoted-key-tag-push-and-dispatch",
        ),
    ],
)
def test_the_publish_guard_permits_a_tag_push_and_a_dispatch(trigger: str) -> None:
    """The other control: the two triggers an operator fires by hand."""
    text = f"name: publish\n{trigger}jobs: {{}}\n"
    assert _workflow_is_operator_tag_trigger_only(text) is True


@pytest.mark.parametrize(
    ("line", "can_publish"),
    [
        pytest.param("- uses: pypa/gh-action-pypi-publish@release/v1", True, id="action"),
        pytest.param("- run: uv publish", True, id="uv"),
        pytest.param("- run: twine upload dist/*", True, id="twine"),
        pytest.param("  id-token: write", True, id="trusted-publishing"),
        pytest.param("- run: uv run pytest -q", False, id="a-test-run"),
    ],
)
def test_a_workflow_that_can_upload_is_recognised_by_what_it_uses(
    line: str, can_publish: bool
) -> None:
    """The guard judges only the workflows this selects, so a miss is a pass."""
    assert _can_publish(f"jobs:\n  job:\n    steps:\n    {line}\n") is can_publish


def _release_workflow_event_block() -> dict[str, Any]:
    """Return GitHub's event block, accounting for PyYAML's `on:` normalization."""
    workflow = _load_release_workflow()
    event_block = workflow.get("on", workflow.get(True))
    assert isinstance(event_block, dict), f"release triggers must be a mapping: {event_block!r}"
    return event_block


def _load_release_workflow() -> dict[str, Any]:
    """Parse the committed release workflow."""
    if not RELEASE_WORKFLOW.is_file():
        pytest.fail(f"release workflow not found at {RELEASE_WORKFLOW}")
    return yaml.safe_load(RELEASE_WORKFLOW.read_text(encoding="utf-8"))


def _ordered_release_steps(job: dict[str, Any]) -> list[str]:
    """Return executable step names for one parsed release job."""
    steps = job.get("steps")
    assert isinstance(steps, list), f"release job steps must be a list: {steps!r}"
    names = [step.get("name", step.get("uses", "")) for step in steps]
    assert all(isinstance(name, str) and name for name in names), f"unnamed release step: {steps!r}"
    return names


def _job_text(job_id: str) -> str:
    """Return the raw text of one executable workflow job."""
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    match = re.search(rf"^  {re.escape(job_id)}:\s*$", text, re.MULTILINE)
    assert match is not None, f"job '{job_id}' not found"
    start = match.start()
    next_job = re.search(r"^  [a-zA-Z0-9_-]+:\s*$", text[start + 1 :], re.MULTILINE)
    end = start + 1 + next_job.start() if next_job else len(text)
    return text[start:end]


def test_release_graph_orders_tag_validation_build_validation_and_pypi() -> None:
    """FR-004/FR-005: safety gates precede both artifact construction and publication."""
    workflow = _load_release_workflow()
    jobs = workflow.get("jobs", {})
    package_job = jobs.get("build-and-publish")
    assert isinstance(package_job, dict), "build-and-publish job missing"

    steps = _ordered_release_steps(package_job)
    assert steps.index("Validate tag against declared version") < steps.index(
        "Build wheel and source distribution"
    )
    assert steps.index("Build wheel and source distribution") < steps.index(
        "Validate wheel and source distribution"
    )
    assert steps.index("Validate wheel and source distribution") < steps.index(
        "Publish to PyPI"
    )

    publishing_actions = [step for step in package_job["steps"] if step.get("uses")]
    registry_publishing_actions = [
        step for step in publishing_actions if not step["uses"].startswith(("actions/checkout@", "astral-sh/setup-uv@"))
    ]
    assert [step["uses"].partition("@")[0] for step in registry_publishing_actions] == [
        "pypa/gh-action-pypi-publish"
    ]


def test_matching_tag_rehearsal_denies_external_children_and_does_not_publish(
    tmp_path: Path,
) -> None:
    """FR-005/FR-010: a captured v0.9.0 rehearsal validates without an external child."""
    declared = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]
    result = _run_release_workflow_dry_run(
        tmp_path,
        env={"GITHUB_REF_TAG": f"v{declared}"},
    )

    assert result.returncode == 0, (
        f"matching rehearsal failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "TAG-MISMATCH" not in result.stdout
    assert "VALIDATION-FAIL" not in result.stdout
    assert "RELEASE-MUTATION" not in result.stdout
    assert "PUBLISH:" not in result.stdout
    assert "STOP: no PyPI credential present" in result.stdout
    assert "SOURCE-DIST-VALIDATION: passed" in result.stdout


def test_mismatching_tag_rehearsal_denies_external_children_and_does_not_build(
    tmp_path: Path,
) -> None:
    """FR-005/FR-010: a mismatching tag stops before build or external mutation."""
    result = _run_release_workflow_dry_run(
        tmp_path,
        env={"GITHUB_REF_TAG": "v99.99.99"},
    )

    assert result.returncode != 0
    assert "TAG-MISMATCH" in result.stdout
    assert "Build wheel and source distribution" not in result.stdout
    assert "SOURCE-DIST-VALIDATION" not in result.stdout
    assert "PUBLISH:" not in result.stdout
    assert "RELEASE-MUTATION" not in result.stdout


def test_non_tag_and_ordinary_ci_events_are_unreachable_before_publishing() -> None:
    """FR-005: branch, PR, merge-group and dispatch-free ref events cannot publish."""
    events = _release_workflow_event_block()
    assert set(events) == {"push"}
    assert events["push"] == {"tags": ["v[0-9]+.[0-9]+.[0-9]+"]}

    workflow = _load_release_workflow()
    jobs = workflow.get("jobs", {})
    for job_id in ("build-and-publish", "publish-github-release"):
        assert job_id in jobs, f"required release job {job_id} missing"
        condition = jobs[job_id].get("if")
        assert condition == (
            "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
        ), f"job {job_id} must be tag-push-only, got {condition!r}"


def test_no_workflow_can_publish_on_branch_pr_or_merge_group() -> None:
    """FR-011/SC-005: publishing is reachable only from an operator action on a version tag."""
    workflows = sorted(
        path for path in WORKFLOWS_DIR.iterdir() if path.suffix in (".yml", ".yaml")
    )
    assert workflows, f"no workflows found in {WORKFLOWS_DIR}"

    forbidden: list[str] = []
    for path in workflows:
        text = path.read_text(encoding="utf-8")
        if _can_publish(text):
            if not _workflow_is_operator_tag_trigger_only(text):
                forbidden.append(str(path.relative_to(REPO_ROOT)))

    assert forbidden == [], (
        "publishing workflows must be triggered only by an operator action on a version tag; "
        f"these can fire without one: {forbidden}"
    )


def test_github_release_job_is_post_package_and_uses_canonical_notes() -> None:
    """FR-004/FR-005: canonical notes create a verified tag-bound release after PyPI."""
    workflow = _load_release_workflow()
    jobs = workflow.get("jobs", {})
    release_job = jobs["publish-github-release"]
    assert release_job.get("needs") == ["build-and-publish"]
    assert release_job.get("permissions") == {"contents": "write"}
    assert "gh release create" in _job_text("publish-github-release")
    assert "--notes-file docs/releases/0.9.0.md" in _job_text("publish-github-release")
    assert "--verify-tag" in _job_text("publish-github-release")
    assert "gh release upload" not in _job_text("publish-github-release")


def test_release_graph_denylist_has_no_container_release_paths() -> None:
    """FR-004: executable release data reaches no image, registry, or Compose path."""
    workflow = _load_release_workflow()
    jobs = workflow.get("jobs", {})
    executable_data: list[Any] = [jobs]
    for job_id, job in jobs.items():
        executable_data.append({"job": job_id, **job})
    executable_text = yaml.safe_dump(executable_data, sort_keys=False)

    forbidden_tokens = (
        "buildx",
        "compose",
        "cosign",
        "docker",
        "ghcr",
        "image",
        "packages: write",
        "qemu",
        "release upload",
        "registry:",
    )
    for token in forbidden_tokens:
        assert token not in executable_text.lower(), (
            f"forbidden release capability {token!r} is reachable in the executable graph:\n"
            f"{executable_text}"
        )


def test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on() -> None:
    workflow = _load_release_workflow()
    # The environment's required reviewer is what holds a pushed tag back.
    assert workflow["jobs"]["build-and-publish"]["environment"] == "release"
    steps = workflow["jobs"]["build-and-publish"]["steps"]
    publish_step = next(step for step in steps if step.get("name") == "Publish to PyPI")

    assert publish_step["if"] == (
        "github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')"
        " && vars.PUBLISH_TO_PYPI == 'true'"
    )
    assert publish_step["uses"].startswith("pypa/gh-action-pypi-publish@")

    # A tag or a branch can be moved to other code, so an action from outside
    # GitHub is named by its commit.
    for path in sorted(WORKFLOWS_DIR.glob("*.yml")):
        for job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].values():
            for used in (step["uses"] for step in job["steps"] if "uses" in step):
                assert used.startswith("actions/") or re.search(r"@[0-9a-f]{40}$", used), (
                    f"{path.name} must pin {used} to a commit"
                )


def test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off(
    tmp_path: Path,
) -> None:
    declared = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]
    result = _run_release_workflow_dry_run(
        tmp_path,
        env={
            "GITHUB_REF_TAG": f"v{declared}",
            "PYPI_TOKEN": "placeholder",
            "PUBLISH_TO_PYPI": "",
        },
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert any(
        line.startswith("STOP:") and "PUBLISH_TO_PYPI" in line
        for line in result.stdout.splitlines()
    )
    assert "PUBLISH:" not in result.stdout


def test_a_matching_tag_with_a_credential_publishes_once_pypi_is_switched_on(
    tmp_path: Path,
) -> None:
    declared = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]
    result = _run_release_workflow_dry_run(
        tmp_path,
        env={
            "GITHUB_REF_TAG": f"v{declared}",
            "PYPI_TOKEN": "placeholder",
            "PUBLISH_TO_PYPI": "true",
        },
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "PUBLISH: would publish" in result.stdout
