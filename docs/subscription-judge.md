# Subscription-backed scoring

This is an explicit alternative for the `judge` persona, not a builder adapter
or a landing-policy change. The default gateway judge remains unchanged.
Enable only on a trusted worker with a saved Codex ChatGPT login and an observed
private target. Do not put account credentials or live account tests in CI.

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

The keyless launch and its evaluations share an invocation identity. Evaluations
carry the tested revision, criteria fingerprint, model, effort, backend, route
and supported input, cached-input and output counts. Missing counters, account
totals and charges stay unknown, not zero. Raw stderr, reasoning traces and
account files are not journaled.

Policy: [D-059](decisions.md), [Constitution XI](../.specify/memory/constitution.md).
CLI contracts: [non-interactive mode](https://learn.chatgpt.com/docs/non-interactive-mode)
and [configuration reference](https://learn.chatgpt.com/docs/config-file/config-reference).
