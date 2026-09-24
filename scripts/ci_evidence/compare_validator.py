#!/usr/bin/env python3
"""Compare validator executions from separate trees and report bounded profiles."""

from __future__ import annotations

import argparse
import cProfile
import copy
import hashlib
import json
import os
import pstats
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import yaml


COMPARISON_SCHEMA = "ergane.ci-evidence.validator-comparison/1"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile-comparison/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"
SOURCE_FILES = (
    "factory/cli/errors.py",
    "factory/cli/main.py",
    "factory/cli/nouns/spec.py",
    "factory/config.py",
    "factory/doctor/store.py",
    "factory/doctor/triage.py",
    "factory/roadmap/models.py",
    "factory/spec/anchors.py",
    "factory/spec/composition.py",
    "factory/spec/evidence.py",
    "factory/spec/layers.py",
    "factory/spec/refinement.py",
    "factory/spec/report.py",
    "factory/verify/criteria.py",
    "factory/workgraph/derive.py",
    "factory/workgraph/prompt.py",
    "factory/workgraph/worktree.py",
    "pyproject.toml",
    "uv.lock",
)


class Refusal(Exception):
    """A declared input the driver cannot honor; nothing is published."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_hashes(root: Path) -> dict[str, str | None]:
    return {
        relative: _sha256_file(root / relative) if (root / relative).is_file() else None
        for relative in SOURCE_FILES
    }


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _corpus_members(specs_root: Path) -> list[Path]:
    if not specs_root.is_dir():
        raise Refusal(f"specs root {specs_root} is not a directory")
    return sorted(
        entry
        for entry in specs_root.iterdir()
        if entry.is_dir() and (entry / "spec.md").is_file()
    )


def _corpus_identity(specs_root: Path) -> dict[str, Any]:
    members = _corpus_members(specs_root)
    files = []
    for member in members:
        files.append(
            {
                "name": member.name,
                "spec_sha256": _sha256_file(member / "spec.md"),
                "plan_sha256": _sha256_file(member / "plan.md")
                if (member / "plan.md").is_file()
                else None,
                "tasks_sha256": _sha256_file(member / "tasks.md")
                if (member / "tasks.md").is_file()
                else None,
            }
        )
    return {
        "specs_root": str(specs_root),
        "member_count": len(members),
        "members": [entry["name"] for entry in files],
        "files": files,
        "membership_sha256": hashlib.sha256(
            json.dumps([entry["name"] for entry in files], sort_keys=True).encode()
        ).hexdigest(),
        "contents_sha256": hashlib.sha256(
            json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
    }


def _canonical(document: Any) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _execution_summary_hash(execution: dict[str, Any]) -> str:
    payload = {
        "members": execution["members"],
    }
    return _sha256_text(_canonical(payload))


def _normalize_text(value: str, substitutions: list[tuple[str, str]]) -> str:
    for prefix, token in substitutions:
        if prefix:
            value = value.replace(prefix, token)
    return value


def _normalize_paths(document: Any, substitutions: list[tuple[str, str]]) -> Any:
    if isinstance(document, str):
        return _normalize_text(document, substitutions)
    if isinstance(document, list):
        return [_normalize_paths(entry, substitutions) for entry in document]
    if isinstance(document, dict):
        return {
            key: _normalize_paths(value, substitutions) for key, value in document.items()
        }
    return document


def _report_document(report: Any) -> dict[str, Any]:
    evidence = report.judge_evidence
    return {
        "verdict": report.verdict,
        "findings": [
            {
                "layer": finding.layer,
                "message": finding.message,
                "severity": finding.severity,
            }
            for finding in report.findings
        ],
        "refusals": [
            {"layer": finding.layer, "message": finding.message, "severity": finding.severity}
            for finding in report.refusals
        ],
        "advisories": [
            {"layer": finding.layer, "message": finding.message, "severity": finding.severity}
            for finding in report.advisories
        ],
        "information": [
            {"layer": finding.layer, "message": finding.message}
            for finding in report.information
        ],
        "skipped": list(report.skipped),
        "checked": list(report.checked),
        "judge_evidence": evidence.as_dict() if evidence is not None else None,
    }


def _drive_cli(spec_dir: Path, target_repo: Path, specs_root: Path) -> dict[str, Any]:
    import contextlib
    import io

    from factory.cli.main import main

    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = main(
                [
                    "spec",
                    "validate",
                    "--json",
                    "--target-repo",
                    str(target_repo),
                    "--specs-root",
                    str(specs_root),
                    str(spec_dir),
                ]
            )
        except SystemExit as request:
            code = 0 if request.code is None else int(request.code)
    stdout_text = stdout.getvalue()
    try:
        document = json.loads(stdout_text)
    except json.JSONDecodeError as error:
        raise Refusal(f"CLI emitted invalid JSON for {spec_dir.name}: {error}") from error
    return {
        "exit_status": code,
        "stdout": stdout_text,
        "stderr": stderr.getvalue(),
        "document": document,
    }


def _isolate_store(store: Path) -> None:
    from factory.doctor import cli as doctor_cli

    os.environ["ERGANE_ROOT"] = str(store)
    os.environ.pop("FACTORY_ROOT", None)
    doctor_cli.LEGACY_FACTORY_ROOT = store / "legacy-runtime-root"


def _worker_execution(root: Path, specs_root: Path, target_repo: Path) -> dict[str, Any]:
    from factory.spec import validate_spec

    members = _corpus_members(specs_root)
    if not members:
        raise Refusal(f"specs root {specs_root} enumerates no spec directories")
    execution = {
        "worker_root": str(root),
        "process_id": os.getpid(),
        "executable": sys.executable,
        "members": [],
    }
    for spec_dir in members:
        report = validate_spec(
            spec_dir, target_repo=str(target_repo), specs_root=str(specs_root)
        )
        execution["members"].append(
            {
                "name": spec_dir.name,
                "library": _report_document(report),
                "cli": _drive_cli(spec_dir, target_repo, specs_root),
            }
        )
    return execution


def _profile_symbol_counts(profiler: cProfile.Profile) -> list[dict[str, Any]]:
    wanted = (("factory/spec/layers.py", "_check_frontmatter"), ("factory/roadmap/models.py", "read_roadmap"))
    values = []
    for (filename, line, function), value in pstats.Stats(profiler).stats.items():
        relative = Path(filename).as_posix()
        for wanted_file, wanted_function in wanted:
            if relative.endswith(wanted_file) and function == wanted_function:
                values.append(
                    {
                        "file": wanted_file,
                        "function": wanted_function,
                        "line": line,
                        "call_count": value[0],
                        "self_seconds": value[2],
                        "cumulative_seconds": value[3],
                    }
                )
    missing = {function for _, function in wanted} - {
        entry["function"] for entry in values
    }
    if missing:
        raise Refusal(f"profile did not observe required symbols: {sorted(missing)}")
    return values


class _Instrumentation:
    """Count and time actual file reads and YAML parses without changing them."""

    def __init__(self) -> None:
        self.read_count = 0
        self.yaml_parse_count = 0
        self.read_seconds = 0.0
        self.yaml_parse_seconds = 0.0
        self._read_text = Path.read_text
        self._safe_load = yaml.safe_load

    def __enter__(self) -> "_Instrumentation":
        driver = self

        def read_text(path: Path, *args: Any, **kwargs: Any):
            started = time.perf_counter()
            try:
                return driver._read_text(path, *args, **kwargs)
            finally:
                driver.read_count += 1
                driver.read_seconds += time.perf_counter() - started

        def safe_load(stream: Any):
            started = time.perf_counter()
            try:
                return driver._safe_load(stream)
            finally:
                driver.yaml_parse_count += 1
                driver.yaml_parse_seconds += time.perf_counter() - started

        Path.read_text = read_text  # type: ignore[method-assign]
        yaml.safe_load = safe_load
        return self

    def __exit__(self, *args: Any) -> None:
        Path.read_text = self._read_text  # type: ignore[method-assign]
        yaml.safe_load = self._safe_load


def _profile_execution(
    root: Path, specs_root: Path, target_repo: Path, repeats: int
) -> dict[str, Any]:
    from factory.roadmap import models as roadmap_models
    from factory.spec import validate_spec

    members = _corpus_members(specs_root)
    if not members:
        raise Refusal(f"specs root {specs_root} enumerates no spec directories")
    clear_cache = getattr(roadmap_models, "_clear_frontmatter_cache", None)
    runs = []
    for _ in range(repeats):
        if clear_cache is not None:
            clear_cache()
        instrumentation = _Instrumentation()
        profiler = cProfile.Profile()
        started = time.perf_counter()
        with instrumentation, profiler:
            for spec_dir in members:
                validate_spec(
                    spec_dir, target_repo=str(target_repo), specs_root=str(specs_root)
                )
        runs.append(
            {
                "read_count": instrumentation.read_count,
                "yaml_parse_count": instrumentation.yaml_parse_count,
                "read_seconds": instrumentation.read_seconds,
                "yaml_parse_seconds": instrumentation.yaml_parse_seconds,
                "wall_seconds": time.perf_counter() - started,
                "symbols": _profile_symbol_counts(profiler),
            }
        )
    summary = {}
    for field in (
        "read_count",
        "yaml_parse_count",
        "read_seconds",
        "yaml_parse_seconds",
        "wall_seconds",
    ):
        values = [run[field] for run in runs]
        summary[field] = {
            "median": statistics.median(values),
            "minimum": min(values),
            "maximum": max(values),
            "variance": statistics.pvariance(values),
        }
    return {
        "worker_root": str(root),
        "process_id": os.getpid(),
        "executable": sys.executable,
        "runs": runs,
        "summary": summary,
    }


def _defaults(candidate_root: Path, reference_root: Path) -> tuple[Path, Path]:
    return candidate_root / "specs", reference_root / "specs"


def _resolve_pair(
    candidate_root: Path,
    reference_root: Path,
    candidate_value: Path | str | None,
    reference_value: Path | str | None,
) -> tuple[Path, Path]:
    candidate_default, reference_default = _defaults(candidate_root, reference_root)
    candidate = Path(candidate_value) if candidate_value is not None else candidate_default
    reference = Path(reference_value) if reference_value is not None else reference_default
    return candidate.resolve(), reference.resolve()


def _run_worker(
    script: Path,
    *,
    root: Path,
    specs_root: Path,
    target_repo: Path,
    runtime_root: Path,
    output: Path,
    profile: bool,
    repeats: int,
) -> dict[str, Any]:
    command = [
        sys.executable,
        str(script),
        "--worker",
        "--root",
        str(root),
        "--specs-root",
        str(specs_root),
        "--target-repo",
        str(target_repo),
        "--runtime-root",
        str(runtime_root),
        "--output",
        str(output),
    ]
    if profile:
        command.extend(["--profile", "--repeats", str(repeats)])
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(root)
    environment["ERGANE_ROOT"] = str(runtime_root)
    environment["FACTORY_ROOT"] = ""
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        command,
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise Refusal(
            f"worker for {root} exited {completed.returncode}: {completed.stderr.strip()}"
        )
    with output.open(encoding="utf-8") as stream:
        return json.load(stream)


def _common(
    candidate_root: Path,
    reference_root: Path,
    candidate_specs_root: Path | str | None,
    reference_specs_root: Path | str | None,
    candidate_target_repo: Path | str | None,
    reference_target_repo: Path | str | None,
) -> tuple[Path, Path, Path, Path, Path, Path, Path]:
    candidate_root = candidate_root.resolve()
    reference_root = reference_root.resolve()
    if candidate_root == reference_root:
        raise Refusal("reference and candidate must be separate trees")
    candidate_specs, reference_specs = _resolve_pair(
        candidate_root,
        reference_root,
        candidate_specs_root,
        reference_specs_root,
    )
    candidate_target = Path(candidate_target_repo or candidate_root).resolve()
    reference_target = Path(reference_target_repo or reference_root).resolve()
    return (
        candidate_root,
        reference_root,
        candidate_specs,
        reference_specs,
        candidate_target,
        reference_target,
        Path(__file__).resolve(),
    )


def _worker_document(
    root: Path,
    specs_root: Path,
    target_repo: Path,
    runtime_root: Path,
    *,
    profile: bool,
    repeats: int,
) -> dict[str, Any]:
    document: dict[str, Any] = {
        "worker_root": str(root),
        "specs_root": str(specs_root),
        "target_repo": str(target_repo),
        "process_id": os.getpid(),
        "environment": {
            "executable": sys.executable,
            "python_version": sys.version.split()[0],
        },
        "source_hashes": _source_hashes(root),
        "corpus": _corpus_identity(specs_root),
    }
    if profile:
        document["profile"] = _profile_execution(root, specs_root, target_repo, repeats)
    else:
        _isolate_store(runtime_root)
        document["execution"] = _worker_execution(root, specs_root, target_repo)
    return document


def _compare_member(reference: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    name = reference["name"]
    differences = []
    for channel in (
        "verdict",
        "findings",
        "refusals",
        "advisories",
        "information",
        "skipped",
        "checked",
        "judge_evidence",
    ):
        if reference["library"][channel] != candidate["library"][channel]:
            differences.append(
                f"member {name}: library {channel}: "
                f"{_canonical(reference['library'][channel])} != "
                f"{_canonical(candidate['library'][channel])}"
            )
    for channel in ("exit_status", "stdout", "stderr", "document"):
        if reference["cli"][channel] != candidate["cli"][channel]:
            differences.append(
                f"member {name}: cli {channel}: "
                f"{_canonical(reference['cli'][channel])} != "
                f"{_canonical(candidate['cli'][channel])}"
            )
    return differences


def compare_execution_results(reference: dict[str, Any], candidate: dict[str, Any]) -> list[str]:
    """Compare two already-serialized execution documents by corpus and channel."""
    differences: list[str] = []
    reference_names = [member["name"] for member in reference["members"]]
    candidate_names = [member["name"] for member in candidate["members"]]
    if reference_names != candidate_names:
        differences.append(
            "corpus: reference enumerated "
            f"{_canonical(reference_names)}; candidate enumerated {_canonical(candidate_names)}"
        )
    by_name = {member["name"]: member for member in candidate["members"]}
    for member in reference["members"]:
        candidate_member = by_name.get(member["name"])
        if candidate_member is None:
            continue
        differences.extend(_compare_member(member, candidate_member))
    return differences


def run_comparison(
    candidate_root: Path | str,
    reference_root: Path | str,
    *,
    candidate_specs_root: Path | str | None = None,
    reference_specs_root: Path | str | None = None,
    candidate_target_repo: Path | str | None = None,
    reference_target_repo: Path | str | None = None,
    runtime_root: Path | str | None = None,
) -> dict[str, Any]:
    """Run both validators in separate processes and compare every channel."""
    candidate_root, reference_root, candidate_specs, reference_specs, candidate_target, reference_target, script = _common(
        Path(candidate_root),
        Path(reference_root),
        candidate_specs_root,
        reference_specs_root,
        candidate_target_repo,
        reference_target_repo,
    )
    if runtime_root is not None:
        temporary = None
        runtime = Path(runtime_root).resolve()
    else:
        temporary = tempfile.TemporaryDirectory(prefix="ergane-validator-parity-")
        runtime = Path(temporary.name).resolve()
    try:
        candidate_store = runtime / "candidate" / "findings"
        reference_store = runtime / "reference" / "findings"
        candidate_store.mkdir(parents=True)
        reference_store.mkdir(parents=True)
        candidate_document = _run_worker(
            script,
            root=candidate_root,
            specs_root=candidate_specs,
            target_repo=candidate_target,
            runtime_root=candidate_store,
            output=runtime / "candidate.json",
            profile=False,
            repeats=0,
        )
        reference_document = _run_worker(
            script,
            root=reference_root,
            specs_root=reference_specs,
            target_repo=reference_target,
            runtime_root=reference_store,
            output=runtime / "reference.json",
            profile=False,
            repeats=0,
        )
        substitutions = [
            (str(candidate_store), "<findings-store>"),
            (str(reference_store), "<findings-store>"),
            (str(candidate_specs), "<specs-root>"),
            (str(reference_specs), "<specs-root>"),
            (str(candidate_target), "<target-repo>"),
            (str(reference_target), "<target-repo>"),
            (str(candidate_root), "<candidate-root>"),
            (str(reference_root), "<reference-root>"),
        ]
        for side, root_path in (
            (candidate_document, candidate_root),
            (reference_document, reference_root),
        ):
            side["execution"] = _normalize_paths(side["execution"], substitutions)
            side["execution"]["worker_root"] = str(root_path)
            side["execution"]["public_results_sha256"] = _execution_summary_hash(
                side["execution"]
            )
        candidate = candidate_document["execution"]
        reference = reference_document["execution"]
        differences = compare_execution_results(reference, candidate)
        return {
            "schema": COMPARISON_SCHEMA,
            "candidate": candidate,
            "reference": reference,
            "candidate_identity": {
                key: candidate_document[key]
                for key in ("source_hashes", "corpus")
            },
            "reference_identity": {
                key: reference_document[key]
                for key in ("source_hashes", "corpus")
            },
            "findings_store_paths": {
                "candidate": str(candidate_store),
                "reference": str(reference_store),
            },
            "inputs_match": candidate_document["corpus"]["contents_sha256"]
            == reference_document["corpus"]["contents_sha256"],
            "locked_environment_matches": (
                candidate_document["environment"]["executable"]
                == reference_document["environment"]["executable"]
                and candidate_document["environment"]["python_version"]
                == reference_document["environment"]["python_version"]
                and candidate_document["source_hashes"]["uv.lock"]
                == reference_document["source_hashes"]["uv.lock"]
            ),
            "public_results_sha256": {
                "candidate": candidate["public_results_sha256"],
                "reference": reference["public_results_sha256"],
            },
            "equal": not differences,
            "differences": differences,
        }
    finally:
        if temporary is not None:
            temporary.cleanup()


def run_profiles(
    candidate_root: Path | str,
    reference_root: Path | str,
    *,
    candidate_specs_root: Path | str | None = None,
    reference_specs_root: Path | str | None = None,
    candidate_target_repo: Path | str | None = None,
    reference_target_repo: Path | str | None = None,
    repeats: int = 3,
    runtime_root: Path | str | None = None,
) -> dict[str, Any]:
    """Run matched before/after profiles in separate worker processes."""
    if repeats < 3:
        raise Refusal("profile comparison requires at least three repeats")
    candidate_root, reference_root, candidate_specs, reference_specs, candidate_target, reference_target, script = _common(
        Path(candidate_root),
        Path(reference_root),
        candidate_specs_root,
        reference_specs_root,
        candidate_target_repo,
        reference_target_repo,
    )
    if runtime_root is not None:
        temporary = None
        runtime = Path(runtime_root).resolve()
    else:
        temporary = tempfile.TemporaryDirectory(prefix="ergane-validator-profile-")
        runtime = Path(temporary.name).resolve()
    try:
        candidate_document = _run_worker(
            script,
            root=candidate_root,
            specs_root=candidate_specs,
            target_repo=candidate_target,
            runtime_root=runtime / "candidate",
            output=runtime / "candidate.json",
            profile=True,
            repeats=repeats,
        )
        reference_document = _run_worker(
            script,
            root=reference_root,
            specs_root=reference_specs,
            target_repo=reference_target,
            runtime_root=runtime / "reference",
            output=runtime / "reference.json",
            profile=True,
            repeats=repeats,
        )
        return {
            "schema": PROFILE_SCHEMA,
            "repeats": repeats,
            "candidate": candidate_document["profile"],
            "reference": reference_document["profile"],
            "corpus": candidate_document["corpus"],
            "inputs_match": candidate_document["corpus"]["contents_sha256"]
            == reference_document["corpus"]["contents_sha256"],
            "locked_environment_matches": (
                candidate_document["profile"]["executable"]
                == reference_document["profile"]["executable"]
                and candidate_document["source_hashes"]["uv.lock"]
                == reference_document["source_hashes"]["uv.lock"]
            ),
            "source_hashes": {
                "candidate": candidate_document["source_hashes"],
                "reference": reference_document["source_hashes"],
            },
        }
    finally:
        if temporary is not None:
            temporary.cleanup()


def evaluate_qualification(record: dict[str, Any]) -> dict[str, Any]:
    """Refuse release when the complete serial gate is not a clean pass."""
    focused = record.get("focused", {})
    serial = record.get("serial", {})
    reasons: list[str] = []
    if focused.get("status") != "pass":
        reasons.append("the focused qualification did not pass")
    if serial.get("status") != "pass":
        reasons.append("the complete serial run did not pass")
    if serial.get("complete") is not True:
        reasons.append("the complete serial run did not terminate")
    if serial.get("assertion_failures"):
        reasons.append("earlier assertion failures remain visible")
    if serial.get("contention"):
        reasons.append("contention evidence remains visible")
    return {
        "schema": QUALIFICATION_SCHEMA,
        "held": bool(reasons),
        "reasons": reasons,
    }


def _argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--profile", action="store_true")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--specs-root", type=Path)
    parser.add_argument("--target-repo", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--candidate-root", type=Path)
    parser.add_argument("--reference-root", type=Path)
    parser.add_argument("--candidate-specs-root", type=Path)
    parser.add_argument("--reference-specs-root", type=Path)
    parser.add_argument("--candidate-target-repo", type=Path)
    parser.add_argument("--reference-target-repo", type=Path)
    parser.add_argument("--qualification-input", type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Drive the worker, comparison, profile or qualification modes."""
    arguments = _argument_parser().parse_args(argv)
    if arguments.worker:
        if arguments.root is None or arguments.output is None:
            raise Refusal("worker mode requires --root and --output")
        document = _worker_document(
            arguments.root.resolve(),
            arguments.specs_root.resolve(),
            arguments.target_repo.resolve(),
            arguments.runtime_root.resolve(),
            profile=arguments.profile,
            repeats=arguments.repeats,
        )
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(_canonical(document), encoding="utf-8")
        return 0
    if arguments.qualification_input is not None:
        document = evaluate_qualification(
            json.loads(arguments.qualification_input.read_text(encoding="utf-8"))
        )
    elif arguments.profile:
        if arguments.candidate_root is None or arguments.reference_root is None:
            raise Refusal("profile mode requires candidate and reference roots")
        document = run_profiles(
            arguments.candidate_root,
            arguments.reference_root,
            candidate_specs_root=arguments.candidate_specs_root,
            reference_specs_root=arguments.reference_specs_root,
            candidate_target_repo=arguments.candidate_target_repo,
            reference_target_repo=arguments.reference_target_repo,
            repeats=arguments.repeats,
        )
    else:
        if arguments.candidate_root is None or arguments.reference_root is None:
            raise Refusal("comparison mode requires candidate and reference roots")
        document = run_comparison(
            arguments.candidate_root,
            arguments.reference_root,
            candidate_specs_root=arguments.candidate_specs_root,
            reference_specs_root=arguments.reference_specs_root,
            candidate_target_repo=arguments.candidate_target_repo,
            reference_target_repo=arguments.reference_target_repo,
        )
    destination = arguments.output or sys.stdout
    payload = json.dumps(document, sort_keys=True, indent=2)
    if destination is sys.stdout:
        print(payload)
    else:
        Path(destination).write_text(payload, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
