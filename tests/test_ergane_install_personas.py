"""US4: the install interview proposes personas, probes them, and writes the registry.

These tests drive the interactive install path through the file prompter
(`factory.cli.install._FilePrompter`) and inject enrichment, 1-token completion,
and judge-canary seams.  No test opens a real socket.

Evidence rule (constitution VIII): every runtime claim below is pasted verbatim
from a run.
"""

from __future__ import annotations

import dataclasses
import io
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest

import factory.cli.init as init_module
import factory.cli.install as install_module
import factory.cli.main as main_module
import factory.config as config_module
from factory.cli.errors import OperatorError
from factory.cli.install import _FilePrompter
from factory.config import Persona, WriteScope
from factory.controlplane.canary.probe import CanaryResult
from factory.controlplane.config import load_controlplane_config
from factory.controlplane.verify import gather_gateway_aliases
from factory.discovery.llm_enrichment import EnrichmentRecord
from factory.discovery.proposal import PERSONA_REQUIREMENTS, ProposedMapping
from factory.usage.litellm_client import LiteLLMClient

# ---------------------------------------------------------------------------
# Verify-stubbing helper (used by tests that need a passing in-run verify)
# ---------------------------------------------------------------------------


def _stub_verify_for_passing_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub the host/forge/temporal/LLM verify probes so the in-run verify
    reports the LLM registry as configured without touching real services.
    """
    import factory.controlplane.verify as verify_module

    async def _stub_host_probe(_self: object, _config: object) -> object:
        from factory.controlplane.verify import HostItem, HostSnapshot

        return HostSnapshot(
            items=(
                HostItem(name="bwrap", present=True, usable=True, purpose="sandbox", detail="ok"),
                HostItem(name="git", present=True, usable=True, purpose="version control", detail="ok"),
                HostItem(name="gh", present=True, usable=True, purpose="forge", detail="ok"),
            ),
            detail="stubbed host prerequisites are present",
        )

    async def _stub_forge_probe(_self: object, _config: object) -> object:
        from factory.mergequeue.gh import FORGE_CAPABLE, ForgeCapability

        return ForgeCapability(
            condition=FORGE_CAPABLE,
            binary="gh",
            version="stubbed",
            command=("gh", "pr", "view", "--json"),
            fields=("number", "state"),
            undeclared=(),
            detail="stubbed forge capability is present",
        )

    async def _stub_temporal_probe(_self: object, _config: object) -> object:
        from factory.controlplane.verify import TemporalSnapshot

        return TemporalSnapshot(
            address="127.0.0.1:7233",
            namespace="ergane",
            namespace_exists=True,
            detail="stubbed temporal namespace exists",
        )

    async def _stub_llm_gather(_self: object, _config: object) -> object:
        from factory.controlplane.verify import LLMAliasResult, LLMSnapshot

        registry = config_module.load_personas()
        aliases: set[str] = set()
        for p in registry.values():
            if p.routes_through_gateway:
                if p.model:
                    aliases.add(p.model)
                if p.fallback:
                    aliases.add(p.fallback)
        results = [
            LLMAliasResult(
                alias=a,
                model=a,
                completed=True,
                persona_names=("stubbed",),
                detail=f"stubbed 1-token completion for {a}",
            )
            for a in sorted(aliases)
        ]
        return LLMSnapshot(
            aliases=tuple(sorted(aliases)),
            persona_by_alias={a: ("stubbed",) for a in aliases},
            results=tuple(results),
            detail=f"stubbed LLM probe passed for {len(results)} aliases",
        )

    monkeypatch.setattr(verify_module.HostProbe, "gather", _stub_host_probe)
    monkeypatch.setattr(verify_module.ForgeCapabilityProbe, "gather", _stub_forge_probe)
    monkeypatch.setattr(verify_module.TemporalProbe, "gather", _stub_temporal_probe)
    monkeypatch.setattr(verify_module.LLMProbe, "gather", _stub_llm_gather)


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------


@dataclass
class Run:
    """One captured CLI invocation."""

    code: int
    stdout: str
    stderr: str


def _invoke(argv: list[str]) -> Run:
    """Run `main(argv)` capturing stdout/stderr."""
    old_stdout, old_stderr = sys.stdout, sys.stderr
    buf_out, buf_err = io.StringIO(), io.StringIO()
    try:
        sys.stdout, sys.stderr = buf_out, buf_err
        try:
            code = main_module.main(argv)
        except SystemExit as exit_request:
            code = 0 if exit_request.code is None else int(exit_request.code)
    finally:
        sys.stdout, sys.stderr = old_stdout, old_stderr
    return Run(code, buf_out.getvalue(), buf_err.getvalue())


@pytest.fixture
def config_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The control-plane config path for this test, isolated from the host."""
    path = tmp_path / "ergane" / "config.toml"
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(path))
    monkeypatch.setenv("FACTORY_CONFIG_PATH", str(path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    _resolve_registry_to(tmp_path, monkeypatch, config_module.shipped_registry_text())
    return path


def _resolve_registry_to(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str
) -> Path:
    """Have a host with no operator registry resolve `text`; return its file.

    A file an environment variable names is the one the interview rewrites, so
    that variable must never name this checkout's own registry here.
    """
    fallback = tmp_path / "fallback" / "personas.yaml"
    fallback.parent.mkdir(exist_ok=True)
    fallback.write_text(text, encoding="utf-8")
    monkeypatch.setattr(config_module, "_resolve_default_registry_path", lambda: fallback)
    monkeypatch.delenv("ERGANE_PERSONAS_PATH", raising=False)
    monkeypatch.delenv("FACTORY_PERSONAS_PATH", raising=False)
    return fallback


@pytest.fixture
def personas_path(tmp_path: Path, config_path: Path) -> Path:
    """The operator persona registry path that install will seed and rewrite."""
    return tmp_path / "xdg" / "ergane" / "personas.yaml"


@pytest.fixture(autouse=True)
def _stub_closing_demonstration(monkeypatch: pytest.MonkeyPatch) -> None:
    """US6 is tested in its own file; keep persona tests focused on personas."""
    monkeypatch.setattr(install_module, "_closing_demonstration", lambda *_a, **_k: None)


@pytest.fixture
def interview(
    monkeypatch: pytest.MonkeyPatch,
    config_path: Path,
) -> Callable[..., tuple[Run, _FilePrompter]]:
    """Run `ergane install` with a `_FilePrompter`, returning the run and prompter."""

    def runner(
        answers: list[str],
        *argv: str,
        prompter: _FilePrompter | None = None,
    ) -> tuple[Run, _FilePrompter]:
        if prompter is None:
            prompter = _FilePrompter(list(answers))
        monkeypatch.setattr(init_module, "_prompter_factory", lambda: prompter)
        monkeypatch.delenv("TEMPORAL_ADDRESS", raising=False)
        monkeypatch.delenv("TEMPORAL_NAMESPACE", raising=False)
        return _invoke(["install", *argv]), prompter

    return runner


def _assert_only_model_and_fallback_changed(
    written_path: Path,
) -> dict[str, Persona]:
    """Load `written_path` and the shipped example and assert every persona is
    identical except for possible changes to `model` and `fallback`.

    Returns the written personas for further assertions.
    """
    import yaml

    written = config_module.load_personas(str(written_path))
    written_raw = yaml.safe_load(written_path.read_text(encoding="utf-8"))
    example_raw = yaml.safe_load(config_module.shipped_registry_text())
    assert isinstance(example_raw, dict)

    assert set(written.keys()) == set(example_raw.keys())
    for name, persona in written.items():
        example_fields = example_raw[name]
        # Compared raw-to-raw: 154-US1 (FR-002) refactors a legacy
        # `agent: subscription` into the pair ("claude-code", "subscription")
        # at load, so a loaded persona's `agent` no longer restates the file's
        # raw spelling. What this helper proves is that the *write* preserved
        # the fields it does not touch — a property of the file, not the load.
        written_fields = written_raw[name]
        comparisons = (
            ("agent", "agent", lambda v: v),
            ("skills", "skills", lambda v: tuple(v) if isinstance(v, list) else v),
            ("write_scope", "write_scope", lambda v: v),
            ("needs_worktree", "needs_worktree", lambda v: v),
            ("timeout_s", "timeout", lambda v: v),
            ("context_window", "context_window", lambda v: v),
        )
        for field, yaml_key, normalize in comparisons:
            written_val = written_fields.get(yaml_key)
            raw_val = example_fields.get(yaml_key)
            example_val = normalize(raw_val) if raw_val is not None else None
            if isinstance(written_val, list):
                written_val = tuple(written_val)
            assert written_val == example_val, (
                f"persona '{name}' field '{yaml_key}' changed: "
                f"{written_val!r} != {example_val!r}"
            )
    return written


# ---------------------------------------------------------------------------
# Fixture data
# ---------------------------------------------------------------------------

LLM_ADDRESS = "http://127.0.0.1:4001"

# Minimal answers for the non-LLM subsystems so the interview reaches the
# persona step quickly.  Telemetry/escalation are left empty where optional.
BASE_ANSWERS: list[str] = [
    "gateway",  # llm mode
    "external",  # gateway mode (external|managed)
    LLM_ADDRESS,  # llm base_url
    "ERGANE_LLM_MASTER_KEY",  # llm master_key_env
    "none",  # memory backend
    "external",  # temporal mode
    "127.0.0.1:7233",  # temporal address
    "ergane",  # temporal namespace
    "",  # temporal api key env-var name (omit)
    "false",  # temporal TLS enabled
    "",  # telemetry OTLP endpoint (omit)
    "none",  # escalation adapter
]

# Aliases the simulated gateway serves.
ALIASES = (
    "proxy/implementer-large",
    "proxy/judge-small",
    "proxy/debugger-cheap",
    "proxy/closer-fast",
    "proxy/architect-reasoner",
    "proxy/researcher-cheap",
)

# A complete set of passing enrichment records.  The judge alias is distinct
# from the implementer primary so the proposal builder prefers it.
RICH_RECORDS: tuple[EnrichmentRecord, ...] = (
    EnrichmentRecord(
        alias="proxy/implementer-large",
        tool_calling=True,
        context_window=262144,
        input_cost_per_token=1e-6,
        output_cost_per_token=2e-6,
        detail="rich fixture",
    ),
    EnrichmentRecord(
        alias="proxy/judge-small",
        structured_output=True,
        reasoning=True,
        context_window=128000,
        input_cost_per_token=5e-7,
        output_cost_per_token=1e-6,
        detail="rich fixture",
    ),
    EnrichmentRecord(
        alias="proxy/debugger-cheap",
        tool_calling=True,
        context_window=128000,
        input_cost_per_token=5e-7,
        output_cost_per_token=1e-6,
        detail="rich fixture",
    ),
    EnrichmentRecord(
        alias="proxy/closer-fast",
        tool_calling=True,
        context_window=64000,
        input_cost_per_token=1e-7,
        output_cost_per_token=2e-7,
        detail="rich fixture",
    ),
    EnrichmentRecord(
        alias="proxy/architect-reasoner",
        reasoning=True,
        context_window=200000,
        input_cost_per_token=2e-6,
        output_cost_per_token=4e-6,
        detail="rich fixture",
    ),
    EnrichmentRecord(
        alias="proxy/researcher-cheap",
        reasoning=True,
        context_window=128000,
        input_cost_per_token=5e-7,
        output_cost_per_token=1e-6,
        detail="rich fixture",
    ),
)


def _passing_enrich(
    base_url: str,
    aliases: Any,
    *,
    master_key_env: str | None = None,
    transport: Any = None,
    timeout: float = 10.0,
) -> tuple[EnrichmentRecord, ...]:
    """Enrichment seam: ignore the gateway and return the rich fixture records."""
    return RICH_RECORDS


class _RecordingProbeSeam:
    """Probe seam that records every alias probed and returns pass/fail per alias.

    `failures` controls the 1-token completion seam.  `canary_failures`
    controls the judge canary seam independently so US4-S3 can test the case
    where an alias passes the 1-token probe but fails the canary.
    """

    def __init__(
        self,
        failures: set[str] | None = None,
        canary_failures: set[str] | None = None,
    ) -> None:
        self.failures = failures or set()
        self.canary_failures = canary_failures or set()
        self.one_token_calls: list[tuple[str, dict[str, Any]]] = []
        self.canary_calls: list[str] = []

    def one_token(
        self,
        alias: str,
        base_url: str,
        master_key_env: str,
        timeout: float = 30.0,
    ) -> tuple[bool, str]:
        self.one_token_calls.append((alias, {"base_url": base_url, "master_key_env": master_key_env}))
        passed = alias not in self.failures
        return passed, f"{'passed' if passed else 'failed'} 1-token completion for {alias}"

    def canary(
        self, alias: str, base_url: str, master_key_env: str, **kwargs: Any
    ) -> CanaryResult:
        self.canary_calls.append(alias)
        passed = alias not in self.canary_failures
        return CanaryResult(
            alias=alias,
            passed=passed,
            detail=f"{'passed' if passed else 'failed'} canary for {alias}",
        )


class _RecordingFilePrompter(_FilePrompter):
    """File prompter that records every prompt/default it was asked."""

    def __init__(self, answers: list[str]) -> None:
        super().__init__(answers)
        self.prompts: list[tuple[str, str | None]] = []

    def ask(
        self, prompt: str, *, default: str | None = None, error: str | None = None
    ) -> str:
        self.prompts.append((prompt, default))
        return super().ask(prompt, default=default, error=error)


@pytest.fixture
def patched_seams(monkeypatch: pytest.MonkeyPatch) -> _RecordingProbeSeam:
    """Patch enrichment and probe seams; return the probe recorder."""
    monkeypatch.setattr(
        install_module,
        "_enrich_aliases",
        _passing_enrich,
    )
    def _fake_fetch_aliases(_base_url: str, _master_key_env: str) -> list[str]:
        return list(ALIASES)

    monkeypatch.setattr(
        install_module,
        "_fetch_aliases_from_gateway",
        _fake_fetch_aliases,
    )
    seam = _RecordingProbeSeam()
    monkeypatch.setattr(install_module, "_probe_one_token", seam.one_token)
    monkeypatch.setattr(install_module, "_probe_judge_canary", seam.canary)
    return seam


# ---------------------------------------------------------------------------
# T013 [US4-S1, FR-006, FR-007, FR-009] end-to-end all-accept
# ---------------------------------------------------------------------------


def test_all_accept_writes_registry_with_probe_passed_aliases(
    interview: Callable[..., tuple[Run, _FilePrompter]],
    personas_path: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US4-S1: all-Enter writes a registry whose every alias was probe-passed.

    The written file differs from the shipped example only in `model` and
    `fallback`.  The same run invokes verify_controlplane on it and reports
    the LLM probe as passing.
    """
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    # One empty answer per gateway persona primary (6) and fallback (6).
    # 11 base answers + 6 primary + 6 fallback + 1 subscription = 24.
    answers = list(BASE_ANSWERS) + [""] * 13

    # Stub the post-write verify probes so the same run reports [PASS] llm:.
    _stub_verify_for_passing_llm(monkeypatch)

    result, prompter = interview(answers)

    # The interview consumed every planned answer.
    assert prompter._index == len(answers)

    # The registry was written, parses, and preserves every field except
    # model/fallback.
    assert personas_path.exists()
    personas = _assert_only_model_and_fallback_changed(personas_path)

    # Every gateway persona was mapped to a real alias and probed.
    gateway_models = {
        name: personas[name].model
        for name in ("implementer", "judge", "debugger", "closer", "architect", "researcher")
    }
    for name, alias in gateway_models.items():
        assert alias is not None, f"{name} has no model"
        assert alias in ALIASES, f"{name} model {alias!r} not from candidate list"
        assert not alias.startswith("example/"), f"{name} still has example alias"

    # Every chosen primary and fallback alias was 1-token probed; fallbacks may
    # introduce additional aliases.
    chosen_aliases = set(gateway_models.values())
    probed = {call[0] for call in patched_seams.one_token_calls}
    assert probed.issuperset(chosen_aliases)
    assert all(alias in ALIASES for alias in probed)

    # The judge alias got the canary.
    assert patched_seams.canary_calls == [gateway_models["judge"]]

    # stdout names the file that was written and summarises each persona.
    assert f"wrote {personas_path}" in result.stdout
    for name in ("implementer", "judge", "debugger", "closer", "architect", "researcher", "opus-closer"):
        model = personas[name].model
        fallback = personas[name].fallback
        assert f"  {name}: model={model}, fallback={fallback}" in result.stdout

    # Verify ran in the same install invocation and reported the LLM probe passing.
    assert "verifying the control plane..." in result.stdout
    assert "[PASS] llm:" in result.stdout


# ---------------------------------------------------------------------------
# T014 [US4-S2, FR-007] a failing probe drops the alias and re-proposes
# ---------------------------------------------------------------------------


def test_failing_probe_reproposes_and_drops_failed_alias(
    interview: Callable[..., tuple[Run, _FilePrompter]],
    personas_path: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US4-S2: a probe failure removes the alias from candidates, re-ranks, re-asks.

    The failed alias is not written.
    """
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    patched_seams.failures = {"proxy/implementer-large"}

    # 11 base answers + 6 primary + 1 re-pick + 6 fallback + 1 subscription = 25.
    answers = list(BASE_ANSWERS) + [""] * 6 + ["proxy/debugger-cheap"] + [""] * 7

    result, prompter = interview(answers)

    assert personas_path.exists()
    personas = config_module.load_personas(str(personas_path))

    # The implementer primary moved to the next classified tool-calling alias.
    # (debugger/coder/closer all tie on cost, so the replacement is the first
    # remaining tool-caller in ALIASES order.)
    assert personas["implementer"].model in ("proxy/debugger-cheap", "proxy/closer-fast")
    # The failed alias was never written for any persona.
    for persona in personas.values():
        assert persona.model != "proxy/implementer-large"
        assert persona.fallback != "proxy/implementer-large"

    # The failing alias was probed (and failed), then the replacement was probed
    # at primary time; the replacement may also appear in fallback probes.
    implementer_sequence = [
        alias for alias, _ in patched_seams.one_token_calls if alias in ("proxy/implementer-large", "proxy/debugger-cheap")
    ]
    assert implementer_sequence[:2] == ["proxy/implementer-large", "proxy/debugger-cheap"]


# ---------------------------------------------------------------------------
# T015 [US4-S3, FR-008] unsatisfiable judge fails loudly, leaving example intact
# ---------------------------------------------------------------------------


def test_unsatisfiable_judge_exits_nonzero_and_preserves_seeded_example(
    interview: Callable[..., tuple[Run, _FilePrompter]],
    personas_path: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US4-S3: the judge alias passes the 1-token probe but fails the canary.

    Install exits nonzero naming the judge, the requirement and every alias
    tried, and the on-disk registry stays the seeded example byte-for-byte.
    """
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    # 1-token passes for every alias; only the judge alias fails the canary.
    patched_seams.canary_failures = {"proxy/judge-small"}

    # 11 base answers + 6 primary + 6 fallback + 1 subscription = 24.
    answers = list(BASE_ANSWERS) + [""] * 13

    result, _ = interview(answers)

    assert result.code != 0
    output = result.stderr.lower() + result.stdout.lower()
    assert "judge" in output
    assert (
        "structured output" in output or "structured-output" in output
    ), "error must name the judge requirement"
    for alias in ALIASES:
        assert alias in output, f"error must name every alias tried, missing {alias!r}"

    # The judge canary was actually invoked for the chosen judge alias.
    assert patched_seams.canary_calls == ["proxy/judge-small"]

    # Seeded example is unchanged.
    example_text = config_module.shipped_registry_text()
    assert personas_path.read_text(encoding="utf-8") == example_text


# ---------------------------------------------------------------------------
# T016 [US4-S4, FR-006] blanket-accept exemption for judge and fallbacks
# ---------------------------------------------------------------------------


def test_all_enter_still_asks_judge_and_every_fallback(
    interview: Callable[..., tuple[Run, _FilePrompter]],
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US4-S4: even with an all-Enter answer file, the judge primary and every
    fallback are explicitly asked; none are defaulted through by a blanket
    accept mechanism."""
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    # 11 base answers + 6 primary + 6 fallback + 1 subscription = 24.
    answers = list(BASE_ANSWERS) + [""] * 13

    prompter = _RecordingFilePrompter(list(answers))
    result, _ = interview(answers, prompter=prompter)

    # The interview consumed every planned answer, one per recorded prompt.
    assert prompter._index == len(answers)
    assert prompter._index == len(prompter.prompts)

    # The judge primary prompt was explicitly presented (it is the only
    # primary line that requires confirmation and is exempt from blanket accept).
    judge_primary_prompts = [
        (p, d) for p, d in prompter.prompts if "judge primary" in p.lower()
    ]
    assert len(judge_primary_prompts) == 1, "judge primary must be asked exactly once"

    # Every gateway persona had its fallback explicitly presented with a default.
    for name in PERSONA_REQUIREMENTS:
        fallback_prompts = [
            (p, d)
            for p, d in prompter.prompts
            if p.lower().startswith(f"{name} fallback")
        ]
        assert len(fallback_prompts) == 1, f"{name} fallback must be asked exactly once"
        assert fallback_prompts[0][1] is not None, f"{name} fallback must have a default"


# ---------------------------------------------------------------------------
# T017 [US4-S5, FR-009] subscription persona confirmed, not probed
# ---------------------------------------------------------------------------


def test_subscription_persona_is_confirmed_not_probed(
    interview: Callable[..., tuple[Run, _FilePrompter]],
    personas_path: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """US4-S5: the subscription persona is confirmed with its CLI-side model name
    shown, and no gateway probe is issued for it."""
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    # 11 base answers + 6 primary + 6 fallback + 1 subscription = 24.
    answers = list(BASE_ANSWERS) + [""] * 13

    result, _ = interview(answers)

    assert personas_path.exists()
    personas = config_module.load_personas(str(personas_path))
    subscription = personas.get("opus-closer")
    assert subscription is not None
    # 154-US1 (FR-002): the manifest keeps the operator's legacy
    # `agent: subscription` spelling; the load derives the pair, and the
    # route field is what "subscription-routed" reads as now.
    assert subscription.route == config_module.ROUTE_SUBSCRIPTION
    assert subscription.model == "claude-opus-5"

    # No gateway probe ran for the subscription model name.
    probed_aliases = {call[0] for call in patched_seams.one_token_calls}
    assert "claude-opus-5" not in probed_aliases

    # The transcript names the CLI-side model.
    assert "claude-opus-5" in result.stdout


# ---------------------------------------------------------------------------
# T018 [US4, FR-010] non-interactive and from-file keep today's contract
# ---------------------------------------------------------------------------


def test_non_interactive_seeds_example_and_reports_unconfigured(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FR-010: --non-interactive seeds the example registry and verify reports
    the registry as unconfigured."""
    config = tmp_path / "ergane" / "config.toml"
    monkeypatch.setenv("ERGANE_CONFIG_PATH", str(config))
    monkeypatch.setenv("FACTORY_CONFIG_PATH", str(config))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    # Verify must read the registry this install seeds, not the suite's default.
    _resolve_registry_to(tmp_path, monkeypatch, config_module.shipped_registry_text())
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    result = _invoke(["install", "--non-interactive"])

    personas_path = tmp_path / "xdg" / "ergane" / "personas.yaml"
    assert personas_path.exists()
    assert personas_path.read_text(encoding="utf-8") == config_module.shipped_registry_text()
    assert "unconfigured" in result.stdout.lower() or "example/" in result.stdout
    # The command exits nonzero because verify reports the example registry.
    assert result.code != 0


# ---------------------------------------------------------------------------
# A registry that routes some or all of its personas to a subscription
# ---------------------------------------------------------------------------

_DOCUMENT = {
    "llm": {
        "mode": "gateway",
        "base_url": LLM_ADDRESS,
        "master_key_env": "ERGANE_LLM_MASTER_KEY",
    }
}


def _registry_file(tmp_path: Path, *subscription: str) -> Path:
    """The shipped example with the named personas routed to a subscription."""
    import yaml

    registry = yaml.safe_load(config_module.shipped_registry_text())
    for name in subscription:
        registry[name].update(
            {"route": "subscription", "model": f"cli-{name}", "fallback": None}
        )
    if "judge" in subscription:
        registry["judge"].update(
            {
                "reasoning_effort": "high",
                "timeout": 600,
                "write_scope": "read",
                "needs_worktree": False,
            }
        )
    path = tmp_path / "operator-personas.yaml"
    path.write_text(yaml.safe_dump(registry, sort_keys=False), encoding="utf-8")
    return path


def test_subscription_personas_are_confirmed_and_never_offered_a_gateway_alias(
    tmp_path: Path, patched_seams: _RecordingProbeSeam, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The interview walked a fixed list of six and crashed on the first that the
    gateway does not serve."""
    registry = _registry_file(tmp_path, "implementer", "judge")
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    prompter = _RecordingFilePrompter([""] * 20)

    install_module._interview_personas(prompter, _DOCUMENT, registry)

    written = config_module.load_personas(str(registry))
    for name in ("implementer", "judge"):
        assert written[name].route == config_module.ROUTE_SUBSCRIPTION
        assert (written[name].model, written[name].fallback) == (f"cli-{name}", None)
        asked = [prompt for prompt, _default in prompter.prompts if prompt.startswith(name)]
        assert len(asked) == 1 and "subscription" in asked[0]
    assert patched_seams.canary_calls == []
    assert not {alias for alias, _ in patched_seams.one_token_calls} - set(ALIASES)
    for name in ("debugger", "closer", "architect", "researcher"):
        assert written[name].model in ALIASES


def _checkout_registry(tmp_path: Path) -> Path:
    """A copy of this repository's own registry, which names a persona of its own."""
    path = tmp_path / "operator-personas.yaml"
    path.write_text(Path(__file__).parents[1].joinpath("personas.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    assert "canary-implementer" in config_module.load_personas(str(path))
    return path


def test_a_registry_with_its_own_gateway_persona_ends_on_served_aliases_only(
    tmp_path: Path, patched_seams: _RecordingProbeSeam, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The persona was never asked about, so its old alias stayed in the file and
    `install --verify` failed on it after every re-run."""
    registry = _checkout_registry(tmp_path)
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    prompter = _RecordingFilePrompter([""] * 40)

    install_module._interview_personas(prompter, _DOCUMENT, registry)

    written = config_module.load_personas(str(registry))
    assert set(gather_gateway_aliases(written)) <= set(ALIASES)
    own = written["canary-implementer"]
    assert (own.model, own.fallback) == (written["implementer"].model, None)
    asked = [p for p, _default in prompter.prompts if p.startswith("canary-implementer")]
    assert len(asked) == 1 and "this registry's own persona" in asked[0]


def test_its_own_persona_keeps_an_alias_this_gateway_serves(
    tmp_path: Path, patched_seams: _RecordingProbeSeam, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = _checkout_registry(tmp_path)
    kept = ALIASES[-1]
    registry.write_text(
        install_module._update_persona_lines(
            registry.read_text(encoding="utf-8"),
            {"canary-implementer": {"model": kept, "fallback": ALIASES[0]}},
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")

    install_module._interview_personas(
        _RecordingFilePrompter([""] * 40), _DOCUMENT, registry
    )

    own = config_module.load_personas(str(registry))["canary-implementer"]
    assert (own.model, own.fallback) == (kept, ALIASES[0])


def test_a_registry_with_no_gateway_persona_asks_the_gateway_for_nothing(
    tmp_path: Path, patched_seams: _RecordingProbeSeam, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = _registry_file(tmp_path, *PERSONA_REQUIREMENTS)

    def _unasked(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("the gateway was asked about aliases no persona names")

    monkeypatch.setattr(install_module, "_fetch_aliases_from_gateway", _unasked)
    monkeypatch.setattr(install_module, "_enrich_aliases", _unasked)
    prompter = _RecordingFilePrompter([""] * 20)

    install_module._interview_personas(prompter, _DOCUMENT, registry)

    assert patched_seams.one_token_calls == []
    assert all("subscription" in prompt for prompt, _default in prompter.prompts)
    written = config_module.load_personas(str(registry))
    assert written["judge"].model == "cli-judge"


# ---------------------------------------------------------------------------
# A gateway that will not answer: the interview says so and stops
# ---------------------------------------------------------------------------


class _DeadGatewaySeam(_RecordingProbeSeam):
    """Every alias fails the same way, as it does when the upstream is down."""

    def one_token(self, alias: str, *_args: Any, **_kwargs: Any) -> tuple[bool, str]:
        self.one_token_calls.append((alias, {}))
        return False, f"upstream refused {alias}"


@pytest.fixture
def example_registry(tmp_path: Path) -> Path:
    path = tmp_path / "operator-personas.yaml"
    path.write_text(config_module.shipped_registry_text(), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("answers", "asked", "blamed"),
    [
        ([""] * 40, 3, True),
        (["", "proxy/typed-by-hand", "   "] * 14, 4, True),
        (["proxy/typed-by-hand"] * 40, 3, False),
        ([f"proxy/typed-{n}" for n in range(40)], 3, False),
    ],
    ids=["accepts-every-offer", "mixed", "repeats-one-answer", "types-unlisted-names"],
)
def test_an_interview_no_alias_passes_ends_and_names_the_gateway(
    answers: list[str],
    asked: int,
    blamed: bool,
    example_registry: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It asked again for ever, dropping one alias at a time."""
    seam = _DeadGatewaySeam()
    monkeypatch.setattr(install_module, "_probe_one_token", seam.one_token)
    prompter = _RecordingFilePrompter(answers)
    before = example_registry.read_bytes()

    with pytest.raises(OperatorError) as refusal:
        install_module._interview_personas(prompter, _DOCUMENT, example_registry)

    said = str(refusal.value)
    assert len(prompter.prompts) == asked
    assert LLM_ADDRESS in said
    assert ("likely cause" in said) is blamed
    # What was never tried is offered to the operator, not written off.
    assert all((alias in said) for alias in ALIASES)
    for alias, _ in seam.one_token_calls:
        assert f"upstream refused {alias}" in said
    assert example_registry.read_bytes() == before


def test_a_working_alias_behind_several_dead_ones_is_reached(
    example_registry: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Three dead aliases ended it with the working ones untried, and the next
    run offered the same three first."""
    listed = [f"proxy/model-{n}" for n in range(6)]
    capable = tuple(
        dataclasses.replace(
            RICH_RECORDS[0], alias=alias, structured_output=True, reasoning=True
        )
        for alias in listed
    )
    monkeypatch.setattr(install_module, "_enrich_aliases", lambda *_a, **_k: capable)
    tried: list[str] = []

    def _first_three_are_dead(alias: str, *_args: Any, **_kwargs: Any) -> tuple[bool, str]:
        if alias not in tried:
            tried.append(alias)
        dead = alias in tried[:3]
        return not dead, "upstream refused" if dead else "answered"

    monkeypatch.setattr(install_module, "_probe_one_token", _first_three_are_dead)

    install_module._interview_personas(
        _RecordingFilePrompter([""] * 40), _DOCUMENT, example_registry
    )

    written = config_module.load_personas(example_registry)
    assert written["implementer"].model in set(listed) - set(tried[:3])
    assert written["judge"].model in set(listed) - set(tried[:3])


def test_an_empty_answer_with_nothing_offered_is_never_sent_to_the_gateway(
    example_registry: Path,
    patched_seams: _RecordingProbeSeam,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unclassified = tuple(EnrichmentRecord(alias=a, unclassified=True) for a in ALIASES)
    monkeypatch.setattr(install_module, "_enrich_aliases", lambda *_a, **_k: unclassified)
    prompter = _RecordingFilePrompter([""] * 40)

    with pytest.raises(OperatorError):
        install_module._interview_personas(prompter, _DOCUMENT, example_registry)

    assert len(prompter.prompts) == 3
    assert patched_seams.one_token_calls == []


def test_one_bad_alias_does_not_blame_a_gateway_that_answered(
    example_registry: Path,
    patched_seams: _RecordingProbeSeam,
) -> None:
    patched_seams.canary_failures = {"proxy/judge-small"}

    with pytest.raises(OperatorError) as refusal:
        install_module._interview_personas(
            _RecordingFilePrompter([""] * 40), _DOCUMENT, example_registry
        )

    said = str(refusal.value)
    assert "failed canary for proxy/judge-small" in said
    assert "likely cause" not in said


def _listing(handler: Callable[[httpx.Request], httpx.Response], monkeypatch: pytest.MonkeyPatch) -> None:
    """Put the real client, over a mock transport, behind the interview."""
    monkeypatch.setattr(
        install_module,
        "LiteLLMClient",
        lambda **kwargs: LiteLLMClient(transport=httpx.MockTransport(handler), **kwargs),
    )


def test_an_unset_key_variable_is_named_rather_than_read_as_no_aliases(
    example_registry: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ERGANE_LLM_MASTER_KEY", raising=False)

    with pytest.raises(OperatorError) as refusal:
        install_module._interview_personas(
            _RecordingFilePrompter([]), _DOCUMENT, example_registry
        )

    assert "ERGANE_LLM_MASTER_KEY is not set" in str(refusal.value)
    assert "cannot be satisfied" not in str(refusal.value)


@pytest.mark.parametrize(
    ("answer", "said"),
    [
        (httpx.Response(401, json={"error": {"message": "invalid admin key"}}), "invalid admin key"),
        (httpx.Response(200, json={"data": []}), "lists no model aliases"),
    ],
    ids=["refused", "empty"],
)
def test_a_gateway_that_lists_nothing_is_the_refusal(
    answer: httpx.Response,
    said: str,
    example_registry: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    _listing(lambda _request: httpx.Response(answer.status_code, content=answer.content), monkeypatch)

    with pytest.raises(OperatorError) as refusal:
        install_module._interview_personas(
            _RecordingFilePrompter([]), _DOCUMENT, example_registry
        )

    assert said in str(refusal.value)
    assert LLM_ADDRESS in str(refusal.value)
    assert "sk-fake-master" not in str(refusal.value)


def test_the_alias_probe_passes_on_the_real_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """The client had no completion method, so no alias could ever pass."""
    monkeypatch.setenv("ERGANE_LLM_MASTER_KEY", "sk-fake-master")
    paths: list[str] = []

    def _gateway(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.path)
        return httpx.Response(
            200,
            json={
                "/key/generate": {"key": "sk-minted"},
                "/key/info": {"info": {"models": ["an-alias"]}},
                "/chat/completions": {"choices": [{"message": {"content": "."}}]},
                "/key/delete": {"deleted_keys": ["sk-minted"]},
            }[request.url.path],
        )

    _listing(_gateway, monkeypatch)

    passed, detail = install_module._default_probe_one_token(
        "an-alias", LLM_ADDRESS, "ERGANE_LLM_MASTER_KEY"
    )

    assert passed is True, detail
    assert paths == ["/key/generate", "/key/info", "/chat/completions", "/key/delete"]


def test_direct_mode_has_no_gateway_to_ask_and_says_so(
    example_registry: Path,
    patched_seams: _RecordingProbeSeam,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """It raised `KeyError` after the control-plane config was already written."""
    direct = {"llm": {"mode": "direct", "base_url": LLM_ADDRESS, "api_key_env": "A_KEY"}}
    prompter = _RecordingFilePrompter([])
    before = example_registry.read_bytes()

    install_module._interview_personas(prompter, direct, example_registry)

    assert prompter.prompts == []
    assert patched_seams.one_token_calls == []
    assert example_registry.read_bytes() == before
    out = capsys.readouterr().out
    assert "direct" in out and str(example_registry) in out


# ---------------------------------------------------------------------------
# Seeding a registry must not change which models a working host resolves
# ---------------------------------------------------------------------------

#: What a host built by hand resolves: no operator file, and real aliases.
_WORKING_REGISTRY = config_module.shipped_registry_text().replace("example/", "working/")

_ANSWER_FILE = f"""\
version = 1

[llm]
mode = "gateway"
base_url = "{LLM_ADDRESS}"
master_key_env = "ERGANE_LLM_MASTER_KEY"

[memory]
backend = "none"

[temporal]
mode = "external"
address = "127.0.0.1:1"
namespace = "ergane"

[telemetry]

[escalation]
adapter = "none"
"""


@pytest.fixture
def no_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install_module, "verify_controlplane", lambda *_a, **_k: ((), 0))


@pytest.mark.parametrize("how", ["--from-file", "--non-interactive"])
def test_a_flag_driven_install_keeps_the_registry_that_already_works(
    how: str,
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    no_verify: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """It wrote the shipped placeholders above it, and every persona moved to one."""
    working = _resolve_registry_to(tmp_path, monkeypatch, _WORKING_REGISTRY)
    before = config_module.load_personas()
    argv = ["install", how]
    if how == "--from-file":
        answers = tmp_path / "answers.toml"
        answers.write_text(_ANSWER_FILE, encoding="utf-8")
        argv.append(str(answers))

    result = _invoke(argv)

    assert result.code == 0, result.stderr
    assert config_module.load_personas() == before
    assert not personas_path.exists()
    assert f"left existing {working} (already configured)" in result.stdout


def test_an_interview_abandoned_at_the_first_question_changes_no_registry(
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _resolve_registry_to(tmp_path, monkeypatch, _WORKING_REGISTRY)
    before = config_module.load_personas()

    class _Leaves:
        def ask(self, *_a: Any, **_k: Any) -> str:
            raise KeyboardInterrupt

    monkeypatch.setattr(init_module, "_prompter_factory", _Leaves)
    result = _invoke(["install"])

    assert result.code != 0
    assert config_module.load_personas() == before
    assert not personas_path.exists()


@pytest.fixture
def offered_registry(monkeypatch: pytest.MonkeyPatch, no_verify: None) -> list[tuple[Path, str]]:
    """Each registry handed to the persona interview: its path, and its text then."""
    seen: list[tuple[Path, str]] = []
    monkeypatch.setattr(
        install_module,
        "_interview_personas",
        lambda _p, _d, path: seen.append((path, path.read_text(encoding="utf-8"))),
    )
    return seen


def _install_interactively(monkeypatch: pytest.MonkeyPatch) -> Run:
    prompter = _FilePrompter(
        [
            "gateway",
            "external",
            LLM_ADDRESS,
            "ERGANE_LLM_MASTER_KEY",
            "none",  # memory backend
            "external",
            "127.0.0.1:1",
            "ergane",
            "-",  # temporal API key variable, cleared
            "false",
            "",  # telemetry endpoint
            "none",  # escalation adapter
        ]
    )
    monkeypatch.setattr(init_module, "_prompter_factory", lambda: prompter)
    return _invoke(["install", "--engine", "none"])


def test_the_interview_starts_from_the_registry_that_already_works(
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    offered_registry: list[tuple[Path, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    working = _resolve_registry_to(tmp_path, monkeypatch, _WORKING_REGISTRY)

    result = _install_interactively(monkeypatch)

    assert result.code == 0, result.stderr
    assert offered_registry == [(personas_path, _WORKING_REGISTRY)]
    assert (
        f"wrote {personas_path}, copied from {working}; it now overrides {working}"
        in result.stdout
    )


@pytest.mark.parametrize("for_interview", [False, True])
@pytest.mark.parametrize("operators_own", [False, True], ids=["fallback", "operators-own"])
def test_a_registry_with_a_mistake_in_it_is_not_hidden_behind_the_example(
    for_interview: bool,
    operators_own: bool,
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Written over a file that does not load today, the example would still be
    the one in force after the operator repaired it."""
    working = config_module.shipped_registry_text().replace("example/", "working/")
    mistaken = working + "\nimplementer: [\n"
    broken = _resolve_registry_to(tmp_path, monkeypatch, mistaken)
    if operators_own:
        broken = personas_path
        broken.parent.mkdir(parents=True)
        broken.write_text(mistaken, encoding="utf-8")

    if for_interview:
        with pytest.raises(OperatorError) as refusal:
            install_module._seed_personas_registry(for_interview=True)
        said = str(refusal.value)
    else:
        path, said = install_module._seed_personas_registry(for_interview=False)
        assert path == broken

    assert str(broken) in said
    assert "malformed" in said, "the loader's own reason"
    assert broken.read_text(encoding="utf-8") == mistaken
    assert operators_own or not personas_path.exists()

    broken.write_text(working, encoding="utf-8")
    assert config_module.load_personas() == config_module.load_personas(broken)


def test_a_host_with_no_working_registry_is_told_the_example_now_overrides(
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    offered_registry: list[tuple[Path, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    packaged = config_module.resolve_default_registry_path()

    result = _install_interactively(monkeypatch)

    assert offered_registry == [(personas_path, config_module.shipped_registry_text())]
    [line] = [n for n in result.stdout.splitlines() if n.startswith(f"wrote {personas_path}")]
    assert "placeholder" in line and f"overrides {packaged}" in line


@pytest.mark.parametrize("name", ["ERGANE_PERSONAS_PATH", "FACTORY_PERSONAS_PATH"])
@pytest.mark.parametrize("exists", [True, False])
def test_the_interview_edits_the_registry_the_environment_names(
    name: str,
    exists: bool,
    tmp_path: Path,
    config_path: Path,
    personas_path: Path,
    offered_registry: list[tuple[Path, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The file in the config folder is one no command reads while this is set."""
    named = tmp_path / "elsewhere" / "personas.yaml"
    if exists:
        named.parent.mkdir()
        named.write_text(_WORKING_REGISTRY, encoding="utf-8")
    monkeypatch.setenv(name, str(named))

    result = _install_interactively(monkeypatch)

    assert result.code == 0, result.stderr
    text = _WORKING_REGISTRY if exists else config_module.shipped_registry_text()
    assert offered_registry == [(named, text)]
    assert not personas_path.exists()
