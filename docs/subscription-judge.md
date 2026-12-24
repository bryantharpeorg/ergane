# Subscription-backed scoring

This is an explicit alternative for the `judge` persona, not a builder adapter
or a landing-policy change. The default gateway judge remains unchanged.
Enable only on a trusted worker with the selected scorer's login. Codex requires
a saved ChatGPT login; Claude Code requires the worker's `CLAUDE_CODE_OAUTH_TOKEN`.
Do not put account credentials or live account tests in CI.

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
in workflow history. Returning to the gateway entry for good remains an explicit
operator change; a declared fallback scores only an unavailable node (below).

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
malformed-verdict re-asks remain. An outage is recorded as UNAVAILABLE and holds
the attempt for the operator unless it is the first scoring call's and the entry
declares a gateway fallback (below). All judge outages hold the attempt, in a
landing's recovery and for a handed-back branch too (D-124, D-138); historical
workflow replay is unchanged.

The native scoring activity heartbeats independently of model output. Its
15-second heartbeat timeout lets an epic stop cancel the activity; cancellation
then reaps the Codex process group before the scoring lease is torn down. The
configured completion timeout remains the upper bound when no stop is requested.

## Declared gateway fallback

A judge that scores through the gateway follows the same rule (D-132): the model its
`fallback` names scores an attempt whose first scoring call ended in an outage. For
that judge an outage is any failure the scoring activity retries, and a reply it could
never read, a missing key and a refused readiness check start no fallback. Neither does a
fallback that names the judge's own model. When the gateway itself is down, the fallback
is issued no key, and the attempt is held for the operator as if it had none.

An epic stop does not interrupt a gateway score, as it does a subscription one: it takes
effect once the scoring step has ended. A gateway that accepts every request and never
answers holds that step for its nine requests, which is about 18 minutes at a `timeout`
of 120 seconds or less and about 44 at 290 or more. The fallback, or the page, waits as
long.

The rest of this section describes a subscription judge.

Either subscription judge may declare one gateway model alias, for example
`fallback: synthetic-gateway-judge`, instead of `fallback: null`. If its first
scoring call of an attempt is unavailable because of an outage, the gateway judge
scores that attempt with the fallback as its only model, using its own key,
scoring job, retries and re-asks. Actual judge agreement is still required: a
failing or unavailable fallback cannot pass the node. The registry stays as it is.
The fallback keeps the entry's `timeout`, held between 120 and 290 seconds like any
gateway judge's, and its `max_output_tokens`, which sizes the fallback's replies and
nothing else: neither CLI is given one.

An outage is a usage window exhausted or rate-limited, authentication failure or
a revoked or missing token, a CLI that is missing, crashes or exits nonzero, its
declared timeout, or its output cap. The transport classifies outages where it
refuses; no decision matches a tool's message text. Claude Code prints its result
before exiting 1 when `is_error` is true, so its documented isolation fields are
checked even on a failed exit. A failed process never supplies a verdict.

Isolation refusals never fall back: a tool or non-scoring item, a model that is
not tool-isolated, multiple Codex messages, or Claude Code's `num_turns` other
than 1, `error_max_turns` or permission denial stays UNAVAILABLE. Output from a
zero exit that is not the CLI's documented shape also never falls back. Neither
does an outage on a re-ask: an answer already given is never discarded. An epic
stop runs no fallback. With no fallback declared, an unavailable subscription
judge stays UNAVAILABLE and the node is held for the operator.

Fallback is reported in the verification result's judge verdict: `model_alias`
names the gateway alias and `fallback_reason` names the subscription backend,
model and unavailable reason. `subscription_outage` marks only an UNAVAILABLE
verdict from a subscription outage. The verification row's builder persona,
model and route keep their meaning. The evaluation journal retains the unavailable
subscription call, and the launch journal records the gateway job with invocation
and scoring-job ids ending `:fallback` and reason `judge fallback scoring job`.
The node's `attempt_note`, printed under it by `ergane build status`, begins
`judge fallback: attempt <n> scored on the gateway by <alias>; <reason>` (appended
after any existing note), and the worker logs that note as a WARNING. When the fallback
was unavailable too, it reads `was not scored on the gateway by <alias> either`. A declared
fallback refused after a first-call non-outage refusal is equally visible:
`judge fallback refused: attempt <n>; <reason>` in the note and a WARNING; its
UNAVAILABLE verdict and evaluation retain the refusal reason.

Preflight does not check a subscription judge's fallback alias. A wrong alias
fails closed when the first fallback tries it. Restoring the gateway entry in the
shared registry and any target override is the explicit permanent rollback.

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
A changed flag or JSON field fails closed as UNAVAILABLE, which holds nodes.

The keyless launch and its evaluations share an invocation identity. Evaluations
carry the tested revision, criteria fingerprint, model, effort, backend, route
and supported input, cached-input and output counts. Missing counters, account
totals and charges stay unknown, not zero. Raw stderr, reasoning traces and
account files are not journaled.

Policy: [D-059 and D-100](decisions.md), [Constitution XI](../.specify/memory/constitution.md).
CLI contracts: [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
and [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
