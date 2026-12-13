"""A bounded, tool-free scoring turn using the operator's Codex account.

This is a completion transport, not a producing-node adapter. The existing
judge owns evidence assembly and verdict semantics. No credential bytes are
read here: Codex selects its saved ChatGPT login, with API-key auth forbidden.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
import signal
import tempfile

from factory.attestation.models import JudgeDelivery
from factory.verify.judge_transport import Completion, JudgeUnavailableError


BACKEND = "codex-subscription"
OUTPUT_LIMIT = 2 * 1024 * 1024
EFFORTS = frozenset({"none", "minimal", "low", "medium", "high", "xhigh", "max"})
DISABLED_FEATURES = (
    "shell_tool", "unified_exec", "apps", "plugins", "hooks", "multi_agent",
    "browser_use", "computer_use", "in_app_browser", "image_generation",
    "view_image", "code_mode_host", "workspace_dependencies", "sleep_tool",
    "skill_search", "request_permissions_tool", "tool_suggest", "js_repl",
    "memories", "external_agent_memory_import", "shell_snapshot",
)
# Codex 0.154 emits this before turn.started for code-mode-only models when
# the host is deliberately disabled. It reports capability denial, not a
# failed model turn. Never accept arbitrary error items or a mid-turn copy.
_DISABLED_HOST_NOTICE = (
    "Code Mode is unavailable because code-mode host is disabled. "
    "Code mode will fail closed; enable `features.code_mode_host` "
    "and install `codex-code-mode-host`."
)


def response_schema() -> dict:
    """Only shape is constrained here; the existing parser owns scenario truth."""
    return {
        "type": "object", "additionalProperties": False,
        "required": ["verdict", "scenarios", "feedback"],
        "properties": {
            "verdict": {"type": "string", "enum": ["pass", "retry", "fail"]},
            "feedback": {"type": "string"},
            "scenarios": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "required": ["scenario", "pass", "reasoning"],
                "properties": {"scenario": {"type": "string"},
                               "pass": {"type": "boolean"},
                               "reasoning": {"type": "string"}},
            }},
        },
    }


def _unavailable(reason: str, *, outage: bool = False):
    return JudgeUnavailableError(
        f"subscription judge unavailable: {reason}",
        deliveries=(JudgeDelivery(1, "transport_error", error=reason),),
        outage=outage,
    )


async def _read_bounded(stream) -> bytes:
    content = bytearray()
    while chunk := await stream.read(65536):
        content.extend(chunk)
        if len(content) > OUTPUT_LIMIT:
            raise _unavailable("CLI output reached its declared limit", outage=True)
    return bytes(content)


async def _exchange(process, prompt: bytes) -> tuple[bytes, bytes]:
    tasks = [asyncio.create_task(_read_bounded(process.stdout)),
             asyncio.create_task(_read_bounded(process.stderr))]
    try:
        try:
            process.stdin.write(prompt)
            await process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            # A CLI may exit without reading its input: `codex debug models`
            # never reads stdin. Process.communicate() ignores these for the
            # same reason. The exit status still decides.
            pass
        process.stdin.close()
        stdout, stderr = await asyncio.gather(*tasks)
        await process.wait()
        return stdout, stderr
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def _invoke_cli(args, *, env, cwd: str, prompt: bytes, timeout: float,
                      failed_stdout: list[bytes] | None = None) -> bytes:
    process = None
    try:
        async with asyncio.timeout(timeout):
            process = await asyncio.create_subprocess_exec(
                *args, env=env, cwd=cwd, start_new_session=True,
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await _exchange(process, prompt)
            if process.returncode != 0:
                if failed_stdout is not None:
                    failed_stdout.append(stdout)
                raise _unavailable(f"CLI exited with status {process.returncode}", outage=True)
            return stdout
    except TimeoutError:
        raise _unavailable("CLI reached its declared timeout", outage=True) from None
    except (OSError, BrokenPipeError):
        # Raw errors/stderr may echo auth or local configuration. They are
        # deliberately not attached to workflow or journal evidence.
        raise _unavailable("CLI could not be started or communicated with", outage=True) from None
    finally:
        if process is not None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            # After cancelling the readers, wait() alone can hang on a full
            # asyncio pipe buffer even after SIGKILL. Drain and reap the group.
            await process.communicate()


async def _require_tool_isolated_model(
    model_alias: str, reasoning_effort: str, *, env, cwd: str, timeout: float,
) -> None:
    """Refuse model aliases whose bundled interface is broader than Code Mode."""
    stdout = await _invoke_cli(
        ["codex", "debug", "models", "--bundled"],
        env=env, cwd=cwd, prompt=b"", timeout=min(timeout, 10),
    )
    try:
        document = json.loads(stdout.decode("utf-8"))
        models = document.get("models") if isinstance(document, dict) else None
        matches = [row for row in models if isinstance(row, dict)
                   and row.get("slug") == model_alias]
    except (TypeError, ValueError, UnicodeError):
        raise _unavailable("CLI model catalog was unreadable") from None
    if len(matches) != 1 or matches[0].get("tool_mode") != "code_mode_only":
        raise _unavailable("declared model is not tool-isolated")
    levels = matches[0].get("supported_reasoning_levels")
    supported = {
        row.get("effort") for row in levels or ()
        if isinstance(row, dict) and isinstance(row.get("effort"), str)
    }
    if reasoning_effort not in supported:
        raise _unavailable("declared reasoning effort is not supported by the model")


async def complete(prompt, *, model_alias: str, reasoning_effort: str, timeout: float):
    """Return only a terminal CLI completion and its supported usage evidence."""
    if not model_alias or reasoning_effort not in EFFORTS or not 0 < timeout <= 600:
        raise ValueError("subscription judge needs a model, reasoning effort and timeout in (0, 600]")
    # Construct, do not subtract a guessed list of credentials. CODEX_HOME is
    # the trusted host account's directory, never a target-worktree setting.
    env = {key: os.environ[key] for key in ("PATH", "HOME", "CODEX_HOME", "LANG")
           if key in os.environ}
    args = ["codex", "exec", "--ignore-user-config", "--ephemeral", "--json",
            "--sandbox", "read-only", "--skip-git-repo-check", "--model", model_alias,
            "-c", 'forced_login_method="chatgpt"', "-c", 'model_provider="openai"',
            "-c", f"model_reasoning_effort={json.dumps(reasoning_effort)}",
            "-c", 'web_search="disabled"', "-c", "project_doc_max_bytes=0",
            "-c", "tools.update_plan.enabled=false",
            "-c", "tools.experimental_request_user_input.enabled=false",
            "-c", "suppress_unstable_features_warning=true",
            "--enable", "skip_host_skill_discovery"]
    for feature in DISABLED_FEATURES:
        args.extend(("--disable", feature))
    with tempfile.TemporaryDirectory(prefix="ergane-judge-") as working:
        await _require_tool_isolated_model(
            model_alias, reasoning_effort, env=env, cwd=working, timeout=timeout,
        )
        schema = Path(working) / "verdict-schema.json"
        schema.write_text(json.dumps(response_schema()), encoding="utf-8")
        args.extend(("--cd", working, "--output-schema", str(schema), "-"))
        instruction = (
            "Score only the supplied evidence. Do not use tools, inspect files, "
            "or ask questions. Return exactly one final JSON verdict.\n\n"
            + "\n\n".join(message["content"] for message in prompt.messages)
        )
        stdout = await _invoke_cli(
            args, env=env, cwd=working, prompt=instruction.encode("utf-8"),
            timeout=timeout,
        )
        return _completion(stdout)


def _completion(stdout: bytes):
    messages, usage, thread_id, completed = [], None, None, 0
    phase, denied_host = "initial", False
    try:
        events = [json.loads(line) for line in stdout.decode("utf-8").splitlines() if line.strip()]
    except (ValueError, UnicodeError):
        raise _unavailable("CLI emitted invalid JSONL") from None
    for event in events:
        if not isinstance(event, dict):
            raise _unavailable("CLI emitted an invalid event")
        kind = event.get("type")
        if kind == "thread.started":
            if phase != "initial":
                raise _unavailable("CLI emitted an out-of-order thread event")
            thread_id = event.get("thread_id")
            phase = "thread"
        elif kind == "turn.started":
            if phase != "thread":
                raise _unavailable("CLI emitted an out-of-order turn event")
            phase = "turn"
        elif kind == "turn.completed":
            if phase != "turn":
                raise _unavailable("CLI emitted an out-of-order completion")
            completed += 1
            usage = event.get("usage")
            phase = "completed"
        elif kind in {"error", "turn.failed"}:
            raise _unavailable("CLI reported a failed turn", outage=True)
        elif kind in {"item.started", "item.updated", "item.completed"}:
            item = event.get("item")
            if (
                phase == "thread" and not denied_host and kind == "item.completed"
                and isinstance(item, dict) and item.get("type") == "error"
                and item.get("message") == _DISABLED_HOST_NOTICE
            ):
                denied_host = True
                continue
            if phase != "turn":
                raise _unavailable("CLI emitted an item outside its scoring turn")
            if not isinstance(item, dict) or item.get("type") not in {"agent_message", "reasoning"}:
                raise _unavailable("CLI attempted a tool or non-scoring action")
            if kind == "item.completed" and item.get("type") == "agent_message":
                messages.append(item.get("text"))
        else:
            raise _unavailable("CLI emitted an unsupported event")
    if completed != 1 or len(messages) != 1 or not isinstance(messages[0], str):
        raise _unavailable("CLI did not deliver one complete verdict")
    if not isinstance(thread_id, str) or not thread_id:
        raise _unavailable("CLI did not identify its scoring turn")
    usage = usage if isinstance(usage, dict) else {}
    def counter(name):
        value = usage.get(name)
        return value if type(value) is int and value >= 0 else None
    return Completion(
        messages[0], response_id=thread_id,
        prompt_tokens=counter("input_tokens"), completion_tokens=counter("output_tokens"),
        deliveries=(JudgeDelivery(1, "delivered", response_id=thread_id),),
        cached_input_tokens=counter("cached_input_tokens"),
    )
