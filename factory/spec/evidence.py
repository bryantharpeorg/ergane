"""The judge-evidence vocabulary and refusal grammar (102-US1).

US6 of 133 moves the vocabulary half of the evidence family out of
`factory/cli/nouns/spec.py`: the closed marker vocabulary, the diff-evidence
grammar, the clause readers, the manifest-declaration reader and the function
that composes a refusal. US8 moves the report half in to join them —
`_JudgeEvidenceReport`, `_StoryCriteria`, `_BorderlineClause`,
`_borderline_warning`, `_story_criteria` and `_check_evidence` — so the whole
sixteen-name evidence family now lives in this module and no name of it remains
defined in the CLI module (FR-017). The two halves are one module because the
report half reads the vocabulary half and the vocabulary half calls nothing
back: the one seam the family had was the story boundary, not the module
boundary.

Nothing here imports from `factory.cli.nouns.spec` (plan trap 17): the CLI
module imports from `factory.spec` at module scope, so an import back re-enters
a half-initialised module before its names exist. A moved body that needs a
CLI-module name means that name moves too — which is why `_RUNTIME_MARKERS`
travels with `_runtime_markers`, the reader that is its only consumer, rather
than staying behind as a constant of the layer in the CLI module.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

import yaml

from factory.verify.criteria import parse_spec
from factory.verify.diffbounds import JUDGE_EVIDENCE_LIMIT
from factory.verify.factory_yaml import (
    FactoryConfigError,
    load_factory_config,
    resolve_manifest_path,
)
from factory.verify.models import Requirement, RequirementKind, Scenario

from factory.spec import SpecFinding as _ValidateFinding

# --- criterion evidence (102-US1) ---------------------------------------------
#
# The whole rule, because a refusal has to be able to state it (FR-005): the
# judge is shown the story's diff and the results of the gates the target
# repository declares, and nothing else. A Then-clause is refused when it
# asserts an outcome only a running system shows *and* names neither a declared
# gate nor anything the diff itself carries.
#
# What this deliberately is not is a classifier for "runtime outcome" in English
# (plan trap 3). `_RUNTIME_MARKERS` is a closed list of the ways an author has
# actually written one, and every entry names something a diff cannot contain.
# Everything else about the rule is anchored on declarations: which gates this
# repository declares, and whether the scenario points at its own evidence.
#
# It errs towards admitting. A false refusal teaches an author to phrase around
# the checker rather than to improve the spec (trap 2), and a clause naming a
# gate outcome is exactly what spec 116 makes scoreable (trap 1) — refusing
# those would leave the pair a net loss. Run across every spec in this
# repository, the vocabulary marks thirteen clauses and refuses none of them.

#: Phrase (as the refusal quotes it) → the pattern that finds it.
_RUNTIME_MARKERS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (phrase, re.compile(pattern, re.IGNORECASE))
    for phrase, pattern in (
        ("in the browser", r"in the browser"),
        ("on screen", r"on(?: the)? screen"),
        ("on the page", r"on the (?:page|site)"),
        ("in the UI", r"in the (?:UI|user interface)"),
        ("the user sees", r"(?:the|a) (?:user|visitor|reader) (?:sees|can see|will see)"),
        ("looks correct", r"looks? (?:correct|right|fine|good)"),
        (
            "renders correctly",
            r"(?:renders?|displays?|appears?|behaves?|works?) "
            r"(?:correctly|properly|as expected)",
        ),
        ("visually", r"visually"),
        ("in production", r"in production"),
        (
            "when deployed",
            r"(?:once|when|after) (?:it is |they are )?deployed|after deployment",
        ),
        ("at runtime", r"at runtime|in the running system|on the live \w+"),
        ("in CI", r"in CI\b"),
        (
            "manually verified",
            r"manual(?:ly)? (?:verif|check|confirm|observ|inspect|test)\w*"
            r"|manual (?:verification|inspection|check)",
        ),
        ("by hand", r"by (?:hand|eye|inspection)"),
        (
            "a measured duration",
            r"within \d+\s*(?:ms|milliseconds?|seconds?|minutes?)\b"
            r"|in under \d+|faster than|no slower than|takes less than",
        ),
    )
)

#: A figure written as an aim or an estimate rather than as a bound. A judge
#: reads "toward the ~2m40s target" as a limit and fails work that moved the way
#: the clause asked (027 US2), so the author is told, and never refused. The
#: lookbehind keeps a git revision (`HEAD~1`) out of it.
_APPROXIMATE_FIGURE_RE = re.compile(
    r"(?:(?<![\w^~)/])~\s?|\b(?:about|around|roughly|approximately|towards?)\s+)\d[\w.]*",
    re.IGNORECASE,
)

#: What a scenario can point at that the diff itself carries. Scanned over the
#: whole scenario, not just the clause: evidence named in a neighbouring step is
#: still evidence, and this layer's job is to catch the criterion that has none.
#: `gate` is deliberately absent — a clause is admitted by the gates a manifest
#: *declares*, never by the word.
_DIFF_EVIDENCE_RE = re.compile(
    r"proven by|committed test|\btests?\b|\bthe diff\b|paste[ds]?|artefacts?"
    r"|artifacts?|fixture|assert(?:s|ed|ing|ion|ions)?\b|\bcommitted\b",
    re.IGNORECASE,
)

#: The phrasing the refusal offers as the diff-carried alternative.
_PROVABLE_EXAMPLE = '"… — proven by a committed test"'


def _then_clauses(scenario: Scenario) -> list[str]:
    """Every `**Then**` step of one scenario, keyword stripped, lines rejoined.

    Only `**Then**` steps: a Then-clause is what the judge scores a diff against
    and what FR-001 speaks about, and widening this to the `**And**` steps that
    follow one would grow the refusal surface without an author having asked.
    """
    clauses: list[str] = []
    for step in scenario.steps:
        if not step.startswith("**Then**"):
            continue
        clause = " ".join(step[len("**Then**") :].split())
        if clause:
            clauses.append(clause)
    return clauses


def _runtime_markers(clause: str) -> list[str]:
    """The phrases in `clause` that name an outcome only a running system shows."""
    return [phrase for phrase, pattern in _RUNTIME_MARKERS if pattern.search(clause)]


def _approximate_figures(clause: str) -> list[str]:
    """The figures in `clause` given as approximate, as the author wrote them."""
    return [match.group(0).rstrip(".") for match in _APPROXIMATE_FIGURE_RE.finditer(clause)]


#: Build and test tools whose outcome a clause can quote. Closed for the same
#: reason `_RUNTIME_MARKERS` is: `git status` in backticks is prose about a
#: repository, and guessing at every backticked phrase would teach authors to
#: ignore the warning.
_BUILD_TOOLS = (
    "bun", "cargo", "dotnet", "eslint", "go", "gradle", "make", "mvn", "mypy",
    "npm", "npx", "pnpm", "pytest", "python", "python3", "ruff", "tox", "tsc",
    "uv", "yarn",
)

#: The ones that do a single job, whatever their arguments: a gate that runs
#: `pytest` runs the module a clause names to it.
_ONE_JOB = frozenset({"eslint", "mypy", "pytest", "tox", "tsc"})

#: What starts a command without being the job, once its flags are gone: the job
#: in `uv run python -m pytest` is `pytest`.
_RUNNER_RE = re.compile(
    r"^(?:(?:uv(?: tool)? run|npx|python|(?:npm|pnpm|yarn|bun) exec) )+"
)

#: `npm run test` and `npm test` are one script.
_SCRIPT_RUN_RE = re.compile(r"^(npm|pnpm|yarn|bun) run(?:-script)? ")

_CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")

#: `NAME=value` settings, then a tool, then at least one argument. A tool named
#: alone (`cargo`) is a noun, not something a clause says was run.
_COMMAND_RE = re.compile(
    r"""(?:[A-Za-z_]\w*=(?:"[^"]*"|'[^']*'|\S*)\s+)*"""
    rf"(?P<command>(?:{'|'.join(_BUILD_TOOLS)})\s+\S.*)"
)


#: How a clause says a command has to turn out. The same command is as often text
#: the diff will show (`the hook runs …`, `the message names …`), and that needs no
#: gate. Read over the clause with its code spans taken out, each quoted command
#: leaving `_COMMAND_MARK`: what a command prints is an outcome only when it is the
#: command that prints it. Closed, like `_RUNTIME_MARKERS`, and for its reason.
_COMMAND_MARK = "\0"
_OUTCOME_RE = re.compile(
    r"\b(?:pass(?:es|ed|ing)?|succeed(?:s|ed)?|fail(?:s|ed)?|exit(?:s|ed)?"
    r"|complet(?:es|ed)|finish(?:es|ed)|builds|compiles|works|cleanly|green|silent)\b"
    r"|\b(?:docs|must|shall|should|still|will) (?:build|compile|complete|finish|work)\b"
    r"|\b(?:is|are|be|stays?|remains?|runs?|comes? back) clean\b"
    r"|\b(?:no|without|zero|0)(?: an?| any)?(?: \w+)? "
    r"(?:warning|error|failure|finding|issue|problem|violation|complaint)s?\b"
    rf"|{_COMMAND_MARK} (?:(?:must|shall|should|still|now) )?"
    r"(?:prints?|reports?|finds?|lists?|shows?|outputs?|returns?)\b",
    re.IGNORECASE,
)


def _plain_words(command: str) -> list[str]:
    """The words of one command that say what it runs.

    Without its quotes and settings, its flags and the numbers they take (`-j 4`,
    `--python 3.12`), a toolchain (`+nightly`), or the directory and version a
    tool is spelled with.
    """
    words: list[str] = []
    for word in re.split(r"[\s\"'()]+", command):
        if not word or re.match(r"[-+\d]|\w+=", word):
            continue
        tool = re.sub(r"^python[\d.]+$", "python", word.rpartition("/")[2])
        words.append(tool if tool in _BUILD_TOOLS else word)
    return words


def _job(command: str) -> tuple[str, ...]:
    """The words a gate has to run, in order, to answer for `command`."""
    text = _RUNNER_RE.sub("", " ".join(_plain_words(command)))
    words = _SCRIPT_RUN_RE.sub(r"\1 ", text).split()
    for word in words:
        if word in _ONE_JOB:
            return (word,)
    # A build tool says little without its first argument. Anything else a runner
    # started is a program of its own.
    return tuple(words[:2] if words[0] in _BUILD_TOOLS else words[:1])


def _quoted_commands(text: str) -> dict[str, tuple[str, ...]]:
    """Each build or test command `text` quotes → the job a gate must run.

    A gate running `cargo doc --workspace` answers for `cargo doc -p x`, and one
    running `uv run pytest` for `python -m pytest tests/x.py`.
    """
    commands: dict[str, tuple[str, ...]] = {}
    for span in _CODE_SPAN_RE.finditer(" ".join(text.split())):
        quoted = span.group(2).strip()
        match = _COMMAND_RE.fullmatch(quoted)
        if match is not None:
            commands[quoted] = _job(match["command"])
    return commands


def _states_an_outcome(clause: str) -> bool:
    """True when `clause` says how a command it quotes has to turn out."""
    prose = _CODE_SPAN_RE.sub(
        lambda span: _COMMAND_MARK if _quoted_commands(span.group(0)) else "",
        " ".join(clause.split()),
    )
    return _OUTCOME_RE.search(prose) is not None


def _unrun_commands(clause: str, gate_commands: Sequence[str]) -> list[str]:
    """The commands `clause` quotes that no declared gate's own command names."""
    declared = [
        _plain_words(part)
        for command in gate_commands
        for part in re.split(r"&&|[|;\n]", command)
    ]

    def runs(words: list[str], job: tuple[str, ...]) -> bool:
        remaining = iter(words)
        return all(word in remaining for word in job)

    return [
        quoted
        for quoted, job in _quoted_commands(clause).items()
        if not any(runs(words, job) for words in declared)
    ]


def _carries_evidence_beyond_its_commands(scenario: Scenario) -> bool:
    """True when the scenario points at diff evidence in its own words.

    The quoted commands are taken out first: the `test` in `cargo test --doc`
    names the thing that has to be shown, not something that shows it.
    """
    text = _CODE_SPAN_RE.sub(
        lambda span: " " if _quoted_commands(span.group(0)) else span.group(0),
        " ".join(scenario.raw_text.split()),
    )
    return _DIFF_EVIDENCE_RE.search(text) is not None


def _names_a_declared_gate(clause: str, gates: frozenset[str]) -> bool:
    """True when the clause names a gate this repository actually declares."""
    return any(
        re.search(rf"\b{re.escape(gate)}\b", clause, re.IGNORECASE) for gate in gates
    )


def _manifest_declares_no_gates(path: Path) -> bool:
    """True when a readable manifest names no gate at all.

    The loader refuses such a manifest outright — schema v1 and v2 both require
    at least one gate — so this re-reads the document to tell "nothing to
    measure with" apart from "a manifest this layer could not read". They earn
    different refusals (FR-004) because they have different remedies.
    """
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return False
    if not isinstance(document, dict):
        return False
    gates = document.get("gates")
    return gates is None or (isinstance(gates, dict) and not gates)


@dataclass(frozen=True)
class _Declarations:
    """What the target repository's manifest says about verifying a node.

    One read of one manifest, answering both questions this module asks of it:
    which gates a clause may name (102-US1) and how large a diff may be before
    the story is refused unjudged (102-US2's report). Read from the declaration
    that owns them, never inferred (constitution IX).
    """

    #: The declared gate names, or None when the manifest could not be read.
    gates: frozenset[str] | None
    #: The manifest path, quoted in every refusal and in the report.
    manifest: str
    #: The size above which a story never reaches the judge, or None when the
    #: manifest could not be read — never the default in disguise.
    refusal_bytes: int | None
    #: Why the gates are unknown; empty exactly when `gates` is not None.
    reason: str
    #: What each declared gate runs. Empty when there is none, or none readable.
    commands: tuple[str, ...] = ()


def _declared_gates(target_repo: str) -> _Declarations:
    """What the target repository declares about verification.

    `gates` is None exactly when `reason` is set, and that pair means *skip*:
    the gates are read from the manifest that owns them (constitution IX), and a
    manifest this layer cannot read has proven no clause wrong. `validate` runs
    against a `--target-repo` that need not exist on this host at all, so this
    is the ordinary case, not the exotic one (plan trap 4).

    An empty set is not that case: it is a repository whose committed manifest
    declares nothing to measure with, which is a fact worth refusing on.
    """
    path, _name = resolve_manifest_path(target_repo)
    try:
        config = load_factory_config(path)
    except FactoryConfigError as error:
        if error.rule == "gates" and _manifest_declares_no_gates(path):
            return _Declarations(frozenset(), str(path), None, "")
        return _Declarations(
            None,
            str(path),
            None,
            f"cannot read the gates {target_repo} declares: {error}",
        )
    return _Declarations(
        frozenset(config.gates),
        str(path),
        config.diff_refusal_bytes,
        "",
        tuple(config.gates.values()),
    )


def _evidence_refusal(
    scenario_id: str,
    clause: str,
    markers: list[str],
    gates: frozenset[str],
    manifest: str,
) -> str:
    """The refusal for one clause: what it says, why nothing can show it, what to do."""
    phrases = ", ".join(f'"{phrase}"' for phrase in markers)
    if gates:
        declared = ", ".join(sorted(gates))
        reason = (
            "the judge is shown the diff and the results of the gates this "
            f"repository declares ({declared}), and the clause names neither — no "
            "declared gate, and nothing the diff itself carries"
        )
        suggestion = (
            f"name a declared gate ({declared}) whose result will reach the judge "
            f"with the diff, or restate the clause as something the diff carries — "
            f"e.g. {_PROVABLE_EXAMPLE}"
        )
    else:
        reason = (
            f"{manifest} declares no gates, so no gate result will reach the judge "
            "with the diff, and the clause names nothing the diff itself carries"
        )
        suggestion = (
            f"declare in {manifest} a gate that measures this and name that gate in "
            f"the clause, or restate the clause as something the diff carries — "
            f"e.g. {_PROVABLE_EXAMPLE}"
        )
    return (
        f'{scenario_id}: "{clause}" asserts an outcome only a running system shows '
        f"({phrases}); {reason}. To make it provable: {suggestion}"
    )

# --- what the judge will be shown (102-US2) -----------------------------------
#
# FR-006 asks validate to answer, for any spec, the question US1 answers only for
# the clauses it refuses: what evidence will this spec's judge actually have?
# Three things and no fourth — the node's diff, its own story's criteria, and the
# results of the gates the target repository declares — and an author who has
# read that sentence once needs the refusal less often.
#
# It is assembled from what the layer above already computed (FR-006, plan
# sizing): the same parse, the same manifest read, the same clause
# classification. A report that re-derived its answers could disagree with the
# check printed beside it, and the disagreement would be invisible until an epic
# was spent on whichever half was wrong.
#
# The warning form (FR-007) lives here for the same reason. A clause asserting a
# runtime outcome that rests on the committed evidence its own scenario promises
# is not unprovable — the diff will carry that test — but it is the shape the
# deadlock was made of, and an author is better served by seeing it named than by
# a false refusal that teaches them to phrase around the checker (trap 2).


@dataclass(frozen=True)
class _StoryCriteria:
    """One story's scenarios: exactly what its node's judge is given to score."""

    story: str
    title: str | None
    scenarios: list[str]


@dataclass(frozen=True)
class _BorderlineClause:
    """A clause named rather than refused (FR-007).

    `phrases` is what the checker read in it: the runtime outcomes it asserts, or
    the approximate figures it gives.
    """

    scenario_id: str
    clause: str
    phrases: list[str]
    message: str


@dataclass(frozen=True)
class _JudgeEvidenceReport:
    """What the judge will be shown for this spec (FR-006)."""

    criteria: list[_StoryCriteria]
    declarations: _Declarations
    warnings: list[_BorderlineClause]
    refused: int
    #: True when every Then-clause names evidence one of the three can produce,
    #: False when one does not, and None when the clauses were not checked at
    #: all — an unread manifest has proven nothing either way.
    all_provable: bool | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "diff": {
                "judge_evidence_limit_bytes": JUDGE_EVIDENCE_LIMIT,
                "refused_above_bytes": self.declarations.refusal_bytes,
            },
            "criteria": [asdict(story) for story in self.criteria],
            "gates": {
                "manifest": self.declarations.manifest,
                "declared": (
                    None
                    if self.declarations.gates is None
                    else sorted(self.declarations.gates)
                ),
                "reason": self.declarations.reason,
            },
            "warnings": [asdict(warning) for warning in self.warnings],
            "all_provable": self.all_provable,
        }

    def lines(self, spec_path: Path) -> list[str]:
        """The human transcript: the three answers, then anything borderline."""
        declared = self.declarations
        diff = (
            "the diff — the node's own worktree diff and nothing else: not the "
            "tree it changed, not a terminal, not the running system. Carried whole "
            f"with gate evidence under a {JUDGE_EVIDENCE_LIMIT}-byte judge evidence limit"
        )
        if declared.refusal_bytes is not None:
            diff += (
                f", and refused unjudged above {declared.refusal_bytes} "
                f"(`diff_refusal_bytes` in {declared.manifest})"
            )
        rendered = [f"{spec_path}: what the judge will be shown for each node", f"  {diff}."]

        rendered.append(
            "  the criteria — each node is shown its own story's scenarios, "
            "snapshotted at dispatch:"
        )
        if self.criteria:
            for story in self.criteria:
                title = f" ({story.title})" if story.title else ""
                rendered.append(
                    f"    {story.story}{title} — {', '.join(story.scenarios)}"
                )
        else:
            rendered.append("    none: this spec declares no acceptance scenario")

        if declared.gates is None:
            rendered.append(f"  the gates — not known: {declared.reason}")
        elif declared.gates:
            rendered.append(
                "  the gates — the results of the gates "
                f"{declared.manifest} declares: {', '.join(sorted(declared.gates))}"
            )
        else:
            rendered.append(
                f"  the gates — none: {declared.manifest} declares nothing to "
                "measure with"
            )

        for warning in self.warnings:
            rendered.append(f"  a warning, not a refusal: {warning.message}")
        if self.all_provable:
            rendered.append(
                "  every Then-clause names evidence one of those three can produce."
            )
        return rendered


def _borderline_warning(
    scenario_id: str, clause: str, markers: list[str], gates: frozenset[str]
) -> str:
    """Name a clause that rests entirely on the evidence its scenario promises."""
    phrases = ", ".join(f'"{phrase}"' for phrase in markers)
    if gates:
        uncovered = (
            f"no gate this repository declares ({', '.join(sorted(gates))}) measures it"
        )
    else:
        uncovered = "this repository declares no gate that could measure it"
    return (
        f'{scenario_id}: "{clause}" asserts an outcome only a running system shows '
        f"({phrases}), and {uncovered}. It is not refused — its scenario names "
        "evidence the diff will carry — but the judge will score it on that "
        "evidence and on nothing else, so the committed test has to assert what "
        "the clause claims."
    )


def _approximate_warning(scenario_id: str, clause: str, figures: list[str]) -> str:
    """Name a clause whose figure a judge may read as a limit it does not state."""
    phrases = ", ".join(f'"{figure}"' for figure in figures)
    return (
        f'{scenario_id}: "{clause}" gives an approximate figure ({phrases}). It is '
        "not refused, but a judge can read an aim as a limit and fail work that "
        'met the intent. If the figure decides the scenario, write a bound ("at '
        'most 3 minutes", "no test at 15 s or more"); if it is an aim, move it to '
        "the Success Criteria prose."
    )


def _quoted_command_warning(
    scenario_id: str, clause: str, command: str, gates: frozenset[str], manifest: str
) -> str:
    """Name a command the clause rests on whose result will not reach the judge."""
    declared = ", ".join(sorted(gates)) or "none"
    return (
        f'{scenario_id}: "{clause}" rests on `{command}`, and no gate {manifest} '
        f"declares ({declared}) names that command. The judge is shown the diff and "
        "those gates' results, so unless one of them runs it indirectly, nothing will "
        "show it this one's outcome. Add the command to a gate in the manifest, or "
        "restate the clause as something the diff carries — e.g. "
        f"{_PROVABLE_EXAMPLE}"
    )


def _story_criteria(requirements: Sequence[Requirement]) -> list[_StoryCriteria]:
    """The scenarios each story's node will be judged against."""
    return [
        _StoryCriteria(
            story=requirement.key,
            title=requirement.title,
            scenarios=[scenario.scenario_id for scenario in requirement.scenarios],
        )
        for requirement in requirements
        if requirement.kind is RequirementKind.STORY
    ]


def _check_evidence(
    spec_text: str,
    target_repo: str,
    findings: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> _JudgeEvidenceReport:
    """Refuse what nothing can evidence, name what is borderline, report the rest.

    102-US1's refusal (FR-001) and 102-US2's report (FR-006) are one pass over
    one parse: the scenarios the report lists are the scenarios the clauses were
    read from, and the gates it names are the gates they were measured against.
    """
    declared = _declared_gates(target_repo)

    try:
        requirements = parse_spec(spec_text)
    except Exception:
        # A spec that does not parse is already reported by the work-graph
        # layer; it declares no scenario this layer could have read. Reported
        # ahead of an unreadable manifest, as it was before the report existed:
        # a spec with no scenarios is the nearer cause.
        skipped.append(
            {
                "layer": "evidence",
                "reason": (
                    "spec.md does not parse, so it declares no acceptance scenario "
                    "to check"
                ),
            }
        )
        return _JudgeEvidenceReport([], declared, [], 0, None)

    criteria = _story_criteria(requirements)
    if declared.gates is None:
        skipped.append({"layer": "evidence", "reason": declared.reason})
        return _JudgeEvidenceReport(criteria, declared, [], 0, None)

    gates = declared.gates
    warnings: list[_BorderlineClause] = []
    borderline = 0
    refused = 0

    for requirement in requirements:
        if requirement.kind is not RequirementKind.STORY:
            continue
        for scenario in requirement.scenarios:
            carries_evidence = _DIFF_EVIDENCE_RE.search(scenario.raw_text) is not None
            for clause in _then_clauses(scenario):
                figures = _approximate_figures(clause)
                if figures:
                    # Advice about how the clause reads, not about whether
                    # anything can evidence it, so it is given whatever the
                    # checks below decide and counts towards neither answer.
                    warnings.append(
                        _BorderlineClause(
                            scenario_id=scenario.scenario_id,
                            clause=clause,
                            phrases=figures,
                            message=_approximate_warning(
                                scenario.scenario_id, clause, figures
                            ),
                        )
                    )
                unrun = _unrun_commands(clause, declared.commands)
                if (
                    unrun
                    and _states_an_outcome(clause)
                    and not _carries_evidence_beyond_its_commands(scenario)
                ):
                    borderline += 1
                    warnings.extend(
                        _BorderlineClause(
                            scenario_id=scenario.scenario_id,
                            clause=clause,
                            phrases=[command],
                            message=_quoted_command_warning(
                                scenario.scenario_id,
                                clause,
                                command,
                                gates,
                                declared.manifest,
                            ),
                        )
                        for command in unrun
                    )
                markers = _runtime_markers(clause)
                if not markers:
                    continue
                if _names_a_declared_gate(clause, gates):
                    # A declared gate can produce the evidence, and its result
                    # reaches the judge with the diff. Nothing to say (trap 1).
                    continue
                if carries_evidence:
                    borderline += 1
                    warnings.append(
                        _BorderlineClause(
                            scenario_id=scenario.scenario_id,
                            clause=clause,
                            phrases=markers,
                            message=_borderline_warning(
                                scenario.scenario_id, clause, markers, gates
                            ),
                        )
                    )
                    continue
                refused += 1
                findings.append(
                    _ValidateFinding(
                        "evidence",
                        _evidence_refusal(
                            scenario.scenario_id,
                            clause,
                            markers,
                            gates,
                            declared.manifest,
                        ),
                    )
                )

    checked.append("evidence")
    return _JudgeEvidenceReport(
        criteria, declared, warnings, refused, not borderline and not refused
    )
