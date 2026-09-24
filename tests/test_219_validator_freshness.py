"""US1: bounded frontmatter reuse must never replace a fresh validator read.

Each scenario keeps the declared public validation surface observable while
proving that only the accepted parse hotspot is reused. Inputs are rebuilt in
this test's temporary tree, parser and reader seams are counted, and an
uncached reference is recomputed after every mutation.
"""

from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml

from factory.roadmap.models import read_roadmap


REPO_ROOT = Path(__file__).resolve().parent.parent
FIXTURE_TARGET = REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "target-repo"
FIXTURE_TRIO = (
    REPO_ROOT / "tests" / "fixtures" / "spec_validate" / "clean-specs" / "001-clean-trio"
)
ARTIFACT = (
    REPO_ROOT
    / "specs"
    / "219-validator-optimization-preserves-fresh-evidence"
    / "artifacts"
    / "us1-evidence.md"
)


def test_evidence_names_measured_hotspot_without_overclaiming() -> None:
    """T001. The committed record carries the measured old/new work only."""
    assert ARTIFACT.is_file(), f"missing bounded evidence artifact: {ARTIFACT}"
    evidence = ARTIFACT.read_text(encoding="utf-8")

    required = (
        "`yaml.safe_load`",
        "old YAML parses",
        "new YAML parses",
        "unchanged public results",
        "repeatable",
        "does not invent",
        "overall latency",
        "read_roadmap",
        "_check_frontmatter",
    )
    missing = [term for term in required if term not in evidence]
    assert not missing, f"evidence lacks required terms: {missing}"

    assert "overall latency improved" not in evidence
    assert "30 percent" not in evidence


@dataclass
class _SeamCounts:
    reads: int = 0
    parses: int = 0


def _write_spec(
    specs_root: Path,
    name: str,
    *,
    state: str = "ready",
    deps: list[str] | None = None,
    fixes: list[str] | None = None,
    body: str = "# first",
) -> None:
    directory = specs_root / name
    directory.mkdir(parents=True, exist_ok=True)
    dependencies = ""
    if deps:
        dependencies = "depends_on_landed:\n" + "".join(
            f"  - {dependency}\n" for dependency in deps
        )
    declared_fixes = ""
    if fixes:
        declared_fixes = "fixes:\n" + "".join(
            f"  - {finding_key}\n" for finding_key in fixes
        )
    (directory / "spec.md").write_text(
        f"---\nstate: {state}\n{dependencies}{declared_fixes}---\n\n{body}\n",
        encoding="utf-8",
    )


def _entries(roadmap) -> list[tuple[str, str, list[str]]]:
    return [
        (entry.spec_dir, entry.state.value, list(entry.depends_on_landed))
        for entry in roadmap.entries
    ]


def _error_rows(error: Exception) -> list[tuple[str, str, str]]:
    return [(row.rule, row.spec_dir, row.problem) for row in error.findings]


def test_current_corpus_and_ordered_errors_never_trust_metadata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T002. Content, enumeration and cross-validation stay fresh per run."""
    from factory.roadmap.models import RoadmapError

    counts = _SeamCounts()

    original_read_text = Path.read_text
    original_safe_load = yaml.safe_load

    def counting_read_text(path: Path, *args, **kwargs):
        counts.reads += 1
        return original_read_text(path, *args, **kwargs)

    def counting_safe_load(text: str):
        counts.parses += 1
        return original_safe_load(text)

    monkeypatch.setattr(Path, "read_text", counting_read_text)
    monkeypatch.setattr(yaml, "safe_load", counting_safe_load)

    def uncached_reference() -> list[tuple[str, str, list[str]]] | list:
        reference_root = specs_root.parent / f"{specs_root.name}-reference-{counts.parses}"
        shutil.copytree(specs_root, reference_root, dirs_exist_ok=True)
        try:
            reference = read_roadmap(reference_root)
            return _entries(reference)
        except RoadmapError as error:
            return _error_rows(error)

    def compare_current_to_reference() -> None:
        try:
            current = read_roadmap(specs_root)
            current_rows: list[tuple[str, str, list[str]]] | list = _entries(current)
        except RoadmapError as error:
            current_rows = _error_rows(error)
        assert current_rows == uncached_reference()

    specs_root = tmp_path / "current-corpus"
    specs_root.mkdir()
    _write_spec(specs_root, "alpha", deps=["beta"])
    _write_spec(specs_root, "beta")

    before_reads = counts.reads
    before_parses = counts.parses
    first = read_roadmap(specs_root)
    assert _entries(first) == [("alpha", "ready", ["beta"]), ("beta", "ready", [])]
    assert counts.reads > before_reads
    assert counts.parses > before_parses

    first_reads = counts.reads
    first_parses = counts.parses
    spec_path = specs_root / "alpha" / "spec.md"
    original_stat = spec_path.stat()
    changed = spec_path.read_text(encoding="utf-8").replace(
        "state: ready", "state: draft"
    )
    assert len(changed.encode("utf-8")) == len(
        spec_path.read_text(encoding="utf-8").encode("utf-8")
    )
    spec_path.write_text(changed, encoding="utf-8")
    spec_path.touch()
    os.utime(
        spec_path,
        ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns),
    )

    second = read_roadmap(specs_root)
    assert counts.reads > first_reads
    assert counts.parses > first_parses
    assert _entries(second)[0][:2] == ("alpha", "draft")
    compare_current_to_reference()

    repeat_reads = counts.reads
    repeat_parses = counts.parses
    read_roadmap(specs_root)
    assert counts.reads > repeat_reads
    assert counts.parses == repeat_parses

    _write_spec(specs_root, "gamma")
    third = read_roadmap(specs_root)
    assert [entry.spec_dir for entry in third.entries] == ["alpha", "beta", "gamma"]
    compare_current_to_reference()

    shutil.rmtree(specs_root / "beta")
    try:
        read_roadmap(specs_root)
        raise AssertionError("removing a dependency must still fail fresh")
    except RoadmapError as error:
        assert _error_rows(error) == [
            (
                "dangling_dep",
                "alpha",
                "depends on 'beta', which no spec directory in "
                "this corpus names — an edge to nothing can never be satisfied",
            )
        ]
        compare_current_to_reference()

    shutil.rmtree(specs_root / "gamma")
    (specs_root / "alpha").rename(specs_root / "zeta")
    try:
        read_roadmap(specs_root)
        raise AssertionError("renaming a corpus member must be observed")
    except RoadmapError as error:
        assert _error_rows(error)[0][1] == "zeta"
        compare_current_to_reference()

    _write_spec(specs_root, "alpha", deps=["zeta"])
    _write_spec(specs_root, "zeta", deps=["alpha"])
    try:
        read_roadmap(specs_root)
        raise AssertionError("a new cycle must be checked afresh")
    except RoadmapError as error:
        assert _error_rows(error)[0][0] == "cycle"
        compare_current_to_reference()


def test_all_affected_layers_observe_changes_without_verdict_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T003. A fresh reference and cached call agree only when current."""
    import factory.roadmap.models as models
    import factory.spec.layers as layers
    from factory.spec import validate_spec
    from tests.test_133_us3_validate_spec_composition import (
        _seed_store,
        monkeypatch_env,
    )

    monkeypatch_env(monkeypatch, tmp_path / "runtime-root", tmp_path)
    _seed_store(tmp_path / "runtime-root" / "doctor.db", ["us1/known"])

    specs_root = tmp_path / "specs"
    spec_dir = specs_root / "001-clean-trio"
    shutil.copytree(FIXTURE_TRIO, spec_dir)
    target_repo = tmp_path / "target"
    shutil.copytree(FIXTURE_TARGET, target_repo)

    def call() -> object:
        return validate_spec(
            spec_dir,
            target_repo=str(target_repo),
            specs_root=str(specs_root),
        )

    def fresh() -> tuple[object, object]:
        current = call()
        models._clear_frontmatter_cache()
        return current, call()

    first = call()
    repeat = call()
    assert repeat == first

    source_path = spec_dir / "spec.md"
    source_text = source_path.read_text(encoding="utf-8")
    source_path.write_text(
        f"{source_text}\nERGANE-TODO: source layer changed.\n", encoding="utf-8"
    )
    changed, reference = fresh()
    assert changed == reference
    assert changed != first

    target_manifest = target_repo / "ergane.yaml"
    target_manifest.unlink()
    changed, reference = fresh()
    assert changed == reference
    assert changed != first
    target_manifest.write_text(
        "version: 2\nruntime: bwrap\ngates:\n  smoke: \"bash gates/smoke.sh\"\n",
        encoding="utf-8",
    )

    original_load_personas = layers.load_personas
    monkeypatch.setattr(layers, "load_personas", lambda: {})
    changed, reference = fresh()
    assert changed == reference
    assert changed != first
    layers.load_personas = original_load_personas

    (spec_dir / "tasks.md").write_text(
        "# Tasks\n\n## Phase 1: User Story 1\n\n- [ ] omitted\n",
        encoding="utf-8",
    )
    changed, reference = fresh()
    assert changed == reference
    assert changed != first

    source_path.write_text(
        source_text.replace(
            "state: draft", "state: draft\nfixes: [us1/unknown]"
        ),
        encoding="utf-8",
    )
    changed, reference = fresh()
    assert changed == reference
    assert any(finding.layer == "fixes" for finding in changed.refusals)


def test_bounded_reuse_is_isolated_bounded_and_fresh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T004. Roots, semantics, mutation, failures and bounds stay separate."""
    import factory.roadmap.models as models
    from factory.roadmap.models import _Findings, _parse_frontmatter, read_roadmap

    parses = 0
    original_safe_load = yaml.safe_load

    def counting_safe_load(text: str):
        nonlocal parses
        parses += 1
        return original_safe_load(text)

    monkeypatch.setattr(yaml, "safe_load", counting_safe_load)

    first = _parse_frontmatter(
        "state: ready\nfixes: [shared]\n",
        "same",
        _Findings(),
        cache_namespace="root-a",
    )
    second = _parse_frontmatter(
        "state: ready\nfixes: [shared]\n",
        "same",
        _Findings(),
        cache_namespace="root-a",
    )
    assert first == second
    first["fixes"].append("caller-one")
    first["extra"] = "mutated"
    assert second["fixes"] == ["shared"]
    assert "extra" not in second

    root_a = tmp_path / "root-a"
    root_b = tmp_path / "root-b"
    for root in (root_a, root_b):
        _write_spec(root, "alpha", fixes=["shared"])
    read_roadmap(root_a)
    parses_after_root_a = parses
    read_roadmap(root_b)
    assert parses == parses_after_root_a + 1
    read_roadmap(root_a)
    assert parses == parses_after_root_a + 1

    malformed_first = _Findings()
    malformed_second = _Findings()
    parses_before_malformed = parses
    assert (
        _parse_frontmatter(
            "state: [", "bad", malformed_first, cache_namespace="root-bad"
        )
        is None
    )
    assert (
        _parse_frontmatter(
            "state: [", "bad", malformed_second, cache_namespace="root-bad"
        )
        is None
    )
    assert parses == parses_before_malformed + 2
    assert [row.problem for row in malformed_first.collected] == [
        row.problem for row in malformed_second.collected
    ]

    valid_block = "state: ready\nfixes: [changed]\n"
    _parse_frontmatter(valid_block, "same", _Findings(), cache_namespace="semantics")
    original_loader = yaml.safe_load
    monkeypatch.setattr(yaml, "safe_load", lambda text: "not-a-mapping")
    changed_findings = _Findings()
    assert (
        _parse_frontmatter(
            valid_block, "same", changed_findings, cache_namespace="semantics"
        )
        is None
    )
    assert changed_findings.collected[0].rule == "non_mapping"
    monkeypatch.setattr(yaml, "safe_load", original_loader)

    large_block = "state: ready\nfixes:\n  - " + ("x" * 65_536) + "\n"
    parses_before_large = parses
    large_first = _Findings()
    large_second = _Findings()
    _parse_frontmatter(large_block, "large", large_first, cache_namespace="large")
    _parse_frontmatter(large_block, "large", large_second, cache_namespace="large")
    assert parses == parses_before_large + 2
    assert large_first.collected == []

    bounded_root = tmp_path / "bounded"
    for index in range(1025):
        _write_spec(bounded_root, f"{index:04}", state="landed")
    read_roadmap(bounded_root)
    assert len(models._frontmatter_cache) == 1_024
    assert models._frontmatter_cache_bytes <= 8 * 1_024 * 1_024

    for index in range(137):
        payload_block = f"state: ready\nfixes:\n  - x{index:03}{'x' * 60_000}\n"
        _parse_frontmatter(
            payload_block,
            f"payload-{index:03}",
            _Findings(),
            cache_namespace="payload-bound",
        )
    assert len(models._frontmatter_cache) <= 1_024
    assert models._frontmatter_cache_bytes <= 8 * 1_024 * 1_024
    assert models._frontmatter_cache_bytes > 8_000_000

    root = tmp_path / "concurrent"
    _write_spec(root, "shared", fixes=["shared"])
    read_roadmap(root)
    parses_before_threads = parses
    results: list[list[object]] = []
    errors: list[BaseException] = []
    barrier = threading.Barrier(8)

    def runner() -> None:
        try:
            barrier.wait()
            roadmap = read_roadmap(root)
            results.append(list(roadmap.entries))
        except BaseException as error:
            errors.append(error)

    threads = [threading.Thread(target=runner) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert len(results) == 8
    assert all(result == results[0] for result in results)
    assert any(entry.fixes == ["shared"] for entry in results[0])
    assert parses == parses_before_threads
