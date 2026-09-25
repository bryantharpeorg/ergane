"""Independent old/new validator comparison, profile evaluation, and holds.

The comparison executes the real library and CLI faces in two separate trees
and processes.  The reference tree is detached from the pinned pre-US1
revision; the candidate is the declared candidate root.  Every side gets its
own copy of the input corpus and target repository and its own findings-store
root.  Path strings are normalized only against those declared prefixes; the
ordering and semantics of every report field are compared unchanged.

The module uses only standard-library code and the repository's existing
validator, profiler and serial recorder schemas.  It writes only the output
path named on its command line; no corpus is copied into the committed diff.
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path


BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_SOURCE_RELATIVE = "factory/roadmap/models.py"
BASELINE_SOURCE_SHA256 = (
    "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
)
PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
PROFILE_CORPUS_SCHEMA = "ergane.ci-evidence.validator-profile-corpus/1"
PROFILE_SCHEMA = "ergane.ci-evidence.validator-profile/1"
SERIAL_SCHEMA = "ergane.ci-evidence.serial/1"
MIN_PROFILE_OBSERVATIONS = 3
REFUSAL_EXIT = 2


class Refusal(Exception):
    """A declared input the driver cannot honor; no comparison is published."""


def _git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=120,
    )


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _corpus_members(specs_root: Path) -> list[Path]:
    if not specs_root.is_dir():
        raise Refusal(f"specs root {specs_root} is not a directory")
    return sorted(
        entry
        for entry in specs_root.iterdir()
        if entry.is_dir() and (entry / "spec.md").is_file()
    )


def _corpus_names(specs_root: Path) -> list[str]:
    return [entry.name for entry in _corpus_members(specs_root)]


def prepare_reference_tree(
    repository_root: Path,
    baseline_revision: str,
    work_dir: Path,
) -> Path:
    """Detach a worktree at the pinned baseline revision and verify its source."""
    repository_root = Path(repository_root).resolve()
    baseline_revision = baseline_revision.lower()
    if len(baseline_revision) != 40 or any(
        character not in "0123456789abcdef" for character in baseline_revision
    ):
        raise Refusal("--revision must name a 40-character commit SHA")

    object_check = _git(repository_root, "cat-file", "-e", f"{baseline_revision}^{{commit}}")
    if object_check.returncode != 0:
        origin = _git(repository_root, "config", "--get", "remote.origin.url")
        if origin.returncode != 0 or not origin.stdout.strip():
            raise Refusal(
                f"baseline commit {baseline_revision} is absent and "
                "remote.origin.url is not declared"
            )
        fetch = _git(
            repository_root, "fetch", "--depth", "1", "origin", baseline_revision
        )
        if fetch.returncode != 0:
            raise Refusal(
                f"fetching only baseline revision {baseline_revision} failed: "
                f"{fetch.stderr.strip()}"
            )
        object_check = _git(
            repository_root, "cat-file", "-e", f"{baseline_revision}^{{commit}}"
        )
        if object_check.returncode != 0:
            raise Refusal(
                f"origin does not carry baseline revision {baseline_revision}"
            )

    source_object = _git(
        repository_root, "show", f"{baseline_revision}:{BASELINE_SOURCE_RELATIVE}"
    )
    if source_object.returncode != 0:
        raise Refusal(
            f"baseline revision {baseline_revision} does not contain "
            f"{BASELINE_SOURCE_RELATIVE}"
        )
    source_hash = hashlib.sha256(source_object.stdout.encode("utf-8")).hexdigest()
    if source_hash != BASELINE_SOURCE_SHA256:
        raise Refusal(
            f"baseline {BASELINE_SOURCE_RELATIVE} SHA-256 is {source_hash}, not "
            f"the pinned {BASELINE_SOURCE_SHA256}"
        )

    work_dir.mkdir(parents=True, exist_ok=True)
    reference_root = work_dir / "reference-checkout"
    if reference_root.exists():
        shutil.rmtree(reference_root)
    created = _git(
        repository_root, "worktree", "add", "--detach", str(reference_root), baseline_revision
    )
    if created.returncode != 0:
        if "missing but already registered worktree" not in created.stderr:
            raise Refusal(f"baseline worktree creation failed: {created.stderr.strip()}")
        _git(repository_root, "worktree", "prune")
        created = _git(
            repository_root, "worktree", "add", "--detach", str(reference_root), baseline_revision
        )
        if created.returncode != 0:
            raise Refusal(f"baseline worktree creation failed: {created.stderr.strip()}")
    head = _git(reference_root, "rev-parse", "HEAD")
    if (
        head.returncode != 0
        or head.stdout.strip() != baseline_revision
        or _sha256_file(reference_root / BASELINE_SOURCE_RELATIVE)
        != BASELINE_SOURCE_SHA256
    ):
        shutil.rmtree(reference_root, ignore_errors=True)
        _git(repository_root, "worktree", "prune")
        raise Refusal(
            f"detached baseline checkout did not verify revision {baseline_revision}"
        )
    return reference_root


_WORKER_SOURCE = r'''
import contextlib
import dataclasses
import io
import json
import sys
from pathlib import Path

from factory.cli.errors import EXIT_OK, EXIT_USER
from factory.cli.main import main
from factory.spec import validate_spec


def normalize(value, prefixes):
    if isinstance(value, str):
        for old, marker in sorted(prefixes.items(), key=lambda row: len(row[0]), reverse=True):
            if old:
                value = value.replace(old, marker)
        return value
    if isinstance(value, dict):
        return {key: normalize(item, prefixes) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize(item, prefixes) for item in value]
    if isinstance(value, tuple):
        return [normalize(item, prefixes) for item in value]
    return value


def normalize_text(value, prefixes):
    for old, marker in sorted(prefixes.items(), key=lambda row: (len(row[0]), row[0]), reverse=True):
        if old:
            value = value.replace(old, marker)
    return value


def enumerate_members(specs_root):
    return sorted(
        entry for entry in Path(specs_root).iterdir()
        if entry.is_dir() and (entry / "spec.md").is_file()
    )


def drive_cli(spec_dir, target_repo, specs_root):
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = main([
                "spec", "validate", "--json",
                "--target-repo", target_repo,
                "--specs-root", specs_root,
                str(spec_dir),
            ])
        except SystemExit as requested:
            code = 0 if requested.code is None else int(requested.code)
    return code, stdout.getvalue(), stderr.getvalue()


def serialize_report(report):
    payload = dataclasses.asdict(report)
    evidence = getattr(report, "judge_evidence", None)
    if evidence is not None and hasattr(evidence, "as_dict"):
        payload["judge_evidence"] = evidence.as_dict()
    return json.loads(json.dumps(payload, sort_keys=True, default=repr))


args = json.loads(sys.argv[1])
specs_root = Path(args["specs_root"])
target_repo = str(args["target_repo"])
members = enumerate_members(specs_root)
prefixes = args["normalize_prefixes"]
output = {"schema": args["schema"], "corpus_members": [entry.name for entry in members], "members": []}

for member in members:
    report = validate_spec(
        member,
        target_repo=target_repo,
        specs_root=str(specs_root),
    )
    library = serialize_report(report)
    code, raw_stdout, raw_stderr = drive_cli(member, target_repo, str(specs_root))
    document = None
    document_error = None
    try:
        document = json.loads(raw_stdout)
    except json.JSONDecodeError as error:
        document_error = str(error)
    if document is not None:
        document = normalize(document, prefixes)
    output["members"].append({
        "name": member.name,
        "library": normalize(library, prefixes),
        "cli": {
            "stdout": normalize_text(raw_stdout, prefixes),
            "stderr": normalize_text(raw_stderr, prefixes),
            "exit_status": code,
            "document": document,
            "document_error": document_error,
        },
        "cli_library_diffs": [],
    })

print(json.dumps(output, sort_keys=True))
'''


def _execution_environment(runtime_root: Path) -> dict[str, str]:
    environment = dict(__import__("os").environ)
    environment["ERGANE_ROOT"] = str(runtime_root.resolve())
    for forbidden in ("FACTORY_ROOT", "PYTHONPATH", "ERGANE_EVIDENCE_STORE_ALLOW_REAL"):
        environment.pop(forbidden, None)
    return environment


def _prepare_execution_roots(
    side: str,
    source_root: Path,
    target_repo: Path,
    specs_root: Path,
    work_dir: Path,
) -> tuple[Path, Path, Path]:
    side_root = work_dir / side
    corpus_root = side_root / "corpus"
    target_root = side_root / "target"
    runtime_root = side_root / "runtime"
    source_root.mkdir(parents=True, exist_ok=True)
    runtime_root.mkdir(parents=True, exist_ok=True)
    shutil.copytree(specs_root, corpus_root, symlinks=True, dirs_exist_ok=True)
    target_root.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copytree(
            target_repo,
            target_root,
            symlinks=True,
            dirs_exist_ok=True,
            copy_function=_copy_or_link,
        )
    except OSError:
        shutil.copytree(target_repo, target_root, symlinks=True, dirs_exist_ok=True)
    return corpus_root, target_root, runtime_root


def _copy_or_link(source, destination):
    source_path = Path(source)
    if source_path.is_file():
        try:
            destination_path = Path(destination)
            if destination_path.exists():
                destination_path.unlink()
            os.link(source_path, destination_path)
            return
        except OSError:
            pass
    shutil.copy2(source, destination)


def _execute_side(
    side: str,
    execution_root: Path,
    corpus_root: Path,
    target_root: Path,
    runtime_root: Path,
    timeout_seconds: float,
) -> dict:
    prefixes = {
        str(corpus_root.resolve()): f"<{side}:corpus>",
        str(target_root.resolve()): f"<{side}:target>",
        str(runtime_root.resolve()): f"<{side}:runtime>",
        str(execution_root.resolve()): f"<{side}:root>",
    }
    payload = json.dumps(
        {
            "schema": "ergane.ci-evidence.validator-parity-worker/1",
            "target_repo": str(target_root.resolve()),
            "specs_root": str(corpus_root.resolve()),
            "normalize_prefixes": prefixes,
        },
        sort_keys=True,
    )
    completed = subprocess.run(
        [sys.executable, "-c", _WORKER_SOURCE, payload],
        cwd=execution_root,
        env=_execution_environment(runtime_root),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if completed.returncode != 0:
        raise Refusal(
            f"{side} validator process exited {completed.returncode}: "
            f"{completed.stderr.strip()}"
        )
    try:
        result = json.loads(completed.stdout.splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as error:
        raise Refusal(f"{side} validator worker did not emit JSON: {error}") from error
    if result.get("schema") != "ergane.ci-evidence.validator-parity-worker/1":
        raise Refusal(f"{side} validator worker returned an unexpected schema")
    for member in result["members"]:
        member["cli_library_diffs"] = _library_cli_diffs(member)
        _canonicalize_member_root_markers(member)
    return result


def _library_cli_diffs(member: dict) -> list[str]:
    library = member["library"]
    document = member["cli"]["document"]
    diffs: list[str] = []
    if member["cli"]["document_error"]:
        diffs.append(f"cli-document: {member['cli']['document_error']}")
    if document is None:
        return diffs
    if document.get("findings") != library["findings"]:
        diffs.append("findings")
    if document.get("checked") != library["checked"]:
        diffs.append("checked")
    if document.get("skipped") != library["skipped"]:
        diffs.append("skipped")
    if [(note["layer"], note["message"]) for note in document.get("information", [])] != [
        (note["layer"], note["message"]) for note in library.get("information", [])
    ]:
        diffs.append("information")
    expected_evidence = library["judge_evidence"]
    if document.get("judge_evidence") != expected_evidence:
        diffs.append("judge_evidence")
    expected_exit = 1 if any(
        finding["severity"] == "refusal" for finding in library["findings"]
    ) else 0
    if member["cli"]["exit_status"] != expected_exit:
        diffs.append("exit_status")
    expected_refusals = [
        finding for finding in library["findings"] if finding["severity"] == "refusal"
    ]
    expected_advisories = [
        finding for finding in library["findings"] if finding["severity"] == "advisory"
    ]
    if library["refusals"] != expected_refusals:
        diffs.append("refusals")
    if library["advisories"] != expected_advisories:
        diffs.append("advisories")
    return diffs


def _canonicalize_member_root_markers(member: dict) -> None:
    for marker in ("<reference:", "<candidate:"):
        member["library"] = _replace_markers(member["library"], marker)
        member["cli"] = _replace_markers(member["cli"], marker)


def _replace_markers(value, marker: str):
    if isinstance(value, str):
        return value.replace(marker, "<declared:")
    if isinstance(value, dict):
        return {key: _replace_markers(item, marker) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_markers(item, marker) for item in value]
    if isinstance(value, tuple):
        return tuple(_replace_markers(item, marker) for item in value)
    return value


def compare_roots(
    reference_root: Path,
    candidate_root: Path,
    *,
    target_repo: Path | str,
    specs_root: Path | str,
    work_dir: Path | str,
    candidate_specs_root: Path | str | None = None,
    timeout_seconds: float = 900.0,
) -> dict:
    """Compare one dynamically enumerated corpus in two separate trees."""
    reference_root = Path(reference_root)
    candidate_root = Path(candidate_root)
    target_repo = Path(target_repo)
    specs_root = Path(specs_root)
    work_dir = Path(work_dir)
    if reference_root.resolve() == candidate_root.resolve():
        raise Refusal("reference and candidate execution roots must differ")
    work_dir.mkdir(parents=True, exist_ok=True)
    staged = {}
    for side, root in (
        ("reference", reference_root),
        ("candidate", candidate_root),
    ):
        side_specs_root = specs_root if side == "reference" else (
            candidate_specs_root if candidate_specs_root is not None else specs_root
        )
        corpus, target, runtime = _prepare_execution_roots(
            side, root, target_repo, side_specs_root, work_dir
        )
        staged[side] = {
            "root": root,
            "corpus": corpus,
            "target": target,
            "runtime": runtime,
        }
    reference = _execute_side(
        "reference",
        staged["reference"]["root"],
        staged["reference"]["corpus"],
        staged["reference"]["target"],
        staged["reference"]["runtime"],
        timeout_seconds,
    )
    candidate = _execute_side(
        "candidate",
        staged["candidate"]["root"],
        staged["candidate"]["corpus"],
        staged["candidate"]["target"],
        staged["candidate"]["runtime"],
        timeout_seconds,
    )
    reference_names = reference["corpus_members"]
    candidate_names = candidate["corpus_members"]
    diffs = []
    if reference_names != candidate_names:
        diffs.append(
            f"corpus: reference={reference_names!r}, candidate={candidate_names!r}"
        )
    else:
        for index, (reference_member, candidate_member) in enumerate(
            zip(reference["members"], candidate["members"], strict=True)
        ):
            diffs.extend(
                f"member {reference_member['name']}: {reason}"
                for reason in compare_members(reference_member, candidate_member)
            )
    return {
        "schema": PARITY_SCHEMA,
        "reference": reference,
        "candidate": candidate,
        "diffs": [diff for diff in diffs if diff],
    }


def compare_members(reference_member: dict, candidate_member: dict) -> list[str]:
    """Name every old/new or library/CLI disagreement in one member."""
    reference = copy.deepcopy(reference_member)
    candidate = copy.deepcopy(candidate_member)
    diffs = [f"corpus member: {reference['name']} != {candidate['name']}"]
    if reference["name"] == candidate["name"]:
        diffs = []
        for channel in (
            "refusals",
            "advisories",
            "information",
            "skipped",
            "checked",
            "findings",
            "judge_evidence",
        ):
            if reference["library"].get(channel) != candidate["library"].get(channel):
                diffs.append(channel)
        for channel in ("stdout", "stderr", "exit_status", "document"):
            if reference["cli"].get(channel) != candidate["cli"].get(channel):
                diffs.append(f"cli_{channel}")
        diffs.extend(
            f"reference_cli_library:{reason}" for reason in reference["cli_library_diffs"]
        )
        diffs.extend(
            f"candidate_cli_library:{reason}" for reason in candidate["cli_library_diffs"]
        )
    return diffs


def _profile_worker_source() -> str:
    return r'''
import importlib.util
import json
import sys
from pathlib import Path

arguments = json.loads(sys.argv[1])
path = Path(arguments["profile_script"])
specification = importlib.util.spec_from_file_location("validator_profile", path)
profile_module = importlib.util.module_from_spec(specification)
specification.loader.exec_module(profile_module)
profiles = []
for revision in arguments["revisions"]:
    profiles.append(profile_module.profile_corpus(
        arguments["specs_root"],
        arguments["target_repo"],
        revision=revision,
        command=arguments["command"],
        repository=arguments["repository"],
        source_head=revision,
    ))
print(json.dumps(profiles, sort_keys=True, default=repr))
'''


def run_profiles(
    execution_root: Path,
    *,
    corpus_root: Path,
    target_repo: Path,
    runtime_root: Path,
    revision: str,
    observations: int,
    timeout_seconds: float = 900.0,
) -> dict:
    """Run the existing profiler in one declared tree and process."""
    execution_root = Path(execution_root)
    profile_script = execution_root / "scripts" / "ci_evidence" / "profile_validator.py"
    lock_path = execution_root / "uv.lock"
    if not profile_script.is_file():
        raise Refusal(f"profile script is absent from {execution_root}")
    if not lock_path.is_file():
        raise Refusal(f"dependency lock is absent from {execution_root}")
    payload = json.dumps(
        {
            "profile_script": str(profile_script),
            "target_repo": str(Path(target_repo).resolve()),
            "specs_root": str(Path(corpus_root).resolve()),
            "revisions": [revision] * observations,
            "command": ["compare_validator.py", "profile"],
            "repository": "bryantharpeorg/ergane",
        },
        sort_keys=True,
    )
    completed = subprocess.run(
        [sys.executable, "-c", _profile_worker_source(), payload],
        cwd=execution_root,
        env=_execution_environment(runtime_root),
        capture_output=True,
        text=True,
        timeout=timeout_seconds,
    )
    if completed.returncode != 0:
        raise Refusal(
            f"profile process for {execution_root} exited "
            f"{completed.returncode}: {completed.stderr.strip()}"
        )
    try:
        profiles = json.loads(completed.stdout.splitlines()[-1])
    except (IndexError, json.JSONDecodeError) as error:
        raise Refusal(f"profile worker did not emit JSON: {error}") from error
    return {
        "schema": PROFILE_CORPUS_SCHEMA,
        "revision": revision,
        "dependency_lock": {
            "path": "uv.lock",
            "sha256": _sha256_file(lock_path),
        },
        "profiles": profiles,
    }


def _distribution(values: list[float]) -> dict[str, float | None]:
    finite = [float(value) for value in values if value is not None]
    if not finite:
        return {
            "observations": 0,
            "mean": None,
            "median": None,
            "minimum": None,
            "maximum": None,
            "variance": None,
            "standard_deviation": None,
        }
    return {
        "observations": len(finite),
        "mean": statistics.fmean(finite),
        "median": statistics.median(finite),
        "minimum": min(finite),
        "maximum": max(finite),
        "variance": statistics.pvariance(finite),
        "standard_deviation": statistics.pstdev(finite),
    }


def evaluate_profile_evidence(
    baseline_profiles: list[dict],
    candidate_profiles: list[dict],
    *,
    dependency_locks: list[dict] | None = None,
) -> dict:
    """Evaluate before/after profiles without inventing a delivery claim."""
    reasons: list[str] = []
    if len(baseline_profiles) < MIN_PROFILE_OBSERVATIONS:
        reasons.append(
            f"baseline has {len(baseline_profiles)} observations; "
            f"{MIN_PROFILE_OBSERVATIONS} required"
        )
    if len(candidate_profiles) < MIN_PROFILE_OBSERVATIONS:
        reasons.append(
            f"candidate has {len(candidate_profiles)} observations; "
            f"{MIN_PROFILE_OBSERVATIONS} required"
        )
    baseline = baseline_profiles[0] if baseline_profiles else {}
    candidate = candidate_profiles[0] if candidate_profiles else {}
    matched_environment = bool(
        baseline.get("environment") and candidate.get("environment")
        and all(
            baseline.get("environment", {}).get(key)
            == candidate.get("environment", {}).get(key)
            for key in (
                "python_implementation",
                "python_version",
                "platform",
                "selected_variables",
            )
        )
    )
    if not matched_environment:
        reasons.append("profile environments do not match")
    matched_locks = dependency_locks is None or (
        len(dependency_locks) == 2 and dependency_locks[0] == dependency_locks[1]
    )
    if not matched_locks:
        reasons.append("dependency locks do not match")
    baseline_corpus = baseline.get("corpus", {})
    candidate_corpus = candidate.get("corpus", {})
    matched_corpus = baseline_corpus == candidate_corpus and bool(
        baseline_corpus.get("members")
    )
    if not matched_corpus:
        reasons.append("profile corpora do not match")
    if baseline.get("schema") != PROFILE_SCHEMA or candidate.get("schema") != PROFILE_SCHEMA:
        reasons.append("profile schemas do not match")

    def stable_counts(profiles: list[dict], field: str) -> list[int] | None:
        values = [profile.get("counters", {}).get(field) for profile in profiles]
        if any(value is None for value in values):
            return None
        return [int(value) for value in values]

    baseline_reads = stable_counts(baseline_profiles, "raw_file_reads")
    candidate_reads = stable_counts(candidate_profiles, "raw_file_reads")
    baseline_parses = stable_counts(baseline_profiles, "yaml_parses")
    candidate_parses = stable_counts(candidate_profiles, "yaml_parses")
    if baseline_reads is None or candidate_reads is None:
        reasons.append("raw read counts are absent")
    if baseline_parses is None or candidate_parses is None:
        reasons.append("yaml parse counts are absent")
    raw_unchanged = bool(
        baseline_reads and candidate_reads and set(baseline_reads) == set(candidate_reads)
    )
    if baseline_reads and candidate_reads and not raw_unchanged:
        reasons.append("raw read counts changed")
    if baseline_parses and candidate_parses and min(candidate_parses) >= min(baseline_parses):
        reasons.append("candidate yaml parse count did not decrease")

    distributions: dict[str, dict] = {}
    for field in (
        "raw_read_seconds",
        "yaml_parse_seconds",
    ):
        baseline_values = [
            profile.get("costs", {}).get(field) for profile in baseline_profiles
        ]
        candidate_values = [
            profile.get("costs", {}).get(field) for profile in candidate_profiles
        ]
        distributions[field] = {
            "baseline": _distribution(baseline_values),
            "candidate": _distribution(candidate_values),
        }
    distributions["monotonic_elapsed_seconds"] = {
        "baseline": _distribution(
            [profile.get("process", {}).get("monotonic_elapsed_seconds") for profile in baseline_profiles]
        ),
        "candidate": _distribution(
            [profile.get("process", {}).get("monotonic_elapsed_seconds") for profile in candidate_profiles]
        ),
    }
    baseline_median = distributions["yaml_parse_seconds"]["baseline"]["median"]
    candidate_median = distributions["yaml_parse_seconds"]["candidate"]["median"]
    parse_cost_reduced = bool(
        baseline_median is not None
        and candidate_median is not None
        and candidate_median < baseline_median
    )
    if not parse_cost_reduced:
        reasons.append("median yaml parse time did not decrease")
    supported = (
        matched_environment
        and matched_corpus
        and matched_locks
        and raw_unchanged
        and bool(
            baseline_parses
            and candidate_parses
            and min(candidate_parses) < min(baseline_parses)
        )
        and parse_cost_reduced
        and len(reasons) == 0
    )
    return {
        "schema": "ergane.ci-evidence.validator-profile-evaluation/1",
        "matched": {
            "environment": matched_environment,
            "corpus": matched_corpus,
            "dependency_lock": matched_locks,
        },
        "selected_work": {
            "baseline_yaml_parses": min(baseline_parses) if baseline_parses else None,
            "candidate_yaml_parses": min(candidate_parses) if candidate_parses else None,
            "baseline_raw_file_reads": min(baseline_reads) if baseline_reads else None,
            "candidate_raw_file_reads": min(candidate_reads) if candidate_reads else None,
            "raw_file_reads_unchanged": raw_unchanged,
        },
        "distributions": distributions,
        "claim": {
            "reduction_supported": supported,
            "reasons": sorted(reasons),
            "target": "selected YAML parse work",
            "delivery_target": "30-40 minutes: not measured",
            "fixture_savings_claim_allowed": False,
        },
    }


def evaluate_qualification_evidence(focused_report: dict, serial_packet: dict) -> dict:
    """Hold optimization unless complete serial evidence qualifies it."""
    if serial_packet.get("schema") != SERIAL_SCHEMA:
        raise Refusal("serial evidence must use the 218 serial packet schema")
    process = serial_packet.get("process", {})
    terminal = serial_packet.get("terminal", {})
    failures = []
    for entry in serial_packet.get("inventory", []):
        call = entry.get("call") or {}
        if call.get("outcome") in {"failed", "error"}:
            failures.append(
                {
                    "test": entry.get("nodeid"),
                    "outcome": call.get("outcome"),
                    "terminal_evidence": [
                        reason
                        for reason in terminal.get("reasons", [])
                        if entry.get("nodeid") in reason
                    ],
                }
            )
    timeout = {
        "status": process.get("status"),
        "reasons": [reason for reason in terminal.get("reasons", []) if "timeout" in reason],
    }
    contention = [
        reason
        for reason in terminal.get("reasons", [])
        if "contention" in reason.lower()
    ]
    complete = terminal.get("state") == "complete" and process.get("status") == "completed"
    passed = process.get("exit_code") == 0
    focused_pass = focused_report.get("focused_pass") is True
    optimization_held = not (focused_pass and complete and passed)
    return {
        "schema": "ergane.ci-evidence.validator-qualification/1",
        "focused_pass": focused_pass,
        "optimization_held": optimization_held,
        "serial": {
            "terminal_state": terminal.get("state"),
            "process_status": process.get("status"),
            "exit_code": process.get("exit_code"),
            "timeout_evidence": timeout,
            "contention_evidence": contention,
        },
        "earlier_assertion_failures": failures,
    }


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="compare_validator.py",
        description="Run independent old/new validator parity and profile controls.",
    )
    parser.add_argument("--candidate-root", type=Path, default=Path.cwd())
    parser.add_argument("--target", type=Path, required=True)
    parser.add_argument("--specs-root", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True)
    parser.add_argument("--baseline-revision", default=BASELINE_REVISION)
    parser.add_argument("--timeout-seconds", type=float, default=900.0)
    parser.add_argument("--observations", type=int, default=MIN_PROFILE_OBSERVATIONS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("parity", "profile"), default="parity")
    return parser.parse_args(argv)


def _write_atomic(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


def main(argv=None) -> int:
    args = _parse_args(argv)
    try:
        if args.mode == "profile":
            reference_root = prepare_reference_tree(
                args.candidate_root, args.baseline_revision, args.work_dir
            )
            profile_work_dir = args.work_dir / "profile-inputs"
            reference_inputs = _prepare_execution_roots(
                "reference", reference_root, args.target, args.specs_root, profile_work_dir
            )
            candidate_inputs = _prepare_execution_roots(
                "candidate", args.candidate_root, args.target, args.specs_root, profile_work_dir
            )
            reference = run_profiles(
                reference_root,
                corpus_root=reference_inputs[0],
                target_repo=reference_inputs[1],
                runtime_root=reference_inputs[2],
                revision=args.baseline_revision,
                observations=args.observations,
                timeout_seconds=args.timeout_seconds,
            )
            candidate = run_profiles(
                args.candidate_root,
                corpus_root=candidate_inputs[0],
                target_repo=candidate_inputs[1],
                runtime_root=candidate_inputs[2],
                revision=_git(args.candidate_root, "rev-parse", "HEAD").stdout.strip()
                or "unavailable",
                observations=args.observations,
                timeout_seconds=args.timeout_seconds,
            )
            body = {
                "reference": reference,
                "candidate": candidate,
                "evaluation": evaluate_profile_evidence(
                    reference["profiles"],
                    candidate["profiles"],
                    dependency_locks=[
                        reference["dependency_lock"],
                        candidate["dependency_lock"],
                    ],
                ),
            }
        else:
            reference_root = prepare_reference_tree(
                args.candidate_root, args.baseline_revision, args.work_dir
            )
            body = compare_roots(
                reference_root,
                args.candidate_root,
                target_repo=args.target,
                specs_root=args.specs_root,
                work_dir=args.work_dir,
                timeout_seconds=args.timeout_seconds,
            )
    except Refusal as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    _write_atomic(args.output, json.dumps(body, sort_keys=True, indent=2) + "\n")
    print(args.output)
    if args.mode == "profile":
        return 0 if body["evaluation"]["claim"]["reduction_supported"] else 1
    return 0 if not body.get("diffs") else 1


if __name__ == "__main__":
    raise SystemExit(main())
