"""The six non-evidence validate layers and the vocabulary only they read.

US5 of 133 moves the rest of the cheap-room family out of
`factory/cli/nouns/spec.py`: the frontmatter and ledger layers, the work-graph
and persona layers, scenario coverage, the sentinel scanner, the tasks-text
reader, and the three module-level names those bodies alone read
(`_SCENARIO_ID_RE`, `_STRUCTURAL_TIMEOUT_S` and the `_vacuous_registry` that
reads it). The CLI module imports every one of them back under its own private
name, so `_validate_command` calls them exactly as it did and `_derive_command`
keeps its sentinel gate (plan T023).

Nothing here imports from `factory.cli.nouns.spec` (plan trap 17): the CLI
module imports from `factory.spec` at module scope, so an import back re-enters
a half-initialised module before its names exist. A moved body that needs a
CLI-module name means that name moves too — which is why
`_STRUCTURAL_TIMEOUT_S` and `_vacuous_registry` ride this story rather than
staying behind.

The checkers keep their shapes unchanged (plan trap 7): every one accumulates
into caller-owned `findings`/`information`/`skipped`/`checked` lists rather
than returning a report, `_check_fixes` keeps its four early returns with only
the success path appending to `checked` (plan trap 4), and every refusal
string is carried verbatim (plan trap 9) — including its call to
`resolve_factory_root()`, which draft 129 will change the return of and says
it will not edit its callers (plan trap 16).
"""

from __future__ import annotations

import re
import sqlite3
import subprocess
from pathlib import Path

import factory.doctor.cli as _doctor_cli
from factory.config import (
    ConfigError,
    Persona,
    WriteScope,
    load_personas,
    with_target_personas,
)
from factory.doctor.store import connect_readonly, get_finding
from factory.doctor.triage import _declaration
from factory.roadmap.models import (
    _KNOWN_KEYS,
    RoadmapError,
    SpecState,
    _split_frontmatter,
    read_roadmap,
)
from factory.verify.criteria import hidden_scenarios, mask_fences, parse_spec
from factory.verify.models import RequirementKind
from factory.workgraph.cli import SPEC_NAME
from factory.workgraph.landed import (
    COMPONENT_NAMES,
    SpecNotOnLandingBranch,
    _declaration_text,
    changed_components,
    fingerprint,
    fingerprint_for,
    landed_facts,
)
from factory.workgraph.models import (
    WorkGraph,
    WorkGraphError,
    WorkNode,
    validate_workgraph,
)
from factory.workgraph.prompt import TASKS_DOCUMENT
from factory.workgraph.worktree import (
    WorktreeError,
    landing_branch,
    resolve_factory_root,
)

from factory.spec import SpecFinding as _ValidateFinding
from factory.spec.anchors import _DISPATCHABLE_STATES, _spec_state

#: The id grammar the criteria parser mints for acceptance scenarios.
_SCENARIO_ID_RE = re.compile(r"US\d+-S\d+")

#: A line of a spec's frontmatter: a key the roadmap reads.
_FRONTMATTER_KEY_RE = re.compile(rf"^(?:{'|'.join(_KNOWN_KEYS)})\s*:", re.MULTILINE)

#: A body status line that opens with a bare state word. `Drafted the night …` is
#: a sentence about the spec, not a claim about its state, and does not match.
_STATUS_LINE_RE = re.compile(
    rf"^\*\*Status\*\*:\s*\**({'|'.join(SpecState)})\b", re.IGNORECASE
)

#: A registry that answers for every persona the graph names, so
# `validate_workgraph` checks only structural rules, not persona resolution.
# Persona resolution is checked separately against the real registry.
_STRUCTURAL_TIMEOUT_S = 1


def _vacuous_registry(graph: WorkGraph) -> dict[str, Persona]:
    """A registry that answers every persona the graph names for structural checks.

    `skills` is reserved and unused (062-US3 FR-009); the empty tuple is here only
    to satisfy the `Persona` dataclass.
    """
    return {
        node.persona: Persona(
            name=node.persona,
            agent="",
            model=None,
            fallback=None,
            # skills is reserved and unused; the empty tuple keeps the dataclass happy.
            skills=(),
            write_scope=WriteScope.WORKTREE,
            needs_worktree=True,
            timeout_s=_STRUCTURAL_TIMEOUT_S,
        )
        for node in graph.nodes
    }




def _scan_sentinels_in_trio(spec_dir: Path) -> list[tuple[str, int, str]]:
    """Return every ERGANE-TODO sentinel in the authored documents.

    Each tuple is `(document_name, 1-indexed_line, line_text)`.  Only the
    authored documents are scanned; a sentinel inside `workgraph.json` or any
    other file is not a blank the author is meant to fill.
    """
    from factory.doctor.scaffold import ERGANE_TODO, scan_sentinels

    results: list[tuple[str, int, str]] = []
    for name in ("spec.md", "plan.md", TASKS_DOCUMENT):
        path = spec_dir / name
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for line_no, line_text in scan_sentinels(text):
            results.append((name, line_no, line_text))
    return results


def _tasks_text(spec_dir: Path) -> str | None:
    """The epic's `tasks.md`, or None when there is none to read (069-US2).

    None means **not read**, and every layer that takes it reports a skip rather
    than a pass: a document nobody opened has no findings, and calling that a
    clean bill of health is how a check comes to be trusted for something it
    never did (044 plan trap 5).
    """
    try:
        return (spec_dir / TASKS_DOCUMENT).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _check_frontmatter(spec_dir: Path, epic_id: str, findings: list[_ValidateFinding]) -> None:
    specs_root = spec_dir.parent
    try:
        read_roadmap(specs_root)
    except RoadmapError as error:
        for finding in error.findings:
            if finding.spec_dir == epic_id:
                findings.append(_ValidateFinding("frontmatter", str(finding)))
    except OSError as error:
        findings.append(_ValidateFinding("frontmatter", f"cannot read specs root {specs_root}: {error}"))

    try:
        spec_text = (spec_dir / SPEC_NAME).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        # `read_roadmap` already named what it could not read.
        return
    _check_status_line(spec_text, findings)
    _check_fence(spec_text, findings)


def _check_status_line(spec_text: str, findings: list[_ValidateFinding]) -> None:
    """Advise when the body's `**Status**:` line contradicts the declared state.

    The roadmap reads only the frontmatter, so the line decides nothing and is
    never a refusal. It is still the first state a person reading the page meets,
    and one that disagrees sends them the wrong way.
    """
    block, body = _split_frontmatter(spec_text)
    state, _fixes = _declaration(block)
    if state not in set(SpecState):
        # Nothing declared, or a value the grammar already refuses.
        return
    lines = body.splitlines()
    for line, fenced in zip(lines, mask_fences(lines)):
        claimed = None if fenced else _STATUS_LINE_RE.match(line)
        if claimed is None:
            continue
        if claimed.group(1).lower() != state:
            findings.append(
                _ValidateFinding(
                    "frontmatter",
                    f"the body says `{claimed.group(0)}` but the frontmatter says "
                    f"`state: {state}`; the roadmap reads only the frontmatter, so "
                    "delete the body line or make it agree",
                    severity="advisory",
                )
            )
        return


def _check_fence(spec_text: str, findings: list[_ValidateFinding]) -> None:
    """Refuse a frontmatter fence the roadmap does not read as one.

    The roadmap reads an unclosed fence as no frontmatter at all, on purpose
    (FR-002): `draft` is the safe answer for a dispatcher. It is not an answer an
    author can see, and a `state: ready` nobody reads never dispatches.
    """
    if _split_frontmatter(spec_text)[0] is not None:
        return
    opened = spec_text.lstrip("\ufeff \t\r\n")
    if opened.partition("\n")[0].strip() != "---":
        return
    before = spec_text[: len(spec_text) - len(opened)]
    line = before.count("\n") + 1
    if not before.strip(" \t"):
        problem, remedy = "opens a frontmatter fence that never closes", "add the closing `---`"
    elif _FRONTMATTER_KEY_RE.search(
        _split_frontmatter(opened)[0] or re.split(r"\n\s*\n", opened, maxsplit=1)[0]
    ):
        problem = "opens a frontmatter fence that is not at the very start of line 1"
        remedy = "delete the blank lines or the byte-order mark before it"
    else:
        # A rule under a blank line. Nothing between it and the next is a key.
        return
    findings.append(
        _ValidateFinding(
            "frontmatter",
            f"{SPEC_NAME}:{line} {problem}, so the roadmap reads this spec as `draft` "
            "and ignores every key in it, `state`, `depends_on_landed` and `fixes` "
            f"among them; {remedy}",
        )
    )


def _check_fixes(
    spec_dir: Path,
    findings: list[_ValidateFinding],
    information: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> None:
    """Verify every `fixes:` key names a row in the findings ledger.

    A spec that omits the key takes no new code path.  An absent ledger is
    reported as `not checked` rather than a refusal, because a freshly
    initialised target repo has no store by construction.  The store is opened
    read-only and only when it already exists, so validate cannot create it.
    """
    spec_path = spec_dir / SPEC_NAME
    try:
        spec_text = spec_path.read_text(encoding="utf-8")
    except OSError:
        # The frontmatter layer already reports a missing spec.md; do not double-report.
        return

    block_text, _body = _split_frontmatter(spec_text)
    _state, fixes = _declaration(block_text)
    if not fixes:
        return

    root, _choice, _source = resolve_factory_root()
    store_path = _doctor_cli._resolve_store_path(root)

    if not store_path.exists():
        skipped.append(
            {
                "layer": "fixes",
                "reason": f"no findings store at {store_path}",
            }
        )
        return

    conn: sqlite3.Connection | None = None
    try:
        conn = connect_readonly(store_path)
    except sqlite3.Error as exc:
        skipped.append(
            {
                "layer": "fixes",
                "reason": f"cannot read findings store at {store_path}: {exc}",
            }
        )
        return

    try:
        missing = [key for key in fixes if get_finding(conn, key) is None]
        if missing:
            findings.append(
                _ValidateFinding(
                    "fixes",
                    f"spec declares unknown finding key(s): {', '.join(missing)} "
                    f"(store: {store_path})",
                )
            )
        else:
            information.append(
                _ValidateFinding(
                    "fixes",
                    f"verified {len(fixes)} finding key(s) against {store_path}",
                )
            )
    finally:
        conn.close()

    checked.append("fixes")


def _check_workgraph(graph: WorkGraph, findings: list[_ValidateFinding]) -> None:
    try:
        validate_workgraph(graph, _vacuous_registry(graph))
    except WorkGraphError as error:
        findings.append(_ValidateFinding("workgraph", str(error)))


def _check_personas(graph: WorkGraph, findings: list[_ValidateFinding]) -> None:
    try:
        personas = with_target_personas(load_personas(), graph.target_repo)
    except ConfigError as error:
        findings.append(_ValidateFinding("persona_registry", str(error)))
        return

    for node in graph.nodes:
        if node.persona not in personas:
            known = ", ".join(sorted(personas)) or "<empty registry>"
            findings.append(
                _ValidateFinding(
                    "persona_registry",
                    f"node '{node.id}': persona '{node.persona}' is not in the "
                    f"persona registry (known: {known})",
                )
            )


def _candidate_graph(spec_text: str, epic_id: str) -> WorkGraph:
    """A minimal graph from parsed stories so persona checks survive derivation failures.

    Every derived node uses the minimal interpreter's persona (the deriver never
    reads personas), so when the real graph is unavailable we build the same
    shape from the story keys the criteria parser found. A parse failure yields
    an empty graph, which simply means no persona finding is possible this layer.
    """
    try:
        requirements = parse_spec(spec_text)
    except Exception:
        return WorkGraph(
            epic_id=epic_id,
            feature=epic_id,
            specs_root="",
            target_repo="",
            nodes=[],
        )

    nodes: list[WorkNode] = []
    seen: set[str] = set()
    for requirement in requirements:
        if requirement.kind is not RequirementKind.STORY:
            continue
        node_id = requirement.key.lower()
        if node_id in seen:
            continue
        seen.add(node_id)
        nodes.append(
            WorkNode(
                id=node_id,
                story_key=requirement.key,
                persona="implementer",
                spec_ref=f"{epic_id}:{requirement.key}",
                requirement_keys=[requirement.key],
                depends_on=[],
                depends_on_merged=[],
                timeout_override_s=None,
            )
        )
    return WorkGraph(
        epic_id=epic_id,
        feature=epic_id,
        specs_root="",
        target_repo="",
        nodes=nodes,
    )


def _check_scenario_coverage(
    spec_dir: Path, spec_text: str, findings: list[_ValidateFinding]
) -> None:
    try:
        requirements = parse_spec(spec_text)
    except Exception as error:
        # A spec that does not parse is already reported by the work-graph layer;
        # do not double-report here.
        return

    # Before anything is counted: a scenario the parser never reached has no id
    # to be missing from tasks.md, and the judge is never shown it.
    for hidden in hidden_scenarios(spec_text):
        findings.append(
            _ValidateFinding(
                "scenario_coverage",
                f"{hidden.story}: {SPEC_NAME}:{hidden.line} {hidden.problem}",
            )
        )

    declared: set[str] = set()
    for requirement in requirements:
        for scenario in getattr(requirement, "scenarios", ()):
            scenario_id = getattr(scenario, "scenario_id", None)
            if scenario_id is not None:
                declared.add(scenario_id)

    tasks_path = spec_dir / "tasks.md"
    if not tasks_path.is_file():
        findings.append(
            _ValidateFinding(
                "scenario_coverage",
                f"{tasks_path} is missing; cannot check scenario coverage",
            )
        )
        return

    tasks_text = tasks_path.read_text(encoding="utf-8")
    referenced = set(_SCENARIO_ID_RE.findall(tasks_text))
    uncovered = sorted(declared - referenced)
    if uncovered:
        findings.append(
            _ValidateFinding(
                "scenario_coverage",
                f"acceptance scenarios with no task reference: {', '.join(uncovered)}",
                severity="advisory",
            )
        )


def _check_landed_drift(
    spec_dir: Path,
    spec_text: str,
    target_repo: str,
    findings: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> None:
    """Name each landed story this text would reopen, while it is still an edit.

    A story whose fingerprint differs from the one at its landing commit is
    dispatched again, on a base that already contains its work. No diff can then
    show its requirements being met, so the attempts run out while the real work
    sits landed. An advisory and not a refusal: reopening is sometimes meant.

    Reads the clone as it stands, without fetching. A story whose landing commit
    holds no spec has nothing to be compared with. With no landed story there was
    nothing to check, and `checked` does not claim it.

    Only for a spec that can still be dispatched. A `landed` one is not until its
    state is changed, the roadmap shows it as `amended` meanwhile, and finding an
    attested landing walks the whole history: seconds a spec, to say it twice.

    `spec_text` must compile, or every landed story of a text with one stray
    bracket would be named as taken out of it. The landed text may be anything,
    and whatever is wrong with it is a reason not to have checked: the refusals
    the other layers found are waiting to be printed.
    """
    # A spec that declares no state is a draft, as the roadmap reads it.
    if (_spec_state(spec_text) or "draft") not in _DISPATCHABLE_STATES:
        return

    def skip(reason: str) -> None:
        skipped.append({"layer": "landed_drift", "reason": reason})

    # The name, not the path: a checkout's spec is validated against the clone
    # the worker builds in, and both keep it at `specs/<epic>/spec.md`.
    folder, epic_id = spec_dir.resolve().parts[-2:]
    if folder != "specs":
        skip(f"landings are read for the specs in specs/, and this one is in {folder}/")
        return
    try:
        facts = landed_facts(
            target_repo,
            epic_id,
            default_branch=landing_branch(target_repo),
            fetch=False,
        )
        pinned = {
            story_key: fingerprint(target_repo, fact.commit, epic_id, story_key)
            for story_key, fact in sorted(facts.items())
        }
        current = {story_key: fingerprint_for(spec_text, story_key) for story_key in pinned}
    except SpecNotOnLandingBranch:
        return
    except (WorktreeError, OSError, subprocess.SubprocessError, ValueError) as error:
        # `ValueError` is a landed text that does not parse, a history that does
        # not decode, or a date no calendar has. The first line only: git's own
        # follows it, and a report's reason is one line.
        reason = str(error).partition("\n")[0]
        skip(f"what has landed could not be read: {reason}")
        return
    if not facts:
        return

    for story_key, baseline in pinned.items():
        if baseline.digest is None or baseline.digest == current[story_key].digest:
            continue
        landed = f"{story_key} landed at {facts[story_key].commit[:12]}"
        if _declaration_text(spec_text, story_key) is None:
            message = (
                f"{landed} and this spec no longer declares it, so the next "
                "dispatch is refused: landed story numbers are immutable. Restore "
                "the landed text"
            )
        else:
            changed = " and ".join(
                COMPONENT_NAMES[name]
                for name in changed_components(current[story_key], baseline)
            )
            message = (
                f"{landed} and its {changed} changed since, so the next dispatch "
                "reopens it on a base that already contains its work. Put new work "
                "under a new story number, or restore the landed text"
            )
        findings.append(_ValidateFinding("landed_drift", message, severity="advisory"))
    checked.append("landed_drift")
