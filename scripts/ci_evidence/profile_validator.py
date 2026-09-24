"""Bounded stdlib profiling and baseline reporting for spec validation.

US3 profiles the real in-process validator over the corpus it is handed.  It
enumerates members fresh, does not sample or alter validation behavior, records
cProfile work for ``_check_frontmatter`` and ``read_roadmap``, and keeps raw
file-read cost separate from YAML-parse cost.  Baseline reporting consumes
immutable profile exports and a US2 delivery report, names every missing
source of authority, and refuses savings claims from local fixtures or the
30--40 minute estimate.

The profiler reads its inputs and writes only the named output.  It uses only
the standard library plus the repository's existing validator.
"""

from __future__ import annotations

import argparse
import cProfile
import hashlib
import json
import platform
import pstats
import statistics
import sys
import time
from pathlib import Path

import yaml

PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile/1"
BASELINE_SCHEMA = "ergane.ci-evidence.validator-baseline/1"
MIN_MATCHED_OBSERVATIONS = 5
REFUSAL_EXIT = 2


class Refusal(Exception):
    """A declared input the reporter cannot honor; nothing is written."""


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _canonical(document) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_text(text: str) -> str:
    return _sha256_bytes(text.encode("utf-8"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_hash(root: Path, relative: str) -> str | None:
    path = root / relative
    if not path.is_file():
        return None
    return _sha256_file(path)


class _Instrumentation:
    """Count actual reads and YAML parses and time them independently."""

    def __init__(self) -> None:
        self.raw_file_reads = 0
        self.yaml_parses = 0
        self.raw_read_seconds = 0.0
        self.yaml_parse_seconds = 0.0
        self._original_read_text = Path.read_text
        self._original_safe_load = yaml.safe_load

    def __enter__(self) -> "_Instrumentation":
        instrumentation = self

        def counting_read_text(self: Path, *args, **kwargs):
            started = time.perf_counter()
            try:
                return instrumentation._original_read_text(self, *args, **kwargs)
            finally:
                instrumentation.raw_file_reads += 1
                instrumentation.raw_read_seconds += (
                    time.perf_counter() - started
                )

        def counting_safe_load(stream):
            started = time.perf_counter()
            try:
                return instrumentation._original_safe_load(stream)
            finally:
                instrumentation.yaml_parses += 1
                instrumentation.yaml_parse_seconds += (
                    time.perf_counter() - started
                )

        Path.read_text = counting_read_text  # type: ignore[method-assign]
        yaml.safe_load = counting_safe_load
        return self

    def __exit__(self, *_) -> None:
        Path.read_text = self._original_read_text  # type: ignore[method-assign]
        yaml.safe_load = self._original_safe_load


def _relative_profile_name(path: str) -> str:
    parts = Path(path).parts
    if len(parts) >= 3 and parts[-3:-2] == ("factory",):
        return "/".join(parts[-3:])
    return "/".join(Path(path).parts[-2:])


def _profile_symbols(profiler: cProfile.Profile) -> list[dict]:
    """Extract cumulative cProfile evidence for the two named validator seams."""
    wanted = {
        ("factory/spec/layers.py", "_check_frontmatter"),
        ("factory/roadmap/models.py", "read_roadmap"),
    }
    symbols = []
    stats = pstats.Stats(profiler).stats
    for (filename, line_number, function_name), value in stats.items():
        name = (Path(filename).as_posix().replace("/factory/", "factory/"), function_name)
        if name not in wanted:
            # pstats normally stores absolute paths; map a trailing factory path.
            relative = Path(filename).parts
            if len(relative) >= 3 and relative[-3] == "factory":
                name = ("/".join(relative[-3:]), function_name)
        if name not in wanted:
            continue
        call_count, primitive_calls, self_seconds, cumulative_seconds, _ = value
        symbols.append(
            {
                "file": name[0],
                "function": name[1],
                "line": line_number,
                "call_count": call_count,
                "primitive_calls": primitive_calls,
                "self_seconds": round(self_seconds, 9),
                "cumulative_seconds": round(cumulative_seconds, 9),
            }
        )
    missing = {name for name in wanted if name not in {
        (entry["file"], entry["function"]) for entry in symbols
    }}
    if missing:
        raise Refusal(f"profiler did not observe required symbols: {sorted(missing)}")
    return sorted(symbols, key=lambda entry: (entry["file"], entry["function"]))


def _control_hashes() -> dict[str, dict]:
    controls = {
        "089-corpus-fixes": "tests/test_089_validate_checks_fixes.py",
        "102-corpus-verdict": "tests/test_102_unprovable_criteria.py",
        "133-corpus-parity": "tests/test_133_us4_corpus_parity.py",
    }
    hashes = {}
    for control, relative in controls.items():
        value = _source_hash(Path(__file__).resolve().parents[2], relative)
        hashes[control] = {
            "test_file": relative,
            "source_sha256": value if value is not None else "unavailable: source missing",
        }
    return hashes


def _corpus_members(specs_root: Path) -> list[Path]:
    if not specs_root.is_dir():
        raise Refusal(f"specs root {specs_root} is not a directory")
    return sorted(
        entry
        for entry in specs_root.iterdir()
        if entry.is_dir() and (entry / "spec.md").is_file()
    )


def _corpus_source_hashes(members: list[Path]) -> str:
    joined = "\n".join(
        f"{entry.name}\n{_sha256_file(entry / 'spec.md')}" for entry in members
    )
    return _sha256_text(joined)


def _environment_identity(argv: list[str]) -> dict:
    from os import environ, getcwd

    selected = {
        key: environ[key]
        for key in ("PATH", "PYTHONPATH", "VIRTUAL_ENV", "UV_PYTHON")
        if key in environ
    }
    return {
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "executable": sys.executable,
        "working_directory": getcwd(),
        "selected_variables": selected,
        "variables_sha256": _sha256_text(_canonical(sorted(environ.items()))),
    }


def _unavailable(field: str) -> str:
    return f"unavailable: {field} not supplied"


def profile_corpus(
    specs_root: Path | str,
    target_repo: Path | str,
    *,
    revision: str | None = None,
    command: list[str] | None = None,
    repository: str | None = None,
    source_head: str | None = None,
    event_sha: str | None = None,
    workflow: str | None = None,
    run_id: str | None = None,
    attempt: str | None = None,
    job_id: str | None = None,
    runner: str | None = None,
) -> dict:
    """Profile every validator member and return an immutable export."""
    from factory.spec.composition import validate_spec

    specs_root = Path(specs_root)
    target_repo = Path(target_repo)
    members = _corpus_members(specs_root)
    if not members:
        raise Refusal(f"specs root {specs_root} enumerates no spec directories")
    command = command if command is not None else [sys.executable, str(Path(__file__).resolve())]
    revision = revision if revision is not None else "unavailable: revision not supplied"
    values = {
        "repository": repository,
        "source_head": source_head,
        "event_sha": event_sha,
        "workflow": workflow,
        "run_id": run_id,
        "attempt": attempt,
        "job_id": job_id,
        "runner": runner,
    }
    identity = {
        key: value if value is not None else _unavailable(key)
        for key, value in values.items()
    }
    identity["checkout_sha"] = revision
    identity["schema"] = "ergane.ci-evidence.identity/1"

    started = _utc_now()
    monotonic_started = time.perf_counter()
    outcome_counts = {"pass": 0, "fail": 0}
    durations: list[float] = []
    finding_counts: dict[str, dict[str, int]] = {}
    checked_layers: set[str] = set()
    checked_counts: dict[str, int] = {}
    refused_member_layers: list[set[str]] = []
    skipped_counts: dict[str, int] = {}
    skipped_reasons: dict[str, set[str]] = {}
    instrumentation = _Instrumentation()
    profiler = cProfile.Profile()
    with instrumentation:
        profiler.enable()
        for spec_dir in members:
            member_started = time.perf_counter()
            report = validate_spec(
                spec_dir,
                target_repo=str(target_repo),
                specs_root=str(specs_root),
            )
            durations.append(time.perf_counter() - member_started)
            outcome = report.verdict
            outcome_counts[outcome] += 1
            refused_member_layers.append(
                {
                    finding.layer
                    for finding in report.findings
                    if finding.severity == "refusal"
                }
            )
            checked_layers.update(report.checked)
            for layer in report.checked:
                checked_counts[layer] = checked_counts.get(layer, 0) + 1
            for skip in report.skipped:
                skipped_counts[skip["layer"]] = (
                    skipped_counts.get(skip["layer"], 0) + 1
                )
                skipped_reasons.setdefault(skip["layer"], set()).add(
                    skip["reason"]
                )
            for finding in report.findings:
                layer = finding_counts.setdefault(
                    finding.layer, {"refusal": 0, "advisory": 0}
                )
                layer[finding.severity] += 1
        profiler.disable()
    finished = _utc_now()
    elapsed = time.perf_counter() - monotonic_started

    phase_outcomes = {}
    for layer in sorted(checked_layers):
        refusal = sum(layer in refused for refused in refused_member_layers)
        advisory = finding_counts.get(layer, {}).get("advisory", 0)
        phase_outcomes[layer] = {
            "pass": checked_counts.get(layer, 0) - refusal,
            "fail": refusal,
            "advisory": advisory,
            "skipped": skipped_counts.get(layer, 0),
        }
    for layer in sorted(skipped_reasons):
        phase_outcomes[layer] = {
            "pass": 0,
            "fail": 0,
            "skipped": skipped_counts.get(layer, 0),
            "reasons": sorted(skipped_reasons[layer]),
        }
    source_hashes = {}
    for relative in (
        "scripts/ci_evidence/profile_validator.py",
        "docs/ci/measurement.md",
        "scripts/ci_evidence/delivery.py",
        "scripts/ci_evidence/pytest_record.py",
        "scripts/ci_evidence/record_serial.py",
    ):
        value = _source_hash(Path.cwd(), relative)
        if value is not None:
            source_hashes[relative] = value
    report = {
        "schema": PROFILE_SCHEMA,
        "identity": identity,
        "command": {
            "argv": command,
            "target": str(target_repo.resolve()),
            "specs_root": str(specs_root.resolve()),
            "profile_mode": "cProfile",
        },
        "environment": _environment_identity(command),
        "corpus": {
            "member_count": len(members),
            "members": [entry.name for entry in members],
            "enumeration": "fresh at each run",
            "sampling": "none",
            "source_digest": _corpus_source_hashes(members),
        },
        "counters": {
            "raw_file_reads": instrumentation.raw_file_reads,
            "yaml_parses": instrumentation.yaml_parses,
        },
        "costs": {
            "raw_read_seconds": round(instrumentation.raw_read_seconds, 9),
            "yaml_parse_seconds": round(instrumentation.yaml_parse_seconds, 9),
            "unit": "seconds",
        },
        "profile": {
            "symbols": _profile_symbols(profiler),
            "counter_separation": {
                "raw_file_reads": instrumentation.raw_file_reads,
                "raw_read_seconds": round(
                    instrumentation.raw_read_seconds, 9
                ),
                "yaml_parses": instrumentation.yaml_parses,
                "yaml_parse_seconds": round(
                    instrumentation.yaml_parse_seconds, 9
                ),
            },
            "phase_outcomes": phase_outcomes,
            "controls": _control_hashes(),
        },
        "outcomes": outcome_counts,
        "process": {
            "utc_started": started,
            "utc_finished": finished,
            "monotonic_elapsed_seconds": round(elapsed, 9),
            "duration_units": "seconds",
            "timestamps": "cross-process identity only; durations are monotonic",
        },
        "provenance": {"source_hashes": source_hashes},
    }
    report["profile_sha256"] = _sha256_text(
        _canonical({key: value for key, value in report.items() if key != "profile_sha256"})
    )
    return report


def _load_document(path: Path, label: str) -> dict:
    if not path.is_file():
        raise Refusal(f"{label} document {path} does not exist")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise Refusal(f"{label} export {path} is not readable JSON: {error}") from error


def _profile_hash(document: dict) -> str:
    payload = {key: value for key, value in document.items() if key != "profile_sha256"}
    return _sha256_text(_canonical(payload))


def _all_pr_intervals(delivery_report: dict) -> list[dict]:
    rows = []
    for pr in delivery_report.get("prs", []):
        for name, interval in pr.get("intervals", {}).items():
            rows.append({"pr": pr["pr"], "interval": name, "value": interval})
    return rows


def _unknown_intervals(delivery_report: dict) -> list[str]:
    unknown = []
    for pr in delivery_report.get("prs", []):
        for name, interval in pr.get("intervals", {}).items():
            if interval is None and name not in unknown:
                unknown.append(name)
    return unknown


def _delivery_outcomes(delivery_report: dict) -> dict[str, int]:
    outcomes: dict[str, int] = {}
    for pr in delivery_report.get("prs", []) + delivery_report.get(
        "one_time_qualification", {}
    ).get("prs", []):
        for job in pr.get("jobs", []):
            conclusion = job.get("conclusion", "unknown")
            outcomes[conclusion] = outcomes.get(conclusion, 0) + 1
    return outcomes


def _median_and_range(values: list[float]) -> tuple[float | None, float | None]:
    if not values:
        return None, None
    return round(statistics.median(values), 6), round(max(values) - min(values), 6)


def _delivery_outcomes(delivery_report: dict) -> dict[str, int]:
    outcomes: dict[str, int] = {}
    for pr in delivery_report.get("prs", []) + delivery_report.get(
        "one_time_qualification", {}
    ).get("prs", []):
        for job in pr.get("jobs", []):
            conclusion = job.get("conclusion", "unknown")
            outcomes[conclusion] = outcomes.get(conclusion, 0) + 1
    return outcomes


def _rebuild_job_attempt_count(delivery_report: dict) -> int:
    return sum(
        1
        for pr in delivery_report.get("prs", [])
        for attempt_key in pr.get("attempt_keys", [])
        if int(attempt_key.split("/", 2)[1]) != 1
    )


def build_baseline_report(
    selection: dict,
    profiles: list[dict],
    delivery_report: dict | None,
    *,
    selection_path: Path | None = None,
    delivery_path: Path | None = None,
) -> dict:
    """Evaluate frozen profile and delivery evidence without inventing savings."""
    if selection.get("schema") != BASELINE_SCHEMA:
        raise Refusal(
            f"selection schema {selection.get('schema')!r} is not "
            f"{BASELINE_SCHEMA!r}"
        )
    hashes_by_document = [_profile_hash(document) for document in profiles]
    declared_hashes = [row.get("profile_sha256") for row in selection.get("observations", [])]
    if declared_hashes != hashes_by_document:
        raise Refusal("selection observations do not exactly match profile order and hashes")
    if len({*hashes_by_document}) != len(profiles):
        raise Refusal("profile exports contain duplicate hashes")

    outcomes: dict[str, int] = {}
    matched_rows: list[dict] = []
    matched_runner_minutes: list[float] = []
    delivery_index: dict[tuple, dict] = {}
    if delivery_report is not None:
        for pr in delivery_report.get("prs", []):
            for attempt_key in pr.get("attempt_keys", []):
                run_id, attempt, job_id = attempt_key.split("/", 2)
                delivery_index[(str(pr["pr"]), run_id, attempt, job_id)] = pr

    for observation, document in zip(selection.get("observations", []), profiles):
        outcome = document["outcomes"].get("pass") and not document[
            "outcomes"
        ].get("fail")
        outcome_name = "pass" if outcome else "fail"
        outcomes[outcome_name] = outcomes.get(outcome_name, 0) + 1
        reference = observation.get("delivery_ref")
        if reference and delivery_report is not None:
            key = (
                str(reference.get("pr")),
                str(reference.get("run_id")),
                str(reference.get("attempt")),
                str(reference.get("job_id")),
            )
            pr = delivery_index.get(key)
            if pr is not None and pr.get("head_sha") == document["identity"].get(
                "checkout_sha"
            ):
                job = next(
                    row
                    for row in pr["jobs"]
                    if row["attempt_key"] == "/".join(key[1:])
                )
                matched_rows.append(
                    {
                        "profile_sha256": observation["profile_sha256"],
                        "pr": key[0],
                        "runner_minutes": job["runner_minutes"],
                    }
                )
                matched_runner_minutes.append(job["runner_minutes"])

    delivery_sealed = bool(delivery_report and delivery_report.get("sealed"))
    authentic = selection.get("source") == "authentic_hosted"
    matched = len(matched_rows) if authentic and delivery_sealed else 0
    eligible = matched >= MIN_MATCHED_OBSERVATIONS

    runner_minutes = [
        row["runner_minutes"] for row in matched_rows
    ]
    median_minutes, range_minutes = _median_and_range(runner_minutes)
    evidence_required = []
    if not authentic or matched < MIN_MATCHED_OBSERVATIONS:
        evidence_required.append(
            "at_least_five_authentic_hosted_matched_observations"
        )
    if not delivery_sealed:
        evidence_required.append("complete_delivery_inputs")
    evidence_required.append("candidate_observations")

    source_hashes = {
        "profiles": hashes_by_document,
    }
    if selection_path is not None:
        source_hashes["selection.json"] = _sha256_file(selection_path)
    if delivery_path is not None:
        source_hashes["delivery.json"] = _sha256_file(delivery_path)

    one_time = (delivery_report or {}).get("one_time_qualification", {})
    one_time_minutes = one_time.get("runner_minutes")
    queue_minutes = [
        pr["intervals"]["pr_to_merge"]["minutes"]
        for pr in (delivery_report or {}).get("prs", [])
        if pr.get("intervals", {}).get("pr_to_merge") is not None
    ]
    queue_median, queue_range = _median_and_range(queue_minutes)
    return {
        "schema": BASELINE_SCHEMA,
        "source": selection.get("source", "unknown"),
        "command": selection.get("command", "unavailable: command not supplied"),
        "delivery_command": selection.get(
            "delivery_command", "unavailable: command not supplied"
        ),
        "sample_counts": {"profiles": len(profiles), "matched": matched},
        "outcomes": outcomes,
        "delivery_outcomes": _delivery_outcomes(delivery_report or {}),
        "delivery_metrics": {
            "unit": "minutes",
            "median_runner_minutes": median_minutes,
            "range_runner_minutes": range_minutes,
            "queue_effects": _all_pr_intervals(delivery_report or {}),
            "unknown_intervals": _unknown_intervals(delivery_report or {}),
        },
        "queue_effects": {
            "pr_to_merge_minutes": queue_median,
            "pr_to_merge_range_minutes": queue_range,
            "intervals": _all_pr_intervals(delivery_report or {}),
            "unknown_intervals": _unknown_intervals(delivery_report or {}),
            "wall_minutes": (delivery_report or {}).get("totals", {}).get(
                "wall_minutes"
            ),
            "unsuccessful_runner_minutes": (delivery_report or {})
            .get("totals", {})
            .get("unsuccessful_runner_minutes"),
            "shared_runner_minutes": (delivery_report or {})
            .get("totals", {})
            .get("shared_runner_minutes"),
            "rebuild_or_retry_job_attempts": _rebuild_job_attempt_count(
                delivery_report or {}
            ),
        },
        "unknown_intervals": _unknown_intervals(delivery_report or {}),
        "one_time_cost": {
            "unit": "minutes",
            "runner_minutes": one_time_minutes,
            "separate_from_rollout": True,
        },
        "rollout_comparison": {
            "state": "baseline_only",
            "eligible": eligible,
            "matched_observations": matched,
            "required_matched_observations": MIN_MATCHED_OBSERVATIONS,
            "measured_savings": None,
            "reason": (
                "baseline only; candidate observations are required"
                if eligible
                else "matched authentic hosted evidence is incomplete"
            ),
            "target": "30-40 minutes: not measured",
            "fixture_savings_claim_allowed": False,
        },
        "evidence_required": evidence_required,
        "source_hashes": source_hashes,
    }


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="profile_validator.py",
        description="Profile the real validator or evaluate frozen baseline evidence.",
    )
    parser.add_argument(
        "--report",
        action="store_true",
        help="evaluate exported baseline evidence instead of running a profile",
    )
    parser.add_argument("--selection")
    parser.add_argument("--profiles", nargs="*")
    parser.add_argument("--delivery")
    parser.add_argument("--target")
    parser.add_argument("--specs-root")
    parser.add_argument("--revision")
    parser.add_argument("--repository")
    parser.add_argument("--source-head")
    parser.add_argument("--event-sha")
    parser.add_argument("--workflow")
    parser.add_argument("--run-id")
    parser.add_argument("--attempt")
    parser.add_argument("--job-id")
    parser.add_argument("--runner")
    parser.add_argument("--output", required=True)
    return parser.parse_args(argv)


def _write_atomic(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def _run_report(args) -> tuple[str, Path]:
    if args.selection is None or args.profiles is None:
        raise Refusal("--report requires --selection and --profiles")
    selection_path = Path(args.selection)
    profile_paths = [Path(value) for value in args.profiles]
    delivery_path = Path(args.delivery) if args.delivery else None
    out_path = Path(args.output)
    sources = [selection_path, *profile_paths]
    if delivery_path is not None:
        sources.append(delivery_path)
    if out_path.resolve() in (path.resolve() for path in sources):
        raise Refusal("--output collides with an evidence input")
    selection = _load_document(selection_path, "baseline selection")
    profiles = [
        _load_document(path, "profile") for path in profile_paths
    ]
    delivery_report = (
        _load_document(delivery_path, "delivery") if delivery_path else None
    )
    report = build_baseline_report(
        selection,
        profiles,
        delivery_report,
        selection_path=selection_path,
        delivery_path=delivery_path,
    )
    return json.dumps(report, sort_keys=True, indent=2) + "\n", out_path


def _run_profile(args) -> tuple[str, Path]:
    if args.target is None or args.specs_root is None:
        raise Refusal("profile mode requires --target and --specs-root")
    if args.revision is None:
        raise Refusal("profile mode requires an explicit --revision")
    out_path = Path(args.output) / "profile.json"
    if out_path.resolve().exists():
        raise Refusal(f"profile output {out_path} already exists")
    report = profile_corpus(
        Path(args.specs_root),
        Path(args.target),
        revision=args.revision,
        command=sys.argv[1:],
        repository=args.repository,
        source_head=args.source_head or args.revision,
        event_sha=args.event_sha,
        workflow=args.workflow,
        run_id=args.run_id,
        attempt=args.attempt,
        job_id=args.job_id,
        runner=args.runner,
    )
    return json.dumps(report, sort_keys=True, indent=2) + "\n", out_path


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        if args.report:
            body, out_path = _run_report(args)
        else:
            body, out_path = _run_profile(args)
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    _write_atomic(out_path, body)
    print(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
