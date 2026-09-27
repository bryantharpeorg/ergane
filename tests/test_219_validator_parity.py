"""US2: independent old/new validation parity, profile and qualification."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_MODELS_SHA = (
    "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
)
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile-pair/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run(*args: str | Path, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        cwd=cwd,
        capture_output=True,
        text=True,
    )

def _git(repo: Path, *args: str, check: bool = True, env: dict | None = None) -> subprocess.CompletedProcess[str]:
    """One fixture git command, with the captured streams assertions read."""
    return subprocess.run(["git", "-C", str(repo), *args], check=check, capture_output=True, text=True, env=env)



@pytest.fixture(scope="module")
def target(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A disposable git snapshot of the current tree, including its corpus."""
    return _snapshot(tmp_path_factory.mktemp("validator-target"))


def _snapshot(root: Path) -> Path:
    target = root / "target"
    target.mkdir()
    for name in (
        "factory specs scripts tests docs pyproject.toml"
        " uv.lock .python-version ergane.yaml personas.yaml"
    ).split():
        source = REPO_ROOT / name
        if source.is_dir():
            subprocess.run(["cp", "-a", str(source), str(target / name)], check=True)
        elif source.is_file():
            target.joinpath(name).write_bytes(source.read_bytes())
    subprocess.run(["git", "init", "-q"], cwd=target, check=True)
    subprocess.run(["git", "add", "-A"], cwd=target, check=True)
    subprocess.run(
        ["git", "-c", "user.name=fixture", "-c", "user.email=t@example.test", "commit", "-qm", "candidate"],
        cwd=target,
        check=True,
    )
    (target / "unrelated-marker.txt").write_text("preserve me\n")
    return target


def _work(target: Path) -> Path:
    return target / ".us2-work"


def _members(target: Path) -> list[str]:
    return sorted(
        path.name
        for path in (target / "specs").iterdir()
        if path.is_dir() and (path / "spec.md").is_file()
    )


def _clean_work(target: Path) -> None:
    work = _work(target)
    if work.exists():
        subprocess.run(["rm", "-rf", str(work)], check=True)
    work.mkdir()


def _shallow_bytes(repository: Path) -> bytes | None:
    marker = repository / ".git" / "shallow"
    return marker.read_bytes() if marker.exists() else None


@pytest.fixture(scope="module")
def corpus_run(tmp_path_factory: pytest.TempPathFactory):
    """Stage once; every selected member executes independently on one worker."""
    from scripts.ci_evidence import compare_validator as driver

    target = _snapshot(tmp_path_factory.mktemp("validator-member-target"))
    work = _work(target)
    sentinel = (target / "unrelated-marker.txt").read_bytes()
    source = (target / "factory/roadmap/models.py").read_bytes()
    args = driver._parse_args([
        "parity", "--target", str(target), "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", str(REPO_ROOT), "--work-dir", str(work),
        "--output", str(work / "members.json"), "--hosted", "--workers", "1",
    ])
    with driver.parity_session(args) as run:
        assert run.members == _members(REPO_ROOT) == _members(target)
        assert run.reference.revision == BASELINE_REVISION
        assert run.reference.source_sha256 == BASELINE_MODELS_SHA
        assert run.reference.store != run.candidate.store
        assert run.reference.anchor != run.candidate.anchor
        assert len(run.libraries) == 1
        assert run.reference.process_id != run.candidate.process_id
        assert run.inputs["reference"]["spec_sha256"] == run.inputs["candidate"]["spec_sha256"]
        assert run.inputs["reference"]["anchor_sha256"] == run.inputs["candidate"]["anchor_sha256"]
        assert not (run.reference.tree / ".us2-work").exists()
        assert not (run.candidate.tree / ".us2-work").exists()
        yield run
    assert not run.reference.tree.exists() and not run.candidate.tree.exists()
    assert all(library.process.poll() == 0 for pair in run.libraries for library in pair)
    assert (target / "unrelated-marker.txt").read_bytes() == sentinel
    assert (target / "factory/roadmap/models.py").read_bytes() == source


@pytest.mark.extended_regression
@pytest.mark.validator_corpus
@pytest.mark.parametrize("member", _members(REPO_ROOT))
def test_full_corpus_member(corpus_run, member: str) -> None:
    """Each real member retains every ordered channel and an actual external CLI."""
    row = corpus_run.compare(member)
    assert row["member"] == member and row["worker"] == 0
    assert row["agreement"] is True and row["mismatches"] == []
    assert row["reference"]["report"] == row["candidate"]["report"]
    assert row["reference"]["streams"] == row["candidate"]["streams"]
    for side in ("reference", "candidate"):
        assert set(row[side]["report"]) == {
            "refusals", "advisories", "information", "skipped", "checked",
            "findings", "judge_evidence", "verdict",
        }
        assert set(row[side]["streams"]) == {"stdout_sha256", "stderr_sha256", "exit_code"}
        assert Path(row[side]["store"]).name == member
    assert row["reference"]["store"] != row["candidate"]["store"]
    assert row["reference"]["process_id"] != row["candidate"]["process_id"]


@pytest.mark.parametrize("ambient_registry", [None, "{}\n", "broken: [\n"])
def test_parity_uses_the_same_current_declared_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ambient_registry: str | None
) -> None:
    """A new target persona is input, not part of the old validator code."""
    target = _snapshot(tmp_path)
    member = "220-hosted-partitions-prove-complete-execution"
    registry = target / "personas.yaml"
    registry.write_text(registry.read_text() + "\nparity-fixture-builder:\n"
        "  agent: codex\n  route: gateway\n  model: fixture/builder\n"
        "  fallback: null\n  skills: []\n  write_scope: worktree\n"
        "  needs_worktree: true\n  timeout: 300\n")
    spec = target / "specs" / member / "spec.md"
    text = spec.read_text()
    assert "persona: canary-implementer" in text
    spec.write_text(text.replace("persona: canary-implementer", "persona: parity-fixture-builder"))
    monkeypatch.delenv("ERGANE_PERSONAS_PATH", raising=False)
    if ambient_registry is not None:
        foreign = tmp_path / "foreign-personas.yaml"
        foreign.write_text(ambient_registry)
        monkeypatch.setenv("ERGANE_PERSONAS_PATH", str(foreign))
    work = _work(target)
    output = work / "registry-parity.json"
    result = _run("parity", "--target", target, "--baseline-revision", BASELINE_REVISION,
        "--baseline-repository", REPO_ROOT, "--work-dir", work, "--output", output,
        "--members", member)
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(output.read_text())
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA
    inputs = json.loads((work / "input-manifest-registry-parity.json").read_text())
    row = document["executions"][0]
    for side in ("reference", "candidate"):
        assert not [f for f in row[side]["report"]["findings"] if f["layer"] == "persona_registry"]
        assert inputs[side]["personas_sha256"] == _sha256(registry)
    assert row["reference"]["streams"] == row["candidate"]["streams"]
    assert row["agreement"] is True


def test_scenario_1_nested_repeat_preserves_inputs(
    target: Path
) -> None:
    """T007. Two staged invocations agree and preserve their separate inputs."""
    before_work = _work(target)
    _clean_work(target)
    collected = _run("cases", "--specs-root", target / "specs")
    assert collected.returncode == 0, collected.stdout + collected.stderr
    assert json.loads(collected.stdout)["members"] == _members(target)
    before = _members(target)[:3]
    sentinel_before = (target / "unrelated-marker.txt").read_bytes()
    source_before = (target / "factory" / "roadmap" / "models.py").read_bytes()
    output = before_work / "parity.json"
    first = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        before_work,
        "--output",
        output,
        "--members",
        *before,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    assert document["corpus"]["members"] == before
    assert document["corpus"]["member_count"] == len(before)
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA
    assert document["reference"]["store"] != document["candidate"]["store"]
    assert document["reference"]["anchor"] != document["candidate"]["anchor"]
    assert document["reference"]["process_id"] != document["candidate"]["process_id"]
    assert all(row["agreement"] for row in document["executions"])
    assert all(
        row["reference"]["streams"] == row["candidate"]["streams"]
        for row in document["executions"]
    )
    assert output.is_relative_to(_work(target))

    first_inputs = json.loads(
        (before_work / f"input-manifest-{output.stem}.json").read_text(encoding="utf-8")
    )
    repeated = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        before_work,
        "--output",
        before_work / "parity-repeat.json",
        "--members",
        *document["corpus"]["members"][:3],
    )
    assert repeated.returncode == 0, repeated.stdout + repeated.stderr
    repeat_inputs = json.loads(
        (
            before_work / "input-manifest-parity-repeat.json"
        ).read_text(encoding="utf-8")
    )
    assert repeat_inputs["reference"]["members"] == first_inputs["reference"]["members"][:3]
    assert repeat_inputs["candidate"]["members"] == first_inputs["candidate"]["members"][:3]
    for side in ("reference", "candidate"):
        assert (
            repeat_inputs[side]["spec_sha256"]
            == {
                member: first_inputs[side]["spec_sha256"][member]
                for member in repeat_inputs[side]["members"]
            }
        )
        assert (
            repeat_inputs[side]["models_sha256"]
            == first_inputs[side]["models_sha256"]
        )
        assert (
            repeat_inputs[side]["anchor_sha256"]
            == first_inputs[side]["anchor_sha256"]
        )
    assert (
        repeat_inputs["reference"]["anchor_sha256"]
        == repeat_inputs["candidate"]["anchor_sha256"]
    )
    assert not (_work(target) / "candidate" / ".us2-work").exists()
    assert not (_work(target) / "reference" / ".us2-work").exists()
    assert (target / "unrelated-marker.txt").read_bytes() == sentinel_before
    assert (target / "factory" / "roadmap" / "models.py").read_bytes() == source_before
    assert output.exists()


def test_scenario_1_all_report_channels_and_streams_agree(
    tmp_path: Path, target: Path
) -> None:
    """T008. The library face and CLI streams are compared on both revisions."""
    _clean_work(target)
    work = _work(target)
    output = work / "channels.json"
    result = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        work,
        "--output",
        output,
        "--members",
        "001-usage-tracking",
        "003-merge-queue",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(output.read_text(encoding="utf-8"))
    required = {
        "refusals",
        "advisories",
        "information",
        "skipped",
        "checked",
        "findings",
        "judge_evidence",
    }
    assert all(
        required <= set(row["reference"]["report"]) for row in document["executions"]
    )
    assert all(
        required <= set(row["candidate"]["report"]) for row in document["executions"]
    )
    assert all("stdout_sha256" in row["reference"]["streams"] for row in document["executions"])
    assert all("stderr_sha256" in row["candidate"]["streams"] for row in document["executions"])


def test_shallow_baseline_refuses_without_origin_and_recovers_from_declaration(
    tmp_path: Path, target: Path
) -> None:
    """The missing pinned object is refused, not guessed from checkout history."""
    full_origin, _, _, _ = _two_hop_repositories(tmp_path)
    shallow = tmp_path / "shallow"
    _git(tmp_path, "clone", "--depth", "1", f"file://{target}", str(shallow))
    assert _git(shallow, "cat-file", "-t", BASELINE_REVISION, check=False).returncode != 0
    work = shallow / ".us2-work"
    work.mkdir()
    arguments = [
        "parity",
        "--target",
        shallow,
        "--baseline-revision",
        BASELINE_REVISION,
        "--work-dir",
        work,
        "--output",
        work / "absent.json",
        "--members",
        "001-usage-tracking",
    ]
    absent = _run(*arguments)
    assert absent.returncode == 2, absent.stdout + absent.stderr
    assert "baseline revision 787b" in absent.stderr
    assert "baseline-repository" in absent.stderr

    result = _run(
        *arguments,
        "--baseline-repository",
        full_origin,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads((work / "absent.json").read_text(encoding="utf-8"))
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA


def _two_hop_repositories(tmp_path: Path) -> tuple[Path, Path, Path, str]:
    """Full origin, shallow declared repository, separate target, opaque URL."""
    origin, shallow, target = (
        tmp_path / "origin",
        tmp_path / "shallow-declared",
        tmp_path / "separate-target",
    )
    origin_url = "https://fixture-token@127.0.0.1:9/fixture-origin.git"
    _git(tmp_path, "init", "--bare", "--initial-branch=fixture-main", str(origin))
    source_is_shallow = (
        _git(REPO_ROOT, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
    )
    if not source_is_shallow and _git(
        REPO_ROOT, "cat-file", "-t", BASELINE_REVISION, check=False
    ).returncode == 0:
        _git(REPO_ROOT, "push", f"file://{origin}", "HEAD:refs/heads/fixture-main")
    else:
        config = _git(
            REPO_ROOT, "rev-parse", "--path-format=absolute", "--git-path", "config"
        ).stdout.strip()
        _git(
            origin, "fetch", "--no-tags", "--refmap=", "origin",
            "HEAD:refs/heads/fixture-main",
            env={**os.environ, "GIT_CONFIG_GLOBAL": config},
        )
    assert _git(origin, "cat-file", "-t", BASELINE_REVISION).stdout.strip() == "commit"
    assert _git(origin, "symbolic-ref", "HEAD").stdout.strip() == "refs/heads/fixture-main"
    advertised = _git(REPO_ROOT, "ls-remote", "--symref", f"file://{origin}", "HEAD").stdout
    assert "refs/heads/fixture-main" in advertised
    for repository in (shallow, target):
        _git(tmp_path, "clone", "--depth", "1", f"file://{origin}", str(repository))
        assert _git(repository, "symbolic-ref", "HEAD").stdout.strip() == "refs/heads/fixture-main"
        assert _git(repository, "cat-file", "-t", BASELINE_REVISION, check=False).returncode != 0
    _git(shallow, "remote", "set-url", "origin", origin_url)
    _git(shallow, "config", f"url.file://{origin}.insteadOf", origin_url)
    assert "refs/heads/fixture-main" in _git(shallow, "ls-remote", "--symref", "origin", "HEAD").stdout
    return origin, shallow, target, origin_url


def _relay_transport_settings(relay: Path) -> list[str]:
    return [
        line
        for line in (relay / "config").read_text(encoding="utf-8").lower().splitlines()
        if line.startswith("[remote")
        or any(marker in line for marker in ("insteadof", "extraheader", "credential", "url ="))
    ]


def test_two_hop_default_git_relay_fetches_pinned_baseline_cleanly(
    tmp_path: Path,
) -> None:
    """T007. A shallow declared repository and target recover through an advertised relay."""
    origin, shallow, target, origin_url = _two_hop_repositories(tmp_path)
    work = target / ".us2-work"
    work.mkdir()

    def _state(repository: Path) -> dict:
        return {
            "refs": _git(repository, "for-each-ref", "--format=%(objectname) %(refname)").stdout.splitlines(),
            "head": _git(repository, "rev-parse", "HEAD").stdout.strip(),
            "worktree": _git(repository, "status", "--porcelain", "--", ":!.us2-work").stdout,
            "shallow": _shallow_bytes(repository),
        }

    before = {repository: _state(repository) for repository in (shallow, target)}
    result = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        shallow,
        "--work-dir",
        work,
        "--output",
        work / "relay.json",
        "--members",
        "001-usage-tracking",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads((work / "relay.json").read_text(encoding="utf-8"))
    assert document["reference"]["revision"] == BASELINE_REVISION
    assert document["reference"]["source_sha256"] == BASELINE_MODELS_SHA
    assert document["baseline_transport"] == {
        "mechanism": "relay",
        "advertised_default": "refs/heads/fixture-main",
        "relay_config_transport_free": True,
        "relay_removed": True,
        "transport_refs_removed": True,
        "repositories_state_identical": True,
    }
    for repository in (shallow, target):
        after = _state(repository)
        assert after == before[repository]
        assert not list(repository.parent.glob(".us2-baseline-relay-*"))
        assert not any("refs/ergane-us2" in ref for ref in after["refs"])


def test_repository_local_url_rewrite_is_not_copied_to_relay(
    tmp_path: Path,
) -> None:
    """T007. Only the declared repository's config view resolves `origin`."""
    _, shallow, _, origin_url = _two_hop_repositories(tmp_path)
    relay = tmp_path / "rewrite-relay"
    _git(tmp_path, "init", "--bare", "--quiet", str(relay))
    default_ref = "refs/heads/fixture-main"
    refspec = f"+{default_ref}:{default_ref}"
    view = {**os.environ, "GIT_CONFIG_GLOBAL": str(shallow / ".git" / "config")}
    config_fetch = subprocess.run(
        ["git", "-C", str(relay), "fetch", "--no-tags", "--refmap=", "origin", default_ref],
        capture_output=True,
        text=True,
        env=view,
    )
    assert config_fetch.returncode == 0, config_fetch.stderr
    assert "fixture-token" not in (relay / "config").read_text(encoding="utf-8")
    assert _relay_transport_settings(relay) == []
    bare_fetch = subprocess.run(
        ["git", "-C", str(relay), "fetch", "--no-tags", "--refmap=", "origin", default_ref],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    assert bare_fetch.returncode != 0
    assert "fixture-token" not in bare_fetch.stderr
    assert _git(relay, "for-each-ref", "--format=%(refname)").stdout.splitlines() == []
    assert "fixture-token" not in (relay / "config").read_text(encoding="utf-8")
    raw_fetch = subprocess.run(
        ["git", "-C", str(relay), "fetch", "--no-tags", origin_url, refspec],
        capture_output=True,
        text=True,
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
    )
    assert raw_fetch.returncode != 0
    assert _git(relay, "for-each-ref", "--format=%(refname)").stdout.splitlines() == []
    assert "fixture-token" not in (relay / "config").read_text(encoding="utf-8")


def test_scenario_2_deliberate_corruptions_fail_individually(
    tmp_path: Path, target: Path
) -> None:
    """T009. Mutating one side cannot pass; the reports are independent objects."""
    _clean_work(target)
    work = _work(target)
    result = _run(
        "parity",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        work,
        "--output",
        work / "controls.json",
        "--members",
        "001-usage-tracking",
        "003-merge-queue",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads((work / "controls.json").read_text(encoding="utf-8"))
    reference = document["executions"][0]["reference"]
    candidate = document["executions"][0]["candidate"]
    assert reference is not candidate
    assert reference["tree"] != candidate["tree"]
    for corruption in ("severity", "missing-layer", "invented-finding", "removed-member"):
        audit = _run(
            "audit",
            "--comparison",
            str(work / "controls.json"),
            "--corrupt",
            corruption,
        )
        assert audit.returncode == 1, audit.stdout + audit.stderr
        assert corruption in audit.stderr


def _profile_pair(tmp_path: Path, target: Path, output: Path) -> dict:
    _clean_work(target)
    specs_root = tmp_path / "profile-corpus"
    for name, body in (
        ("000-cacheable", "---\nstate: ready\n---\n\n# cacheable profile workload\n"),
        ("001-cacheable-repeat", "---\nstate: ready\n---\n\n# repeated cache workload\n"),
    ):
        (specs_root / name).mkdir(parents=True)
        (specs_root / name / "spec.md").write_text(body)
    result = _run(
        "profiles",
        "--target",
        target,
        "--baseline-revision",
        BASELINE_REVISION,
        "--baseline-repository",
        REPO_ROOT,
        "--work-dir",
        _work(target),
        "--output",
        output,
        "--specs-root",
        specs_root,
        "--observations",
        "3",
        "--members",
        "000-cacheable",
        "001-cacheable-repeat",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(output.read_text(encoding="utf-8"))


def test_scenario_3_profile_reduction_and_later_row_controls(
    tmp_path: Path, target: Path
) -> None:
    """T010. Every matched profile row is checked; reduction is bounded."""
    work = _work(target)
    output = work / "profiles.json"
    document = _profile_pair(tmp_path, target, output)
    assert document["schema"] == PROFILE_SCHEMA
    assert len(document["reference_observations"]) == 3
    assert len(document["candidate_observations"]) == 3
    assert document["corpus"]["member_count"] == 2
    assert document["identity"]["reference_revision"] == BASELINE_REVISION
    assert document["reduction"]["yaml_parses"] is True
    assert document["reduction"]["raw_file_reads"] is False
    assert "30 percent" not in output.read_text(encoding="utf-8")
    for side in ("reference", "candidate"):
        rows = document[f"{side}_observations"]
        assert all(
            row["identity"]["checkout_sha"]
            == document["identity"][f"{side}_revision"]
            for row in rows
        )
        assert [row["corpus"]["source_digest"] for row in rows] == [
            rows[0]["corpus"]["source_digest"]
        ] * len(rows)
        assert all(row["environment"] == rows[0]["environment"] for row in rows)
        assert all(row["identity"] == rows[0]["identity"] for row in rows)
        assert "variance_seconds" in rows[0]["time_distribution"]

    for side in ("candidate", "reference"):
        for corruption in ("corpus", "environment"):
            corrupted = _run(
                "audit-profiles",
                "--profiles",
                output,
                "--corrupt-side",
                side,
                "--corrupt-observation",
                "1",
                "--corrupt",
                corruption,
            )
            assert corrupted.returncode == 1
            assert f"later {side} observation" in corrupted.stderr


def _serial_identity() -> list[str]:
    return [
        "--repo", "ergane", "--checkout-sha", "a" * 40, "--source-head", "b" * 40,
        "--event-sha", "c" * 40, "--workflow", "test.yml", "--run-id", "219",
        "--attempt", "1", "--job-id", "9", "--runner", "ubuntu-latest",
        "--dependency-lock", str(REPO_ROOT / "uv.lock"),
        "--run-input", "readiness_armed=true",
    ]


def _record(record_dir: Path, suite: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    return _run("serial", "--record-dir", record_dir, "--suite", suite, "--", *extra)


def test_scenario_4_phase_failures_hold_and_passing_control_releases(
    tmp_path: Path,
) -> None:
    """T010. Call, setup and teardown reds survive a readiness-armed timeout."""
    suites = tmp_path / "suites"
    suites.mkdir()
    hang = "\n\ndef test_pass_then_hang():\n    while True:\n        time.sleep(.01)\n"
    sources = {
        "call": (
            "import time\n"
            "def test_call_assertion():\n"
            "    raise AssertionError('call assertion survives timeout')\n"
            "\n\ndef test_ready():\n    assert True\n" + hang
        ),
        "setup": (
            "import time\nimport pytest\n\n\ndef test_earlier_call():\n    assert True\n\n\n"
            "@pytest.fixture\ndef bomb():\n"
            "    raise AssertionError('setup assertion survives timeout')\n"
            "\n\ndef test_setup(bomb):\n    pass\n" + hang
        ),
        "teardown": (
            "import time\nimport pytest\n\n\n@pytest.fixture\ndef bomb():\n    yield\n"
            "    raise AssertionError('teardown assertion survives timeout')\n"
            "\n\ndef test_earlier_call(bomb):\n    assert True\n" + hang
        ),
        "passing": "import time\n\ndef test_complete():\n    assert True\n",
    }
    packets = {}
    for name, body in sources.items():
        suite = suites / name
        suite.mkdir()
        (suite / "test_serial.py").write_text(body)
        record = tmp_path / f"record-{name}"
        extra = (
            [] if name == "passing" else
            [
                "--timeout-seconds",
                "2",
                "--ready-file",
                str(suites / f"armed-{name}"),
                "--armed-timeout-seconds",
                "0.5",
                "--arm-timeout-on",
                str(suites / f"armed-{name}"),
            ]
        )
        result = _record(record, suite, *_serial_identity(), *extra)
        assert result.returncode == 0, result.stdout + result.stderr
        packets[name] = record / "packet.json"

    expected = {
        "call": ("test_call_assertion", "call assertion survives timeout"),
        "setup": ("test_earlier_call", "setup assertion survives timeout"),
        "teardown": ("test_earlier_call", "teardown assertion survives timeout"),
    }
    for name, (nodeid, message) in expected.items():
        packet = json.loads(packets[name].read_text(encoding="utf-8"))
        inventory = packet["inventory"]
        assert inventory[0]["nodeid"].endswith(nodeid)
        assert inventory[-1]["nodeid"].endswith("test_pass_then_hang")
        assert packet["terminal"]["state"] in {"failed", "incomplete"}
        if packet["terminal"]["state"] == "incomplete":
            assert any(reason == "process-timeout" for reason in packet["terminal"]["reasons"])
        else:
            assert any(
                reason == "process-timeout" for reason in packet["terminal"]["reasons"]
            )
        assert any(
            reason.startswith(f"{name}-failed:") for reason in packet["terminal"]["reasons"]
        )
        raw = packet["artifacts"]["child_output"]
        raw_file = packets[name].parent / raw["path"]
        raw_text = raw_file.read_text(encoding="utf-8").rstrip()
        if raw_text != message:
            assert message in raw_text
        assert raw["sha256"] == _sha256(raw_file)

    collection_suite = suites / "collection"
    collection_suite.mkdir()
    (collection_suite / "test_control.py").write_text(
        "import nonexistent_module_ci_evidence_219\n\n\ndef test_never_collected():\n    pass\n"
    )
    collection_record = tmp_path / "record-collection"
    collection = _record(
        collection_record,
        collection_suite,
        *_serial_identity(),
    )
    assert collection.returncode == 0, collection.stdout + collection.stderr
    collection_packet = collection_record / "packet.json"
    collection_document = json.loads(collection_packet.read_text(encoding="utf-8"))
    assert collection_document["terminal"]["state"] == "failed"
    assert "collection-error:test_control.py" in collection_document["terminal"]["reasons"]

    failure = _run(
        "qualification",
        "--packets",
        *[str(packets[name]) for name in ("call", "setup", "teardown", "passing")],
        "--output",
        str(tmp_path / "held.json"),
    )
    assert failure.returncode == 1
    held = json.loads((tmp_path / "held.json").read_text(encoding="utf-8"))
    assert held["schema"] == QUALIFICATION_SCHEMA
    assert held["optimization_released"] is False
    assert held["complete_passing_control"] is True
    phases = {row["phase"] for row in held["failures"]}
    assert {"call", "setup", "teardown"} <= phases
    assert any(row["timeout"] for row in held["failures"])
    assert all(row["assertion"] for row in held["failures"])
    for name, (_, message) in expected.items():
        rows = [row for row in held["failures"] if row["phase"] == name]
        assert rows
        row = rows[0]
        assert message in row["assertion"]
        assert row["packet_sha256"] == _sha256(packets[name])
        child = json.loads(packets[name].read_text(encoding="utf-8"))["artifacts"]["child_output"]
        assert row["raw_output_sha256"] == child["sha256"]

    collection_failure = _run(
        "qualification",
        "--packets",
        str(packets["passing"]),
        str(collection_packet),
        "--output",
        str(tmp_path / "collection-held.json"),
    )
    assert collection_failure.returncode == 1
    collection_held = json.loads((tmp_path / "collection-held.json").read_text(encoding="utf-8"))
    assert collection_held["optimization_released"] is False
    assert collection_held["complete_passing_control"] is True
    collection_row = next(
        row
        for row in collection_held["failures"]
        if row["terminal_reason"] == "collection-error:test_control.py"
    )
    assert collection_row["assertion"] == "failed: exit-2; collection-error:test_control.py"

    passing = _run(
        "qualification",
        "--packets",
        str(packets["passing"]),
        "--output",
        str(tmp_path / "released.json"),
    )
    assert passing.returncode == 0
    released = json.loads((tmp_path / "released.json").read_text(encoding="utf-8"))
    assert released["optimization_released"] is True
    assert released["complete_passing_control"] is True
