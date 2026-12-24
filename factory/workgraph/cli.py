"""Handlers for the `ergane build` and `ergane repo` nouns.

The command surface now lives in `factory.cli.build` and `factory.cli.repo`;
this module keeps the reusable handlers (`derive_command`, `landed_command`,
`start_command`, `status_command`, `onboard_command`) and the id conventions
that both nouns share.
"""


from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Awaitable, Mapping, Optional, Sequence

from temporalio.client import Client
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from factory.activities.merge_activities import onboard_target_repo
from factory.cli.landing import (
    halt_after_pass_from_args,
    landing_config_from_args,
    landing_overrides_from_args,
)
from factory.config import ConfigError, Persona, WriteScope, load_personas, with_target_personas
from factory.controlplane.resolve import (
    ControlPlaneResolutionError,
    connect_kwargs,
    resolve_temporal_target,
)
from factory.mergequeue.forge import resolve_forge_for_repo
from factory.mergequeue.models import LandingConfig, landing_dials
from factory.supervision.engine_identity import loopback_gateway
from factory.usage.litellm_client import LiteLLMClient
from factory.usage.models import UsageSnapshot
from factory.verify.criteria import parse_spec
from factory.verify.factory_yaml import FactoryConfigError, load_landing_dials
from factory.verify.models import PacketPolicy, RequirementKind
from factory.workgraph.delta import DeltaResult, derive_delta
from factory.workgraph.contention import contention_messages, declared_contention
from factory.workgraph.derive import DerivationError, contention_advice, derive_workgraph
from factory.workgraph.landed import (
    LandedKind,
    fingerprint,
    landed_facts,
    refuse_text_the_branch_lacks,
    rescue_recipe,
    rescue_title,
    rescue_trailer,
)
from factory.workgraph.prompt import TASKS_DOCUMENT
from factory.workgraph.shape import graph_shape, shape_sentence
from factory.workgraph.worktree import landing_branch
from factory.workgraph.models import (
    WorkGraph,
    WorkGraphError,
    WorkNode,
    validate_workgraph,
    validate_satisfied_stories,
)
from factory.workgraph.workflow import TASK_QUEUE, EpicInput, EpicWorkflow

#: The spec file every epic is compiled from, and the artifact it compiles to.
#: Both are conventions rather than flags because the pair is what makes
#: `derive <spec-dir>` unambiguous: the epic owns its compiled graph, and it
#: lives with the spec rather than in whatever directory the operator stood in.
SPEC_NAME = "spec.md"
ARTIFACT_NAME = "workgraph.json"

#: Where the worker looks for feature specs unless the graph says otherwise.
DEFAULT_SPECS_ROOT = "specs"

EXIT_OK = 0
EXIT_USER = 1
EXIT_TRANSPORT = 2

#: The registry values `validate_workgraph` never reads (see `_persona_registry`).
#: Only `timeout_s` is consulted, and only to prove a bound is resolvable — which
#: on the worker it will be, from the real `personas.yaml`.
_STRUCTURAL_TIMEOUT_S = 1

#: The seam US3's `onboard` command reaches the forge through — since 049's US1
#: it resolves a forge rather than building a client, and since US5 the forge is
#: the one the repository's own manifest declares. One factory, no second.
_onboard_client_factory = lambda *, repo_path: resolve_forge_for_repo(
    repo_path=repo_path
)


class _OperatorError(Exception):
    """Something an operator can act on, and the status that says which kind.

    Carrying the exit code on the exception keeps every message in one printer:
    a transport failure and a broken spec take the same path out of a command and
    differ only in the number, so no command has to remember to print before it
    returns.
    """

    def __init__(self, message: str, code: int = EXIT_USER) -> None:
        super().__init__(message)
        self.code = code


#: Total application waiting budget for one status read, including optional
#: spend. Module-local seam for owned short-deadline tests; no SDK retry or
#: nested read starts a fresh budget.
STATUS_READ_TIMEOUT_S = 10.0


class _StatusDeadline:
    """One monotonic deadline, shared by both status surfaces.

    Timeout containment stays local to this helper, separate from the SDK
    transport/query-refusal guards. Await in the caller's task so expiry and
    outer cancellation unwind the owned read before returning, with no detached
    operation. An SDK-raised TimeoutError before expiry remains that error.
    """

    def __init__(
        self,
        timeout_s: float,
        *,
        epic_id: str = "",
        error_type: type[Exception] = _OperatorError,
        code: int = EXIT_TRANSPORT,
    ) -> None:
        self.timeout_s = timeout_s
        self.expires_at = asyncio.get_running_loop().time() + timeout_s
        self.epic_id = epic_id
        self.error_type = error_type
        self.code = code

    async def read(
        self, operation: Awaitable[Any], name: str, *, optional: bool = False
    ) -> Any:
        timeout = asyncio.timeout_at(self.expires_at)
        try:
            async with timeout:
                return await operation
        except TimeoutError as error:
            if not timeout.expired():
                raise
            if optional:
                return None
            raise self.error_type(
                f"cannot read epic '{self.epic_id}': {name} timed out "
                f"(status deadline {self.timeout_s:g}s)",
                self.code,
            ) from error


from factory.workgraph.preflight import (
    PreflightFinding,
    check_aliases,
    engine_skew_findings,
    refusals,
)


def _preflight_registry() -> dict[str, Persona]:
    """The CLI's own view of the registry, read from its `personas.yaml`.

    Deliberately the CLI's file, not a copy the worker must match: R8 lets the
    CLI and the worker resolve personas from different hosts, and preflight can
    only validate the aliases it can see. That is why every finding is worded
    about "this registry" rather than about what the worker will resolve — the
    honesty constraint (US2 Edge Cases) is that preflight states what it checked
    and never claims the worker's resolution was validated.
    """
    return load_personas()


def _open_preflight_client() -> LiteLLMClient:
    """The preflight's one route to the proxy, credentials from the environment.

    A seam, not a factory: tests replace it to inject a fake transport the way
    `usage_activities.open_client` is replaced, so the CLI's preflight is tested
    against the same fake proxy the activities are.
    """
    return LiteLLMClient.from_env()


async def _run_preflight(graph: WorkGraph) -> list[PreflightFinding]:
    """Check what the proxy serves and answers before anything dispatches (US2).

    The pure checks live in `factory/workgraph/preflight.py` so the roadmap
    workflow (US2) runs the same preflight as an activity before starting each
    dispatchable spec's child epic — the two surfaces share one finding
    vocabulary and cannot drift. The CLI owns its own client and registry (it
    reads `personas.yaml` from its host and dials the proxy from the
    environment); the preflight module owns the alias math and the wording.

    Returns `[]` when every check passes.
    """
    findings = engine_skew_findings()
    findings += await check_aliases(
        graph,
        with_target_personas(_preflight_registry(), graph.target_repo),
        _open_preflight_client(),
    )
    return refusals(
        findings, lambda note: print(f"ergane build: {note}", file=sys.stderr)
    )


async def _preflight_exit_code(findings: list[PreflightFinding]) -> int:
    """Map the preflight findings to the scripting contract.

    `EXIT_TRANSPORT` when the proxy would not answer a preflight read — the
    "go look at the server" case (FR-005). `EXIT_USER` when the proxy answered
    and something the operator can fix is wrong — unserved aliases, or a
    first-attempt alias collision. `EXIT_OK` when nothing failed.
    """
    if not findings:
        return EXIT_OK
    if any(finding.transport for finding in findings):
        return EXIT_TRANSPORT
    return EXIT_USER


def workflow_id(epic_id: str) -> str:
    """The one id convention (R12): predictable from the spec directory's name."""
    return f"epic-{epic_id}"


# --- landed: report a spec's current baseline (US3, FR-008) -------------------


def landed_command(args: argparse.Namespace) -> int:
    """Print every landed fact for a spec, one per line.

    The output is deterministic, ordered by story key, and marks observed vs
    attested provenance so an operator can audit the baseline.

    A read that failed is reported as one, with the transport code: every
    declared story is "unconfirmed", never "unlanded", and no rescue is
    suggested, because rescuing a story that landed unseen lands it twice.
    """
    spec_dir = Path(args.spec_dir)
    spec_path = spec_dir / SPEC_NAME
    try:
        spec_text = spec_path.read_text(encoding="utf-8")
    except OSError as error:
        raise _OperatorError(f"cannot read {spec_path}: {error}") from error

    epic_id = spec_dir.resolve().name
    repo = _target_repo_for_spec(spec_dir)
    # Resolution order: explicit flag, then manifest declaration, then today's
    # literal "main". The parser default must be None or the manifest can never win.
    default_branch = args.default_branch or landing_branch(repo)
    # FR-017: for every story this spec declares that the reader found no
    # landing for, print the exact PR title and the exact trailer line a rescue
    # must carry, ready to paste. The story list comes from the spec text already
    # read above, so a story the spec does not declare is never suggested.
    requirements = parse_spec(spec_text)
    declared = [
        (requirement.key, requirement.title)
        for requirement in requirements
        if requirement.kind is RequirementKind.STORY
    ]
    no_fetch = getattr(args, "no_fetch", False)
    try:
        facts = landed_facts(
            repo, epic_id, default_branch=default_branch, fetch=not no_fetch
        )
    except Exception as error:
        _print_unconfirmed(
            default_branch,
            [story_key for story_key, _title in declared],
            str(error),
            as_json=getattr(args, "as_json", False),
        )
        raise _OperatorError(
            f"landings on {default_branch} could not be read, so nothing is "
            f"confirmed about {epic_id}",
            code=EXIT_TRANSPORT,
        ) from error

    if getattr(args, "as_json", False):
        document: dict[str, Any] = {
            "default_branch": default_branch, "degraded": None, "facts": {},
        }
        for story_key, fact in sorted(facts.items()):
            document["facts"][story_key] = asdict(fact)
        document["unlanded"] = [
            {
                "story_key": story_key,
                "pr_title": rescue_title(
                    epic_id=epic_id, story_key=story_key, story_title=title
                ),
                "trailer": rescue_trailer(
                    epic_id=epic_id,
                    node_id=story_key.lower(),
                    story_key=story_key,
                ),
            }
            for story_key, title in declared
            if story_key not in facts
        ]
        print(json.dumps(document, indent=2))
    else:
        print(
            f"default branch: {default_branch}"
            + (" (read without fetching)" if no_fetch else "")
        )
        for story_key, fact in sorted(facts.items()):
            line = f"{story_key} landed at {fact.commit[:12]} ({fact.kind.value})"
            if fact.external_completion:
                line += "  [external completion]"
            print(line)
        for story_key, title in declared:
            if story_key in facts:
                continue
            print()
            print(f"{story_key} has no landing yet. To rescue it by hand, open a PR with:")
            for line in rescue_recipe(
                epic_id=epic_id, story_key=story_key, story_title=title
            ):
                print(f"  {line}")
    return EXIT_OK


def _print_unconfirmed(
    default_branch: str, story_keys: Sequence[str], reason: str, *, as_json: bool
) -> None:
    """What `spec landed` says when it could not read the landing branch."""
    if as_json:
        print(json.dumps({
            "default_branch": default_branch,
            "degraded": reason,
            "facts": {},
            "unconfirmed": list(story_keys),
        }, indent=2))
        return
    print(f"landings on {default_branch} could not be read: {reason}")
    for story_key in story_keys:
        print(f"{story_key} unconfirmed")


# --- derive: text in, artifact out, nothing on failure (US3-S4, SC-006) -------


def _positive_int(value: str) -> int:
    """An argparse type: a positive integer, or a usage error (FR-002).

    `0`, negatives and non-integers are rejected rather than coerced — a cap the
    operator did not type is a cap the operator did not choose, and a cap of 0
    would mean "dispatch nothing". `argparse` turns the raised `ArgumentTypeError`
    into a usage error on stderr with exit status 1.
    """
    try:
        parsed = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"max-concurrent-nodes must be a positive integer, got {value!r}"
        )
    if parsed < 1:
        raise argparse.ArgumentTypeError(
            f"max-concurrent-nodes must be a positive integer, got {value!r}"
        )
    return parsed


# --- derive: text in, artifact out, nothing on failure (US3-S4, SC-006) -------


def _resolve_identity_path(raw: str, field: str, *, must_exist: bool) -> str:
    """Resolve one identity field to an absolute path, failing helpfully.

    The deriver is handed text, not paths (derive.py:149-153), so resolution
    belongs to the CLI that already knows which directory the operator stood in.
    When `must_exist` is true, a non-existent path is reported as the absolute
    path it resolved to, not as the string the operator supplied, so a cwd
    mismatch is self-evident.
    """
    resolved = Path(raw).resolve()
    if must_exist and not resolved.exists():
        raise _OperatorError(
            f"{field} does not exist: {resolved}"
        )
    return str(resolved)


def derive_command(args: argparse.Namespace) -> int:
    """Compile one spec into `workgraph.json`, or name every reason it does not.

    The identity fields are the CLI's contribution: the deriver is pure and is
    handed text, so it cannot know which directory the spec came from, and the
    directory name is the epic id — which is what makes `epic-<epic_id>`
    predictable from the spec an operator is looking at.
    """
    spec_dir = Path(args.spec_dir)
    spec_path = spec_dir / SPEC_NAME
    try:
        spec_text = spec_path.read_text(encoding="utf-8")
    except OSError as error:
        raise _OperatorError(f"cannot read {spec_path}: {error}") from error

    epic_id = spec_dir.resolve().name
    # An un-overridden `--specs-root` means "wherever this spec lives", not
    # "./specs relative to whatever directory this process happens to be in".
    # The two agree whenever the operator stands in the target repo, which is why
    # the CWD-relative default went unnoticed: on the floor `specs/110-…` under
    # the repo root resolves to the same absolute path either way.
    #
    # They stop agreeing the moment the CLI is not run from the repo it builds.
    # In the demo container the working directory is the IMAGE root, so
    # `ergane build ship /home/ergane/repo/specs/001-demo --target-repo
    # /home/ergane/repo` compiled a graph reading
    # `specs_root: '/opt/ergane/specs'` — the CLI's own tree — and dispatch was
    # refused with `cannot read /opt/ergane/specs/001-demo/spec.md` for all three
    # trio documents. Measured 2026-08-26. The operator named an absolute spec
    # directory and its parent is not a guess.
    #
    # `--specs-root` still wins when it is given, for the split-host topology
    # where the worker's path differs from the CLI's.
    if args.specs_root == DEFAULT_SPECS_ROOT:
        specs_root = str(spec_dir.resolve().parent)
    else:
        specs_root = _resolve_identity_path(
            args.specs_root, "--specs-root", must_exist=True
        )
    target_repo = _resolve_identity_path(
        args.target_repo, "--target-repo", must_exist=True
    )
    tasks_text = _tasks_text(spec_dir)
    contention = declared_contention(target_repo, spec_text=spec_text)
    inputs: dict[str, Any] = {
        "epic_id": epic_id,
        "feature": epic_id,
        "specs_root": specs_root,
        "target_repo": target_repo,
        "tasks_text": tasks_text,
        "slice_contention": contention.mode or "advise",
    }
    try:
        # For a delta as well, and before its baseline: that compares this text's
        # stories with the branch's, and a text that does not compile has none.
        graph = derive_workgraph(spec_text, **inputs)
    except DerivationError as error:
        # The whole list, at the point the author can act on all of it at once.
        raise _OperatorError(f"{spec_path}: {error}") from error
    if args.delta:
        # The caller wants the remainder graph. Build a baseline from default-branch
        # landed facts: every landed story pinned at its landing commit.
        baseline = _build_baseline(spec_text, spec_dir, epic_id)
        try:
            result = derive_delta(spec_text, baseline=baseline, **inputs)
        except DerivationError as error:
            raise _OperatorError(f"{spec_path}: {error}") from error

        if not result.graph.nodes:
            # An empty delta is success: everything requested is already built and
            # unchanged (FR-008 acceptance 3). No file, no artifact path, just the
            # message the operator reads.
            print("nothing to build: all stories are already landed and unchanged")
            return EXIT_OK

        graph = result.graph
        _print_provenance(result)

    advice = []
    if contention.mode != "order" and tasks_text is not None:
        advice = contention_messages(
            graph, *contention_advice(spec_text, graph, tasks_text), contention
        )
        if contention.mode is None and advice:
            raise _OperatorError(
                f"{spec_path}: " + "\n".join(message for _pair, message in advice)
            )

    destination = Path(args.output) if args.output else spec_dir / ARTIFACT_NAME
    # A `--json` call with no output path asked to *print*, nothing more
    # (130-US1 FR-001): the write used to sit unconditionally ahead of the
    # `--json` check, so the verb rewrote `<spec-dir>/workgraph.json` with a
    # graph whose `target_repo` was whatever this checkout resolved — how 064's
    # and 073's committed graphs were poisoned from an operator checkout.
    # The one caller that needs the file on disk after a `--json` run is
    # `build ship`, and FR-002 already makes an explicit output path a request
    # to persist — so ship asks by path (FR-011) instead of this guard guessing
    # a caller from a flag.
    wants_artifact = args.output is not None or not getattr(args, "as_json", False)
    if wants_artifact:
        try:
            destination.write_text(
                json.dumps(asdict(graph), indent=2) + "\n", encoding="utf-8"
            )
        except OSError as error:
            raise _OperatorError(f"cannot write {destination}: {error}") from error

    if getattr(args, "as_json", False):
        document: dict[str, Any] = {"graph": asdict(graph)}
        if wants_artifact:
            document["artifact"] = str(destination)
        if args.delta and "result" in locals():
            document["provenance"] = result.provenance
        print(json.dumps(document, indent=2))
    else:
        if args.delta and "result" in locals():
            _print_provenance(result)
        _print_inferred_edges(
            graph,
            tasks_text is None,
            detail=(contention.detail if contention.mode == "order"
                    and "frontmatter" in contention.detail else None),
        )
        for _pair, message in advice:
            print(f"ergane spec derive — not ordered: {message}", file=sys.stderr)
        print(f"ergane spec derive — shape: {shape_sentence(graph_shape(graph))}", file=sys.stderr)
        print(destination)
    return EXIT_OK


def _tasks_text(spec_dir: Path) -> str | None:
    """The epic's `tasks.md`, or None when there is none to read (069-US2).

    None is **not checked**, never "nothing collides": treating the two alike
    would report a clean bill of health for a document nobody opened, so `derive`
    says so on stderr rather than inventing an answer.
    """
    try:
        return (spec_dir / TASKS_DOCUMENT).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _print_inferred_edges(
    graph: WorkGraph, unread: bool, *, detail: str | None = None
) -> None:
    """Say which edges the deriver added that nobody wrote (069-US2 FR-008).

    On stderr and never a refusal: an inferred edge is a graph the operator can
    dispatch, not a defect. But it is a change to the schedule the author did not
    write, so it is stated when compiled rather than discovered in the artifact.
    """
    if unread:
        print(
            f"ergane spec derive — no {TASKS_DOCUMENT} beside the spec, so no "
            "task-slice contention was checked and no ordering edge was inferred",
            file=sys.stderr,
        )
        return
    for edge in graph.inferred_edges:
        print(
            f"ergane spec derive — inferred edge: {edge.node_id} waits for the "
            f"merge of {edge.depends_on_merged}. {edge.reason}"
            + (f" ({detail})" if detail else ""),
            file=sys.stderr,
        )


def _build_baseline(
    spec_text: str, spec_dir: Path, epic_id: str
) -> dict[str, dict[str, Any]]:
    """A delta baseline from the default-branch landed facts.

    Each fact carries the spec story's fingerprint as it stood at the landing
    commit, so drift is detected commit-to-current, not working-tree-to-current.
    A text that changes a landed story in a way the landing branch does not hold is
    refused here, before a delta is derived from it: `refuse_text_the_branch_lacks`,
    which needs a text that compiles.

    The repo is the target clone of the epic (the place landings happen), which
    the CLI does not yet know at derive time; today we read it from the spec's
    sibling directory, the same convention the roadmap will use (US4).
    """
    repo = _target_repo_for_spec(spec_dir)
    default_branch = landing_branch(repo)
    try:
        facts = landed_facts(repo, epic_id, default_branch=default_branch)
    except Exception as error:
        raise _OperatorError(
            f"cannot read landed facts for {epic_id}: {error}"
        ) from error

    baseline: dict[str, dict[str, Any]] = {}
    for story_key, fact in facts.items():
        try:
            pinned = fingerprint(repo, fact.commit, epic_id, story_key)
        except Exception as error:
            raise _OperatorError(
                f"cannot fingerprint {story_key} at {fact.commit}: {error}"
            ) from error
        baseline[story_key] = {
            "commit": fact.commit,
            "fingerprint": pinned,
            "kind": fact.kind.value,
        }
    try:
        refuse_text_the_branch_lacks(
            repo,
            epic_id,
            spec_text,
            {story_key: entry["fingerprint"] for story_key, entry in baseline.items()},
            default_branch=default_branch,
        )
    except Exception as error:
        raise _OperatorError(str(error)) from error
    return baseline


def _target_repo_for_spec(spec_dir: Path) -> Path:
    """The repo holding the spec directory.

    The spec lives at `<repo>/specs/<epic>/spec.md`; delta derivation reads the
    landing history from the same repo. The target clone used at dispatch may be
    elsewhere, but for a human running `ergane spec derive --delta` from a working
    copy this is the repo they are standing in.
    """
    # Walk up until we find a .git directory, or fall back to the spec's parent.
    path = spec_dir.resolve()
    while path != path.parent:
        if (path / ".git").is_dir():
            return path
        path = path.parent
    return spec_dir.parent.parent.parent


def _print_provenance(result: DeltaResult) -> None:
    """Print each remainder node's delta provenance to stdout.

    Provenance is a sibling to the artifact path: the operator sees why each
    node is still in the graph, and the path still points at the compiled file.
    """
    for node_id, prov in result.provenance.items():
        if "satisfied_by" in prov:
            print(f"{node_id} satisfied by {prov['satisfied_by']}")
        if "satisfied_edge_to" in prov:
            print(
                f"{node_id} edge to {prov['satisfied_edge_to']} "
                f"satisfied by {prov['by']}"
            )
        if prov.get("reopened"):
            print(f"{node_id} reopened: {prov['what_changed']}")


# --- onboard: validate a target repo before anything dispatches (US3, FR-010) --


def onboard_command(args: argparse.Namespace) -> int:
    """Validate a target repo against the factory's assumptions (FR-010, SC-005).

    The operator's preflight surface for US3: `ergane repo onboard
    <target-clone-path>` reads the repo's facts (visibility, merge-queue rule,
    required checks) and its committed `factory.yaml`, and prints every finding —
    pass and fail — so an operator can see the repo was checked, not just whether
    it passed. `--json` emits the whole `TargetRepoProfile` and nothing but, so a
    script can read the verdict without parsing prose.

    Exit codes are the CLI's contract: `0` all checks pass, `1` any check fails
    (the repo is rejected for dispatch) or the path is unusable. The command is
    offline — no Temporal, no proxy — because onboarding is a property of a repo,
    not of a running epic; it blocks dispatch at epic start precisely because the
    operator can run it first.
    """
    from factory.activities.merge_activities import onboard_target_repo

    forge = _onboard_client_factory(repo_path=args.target_repo)
    try:
        profile = onboard_target_repo(forge, args.target_repo)
    except _OperatorError:
        raise
    except Exception as error:  # pragma: no cover - defensive; onboard is data-safe
        raise _OperatorError(f"onboarding {args.target_repo} failed: {error}") from error

    if args.as_json:
        print(json.dumps(asdict(profile), indent=2))
    else:
        print(_render_onboard(profile))
    return EXIT_OK if profile.passed else EXIT_USER


def _render_onboard(profile: Any) -> str:
    """The human view: the repo's verdict line, then one line per finding.

    Each finding is `[PASS|WARN|FAIL] <check>: <detail>`, ordered as the profile
    carries them, so an operator reading a rejected repo sees the first failing
    check at the top of the failures without hunting. The mark comes off the
    finding (061-US3) rather than from a conditional here: a warning printed as
    `FAIL` beside a `PASSES onboarding` verdict is this report contradicting its
    own first line.
    """
    lines = [
        f"target repo {profile.repo} "
        f"{'PASSES' if profile.passed else 'FAILS'} onboarding",
        f"default branch: {profile.default_branch}",
        f"visibility: {profile.visibility}",
        f"merge queue enabled: {profile.queue_enabled}",
        f"declared gates: {', '.join(profile.declared_gates)}",
        f"required checks: {', '.join(profile.required_checks)}",
        "findings:",
    ]
    for finding in profile.findings:
        lines.append(f"  [{finding.mark}] {finding.check}: {finding.detail}")
    return "\n".join(lines)


# --- start: the graph, re-validated, dispatched under its own id (US3-S1) -----


def start_command(args: argparse.Namespace) -> int:
    """Start one epic from a compiled graph.

    Everything that can be checked without a server is checked without one: the
    file parses, the graph is structurally sound, and the proxy url the attempt's
    virtual key will be honored at is present. Only then is a client built — so a
    transport failure is always about the server, never about the file.

    A zero-node graph is refused before any of that: it is not dispatchable, and
    the only honest thing to tell the operator is "nothing to build" — not a
    Temporal connection or a key issuance (FR-008 edge cases, FR-010).

    The proxy is also where the preflight happens (US2): the model aliases this
    registry names and the first-attempt key aliases this epic will mint are
    checked against it *before* the workflow starts, so a misconfigured epic
    costs one message instead of attempts, issued credentials and a burned node.
    """
    try:
        graph = load_workgraph(args.graph)
    except WorkGraphError as error:
        raise _OperatorError(str(error)) from error

    if not graph.nodes:
        raise _OperatorError(
            f"workgraph '{graph.epic_id}' has zero nodes — nothing to build; "
            "use `ergane spec derive` to compile a non-empty graph"
        )

    try:
        validate_workgraph(graph, _persona_registry(graph))
    except WorkGraphError as error:
        raise _OperatorError(str(error)) from error

    # The same resolution `factory/cli/nouns/build.py` performs, through the
    # same resolver rather than a second copy of the precedence (048 FR-006).
    # Consolidating this duplicate handler with that one is a separate cleanup;
    # in the meantime the two may not disagree about which host they are on.
    from factory.controlplane.resolve import (
        ControlPlaneResolutionError,
        resolve_proxy_url,
    )

    try:
        endpoint = resolve_proxy_url()
    except ControlPlaneResolutionError as error:
        # No default is available and none would be honest: an epic started
        # against a guessed proxy mints keys the agent cannot use and burns an
        # attempt to discover it (constitution VII).
        raise _OperatorError(
            f"{error}; the agent's virtual key is only honored at the proxy, "
            "so no epic can be started without it"
        ) from error
    unreachable = loopback_gateway(endpoint.url, endpoint.source)
    if unreachable is not None:
        raise _OperatorError(f"{unreachable} Nothing was dispatched.")

    # 081-US1 (FR-005): this handler is the second `EpicInput` construction
    # site, and it dropped the operator's dials the same way the `build` noun
    # did. The assembly is the shared one, so the two doors onto `EpicWorkflow`
    # cannot disagree about what a dial means. The target's own `landing:` block
    # sits under the flags on both, for the same reason.
    try:
        landing_config, landing_overrides = landing_dials(
            load_landing_dials(graph.target_repo),
            landing_config_from_args(args),
            landing_overrides_from_args(args),
        )
    except FactoryConfigError as exc:
        raise _OperatorError(f"preflight: manifest: [{exc.rule}] {exc.problem}") from exc
    return asyncio.run(
        _start_epic(
            graph,
            endpoint.url,
            args.max_concurrent_nodes,
            landing_config=landing_config,
            landing_overrides=landing_overrides,
            halt_after_pass=halt_after_pass_from_args(args),
        )
    )


async def _start_epic(
    graph: WorkGraph,
    proxy_url: str,
    max_concurrent_nodes: int = 1,
    *,
    landing_config: LandingConfig | None = None,
    landing_overrides: tuple[str, ...] = (),
    halt_after_pass: bool = False,
    packet_policy: PacketPolicy = PacketPolicy(),
) -> int:
    client = await _connect()

    try:
        findings = await _run_preflight(graph)
    except ConfigError as error:
        # The CLI's own registry would not load: an operator-fixable config
        # error, reported before any dispatch (US2 honesty — we can only check
        # the aliases we can resolve).
        raise _OperatorError(f"preflight: {error}") from error

    exit_code = await _preflight_exit_code(findings)
    if findings:
        # Everything the operator must act on, at once, and nothing started.
        for finding in findings:
            print(f"ergane build: preflight [{finding.check}]: {finding.detail}", file=sys.stderr)
        return exit_code

    if landing_config is None:
        landing_config = LandingConfig()
    epic_workflow_id = workflow_id(graph.epic_id)
    try:
        await client.start_workflow(
            EpicWorkflow.run,
            EpicInput(
                graph=graph,
                proxy_url=proxy_url,
                max_concurrent_nodes=max_concurrent_nodes,
                landing_config=landing_config,
                # 081-US3 (FR-009): which of them the operator named, so the
                # epic's status can tell a set dial from a defaulted one.
                landing_overrides=landing_overrides,
                # 109-US3: halting mode stops at PASSED and never attempts to land.
                halt_after_pass=halt_after_pass,
                packet_policy=packet_policy,
            ),
            id=epic_workflow_id,
            task_queue=TASK_QUEUE,
        )
    except WorkflowAlreadyStartedError as error:
        # Temporal's id uniqueness *is* the one-epic-at-a-time rule the
        # `.factory/` stores need; an operator reads it as a sentence.
        raise _OperatorError(
            f"epic '{graph.epic_id}' is already running "
            f"(workflow id {epic_workflow_id})"
        ) from error

    print(epic_workflow_id)
    return EXIT_OK


def load_workgraph(path: str | Path) -> WorkGraph:
    """Read a compiled artifact back into the graph the workflow dispatches.

    The one loader: `ergane build` imports this rather than keeping its own, so a
    guard added here is a guard on the path that dispatches.

    Shape only: this rebuilds the dataclasses and refuses a document that is not
    a workgraph at all, or one whose `specs_root` or `target_repo` is not an
    absolute path, which would mean something else in the worker's directory.
    Whether the graph *may run* is `validate_workgraph`'s question, asked
    separately by every caller, because the two failures read differently to an
    operator — "this is not a workgraph" versus "node 'us2' depends on 'us7'".
    """
    location = Path(path)
    try:
        document = json.loads(location.read_text(encoding="utf-8"))
    except OSError as error:
        raise WorkGraphError(f"cannot read {location}: {error}") from error
    except json.JSONDecodeError as error:
        raise WorkGraphError(f"{location} is not valid JSON: {error}") from error

    if not isinstance(document, dict) or not isinstance(document.get("nodes"), list):
        raise WorkGraphError(
            f"{location} is not a compiled workgraph: expected an object with a "
            "'nodes' list (write one with `ergane spec derive`)"
        )

    for field in ("specs_root", "target_repo"):
        value = document.get(field)
        if value is None:
            continue
        try:
            resolved = Path(value).resolve()
        except (OSError, ValueError) as error:
            raise WorkGraphError(
                f"{location} is not dispatchable: {field} is not a resolvable "
                f"path: {value!r} ({error})"
            ) from error
        if not resolved.is_absolute() or str(resolved) != str(value):
            raise WorkGraphError(
                f"{location} is not dispatchable: {field} must be an absolute "
                f"path, got {value!r} (resolved to {resolved})"
            )

    try:
        graph = WorkGraph(
            epic_id=document["epic_id"],
            feature=document["feature"],
            specs_root=document["specs_root"],
            target_repo=document["target_repo"],
            nodes=[WorkNode(**node) for node in document["nodes"]],
            satisfied_stories=_satisfied_stories(document, location),
        )
        validate_satisfied_stories(graph)
        return graph
    except (KeyError, TypeError) as error:
        raise WorkGraphError(
            f"{location} is not a compiled workgraph: {error}"
        ) from error


def _satisfied_stories(document: Mapping[str, Any], location: Path) -> dict[str, str]:
    """Load the additive satisfied account without inventing omitted provenance."""
    account = document.get("satisfied_stories", {})
    if account is None:
        account = {}
    if not isinstance(account, dict):
        raise WorkGraphError(
            f"{location} is not a compiled workgraph: satisfied_stories must be "
            "a mapping from story key to landing revision"
        )
    return dict(account)


def _persona_registry(graph: WorkGraph) -> Mapping[str, Persona]:
    """A registry that answers for every persona the graph names, and no more.

    `validate_workgraph` takes the registry as an argument precisely so its
    caller decides which one applies (FR-002, R8). On the worker that is the real
    `personas.yaml`, read once per epic by `resolve_graph`. Here it must not be:
    the CLI runs in an operator's shell, which is not the worker's host, and a
    registry read there could accept a graph the worker rejects or reject one it
    would have run — a disagreement discovered at dispatch, after keys.

    So the CLI answers every lookup, which makes the two registry rules vacuous
    here and leaves every structural rule — identity fields, duplicate ids,
    dangling edges, cycles, malformed overrides — in full force. Whether the real
    registry holds each persona is asked in the preflight, by
    `unknown_persona_findings`, which says which registry it read. Only
    `timeout_s` is read off these values, and only to prove a bound resolves.
    `skills` is reserved and unused (062-US3 FR-009), so every structural
    persona passes an empty tuple for compatibility with the dataclass.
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


# --- status: the query, verbatim or rendered ---------------------------------


def status_command(args: argparse.Namespace) -> int:
    """Read one epic's live state (contracts/cli.md § status)."""
    return asyncio.run(_query_status(args.epic_id, as_json=args.as_json))


async def _query_status(epic_id: str, *, as_json: bool) -> int:
    deadline = _StatusDeadline(STATUS_READ_TIMEOUT_S, epic_id=epic_id)
    client = await deadline.read(_connect(), "connect")
    handle = client.get_workflow_handle(workflow_id(epic_id))
    try:
        # Untyped on purpose: the payload is printed as it arrived, so
        # `EpicStatus` has exactly one definition and `--json` cannot drift from
        # it. The workflow's mapping arrives with its keys in sorted order, which
        # for `us<n>` ids is declaration order — the order it was authored to run.
        document = await deadline.read(handle.query("epic_status"), "query")
    except RPCError as error:
        if error.status is RPCStatusCode.NOT_FOUND:
            raise _OperatorError(
                f"no epic '{epic_id}' is running here "
                f"(looked for workflow id {workflow_id(epic_id)})"
            ) from error
        raise _OperatorError(
            f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error

    try:
        # FR-010: the Temporal execution status. A query against a closed
        # workflow succeeds and returns its final internal state — which is why
        # today's `status` could print RUNNING for a workflow already FAILED —
        # so the truth has to come from `describe()`, not from the query. It is
        # a sibling to the query's document, never merged into it (acceptance 3).
        described = await deadline.read(handle.describe(), "describe")
        status = described.status
        if status is None:
            raise _OperatorError(
                f"cannot read epic '{epic_id}': no execution status reported",
                EXIT_TRANSPORT,
            )
        execution_status = status.name
    except RPCError as error:
        raise _OperatorError(
            f"cannot read epic '{epic_id}': {error}", EXIT_TRANSPORT
        ) from error

    # US1-S4: the query cannot carry live spend (observation rides the agent
    # heartbeat, which Temporal stores on the pending activity's mutable details,
    # not in workflow state), so the CLI reads it as a sibling from the server's
    # description of the running workflow. A client-side `describe` is an RPC over
    # server state — it emits no workflow history event, so FR-001/FR-002 are
    # untouched. Read before the human render so both formats see the same figure.
    live_spend = await _live_spend(client, handle, document, deadline=deadline)
    if as_json:
        # The query result stays byte-identical under its own keys; execution
        # status and live spend are *sibling* keys, never merged into the query's
        # document (contracts/cli.md § status, and plan US5's sibling-key rule).
        rendered: Any = dict(document)
        rendered["execution_status"] = execution_status
        if live_spend:
            rendered["live_spend"] = live_spend
        print(json.dumps(rendered, indent=2))
    else:
        print(
            render_status(
                epic_id, document, execution_status, live_spend=live_spend
            )
        )
    return EXIT_OK


async def _live_spend(
    client: Client,
    handle: Any,
    document: Mapping[str, Any],
    *,
    deadline: _StatusDeadline | None = None,
) -> dict[str, Mapping[str, Any]]:
    """Each running attempt's newest heartbeat snapshot, per node (US1-S4, US5).

    Observation rides the agent activity's heartbeat (plan US1), and Temporal
    stores heartbeat *details* on the pending activity's mutable state — visible
    to a client's `describe`, never on the workflow's event log. So the one
    mid-attempt spend surface is this read: decode each pending
    `run_agent_attempt`'s heartbeat payload and hand the figure to the renderer.

    Attribution is by the activity's own id, not by "the running node". The
    workflow stamps `activity_id` with the node id when it starts the attempt
    (US5), so a wide epic with N nodes in flight has N pending
    `run_agent_attempt` activities each carrying its own node — and each node's
    spend is charged to it alone (FR-011). The earlier single-node assumption —
    resolve "the" RUNNING node and charge every pending attempt to it — collapsed
    a fan-out onto one line, which is the failure mode US5 exists to stop; the
    RUNNING states in the query document are now a cross-check, never the key.

    A pending activity whose `activity_id` names no node in the document is
    skipped rather than guessed at: an `activity_id` this renderer does not
    recognize is either an attempt from before US5 stamped ids (a workflow still
    running from before the change) or something this CLI does not model, and
    either way charging it to an arbitrary node would be the bug revisited. A
    missing figure is not an error — the attempt has not measured spend yet
    (constitution V: unknown, not zero) or the workflow is not in an attempt. A
    `describe` that fails is likewise surfaced as no figure rather than a crashed
    status: the query already answered, and this is a sibling read.
    """
    deadline = deadline or _StatusDeadline(STATUS_READ_TIMEOUT_S)
    try:
        description = await deadline.read(handle.describe(), "spend describe", optional=True)
    except RPCError:
        return {}
    if description is None:
        return {}
    pending = description.raw_description.pending_activities
    try:
        converter = client.data_converter
    except Exception:
        converter = None

    nodes: Mapping[str, Mapping[str, Any]] = document["nodes"]
    live: dict[str, Mapping[str, Any]] = {}
    for activity_info in pending:
        if not activity_info.HasField("activity_type"):
            continue
        if activity_info.activity_type.name != "run_agent_attempt":
            continue
        if converter is None or not activity_info.HasField("heartbeat_details"):
            continue
        # The node id is stamped on the activity when it is started (US5), so a
        # pending attempt is attributed to its own node even when several run at
        # once. An id that names no node in the query is not charged to a guess.
        node_id = activity_info.activity_id
        if node_id not in nodes:
            continue
        try:
            decoded = await deadline.read(
                converter.decode(
                    list(activity_info.heartbeat_details.payloads),
                    [Optional[UsageSnapshot]],
                ),
                "heartbeat decode", optional=True,
            )
        except Exception:
            continue
        if decoded is None:
            return live
        snapshot = decoded[0]
        if snapshot is None:
            continue
        live[node_id] = {
            "spend_usd": snapshot.spend_usd,
            "captured_at": snapshot.captured_at,
        }
    return live


def render_status(
    epic_id: str,
    document: Mapping[str, Any],
    execution_status: str,
    *,
    live_spend: Mapping[str, Mapping[str, Any]] | None = None,
) -> str:
    """The human view: the epic's line, then one line per node, in query order.

    `<node_id>  <state>  attempt <n>  <branch>`. The branch is on the line
    because it is the one thing that outlives everything else: once `.factory/`
    is swept the branch is the whole account of the node's attempts (SC-004), and
    an operator reading a killed node should not need a second command to learn
    where its work went.

    The epic's line reports both the internal state and the Temporal execution
    status (FR-010), so a closed workflow never reads as a bare `RUNNING`: the
    execution status is the ground truth and the internal state is what the epic
    had in memory when the run last advanced. A node whose attempt is running
    shows its live spend (US1-S4) after the branch, so an operator mid-epic sees
    dollars move instead of a blank line.
    """
    nodes: Mapping[str, Mapping[str, Any]] = document["nodes"]
    id_width = max((len(node_id) for node_id in nodes), default=0)
    state_width = max((len(str(node["state"])) for node in nodes.values()), default=0)
    live = live_spend or {}

    lines = [
        f"epic {epic_id}  {document['epic_state']}  "
        f"execution {execution_status}"
    ]
    for node_id, node in nodes.items():
        # An existence check, never a magnitude check: whether the running
        # attempt has measured anything yet, not how much (SC-005).
        figure = live.get(node_id)
        spend_token = (
            f"  spend ${figure['spend_usd']:.2f}" if figure is not None else ""
        )
        lines.append(
            f"{node_id.ljust(id_width)}  {str(node['state']).ljust(state_width)}  "
            f"attempt {node['attempt']}  {node['branch']}{spend_token}"
        )
    return "\n".join(lines)


# --- the environment contract ------------------------------------------------


async def _connect() -> Client:
    """One client, from the notify bridge's exact environment contract (R12)."""
    target = resolve_temporal_target()
    address, namespace = target.address, target.namespace
    try:
        security = connect_kwargs(target)
    except ControlPlaneResolutionError as error:
        raise _OperatorError(str(error)) from error
    try:
        return await Client.connect(address, namespace=namespace, **security)
    except (RPCError, RuntimeError, OSError) as error:
        # The address is in the message because the commonest cause is a dev
        # server that is not up or an operator on the wrong host, and the fix
        # starts with the one string the CLI actually dialed.
        raise _OperatorError(
            f"cannot reach Temporal at {address} (namespace '{namespace}'): {error}",
            EXIT_TRANSPORT,
        ) from error
