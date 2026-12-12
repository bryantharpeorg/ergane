# Subscription-backed scoring

This is an explicit alternative for the `judge` persona, not a builder adapter
or a landing-policy change. The default gateway judge remains unchanged.
Enable only on a trusted worker with the selected scorer's login and an observed
private target. Codex requires a saved ChatGPT login; Claude Code requires the
worker's `CLAUDE_CODE_OAUTH_TOKEN`. Do not put account credentials or live account
tests in CI.

Example operator registry entry (the model is operator-selected, not hardcoded):

```yaml
judge:
  agent: codex
  route: subscription
  model: gpt-5.6-sol
  reasoning_effort: high
  timeout: 300
  fallback: null
  write_scope: read
  needs_worktree: false
```

The timeout must be an integer from 1 through 600 seconds. Resolve and test the
selected model on the actual worker before dispatch; a saved login alone does
not prove model availability. Never restart or upgrade a worker mid-attempt.
Changing the registry changes the next execution, not a judge already frozen
in workflow history. Returning to the gateway entry is an explicit operator
change, never an automatic fallback.

The completion uses `codex exec --ignore-user-config --ephemeral --json` in a
scratch directory, with read-only sandboxing, disabled tools and enforced
ChatGPT login. No inherited provider key or proxy URL is supplied. The same
ordered criteria, current deterministic measurements and diff go through the
existing prompt/parser. Output and process lifetime are bounded; teardown kills
the invocation's process group and drains its buffered pipes so output overflow
cannot strand the caller.

Before the turn, the transport reads the CLI's bundled model catalog and
requires the declared alias to expose the `code_mode_only` interface and the
declared reasoning effort. The Code Mode host remains disabled, so that sole
interface fails closed. An absent alias, a broader tool interface or an
unsupported effort is UNAVAILABLE; the transport does not guess another model.

Codex 0.154's exact startup notice that its disabled Code Mode host is unavailable
is recognized as the intentional tool denial. No other error, mid-turn copy,
tool event or incomplete turn is accepted. Structured output and exit0 alone
are not approval: all dispatched scenarios still must be scored correctly.
Native activity failures are not automatically redelivered; normal bounded
malformed-verdict re-asks remain. An outage is recorded as UNAVAILABLE and fails
verification for this route. Existing gateway outage semantics and historical
workflow replay are unchanged.

The native scoring activity heartbeats independently of model output. Its
15-second heartbeat timeout lets an epic stop cancel the activity; cancellation
then reaps the Codex process group before the scoring lease is torn down. The
configured completion timeout remains the upper bound when no stop is requested.

## Claude Code subscription judge

D-100 adds `factory.verify.claude_judge` beside the Codex transport, through the
same `run_judge` evidence assembly, strict verdict parser and evaluation journal.
Select it explicitly with this operator registry entry:

```yaml
judge:
  agent: claude-code
  route: subscription
  model: <operator-selected-claude-model>
  reasoning_effort: high
  timeout: 300
  fallback: null
  write_scope: read
  needs_worktree: false
```

Claude Code's declared effort must be `low`, `medium`, `high`, `xhigh` or `max`;
Codex keeps its own seven levels, including `minimal`. Both require an integer
timeout from 1 through 600 seconds, read scope and no worktree. Skills declared
on either subscription judge are ignored.

The executable receives exactly these arguments, in this order. Each `""`
denotes a separate empty argument; the prompt is sent only on stdin:

```sh
claude -p --model <declared-model> --effort <declared-effort> \
  --output-format json --tools "" --permission-mode dontAsk \
  --permission-prompts none --setting-sources "" --safe-mode \
  --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  --disable-slash-commands --no-session-persistence --max-turns 1
```

It scores only the supplied scenarios, measurements and diff. Tools, settings,
instruction files, MCP servers, skills and session persistence are disabled.
The strict MCP configuration also excludes the account's claude.ai connectors.
`--bare` is unsuitable because it refuses subscription login.

The worker must export `CLAUDE_CODE_OAUTH_TOKEN`, the same long-lived token used
by subscription builders. The judge authenticates only with that token. It never
reads, copies or refreshes saved login files and tries no API key or other route.
Missing token means UNAVAILABLE before a child starts. The child inherits only
`PATH`, `LANG` and `TERM` when present, plus the token, `HOME` pointing to an
empty directory inside a fresh scratch working directory,
`CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and
`CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`. The entire scratch directory is deleted on
return. Builder login and credential-copy behavior are unchanged.

Only a zero exit with one JSON object is accepted: `type: result`, exactly one
integer `num_turns`, empty `permission_denials`, `subtype: success`, `is_error:
false`, a string `result` and a nonempty string `session_id`. These checks use
documented fields, never message text. The `result` goes to the shared verdict
parser, including an empty string, which is a malformed answer rather than an
outage. Invalid shapes or process failures are UNAVAILABLE; CLI text and stderr
are not recorded. Claude Code reuses Codex's 2 MiB output bound, timeout and
process-group teardown on success, timeout and cancellation, and its activity
heartbeats under the same 15-second heartbeat timeout.

The evaluation backend is `claude-code-subscription`. Its one delivery's response
id is `session_id`. Prompt tokens are `input_tokens` plus
`cache_creation_input_tokens` plus `cache_read_input_tokens`; completion tokens
are `output_tokens`, and cached input is `cache_read_input_tokens`. Absent or
invalid counters stay unknown; supported usage is partial, and `total_cost_usd`
is never read or recorded.

Repeat the release's real synthetic scoring call after every Claude Code update:
the worker resolves `claude` through a symlink the operator's Claude Code rewrites.
A changed flag or JSON field fails closed as UNAVAILABLE, which kills nodes.

The keyless launch and its evaluations share an invocation identity. Evaluations
carry the tested revision, criteria fingerprint, model, effort, backend, route
and supported input, cached-input and output counts. Missing counters, account
totals and charges stay unknown, not zero. Raw stderr, reasoning traces and
account files are not journaled.

Policy: [D-059 and D-100](decisions.md), [Constitution XI](../.specify/memory/constitution.md).
CLI contracts: [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
and [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
