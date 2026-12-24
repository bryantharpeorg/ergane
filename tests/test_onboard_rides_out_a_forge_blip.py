"""Onboarding asks again when the forge did not answer, and only then.

Every epic start validates its target repository first. A single failed read used
to become a failing profile, the profile a non-retryable refusal, and the refusal
the end of the epic: during a partial forge outage four epic starts in a row died
this way while most direct probes of the same call succeeded.

A forge that did not answer has said nothing about the repository, so the
activity reads again a few times. A forge that answered "no" (no credential, no
such repository) has, and is believed at once.

The activity's half is tested against a scripted forge with its own clock. Which
refusals count as "did not answer" is asked of the host's own `gh`, pointed at a
local server: the wording is that tool's to change.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any, Sequence

import pytest
from temporalio.testing import ActivityEnvironment

from factory.activities import merge_activities
from factory.mergequeue import gh as gh_module
from factory.mergequeue.forge import ForgeError, LandingPolicy, RepositoryDescription
from factory.mergequeue.gh import GhClient, GhError, GhRunResult
from factory.mergequeue.github_forge import GithubForge
from factory.mergequeue.models import TargetRepoProfile
from factory.workgraph import workflow
from tests.target_repo import build_target_repo, git

REPOSITORY = RepositoryDescription(
    address="acme/app", default_branch="main", visibility="PUBLIC"
)
POLICY = LandingPolicy(
    branch="main", gates_on_named_checks=True, required_checks=("test",),
    lands_without_a_human=True, landing_title_from_proposal=True,
)
SILENCE = ForgeError("FORGE_REFUSED", "refused", "the server was unavailable", unanswered=True)
REFUSAL = ForgeError("FORGE_AUTH", "refused", "nobody is logged in")


class Clock:
    """Time that passes only when something says it did."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class ScriptedForge:
    """Raises each of `failures` in turn from `failing`, then answers for good."""

    def __init__(
        self, failing: str, failures: Sequence[ForgeError], clock: Clock, *, read_s: float = 0
    ) -> None:
        self._failing = failing
        self._failures = list(failures)
        self._clock = clock
        self._read_s = read_s
        self.reads = 0

    def _answer(self, operation: str, answer: Any) -> Any:
        if operation == self._failing:
            self.reads += 1
            self._clock.now += self._read_s
            if self._failures:
                raise self._failures.pop(0)
        return answer

    def describe_repository(self) -> RepositoryDescription:
        return self._answer("describe_repository", REPOSITORY)

    def landing_policy(self, branch: str) -> LandingPolicy:
        assert branch == "main"
        return self._answer("landing_policy", POLICY)


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    held = Clock()
    monkeypatch.setattr(merge_activities, "_onboard_sleep", held.sleep)
    monkeypatch.setattr(merge_activities, "_onboard_clock", lambda: held.now)
    return held


@pytest.fixture
def target(tmp_path: Path) -> Path:
    (tmp_path / "ergane.yaml").write_text(
        "version: 1\nruntime: bwrap\ngates:\n  test: pytest\n"
    )
    return tmp_path


async def validate(
    monkeypatch: pytest.MonkeyPatch, forge: ScriptedForge, target: Path
) -> TargetRepoProfile:
    monkeypatch.setattr(merge_activities, "_client_factory", lambda *, repo_path: forge)
    return await ActivityEnvironment().run(
        merge_activities.validate_target_repo,
        merge_activities.ValidateTargetRepoInput(str(target)),
    )


def read_finding(profile: TargetRepoProfile) -> str:
    [finding] = [f for f in profile.findings if f.check == "repo_read"]
    assert finding.passed is False
    return finding.detail


OPERATIONS = ["describe_repository", "landing_policy"]


@pytest.mark.parametrize("operation", OPERATIONS)
async def test_one_unanswered_read_does_not_fail_the_repository(
    operation: str, clock: Clock, target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = ScriptedForge(operation, [SILENCE], clock)

    profile = await validate(monkeypatch, forge, target)

    assert "repo_read" not in {finding.check for finding in profile.findings}
    assert (profile.repo, profile.queue_enabled) == ("acme/app", True)
    assert forge.reads == 2


@pytest.mark.parametrize("operation", OPERATIONS)
async def test_a_forge_that_never_answers_is_said_to_be_that(
    operation: str, clock: Clock, target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = ScriptedForge(operation, [SILENCE] * 50, clock)

    profile = await validate(monkeypatch, forge, target)

    assert profile.passed is False
    assert forge.reads == len(clock.slept) + 1 == 4
    said = read_finding(profile)
    assert "did not answer after 4 reads over 50 s" in said
    assert "nothing was judged about the repository" in said
    assert "the server was unavailable" in said


@pytest.mark.parametrize("operation", OPERATIONS)
async def test_a_refusal_is_believed_the_first_time(
    operation: str, clock: Clock, target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forge = ScriptedForge(operation, [REFUSAL], clock)

    profile = await validate(monkeypatch, forge, target)

    assert profile.passed is False
    assert (forge.reads, clock.slept) == (1, [])
    assert read_finding(profile) == (
        "could not read the repo via its forge (FORGE_AUTH): nobody is logged in"
    )


async def test_slow_failures_stop_while_the_activity_still_has_time_to_answer(
    clock: Clock, target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Past the workflow's allowance nobody hears the worded finding."""
    allowance = workflow._FAST["start_to_close_timeout"].total_seconds()
    began = clock.now
    forge = ScriptedForge(
        "describe_repository", [SILENCE] * 50, clock, read_s=gh_module.GH_TIMEOUT_S
    )

    profile = await validate(monkeypatch, forge, target)

    assert clock.now - began < allowance
    assert forge.reads == 1
    assert "did not answer after 1 read over 60 s" in read_finding(profile)


def test_the_last_read_started_still_ends_inside_the_activitys_allowance() -> None:
    allowance = workflow._FAST["start_to_close_timeout"].total_seconds()

    assert merge_activities.ONBOARD_LAST_READ_S + gh_module.GH_TIMEOUT_S < allowance


def test_the_terminal_door_reads_once(clock: Clock, target: Path) -> None:
    """An operator at a prompt can ask again themselves."""
    forge = ScriptedForge("describe_repository", [SILENCE], clock)

    profile = merge_activities.onboard_target_repo(forge, str(target))

    assert forge.reads == 1
    assert "could not read the repo via its forge" in read_finding(profile)


# --- which refusals are "did not answer", asked of the host's own gh -----------


@pytest.fixture
def server() -> Iterator[str]:
    """A local server that answers `/<status>/...` with that status."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 - http.server's name
            body = b'{"message": "stated by the server"}'
            self.send_response(int(self.path.split("/")[1]))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_args: Any) -> None:
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_port}"
    finally:
        httpd.shutdown()
        thread.join()
        httpd.server_close()


def refusal_from_the_hosts_gh(url: str, home: Path, *, credential: bool = True) -> GhError:
    """What the real `gh` says about `url`, as this client classifies it."""
    if shutil.which("gh") is None:
        pytest.skip("no gh on this host to ask")
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    if credential:
        env["GH_TOKEN"] = "not-a-credential"

    def host_gh(argv: Sequence[str], cwd: str) -> GhRunResult:
        done = subprocess.run(
            ["gh", *argv], capture_output=True, text=True, cwd=cwd, env=env, timeout=30
        )
        return GhRunResult(done.stdout, done.stderr, done.returncode)

    with pytest.raises(GhError) as refused:
        GhClient(repo=str(home), runner=host_gh)._run("api", url)
    return refused.value


@pytest.mark.parametrize("status", [500, 502, 503, 504])
def test_a_server_error_is_no_answer(status: int, server: str, tmp_path: Path) -> None:
    assert refusal_from_the_hosts_gh(f"{server}/{status}/x", tmp_path).unanswered


def test_a_connection_nobody_accepts_is_no_answer(tmp_path: Path) -> None:
    # Bound and never listening: the port is held, and every connection refused.
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{held.getsockname()[1]}/x"
        assert refusal_from_the_hosts_gh(url, tmp_path).unanswered


@pytest.mark.parametrize("status", [403, 404, 422])
def test_a_refused_request_is_an_answer(status: int, server: str, tmp_path: Path) -> None:
    assert not refusal_from_the_hosts_gh(f"{server}/{status}/x", tmp_path).unanswered


@pytest.fixture
def github(tmp_path: Path) -> Iterator[Callable[[bytes], GhClient]]:
    """A client on the host's own `gh`, whose every request to GitHub reaches a
    local socket and gets the given bytes back before the connection closes."""
    if shutil.which("gh") is None:
        pytest.skip("no gh on this host to ask")
    reply = b""

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            # Read whole first: closing on unread bytes is a reset, not an end.
            length = 0
            while (line := self.rfile.readline()).strip():
                name, _, value = line.partition(b":")
                if name.lower() == b"content-length":
                    length = int(value)
            self.rfile.read(length)
            self.wfile.write(reply)

    def answering(answer: bytes) -> GhClient:
        nonlocal reply
        reply = answer
        return GhClient(repo=str(clone), runner=host_gh)

    def host_gh(argv: Sequence[str], cwd: str) -> GhRunResult:
        done = subprocess.run(
            ["gh", *argv], capture_output=True, text=True, cwd=cwd, env=env, timeout=30
        )
        return GhRunResult(done.stdout, done.stderr, done.returncode)

    clone = build_target_repo(tmp_path / "target")
    git(clone, "remote", "add", "origin", "https://github.com/acme/app.git")
    # A socket's path has a short limit, which pytest's own folders can pass.
    with tempfile.TemporaryDirectory() as home:
        address = f"{home}/s"
        Path(home, "config.yml").write_text(f"http_unix_socket: {address}\n")
        env = {
            "PATH": os.environ["PATH"], "HOME": home, "GH_CONFIG_DIR": home,
            "GH_TOKEN": "not-a-credential",
            # Nothing here may leave the host, whatever gh decides to try.
            "HTTPS_PROXY": "http://127.0.0.1:1",
        }
        with socketserver.ThreadingUnixStreamServer(address, Handler) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
            thread.start()
            try:
                yield answering
            finally:
                server.shutdown()
                thread.join()


def http(status: str, body: dict[str, Any]) -> bytes:
    payload = json.dumps(body).encode()
    return (
        f"HTTP/1.1 {status}\r\nContent-Type: application/json\r\n"
        f"Content-Length: {len(payload)}\r\nConnection: close\r\n\r\n"
    ).encode() + payload


def graphql_error(message: str) -> bytes:
    return http("200 OK", {"data": None, "errors": [{"message": message}]})


@pytest.mark.parametrize("read", [
    lambda client: client.repo_view(),
    lambda client: client.rules_for_branch("acme/app", "main"),
], ids=["graphql", "rest"])
def test_a_connection_closed_without_a_reply_is_no_answer(
    read: Callable[[GhClient], Any], github: Callable[[bytes], GhClient]
) -> None:
    with pytest.raises(GhError) as refused:
        read(github(b""))

    assert refused.value.unanswered


@pytest.mark.parametrize(
    "reply,unanswered",
    [
        # A GraphQL request that breaks inside GitHub is answered `200`.
        (graphql_error("Something went wrong while executing your query. Please include "
                       "`0123:4567` when reporting this issue."), True),
        (http("429 Too Many Requests", {"message": "slow down"}), False),
        # `gh` quotes the repository's name, which may be made of these words.
        (graphql_error("Could not read the repository 'acme/timeout-eof'."), False),
    ],
    ids=["broke-inside", "rate-limited", "named-like-an-outage"],
)
def test_what_github_said_decides_whether_it_answered(
    reply: bytes, unanswered: bool, github: Callable[[bytes], GhClient]
) -> None:
    with pytest.raises(GhError) as refused:
        github(reply).repo_view()

    assert refused.value.unanswered is unanswered


@pytest.mark.parametrize("words", [
    "http2: client connection lost",
    "http2: server sent GOAWAY and closed the connection; LastStreamID=1, ErrCode=NO_ERROR",
    "stream error: stream ID 1; INTERNAL_ERROR; received from peer",
])
def test_a_dropped_http2_connection_is_no_answer(words: str) -> None:
    """Scripted, unlike the rest: the local servers here speak HTTP/1.1, and these
    are the words the HTTP library inside `gh` has for the same event."""
    def runner(_argv: Sequence[str], _cwd: str) -> GhRunResult:
        return GhRunResult("", f'Get "https://api.github.com/repos/acme/app": {words}\n', 1)

    with pytest.raises(GhError) as refused:
        GhClient(repo="/srv/target", runner=runner).merge_settings("acme/app")

    assert refused.value.unanswered


def test_a_missing_credential_is_an_answer(server: str, tmp_path: Path) -> None:
    refused = refusal_from_the_hosts_gh(f"{server}/503/x", tmp_path, credential=False)
    assert not refused.unanswered


@pytest.mark.parametrize(
    "failure,unanswered",
    [
        (subprocess.TimeoutExpired(["gh"], 60), True),
        (FileNotFoundError("gh"), False),
    ],
    ids=["ran-out-of-time", "not-installed"],
)
def test_a_command_that_ran_out_of_time_is_no_answer_and_a_missing_one_is(
    failure: Exception, unanswered: bool
) -> None:
    """The seam carries the fact across, which is all the activity can see."""

    def runner(_argv: Sequence[str], _cwd: str) -> GhRunResult:
        raise failure

    with pytest.raises(ForgeError) as refused:
        GithubForge(GhClient(repo="/srv/target", runner=runner)).describe_repository()

    assert refused.value.unanswered is unanswered
