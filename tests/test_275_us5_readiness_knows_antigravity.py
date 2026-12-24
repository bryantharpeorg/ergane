"""Readiness knows Antigravity is installed and logged in (275-US5, D-089).

A builder on the `antigravity` runner needs three things from the worker host:
the `agy` binary, new enough for headless use; a login, which only a live
`agy usage` can confirm; and `xdg-dbus-proxy`, which carries the keyring into
the sandbox. Before this story readiness knew the runner by its own name, so it
looked for an executable called `antigravity` and never asked whether `agy`
was logged in. An expired login then surfaced inside the attempt, after it was
charged.

These tests run the limits reader against recorded `agy usage` output through a
stand-in executable (trap 14: no real `agy`, bus or keyring in CI), and freeze
and check builder requirements for graphs with and without an Antigravity node.
No test here spells a word the reason redaction would hide, because a check
that names a refusal must survive into the receipt.
"""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from factory.config import ANTIGRAVITY_AGENT, ANTIGRAVITY_BUS_PROXY, ANTIGRAVITY_EXECUTABLE
from factory.supervision import antigravity, readiness_receipt, worker_readiness

ADVICE = "run `agy` once interactively on the worker host to log in"

#: Recorded from the operator's probe of `agy usage --output-format json` on
#: 2026-12-06 (D-089), with the two other models' buckets left in.
RECORDED_ENVELOPE = {
    "status": "SUCCESS",
    "command": {
        "data": {
            "groups": [
                {
                    "id": "Gemini Models",
                    "buckets": [
                        {
                            "id": "gemini-weekly",
                            "window": "weekly",
                            "remaining_fraction": 0.98,
                            "reset_time": "2026-12-13T10:00:00Z",
                        },
                        {
                            "id": "gemini-5h",
                            "window": "5h",
                            "remaining_fraction": 0.5,
                            "reset_time": "2026-12-06T14:30:00Z",
                        },
                    ],
                },
                {
                    "id": "Claude and GPT models",
                    "buckets": [
                        {
                            "id": "3p-weekly",
                            "window": "weekly",
                            "remaining_fraction": 0.1,
                            "reset_time": "2026-12-13T10:00:00Z",
                        },
                        {"id": "3p-5h", "window": "5h", "remaining_fraction": 0.0},
                    ],
                },
            ]
        }
    },
}

STUB = """#!{python}
import json, os, sys, time
with open(os.environ["STUB_AGY_ARGV"], "a") as sink:
    sink.write(json.dumps(sys.argv[1:]) + "\\n")
control = json.loads(os.environ["STUB_AGY_CONTROL"])
sys.stdout.write(control.get("stdout", ""))
sys.stderr.write(control.get("stderr", ""))
time.sleep(control.get("sleep_s", 0))
sys.exit(control.get("exit", 0))
"""


def _stub(tmp_path: Path, **control: Any) -> tuple[str, dict[str, str]]:
    """Write one stand-in `agy` into `tmp_path` and return it with its env."""
    executable = tmp_path / "stub-agy"
    executable.write_text(STUB.format(python=sys.executable), encoding="utf-8")
    executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    env = {
        "STUB_AGY_ARGV": str(tmp_path / "argv.log"),
        "STUB_AGY_CONTROL": json.dumps(control),
    }
    return str(executable), env


def _argv_seen(tmp_path: Path) -> list[list[str]]:
    return [json.loads(line) for line in (tmp_path / "argv.log").read_text().splitlines()]


def _envelope(status: str) -> str:
    return json.dumps({**RECORDED_ENVELOPE, "status": status})


# US5-S1: the Gemini buckets of a SUCCESS envelope -----------------------------


def test_a_success_envelope_keeps_each_gemini_bucket_and_ignores_the_other_groups() -> None:
    limits = antigravity.parse_antigravity_limits(json.dumps(RECORDED_ENVELOPE))

    assert limits.refusal == ""
    assert limits.buckets == (
        antigravity.LimitBucket(
            id="gemini-weekly",
            window="weekly",
            remaining_fraction=0.98,
            reset_time="2026-12-13T10:00:00Z",
        ),
        antigravity.LimitBucket(
            id="gemini-5h",
            window="5h",
            remaining_fraction=0.5,
            reset_time="2026-12-06T14:30:00Z",
        ),
    )


def test_the_reader_runs_agy_usage_as_json_and_parses_its_stdout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    executable, control = _stub(tmp_path, stdout=json.dumps(RECORDED_ENVELOPE) + "\n")
    monkeypatch.setenv("STUB_AGY_ARGV", control["STUB_AGY_ARGV"])
    monkeypatch.setenv("STUB_AGY_CONTROL", control["STUB_AGY_CONTROL"])

    limits = antigravity.read_antigravity_limits(executable=executable)

    assert _argv_seen(tmp_path) == [["usage", "--output-format", "json"]]
    assert [bucket.id for bucket in limits.buckets] == ["gemini-weekly", "gemini-5h"]
    assert limits.refusal == ""


def test_every_field_has_a_default() -> None:
    assert antigravity.LimitBucket() == antigravity.LimitBucket("", "", 0.0, "")
    assert antigravity.AntigravityLimits() == antigravity.AntigravityLimits((), "")
    assert antigravity.used_up_bucket(antigravity.AntigravityLimits()) is None


def test_a_used_up_bucket_is_the_first_at_or_below_zero() -> None:
    limits = antigravity.parse_antigravity_limits(json.dumps(RECORDED_ENVELOPE))
    assert antigravity.used_up_bucket(limits) is None

    empty = antigravity.AntigravityLimits(
        buckets=(
            antigravity.LimitBucket(id="gemini-weekly", remaining_fraction=0.4),
            antigravity.LimitBucket(id="gemini-5h", remaining_fraction=0.0),
            antigravity.LimitBucket(id="later", remaining_fraction=-0.2),
        )
    )
    used = antigravity.used_up_bucket(empty)
    assert used is not None and used.id == "gemini-5h"


# US5-S2: anything else is a refusal that names what was seen ------------------


@pytest.mark.parametrize(
    "text, seen",
    [
        (_envelope("ERROR"), "'ERROR'"),
        ("<html>sign in to continue</html>", "no JSON"),
        ('["a", "list"]', "no JSON object"),
    ],
)
def test_a_bad_envelope_is_a_refusal_with_the_login_advice(text: str, seen: str) -> None:
    limits = antigravity.parse_antigravity_limits(text)

    assert limits.buckets == ()
    assert ADVICE in limits.refusal, limits.refusal
    assert seen in limits.refusal, limits.refusal


@pytest.mark.parametrize(
    "control, seen",
    [
        ({"stdout": "usage: unknown flag\n", "exit": 3}, "exited 3"),
        ({"sleep_s": 2.0}, "within 0.3 seconds"),
    ],
)
def test_a_failed_or_silent_agy_is_a_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, control: dict[str, Any], seen: str
) -> None:
    executable, env = _stub(tmp_path, **control)
    monkeypatch.setenv("STUB_AGY_ARGV", env["STUB_AGY_ARGV"])
    monkeypatch.setenv("STUB_AGY_CONTROL", env["STUB_AGY_CONTROL"])

    limits = antigravity.read_antigravity_limits(executable=executable, timeout_s=0.3)

    assert limits.buckets == ()
    assert ADVICE in limits.refusal, limits.refusal
    assert seen in limits.refusal, limits.refusal


def test_a_missing_agy_is_a_refusal(tmp_path: Path) -> None:
    limits = antigravity.read_antigravity_limits(executable=str(tmp_path / "absent"))

    assert limits.buckets == ()
    assert ADVICE in limits.refusal, limits.refusal
    assert "could not start" in limits.refusal, limits.refusal


@pytest.mark.parametrize(
    "control",
    [
        {"stdout": '{"status": "ERROR", "message": "oauth token expired"}'},
        {"stdout": "Please log in again: your credential has expired"},
        {"stdout": "", "stderr": "Authentication required. API key rejected.", "exit": 1},
    ],
)
def test_a_refusal_keeps_the_advice_through_the_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, control: dict[str, Any]
) -> None:
    """`agy` owns a login, so its own words may name one.

    A readiness receipt replaces a reason that looks credential-bearing with
    "[REDACTED CREDENTIAL EVIDENCE]". A refusal that quoted `agy` would lose
    its advice exactly when a login has expired, so it names the kind of wrong
    answer instead. The stand-in answers, the real reader refuses, the real
    check records it and the receipt's own normaliser has the last word.
    """
    executable, env = _stub(tmp_path, **control)
    monkeypatch.setenv("STUB_AGY_ARGV", env["STUB_AGY_ARGV"])
    monkeypatch.setenv("STUB_AGY_CONTROL", env["STUB_AGY_CONTROL"])
    monkeypatch.setattr(
        worker_readiness, "read_antigravity_limits", lambda: antigravity.read_antigravity_limits(executable)
    )

    check = worker_readiness._antigravity_check(datetime.now(timezone.utc))
    reason = readiness_receipt._normalize_check(check).reason

    assert ADVICE in reason, reason
    assert "REDACTED" not in reason, reason
    assert control.get("stdout", "") + control.get("stderr", "") not in reason
    assert check.status == "unavailable", check


# The version ------------------------------------------------------------------


@pytest.mark.parametrize(
    "line, version",
    [
        ("agy 1.5.25\n", (1, 5, 25)),
        ("Antigravity CLI v1.0.16 (built 2026-11-30)\n", (1, 0, 16)),
        ("no version here", None),
    ],
)
def test_the_version_is_the_first_three_part_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line: str, version: tuple[int, ...] | None
) -> None:
    executable, env = _stub(tmp_path, stdout=line)
    monkeypatch.setenv("STUB_AGY_ARGV", env["STUB_AGY_ARGV"])
    monkeypatch.setenv("STUB_AGY_CONTROL", env["STUB_AGY_CONTROL"])

    assert antigravity.read_agy_version(executable=executable) == version
    assert _argv_seen(tmp_path) == [["--version"]]


def test_no_agy_means_no_version(tmp_path: Path) -> None:
    assert antigravity.read_agy_version(executable=str(tmp_path / "absent")) is None
    assert antigravity.MINIMUM_AGY_VERSION == (1, 5, 25)


# US5-S3 and US5-S4: frozen requirements ---------------------------------------


def _target(path: Path) -> Path:
    """Write one target repository into a fresh folder of its own."""
    path.mkdir()
    target = path / "target"
    target.mkdir()
    (target / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\nreadiness:\n  required_tools: [uv]\n", encoding="utf-8"
    )
    return target


def _freeze(path: Path, name: str, *agents: str) -> dict[str, Any]:
    return _freeze_in(_target(path / name), *agents)


def _graph(target: str, *personas: str) -> SimpleNamespace:
    return SimpleNamespace(
        target_repo=target,
        nodes=[SimpleNamespace(id=f"us{n}", persona=persona) for n, persona in enumerate(personas)],
    )


def _registry(*agents: str) -> dict[str, SimpleNamespace]:
    return {f"p-{agent}": SimpleNamespace(agent=agent) for agent in agents}


def _freeze_in(target: Path, *agents: str) -> dict[str, Any]:
    return worker_readiness.freeze_builder_requirements(
        _graph(str(target), *(f"p-{agent}" for agent in agents)),
        registry=_registry(*agents),
        rung_personas=(),
    )


def test_an_antigravity_node_requires_agy_and_the_bus_proxy(tmp_path: Path) -> None:
    frozen = _freeze(tmp_path, "one", ANTIGRAVITY_AGENT)

    assert frozen["required_tools"] == sorted(
        ["uv", ANTIGRAVITY_EXECUTABLE, ANTIGRAVITY_BUS_PROXY]
    )
    assert frozen["runners"] == {"us0": ANTIGRAVITY_AGENT}
    assert "antigravity" not in frozen["required_tools"]


def test_a_graph_with_no_antigravity_node_requires_only_its_own_runners(tmp_path: Path) -> None:
    executables = {"claude-code": "claude", "codex": "codex"}
    for agents in (("claude-code",), ("codex",), ("claude-code", "codex")):
        frozen = _freeze(tmp_path, "-".join(agents), *agents)

        expected = sorted(["uv", *(executables[agent] for agent in agents)])
        assert frozen["required_tools"] == expected, agents
        assert ANTIGRAVITY_EXECUTABLE not in frozen["required_tools"]
        assert ANTIGRAVITY_BUS_PROXY not in frozen["required_tools"]


# US5-S5: the builder check ----------------------------------------------------


def _receipt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *agents: str,
    present: tuple[str, ...] | None = None,
    **reads: Any,
):
    """Check one attempt whose graph runs `agents`, with the `agy` reads patched.

    `present` names the required tools the host is observed to hold; the
    default is all of them.
    """
    monkeypatch.setattr(worker_readiness, "builder_owner_provider", None)
    for name in ("read_agy_version", "read_antigravity_limits"):

        def unexpected(*_args: Any, _name: str = name, **_kwargs: Any) -> None:
            pytest.fail(f"{_name} was run")

        monkeypatch.setattr(worker_readiness, name, reads.pop(name, unexpected))
    requirements = _freeze(tmp_path, "-".join(agents), *agents)
    requirements = {
        **requirements,
        "required_tools": tuple(tool for tool in requirements["required_tools"] if tool != "uv"),
    }
    context = SimpleNamespace(
        epic_id="epic",
        node_id="us0",
        invocation_id="invocation",
        session_id="session",
        target_repo="",
        agent=agents[0],
        route="subscription",
        model_alias="model",
        reasoning_effort=None,
        owner_admission=None,
    )
    receipt = worker_readiness.check_builder_requirements(
        requirements,
        context,
        boot=SimpleNamespace(
            observed_host_id="host-a", boot_identity="boot-a", deployment_identity="deploy-a"
        ),
        observed=worker_readiness.ObservedBuilderHost(
            config_fingerprint=requirements["config_fingerprint"],
            executable_identities={
                tool: "present" for tool in (present or requirements["required_tools"])
            },
        ),
        # The owner check is not under test. A free owner satisfies it for every
        # runner, so only the Antigravity check can refuse these receipts.
        owner_state=("free", "admitted"),
        delivery_id="delivery-1",
    )
    return receipt, [check for check in receipt.checks if check.check_id == "antigravity"]


@pytest.mark.parametrize("version", [(1, 0, 16), (1, 5, 24), (1, 5), (0, 99, 99)])
def test_an_old_agy_fails_the_check_and_names_the_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: tuple[int, ...]
) -> None:
    receipt, [check] = _receipt(
        tmp_path,
        monkeypatch,
        ANTIGRAVITY_AGENT,
        read_agy_version=lambda: version,
        read_antigravity_limits=lambda: antigravity.AntigravityLimits(),
    )

    assert check.status == "mismatch", check
    assert ".".join(str(part) for part in version) in check.reason, check.reason
    assert "1.5.25" in check.reason, check.reason
    assert worker_readiness.builder_readiness_refusal(receipt) is not None


@pytest.mark.parametrize("version", [(1, 5, 25), (1, 5, 26), (1, 6, 0)])
def test_a_new_enough_agy_that_is_logged_in_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, version: tuple[int, ...]
) -> None:
    limits = antigravity.parse_antigravity_limits(json.dumps(RECORDED_ENVELOPE))
    receipt, [check] = _receipt(
        tmp_path,
        monkeypatch,
        ANTIGRAVITY_AGENT,
        read_agy_version=lambda: version,
        read_antigravity_limits=lambda: limits,
    )

    assert check.status == "satisfied", check
    assert worker_readiness.builder_readiness_refusal(receipt) is None


def test_a_refused_limits_read_fails_the_check_and_names_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refusal = f"agy usage reported status 'ERROR'; {ADVICE}"
    receipt, [check] = _receipt(
        tmp_path,
        monkeypatch,
        ANTIGRAVITY_AGENT,
        read_agy_version=lambda: (1, 5, 25),
        read_antigravity_limits=lambda: antigravity.AntigravityLimits(refusal=refusal),
    )

    assert check.status == "unavailable", check
    assert refusal in check.reason, check.reason
    assert worker_readiness.builder_readiness_refusal(receipt) is not None


def test_a_missing_version_fails_the_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    receipt, [check] = _receipt(
        tmp_path,
        monkeypatch,
        ANTIGRAVITY_AGENT,
        read_agy_version=lambda: None,
        read_antigravity_limits=lambda: antigravity.AntigravityLimits(),
    )

    assert check.status == "unavailable", check
    assert "no version" in check.reason, check.reason
    assert worker_readiness.builder_readiness_refusal(receipt) is not None


def test_a_graph_without_the_runner_runs_no_antigravity_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for agent in ("claude-code", "codex"):
        receipt, checks = _receipt(tmp_path, monkeypatch, agent)

        assert checks == [], agent
        assert worker_readiness.builder_readiness_refusal(receipt) is None


def test_the_missing_bus_proxy_is_a_missing_required_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The proxy is installed or the attempt stops; the `agy` reads still answer."""
    receipt, _checks = _receipt(
        tmp_path,
        monkeypatch,
        ANTIGRAVITY_AGENT,
        present=(ANTIGRAVITY_EXECUTABLE,),
        read_agy_version=lambda: (1, 5, 25),
        read_antigravity_limits=lambda: antigravity.AntigravityLimits(),
    )
    [tools] = [check for check in receipt.checks if check.check_id == "required-tools"]

    assert tools.status == "mismatch", tools
    assert tools.reason == f"required executable is missing: {ANTIGRAVITY_BUS_PROXY}", tools.reason
    assert worker_readiness.builder_readiness_refusal(receipt) is not None
