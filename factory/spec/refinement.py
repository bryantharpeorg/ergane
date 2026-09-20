"""Strict refinement-record parsing, references and ownership checks."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

import yaml

from factory.verify.criteria import HEADER_RE, mask_fences, parse_spec
from factory.workgraph.models import WorkGraph

SECTION_HEADING = "## Refinement Record"
RECORD_LIMIT_BYTES = 64 * 1024
STORY_LIMIT = 256


@dataclass(frozen=True)
class RefinementRecordReport:
    """The checker's bounded, typed answer."""

    refusals: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    checked: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()


def _refusal(message: str) -> str:
    return f"refinement_record: {message}"


class _StrictSafeLoader(yaml.SafeLoader):
    """SafeLoader that refuses anchors, aliases and tags."""

    def construct_mapping(self, node, deep=False):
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
    """Return the exactly-one YAML fence under the exactly-one heading."""
    lines = plan_text.splitlines()
    in_code = mask_fences(lines)
    headings = [i for i, line in enumerate(lines) if not in_code[i] and line.strip() == SECTION_HEADING]
    if len(headings) > 1:
        raise ValueError("plan contains more than one '## Refinement Record' section")
    if not headings:
        raise LookupError("plan has no refinement record")
    start = headings[0]
    end = len(lines)
    for index in range(start + 1, len(lines)):
        if in_code[index]:
            continue
        match = HEADER_RE.match(lines[index])
        if match and len(match.group(1)) <= 2:
            end = index
            break

    fences: list[list[str]] = []
    fence_char = ""
    fence_width = 0
    block: list[str] = []
    for line in lines[start:end]:
        stripped = line.lstrip()
        if not fence_char:
            if not stripped.startswith("```"):
                continue
            fence_char = "```"
            fence_width = len(stripped) - len(stripped.lstrip("`"))
            language = stripped[fence_width:].strip()
            block = [language]
            continue
        closes = stripped.startswith("`" * fence_width) and stripped.strip() == "`" * fence_width
        if closes:
            fences.append(block)
            fence_char = ""
            block = []
        else:
            block.append(line)
    if fence_char:
        raise ValueError("refinement record fence is not closed")
    if len(fences) != 1:
        raise ValueError(
            f"plan contains {len(fences)} fenced refinement record blocks; exactly one is required"
        )
    if fences[0][0].lower() not in {"yaml", "yml"}:
        raise ValueError("refinement record fence must be labelled yaml")
    yaml_text = "\n".join(fences[0][1:]).strip()
    if not yaml_text:
        raise ValueError("empty refinement record")
    return yaml_text


def _parse_record(plan_text: str) -> dict[str, Any]:
    yaml_text = _extract_record(plan_text)
    encoded = yaml_text.encode("utf-8")
    if len(encoded) > RECORD_LIMIT_BYTES:
        raise ValueError(
            f"refinement record is {len(encoded)} bytes, over the {RECORD_LIMIT_BYTES} byte limit"
        )
    _scan_yaml_events(yaml_text)
    try:
        record = yaml.load(yaml_text, Loader=_StrictSafeLoader)
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error
    if not isinstance(record, dict):
        raise ValueError("refinement record must be a mapping")
    _reject_non_string_keys(record)
    if len(record.get("stories", {})) > STORY_LIMIT:
        raise ValueError(f"refinement record has more than {STORY_LIMIT} stories")
    return record


def _expected_stories(graph: WorkGraph | None) -> tuple[str, ...] | None:
    if graph is None:
        return None
    return tuple(node.story_key for node in graph.nodes)


def _safe_target_path(
    target: Path, value: Any, where: str, refusals: list[str]
) -> Path | None:
    if not isinstance(value, str) or not value or PurePosixPath(value).is_absolute() or "\\" in value:
        refusals.append(_refusal(f"{where}: path must be a nonempty target-relative string"))
        return None
    pure = PurePosixPath(value)
    if not pure.parts or any(part in {"", ".", ".."} for part in pure.parts):
        refusals.append(_refusal(f"{where}: path must be target-relative and concrete"))
        return None
    return target / value


def _resolve_within(
    target: Path, candidate: Path, where: str, refusals: list[str]
) -> Path | None:
    try:
        resolved = candidate.resolve(strict=False)
    except OSError as error:
        refusals.append(_refusal(f"{where}: unsafe path: {error}"))
        return None
    target_root = target.resolve()
    try:
        resolved.relative_to(target_root)
    except ValueError:
        refusals.append(_refusal(f"{where}: path resolves outside the target repository"))
        return None
    return resolved


def _require_string_list(value: Any, where: str, refusals: list[str]) -> None:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item.strip() for item in value):
        refusals.append(_refusal(f"{where}: must be a list of nonempty strings"))


def _validate_test_entry(entry: Any, where: str, refusals: list[str]) -> None:
    if not isinstance(entry, dict):
        refusals.append(_refusal(f"{where}: must be a mapping"))
        return
    required = {"path", "status", "disposition", "assertion", "decision"}
    if set(entry) != required:
        refusals.append(_refusal(f"{where}: keys must be exactly {', '.join(sorted(required))}"))
        return
    for field in ("path", "assertion", "decision"):
        if not isinstance(entry[field], str) or not entry[field].strip():
            refusals.append(_refusal(f"{where}.{field}: must be a nonempty string"))
    if entry["status"] not in {"existing", "new"}:
        refusals.append(_refusal(f"{where}.status: must be 'existing' or 'new'"))
    if entry["disposition"] not in {"preserve", "replace", "add"}:
        refusals.append(_refusal(f"{where}.disposition: must be 'preserve', 'replace', or 'add'"))
    if entry["status"] == "new" and entry["disposition"] != "add":
        refusals.append(_refusal(f"{where}.disposition: a new test must pair with 'add'"))
    if entry["status"] == "existing" and entry["disposition"] not in {"preserve", "replace"}:
        refusals.append(_refusal(f"{where}.disposition: an existing test must pair with 'preserve' or 'replace'"))
    if entry["disposition"] == "replace" and not (isinstance(entry["assertion"], str) and entry["assertion"].strip()):
        refusals.append(_refusal(f"{where}.assertion: a replacement requires a replacement assertion"))


def _validate_story(
    story: Any, where: str, target: Path, refusals: list[str]
) -> tuple[list[str], list[str]]:
    required = {
        "tests", "preserved_behavior", "checks", "writes", "shared_writes", "open_questions"
    }
    optional = {"no_test_change_reason", "no_write_reason"}
    if not isinstance(story, dict):
        refusals.append(_refusal(f"{where}: must be a mapping"))
        return [], []
    unknown = set(story) - required - optional
    if unknown:
        refusals.append(_refusal(f"{where}: unsupported keys {', '.join(sorted(unknown))}"))
        return [], []
    missing = required - set(story)
    if missing:
        refusals.append(_refusal(f"{where}: missing keys {', '.join(sorted(missing))}"))
        return [], []

    test_paths: list[str] = []
    tests = story["tests"]
    if not isinstance(tests, list):
        refusals.append(_refusal(f"{where}.tests: must be a list"))
        tests = []
    else:
        for index, entry in enumerate(tests):
            _validate_test_entry(entry, f"{where}.tests[{index}]", refusals)
            if isinstance(entry, dict) and isinstance(entry.get("path"), str):
                test_paths.append(entry["path"])
                _safe_target_path(
                    target, entry["path"], f"{where}.tests[{index}].path", refusals
                )
    no_tests = story.get("no_test_change_reason", "")
    if not isinstance(no_tests, str):
        refusals.append(_refusal(f"{where}.no_test_change_reason: must be a string"))
        no_tests = ""
    if not tests and not no_tests.strip():
        refusals.append(_refusal(f"{where}.tests: empty list requires a nonempty no_test_change_reason"))
    if tests and no_tests.strip():
        refusals.append(_refusal(f"{where}.no_test_change_reason: must be empty when tests are declared"))

    behavior = story["preserved_behavior"]
    if not isinstance(behavior, list) or not behavior or any(not isinstance(item, str) or not item.strip() for item in behavior):
        refusals.append(_refusal(f"{where}.preserved_behavior: must be a nonempty list of nonempty strings"))

    checks = story["checks"]
    if not isinstance(checks, dict):
        refusals.append(_refusal(f"{where}.checks: must be a mapping"))
        checks = {}
    if set(checks) != {"development", "handoff", "independent", "release"}:
        refusals.append(_refusal(f"{where}.checks: keys must be exactly development, handoff, independent, release"))
    else:
        development = checks["development"]
        if not isinstance(development, list) or not development or any(not isinstance(item, str) or not item.strip() for item in development):
            refusals.append(_refusal(f"{where}.checks.development: must be a nonempty list of nonempty strings"))
        if checks["handoff"] != "declared_gates":
            refusals.append(_refusal(f"{where}.checks.handoff: must be literal 'declared_gates'; a development subset is not the handoff boundary"))
        if checks["independent"] != "declared_pipeline":
            refusals.append(_refusal(f"{where}.checks.independent: must be literal 'declared_pipeline'"))
        release = checks["release"]
        if not isinstance(release, list) or not release or any(not isinstance(item, str) or not item.strip() for item in release):
            refusals.append(_refusal(f"{where}.checks.release: must be a nonempty list of nonempty strings"))

    write_paths: list[str] = []
    writes = story["writes"]
    if not isinstance(writes, list) or any(not isinstance(item, str) for item in writes):
        refusals.append(_refusal(f"{where}.writes: must be a list of target-relative strings"))
    else:
        write_paths = writes
        for index, path in enumerate(writes):
            candidate = _safe_target_path(target, path, f"{where}.writes[{index}]", refusals)
            if candidate is not None:
                _resolve_within(target, candidate, f"{where}.writes[{index}]", refusals)
    no_writes = story.get("no_write_reason", "")
    if not isinstance(no_writes, str):
        refusals.append(_refusal(f"{where}.no_write_reason: must be a string"))
        no_writes = ""
    if not writes and not no_writes.strip():
        refusals.append(_refusal(f"{where}.writes: empty list requires a nonempty no_write_reason"))
    if writes and no_writes.strip():
        refusals.append(_refusal(f"{where}.no_write_reason: must be empty when writes are declared"))

    shared = story["shared_writes"]
    if not isinstance(shared, list):
        refusals.append(_refusal(f"{where}.shared_writes: must be a list"))
        shared = []
    for index, entry in enumerate(shared):
        _validate_shared_write(entry, f"{where}.shared_writes[{index}]", target, refusals)

    questions = story["open_questions"]
    if not isinstance(questions, list) or any(not isinstance(item, str) or not item.strip() for item in questions):
        refusals.append(_refusal(f"{where}.open_questions: must be a list of nonempty strings"))
        questions = []
    if questions:
        redacted = "; ".join(_redact(item) for item in questions[:4])
        refusals.append(
            _refusal(
                f"{where}.open_questions: unresolved questions remain "
                f"(redacted: {redacted})"
            )
        )
    return test_paths, write_paths


def _validate_shared_write(
    entry: Any, where: str, target: Path, refusals: list[str]
) -> None:
    if not isinstance(entry, dict):
        refusals.append(_refusal(f"{where}: must be a mapping"))
        return
    required = {"path", "other_spec", "other_story", "disposition", "reason"}
    if set(entry) != required:
        refusals.append(_refusal(f"{where}: keys must be exactly {', '.join(sorted(required))}"))
        return
    for field in ("other_spec", "other_story", "reason"):
        if not isinstance(entry[field], str) or not entry[field].strip():
            refusals.append(_refusal(f"{where}.{field}: must be a nonempty string"))
    candidate = _safe_target_path(target, entry.get("path"), f"{where}.path", refusals)
    if candidate is not None:
        _resolve_within(target, candidate, f"{where}.path", refusals)
    if entry.get("disposition") not in {"merge_order", "integration_owner", "concurrent"}:
        refusals.append(_refusal(f"{where}.disposition: must be 'merge_order', 'integration_owner', or 'concurrent'"))
    if isinstance(entry.get("reason"), str) and not entry["reason"].strip():
        refusals.append(_refusal(f"{where}.reason: must be nonempty"))


def _redact(value: str) -> str:
    # Bound and neutralize secret-shaped content before the report carries it.
    pattern = re.compile(r"(?i)\b(api[-_ ]?key|token|secret|password)\b\s*[:=]\s*[^,;\s]+")
    redacted = pattern.sub(r"\g<1>: [redacted]", value)
    return redacted[:180]


def _resolve_revision(target: Path, revision: Any, where: str, refusals: list[str]) -> None:
    if not isinstance(revision, str) or not revision.strip():
        refusals.append(_refusal(f"{where}: reviewed_revision must be a nonempty string"))
        return
    command = [
        "git", "-C", str(target), "rev-parse", "--verify", "--end-of-options",
        f"{revision}^{{commit}}",
    ]
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_SYSTEM": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0",
    }
    try:
        completed = subprocess.run(command, env=env, check=False, capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError) as error:
        refusals.append(_refusal(f"{where}: reviewed_revision could not be resolved locally: {error}"))
        return
    if completed.returncode != 0:
        refusals.append(_refusal(f"{where}: reviewed_revision {revision!r} does not resolve locally in the target repository"))


def _dependencies(spec_text: str) -> set[str] | None:
    lines = spec_text.splitlines()
    if not lines or lines[0] != "---":
        return set()
    for index in range(1, len(lines)):
        if lines[index] != "---":
            continue
        try:
            frontmatter = yaml.safe_load("\n".join(lines[1:index]))
        except yaml.YAMLError:
            return None
        if not isinstance(frontmatter, dict):
            return None
        dependencies = frontmatter.get("depends_on_landed", [])
        if not isinstance(dependencies, list) or any(not isinstance(item, str) for item in dependencies):
            return None
        return set(dependencies)
    return None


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
    plan_path = spec_dir / "plan.md"
    try:
        plan_text = plan_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return RefinementRecordReport(
            skipped=(
                f"legacy absence cannot be determined: plan.md is unreadable ({error})",
            ),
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

    expected = _expected_stories(graph)
    stories = record.get("stories")
    if set(record) != {"version", "reviewed_revision", "stories"}:
        unknown = set(record) - {"version", "reviewed_revision", "stories"}
        missing = {"version", "reviewed_revision", "stories"} - set(record)
        where = "record"
        if missing:
            where += f": missing keys {', '.join(sorted(missing))}"
        if unknown:
            where += f": unsupported keys {', '.join(sorted(unknown))}"
        refusals.append(_refusal(where))
    if record.get("version") != 1 or isinstance(record.get("version"), bool):
        refusals.append(_refusal("record.version: unsupported version; version must be integer 1"))
    if not isinstance(stories, dict):
        refusals.append(_refusal("record.stories: must be a mapping"))
        stories = {}
    if expected is not None:
        checked.append("coverage")
        extra = sorted(set(stories) - set(expected))
        missing = sorted(set(expected) - set(stories))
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
    if isinstance(stories, dict):
        for key, story in stories.items():
            tests, writes = _validate_story(story, f"{key}", target, refusals)
            declared_tests[key] = tests
            declared_writes[key] = writes
    target_available = target.is_dir()
    if target_available:
        checked.append("references")
        _resolve_revision(target, record.get("reviewed_revision"), "record.reviewed_revision", refusals)
        if isinstance(stories, dict):
            for key, tests in declared_tests.items():
                for index, path in enumerate(tests):
                    story = stories[key]
                    entry = story["tests"][index] if isinstance(story, dict) and isinstance(story.get("tests"), list) and index < len(story["tests"]) else None
                    if isinstance(entry, dict) and entry.get("status") == "existing":
                        where = f"{key}.tests[{index}].path"
                        candidate = _safe_target_path(target, path, where, refusals)
                        if candidate is None:
                            continue
                        resolved = _resolve_within(target, candidate, where, refusals)
                        if resolved is None:
                            continue
                        if not resolved.is_file():
                            refusals.append(
                                _refusal(
                                    f"{where}: existing reference must resolve to a regular file"
                                )
                            )
        else:
            skipped.append("references: record stories are malformed; references not checked")
    else:
        skipped.append("references: target unavailable; reference checks not run")

    if graph is None:
        skipped.append("contention: derived graph unavailable; shared-write ordering not checked")
    else:
        checked.append("contention")
        for story_key, paths in declared_writes.items():
            for index, entry in enumerate(stories.get(story_key, {}).get("shared_writes", [])):
                if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
                    continue
                where = f"{story_key}.shared_writes[{index}]"
                if entry["path"] not in paths:
                    refusals.append(
                        _refusal(
                            f"{where}: path is not declared in {story_key}.writes; a shared write cannot be unowned"
                        )
                    )
                _check_disposition(
                    spec_dir, graph, specs_root, story_key, entry, where, refusals, skipped
                )
    return RefinementRecordReport(
        refusals=tuple(refusals),
        skipped=tuple(
            [
                *skipped,
                "semantic correctness not reviewed; record completeness is not semantic approval",
            ]
        ),
        checked=tuple(checked),
        open_questions=tuple(),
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
) -> None:
    disposition = entry.get("disposition")
    other_spec = entry.get("other_spec")
    other_story = entry.get("other_story")
    if not isinstance(other_spec, str) or not isinstance(other_story, str):
        return
    if "/" in other_spec or other_spec in {"", ".", ".."}:
        refusals.append(_refusal(f"{where}.other_spec: path must be target-relative and concrete"))
        return
    if other_spec == graph.epic_id:
        if other_story not in graph.nodes and other_story.lower() not in {node.id for node in graph.nodes}:
            refusals.append(_refusal(f"{where}.other_story: {other_story} is not declared in this spec"))
            return
        other_id = other_story.lower()
        if disposition == "merge_order":
            has_edge = any(
                edge.node_id == other_id and edge.depends_on_merged == story_key.lower()
                for edge in graph.inferred_edges
            ) or story_key.lower() in next(
                (node.depends_on_merged for node in graph.nodes if node.id == other_id), []
            )
            if not has_edge:
                refusals.append(_refusal(f"{where}: disposition merge_order has no corresponding merge edge in the derived graph"))
        elif disposition == "concurrent":
            spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
            declared = _concurrent_declarations(spec_text)
            one = other_story in declared.get(story_key, ())
            both = story_key in declared.get(other_story, ())
            if not (one and both):
                refusals.append(_refusal(f"{where}: disposition concurrent requires matching concurrent_with declarations and a record reason"))
        elif disposition == "integration_owner":
            spec_text = (spec_dir / "spec.md").read_text(encoding="utf-8")
            tasks_text = (spec_dir / "tasks.md").read_text(encoding="utf-8")
            writers = _writers_for_path(graph, tasks_text, entry["path"])
            if len(writers) != 1:
                refusals.append(_refusal(f"{where}: integration_owner requires exactly one story to declare the shared-file write"))
        return

    other_dir = specs_root / other_spec
    if not other_dir.is_dir():
        skipped.append(f"cross-spec shared writer {other_spec} unavailable; corpus input not checked")
        return
    other_path = other_dir / "spec.md"
    try:
        other_text = other_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        other_text = ""
    declared = _spec_stories(other_text)
    if other_story not in declared:
        refusals.append(_refusal(f"{where}.other_story: {other_story} is not declared in {other_spec}"))
        return
    if disposition == "concurrent":
        refusals.append(
                _refusal(
                    f"{where}: cross-spec concurrency is advisory only and must be resolved by final release ownership"
                )
            )
        return
    dependencies = _dependencies((spec_dir / "spec.md").read_text(encoding="utf-8"))
    if dependencies is None:
        skipped.append(
            f"cross-spec landing prerequisite {other_spec} unavailable; frontmatter not checked"
        )
    elif other_spec not in dependencies:
        refusals.append(
            _refusal(
                f"{where}: {graph.epic_id} does not declare {other_spec} in depends_on_landed"
            )
        )


def _concurrent_declarations(spec_text: str) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    try:
        from factory.workgraph.derive import _declarations

        declarations = _declarations(spec_text)
        for story, declaration in declarations.items():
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
        requirements = parse_spec(spec_text)
        return {item.key for item in requirements if item.key.startswith("US")}
    except (ValueError, TypeError):
        return set()
