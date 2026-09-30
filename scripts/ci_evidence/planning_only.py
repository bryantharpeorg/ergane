#!/usr/bin/env python3
"""Bound the required CI route and validate proven planning-only changes."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from factory.spec import SpecReadError, validate_spec
from factory.workgraph.derive import DerivationError, derive_workgraph
from factory.workgraph.delta import derive_delta
from factory.workgraph.landed import fingerprint, landed_facts

SCHEMA = "ergane.ci-evidence.planning-only/1"
RELEASE_DIRNAME = "operator-release-2026-09-19"
RELEASE_ROOT = f"docs/{RELEASE_DIRNAME}"
TRIO_DOCUMENTS = ("spec.md", "plan.md", "tasks.md")
TRIO_PATTERN = re.compile(
    r"^specs/([^/]+)/spec\.md$|^specs/([^/]+)/plan\.md$|^specs/([^/]+)/tasks\.md$"
)
RELEASE_MARKDOWN_PATTERN = re.compile(
    rf"^{RELEASE_DIRNAME}/([^/]+\.md)$"
)
RELEASE_JSON = {
    f"{RELEASE_ROOT}/release-packages.json",
    f"{RELEASE_ROOT}/release-dag.json",
}
POLICY = {
    "allowlist": [
        "specs/<direct-feature>/spec.md",
        "specs/<direct-feature>/plan.md",
        "specs/<direct-feature>/tasks.md",
        f"{RELEASE_ROOT}/release-packages.json",
        f"{RELEASE_ROOT}/release-dag.json",
        f"{RELEASE_ROOT}/<direct>.md",
    ],
    "fallback_command": ["uv", "run", "pytest", "-q"],
}


def _sha256(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _canonical(document: object) -> bytes:
    return json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")


@dataclass(frozen=True)
class GitError(Exception):
    """Git returned a nonzero result for a supported revision query."""

    arguments: tuple[str, ...]
    stderr: str


def _git(repo: Path, *arguments: str, allow_failure: bool = False) -> str:
    process = subprocess.run(
        ["git", "-C", str(repo), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if process.returncode:
        stderr = process.stderr.strip() or "git failed without stderr"
        if not allow_failure:
            raise GitError(arguments, stderr)
    return process.stdout


@dataclass(frozen=True)
class Change:
    old_mode: str
    new_mode: str
    old_sha: str
    new_sha: str
    status: str
    path: str
    old_path: str | None

    def as_json(self) -> dict[str, Any]:
        return asdict(self)


def _clean_worktree(repo: Path) -> bool:
    process = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "status",
            "--porcelain",
            "--untracked-files=all",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return process.returncode == 0 and not process.stdout.strip()


def _commit_available(repo: Path, revision: str) -> bool:
    process = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{revision}^{{commit}}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return process.returncode == 0


def _tree(repo: Path, revision: str) -> str:
    return _git(repo, "rev-parse", f"{revision}^{{tree}}").strip()


def _parents(repo: Path, revision: str) -> list[str]:
    return _git(repo, "rev-list", "--parents", "--max-count=1", revision).split()[1:]


def _is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    process = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", ancestor, descendant],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return process.returncode == 0


def _event_document(path: Path | None) -> tuple[dict[str, Any], str | None]:
    if path is None:
        return {}, "event file is absent"
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        return {}, f"event file is unreadable or malformed: {error}"
    if not isinstance(document, dict):
        return {}, "event document is not an object"
    return document, None


def _event_identity(
    *,
    repo: Path,
    event_name: str,
    event: dict[str, Any],
    base: str,
    source: str,
    candidate: str,
    checkout: str,
) -> tuple[dict[str, str] | None, list[str]]:
    reasons: list[str] = []
    identity: dict[str, str] | None = None

    if event_name == "pull_request":
        pull_request = event.get("pull_request")
        event_base = pull_request.get("base", {}).get("sha") if isinstance(
            pull_request, dict
        ) else None
        event_source = pull_request.get("head", {}).get("sha") if isinstance(
            pull_request, dict
        ) else None
        event_candidate = (
            pull_request.get("merge_commit_sha") if isinstance(pull_request, dict) else None
        )
        if not all(
            isinstance(value, str)
            for value in (event_base, event_source, event_candidate)
        ):
            reasons.append("pull-request event lacks complete base/head/merge identity")
        elif (base, source, candidate) != (event_base, event_source, event_candidate):
            reasons.append("pull-request identities disagree with the event")
        elif candidate == source:
            reasons.append("a PR source head cannot be the tested checkout")
        elif not _commit_available(repo, base):
            reasons.append("pull-request base commit is unavailable")
        elif not _commit_available(repo, source):
            reasons.append("pull-request source commit is unavailable")
        elif not _commit_available(repo, candidate):
            reasons.append("tested PR checkout is unavailable")
        else:
            parents = _parents(repo, candidate)
            parents_shape = _parents_shape(parents)
            if parents_shape is None:
                reasons.append("tested PR checkout has inconsistent parents")
            elif parents_shape[0] != base or parents_shape[1] != source:
                reasons.append("tested PR merge relation is not base/source")
            else:
                identity = {
                    "event": event_name,
                    "base": base,
                    "candidate": candidate,
                    "checkout": checkout,
                    "source": source,
                }
    elif event_name == "merge_group":
        group = event.get("merge_group")
        event_base = group.get("base_sha") if isinstance(group, dict) else None
        event_source = group.get("head_sha") if isinstance(group, dict) else None
        if not all(
            isinstance(value, str) for value in (event_base, event_source)
        ):
            reasons.append("native merge-group event lacks base/head identity")
        elif source != candidate:
            reasons.append("native merge-group source and tested checkout differ")
        elif (base, source) != (event_base, event_source):
            reasons.append("native identities disagree with the event")
        elif not all(
            _commit_available(repo, value) for value in (base, source)
        ):
            reasons.append("native base or tested checkout is unavailable")
        else:
            identity = {
                "event": event_name,
                "base": base,
                "candidate": candidate,
                "checkout": checkout,
                "source": source,
            }
    elif event_name == "push":
        before = event.get("before")
        after = event.get("after")
        if not isinstance(after, str) or after != source or after != candidate:
            reasons.append("protected-push checkout is not the event after commit")
        elif not isinstance(before, str) or not before:
            reasons.append("protected push has no available before commit")
        elif not _commit_available(repo, before):
            reasons.append("protected-push before commit is unavailable")
        elif not _commit_available(repo, after):
            reasons.append("protected-push after commit is unavailable")
        else:
            identity = {
                "event": event_name,
                "base": before,
                "candidate": after,
                "checkout": checkout,
                "source": after,
            }
        # Keep the caller's base useful only when it exactly agrees with the raw
        # push event; a pushed branch label never substitutes for it.
        if identity is not None and base != before:
            identity = None
            reasons.append("protected-push before identity disagrees with --base")
    else:
        reasons.append(f"unsupported event identity: {event_name}")

    if identity is not None:
        tree_failures = []
        for name, revision in (
            ("candidate", candidate),
            ("checkout", checkout),
        ):
            try:
                tree_failures.append((name, _tree(repo, revision)))
            except GitError:
                tree_failures.append((name, "unavailable"))
        if len(tree_failures) != 2 or tree_failures[0][1] != tree_failures[1][1]:
            identity = None
            reasons.append("event candidate and checked-out tree disagree")
        else:
            identity["tree"] = tree_failures[0][1]
    return identity, reasons


def _parents_shape(parents: list[str]) -> list[str] | None:
    return parents if len(parents) == 2 else None


def _read_changes(repo: Path, base: str, candidate: str) -> tuple[list[Change], str | None]:
    try:
        payload = _git(
            repo,
            "diff",
            "--raw",
            "--no-renames",
            "--no-find-copies",
            "--no-ext-diff",
            "--no-color",
            "--no-abbrev",
            "-z",
            base,
            candidate,
        ).encode("utf-8")
    except (GitError, UnicodeError) as error:
        return [], f"complete change set could not be read: {error}"
    entries: list[Change] = []
    tokens = payload.split(b"\0")
    index = 0
    while index < len(tokens):
        metadata = tokens[index].decode("utf-8", errors="replace")
        index += 1
        if not metadata:
            continue
        fields = metadata.lstrip(":").split(" ")
        if len(fields) != 5:
            return [], "complete change set contains malformed raw metadata"
        old_mode, new_mode, old_sha, new_sha, status = fields
        if index >= len(tokens):
            return [], "complete change set truncates changed paths"
        path = tokens[index].decode("utf-8", errors="surrogateescape")
        index += 1
        old_path: str | None = None
        if status in {"R", "C"} or status.startswith(("R", "C")):
            if index >= len(tokens):
                return [], "change set truncates both rename sides"
            old_path = tokens[index].decode("utf-8", errors="surrogateescape")
            index += 1
        entries.append(
            Change(
                old_mode=old_mode,
                new_mode=new_mode,
                old_sha=old_sha,
                new_sha=new_sha,
                status=status,
                path=path,
                old_path=old_path,
            )
        )
    return entries, None


def _planning_path(path: str) -> bool:
    if path in RELEASE_JSON:
        return True
    return bool(TRIO_PATTERN.match(path) or RELEASE_MARKDOWN_PATTERN.match(path))


def _mode_allows_planning(change: Change) -> bool:
    for mode in (change.old_mode, change.new_mode):
        if mode in {"000000", ""}:
            continue
        if len(mode) != 6:
            return False
        value = int(mode, 8)
        if value & 0o170000 == 0o120000 or value & 0o111:
            return False
    return True


def classify(changes: list[Change]) -> tuple[str, list[str]]:
    reasons: list[str] = []
    if not changes:
        return "full", ["empty diff does not authorize a planning exception"]
    for change in changes:
        sides = [change.path]
        if change.old_path is not None:
            sides.append(change.old_path)
        allowed = all(_planning_path(side) for side in sides)
        if not allowed:
            reasons.append(
                "path is not a declared planning input: " + " -> ".join(sides)
            )
        elif not _mode_allows_planning(change):
            reasons.append(
                f"planning input carries an executable, symlink or type boundary: "
                f"{change.path} ({change.old_mode}->{change.new_mode}, {change.status})"
            )
    if reasons:
        return "full", reasons
    return "planning", []


def _finding_json(item: Any) -> dict[str, str]:
    return {
        "layer": item.layer,
        "severity": item.severity,
        "message": item.message,
    }


@dataclass
class ValidationOutcome:
    passed: bool
    checks: list[dict[str, Any]]
    validation: dict[str, Any]


def _add_findings(
    outcome: ValidationOutcome, report: Any, *, name: str, spec: str
) -> None:
    outcome.checks.append(
        {
            "name": name,
            "spec": spec,
            "status": "pass" if not report.refusals else "fail",
        }
    )
    if report.refusals:
        outcome.passed = False
        outcome.validation["refusals"].extend(
            _finding_json(finding) for finding in report.refusals
        )
    if report.advisories:
        outcome.validation["advisories"].extend(
            _finding_json(finding) for finding in report.advisories
        )


def _validate_spec(
    repo: Path, spec_name: str, outcomes: ValidationOutcome, spec_text: str
) -> tuple[Path | None, Any | None, Any | None]:
    spec_dir = repo / "specs" / spec_name
    try:
        report = validate_spec(
            spec_dir,
            target_repo=str(repo),
            specs_root=str(repo / "specs"),
        )
    except SpecReadError as error:
        outcomes.passed = False
        outcomes.checks.append(
            {
                "name": "validate_spec",
                "spec": spec_name,
                "status": "fail",
            }
        )
        outcomes.validation["refusals"].append(
            {"layer": "read", "severity": "refusal", "message": str(error)}
        )
        return None, None, None
    spec = spec_dir / "spec.md"
    _add_findings(outcomes, report, name="validate_spec", spec=spec_name)
    return spec, spec_text, report


def _frontmatter(path: Path) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None
    marker = "---\n"
    if not text.startswith(marker):
        return None
    end = text.find("\n---\n", len(marker))
    if end < 0:
        return None
    try:
        document = yaml.safe_load(text[len(marker) : end])
    except yaml.YAMLError:
        return None
    return document if isinstance(document, dict) else None


def _reconcile_corpus(
    repo: Path, affected: set[str], outcomes: ValidationOutcome
) -> None:
    started = time.perf_counter()
    refusals: list[dict[str, str]] = []
    corpus: dict[str, set[str]] = {}
    for spec_path in sorted((repo / "specs").glob("*/spec.md")):
        frontmatter = _frontmatter(spec_path)
        spec_name = spec_path.parent.name
        if frontmatter is None:
            if spec_name in affected:
                refusals.append(
                    {
                        "layer": "corpus_reconciliation",
                        "message": f"{spec_path}: frontmatter is unreadable",
                    }
                )
            continue
        dependencies = frontmatter.get("depends_on_landed", [])
        corpus[spec_name] = {name.strip() for name in dependencies if isinstance(
            name, str
        )}
        if spec_name in affected:
            for dependency in corpus[spec_name]:
                if not (repo / "specs" / dependency / "spec.md").is_file():
                    refusals.append(
                        {
                            "layer": "corpus_reconciliation",
                            "message": (
                                f"{spec_path}: depends_on_landed names missing trio "
                                f"{dependency}"
                            ),
                        }
                    )
    for dependencies in corpus.values():
        for dependency in dependencies:
            if dependency in affected:
                refusals.append(
                    {
                        "layer": "corpus_reconciliation",
                        "message": f"dangling changed-trio reference: {dependency}",
                    }
                )
    for dependency in affected:
        if not any(
            dependency in dependencies
            for dependencies in corpus.values()
        ) and not (repo / "specs" / dependency / "spec.md").is_file():
            refusals.append(
                {
                    "layer": "corpus_reconciliation",
                    "message": (
                        f"affected trio {dependency} was removed but its corpus "
                        "references were not reconciled"
                    ),
                }
            )
    outcomes.checks.append(
        {
            "name": "corpus_reference_reconciliation",
            "status": "pass" if not refusals else "fail",
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )
    if refusals:
        outcomes.passed = False
        outcomes.validation["refusals"].extend(refusals)


def _load_json(path: Path, label: str, outcomes: ValidationOutcome) -> dict[str, Any]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(document, dict):
            raise ValueError("document is not an object")
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as error:
        outcomes.passed = False
        _append_release_refusal(
            outcomes, f"{label} is unreadable, malformed or not an object: {error}"
        )
        return {}
    return document


def _append_release_refusal(
    outcomes: ValidationOutcome, message: str, *, epic: str | None = None
) -> None:
    outcomes.passed = False
    outcomes.validation["refusals"].append(
        {
            "layer": "release_declaration",
            "severity": "refusal",
            "message": message,
            "spec": epic,
        }
    )


def _same_nodes(
    epic: dict[str, Any], graph: Any
) -> list[str]:
    expected: dict[str, dict[str, list[str]]] = {}
    for node in epic["nodes"]:
        expected[node["id"]] = {
            "depends_on": list(node.get("depends_on", [])),
            "depends_on_merged": list(node.get("depends_on_merged", [])),
        }
    observed = {
        node.id: {
            "depends_on": list(node.depends_on),
            "depends_on_merged": list(node.depends_on_merged),
        }
        for node in graph.nodes
    }
    if expected != observed:
        return [
            "derived nodes or edges disagree with declared epic "
            + str(epic.get("id"))
        ]
    return []


def _schedule_map(
    document: dict[str, Any], label: str, outcomes: ValidationOutcome
) -> list[str] | None:
    schedules = document.get(label)
    if not isinstance(schedules, dict) or not schedules:
        _append_release_refusal(outcomes, f"{label} is absent, empty or malformed")
        return None
    return schedules


def _validate_schedule_map(
    schedule_map: dict[str, Any],
    labels: dict[str, dict[str, str]],
    story_labels: set[str],
    outcomes: ValidationOutcome,
) -> None:
    for capacity, schedule in schedule_map.items():
        if not capacity.isdigit() or not isinstance(schedule, list):
            _append_release_refusal(
                outcomes, f"schedule capacity {capacity!r} is malformed"
            )
            continue
        room = int(capacity)
        seen: dict[str, int] = {}
        previous = 0
        for position, row in enumerate(schedule, 1):
            if not isinstance(row, dict) or row.get("round") != position:
                _append_release_refusal(
                    outcomes,
                    f"schedule {capacity} rows are not complete or ordered at {position}",
                )
                continue
            groups = row.get("groups")
            if not isinstance(groups, list):
                _append_release_refusal(
                    outcomes, f"schedule {capacity} round {position} lacks groups"
                )
                continue
            group_keys: list[str] = []
            for group in groups:
                if not isinstance(group, dict):
                    _append_release_refusal(
                        outcomes, f"schedule {capacity} group is malformed"
                    )
                    continue
                epic_name = group.get("epic")
                stories = group.get("stories")
                if not isinstance(epic_name, str) or not isinstance(
                    stories, list
                ):
                    _append_release_refusal(
                        outcomes,
                        f"schedule {capacity} round {position} group is malformed",
                    )
                    continue
                if epic_name not in labels:
                    _append_release_refusal(
                        outcomes, f"schedule story group names missing epic {epic_name}"
                    )
                if not all(isinstance(story, str) for story in stories):
                    _append_release_refusal(
                        outcomes,
                        f"schedule story set for {epic_name} is malformed",
                    )
                    continue
                if len(stories) != len(set(stories)):
                    _append_release_refusal(
                        outcomes,
                        f"schedule story group duplicates stories in {epic_name}",
                    )
                if len(stories) > room:
                    _append_release_refusal(
                        outcomes,
                        f"schedule {capacity} round {position} group {epic_name} "
                        "exceeds declared story capacity",
                    )
                if epic_name in group_keys:
                    _append_release_refusal(
                        outcomes,
                        f"schedule {capacity} round {position} repeats epic "
                        f"{epic_name}",
                    )
                group_keys.append(epic_name)
                for story in stories:
                    if story not in story_labels:
                        _append_release_refusal(
                            outcomes,
                            f"schedule story {story} is not a declared DAG node",
                        )
                    elif story in seen:
                        _append_release_refusal(
                            outcomes,
                            f"schedule story {story} appears at rounds "
                            f"{seen[story]} and {position}",
                        )
                    else:
                        seen[story] = position
        missing = story_labels - set(seen)
        if missing:
            _append_release_refusal(
                outcomes,
                f"schedule {capacity} omits declared stories: {sorted(missing)!r}",
            )

        dependency_failures = []
        for story, position in seen.items():
            epic, node = story.rsplit("-", 1)
            for dependency in labels[epic][story]:
                dependency_position = seen.get(dependency)
                if dependency_position is None:
                    dependency_failures.append(f"{story} depends on unscheduled {dependency}")
                elif dependency_position >= position:
                    dependency_failures.append(
                        f"{story} at round {position} does not follow {dependency} "
                        f"at round {dependency_position}"
                    )
            if dependency_failures:
                _append_release_refusal(
                    outcomes,
                    "; ".join(dependency_failures),
                    epic=epic,
                )
                dependency_failures = []
    if not schedule_map:
        _append_release_refusal(outcomes, "no schedule declarations")


def _label_maps(
    dag: dict[str, Any], outcomes: ValidationOutcome
) -> tuple[dict[str, dict[str, list[str]]], set[str]]:
    labels: dict[str, dict[str, list[str]]] = {}
    story_labels: set[str] = set()
    epics = dag.get("epics")
    if not isinstance(epics, list):
        _append_release_refusal(outcomes, "release DAG epics are not a list")
        return labels, story_labels
    for epic in epics:
        if not isinstance(epic, dict) or not isinstance(
            epic.get("id"), str
        ) or not isinstance(epic.get("nodes"), list):
            _append_release_refusal(outcomes, "an epic or its nodes are malformed")
            continue
        epic_name = epic["id"]
        labels[epic_name] = {}
        for node in epic["nodes"]:
            if not isinstance(node, dict) or not isinstance(node.get("id"), str):
                _append_release_refusal(
                    outcomes, f"epic {epic_name} has a malformed node", epic=epic_name
                )
                continue
            node_name = node["id"].upper()
            story = f"{epic_name}-{node_name}"
            dependencies = [
                f"{epic_name}-{dependency.upper()}"
                for dependency in (
                    *node.get("depends_on", []),
                    *node.get("depends_on_merged", []),
                )
                if isinstance(dependency, str)
            ]
            labels[epic_name][story] = dependencies
            story_labels.add(story)
    return labels, story_labels


def _validate_release(repo: Path, outcomes: ValidationOutcome) -> None:
    started = time.perf_counter()
    package = _load_json(
        repo / RELEASE_ROOT / "release-packages.json",
        "release selection",
        outcomes,
    )
    dag = _load_json(
        repo / RELEASE_ROOT / "release-dag.json",
        "release DAG",
        outcomes,
    )
    labels, story_labels = _label_maps(dag, outcomes)
    package_labels = {
        str(item.get("id")): str(item.get("directory"))
        for item in (package.get("packages") or [])
        if isinstance(item, dict) and item.get("id") is not None and item.get(
            "directory"
        ) is not None
    }
    dag_labels = {
        epic["id"]: epic["directory"]
        for epic in dag.get("epics", [])
        if isinstance(epic, dict)
        and isinstance(epic.get("id"), str)
        and isinstance(epic.get("directory"), str)
    }
    if package_labels != dag_labels:
        _append_release_refusal(
            outcomes,
            "release packages and derived DAG membership disagree "
            f"{sorted(package_labels)!r} != {sorted(dag_labels)!r}",
        )

    stories = sum((len(members) for members in labels.values()), 0)
    landed = sum((len(epic["nodes"]) for epic in dag.get("epics", [])
                  if epic.get("state") == "landed"), 0)
    expected_counts = {
        "release.feature_areas": (len(labels), dag.get("feature_areas")),
        "release.stories": (stories, dag.get("stories")),
        "release.scenarios": (story_labels and None, dag.get("scenarios")),
        "release.tasks": (stories, dag.get("tasks")),
        "package.feature_areas": (len(package_labels), package.get("feature_areas")),
        "package.stories": (stories, package.get("stories")),
        "package.accepted": (landed, package.get("accepted_stories")),
        "package.remaining": (stories - landed, package.get("remaining_stories")),
    }
    for name, (observed, declared) in expected_counts.items():
        if observed != declared:
            _append_release_refusal(
                outcomes, f"{name} count is false: {declared!r} != {observed!r}"
            )

    for epic in dag.get("epics", []):
        if not isinstance(epic, dict) or not isinstance(
            epic.get("nodes"), list
        ) or not isinstance(epic.get("trio_sha256"), dict):
            continue
        spec_name = epic["id"]
        directory = repo / "specs" / str(epic.get("directory", spec_name))
        missing = [name for name in TRIO_DOCUMENTS if not (directory / name).is_file()]
        if missing:
            _append_release_refusal(
                outcomes,
                f"epic trio is incomplete: {missing}",
                epic=spec_name,
            )
            continue
        for name, declared in epic["trio_sha256"].items():
            if name not in TRIO_DOCUMENTS or not isinstance(declared, str):
                _append_release_refusal(
                    outcomes,
                    f"epic trio hash {name!r} is not a declared trio SHA",
                    epic=spec_name,
                )
                continue
            observed = _sha256((directory / name).read_bytes())
            if observed != declared:
                _append_release_refusal(
                    outcomes,
                    f"{spec_name}/{name} trio hash {declared} disagrees with source {observed}",
                    epic=spec_name,
                )
        try:
            spec_text = (directory / "spec.md").read_text(encoding="utf-8")
            tasks_text = (directory / "tasks.md").read_text(encoding="utf-8")
            graph = derive_workgraph(
                spec_text,
                epic_id=spec_name,
                feature=spec_name,
                specs_root=str(repo / "specs"),
                target_repo=str(repo),
                tasks_text=tasks_text,
            )
        except (OSError, UnicodeError, DerivationError) as error:
            _append_release_refusal(
                outcomes, f"epic graph derivation failed: {error}", epic=spec_name
            )
            continue
        problems = _same_nodes(epic, graph)
        for problem in problems:
            _append_release_refusal(outcomes, problem, epic=spec_name)

    for map_name in ("schedules", "schedule_matrix"):
        schedule_map = _schedule_map(dag, map_name, outcomes)
        if schedule_map is not None:
            _validate_schedule_map(schedule_map, labels, story_labels, outcomes)
    outcomes.checks.append(
        {
            "name": "release_selection_and_dag",
            "status": "pass" if outcomes.passed else "fail",
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        }
    )


def _run_planning_validation(
    repo: Path, changes: list[Change], base: str
) -> ValidationOutcome:
    outcome = ValidationOutcome(
        passed=True,
        checks=[],
        validation={
            "advisories": [],
            "checked": [],
            "information": [],
            "refusals": [],
            "skipped": [],
        },
    )
    affected: set[str] = set()
    for change in changes:
        match = re.match(r"^specs/([^/]+)/[^/]+$", change.path)
        if match:
            affected.add(match.group(1))

    for spec_name in sorted(affected):
        started = time.perf_counter()
        spec_path = repo / "specs" / spec_name / "spec.md"
        try:
            spec_text = spec_path.read_text(encoding="utf-8")
            report = validate_spec(
                repo / "specs" / spec_name,
                target_repo=str(repo),
                specs_root=str(repo / "specs"),
            )
        except (OSError, UnicodeError) as error:
            outcome.passed = False
            outcome.validation["refusals"].append(
                {
                    "layer": "read",
                    "severity": "refusal",
                    "message": f"cannot read completed trio {spec_name}: {error}",
                }
            )
            continue
        for finding in report.refusals:
            outcome.validation["refusals"].append(_finding_json(finding))
        for finding in report.advisories:
            outcome.validation["advisories"].append(_finding_json(finding))
        for finding in report.information:
            outcome.validation["information"].append(_finding_json(finding))
        outcome.validation["skipped"].extend(report.skipped)
        outcome.validation["checked"].extend(report.checked)
        if report.refusals:
            outcome.passed = False
        outcome.checks.append(
            {
                "name": "validate_spec",
                "spec": spec_name,
                "status": "pass" if not report.refusals else "fail",
                "duration_ms": round((time.perf_counter() - started) * 1000, 3),
            }
        )

        derivation_started = time.perf_counter()
        try:
            tasks_text = (repo / "specs" / spec_name / "tasks.md").read_text(
                encoding="utf-8"
            )
            graph = derive_workgraph(
                spec_text,
                epic_id=spec_name,
                feature=spec_name,
                specs_root=str(repo / "specs"),
                target_repo=str(repo),
                tasks_text=tasks_text,
            )
            status = "pass"
            if not graph.nodes:
                status = "fail"
                outcome.validation["refusals"].append(
                    {
                        "layer": "workgraph",
                        "severity": "refusal",
                        "message": "task-aware graph has no story nodes",
                    }
                )
        except (DerivationError, OSError, UnicodeError) as error:
            status = "fail"
            outcome.passed = False
            outcome.validation["refusals"].append(
                {
                    "layer": "workgraph",
                    "severity": "refusal",
                    "message": str(error),
                }
            )
        outcome.checks.append(
            {
                "name": "derive_workgraph",
                "spec": spec_name,
                "status": status,
                "duration_ms": round(
                    (time.perf_counter() - derivation_started) * 1000,
                    3,
                ),
            }
        )

        identity_started = time.perf_counter()
        if status == "pass":
            try:
                facts = landed_facts(
                    repo,
                    spec_name,
                    default_branch=base,
                    fetch=False,
                )
                baseline = {
                    story_key: {
                        "commit": fact.commit,
                        "fingerprint": fingerprint(
                            repo, fact.commit, spec_name, story_key
                        ),
                        "kind": fact.kind.value,
                    }
                    for story_key, fact in facts.items()
                }
                result = derive_delta(
                    spec_text,
                    baseline=baseline,
                    epic_id=spec_name,
                    feature=spec_name,
                    specs_root=str(repo / "specs"),
                    target_repo=str(repo),
                    tasks_text=tasks_text,
                )
                reopened = [
                    node_id
                    for node_id, provenance in result.provenance.items()
                    if provenance.get("reopened")
                ]
                if reopened:
                    outcome.passed = False
                    status = "fail"
                    outcome.validation["refusals"].append(
                        {
                            "layer": "landed_story_identity",
                            "severity": "refusal",
                            "message": (
                                "landed stories changed identity: "
                                + json.dumps(reopened, sort_keys=True)
                            ),
                        }
                    )
            except Exception as error:
                outcome.passed = False
                status = "fail"
                outcome.validation["refusals"].append(
                    {
                        "layer": "landed_story_identity",
                        "severity": "refusal",
                        "message": str(error),
                    }
                )
        else:
            status = "fail"
        outcome.checks.append(
            {
                "name": "landed_story_identity",
                "spec": spec_name,
                "status": status,
                "duration_ms": round(
                    (time.perf_counter() - identity_started) * 1000, 3
                ),
            }
        )

    any_release = any(
        _planning_path(change.path)
        and (
            change.path in RELEASE_JSON
            or change.path.startswith(f"{RELEASE_ROOT}/")
            or any(
                dependency in affected
                for dependency in (change.path,)
            )
        )
        for change in changes
    )
    if any_release:
        _validate_release(repo, outcome)
    _reconcile_corpus(repo, affected, outcome)
    return outcome


def _write_report(path: Path, document: dict[str, Any]) -> None:
    payload = json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")
    sys.stderr.write("planning-route evidence: " + payload)


def _route_report(
    *,
    policy_digest: str,
    identity: dict[str, str] | None,
    route: str,
    changes: list[Change],
    reasons: list[str],
    checks: list[dict[str, Any]] | None = None,
    validation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "policy_digest": policy_digest,
        "identity": identity,
        "route": route,
        "reasons": reasons,
        "changed": [change.as_json() for change in changes],
        "checks": checks or [],
        "validation": validation or {},
    }


def _run_fallback(repo: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        POLICY["fallback_command"],
        cwd=repo,
        env=os.environ.copy(),
        check=False,
    )


def run(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    event, event_reason = _event_document(
        Path(args.event_file) if args.event_file else None
    )
    checkout = args.checkout or args.candidate
    identity, reasons = _event_identity(
        repo=repo,
        event_name=args.event_name,
        event=event,
        base=args.base,
        source=args.source_head,
        candidate=args.candidate,
        checkout=checkout,
    )
    if event_reason:
        identity = None
        reasons = [event_reason, *reasons]
    if identity is None:
        report = _route_report(
            policy_digest=_sha256(_canonical(POLICY)),
            identity=None,
            route="full",
            changes=[],
            reasons=reasons,
        )
        _write_report(Path(args.report), report)
        result = _run_fallback(repo)
        return result.returncode

    if not _clean_worktree(repo):
        identity = None
        changes: list[Change] = []
        route = "full"
        route_reasons = ["candidate worktree is dirty or has untracked inputs"]
    else:
        try:
            changes, change_reason = _read_changes(repo, identity["base"], identity["candidate"])
        except GitError as error:
            changes, change_reason = [], f"complete diff cannot be read: {error.stderr}"
        if change_reason:
            route = "full"
            route_reasons = [change_reason]
        else:
            route, route_reasons = classify(changes)

    if route == "planning":
        outcome = _run_planning_validation(repo, changes, identity["base"])
        report = _route_report(
            policy_digest=_sha256(_canonical(POLICY)),
            identity=identity,
            route="planning",
            changes=changes,
            reasons=[],
            checks=outcome.checks,
            validation=outcome.validation,
        )
        _write_report(Path(args.report), report)
        return 0 if outcome.passed else 2

    report = _route_report(
        policy_digest=_sha256(_canonical(POLICY)),
        identity=identity,
        route="full",
        changes=changes,
        reasons=route_reasons,
    )
    _write_report(Path(args.report), report)
    result = _run_fallback(repo)
    return result.returncode


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--event-file", required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--source-head", required=True)
    parser.add_argument("--checkout", required=True)
    parser.add_argument("--report", required=True)
    return parser


def main() -> int:
    return run(_parser().parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
