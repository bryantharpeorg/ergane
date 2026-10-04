"""Required CI route for planning-only changes and its full fallback."""

from __future__ import annotations

import argparse
import hashlib
import re
import json
import subprocess
import time
from pathlib import Path
from typing import Any, Mapping, Sequence

from factory.roadmap.models import read_roadmap
from factory.spec.composition import validate_spec
from factory.verify.criteria import parse_spec
from factory.workgraph.derive import derive_workgraph
from factory.workgraph.delta import fingerprint_for
from factory.workgraph.landed import LandedFact, LandedKind, _resolve_default_head, landed_facts

class _RouteIdentityFailure(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        identity: Mapping[str, str] | None = None,
        paths: Sequence[str] | None = None,
    ) -> None:
        super().__init__(message)
        self.identity = identity
        self.paths = paths


def _run(arguments: Sequence[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(arguments, cwd=cwd, text=True, capture_output=True, check=False)


def _run_child(arguments: Sequence[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(arguments, cwd=cwd, text=True, check=False)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git(repo_root: Path, *arguments: str) -> str:
    result = _run(["git", "-C", str(repo_root), *arguments], cwd=repo_root)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git failed with no output")
    return result.stdout


def _event_identity(
    event_name: str,
    event_data: Mapping[str, Any],
    repo_root: Path,
    checkout_input: str,
) -> dict[str, str]:
    SHA_RE = re.compile(r"^[0-9a-f]{40}$")
    identity = {
        "event_name": event_name,
        "base": "unknown",
        "source": "unknown",
        "tested": "unknown",
        "checked_out": "unknown",
        "checked_tree": "unknown",
        "checkout_input": checkout_input,
    }
    try:
        if event_name == "pull_request":
            pull_request = event_data["pull_request"]
            base = pull_request["base"]["sha"]
            source = pull_request["head"]["sha"]
            event_tested = pull_request.get("merge_commit_sha")
        elif event_name == "merge_group":
            merge_group = event_data["merge_group"]
            base = merge_group["base_sha"]
            tested = source = merge_group["head_sha"]
            event_tested = tested
        elif event_name == "push":
            base = event_data["before"]
            tested = source = event_data["after"]
            event_tested = tested
        else:
            raise ValueError(f"unsupported CI event {event_name}")
    except (KeyError, TypeError) as error:
        raise ValueError(f"event shape is not exact for {event_name}: {error}") from error

    def refuse(message: str, **available: str) -> None:
        raise _RouteIdentityFailure(message, identity={**identity, **available})

    def exact_commit(value: Any, label: str) -> str:
        if not isinstance(value, str) or not SHA_RE.match(value):
            refuse(f"{label} requires an exact 40-character commit SHA")
        assert isinstance(value, str)
        return value

    def available_commit(value: str, label: str) -> None:
        if _run(
            ["git", "-C", str(repo_root), "cat-file", "-e", f"{value}^{{commit}}"],
            cwd=repo_root,
        ).returncode:
            refuse(f"{label} references an unavailable commit")

    base = exact_commit(base, "event base commit")
    source = exact_commit(source, "event source commit")
    identity.update({"base": base, "source": source})
    checked_out = _git(repo_root, "rev-parse", "HEAD").strip()
    checked_tree = _git(repo_root, "rev-parse", "HEAD^{tree}").strip()
    identity.update({"checked_out": checked_out, "checked_tree": checked_tree})
    available_commit(base, "event base commit")
    available_commit(source, "event source commit")

    checkout_input = exact_commit(checkout_input, "checked-out input")
    identity["checkout_input"] = checkout_input
    available_commit(checkout_input, "checked-out input")

    if event_name == "pull_request":
        if event_tested is None:
            tested = checkout_input
        else:
            tested = exact_commit(event_tested, "event merge commit")
            identity["tested"] = tested
            available_commit(tested, "event merge commit")
            if checkout_input != tested:
                refuse("checked-out input contradicts the event merge commit")
    else:
        tested = exact_commit(event_tested, "event tested commit")
        identity["tested"] = tested
        available_commit(tested, "event tested commit")
        if checkout_input != tested:
            refuse("checked-out input contradicts the event tested commit")

    identity["tested"] = tested
    if len({base, tested}) != 2:
        refuse("event base and tested commits must be distinct")
    if event_name == "pull_request" and source == tested:
        refuse("PR source equals synthetic tested merge")

    if checked_out != checkout_input:
        refuse("actual Git HEAD contradicts the checked-out input")
    if _git(repo_root, "status", "--porcelain=v1", "--untracked-files=normal").strip():
        refuse("checked-out worktree is dirty or has untracked input")

    if event_name == "pull_request":
        try:
            _assert_merge_parents(
                repo_root,
                tested,
                source,
                base,
                require_source=True,
                exact_parents=True,
            )
        except ValueError as error:
            refuse(str(error))
    elif event_name == "push":
        _assert_merge_parents(repo_root, tested, None, base)
    elif event_name == "merge_group":
        _assert_merge_parents(repo_root, tested, None, base, require_min_two_parents=True)
    return {
        "event_name": event_name,
        "base": base,
        "source": source,
        "tested": tested,
        "checked_out": checked_out,
        "checked_tree": checked_tree,
        "checkout_input": checkout_input,
    }


def _assert_merge_parents(
    repo_root: Path,
    tested: str,
    source: str | None,
    base: str,
    require_source: bool = False,
    require_min_two_parents: bool = False,
    exact_parents: bool = False,
) -> None:
    parents = _git(repo_root, "rev-list", "--parents", "-n1", tested).split()
    if exact_parents and (len(parents) != 3 or parents[1:] != [base, source]):
        raise ValueError("tested merge parents are not the exact ordered base/source pair")
    if base not in parents:
        raise ValueError("tested merge does not declare the base parent")
    if require_source and (source is None or source not in parents):
        raise ValueError("PR source is not the declared parent of tested merge")
    if require_min_two_parents and len(parents) < 2:
        raise ValueError("native merge-group head is not a synthetic merge")


def _changed_paths(repo_root: Path, base: str, tested: str) -> list[str]:
    output = _git(
        repo_root,
        "diff-tree",
        "--name-only",
        "--no-renames",
        "--no-color",
        "-z",
        "-r",
        base,
        tested,
    )
    paths = [path for path in output.split("\0") if path]
    if not paths:
        raise ValueError("empty or unreadable diff")
    return sorted(set(paths))


def _mode_or_symlink_change(repo_root: Path, base: str, tested: str) -> str | None:
    output = _git(
        repo_root,
        "diff-tree",
        "--raw",
        "--no-renames",
        "--no-color",
        "-z",
        "-r",
        base,
        tested,
    )
    tokens = output.split("\0")
    for index in range(0, len(tokens) - 1, 2):
        metadata = tokens[index]
        if not metadata.startswith(":") or index + 1 >= len(tokens):
            return "unreadable raw diff"
        fields = metadata[1:].split()
        if len(fields) != 5:
            return "unreadable raw diff"
        old_mode, new_mode, _, _, status = fields
        if status not in {"A", "D", "M"}:
            return f"unsupported diff status {status}"
        for mode in (old_mode, new_mode):
            if mode != "000000" and mode != "100644":
                return "mode or file-type change is not a planning path"
    return None


def _read_git_text(repo_root: Path, revision: str, path: str) -> str | None:
    result = _run(
        ["git", "-C", str(repo_root), "show", f"{revision}:{path}"],
        cwd=repo_root,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def _changed_paths_for_event(
    event_name: str,
    event_file: Path,
    repo_root: Path,
    checkout_input: str,
) -> tuple[dict[str, str], list[str]]:
    try:
        event_data = json.loads(event_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read exact event payload: {error}") from error
    if not isinstance(event_data, dict):
        raise ValueError("event payload is not an object")
    key = (
        "pull_request"
        if event_name == "pull_request"
        else "merge_group" if event_name == "merge_group" else (
            "before" if event_name == "push" else "after"
        )
    )
    if event_name == "push" and not all(k in event_data for k in ("before", "after")):
        raise ValueError("event payload does not include before/after")
    elif event_name in ("pull_request", "merge_group") and key not in event_data:
        raise ValueError(f"event payload does not include {key}")
    identity = _event_identity(event_name, event_data, repo_root, checkout_input)
    try:
        paths = _changed_paths(repo_root, identity["base"], identity["tested"])
    except RuntimeError as error:
        raise _RouteIdentityFailure(
            f"event diff unavailable: {error}",
            identity=identity,
        ) from error
    if _mode_or_symlink_change(repo_root, identity["base"], identity["tested"]):
        raise _RouteIdentityFailure(
            "mode or symlink change is not a planning path",
            identity=identity,
            paths=paths,
        )
    return identity, paths


def _is_planning_path(path: str, specs_root: str) -> bool:
    parts = tuple(part for part in Path(path).parts if part)
    if len(parts) == 3 and parts[0] == specs_root and parts[2] in {
        "spec.md",
        "plan.md",
        "tasks.md",
    }:
        return True
    if len(parts) == 3 and parts[:2] == (
        "docs",
        "operator-release-2026-09-19",
    ):
        if parts[2] in {"release-packages.json", "release-dag.json"}:
            return True
        return parts[2].endswith(".md")
    return False


def _classify(paths: Sequence[str], specs_root: str) -> bool:
    return bool(paths) and all(_is_planning_path(path, specs_root) for path in paths)


def _read_git_blob(repo_root: Path, revision: str, path: str) -> str:
    return _git(repo_root, "show", f"{revision}:{path}")


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"cannot read {label}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{label} is not an object")
    return value


def _task_count(tasks_text: str) -> int:
    return sum(1 for line in tasks_text.splitlines() if line.startswith("- [ ]"))


def _spec_counts(spec_text: str) -> dict[str, int]:
    requirements = parse_spec(spec_text)
    story_count = sum(requirement.kind.name == "STORY" for requirement in requirements)
    scenario_count = sum(
        len(requirement.scenarios)
        for requirement in requirements
        if requirement.kind.name == "STORY"
    )
    return {"stories": story_count, "scenarios": scenario_count}


def _compare_derived_graph(
    *,
    repo_root: Path,
    specs_root: str,
    directory: str,
    epic: Mapping[str, Any],
) -> None:
    directory = epic["directory"]
    root = repo_root / specs_root / directory
    if not root.exists():
        raise ValueError(f"planning trio {directory} is missing")
    for name in ("spec.md", "plan.md", "tasks.md"):
        if not (root / name).is_file():
            raise ValueError(f"planning trio {directory} has no {name}")
    graph = derive_workgraph(
        (root / "spec.md").read_text(encoding="utf-8"),
        epic_id=directory,
        feature=directory,
        specs_root=specs_root,
        target_repo=str(repo_root),
        tasks_text=(root / "tasks.md").read_text(encoding="utf-8"),
    )
    release_nodes = epic.get("nodes", [])
    derived_nodes = {node.id: node for node in graph.nodes}
    if len(release_nodes) != len(derived_nodes):
        raise ValueError(f"derived graph identity differs for {directory}")
    for release_node in release_nodes:
        node_id = release_node["id"]
        derived = derived_nodes.get(node_id)
        if derived is None:
            raise ValueError(f"derived graph identity differs for {directory}:{node_id}")
        if set(release_node["depends_on"]) != set(derived.depends_on):
            raise ValueError(f"derived graph edge differs for {directory}:{node_id}")
        if set(release_node["depends_on_merged"]) != set(derived.depends_on_merged):
            raise ValueError(f"derived graph edge differs for {directory}:{node_id}")


def _validate_trio(
    *,
    repo_root: Path,
    specs_root: str,
    epic: Mapping[str, Any],
) -> list[dict[str, str]]:
    directory = epic["directory"]
    root = repo_root / specs_root / directory
    report = validate_spec(
        root,
        target_repo=str(repo_root),
        specs_root=specs_root,
    )
    if report.verdict != "pass":
        raise ValueError(f"planning validator refused {directory}: {report.refusals}")
    counts = _spec_counts((root / "spec.md").read_text(encoding="utf-8"))
    if counts["stories"] != len(epic.get("nodes", [])):
        raise ValueError(f"planning story count differs for {directory}")
    if counts["scenarios"] != epic.get("scenarios"):
        raise ValueError(f"planning scenario count differs for {directory}")
    tasks = _task_count((root / "tasks.md").read_text(encoding="utf-8"))
    if tasks != epic.get("tasks"):
        raise ValueError(f"planning task count differs for {directory}")
    _compare_derived_graph(
        repo_root=repo_root,
        specs_root=specs_root,
        directory=directory,
        epic=epic,
    )
    return [{"layer": finding.layer, "message": finding.message} for finding in report.advisories]


def _validate_affected_trio(
    *,
    repo_root: Path,
    specs_root: str,
    directory: str,
) -> None:
    root = repo_root / specs_root / directory
    for name in ("spec.md", "plan.md", "tasks.md"):
        if not (root / name).is_file():
            raise ValueError(f"planning trio {directory} has no {name}")
    report = validate_spec(
        root,
        target_repo=str(repo_root),
        specs_root=specs_root,
    )
    if report.verdict != "pass":
        raise ValueError(f"planning validator refused {directory}: {report.refusals}")


def _affected_spec_dirs(paths: Sequence[str], specs_root: str) -> list[str]:
    return sorted(
        {
            Path(path).parts[1]
            for path in paths
            if Path(path).parts[:1] == (specs_root,)
        }
    )


def _validate_landed_fingerprints(
    repo_root: Path,
    base: str,
    affected_specs: Sequence[str],
    specs_root: str,
) -> None:
    _assert_complete_exact_landing_history(repo_root, base)
    for spec_dir in affected_specs:
        path = f"{specs_root}/{spec_dir}/spec.md"
        base_text = _base_spec_text(repo_root, base, path)
        if base_text is None:
            continue
        tested_text = _read_git_text(repo_root, "HEAD", path)
        if tested_text is None:
            raise ValueError(f"landed story identity disappeared from {spec_dir}")
        base_keys = _story_keys(base_text)
        missing = set(base_keys) - set(_story_keys(tested_text))
        if missing:
            raise ValueError(f"landed story identity disappeared from {spec_dir}:{min(missing)}")
        facts = _landing_facts_at_base(repo_root, spec_dir, base, base_keys)
        for story in facts:
            if fingerprint_for(base_text, story).digest != fingerprint_for(tested_text, story).digest:
                raise ValueError(f"landed story identity changed in {spec_dir}:{story}")


def _validate_schedule_rows(
    schedule: Any,
    *,
    selected_labels: set[str],
    dependencies: Mapping[str, set[str]],
    group_capacity: int,
    epic_capacity: int,
    accepted_labels: set[str] | None = None,
) -> set[str]:
    if not isinstance(schedule, list) or not schedule:
        raise ValueError("schedule is not a nonempty row list")
    scheduled: set[str] = set()
    previous_round = 0
    for row in schedule:
        if not isinstance(row, dict) or not isinstance(row.get("groups"), list):
            raise ValueError("schedule row is not a group list")
        round_number = row.get("round")
        if not isinstance(round_number, int) or round_number <= previous_round:
            raise ValueError("schedule rounds are not consecutive unique integers")
        previous_round = round_number
        groups = row["groups"]
        if len(groups) > epic_capacity:
            raise ValueError(f"schedule round {round_number} exceeds epic capacity")
        if not groups:
            raise ValueError("schedule round has no group")
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("stories"), list):
                raise ValueError("schedule group has no story list")
            epic = group.get("epic")
            stories = group["stories"]
            if not isinstance(epic, str) or not stories:
                raise ValueError("schedule group has an incomplete identity")
            if len(stories) > group_capacity:
                raise ValueError(
                    f"schedule group in round {round_number} exceeds story capacity"
                )
            labels = [story for story in stories]
            for label in labels:
                if label not in selected_labels:
                    raise ValueError(f"schedule includes unknown story {label}")
            if len(labels) != len(set(labels)):
                raise ValueError(f"schedule round {round_number} repeats a story")
            if scheduled & set(labels):
                raise ValueError(f"schedule repeats {sorted(scheduled & set(labels))}")
            for label in labels:
                unsatisfied = dependencies.get(label, set()) - scheduled
                unsatisfied -= accepted_labels or set()
                if unsatisfied:
                    raise ValueError(
                        f"schedule round {round_number} runs {label} "
                        f"before {sorted(unsatisfied)}"
                    )
            scheduled.update(labels)
    return scheduled


def _validate_release_schedules(
    dag: Mapping[str, Any],
    selected_labels: set[str],
    dependencies: Mapping[str, set[str]],
) -> None:
    capacity = dag.get("default_capacity")
    if not isinstance(capacity, dict) or not isinstance(
        capacity.get("active_epics"), int
    ) or not isinstance(capacity.get("stories_per_epic"), int):
        raise ValueError("release DAG has malformed default capacity")
    if not isinstance(dag.get("schedule_matrix"), dict) or not dag["schedule_matrix"]:
        raise ValueError("release DAG has no schedule matrix")
    if not isinstance(dag.get("remaining_schedule_matrix"), dict) or not dag["remaining_schedule_matrix"]:
        raise ValueError("release DAG has no remaining schedule matrix")
    if not isinstance(dag.get("schedules"), dict) or not dag["schedules"]:
        raise ValueError("release DAG has no top-level schedules")
    for stories_per_epic, schedule in dag["schedules"].items():
        if not isinstance(stories_per_epic, str) or not stories_per_epic.isdigit():
            raise ValueError(f"malformed schedule key {stories_per_epic}")
        scheduled = _validate_schedule_rows(
            schedule,
            selected_labels=selected_labels,
            dependencies=dependencies,
            group_capacity=int(stories_per_epic),
            epic_capacity=capacity["active_epics"],
        )
        remaining = selected_labels - scheduled
        if remaining:
            raise ValueError(f"schedule {stories_per_epic} omits {min(remaining)}")
    for name in dag["schedule_matrix"]:
        if not re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", name):
            raise ValueError(f"malformed schedule_matrix key {name}")
        epic_capacity, stories_per_epic = (int(value) for value in name.split("x"))
        if (
            epic_capacity > max(capacity["active_epics"], 2)
            or stories_per_epic > max(capacity["stories_per_epic"], 4)
        ):
            raise ValueError(f"schedule_matrix {name} exceeds declared capacity")
        scheduled = _validate_schedule_rows(
            dag["schedule_matrix"][name],
            selected_labels=selected_labels,
            dependencies=dependencies,
            group_capacity=stories_per_epic,
            epic_capacity=epic_capacity,
        )
        if scheduled != selected_labels:
            raise ValueError(f"schedule_matrix {name} has incomplete coverage")
    if not dag["remaining_schedule_matrix"]:
        raise ValueError("release DAG has no remaining schedule")
    for name in dag["remaining_schedule_matrix"]:
        if not re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", name):
            raise ValueError(f"malformed remaining schedule key {name}")
        epic_capacity, stories_per_epic = (int(value) for value in name.split("x"))
        if epic_capacity > capacity["active_epics"] or (
            stories_per_epic > capacity["stories_per_epic"]
        ):
            raise ValueError(f"remaining schedule {name} exceeds declared capacity")
        schedule = dag["remaining_schedule_matrix"][name]
        scheduled_without_ordering = {
            story
            for row in schedule
            for group in row.get("groups", [])
            for story in group.get("stories", [])
        }
        accepted_labels = selected_labels - scheduled_without_ordering
        scheduled = _validate_schedule_rows(
            schedule,
            selected_labels=selected_labels,
            dependencies=dependencies,
            group_capacity=stories_per_epic,
            epic_capacity=epic_capacity,
            accepted_labels=accepted_labels,
        )
        admission = dag.get("admission")
        if not isinstance(admission, dict):
            raise ValueError("release DAG has no admission declaration")
        if len(scheduled) != admission.get("remaining_stories"):
            raise ValueError(f"remaining schedule {name} has the wrong story count")
        if scheduled == selected_labels:
            raise ValueError(f"remaining schedule {name} leaves release scope")


def _assert_acyclic(dependencies: Mapping[str, set[str]], noun: str) -> None:
    resolved: set[str] = set()
    visiting: set[str] = set()

    def visit(label: str) -> None:
        if label in resolved:
            return
        if label in visiting:
            raise ValueError(f"{noun} dependency cycle includes {label}")
        visiting.add(label)
        for dependency in dependencies[label]:
            visit(dependency)
        visiting.remove(label)
        resolved.add(label)

    for label in sorted(dependencies):
        visit(label)


def _source_release_counts(repo_root: Path, dag: Mapping[str, Any]) -> None:
    selected = dag.get("epics")
    if not isinstance(selected, list):
        return
    stories = scenarios = tasks = 0
    for epic in selected:
        directory = epic.get("directory")
        epic_root = repo_root / "specs" / directory
        try:
            spec = (epic_root / "spec.md").read_text(encoding="utf-8")
            tasks_text = (epic_root / "tasks.md").read_text(encoding="utf-8")
        except OSError as error:
            raise ValueError(f"cannot read trio {directory}: {error}") from error
        counts = _spec_counts(spec)
        stories += counts["stories"]
        scenarios += counts["scenarios"]
        tasks += _task_count(tasks_text)
    for key, observed in (("stories", stories), ("scenarios", scenarios), ("tasks", tasks)):
        if dag.get(key) != observed:
            raise ValueError(f"release count {key} disagrees with actual planning sources")


def _validate_epic_schedule(
    schedule: Any,
    node_ids: set[str],
    *,
    dependencies: Mapping[str, set[str]],
    story_capacity: int,
) -> None:
    if not isinstance(schedule, list):
        raise ValueError("local schedule is not a list")
    scheduled: set[str] = set()
    for groups in schedule:
        if not isinstance(groups, list):
            raise ValueError("local schedule row is not a list")
        if len(groups) != len(set(groups)):
            raise ValueError("local schedule row repeats a story")
        if len(groups) > story_capacity:
            raise ValueError("local schedule exceeds story capacity")
        for node_id in groups:
            if node_id not in node_ids:
                raise ValueError(f"local schedule has unknown story {node_id}")
            if node_id in scheduled:
                raise ValueError(f"local schedule repeats {node_id}")
            unsatisfied = dependencies.get(node_id, set()) - scheduled
            if unsatisfied:
                raise ValueError(
                    f"local schedule runs {node_id} before "
                    f"{sorted(unsatisfied)}"
                )
        for node_id in groups:
            unsatisfied = dependencies.get(node_id, set()) - scheduled
            if unsatisfied:
                raise ValueError(
                    f"local schedule runs {node_id} before "
                    f"{sorted(unsatisfied)}"
                )
            scheduled.add(node_id)
    if scheduled != node_ids:
        missing = sorted(node_ids - scheduled)
        raise ValueError(f"local schedule omits {missing}")


def _validate_release(
    repo_root: Path,
    base: str,
    affected_specs: Sequence[str],
    specs_root: str,
) -> list[dict[str, str]]:
    for directory in affected_specs:
        _validate_affected_trio(
            repo_root=repo_root,
            specs_root=specs_root,
            directory=directory,
        )
    release = repo_root / "docs" / "operator-release-2026-09-19"
    packages = _load_json(release / "release-packages.json", "release-packages")
    dag = _load_json(release / "release-dag.json", "release-dag")
    if packages.get("release") != dag.get("release"):
        raise ValueError("release identities differ")
    admission = dag.get("admission")
    if not isinstance(admission, dict):
        raise ValueError("release DAG has no admission declaration")
    count_keys = (
        ("feature_areas", "selected_specs"),
        ("stories", "selected_stories"),
    )
    for package_key, admission_key in count_keys:
        if packages.get(package_key) != admission.get(admission_key):
            raise ValueError(f"release count {package_key} disagrees with admission")
    for package_key, dag_key in (("feature_areas", "feature_areas"), ("stories", "stories")):
        if packages.get(package_key) != dag.get(dag_key):
            raise ValueError(f"release count {package_key} disagrees with DAG")
    for key in ("accepted_stories", "remaining_stories"):
        if packages.get(key) != admission.get(key):
            raise ValueError(f"release count {key} disagrees with admission")
    for key in ("feature_areas", "stories", "scenarios", "tasks"):
        if packages.get(key) is not None and packages.get(key) != dag.get(key):
            raise ValueError(f"release count {key} disagrees with source-derived declaration")
    epic_list = dag.get("epics")
    if not isinstance(epic_list, list):
        raise ValueError("release DAG has no epic list")
    epic_by_directory: dict[str, dict[str, Any]] = {}
    epic_ids: set[str] = set()
    for epic in epic_list:
        if not isinstance(epic, dict) or not isinstance(epic.get("directory"), str) or (
            not isinstance(epic.get("id"), str)
        ):
            raise ValueError("release DAG has malformed epic")
        directory = epic["directory"]
        if directory in epic_by_directory:
            raise ValueError("release DAG has duplicate epic identity")
        if epic["id"] in epic_ids:
            raise ValueError("release DAG has duplicate epic ID")
        epic_ids.add(epic["id"])
        epic_by_directory[directory] = epic
    package_roots: dict[str, str] = {}
    for package in packages.get("packages", []):
        if not isinstance(package, dict) or not isinstance(
            package.get("directory"), str
        ) or not isinstance(package.get("id"), str):
            raise ValueError("release package has malformed identity")
        package_roots[package["directory"]] = package["id"]
    selected_directories = {epic["directory"]: epic["id"] for epic in epic_list}
    if package_roots != selected_directories:
        raise ValueError("release package roots differ from DAG roots")

    corpus = read_roadmap(str(repo_root / specs_root))
    entries = {entry.spec_dir: entry for entry in corpus.entries}
    advisories: list[dict[str, str]] = []
    dependencies: dict[str, set[str]] = {}
    epic_dependencies: dict[str, set[str]] = {}
    selected_labels: set[str] = set()
    for epic in epic_list:
        directory = str(epic["directory"])
        if directory not in entries:
            raise ValueError(f"release epic absent from corpus: {directory}")
        declared_hashes = epic.get("trio_sha256")
        root = repo_root / specs_root / directory
        for name in ("spec.md", "plan.md", "tasks.md"):
            if not (root / name).is_file():
                raise ValueError(f"missing trio document {root / name}")
            if not isinstance(declared_hashes, dict) or declared_hashes.get(name) != _sha256_file(root / name):
                raise ValueError(f"stale trio hash for {directory}/{name}")

        source_counts = _spec_counts((root / "spec.md").read_text(encoding="utf-8"))
        source_tasks = _task_count((root / "tasks.md").read_text(encoding="utf-8"))
        nodes = epic.get("nodes")
        if not isinstance(nodes, list):
            raise ValueError(f"release epic {directory} has no node list")
        if source_counts["stories"] != len(nodes):
            raise ValueError(f"release story count differs from source for {directory}")
        if source_counts["scenarios"] != epic.get("scenarios"):
            raise ValueError(f"release scenario count differs from source for {directory}")
        if source_tasks != epic.get("tasks"):
            raise ValueError(f"release task count differs from source for {directory}")
        for node in nodes:
            if not isinstance(node, dict) or not isinstance(node.get("id"), str):
                raise ValueError(f"release epic {directory} has a malformed node")
        node_ids = {node["id"] for node in nodes}
        _compare_derived_graph(
            repo_root=repo_root,
            specs_root=specs_root,
            directory=directory,
            epic=epic,
        )
        schedules = epic.get("schedules")
        if not isinstance(schedules, dict) or not schedules:
            raise ValueError(f"release epic {directory} has no local schedules")
        for stories_per_epic, schedule in schedules.items():
            if not isinstance(stories_per_epic, str) or not stories_per_epic.isdigit():
                raise ValueError(f"malformed local schedule key {stories_per_epic}")
            local_dependencies = {node["id"]: set() for node in nodes}
            for node in nodes:
                for edge_key in ("depends_on", "depends_on_merged"):
                    edges = node.get(edge_key, [])
                    if not isinstance(edges, list) or not all(
                        isinstance(edge, str) for edge in edges
                    ):
                        raise ValueError(f"{node['id']} has malformed {edge_key}")
                    local_dependencies[node["id"]].update(edges)
            _validate_epic_schedule(
                schedule,
                node_ids,
                dependencies=local_dependencies,
                story_capacity=int(stories_per_epic),
            )
        declared_dependencies = epic.get("dependencies")
        operational_dependencies = epic.get("operational_dependencies")
        if not isinstance(declared_dependencies, list) or not all(
            isinstance(dependency, str) for dependency in declared_dependencies
        ):
            raise ValueError(f"malformed epic dependency list for {epic.get('id')}")
        if not isinstance(operational_dependencies, list) or not all(
            isinstance(dependency, str) for dependency in operational_dependencies
        ):
            raise ValueError(
                f"malformed operational dependency list for {epic.get('id')}"
            )
        allowed_dependencies = set(operational_dependencies) | {
            epic_by_directory[path]["id"]
            for path in epic.get("depends_on_landed", [])
            if isinstance(path, str)
        }
        for dependency in operational_dependencies:
            if dependency not in epic_ids:
                raise ValueError(f"unknown epic dependency {dependency}")
        if set(declared_dependencies) != allowed_dependencies:
            raise ValueError(
                f"unknown or changed epic dependency set for {epic.get('id')}"
            )

        local_ids = set()
        for node in nodes:
            node_id = node["id"]
            if node_id in local_ids:
                raise ValueError(f"release epic {directory} repeats node {node_id}")
            local_ids.add(node_id)
        story_labels = {f"{epic['id']}-{node_id.upper()}" for node_id in local_ids}
        if len(nodes) != epic.get("stories", len(nodes)):
            raise ValueError(f"release story count differs for {epic['id']}")
        dependencies.update(
            {label: set() for label in story_labels}
        )
        for node in nodes:
            label = f"{epic['id']}-{node['id'].upper()}"
            for edge_key in ("depends_on", "depends_on_merged"):
                edges = node.get(edge_key, [])
                if not isinstance(edges, list) or not all(
                    isinstance(edge, str) for edge in edges
                ):
                    raise ValueError(f"{label} has malformed {edge_key}")
                dependencies[label].update(
                    f"{epic['id']}-{edge.upper()}" for edge in edges
                )
            for edge in dependencies[label]:
                if edge not in story_labels:
                    raise ValueError(f"release node dependency {edge} dangles")
        selected_labels.update(story_labels)
        if directory in affected_specs:
            advisories.extend(
                _validate_trio(repo_root=repo_root, specs_root=specs_root, epic=epic)
            )

    for spec_dir in affected_specs:
        if spec_dir not in entries:
            raise ValueError(f"affected trio is not in current corpus: {spec_dir}")
    for entry in entries.values():
        dangling = [dependency for dependency in entry.depends_on_landed if dependency not in entries]
        if dangling:
            raise ValueError(f"corpus dependency {entry.spec_dir} -> {dangling} dangles")

    _source_release_counts(repo_root, dag)
    _assert_acyclic(
        {entry.spec_dir: set(entry.depends_on_landed) for entry in entries.values()},
        "planning corpus",
    )
    _assert_acyclic(epic_dependencies, "release epics")
    _assert_acyclic(dependencies, "release")
    _validate_release_schedules(dag, selected_labels, dependencies)
    _validate_landed_fingerprints(repo_root, base, affected_specs, specs_root)
    return advisories


def _story_keys(spec_text: str) -> list[str]:
    return [
        requirement.key
        for requirement in parse_spec(spec_text)
        if requirement.kind.name == "STORY"
    ]


def _base_spec_text(repo_root: Path, base: str, path: str) -> str | None:
    try:
        text = _read_git_text(repo_root, base, path)
        # A failed show is not proof of absence: the tree can still name an
        # unreadable blob. Only an absent tree entry admits a new spec.
        if text is None and _git(repo_root, "ls-tree", "-z", base, "--", path):
            raise ValueError("existing tree entry could not be read")
        return text
    except Exception as error:
        raise ValueError(f"base spec unavailable for {path}: {error}") from error


def _assert_complete_exact_landing_history(repo_root: Path, base: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{40}", base):
        raise ValueError("landing baseline requires an exact event base commit SHA")
    try:
        resolved = _git(repo_root, "rev-parse", "--verify", f"{base}^{{commit}}").strip()
        # Use the reader's own resolver, including its preference for origin/<SHA>.
        # Checking only the object or a few remote-tracking refs misses local
        # branches and tags that Git resolves under that same short name.
        reader_head = _resolve_default_head(repo_root, base, fetch=False)
    except Exception as error:
        raise ValueError(f"landing history unavailable for {base}: {error}") from error
    if resolved != base:
        raise ValueError(f"ambiguous landing reference for {base}: it resolves to {resolved}")
    if reader_head != base:
        raise ValueError(f"ambiguous landing reference for {base}: reader resolves to {reader_head}")
    # Refuse conflicting aliases even if Git happened to prefer an exact one.
    for reference in (
        f"refs/heads/{base}", f"refs/tags/{base}", f"refs/origin/{base}",
        f"refs/heads/origin/{base}", f"refs/tags/origin/{base}",
        f"refs/remotes/origin/{base}", f"refs/remotes/origin/{base}/HEAD",
    ):
        result = _run(
            ["git", "-C", str(repo_root), "rev-parse", "--verify", "--quiet", f"{reference}^{{commit}}"],
            cwd=repo_root,
        )
        if result.returncode == 0 and result.stdout.strip() != base:
            raise ValueError(f"ambiguous landing reference {reference}: it resolves to {result.stdout.strip()}")
    try:
        shallow = _git(repo_root, "rev-parse", "--is-shallow-repository").strip()
        if shallow != "false":
            raise ValueError(f"incomplete landing history for {base}")
        count = _git(repo_root, "rev-list", "--count", base).strip()
    except RuntimeError as error:
        raise ValueError(f"landing history unavailable for {base}: {error}") from error
    if not count.isdigit() or int(count) <= 0:
        raise ValueError(f"landing history for {base} produced no commits")


def _landing_facts_at_base(
    repo_root: Path,
    spec_dir: str,
    base: str,
    base_keys: Sequence[str],
) -> dict[str, Any]:
    try:
        facts = landed_facts(repo_root, spec_dir, default_branch=base, fetch=False)
    except Exception as error:
        raise ValueError(f"landing facts unavailable for {spec_dir}: {error}") from error
    if not isinstance(facts, dict):
        raise ValueError(f"malformed landing identity for {spec_dir}: expected a fact mapping")
    for story, fact in facts.items():
        commit = getattr(fact, "commit", None)
        if (
            story not in base_keys
            or not isinstance(fact, LandedFact)
            or fact.story_key != story
            or not isinstance(fact.kind, LandedKind)
            or not isinstance(commit, str)
            or not re.fullmatch(r"[0-9a-f]{40}", commit)
        ):
            raise ValueError(f"malformed landing identity for {spec_dir}:{story}")
        reachable = _run(
            ["git", "-C", str(repo_root), "merge-base", "--is-ancestor", commit, base],
            cwd=repo_root,
        )
        if reachable.returncode != 0:
            raise ValueError(f"malformed landing identity for {spec_dir}:{story}: commit is not readable base ancestry")
    return facts


def _write_report(report: Mapping[str, Any], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(report, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _fallback_command() -> list[str]:
    return ["uv", "run", "pytest", "-q"]


def _fallback_check(
    repo_root: Path,
    *,
    reason: str,
    report_path: Path | None,
    event_name: str = "unknown",
    identity: Mapping[str, str] | None = None,
    paths: Sequence[str] | None = None,
) -> int:
    argv = list(_fallback_command())
    start = time.monotonic()
    child = _run_child(argv, cwd=repo_root)
    duration = time.monotonic() - start
    report: dict[str, Any] = {
        "route": "full_pytest",
        "verdict": "pass" if child.returncode == 0 else "fail",
        "reason": reason,
        "command": list(argv),
        "returncode": child.returncode,
        "duration_seconds": duration,
        "planned_checks": ["unfiltered pytest"],
        "semantic_review_available": False,
        "semantic_note": "semantic correctness was not reviewed",
    }
    if identity:
        report.update(
            {
                "event_name": identity["event_name"],
                "base_commit": identity["base"],
                "source_commit": identity["source"],
                "tested_commit": identity["tested"],
                "checked_commit": identity["checked_out"],
                "checkout_input": identity["checkout_input"],
                "checked_tree": identity["checked_tree"],
                "changed_paths": sorted(set(paths or [])),
                "changed_paths_status": "available" if paths else "unavailable",
            }
        )
    else:
        try:
            checked_commit = _git(repo_root, "rev-parse", "HEAD").strip()
            checked_tree = _git(repo_root, "rev-parse", "HEAD^{tree}").strip()
        except Exception:
            checked_commit = checked_tree = "unknown"
        report.update(
            {
                "event_name": event_name,
                "base_commit": "unknown",
                "source_commit": "unknown",
                "tested_commit": "unknown",
                "checked_commit": checked_commit,
                "checkout_input": "unknown",
                "checked_tree": checked_tree,
                "changed_paths": sorted(set(paths or [])),
                "changed_paths_status": "unavailable",
            }
        )
    if report_path is not None:
        _write_report(report, report_path)
    return child.returncode


def _planning_check(
    *,
    repo_root: Path,
    identity: Mapping[str, str],
    paths: Sequence[str],
) -> dict[str, Any]:
    affected = _affected_spec_dirs(paths, "specs")
    advisories = _validate_release(
        repo_root,
        identity["base"],
        affected,
        "specs",
    )
    executed_checks = [
        "supported planning validation and release reconciliation",
    ]
    return {
        "route": "planning_checks",
        "verdict": "pass",
        "reason": "exact supported planning content",
        "event_name": identity["event_name"],
        "base_commit": identity["base"],
        "source_commit": identity["source"],
        "tested_commit": identity["tested"],
        "checked_commit": identity["checked_out"],
        "checkout_input": identity["checkout_input"],
        "checked_tree": identity["checked_tree"],
        "changed_paths": sorted(set(paths)),
        "executed_checks": executed_checks,
        "planned_checks": [
            "supported spec validation",
            "task-aware graph derivation",
            "trio hashes",
            "release counts",
            "corpus references",
            "release schedules",
        ],
        "failed_check": None,
        "advisories": advisories,
        "semantic_review_available": False,
        "semantic_note": "semantic correctness was not reviewed",
    }


def _route_with_identity(
    *,
    event_name: str,
    event_file: Path,
    repo_root: Path,
    report_path: Path,
    checkout_input: str,
) -> int:
    report: dict[str, Any] = {
        "route": "unknown",
        "verdict": "fail",
        "reason": "route not determined",
        "event_name": event_name,
        "changed_paths": [],
        "planned_checks": [],
        "semantic_review_available": False,
    }
    route_started = time.monotonic()
    try:
        identity, paths = _changed_paths_for_event(
            event_name,
            event_file,
            repo_root,
            checkout_input,
        )
    except _RouteIdentityFailure as error:
        report["reason"] = f"identity unavailable: {error}"
        fallback = _fallback_check(
            repo_root,
            reason=report["reason"],
            report_path=report_path,
            event_name=event_name,
            identity=error.identity,
            paths=list(error.paths or []),
        )
        report["fallback"] = {
            "returncode": fallback,
            "verdict": "pass" if fallback == 0 else "fail",
            "planned_checks": [],
            "command": list(_fallback_command()),
        }
        report["verdict"] = "pass" if fallback == 0 else "fail"
        report["route"] = "full_pytest"
        report["returncode"] = fallback
        return fallback
    except Exception as error:
        report["reason"] = f"identity unavailable: {error}"
        fallback = _fallback_check(
            repo_root,
            reason=report["reason"],
            report_path=report_path,
            event_name=event_name,
            paths=[],
        )
        report["fallback"] = {
            "returncode": fallback,
            "verdict": "pass" if fallback == 0 else "fail",
            "planned_checks": [],
            "command": list(_fallback_command()),
        }
        report["verdict"] = "pass" if fallback == 0 else "fail"
        report["route"] = "full_pytest"
        report["returncode"] = fallback
        return fallback
    if not _classify(paths, "specs"):
        return _fallback_check(
            repo_root,
            reason="mixed/non-planning path",
            report_path=report_path,
            identity=identity,
            paths=paths,
        )
    report.update(
        {
            "event_name": identity["event_name"],
            "base_commit": identity["base"],
            "source_commit": identity["source"],
            "tested_commit": identity["tested"],
            "checked_commit": identity["checked_out"],
            "checkout_input": identity["checkout_input"],
            "changed_paths": sorted(set(paths)),
        }
    )
    try:
        report.update(_planning_check(repo_root=repo_root, identity=identity, paths=paths))
    except Exception as error:
        report["route"] = "planning_checks"
        report["verdict"] = "fail"
        report["reason"] = f"planning validation refused: {error}"
        report["checked_tree"] = _git(repo_root, "rev-parse", "HEAD^{tree}").strip()
        report["executed_checks"] = [
            "supported planning validation and release reconciliation"
        ]
        report["failed_check"] = "supported planning validation and release reconciliation"
        report["planned_checks"] = [
            "supported spec validation",
            "task-aware graph derivation",
            "trio hashes",
            "release counts",
            "corpus references",
            "release schedules",
        ]
        report["returncode"] = 2
        report["duration_seconds"] = time.monotonic() - route_started
        _write_report(report, report_path)
        return 2
    report["duration_seconds"] = time.monotonic() - route_started
    _write_report(report, report_path)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="required CI planning-only route")
    parser.add_argument("--event-name", required=True)
    parser.add_argument("--event-file", required=True, type=Path)
    parser.add_argument("--repo-root", type=Path, default=Path("."))
    parser.add_argument("--checked-out", default="")
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    return _route_with_identity(
        event_name=args.event_name,
        event_file=args.event_file,
        repo_root=args.repo_root.resolve(),
        report_path=args.report,
        checkout_input=args.checked_out,
    )


if __name__ == "__main__":
    raise SystemExit(main())
