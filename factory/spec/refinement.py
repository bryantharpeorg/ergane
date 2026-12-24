"""Bounded refinement-record parsing, references and ownership checks."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

import yaml

from factory.verify.criteria import parse_spec
from factory.workgraph.contention import DeclaredWrites
from factory.workgraph.models import WorkGraph
# The fence scan and the heading moved to a leaf module the prompt can import
# (D-084); `refinement.SECTION_HEADING` still resolves through this import.
from factory.workgraph.story_record import SECTION_HEADING, record_span  # noqa: F401

RECORD_LIMIT_BYTES = 96 * 1024
STORY_LIMIT = 256
SEMANTIC_SKIP = "semantic correctness not reviewed; record completeness is not semantic approval"


@dataclass(frozen=True)
class RefinementRecordReport:
    refusals: tuple[str, ...] = ()
    advisories: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    checked: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()


def _refusal(message: str) -> str:
    return f"refinement_record: {message}"


def _fail(refusals: list[str], where: str, message: str) -> None:
    refusals.append(_refusal(f"{where}: {message}" if where else message))


class _StrictSafeLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        keys: list[Any] = []
        for key_node, _value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in keys:
                raise ValueError(f"duplicate YAML key {key!r}")
            keys.append(key)
        return super().construct_mapping(node, deep=deep)


def _scan_yaml_events(yaml_text: str) -> None:
    try:
        for event in yaml.parse(yaml_text, Loader=yaml.SafeLoader):
            anchor = getattr(event, "anchor", None)
            tag = getattr(event, "tag", None)
            if isinstance(event, yaml.AliasEvent) or anchor is not None:
                raise ValueError("YAML anchors and aliases are not supported")
            if tag is not None:
                raise ValueError(f"YAML tag {tag} is not supported")
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error


def _reject_non_string_keys(value: Any) -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"mapping key {key!r} must be a string")
            _reject_non_string_keys(item)
    elif isinstance(value, list):
        for item in value:
            _reject_non_string_keys(item)


def _extract_record(plan_text: str) -> str:
    start, end = record_span(plan_text)
    yaml_text = "\n".join(plan_text.splitlines()[start:end]).strip()
    if not yaml_text:
        raise ValueError("empty refinement record")
    return yaml_text


def _parse_record(plan_text: str) -> dict[str, Any]:
    yaml_text = _extract_record(plan_text)
    encoded = yaml_text.encode("utf-8")
    if len(encoded) > RECORD_LIMIT_BYTES:
        raise ValueError(f"refinement record is {len(encoded)} bytes, over the {RECORD_LIMIT_BYTES} byte limit")
    _scan_yaml_events(yaml_text)
    try:
        record = yaml.load(yaml_text, Loader=_StrictSafeLoader)
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error
    if not isinstance(record, dict):
        raise ValueError("refinement record must be a mapping")
    _reject_non_string_keys(record)
    stories = record.get("stories", {})
    if isinstance(stories, (dict, list)) and len(stories) > STORY_LIMIT:
        raise ValueError(f"refinement record has more than {STORY_LIMIT} stories")
    return record


def _safe_target_path(
    target: Path, value: Any, where: str, refusals: list[str]
) -> Path | None:
    if (
        not isinstance(value, str)
        or not value
        or "\x00" in value
        or "\\" in value
        or PurePosixPath(value).is_absolute()
    ):
        _fail(refusals, where, "path must be a nonempty target-relative string")
        return None
    pure = PurePosixPath(value)
    if not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
        _fail(refusals, where, "path must be target-relative and concrete")
        return None
    return target / value


def _resolve_within(
    target: Path, candidate: Path, where: str, refusals: list[str]
) -> Path | None:
    try:
        resolved = candidate.resolve(strict=False)
        target_root = target.resolve()
        resolved.relative_to(target_root)
    except (OSError, ValueError, RuntimeError) as error:
        message = "path resolves outside the target repository" if isinstance(error, ValueError) else f"unsafe path: {error}"
        _fail(refusals, where, message)
        return None
    return resolved


def _nonempty_strings(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def _exact_keys(
    value: Any, required: set[str], optional: set[str], where: str, refusals: list[str]
) -> bool:
    if not isinstance(value, dict):
        _fail(refusals, where, "must be a mapping")
        return False
    keys = set(value)
    missing, unknown = sorted(required - keys), sorted(keys - required - optional)
    if missing:
        _fail(refusals, where, f"missing keys {', '.join(missing)}")
    if unknown:
        _fail(refusals, where, f"unsupported keys {', '.join(unknown)}")
    return not missing and not unknown


def _validate_test_entry(entry: Any, where: str, refusals: list[str]) -> None:
    required = {"path", "status", "disposition", "assertion", "decision"}
    if not _exact_keys(entry, required, set(), where, refusals):
        return
    for field in ("path", "assertion", "decision"):
        if not isinstance(entry[field], str) or not entry[field].strip():
            _fail(refusals, f"{where}.{field}", "must be a nonempty string")
    if entry["status"] not in {"existing", "new"}:
        _fail(refusals, f"{where}.status", "must be 'existing' or 'new'")
    if entry["disposition"] not in {"preserve", "replace", "add"}:
        _fail(refusals, f"{where}.disposition", "must be 'preserve', 'replace', or 'add'")
    if entry["status"] == "new" and entry["disposition"] != "add":
        _fail(refusals, f"{where}.disposition", "a new test must pair with 'add'")
    if entry["status"] == "existing" and entry["disposition"] not in {"preserve", "replace"}:
        _fail(
            refusals,
            f"{where}.disposition",
            "an existing test must pair with 'preserve' or 'replace'",
        )


def _validate_story(
    story: Any, where: str, target: Path, refusals: list[str]
) -> tuple[list[str], list[str]]:
    required = {
        "tests", "preserved_behavior", "checks", "writes", "shared_writes", "open_questions"
    }
    optional = {"no_test_change_reason", "no_write_reason"}
    if not _exact_keys(story, required, optional, where, refusals):
        return [], []

    test_paths: list[str] = []
    tests = story["tests"]
    if not isinstance(tests, list):
        _fail(refusals, f"{where}.tests", "must be a list")
        tests = []
    else:
        for index, entry in enumerate(tests):
            entry_where = f"{where}.tests[{index}]"
            _validate_test_entry(entry, entry_where, refusals)
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                test_paths.append(entry["path"])
                _safe_target_path(target, entry["path"], f"{entry_where}.path", refusals)
    no_tests = story.get("no_test_change_reason", "")
    if not isinstance(no_tests, str):
        _fail(refusals, f"{where}.no_test_change_reason", "must be a string")
        no_tests = ""
    if not tests and not no_tests.strip():
        _fail(refusals, f"{where}.tests", "empty list requires a nonempty no_test_change_reason")
    if tests and no_tests.strip():
        _fail(refusals, f"{where}.no_test_change_reason", "must be empty when tests are declared")

    if not _nonempty_strings(story["preserved_behavior"]):
        _fail(
            refusals,
            f"{where}.preserved_behavior",
            "must be a nonempty list of nonempty strings",
        )

    checks = story["checks"]
    check_keys = {"development", "handoff", "independent", "release"}
    if not isinstance(checks, dict):
        _fail(refusals, f"{where}.checks", "must be a mapping")
    elif _exact_keys(checks, check_keys, set(), f"{where}.checks", refusals):
        for field, message in (
            ("development", "must be a nonempty list of nonempty strings"),
            ("release", "must be a nonempty list of nonempty strings"),
        ):
            if not _nonempty_strings(checks[field]):
                _fail(refusals, f"{where}.checks.{field}", message)
        if checks["handoff"] != "declared_gates":
            _fail(
                refusals,
                f"{where}.checks.handoff",
                "must be literal 'declared_gates'; a development subset is not the handoff boundary",
            )
        if checks["independent"] != "declared_pipeline":
            _fail(refusals, f"{where}.checks.independent", "must be literal 'declared_pipeline'")

    write_paths: list[str] = []
    writes = story["writes"]
    if not isinstance(writes, list) or any(not isinstance(item, str) for item in writes):
        _fail(refusals, f"{where}.writes", "must be a list of target-relative strings")
    else:
        write_paths = writes
        for index, path in enumerate(writes):
            path_where = f"{where}.writes[{index}]"
            candidate = _safe_target_path(target, path, path_where, refusals)
            if candidate is not None:
                _resolve_within(target, candidate, path_where, refusals)
    no_writes = story.get("no_write_reason", "")
    if not isinstance(no_writes, str):
        _fail(refusals, f"{where}.no_write_reason", "must be a string")
        no_writes = ""
    if not writes and not no_writes.strip():
        _fail(refusals, f"{where}.writes", "empty list requires a nonempty no_write_reason")
    if writes and no_writes.strip():
        _fail(refusals, f"{where}.no_write_reason", "must be empty when writes are declared")

    shared = story["shared_writes"]
    if not isinstance(shared, list):
        _fail(refusals, f"{where}.shared_writes", "must be a list")
        shared = []
    for index, entry in enumerate(shared):
        _validate_shared_write(entry, f"{where}.shared_writes[{index}]", target, refusals)

    questions = story["open_questions"]
    if not isinstance(questions, list) or any(
        not isinstance(item, str) or not item.strip() for item in questions
    ):
        _fail(refusals, f"{where}.open_questions", "must be a list of nonempty strings")
        questions = []
    if questions:
        redacted = "; ".join(_redact(item) for item in questions[:4])
        _fail(
            refusals,
            f"{where}.open_questions",
            f"unresolved questions remain (redacted: {redacted})",
        )
    return test_paths, write_paths


def _validate_shared_write(
    entry: Any, where: str, target: Path, refusals: list[str]
) -> None:
    required = {"path", "other_spec", "other_story", "disposition", "reason"}
    if not _exact_keys(entry, required, set(), where, refusals):
        return
    for field in ("other_spec", "other_story", "reason"):
        if not isinstance(entry[field], str) or not entry[field].strip():
            _fail(refusals, f"{where}.{field}", "must be a nonempty string")
    candidate = _safe_target_path(target, entry.get("path"), f"{where}.path", refusals)
    if candidate is not None:
        _resolve_within(target, candidate, f"{where}.path", refusals)
    if entry.get("disposition") not in {"merge_order", "integration_owner", "concurrent"}:
        _fail(
            refusals,
            f"{where}.disposition",
            "must be 'merge_order', 'integration_owner', or 'concurrent'",
        )


def _redact(value: str) -> str:
    pattern = re.compile(r"(?i)\b(api[-_ ]?key|token|secret|password)\b\s*[:=]\s*[^,;\s]+")
    return pattern.sub(r"\g<1>: [redacted]", value)[:180]


def _resolve_revision(target: Path, revision: Any, where: str, refusals: list[str]) -> None:
    if not isinstance(revision, str) or not revision.strip():
        _fail(refusals, where, "reviewed_revision must be a nonempty string")
        return
    command = ["git", "-C", str(target), "cat-file", "-e", f"{revision}^{{commit}}"]
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        completed = subprocess.run(
            command, env=env, check=False, capture_output=True, text=True, timeout=5
        )
    except (OSError, subprocess.SubprocessError) as error:
        _fail(refusals, where, f"reviewed_revision could not be resolved locally: {error}")
        return
    if completed.returncode != 0:
        _fail(
            refusals,
            where,
            f"reviewed_revision {revision!r} does not resolve locally in the target repository",
        )


def _dependencies(spec_text: str) -> set[str] | None:
    lines = spec_text.splitlines()
    if not lines or lines[0] != "---":
        return set()
    if "---" not in lines[1:]:
        return None
    try:
        frontmatter = yaml.safe_load("\n".join(lines[1 : lines[1:].index("---") + 1]))
    except yaml.YAMLError:
        return None
    if not isinstance(frontmatter, dict):
        return None
    dependencies = frontmatter.get("depends_on_landed", [])
    if not isinstance(dependencies, list) or any(
        not isinstance(item, str) for item in dependencies
    ):
        return None
    return set(dependencies)


def check_refinement_record(
    spec_dir: Path,
    *,
    graph: WorkGraph | None = None,
    target_repo: Path | str,
    specs_root: Path | str,
) -> RefinementRecordReport:
    spec_dir = Path(spec_dir)
    target = Path(target_repo)
    specs_root = Path(specs_root)
    try:
        plan_text = (spec_dir / "plan.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return RefinementRecordReport(
            skipped=(f"legacy absence cannot be determined: plan.md is unreadable ({error})",)
        )
    try:
        record = _parse_record(plan_text)
    except LookupError:
        return RefinementRecordReport(skipped=("legacy absence: refinement record not checked",))
    except ValueError as error:
        return RefinementRecordReport(refusals=(_refusal(f"record syntax: {error}"),))

    refusals: list[str] = []
    checked: list[str] = []
    skipped: list[str] = []
    advisories: list[str] = []
    _exact_keys(record, {"version", "reviewed_revision", "stories"}, set(), "record", refusals)
    if record.get("version") != 1 or isinstance(record.get("version"), bool):
        _fail(refusals, "record.version", "unsupported version; version must be integer 1")

    stories = record.get("stories")
    if not isinstance(stories, dict):
        _fail(refusals, "record.stories", "must be a mapping")
        stories = {}
    if graph is not None:
        checked.append("coverage")
        expected = {
            node.story_key for node in graph.nodes
        } | set(graph.satisfied_stories)
        extra, missing = sorted(set(stories) - expected), sorted(expected - set(stories))
        if extra or missing:
            where = "record.stories: keys must be exactly the declared stories"
            if missing:
                where += f"; missing {', '.join(missing)}"
            if extra:
                where += f"; extra {', '.join(extra)}"
            refusals.append(_refusal(where))
    else:
        skipped.append("coverage: derived graph unavailable; story coverage not checked")

    declared_tests: dict[str, list[str]] = {}
    declared_writes: dict[str, list[str]] = {}
    for key, story in stories.items():
        tests, writes = _validate_story(story, str(key), target, refusals)
        declared_tests[key] = tests
        declared_writes[key] = writes

    if target.is_dir():
        checked.append("references")
        _resolve_revision(target, record.get("reviewed_revision"), "record.reviewed_revision", refusals)
        for key, paths in declared_tests.items():
            for index, path in enumerate(paths):
                story = stories[key]
                if not isinstance(story, dict) or not isinstance(story.get("tests"), list):
                    continue
                entry = story["tests"][index] if index < len(story["tests"]) else None
                if not isinstance(entry, dict) or entry.get("status") != "existing":
                    continue
                where = f"{key}.tests[{index}].path"
                candidate = _safe_target_path(target, path, where, refusals)
                if candidate is None:
                    continue
                resolved = _resolve_within(target, candidate, where, refusals)
                if resolved is not None and not resolved.is_file():
                    _fail(refusals, where, "existing reference must resolve to a regular file")
    else:
        skipped.append("references: target unavailable; reference checks not run")

    if graph is None:
        skipped.append("contention: derived graph unavailable; shared-write ordering not checked")
    else:
        checked.append("contention")
        for story_key, paths in declared_writes.items():
            entries = stories.get(story_key, {}).get("shared_writes", [])
            for index, entry in enumerate(entries):
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                    continue
                where = f"{story_key}.shared_writes[{index}]"
                if entry["path"] not in paths:
                    _fail(
                        refusals,
                        where,
                        f"path is not declared in {story_key}.writes; a shared write cannot be unowned",
                    )
                _check_disposition(
                    spec_dir,
                    graph,
                    specs_root,
                    str(story_key),
                    entry,
                    where,
                    refusals,
                    skipped,
                    advisories,
                )

    return RefinementRecordReport(
        refusals=tuple(refusals),
        advisories=tuple(advisories),
        skipped=tuple([*skipped, SEMANTIC_SKIP]),
        checked=tuple(checked),
    )


def _check_disposition(
    spec_dir: Path,
    graph: WorkGraph,
    specs_root: Path,
    story_key: str,
    entry: Mapping[str, Any],
    where: str,
    refusals: list[str],
    skipped: list[str],
    advisories: list[str],
) -> None:
    disposition = entry.get("disposition")
    other_spec, other_story = entry.get("other_spec"), entry.get("other_story")
    if not isinstance(other_spec, str) or not isinstance(other_story, str):
        return
    if "/" in other_spec or other_spec in {"", ".", ".."}:
        _fail(refusals, f"{where}.other_spec", "path must be target-relative and concrete")
        return

    if other_spec == graph.epic_id:
        node_ids = {node.id for node in graph.nodes}
        landed_ids = {key.lower() for key in graph.satisfied_stories}
        other_id = other_story.lower()
        if other_id not in node_ids | landed_ids:
            _fail(refusals, f"{where}.other_story", f"{other_story} is not declared in this spec")
            return
        if landed_ids & {story_key.lower(), other_id}:
            # A delta graph holds neither a landed story nor its edges, so no
            # disposition could be matched against it. Nor does one need to be:
            # one of the pair is in git, and the other is built on top of it.
            return
        if disposition == "merge_order":
            other_node = next((node for node in graph.nodes if node.id == other_id), None)
            has_edge = story_key.lower() in (other_node.depends_on_merged if other_node else []) or any(
                edge.node_id == other_id and edge.depends_on_merged == story_key.lower()
                for edge in graph.inferred_edges
            )
            if not has_edge:
                _fail(refusals, where, "disposition merge_order has no corresponding merge edge")
        elif disposition == "concurrent":
            declared = _concurrent_declarations((spec_dir / "spec.md").read_text(encoding="utf-8"))
            one = other_story in declared.get(story_key, ())
            both = story_key in declared.get(other_story, ())
            if not (one and both):
                _fail(
                    refusals,
                    where,
                    "disposition concurrent requires matching concurrent_with declarations and a record reason",
                )
        elif disposition == "integration_owner":
            writers = _writers_for_path(
                graph,
                (spec_dir / "tasks.md").read_text(encoding="utf-8"),
                entry["path"],
            )
            if len(writers) != 1:
                _fail(
                    refusals,
                    where,
                    "integration_owner requires exactly one story to declare the shared-file write",
                )
        return

    other_dir = specs_root / other_spec
    if not other_dir.is_dir():
        skipped.append(
            f"cross-spec shared writer {other_spec} unavailable; corpus input not checked"
        )
        return
    try:
        other_text = (other_dir / "spec.md").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        other_text = ""
    if other_story not in _spec_stories(other_text):
        _fail(refusals, f"{where}.other_story", f"{other_story} is not declared in {other_spec}")
        return
    if disposition == "concurrent":
        advisories.append(
            f"{where}: cross-spec concurrency is advisory only and must be resolved by final release ownership"
        )
        return
    dependencies = _dependencies((spec_dir / "spec.md").read_text(encoding="utf-8"))
    if dependencies is None:
        skipped.append(
            f"cross-spec landing prerequisite {other_spec} unavailable; frontmatter not checked"
        )
    elif other_spec not in dependencies:
        _fail(refusals, where, f"{graph.epic_id} does not declare {other_spec} in depends_on_landed")


def declared_writes(spec_dir: Path) -> dict[str, DeclaredWrites]:
    """node id → what its record entry says it writes, for the slice check.

    Empty when there is no record to read. An entry of the wrong shape says
    nothing here; `check_refinement_record` is where it is refused.
    """
    try:
        record = _parse_record((Path(spec_dir) / "plan.md").read_text(encoding="utf-8"))
    except (OSError, LookupError, ValueError):
        return {}
    stories = record.get("stories")
    epic_id = Path(spec_dir).resolve().name
    declared: dict[str, DeclaredWrites] = {}
    for key, story in stories.items() if isinstance(stories, dict) else ():
        if not isinstance(story, dict):
            continue
        writes, shared = story.get("writes"), story.get("shared_writes")
        reason = story.get("no_write_reason")
        declared[key.lower()] = DeclaredWrites(
            writes=frozenset(
                path for path in writes if isinstance(path, str)
            ) if isinstance(writes, list) else frozenset(),
            writes_nothing=isinstance(reason, str) and bool(reason.strip()),
            shared=frozenset(
                (entry["path"], entry["other_story"].lower())
                for entry in shared
                if isinstance(entry, dict)
                and entry.get("other_spec") == epic_id
                and isinstance(entry.get("path"), str)
                and isinstance(entry.get("other_story"), str)
            ) if isinstance(shared, list) else frozenset(),
        )
    return declared


def _concurrent_declarations(spec_text: str) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    try:
        from factory.workgraph.derive import _declarations

        for story, declaration in _declarations(spec_text).items():
            result[story] = set(declaration.concurrent_with)
    except (ValueError, TypeError):
        pass
    return result


def _writers_for_path(graph: WorkGraph, tasks_text: str, path: str) -> set[str]:
    from factory.workgraph.contention import slice_files

    files = slice_files(graph, tasks_text=tasks_text)
    return {
        node.story_key
        for node in graph.nodes
        if path in files.get(node.id, frozenset())
    }


def _spec_stories(spec_text: str) -> set[str]:
    try:
        return {
            item.key for item in parse_spec(spec_text) if item.key.startswith("US")
        }
    except (ValueError, TypeError):
        return set()
