"""US7: `ergane operator uninstall` unwires a repository, and `status` reports it.

Installs are made with US6's `Box` and its patched executable/editability
seams, so uninstall and status run against exactly what install writes. Every
test owns its state, registry, home, ops folder and git configuration.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from tests.test_286_us6_ergane_operator_installs_a_repository import (
    Box,
    _invoke,
    _tree,
)

REPO = Path(__file__).resolve().parents[1]

UNINSTALL_SENTENCE = (
    "`ergane operator uninstall` closes the repository, then removes exactly the "
    "entries install wrote and nobody has edited since; an edited entry is kept "
    "and named."
)


@pytest.fixture(autouse=True)
def isolated_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name, folder in (
        ("HOME", "home"),
        ("ERGANE_OPS_DIR", "ops"),
        ("ERGANE_STATE_HOME", "state"),
        ("XDG_STATE_HOME", "xdg-state"),
        ("XDG_RUNTIME_DIR", "runtime"),
        ("XDG_CONFIG_HOME", "xdg-config"),
    ):
        path = tmp_path / folder
        path.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name, str(path))
    empty = tmp_path / "empty-gitconfig"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(empty))
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", str(empty))
    for name, value in (
        ("GIT_AUTHOR_NAME", "Fixture"),
        ("GIT_AUTHOR_EMAIL", "fixture@example.invalid"),
        ("GIT_COMMITTER_NAME", "Fixture"),
        ("GIT_COMMITTER_EMAIL", "fixture@example.invalid"),
    ):
        monkeypatch.setenv(name, value)
    for name in (
        "ERGANE_TURN_DIR",
        "ERGANE_OPERATOR_REPO",
        "ERGANE_OPERATOR_EXE",
        "FACTORY_STATE_HOME",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Box:
    return Box(tmp_path, monkeypatch)


def _uninstall(path: Path) -> tuple[int, str, str]:
    return _invoke(["operator", "uninstall", str(path), "--by", "X"])


def _status() -> tuple[int, str, str]:
    return _invoke(["operator", "status"])


def _close(box: Box, slug: str = "plate-solver") -> tuple[int, str, str]:
    return _invoke(["operator", "run", "rows", "close-repo", "--id", slug, "--by", "X"])


def _row_state(box: Box, slug: str) -> str | None:
    rows = box.query("SELECT state FROM operator_repos WHERE slug = ?", (slug,))
    return rows[0][0] if rows else None


def test_uninstall_closes_removes_current_and_keeps_one_edited_entry(box: Box) -> None:
    """US7-S1: close first, remove unchanged entries, keep and name an edit."""
    box.ergane_row(box.e)
    settings = box.make_settings(
        {"permissions": {"allow": ["Bash(echo keep)"]}}, mode=0o640
    )
    box.install_ok()
    recorded = box.record()
    edited = json.loads(settings.read_text(encoding="utf-8"))
    edited["hooks"]["Stop"][0]["hooks"][0]["command"] += " # hand-edited"
    settings.write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8")

    code, out, err = _uninstall(box.p)
    assert code == 0, err
    assert _row_state(box, "plate-solver") == "closed"
    assert _row_state(box, "ergane") == "active"

    document = json.loads(settings.read_text(encoding="utf-8"))
    assert document["permissions"] == {"allow": ["Bash(echo keep)"]}
    assert document["hooks"]["Stop"] == edited["hooks"]["Stop"]
    assert "SessionStart" not in document["hooks"]
    assert "UserPromptSubmit" not in document["hooks"]
    assert "SessionEnd" not in document["hooks"]
    assert settings.stat().st_mode & 0o7777 == 0o640
    assert "kept changed Stop hook" in out

    record = box.record()
    assert [(entry["event"], entry["part"]) for entry in record["entries"]] == [
        ("Stop", None)
    ]
    assert record["entries"][0] == next(
        entry
        for entry in recorded["entries"]
        if (entry["event"], entry["part"]) == ("Stop", None)
    )


def test_uninstall_removes_a_created_empty_settings_file_and_second_has_nothing(
    box: Box,
) -> None:
    """US7-S1: a file install created and left empty goes, with the manifest."""
    box.ergane_row(box.e)
    assert not box.settings_path().exists()
    box.install_ok()
    settings = box.settings_path()
    assert settings.exists()

    code, _, err = _uninstall(box.p)
    assert code == 0, err
    assert not settings.exists()
    assert str(box.p) not in box.manifest()["repos"]
    assert _row_state(box, "plate-solver") == "closed"

    before = box.snapshot()
    code, out, err = _uninstall(box.p)
    assert code == 0, err
    assert out.strip() == f"nothing to remove for {box.p}"
    assert box.snapshot() == before


def test_a_deleted_session_start_part_is_missing_not_changed(box: Box) -> None:
    """US7-S2: a hand-deleted SessionStart part leaves the manifest."""
    box.ergane_row(box.e)
    settings = box.make_settings({}, mode=0o600)
    box.install_ok()
    document = json.loads(settings.read_text(encoding="utf-8"))
    del document["hooks"]["SessionStart"][1]
    assert document["hooks"]["SessionStart"][1]["hooks"][0]["command"].endswith(
        "--part summaries || exit 1"
    )
    settings.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")

    code, out, err = _uninstall(box.p)
    assert code == 0, err
    assert "kept changed" not in out
    assert str(box.p) not in box.manifest()["repos"]
    remaining = json.loads(settings.read_text(encoding="utf-8"))
    assert remaining == {}


def test_uninstalling_ergane_removes_entries_and_keeps_it_active(box: Box) -> None:
    """US7-S3: the home repository is never closed."""
    box.install_ok(box.e)
    assert _row_state(box, "ergane") == "active"
    assert box.settings_path(box.e).exists()

    code, _, err = _uninstall(box.e)
    assert code == 0, err
    assert _row_state(box, "ergane") == "active"
    assert str(box.e) not in box.manifest()["repos"]
    assert not box.settings_path(box.e).exists()


def test_a_rows_refusal_other_than_closed_or_unknown_stops_before_writes(
    box: Box, monkeypatch: pytest.MonkeyPatch
) -> None:
    """US7-S1: close-repo runs before any settings or manifest write."""
    box.ergane_row(box.e)
    settings = box.make_settings({"hooks": {}}, mode=0o640)
    box.install_ok()
    before = (settings.read_bytes(), box.manifest_path().read_bytes())

    class Refused:
        returncode = 3
        stdout = ""
        stderr = "rows: database: unavailable\n"

    monkeypatch.setattr(box.hooks, "run_script", lambda *args, **kwargs: Refused())
    code, _, err = _uninstall(box.p)
    assert code == 1
    assert "rows: database: unavailable" in err
    assert (settings.read_bytes(), box.manifest_path().read_bytes()) == before
    assert _row_state(box, "plate-solver") == "active"


@pytest.mark.parametrize("kind", ["closed", "unknown"])
def test_an_already_closed_or_unknown_repository_is_not_a_failure(
    box: Box, kind: str
) -> None:
    """US7-S1: close-repo's already-closed/unknown report does not stop removal."""
    box.ergane_row(box.e)
    box.make_settings({})
    box.install_ok()
    if kind == "closed":
        code, _, err = _close(box)
        assert code == 0, err
    else:
        with sqlite3.connect(box.db) as conn:
            conn.execute("DELETE FROM operator_repos WHERE slug = 'plate-solver'")
    code, out, err = _uninstall(box.p)
    assert code == 0, err
    assert kind in out
    assert str(box.p) not in box.manifest()["repos"]


def test_status_reports_each_repository_and_writes_nothing(box: Box) -> None:
    """US7-S4: slug, path, entry states, row state and executable, read-only."""
    box.ergane_row(box.e)
    box.install_ok()
    settings = json.loads(box.settings_path().read_text(encoding="utf-8"))
    settings["hooks"]["Stop"][0]["hooks"][0]["command"] += " # hand-edited"
    box.settings_path().write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    missing_exe = box.tmp / "gone" / "ergane"
    manifest = box.manifest()
    manifest["repos"][str(box.p)]["executable"] = str(missing_exe)
    box.manifest_path().write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    code, _, err = _close(box)
    assert code == 0, err

    watched = (
        box.state,
        box.ops,
        box.settings_path(),
        box.settings_path(box.e),
        box.manifest_path(),
        box.db,
    )
    before = tuple(_tree(path) for path in watched)
    code, out, err = _status()
    assert code == 0, err
    assert tuple(_tree(path) for path in watched) == before

    lines = {line.split(" ", 1)[0]: line for line in out.splitlines()}
    assert lines["ergane"] == (
        f"ergane {box.e} entries: 6 current, 0 changed, 0 missing; "
        f"row: active; executable: {box.exe} present"
    )
    assert lines["plate-solver"] == (
        f"plate-solver {box.p} entries: 5 current, 1 changed, 0 missing; "
        f"row: closed; executable: {missing_exe} missing"
    )


def test_status_reports_an_absent_row_and_no_manifest(box: Box) -> None:
    """US7-S4: a manifest record with no row is absent; no manifest says so."""
    code, out, err = _status()
    assert code == 0, err
    assert out.strip() == (
        "no repository has operator hooks; ergane operator install adds them"
    )

    box.install_ok()
    ghost = box.tmp / "ghost"
    ghost.mkdir()
    manifest = box.manifest()
    record = dict(manifest["repos"][str(box.p)])
    record.update(
        {
            "slug": "ghost",
            "settings": str(ghost / ".claude" / "settings.local.json"),
            "entries": [],
            "executable": str(box.tmp / "no-such" / "ergane"),
        }
    )
    manifest["repos"][str(ghost)] = record
    box.manifest_path().write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    code, out, err = _status()
    assert code == 0, err
    lines = {line.split(" ", 1)[0]: line for line in out.splitlines()}
    assert lines["ghost"] == (
        f"ghost {ghost} entries: 0 current, 0 changed, 0 missing; row: absent; "
        f"executable: {box.tmp / 'no-such' / 'ergane'} missing"
    )


def test_docs_document_uninstall_and_status_with_the_plans_sentence() -> None:
    """US7-S5: the CLI page carries uninstall, status and the exact sentence."""
    page = (REPO / "docs" / "cli" / "operator.md").read_text(encoding="utf-8")
    flat = " ".join(page.split())
    assert UNINSTALL_SENTENCE in flat
    for phrase in (
        "`ergane operator uninstall <path> --by NAME`",
        "`ergane operator status`",
        "entries: <n> current, <n> changed, <n> missing",
        "row: active|closed|absent",
        "executable: <path> present|missing",
    ):
        assert phrase in flat