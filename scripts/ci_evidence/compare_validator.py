"""Bounded independent validator parity, profile and qualification evidence.

The parity command stages a candidate and the pinned baseline revision into
separate trees, overlays the same freshly enumerated corpus onto both, gives
each side its own findings store, and runs the real library and CLI in separate
processes.  Profile mode keeps immutable validator exports side by side and
refuses a reduction unless every observation has the same complete identity.
Qualification mode reads genuine recorder packets and holds the optimization on
any failure or incomplete run until a complete passing control exists.

Only standard library and the repository's existing evidence tools are used.
The driver reads its inputs and writes only the explicitly named output plus
fresh evidence under its declared nested work directory.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci_evidence.profile_validator import _corpus_source_hashes  # noqa: E402
from scripts.ci_evidence.record_serial import main as record_serial_main  # E402

PARITY_SCHEMA = "ergane.ci-evidence.validator-parity/1"
PROFILE_PAIR_SCHEMA = "ergane.ci-evidence.validator-profile-pair/1"
QUALIFICATION_SCHEMA = "ergane.ci-evidence.validator-qualification/1"
PROFILE_EXPORT_SCHEMA = "ergane.ci-evidence.validator-profile/1"
BASELINE_REVISION = "787ba8503855dca30a5b67c39feca463d0663666"
BASELINE_MODELS_SHA = "1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e"
MODELS_SOURCE = "factory/roadmap/models.py"
LAYERS_SOURCE = "factory/spec/layers.py"
REFUSAL_EXIT = 2
MISMATCH_EXIT = 1


class Refusal(Exception):
    """A declared input the evidence contract cannot honor."""


class ComparisonMismatch(Exception):
    """An intentionally negative comparison found its declared mismatch."""


@dataclass
class _Stage:
    side: str
    revision: str
    tree: Path
    store: Path
    corpus: Path
    anchor: Path
    process_id: int
    source_sha256: str


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical(document: Any) -> str:
    return json.dumps(document, sort_keys=True, separators=(",", ":"))


def _write_atomic(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n")
    temporary.replace(path)


def _sha(document: dict) -> str:
    return _sha256_bytes(_canonical(document).encode("utf-8"))


def _git(repo: Path, *args: str, check: bool = True) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True
    )
    if check and process.returncode:
        raise Refusal(f"git {' '.join(args)} failed: {process.stderr.strip()}")
    return process.stdout.strip()


def _remove(path: Path) -> None:
    if path.exists() or path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)


def _source_hash_at(repo: Path, revision: str, relative: str) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), "show", f"{revision}:{relative}"],
        capture_output=True,
    )
    if process.returncode or not process.stdout:
        raise Refusal(f"cannot read {relative} at revision {revision}")
    return _sha256_bytes(process.stdout)


def _probe_baseline(target: Path, revision: str, repository: Path | None) -> None:
    if not revision:
        raise Refusal("--baseline-revision is required")
    object_type = _git(target, "cat-file", "-t", revision, check=False)
    if object_type != "commit":
        if repository is None:
            raise Refusal(f"baseline revision {revision} is absent; pass --baseline-repository")
        _relay_baseline(target, repository, revision)
    if _git(target, "cat-file", "-t", revision, check=False) != "commit":
        raise Refusal(f"baseline revision {revision} is not a commit object")
    observed = _source_hash_at(target, revision, MODELS_SOURCE)
    if observed != BASELINE_MODELS_SHA:
        raise Refusal(
            f"baseline source hash mismatch: {MODELS_SOURCE} observed {observed}, "
            f"expected {BASELINE_MODELS_SHA}"
        )


def _transport_ref(revision: str) -> str:
    return f"refs/ergane-us2/{revision}"


def _delete_ref_checked(
    source: Path, ref: str, refs_before: list[str] | None
) -> str | None:
    delete = subprocess.run(
        ["git", "-C", str(source), "update-ref", "-d", ref],
        capture_output=True,
        text=True,
    )
    refs_after = _git(source, "for-each-ref", "--format=%(objectname) %(refname)").splitlines()
    if delete.returncode and ref in refs_after:
        return f"ref {ref} survived cleanup in {source}: {delete.stderr.strip()}"
    if refs_before is not None and refs_after != refs_before:
        return f"refs changed during cleanup in {source}"
    return None


def _relay_baseline(target: Path, repository: Path, revision: str) -> None:
    """Advertise a baseline pin through a disposable relay, then clean it."""
    repository = repository.resolve()
    if not repository.is_dir() or not (
        (repository / ".git").exists() or (repository / "HEAD").exists()
    ):
        raise Refusal(f"declared baseline repository {repository} is not a Git repository")
    target_refs_before = _git(target, "for-each-ref", "--format=%(objectname) %(refname)").splitlines()
    target_head_before = _git(target, "symbolic-ref", "HEAD", check=False)
    target_detached_before = _git(target, "rev-parse", "HEAD", check=False)
    repository_refs_before = _git(
        repository, "for-each-ref", "--format=%(objectname) %(refname)"
    ).splitlines()
    if _git(repository, "cat-file", "-t", revision, check=False) == "commit":
        source_observed = _source_hash_at(repository, revision, MODELS_SOURCE)
        if source_observed != BASELINE_MODELS_SHA:
            raise Refusal(
                f"baseline source hash mismatch in declared repository: {MODELS_SOURCE} observed "
                f"{source_observed}, expected {BASELINE_MODELS_SHA}"
            )
        transport_ref = _transport_ref(revision)
        try:
            _git(repository, "update-ref", transport_ref, revision)
            fetch = subprocess.run(
                [
                    "git",
                    "-C",
                    str(target),
                    "fetch",
                    "--no-tags",
                    str(repository),
                    f"+{transport_ref}:{transport_ref}",
                ],
                capture_output=True,
                text=True,
            )
            if fetch.returncode:
                raise Refusal(f"could not fetch advertised declared ref: {fetch.stderr}")
            target_observed = _source_hash_at(target, revision, MODELS_SOURCE)
            if target_observed != BASELINE_MODELS_SHA:
                raise Refusal(
                    f"baseline source hash mismatch at target hop: {MODELS_SOURCE} observed "
                    f"{target_observed}, expected {BASELINE_MODELS_SHA}"
                )
        finally:
            cleanup_failures = [
                _delete_ref_checked(repository, transport_ref, repository_refs_before),
                _delete_ref_checked(target, transport_ref, target_refs_before),
            ]
            if any(cleanup_failures):
                raise Refusal("; ".join(failure for failure in cleanup_failures if failure))
        target_refs_after = _git(target, "for-each-ref", "--format=%(objectname) %(refname)").splitlines()
        target_head_after = _git(target, "symbolic-ref", "HEAD", check=False)
        target_detached_after = _git(target, "rev-parse", "HEAD", check=False)
        if target_refs_after != target_refs_before or target_head_after != target_head_before:
            raise Refusal("target refs or checked-out branch changed during baseline transport")
        if target_detached_after != target_detached_before:
            raise Refusal("target checked-out commit changed during baseline transport")
        return
    transport_ref = _transport_ref(revision)
    staging_ref = f"refs/ergane-us2/staging/{revision}"
    relay = None
    relay_initialized = False
    try:
        advertised = subprocess.run(
            ["git", "-C", str(repository), "ls-remote", "--symref", "origin", "HEAD"],
            capture_output=True,
            text=True,
        )
        if advertised.returncode:
            raise Refusal(f"could not list advertised default branch: {advertised.stderr}")
        default_ref = ""
        for line in advertised.stdout.splitlines():
            reference, name = line.split("\t", 1)
            if name == "HEAD":
                match = reference.removeprefix("ref: ")
                if reference.startswith("ref: "):
                    default_ref = match
                    break
        if not default_ref.startswith("refs/heads/"):
            raise Refusal("origin does not advertise a symbolic branch default")
        shallow_marker = repository / ".git" / "shallow"
        shallow_bytes = shallow_marker.read_bytes() if shallow_marker.exists() else None
        fetch_options = ["--no-tags"]
        if shallow_marker.exists():
            fetch_options.append("--unshallow")
        _git(
            repository,
            "fetch",
            *fetch_options,
            "origin",
            f"+{default_ref}:{staging_ref}",
        )
        staging_observed = _source_hash_at(repository, revision, MODELS_SOURCE)
        if staging_observed != BASELINE_MODELS_SHA:
            raise Refusal(
                f"baseline source hash mismatch at staging hop: {MODELS_SOURCE} observed "
                f"{staging_observed}, expected {BASELINE_MODELS_SHA}"
            )
        relay = Path(repository.parent / f".us2-baseline-relay-{revision[:12]}")
        if relay.exists():
            raise Refusal(f"disposable baseline relay {relay} already exists")
        init = subprocess.run(
            ["git", "init", "--bare", "--quiet", str(relay)],
            capture_output=True,
            text=True,
        )
        if init.returncode:
            raise Refusal(f"could not initialize disposable baseline relay: {init.stderr}")
        relay_initialized = True
        default_fetch = subprocess.run(
            [
                "git",
                "-C",
                str(relay),
                "fetch",
                "--no-tags",
                str(repository),
                f"+{staging_ref}:{staging_ref}",
            ],
            capture_output=True,
            text=True,
        )
        if default_fetch.returncode:
            raise Refusal(f"could not fetch only advertised default branch: {default_fetch.stderr}")
        if _git(relay, "cat-file", "-t", revision, check=False) != "commit":
            raise Refusal(f"advertised default branch {default_ref} does not contain baseline {revision}")
        observed = _source_hash_at(relay, revision, MODELS_SOURCE)
        if observed != BASELINE_MODELS_SHA:
            raise Refusal(
                f"baseline source hash mismatch at relay hop: {MODELS_SOURCE} observed {observed}, "
                f"expected {BASELINE_MODELS_SHA}"
            )
        _git(relay, "update-ref", transport_ref, revision)
        declared_fetch = subprocess.run(
            [
                "git",
                "-C",
                str(repository),
                "fetch",
                "--no-tags",
                str(relay),
                f"+{transport_ref}:{transport_ref}",
            ],
            capture_output=True,
            text=True,
        )
        if declared_fetch.returncode:
            raise Refusal(f"could not fetch advertised relay ref: {declared_fetch.stderr}")
        target_fetch = subprocess.run(
            [
                "git",
                "-C",
                str(target),
                "fetch",
                "--no-tags",
                str(repository),
                f"+{transport_ref}:{transport_ref}",
            ],
            capture_output=True,
            text=True,
        )
        if target_fetch.returncode:
            raise Refusal(f"could not fetch advertised declared ref: {target_fetch.stderr}")
        if _git(target, "cat-file", "-t", revision, check=False) != "commit":
            raise Refusal(f"pinned baseline {revision} did not reach the target")
        target_observed = _source_hash_at(target, revision, MODELS_SOURCE)
        if target_observed != BASELINE_MODELS_SHA:
            raise Refusal(
                f"baseline source hash mismatch at target hop: {MODELS_SOURCE} observed "
                f"{target_observed}, expected {BASELINE_MODELS_SHA}"
            )
    finally:
        cleanup_failures = [
            failure
            for failure in (
                _delete_ref_checked(repository, staging_ref, None),
                _delete_ref_checked(relay, staging_ref, None)
                if relay is not None
                else None,
                _delete_ref_checked(repository, transport_ref, repository_refs_before)
                if _git(repository, "cat-file", "-t", revision, check=False) == "commit"
                else None,
                _delete_ref_checked(relay, transport_ref, None)
                if relay is not None
                else None,
                _delete_ref_checked(target, transport_ref, target_refs_before),
            )
            if failure is not None
        ]
        if shallow_bytes is not None:
            shallow_marker.write_bytes(shallow_bytes)
        if relay is not None:
            try:
                shutil.rmtree(relay, ignore_errors=False)
            except OSError as error:
                cleanup_failures.append(f"could not remove disposable relay {relay}: {error}")
        if relay_initialized and relay.exists():
            cleanup_failures.append("disposable baseline relay survived cleanup")
        if cleanup_failures:
            raise Refusal("; ".join(cleanup_failures))
        target_refs_after = _git(target, "for-each-ref", "--format=%(objectname) %(refname)").splitlines()
        target_head_after = _git(target, "symbolic-ref", "HEAD", check=False)
        target_detached_after = _git(target, "rev-parse", "HEAD", check=False)
        if target_refs_after != target_refs_before or target_head_after != target_head_before:
            raise Refusal("target refs or checked-out branch changed during baseline relay")
        if target_detached_after != target_detached_before:
            raise Refusal("target checked-out commit changed during baseline relay")


def _make_store(tree: Path, store: Path) -> None:
    store.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-c",
        "import sys; sys.path.insert(0, sys.argv[1]); "
        "from factory.doctor.store import connect; connect(sys.argv[2])",
        str(tree),
        str(store / "doctor.db"),
    ]
    process = subprocess.run(command, capture_output=True, text=True)
    if process.returncode:
        raise Refusal(f"could not initialize isolated {store} store: {process.stderr}")


def _stage_copy(source: Path, destination: Path, work_dir: Path) -> None:
    work_path = work_dir.resolve()

    def excluded(current: str, names: list[str]) -> set[str]:
        current_path = Path(current)
        skip = {".git", ".us2-work", ".venv", ".cache", ".pytest_cache", "__pycache__"}
        for name in names:
            path = current_path / name
            if path == work_path or work_path.is_relative_to(path):
                skip.add(name)
        return skip

    destination.mkdir(parents=True, exist_ok=True)
    for child in source.iterdir():
        if (
            child.name in {".git", ".us2-work", ".venv", ".cache", ".pytest_cache", "__pycache__"}
            or child == work_path
            or work_path.is_relative_to(child)
        ):
            continue
        if child.is_dir():
            shutil.copytree(child, destination / child.name, ignore=excluded)
        else:
            shutil.copy2(child, destination / child.name)
    if (destination / ".us2-work").exists():
        raise Refusal(f"recursive output copied into {destination}")


def _stage(
    *,
    side: str,
    revision: str,
    source: Path,
    work_dir: Path,
    run_dir: Path,
    specs_root: Path,
    members: list[str],
    source_sha: str,
) -> _Stage:
    if side == "reference":
        checkout = run_dir / "baseline-checkout"
        _git(source, "worktree", "add", "--detach", str(checkout), revision)
        try:
            tree = run_dir / side
            _stage_copy(checkout, tree, work_dir)
            shutil.rmtree(tree / "factory")
            _stage_copy(source / "factory", tree / "factory", work_dir)
            shutil.copy2(checkout / MODELS_SOURCE, tree / MODELS_SOURCE)
        finally:
            _git(source, "worktree", "remove", "--force", str(checkout), check=False)
            _git(source, "worktree", "prune")
    else:
        tree = run_dir / side
        _stage_copy(source, tree, work_dir)
    anchor = tree / "anchor-context"
    _stage_copy(source, anchor, work_dir)
    corpus = tree / "inputs" / "specs"
    corpus.mkdir(parents=True)
    for member in members:
        shutil.copytree(specs_root / member, corpus / member)
    store = tree / "findings-store"
    _make_store(tree, store)
    source_sha = _sha256_file(tree / MODELS_SOURCE)
    return _Stage(
        side=side,
        revision=revision,
        tree=tree,
        store=store,
        corpus=corpus,
        anchor=anchor,
        process_id=0,
        source_sha256=source_sha,
    )


def _corpus(specs_root: Path, requested: list[str]) -> list[str]:
    if not specs_root.is_dir():
        raise Refusal(f"specs root {specs_root} is not a directory")
    available = sorted(
        path.name
        for path in specs_root.iterdir()
        if path.is_dir() and (path / "spec.md").is_file()
    )
    if not requested:
        if not available:
            raise Refusal(f"specs root {specs_root} enumerates no corpus members")
        return available
    unknown = sorted(set(requested) - set(available))
    if unknown:
        raise Refusal(f"unknown corpus members: {', '.join(unknown)}")
    return [name for name in available if name in set(requested)]


def _factory_context_sha256(stage: _Stage) -> str:
    """Hash the target context; implementation files are not comparison inputs."""
    digest = hashlib.sha256()
    for path in sorted(path for path in stage.anchor.rglob("*") if path.is_file()):
        relative = path.relative_to(stage.anchor).as_posix()
        if "__pycache__" in relative.split("/"):
            continue
        digest.update(_canonical([relative, _sha256_file(path)]).encode("utf-8"))
    return digest.hexdigest()


def _input_manifest(stage: _Stage, original_specs: Path, members: list[str]) -> dict:
    hashes = {member: _sha256_file(original_specs / member / "spec.md") for member in members}
    return {
        "schema": "ergane.ci-evidence.validator-inputs/1",
        "side": stage.side,
        "members": members,
        "spec_sha256": hashes,
        "models_sha256": stage.source_sha256,
        "layers_sha256": _sha256_file(stage.tree / LAYERS_SOURCE),
        "anchor_sha256": _factory_context_sha256(stage),
        "tree": str(stage.tree.resolve()),
        "anchor": str(stage.anchor.resolve()),
        "store": str(stage.store.resolve()),
    }


def _side_identity(stage: _Stage, target: Path) -> dict:
    return {
        "side": stage.side,
        "revision": stage.revision,
        "tree": str(stage.tree.resolve()),
        "anchor": str(stage.anchor.resolve()),
        "store": str(stage.store.resolve()),
        "process_id": stage.process_id,
        "source_sha256": stage.source_sha256,
        "target": str(target.resolve()),
    }


def _report_document(report: Any) -> dict:
    from factory.spec.evidence import _JudgeEvidenceReport

    evidence = report.judge_evidence
    if isinstance(evidence, _JudgeEvidenceReport):
        evidence = evidence.as_dict()
    return {
        "refusals": [
            {"layer": item.layer, "message": item.message, "severity": item.severity}
            for item in report.refusals
        ],
        "advisories": [
            {"layer": item.layer, "message": item.message, "severity": item.severity}
            for item in report.advisories
        ],
        "information": [
            {"layer": item.layer, "message": item.message}
            for item in report.information
        ],
        "skipped": list(report.skipped),
        "checked": list(report.checked),
        "findings": [
            {"layer": item.layer, "message": item.message, "severity": item.severity}
            for item in report.findings
        ],
        "judge_evidence": evidence,
        "verdict": report.verdict,
    }


def _normalize(value: Any, side: str, tree: Path) -> Any:
    if isinstance(value, str):
        return value.replace(str(tree), "<declared-tree>")
    if isinstance(value, list):
        return [_normalize(item, side, tree) for item in value]
    if isinstance(value, dict):
        return {key: _normalize(item, side, tree) for key, item in value.items()}
    return value


def _library_report(stage: _Stage, member: str) -> tuple[str, int]:
    command = [
        sys.executable,
        str(REPO_ROOT / "scripts" / "ci_evidence" / "compare_validator.py"),
        "library-report",
        "--tree",
        str(stage.tree),
        "--spec",
        str(stage.corpus / member),
        "--specs-root",
        str(stage.corpus),
        "--target",
        str(stage.anchor),
    ]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(stage.tree)
    environment["ERGANE_ROOT"] = str(stage.store)
    environment.pop("FACTORY_ROOT", None)
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=environment,
        cwd=stage.tree,
    )
    stdout, stderr = process.communicate()
    if process.returncode or len(stdout.splitlines()) != 1:
        raise Refusal(f"library runner failed for {stage.side}/{member}: {stderr}")
    stage.process_id = process.pid
    return stdout.strip(), process.returncode


def _cli_validation(stage: _Stage, member: str) -> tuple[bytes, bytes, int]:
    command = [
        sys.executable,
        "-m",
        "factory.cli.main",
        "spec",
        "validate",
        str(stage.corpus / member),
        "--target-repo",
        str(stage.anchor),
        "--specs-root",
        str(stage.corpus),
    ]
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(stage.tree)
    environment["ERGANE_ROOT"] = str(stage.store)
    environment.pop("FACTORY_ROOT", None)
    process = subprocess.run(command, capture_output=True, cwd=stage.tree, env=environment)
    return process.stdout, process.stderr, process.returncode


def _compare_execution(reference: dict, candidate: dict) -> tuple[bool, list[str]]:
    problems = []
    if reference["report"] != candidate["report"]:
        problems.append("library-report")
    streams = reference["streams"]
    candidate_streams = candidate["streams"]
    if streams["stdout_sha256"] != candidate_streams["stdout_sha256"]:
        problems.append("stdout")
    if reference["streams"]["stderr_sha256"] != candidate_streams["stderr_sha256"]:
        problems.append("stderr")
    if reference["streams"]["exit_code"] != candidate["streams"]["exit_code"]:
        problems.append("exit-code")
    return not problems, problems


def _run_parity(args: argparse.Namespace) -> tuple[dict, Path]:
    target = Path(args.target).resolve()
    work_dir = Path(args.work_dir).resolve()
    specs_root = (target / "specs" if args.specs_root is None else Path(args.specs_root)).resolve()
    output = Path(args.output).resolve()
    if output.parent != work_dir:
        raise Refusal("--output must live directly beneath the nested work directory")
    _probe_baseline(target, args.baseline_revision, None if args.baseline_repository is None else Path(args.baseline_repository))
    members = _corpus(specs_root, args.members)
    run_dir = work_dir / "run-parity"
    _remove(run_dir)
    candidate = _stage(
        side="candidate",
        revision=_git(target, "rev-parse", "HEAD") if target.joinpath(".git").exists() else args.candidate_revision,
        source=target,
        work_dir=work_dir,
        run_dir=run_dir,
        specs_root=specs_root,
        members=members,
        source_sha=_sha256_file(target / MODELS_SOURCE),
    )
    reference = _stage(
        side="reference",
        revision=args.baseline_revision,
        source=target,
        work_dir=work_dir,
        run_dir=run_dir,
        specs_root=specs_root,
        members=members,
        source_sha=BASELINE_MODELS_SHA,
    )
    if reference.source_sha256 != BASELINE_MODELS_SHA:
        raise Refusal(f"reference source hash mismatch: {reference.source_sha256}")
    reference_inputs = _input_manifest(reference, specs_root, members)
    candidate_inputs = _input_manifest(candidate, specs_root, members)
    if reference_inputs["spec_sha256"] != candidate_inputs["spec_sha256"]:
        raise Refusal("staged corpus inputs are not equivalent")
    if _factory_context_sha256(reference) != _factory_context_sha256(candidate):
        raise Refusal("staged validator contexts are not equivalent except the pinned baseline model")
    input_manifest = {
        "schema": "ergane.ci-evidence.validator-inputs/1",
        "reference": reference_inputs,
        "candidate": candidate_inputs,
    }
    _write_atomic(work_dir / "input-manifest.json", input_manifest)
    executions = []
    for member in members:
        library_text, library_exit = _library_report(reference, member)
        candidate_library, candidate_exit = _library_report(candidate, member)
        stdout, stderr, exit_code = _cli_validation(reference, member)
        candidate_stdout, candidate_stderr, candidate_exit_code = _cli_validation(candidate, member)
        stdout = stdout.replace(str(reference.tree).encode(), b"<declared-tree>")
        stderr = stderr.replace(str(reference.tree).encode(), b"<declared-tree>")
        candidate_stdout = candidate_stdout.replace(
            str(candidate.tree).encode(), b"<declared-tree>"
        )
        candidate_stderr = candidate_stderr.replace(
            str(candidate.tree).encode(), b"<declared-tree>"
        )
        streams = {
            "stdout_sha256": _sha256_bytes(stdout),
            "stderr_sha256": _sha256_bytes(stderr),
            "exit_code": exit_code,
        }
        candidate_streams = {
            "stdout_sha256": _sha256_bytes(candidate_stdout),
            "stderr_sha256": _sha256_bytes(candidate_stderr),
            "exit_code": candidate_exit_code,
        }
        reference_report = _normalize(
            json.loads(library_text), "reference", reference.tree
        )
        candidate_report = _normalize(
            json.loads(candidate_library), "candidate", candidate.tree
        )
        agreement, problems = _compare_execution(
            {"report": reference_report, "streams": streams},
            {"report": candidate_report, "streams": candidate_streams},
        )
        executions.append(
            {
                "member": member,
                "reference": {
                    "tree": str(reference.tree),
                    "process_id": reference.process_id,
                    "report": reference_report,
                    "streams": streams,
                },
                "candidate": {
                    "tree": str(candidate.tree),
                    "process_id": candidate.process_id,
                    "report": candidate_report,
                    "streams": candidate_streams,
                },
                "agreement": agreement,
                "mismatches": problems,
            }
        )
    if not all(row["agreement"] for row in executions):
        mismatch = [
            f"{row['member']}: {', '.join(row['mismatches'])}"
            for row in executions
            if not row["agreement"]
        ]
        raise ComparisonMismatch("validator parity mismatch: " + "; ".join(mismatch))
    exit_codes = {
        row[side]["streams"]["exit_code"]
        for row in executions
        for side in ("reference", "candidate")
    }
    document = {
        "schema": PARITY_SCHEMA,
        "corpus": {
            "members": members,
            "member_count": len(members),
            "source_digest": _sha256_bytes(
                _canonical(
                    [
                        [member, _sha256_file(specs_root / member / "spec.md")]
                        for member in members
                    ]
                ).encode("utf-8")
            ),
        },
        "reference": _side_identity(reference, target),
        "candidate": _side_identity(candidate, target),
        "input_manifest_sha256": _sha(input_manifest),
        "executions": executions,
        "streams": {
            "exit_code": "agree" if len(exit_codes) == 1 else "mismatch",
            "exit_codes": sorted(str(value) for value in exit_codes),
        },
        "agreement": all(row["agreement"] for row in executions),
    }
    _write_atomic(output, document)
    return document, output


def _audit_parity(args: argparse.Namespace) -> dict:
    path = Path(args.comparison)
    document = json.loads(path.read_text(encoding="utf-8"))
    corruption = args.corrupt
    if corruption:
        if not document["executions"]:
            raise ComparisonMismatch(f"{corruption}: no execution to corrupt")
        row = document["executions"][0]
        if corruption == "severity":
            findings = row["candidate"]["report"]["findings"]
            if not findings:
                raise ComparisonMismatch("severity: no finding to flip")
            old = findings[0]["severity"]
            findings[0]["severity"] = "advisory" if old == "refusal" else "refusal"
        elif corruption == "missing-layer":
            row["candidate"]["report"]["checked"].pop(0)
        elif corruption == "invented-finding":
            row["candidate"]["report"]["findings"].append(
                {"layer": "audit", "message": "invented", "severity": "advisory"}
            )
        elif corruption == "removed-member":
            removed = document["executions"].pop(0)
            document["corpus"]["members"].remove(removed["member"])
        else:
            raise Refusal(f"unknown corruption {corruption!r}")
    mismatches = []
    for row in document["executions"]:
        agreement, problems = _compare_execution(row["reference"], row["candidate"])
        if not agreement:
            mismatches.append(f"{row['member']}: {', '.join(problems)}")
    if mismatches:
        raise ComparisonMismatch(
            f"{corruption}: independent reports disagree — {'; '.join(mismatches)}"
        )
    expected_count = document["corpus"]["member_count"]
    if expected_count != len(document["executions"]):
        raise ComparisonMismatch(
            f"{corruption}: corpus count {expected_count} does not match "
            f"{len(document['executions'])} compared executions"
        )
    return document


def _selected_symbols(report: dict) -> dict[str, dict]:
    symbols = {
        entry["function"]: entry
        for entry in report["profile"]["symbols"]
        if entry["function"] in {"_check_frontmatter", "read_roadmap"}
    }
    missing = {"_check_frontmatter", "read_roadmap"} - set(symbols)
    if missing:
        raise Refusal(f"profile lacks selected symbols: {', '.join(sorted(missing))}")
    return symbols


def _profile_row(stage: _Stage, observation: int, lock_sha: str) -> dict:
    output_dir = stage.tree.parent / f"profile-{stage.side}-{observation}"
    out_path = output_dir / "profile.json"
    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(stage.tree)
    environment["ERGANE_ROOT"] = str(stage.store)
    environment.pop("FACTORY_ROOT", None)
    command = [
        sys.executable,
        str(stage.tree / "scripts" / "ci_evidence" / "profile_validator.py"),
        "--target",
        str(stage.anchor),
        "--specs-root",
        str(stage.corpus),
        "--revision",
        stage.revision,
        "--output",
        str(output_dir),
    ]
    process = subprocess.run(command, capture_output=True, text=True, cwd=stage.tree, env=environment)
    if process.returncode:
        raise Refusal(f"profile subprocess failed for {stage.side}/{observation}: {process.stderr}")
    report = json.loads(out_path.read_text(encoding="utf-8"))
    if report["schema"] != PROFILE_EXPORT_SCHEMA:
        raise Refusal(f"unexpected profile schema {report['schema']!r}")
    symbols = _selected_symbols(report)
    selected_seconds = [symbols[name]["cumulative_seconds"] for name in sorted(symbols)]
    return {
        "schema": PROFILE_EXPORT_SCHEMA,
        "identity": report["identity"],
        "corpus": report["corpus"],
        "counters": report["counters"],
        "costs": report["costs"],
        "profile_sha256": report["profile_sha256"],
        "environment": report["environment"],
        "source_sha256": stage.source_sha256,
        "dependency_lock_sha256": lock_sha,
        "process": report["process"],
        "profile": report["profile"],
        "time_distribution": {
            "elapsed_seconds": report["process"]["monotonic_elapsed_seconds"],
            "selected_symbols_seconds": selected_seconds,
            "variance_seconds": statistics.pstdev(selected_seconds) if len(selected_seconds) > 1 else 0.0,
        },
        "side": stage.side,
    }


def _validate_profile_row(
    row: dict,
    *,
    side: str,
    revision: str,
    source_sha: str,
    members: list[str],
    corpus_digest: str,
    dependency_lock_sha: str,
    environment: dict,
    identity: dict,
) -> None:
    if row.get("schema") != PROFILE_EXPORT_SCHEMA:
        raise ComparisonMismatch(f"later {side} observation has wrong schema")
    if row.get("side") != side or row["identity"].get("checkout_sha") != revision:
        raise ComparisonMismatch(f"later {side} observation has wrong side/revision identity")
    if row.get("environment") != environment:
        raise ComparisonMismatch(f"later {side} observation has environment mismatch")
    if row.get("identity") != identity:
        raise ComparisonMismatch(f"later {side} observation has declared identity mismatch")
    if row.get("source_sha256") != source_sha:
        raise ComparisonMismatch(f"later {side} observation has wrong source identity")
    if row.get("corpus", {}).get("members") != members or row["corpus"].get("source_digest") != corpus_digest:
        raise ComparisonMismatch(f"later {side} observation has corpus identity mismatch")
    if row.get("dependency_lock_sha256") != dependency_lock_sha:
        raise ComparisonMismatch(f"later {side} observation has wrong dependency lock")
    if row["process"].get("monotonic_elapsed_seconds") is None or row["process"].get("utc_finished") is None:
        raise ComparisonMismatch(f"later {side} observation is incomplete")
    _selected_symbols(row)


def _distribution(rows: list[dict], key: str) -> list[float]:
    values: list[float] = []
    for row in rows:
        value = row["time_distribution"][key]
        values.extend(value if isinstance(value, list) else [value])
    return values


def _distribution_summary(rows: list[dict], key: str) -> dict:
    values = _distribution(rows, key)
    return {
        "values": values,
        "median_seconds": round(statistics.median(values), 9),
        "mean_seconds": round(statistics.mean(values), 9),
        "variance_seconds": round(statistics.pstdev(values), 12) ** 2,
        "minimum_seconds": round(min(values), 9),
        "maximum_seconds": round(max(values), 9),
    }


def _profile_pair(args: argparse.Namespace) -> tuple[dict, Path]:
    target = Path(args.target).resolve()
    work_dir = Path(args.work_dir).resolve()
    output = Path(args.output).resolve()
    if output.parent != work_dir:
        raise Refusal("--output must live directly beneath the nested work directory")
    specs_root = (target / "specs" if args.specs_root is None else Path(args.specs_root)).resolve()
    _probe_baseline(target, args.baseline_revision, None if args.baseline_repository is None else Path(args.baseline_repository))
    members = _corpus(specs_root, args.members)
    corpus_digest = _corpus_source_hashes([specs_root / member for member in members])
    run_dir = work_dir / "run-profiles"
    _remove(run_dir)
    candidate = _stage(
        side="candidate",
        revision=_git(target, "rev-parse", "HEAD"),
        source=target,
        work_dir=work_dir,
        run_dir=run_dir,
        specs_root=specs_root,
        members=members,
        source_sha=_sha256_file(target / MODELS_SOURCE),
    )
    reference = _stage(
        side="reference",
        revision=args.baseline_revision,
        source=target,
        work_dir=work_dir,
        run_dir=run_dir,
        specs_root=specs_root,
        members=members,
        source_sha=BASELINE_MODELS_SHA,
    )
    lock_sha = _sha256_file(target / "uv.lock")
    references = [_profile_row(reference, index + 1, _sha256_file(target / "uv.lock")) for index in range(args.observations)]
    candidates = [_profile_row(candidate, index + 1, _sha256_file(target / "uv.lock")) for index in range(args.observations)]
    for row in references:
        _validate_profile_row(
            row,
            side="reference",
            revision=args.baseline_revision,
            source_sha=reference.source_sha256,
            members=members,
            corpus_digest=corpus_digest,
            dependency_lock_sha=lock_sha,
            environment=references[0].get("environment", {}),
            identity=references[0]["identity"],
        )
    for row in candidates:
        _validate_profile_row(
            row,
            side="candidate",
            revision=candidate.revision,
            source_sha=candidate.source_sha256,
            members=members,
            corpus_digest=corpus_digest,
            dependency_lock_sha=lock_sha,
            environment=candidates[0].get("environment", {}),
            identity=candidates[0]["identity"],
        )
    reduction = {
        "yaml_parses": max(row["counters"]["yaml_parses"] for row in candidates)
        < max(row["counters"]["yaml_parses"] for row in references),
        "yaml_parse_seconds": statistics.mean(
            _distribution(candidates, "selected_symbols_seconds")
        )
        < statistics.mean(
            _distribution(references, "selected_symbols_seconds")
        ),
        "raw_file_reads": False,
    }
    document = {
        "schema": PROFILE_PAIR_SCHEMA,
        "identity": {
            "reference_revision": args.baseline_revision,
            "candidate_revision": candidate.revision,
            "reference_source_sha256": reference.source_sha256,
            "candidate_source_sha256": candidate.source_sha256,
            "dependency_lock_sha256": _sha256_file(target / "uv.lock"),
        },
        "corpus": {
            "members": members,
            "member_count": len(members),
            "source_digest": corpus_digest,
        },
        "reference_observations": references,
        "candidate_observations": candidates,
        "distributions": {
            "reference": {
                "elapsed": _distribution_summary(references, "elapsed_seconds"),
                "yaml_parse": _distribution_summary(references, "selected_symbols_seconds"),
            },
            "candidate": {
                "elapsed": _distribution_summary(candidates, "elapsed_seconds"),
                "yaml_parse": _distribution_summary(candidates, "selected_symbols_seconds"),
            },
        },
        "reduction": reduction,
        "target_claim": "later delivery target remains unclaimed",
    }
    _write_atomic(output, document)
    return document, output


def _audit_profiles(args: argparse.Namespace) -> dict:
    document = json.loads(Path(args.profiles).read_text(encoding="utf-8"))
    corruption = args.corrupt
    if corruption == "corpus":
        rows = document[f"{args.corrupt_side}_observations"]
        index = args.corrupt_observation
        rows[index]["corpus"]["members"] = rows[index]["corpus"]["members"][:-1]
        rows[index]["corpus"]["source_digest"] += "-corrupted"
    elif corruption == "environment":
        rows = document[f"{args.corrupt_side}_observations"]
        index = args.corrupt_observation
        rows[index]["environment"]["python_version"] += "-changed"
    else:
        raise Refusal(f"unknown corruption {corruption!r}")
    identity = document["identity"]
    corpus = document["corpus"]
    for index, row in enumerate(document["reference_observations"]):
        try:
            _validate_profile_row(
                row,
                side="reference",
                revision=identity["reference_revision"],
                source_sha=identity["reference_source_sha256"],
                members=corpus["members"],
                corpus_digest=corpus["source_digest"],
                dependency_lock_sha=identity["dependency_lock_sha256"],
                environment=document["reference_observations"][0].get("environment", {}),
                identity=document["reference_observations"][0].get("identity", {}),
            )
        except ComparisonMismatch as error:
            raise ComparisonMismatch(f"{error}; not two views of one cached object") from error
    for index, row in enumerate(document["candidate_observations"]):
        try:
            _validate_profile_row(
                row,
                side="candidate",
                revision=identity["candidate_revision"],
                source_sha=identity["candidate_source_sha256"],
                members=corpus["members"],
                corpus_digest=corpus["source_digest"],
                dependency_lock_sha=identity["dependency_lock_sha256"],
                environment=document["candidate_observations"][0].get("environment", {}),
                identity=document["candidate_observations"][0].get("identity", {}),
            )
        except ComparisonMismatch as error:
            raise ComparisonMismatch(f"{error}; not two views of one cached object") from error
    return document


def _assertion_excerpt(packet: dict, nodeid: str) -> str:
    excerpt = packet.get("artifacts", {}).get("child_output", {}).get("excerpt", "")
    lines = [line for line in excerpt.splitlines() if nodeid in line or "Error" in line]
    if lines:
        return "\n".join(lines[-3:])
    return excerpt[-256:]


def _phase_assertion(packet: dict, nodeid: str) -> str:
    """Read the exact child-output assertion for one failed node."""
    raw_excerpt = packet.get("artifacts", {}).get("child_output", {}).get("excerpt", "")
    lines = raw_excerpt.splitlines()
    start = -1
    for index, line in enumerate(lines):
        if nodeid in line:
            start = index
    if start == -1:
        messages = [
            line
            for line in lines
            if line.strip().startswith(
                ("AssertionError:", "RuntimeError:", "ValueError:")
            )
        ]
        if messages:
            return messages[-1]
        for index, entry in enumerate(packet.get("inventory", [])):
            if entry.get("nodeid") == nodeid:
                start = index
                break
    if start == -1:
        return _assertion_excerpt(packet, nodeid)
    selected: list[str] = []
    for line in lines[start : start + 20]:
        selected.append(line)
        if line.strip().startswith(("RuntimeError:", "AssertionError:", "ValueError:")):
            return "\n".join(selected)
        if "assertion" in line:
            return line
    return "\n".join(selected)


def _qualification_failure(
    *,
    packet_path: Path,
    packet: dict,
    test: str,
    phase: str,
    assertion: str,
    timeout: bool,
    reason: str,
) -> dict:
    child = packet.get("artifacts", {}).get("child_output", {})
    return {
        "packet": str(packet_path.resolve()),
        "packet_sha256": _sha256_file(packet_path),
        "raw_output_sha256": child.get("sha256"),
        "raw_output_bytes": child.get("bytes"),
        "test": test,
        "phase": phase,
        "assertion": assertion,
        "timeout": timeout,
        "terminal_reason": reason,
    }


def _passing_control(packet: dict, packet_path: Path) -> bool:
    terminal = packet.get("terminal", {})
    if terminal.get("state") != "complete" or terminal.get("reasons"):
        return False
    if packet.get("process", {}).get("status") != "completed":
        return False
    if packet["process"].get("exit_code") != 0:
        return False
    if packet.get("phases", {}).get("collection", {}).get("observed") is not True:
        return False
    if packet.get("phases", {}).get("session", {}).get("observed") is not True:
        return False
    summary = packet.get("summary", {})
    if (
        summary.get("failed", 0)
        or summary.get("setup_failed", 0)
        or summary.get("teardown_failed", 0)
        or summary.get("collection_errors", 0)
    ):
        return False
    if summary.get("passed", 0) <= 0:
        return False
    seal = packet.get("seal", {})
    if seal.get("kind") != "complete":
        return False
    if not seal.get("packet_sha256"):
        return False
    return True


def _qualification(args: argparse.Namespace) -> tuple[dict, Path]:
    output = Path(args.output).resolve()
    failures = []
    passing = 0
    for value in args.packets:
        packet = json.loads(Path(value).read_text(encoding="utf-8"))
        terminal = packet.get("terminal", {})
        state = terminal.get("state")
        if packet.get("schema") != "ergane.ci-evidence.serial/1":
            raise Refusal(f"packet {value} has wrong schema")
        packet_path = Path(value).resolve()
        if state == "complete" and _passing_control(packet, packet_path):
            passing += 1
            continue
        phase_reasons = [
            reason
            for reason in terminal.get("reasons", [])
            if reason.startswith(("call-failed:", "setup-failed:", "teardown-failed:"))
        ]
        for reason in terminal.get("reasons", []):
            packet_failure_count = len(failures)
            if reason == "process-timeout":
                if phase_reasons:
                    marker, nodeid = phase_reasons[0].split(":", 1)
                    phase = marker.replace("-failed", "")
                    assertion = _phase_assertion(packet, nodeid)
                    test = nodeid
                else:
                    phase = "process"
                    test = "run"
                    assertion = "readiness-armed timeout retained an incomplete run"
                failures.append(
                    _qualification_failure(
                        packet_path=packet_path,
                        packet=packet,
                        test=test,
                        phase=phase,
                        assertion=assertion,
                        timeout=True,
                        reason=reason,
                    )
                )
                continue
            for marker in ("call-failed:", "setup-failed:", "teardown-failed:"):
                if reason.startswith(marker):
                    phase, nodeid = marker.replace("-failed:", ""), reason[len(marker):]
                    failures.append(
                        _qualification_failure(
                            packet_path=packet_path,
                            packet=packet,
                            test=nodeid,
                            phase=phase,
                            assertion=_phase_assertion(packet, nodeid),
                            timeout=False,
                            reason=reason,
                        )
                    )
                continue
            if len(failures) == packet_failure_count:
                reason_text = "; ".join(terminal.get("reasons", []))
                failures.append(
                    _qualification_failure(
                        packet_path=packet_path,
                        packet=packet,
                        test="run",
                        phase="terminal",
                        assertion=f"{state}: {reason_text}",
                        timeout=False,
                        reason=reason,
                    )
                )
        if not failures or failures[-1]["packet"] != str(packet_path):
            reasons = terminal.get("reasons", [])
            reason_text = "; ".join(reasons) if reasons else "terminal reasons absent"
            failures.append(
                _qualification_failure(
                    packet_path=packet_path,
                    packet=packet,
                    test="run",
                    phase="terminal",
                    assertion=f"{state}: {reason_text}",
                    timeout=False,
                    reason=reason_text,
                )
            )
    optimization_released = not failures and passing > 0
    document = {
        "schema": QUALIFICATION_SCHEMA,
        "packets": [str(Path(value).resolve()) for value in args.packets],
        "complete_passing_control": passing > 0,
        "optimization_released": optimization_released,
        "failures": failures,
    }
    _write_atomic(output, document)
    return document, output


def _library_report_main(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(args.tree))
    from factory.spec import validate_spec

    report = validate_spec(
        Path(args.spec),
        target_repo=str(args.target),
        specs_root=str(args.specs_root),
    )
    print(_canonical(_report_document(report)))
    return 0


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="compare_validator.py")
    commands = parser.add_subparsers(dest="command", required=True)
    parity = commands.add_parser("parity")
    parity.add_argument("--target", required=True)
    parity.add_argument("--baseline-revision", required=True)
    parity.add_argument("--baseline-repository")
    parity.add_argument("--specs-root")
    parity.add_argument("--work-dir", required=True)
    parity.add_argument("--output", required=True)
    parity.add_argument("--members", nargs="*")
    parity.add_argument("--candidate-revision", default="declared-candidate")
    audit = commands.add_parser("audit")
    audit.add_argument("--comparison", required=True)
    audit.add_argument("--corrupt")
    profiles = commands.add_parser("profiles")
    profiles.add_argument("--target", required=True)
    profiles.add_argument("--baseline-revision", required=True)
    profiles.add_argument("--baseline-repository")
    profiles.add_argument("--specs-root")
    profiles.add_argument("--work-dir", required=True)
    profiles.add_argument("--output", required=True)
    profiles.add_argument("--observations", type=int, default=2)
    profiles.add_argument("--members", nargs="*")
    audit_profiles = commands.add_parser("audit-profiles")
    audit_profiles.add_argument("--profiles", required=True)
    audit_profiles.add_argument("--corrupt-side", choices=("reference", "candidate"))
    audit_profiles.add_argument("--corrupt-observation", type=int, default=1)
    audit_profiles.add_argument("--corrupt")
    serial = commands.add_parser("serial")
    serial.add_argument("--record-dir", required=True)
    serial.add_argument("--suite", required=True)
    qualification = commands.add_parser("qualification")
    qualification.add_argument("--packets", nargs="+", required=True)
    qualification.add_argument("--output", required=True)
    runner = commands.add_parser("library-report")
    runner.add_argument("--tree", required=True)
    runner.add_argument("--spec", required=True)
    runner.add_argument("--specs-root", required=True)
    runner.add_argument("--target", required=True)
    argv = argv if argv is not None else sys.argv[1:]
    source = list(argv)
    if source is not None and "--" in source:
        separator = source.index("--")
        passthrough = source[separator + 1 :]
        source = source[:separator]
    else:
        passthrough = []
    args, unknown = parser.parse_known_args(source)
    args.unknown = unknown
    args.passthrough = passthrough
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        if args.command == "parity":
            document, output = _run_parity(args)
        elif args.command == "audit":
            document = _audit_parity(args)
            return 0
        elif args.command == "profiles":
            document, output = _profile_pair(args)
        elif args.command == "audit-profiles":
            document = _audit_profiles(args)
            return 0
        elif args.command == "serial":
            return 0 if record_serial_main(
                [
                    "--record-dir",
                    str(args.record_dir),
                    *args.passthrough,
                    str(args.suite),
                ]
            ) is not None or (Path(args.record_dir) / "packet.json").exists() else REFUSAL_EXIT
        elif args.command == "qualification":
            document, output = _qualification(args)
            return 0 if document["optimization_released"] else MISMATCH_EXIT
        elif args.command == "library-report":
            return _library_report_main(args)
        else:
            raise Refusal(f"unknown command {args.command!r}")
    except (Refusal, json.JSONDecodeError, OSError) as error:
        print(f"refusal: {error}", file=sys.stderr)
        return REFUSAL_EXIT
    except ComparisonMismatch as error:
        print(f"comparison mismatch: {error}", file=sys.stderr)
        return MISMATCH_EXIT
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
