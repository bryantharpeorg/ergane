"""A bounded, tool-free Claude Code subscription scoring completion.

This is the second reader of the builders' long-lived token. Unlike builders,
it copies no credential file: its scratch HOME starts empty. Do not use
--bare, which refuses subscription login. --setting-sources "", --safe-mode
and CLAUDE_CODE_DISABLE_CLAUDE_MDS keep every CLAUDE.md out. The strict MCP
configuration also keeps the account's claude.ai connectors out; it is not
redundant with disabling built-in tools.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

from factory.attestation.models import JudgeDelivery
from factory.config import CLAUDE_CODE_EFFORTS
from factory.verify.codex_judge import _invoke_cli, _unavailable
from factory.verify.judge_transport import Completion, JudgeUnavailableError
from factory.workgraph.adapter import (
    CLAUDE_CODE_OAUTH_TOKEN, DEFAULT_EXECUTABLE, PASSTHROUGH_ENV,
)


BACKEND = "claude-code-subscription"


def _argv(model_alias: str, reasoning_effort: str) -> list[str]:
    return [
        DEFAULT_EXECUTABLE, "-p", "--model", model_alias, "--effort", reasoning_effort,
        "--output-format", "json", "--tools", "", "--permission-mode", "dontAsk",
        "--permission-prompts", "none", "--setting-sources", "", "--safe-mode",
        "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
        "--disable-slash-commands", "--no-session-persistence", "--max-turns", "1",
    ]


async def complete(
    prompt, *, model_alias: str, reasoning_effort: str, timeout: float,
) -> Completion:
    """Return only a terminal CLI completion and supported usage evidence."""
    if not model_alias or reasoning_effort not in CLAUDE_CODE_EFFORTS or not 0 < timeout <= 600:
        raise ValueError("subscription judge needs a model, reasoning effort and timeout in (0, 600]")
    token = os.environ.get(CLAUDE_CODE_OAUTH_TOKEN)
    if not token:
        raise _unavailable("subscription token is not configured", outage=True)
    with tempfile.TemporaryDirectory(prefix="ergane-judge-") as working:
        home = Path(working) / "home"
        home.mkdir(mode=0o700)
        env = {name: os.environ[name] for name in PASSTHROUGH_ENV if name in os.environ}
        env.update({
            "HOME": str(home), CLAUDE_CODE_OAUTH_TOKEN: token,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        })
        instruction = (
            "Score only the supplied evidence. Do not use tools, inspect files, "
            "or ask questions. Return exactly one final JSON verdict.\n\n"
            + "\n\n".join(message["content"] for message in prompt.messages)
        )
        failed_stdout: list[bytes] = []
        try:
            stdout = await _invoke_cli(
                _argv(model_alias, reasoning_effort), env=env, cwd=working,
                prompt=instruction.encode("utf-8"), timeout=timeout,
                failed_stdout=failed_stdout,
            )
        except JudgeUnavailableError:
            if failed_stdout:
                # Claude exits 1 for every is_error result, isolation refusals
                # included. Only documented isolation fields override the exit
                # status; malformed failed output remains an outage. Never
                # return a completion from a failed process or retain its text.
                try:
                    document = json.loads(failed_stdout[0].decode("utf-8"))
                except (ValueError, UnicodeError):
                    document = None
                if isinstance(document, dict) and document.get("type") == "result":
                    if (type(document.get("num_turns")) is not int
                            or document["num_turns"] != 1
                            or document.get("permission_denials") != []
                            or document.get("subtype") == "error_max_turns"):
                        _completion(failed_stdout[0])
            raise
        return _completion(stdout)


def _completion(stdout: bytes) -> Completion:
    try:
        document = json.loads(stdout.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise _unavailable("CLI emitted invalid JSON") from None
    if not isinstance(document, dict):
        raise _unavailable("CLI did not emit one result object")
    if document.get("type") != "result":
        raise _unavailable("CLI did not emit a result")
    if type(document.get("num_turns")) is not int or document["num_turns"] != 1:
        raise _unavailable("CLI did not deliver exactly one scoring turn")
    if document.get("permission_denials") != []:
        raise _unavailable("CLI reported a permission denial")
    if document.get("subtype") != "success" or document.get("is_error") is not False:
        raise _unavailable("CLI reported a failed turn",
                           outage=document.get("subtype") != "error_max_turns")
    if not isinstance(document.get("result"), str):
        raise _unavailable("CLI did not deliver a verdict string")
    session_id = document.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        raise _unavailable("CLI did not identify its scoring turn")

    usage = document.get("usage")
    usage = usage if isinstance(usage, dict) else {}

    def counter(name):
        value = usage.get(name)
        return value if type(value) is int and value >= 0 else None

    prompt_parts = [counter(name) for name in (
        "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
    )]
    return Completion(
        document["result"], response_id=session_id,
        prompt_tokens=sum(prompt_parts) if all(part is not None for part in prompt_parts) else None,
        completion_tokens=counter("output_tokens"),
        deliveries=(JudgeDelivery(1, "delivered", response_id=session_id),),
        cached_input_tokens=counter("cache_read_input_tokens"),
    )
