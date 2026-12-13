---
state: landed
depends_on_landed: []
---

# A subscription judge can run Claude Code, on any target

## Scope and authority

On 2026-12-11 Bryan asked, in his words: "i want a claude code judge that works
like the codex judge. i also dont want to keep it to private only. we can expand
to any repos unless theres some security risk." Earlier that evening he had
asked for a small spec adding a Claude-subscription judge backend like Codex's,
with no API spend. Opus runs only on the subscription, never on an Anthropic API
key. Later that night he answered the plan's questions (plan, "Bryan's answers
(2026-12-11)"): any target, a subscription judge counts as the independent
judge, "Loudly fall back" when it is unavailable, and "glm 5.4 is fine for now"
as the live judge.

This spec makes exactly three changes:

1. **A third judge backend.** The `judge` persona may declare `agent:
   claude-code` on `route: subscription`. Scoring then runs the unmodified
   `claude` binary headless on the subscription, shaped like the Codex
   subscription judge: the same evidence (the node's diff, its criteria and the
   gate measurements, D-037), the same verdict contract and parser, the same
   failure handling and the same evidence records.
2. **Any target.** A subscription judge, Codex or Claude Code, no longer
   requires a target observed private.
3. **A loud gateway fallback.** A subscription judge may declare one gateway
   `fallback:` model. When the subscription judge's first scoring call of an
   attempt ends in an outage, the gateway judge scores the node with that
   model, and the verification record, the node's status line and the worker
   log say so. An isolation refusal never falls back. With none declared,
   nothing changes.

All three change recorded decisions (D-059, and the scorer clauses of D-077
and D-080) and Constitution Principle XI. The spec's pull request, not a story,
records a new decision, D-100, and amends Principle XI to 2.23.0. Bryan
approved the text of both at the ready flip on 2026-12-12 (plan, "The spec's
pull request").

Out of scope: the live persona registry files (the live judge stays the
gateway's `ollama-cloud/glm-5.4`; switching it is decided at release), the
behaviour of every builder route and adapter, and the gateway judge's behaviour.

## What happens today

Read at `9fb6090c` on `ergane-buildout`, 2026-12-11, and re-checked at
`7a29b069`, 2026-12-12, where every file cited below is unchanged:

- **Two judge backends.** `run_judge` (`factory/verify/judge.py:820`) sends a
  `litellm-chat-completions` judge to the gateway and a `codex-subscription`
  judge to `factory/verify/codex_judge.py`. Any other backend is refused.
- **The registry allows only Codex on the subscription.** `_build_persona`
  (`factory/config.py:516`) refuses a subscription `judge` with "subscription
  judging requires codex and no fallback model".
- **The workflow names Codex.** `EpicWorkflow._judge` and `EpicWorkflow._score`
  hard-code the backend `codex-subscription` for every subscription judge, and
  the `run_judge` activity heartbeats only for that backend.
- **The workflow refuses any target not observed private.**
  `EpicWorkflow.run` (`factory/workgraph/workflow.py:1456`) fails an epic with a
  subscription judge unless the forge reports the target `private`. That comes
  from spec 191, D-057 and D-059. D-080 later let subscription builders run on
  public `bryantharpeorg/plate-solver` and kept the gateway judge.
- **An unavailable subscription judge kills the node.** `compose_result`
  (`factory/verify/models.py:1220`) requires actual agreement from a
  subscription judge (`require_judge_pass`, set in `EpicWorkflow._verify`), and
  the registry refuses a subscription judge with a `fallback`. So when the
  subscription window runs out or the token is revoked, every
  subscription-judged node is UNAVAILABLE and then killed. A persona's
  `fallback` is otherwise a second gateway alias: the epic freezes it as the
  persona's second model, and a gateway persona's key may call it.
- **The private rule already refuses its own pilot.** On 2026-12-11
  `gh repo view` reported D-059's pilot target, `bryantharpeorg/paperpelican`,
  as `INTERNAL`, a visibility D-082 admits, so the check refuses it. Ergane
  reads `PRIVATE`, plate-solver `PUBLIC`.
- **The live judge is on the gateway.** At 9:40 PM on 2026-12-11 the shared
  registry's `judge` was `agent: claude-code`, model `ollama-cloud/glm-5.4`, no
  `route` (so the gateway), timeout 3600, skills `code-review`.
- **Claude subscription builders already run.** `ClaudeCodeAdapter`
  (`factory/workgraph/adapter.py:2098`) runs `claude -p` with the persona's
  model and effort (D-085), in a per-node HOME. `attempt_env`
  (`factory/workgraph/adapter.py:1165`) gives a subscription child the worker's
  `CLAUDE_CODE_OAUTH_TOKEN`, the long-lived token `claude setup-token` mints. The
  adapter also copies the operator's `.claude/.credentials.json` into that HOME
  when one is found (`_seed_node_home`, `factory/workgraph/adapter.py:1114`). The judge
  reuses the token path and not the copy (Assumptions).

## Assumptions

### How the Codex judge is closed

What `factory/verify/codex_judge.py` does today, and what the workflow does
around it:

- **Credential.** The child's environment is built from four names only:
  `PATH`, `HOME`, `CODEX_HOME` and `LANG` (`complete`,
  `factory/verify/codex_judge.py:154`). The CLI reads its own saved ChatGPT
  login from the worker's `CODEX_HOME`, `forced_login_method="chatgpt"`, and
  Ergane reads no credential bytes. No provider key reaches it.
- **Configuration.** `--ignore-user-config`, `--ephemeral`,
  `project_doc_max_bytes=0` and `skip_host_skill_discovery`. HOME is the
  worker's real HOME.
- **Tools.** `--sandbox read-only`, `web_search="disabled"`, two tool settings
  off and 21 features disabled, the shell first. Before scoring,
  `_require_tool_isolated_model` (`factory/verify/codex_judge.py:128`) refuses
  a model whose bundled interface is not `code_mode_only`. `_completion`
  (`factory/verify/codex_judge.py:192`) refuses any tool or non-scoring item and
  anything but one complete turn with one message.
- **Files and process.** The working directory is a fresh scratch directory.
  `_invoke_cli` (`factory/verify/codex_judge.py:98`) runs the CLI in its own
  process group, bounds its output at 2 MiB and its time at the declared
  timeout, kills the group on every exit, and never records stderr.
- **Workflow.** No gateway key is minted. The scoring activity is delivered
  once, heartbeats every second against a 15-second timeout, and is cancelled by
  an epic stop. An unavailable subscription judge cannot yield a PASS.
- **Network.** Codex's own model call only. The model has no tool to reach
  anything else.

### What the Claude Code judge must match

At least as closed on every line above, and stricter where Claude Code allows:

- **Credential.** Only the worker's `CLAUDE_CODE_OAUTH_TOKEN`, the token the
  subscription builders use. Ergane never reads, copies or refreshes the
  operator's interactive login: no `.credentials.json` is read or copied. No
  Anthropic API key, gateway token or proxy URL reaches the child, and
  `--setting-sources ""` loads no user, project or local settings file, so no
  key helper from them either. Managed (policy) settings under
  `/etc/claude-code` would still load; writing there takes root on the worker
  host, and the directory is absent there. A worker without the token gets
  UNAVAILABLE, and the transport tries nothing else. A declared gateway
  fallback (US3) is the workflow's, never the transport's.
- **HOME and configuration.** HOME is a fresh, empty directory inside the
  scratch directory. Nothing of the account is on disk there; the token is the
  only thing of the account the child gets. No user, project or local settings
  file, no instruction file, no MCP server, no skill or command, no saved
  session.
- **Instruction files.** Codex is told `project_doc_max_bytes=0`. Claude Code
  is kept from every `CLAUDE.md` three ways. `--setting-sources ""` turns off
  the user, project and local sources, and in 2.1.330 the binary loads
  `CLAUDE.md`, `.claude/CLAUDE.md`, the rules files, `CLAUDE.local.md` and
  `~/.claude/CLAUDE.md` only from those sources. `--safe-mode` disables
  CLAUDE.md and every other customization, and its help says auth works
  normally under it; that help text is the promise, where the binary's
  internals are not. `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1` makes both
  instruction-file loaders return nothing, managed memory included. The one
  source none of them is promised to close is managed settings under
  `/etc/claude-code`, above. The release's real call proves the property on
  the real CLI with a canary `CLAUDE.md` above the scratch directory (plan,
  "Release").
- **Tools.** `--tools ""` offers the model no built-in tool.
  `--strict-mcp-config` with an empty `--mcp-config` is what keeps out the
  account's claude.ai connectors and every other MCP server; `dontAsk` would
  deny them too, but the flag is not redundant and stays. `dontAsk` with
  `--permission-prompts none` denies anything that would prompt. `--max-turns
  1` stops a second turn. A result is refused unless it reports success, one
  turn and no permission denial. There is no model catalog to read, so nothing
  stands in for `_require_tool_isolated_model`; the flags and the result check
  do that work instead.
- **Files and process.** The same `_invoke_cli`: own process group, 2 MiB,
  declared timeout, group killed on every exit, stderr never recorded. The
  scratch directory and HOME are deleted when scoring returns.
- **Network.** Anthropic's endpoints only: the model call and the account
  endpoints Claude Code reaches itself. `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`,
  Claude Code's documented switch, turns off the CLI's auto-update, telemetry
  and error reporting. Codex's judge sets nothing like it.
- **Evidence.** Only Claude Code's documented JSON result fields are read
  (`--output-format json`). No message text is matched (Principle II, D-098).
  Usage counters are recorded and the cost is not.

### Why a subscription judge may score any target

- **The judge reads only what Ergane assembles.** That is the node's own diff,
  written by an Ergane builder in an Ergane worktree, the criteria snapshotted
  from the target's landing branch at dispatch, and the gate output. Agents read
  only merged content (D-080), never an outside pull request, issue or fork.
- **The judge cannot act.** Whatever the evidence says, a tool-free single turn
  can only return a verdict. A steered verdict is the gateway judge's exposure
  too. Deterministic gates and native merge-group checks still decide landing,
  and an unavailable judge cannot pass a node. With a declared fallback, the
  gateway judge's own agreement is required instead.
- **Visibility changes who else can read the same content, not what the judge
  reads.** The judge's output reaches a pull request only as its outcome word.
  `render_pr_body` (`factory/mergequeue/messages.py:52`) carries no feedback
  and no transcript. Its feedback does travel one way: after `screen_feedback`
  (`factory/verify/remediation.py:191`), it is carried into the next builder
  attempt's prompt, and that builder has tools. The gateway judge's feedback
  takes the same path, so the exposure is not new.
- **No target chooses its own judge.** A target's persona file lives beside the
  operator's registry, never in the target repository (D-079).
- **Builders already run on subscriptions on a public target.** D-080's
  builders on plate-solver read the same content with tools. The judge reads
  less, with none.

### What Bryan accepted (2026-12-11)

- **Any target means any target Ergane builds** (question 1, "Yes"). That
  includes repositories whose merged content other people write, so the
  subscription account may process text the Operator did not write. The judge
  cannot act on it, but if such text triggers enforcement, the enforcement
  lands on the one account that also runs operator turns and the Claude
  builders. Bryan accepted that residual risk.
- **A subscription judge is the independent judge** (question 2, "Yes for
  both"). Principle XI's "independent gateway judge" before a subscription
  builder lands on Ergane or plate-solver may be the gateway judge or a D-100
  scorer, Codex or Claude Code. That holds for Codex subscription builders and
  for Claude subscription builders on the judge's own account
  (`haiku-implementer`, `sonnet-implementer`, `opus-closer`). No builder and
  judge pair is refused for sharing a runner or an account.

### Why the fallback reuses `fallback:`

A subscription judge's `fallback` keeps the field's meaning: one gateway alias.
The epic already freezes it as the judge's second model, and the recorded
snapshot already re-validates it. Nothing reads a subscription judge's second
model today, because the registry refuses one. So the fallback needs no new
registry field and no snapshot change. It needs one rule relaxed, the
transports' outages classified where they refuse, one workflow branch, and two
fields on the judge's verdict: whether its UNAVAILABLE was an outage, and why
the gateway scored (plan, "US3 design").

## User Scenarios & Testing

### User Story 1 - Claude Code judges on the subscription, as closed as Codex (Priority: P1)

As the Operator, I can declare the `judge` as `claude-code` on the subscription
route, and every node is scored by `claude` headless on the subscription token,
from the same evidence and under the same verdict contract as the Codex judge,
with no tool, no API key and nothing of the account on disk.

**Independent Test**: With a stub `claude` on `PATH` that records what it was
given and prints a chosen JSON result, score a node through `run_judge`, the
`run_judge` activity and a one-node epic on a target observed private. The stub
receives the declared argv, environment and prompt, and the verdict, the
evaluation record and the launch record follow the result.

**Acceptance Scenarios**:

1. **Given** a `judge` entry with `agent: claude-code`, `route: subscription`,
   a model, a `reasoning_effort` from Claude Code's five levels, a timeout from 1
   to 600, no fallback, `write_scope: read` and `needs_worktree: false`, **When**
   the registry is loaded, **Then** it loads. **And** the same entry with no
   effort, the effort `minimal`, a timeout of 601 or none, worktree scope, a
   worktree, or the agent `antigravity` with a `gemini-` model is refused with
   `ConfigError`, and a Codex entry with the effort `minimal` still loads.
2. **Given** that judge and a stub `claude` on `PATH`, **When** a node is
   scored, **Then** the stub receives exactly these 23 arguments after its own
   name, in this order, each `""` an empty argument of its own: `-p`,
   `--model`, the declared model, `--effort`, the declared effort,
   `--output-format`, `json`, `--tools`, `""`, `--permission-mode`, `dontAsk`,
   `--permission-prompts`, `none`, `--setting-sources`, `""`, `--safe-mode`,
   `--strict-mcp-config`, `--mcp-config`, `{"mcpServers":{}}`,
   `--disable-slash-commands`, `--no-session-persistence`, `--max-turns`, `1`.
   **And** there is no positional prompt, and its stdin carries every
   dispatched scenario and the diff.
3. **Given** a parent environment holding the token, `PATH`, `LANG` and `TERM`,
   and also an Anthropic API key, auth token and base URL,
   `LITELLM_MASTER_KEY`, `OPENAI_API_KEY`, `XDG_CONFIG_HOME` and
   `CLAUDE_CONFIG_DIR`, and a parent HOME holding `.claude/.credentials.json`
   and `.claude/settings.json`, **When** a node is scored, **Then** the stub's
   environment holds exactly `PATH`, `LANG` and `TERM` with the parent's values,
   `HOME`, `CLAUDE_CODE_OAUTH_TOKEN` with the parent's value,
   `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and
   `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, and no other name. **And** its
   HOME is an empty directory inside its working directory, which is neither
   the parent's HOME nor the caller's working directory, both are gone when
   scoring returns, and both planted files are unchanged and were not copied.
4. **Given** no `CLAUDE_CODE_OAUTH_TOKEN` in the worker's environment, **When**
   a node is scored, **Then** scoring is UNAVAILABLE before any child starts,
   one unavailable evaluation is recorded, and no other credential or route is
   tried.
5. **Given** a result of type `result`, subtype `success`, `is_error` false,
   `num_turns` 1, empty `permission_denials`, a verdict in `result`, a
   `session_id`, `usage` counters and a `total_cost_usd`, **When** it is scored,
   **Then** the verdict is PASS. **And** the evaluation record names route
   `subscription`, backend `claude-code-subscription`, the model, the effort, the
   tested revision and the criteria fingerprint, with the session id as its one
   delivery's response id (`deliveries[0].response_id`), prompt tokens as input
   plus cache-creation plus cache-read tokens, completion tokens as output
   tokens, cached input as cache-read tokens and usage `partial`. **And** the cost appears nowhere in it.
6. **Given** output that is not one JSON object, or a result whose type is not
   `result`, whose subtype is not `success`, whose `is_error` is true, whose
   `num_turns` is not 1, whose `permission_denials` is not empty, whose
   `result` is missing or not a string, or with no `session_id`, or a nonzero exit,
   **When** it is scored, **Then** scoring is UNAVAILABLE, an unavailable
   evaluation is recorded, and the stub's text appears in neither the error nor
   the record.
7. **Given** a result whose verdict is empty, is not JSON, scores no scenario,
   or says `pass` beside a failing scenario, **When** it is scored, **Then** the
   verdict is not PASS, and an empty one is a malformed answer to the shared
   parser, not UNAVAILABLE.
8. **Given** a stub that runs past the declared timeout, one that prints more
   than 2 MiB, and one that forks a child, **When** each is scored, **Then** the
   first two are UNAVAILABLE, and the forked child is reaped on timeout,
   cancellation and success.
9. **Given** the backend `claude-code-subscription` with a virtual key, or with
   the gateway route, **When** `run_judge` is called, **Then** it raises
   `ValueError` and no child starts.
10. **Given** the `run_judge` activity scoring with the Claude Code backend
    while the stub sleeps 1.5 seconds, **When** it runs, **Then** it heartbeats
    at least once.
11. **Given** a one-node epic on a target observed private whose judge is the
    Claude Code entry, **When** its node is scored, **Then** the node passes.
    **And** the judge request carries no key, backend
    `claude-code-subscription`, route `subscription`, the declared effort and
    timeout, the launch and the evaluation both name `claude-code-subscription`
    with one invocation id, and the history replays. **And** a Codex judge's
    request still names `codex-subscription`.
12. **Given** `docs/subscription-judge.md` and `docs/architecture.md` §6.2,
    **When** they are read, **Then** they describe the Claude Code entry, its
    argv, its token-only login and its result checks beside Codex's.

### User Story 2 - A subscription judge scores a target of any visibility (Priority: P1)

As the Operator, I can run a Codex or Claude Code subscription judge on a
public, internal or private target, or one whose visibility the forge did not
report, and the epic scores its nodes instead of failing at start.

**Independent Test**: Run a one-node epic with each subscription judge on a
target observed `PUBLIC`, `INTERNAL`, `PRIVATE` and with no visibility reading.
Each scores its node with its own backend and passes, and none fails at start.

**Acceptance Scenarios**:

1. **Given** a one-node epic whose judge is the Codex or the Claude Code
   subscription entry, on a target observed `PUBLIC`, `INTERNAL`, `PRIVATE` or
   with an empty visibility, **When** it runs, **Then** it does not fail at
   start. **And** its node is scored by that judge's backend with no key and
   passes, and the history replays.
2. **Given** a Codex subscription judge on a `PUBLIC` target, **When** the stub
   exits 0 or exits 1, **Then** the node passes or is killed as judge
   unavailable, exactly as on a `PRIVATE` target.
3. **Given** the story's diff, **When** it is read, **Then** it removes the
   refusal "subscription judge requires an observed private target" from
   `EpicWorkflow.run`, and changes no patch marker and no gateway path.
4. **Given** `docs/subscription-judge.md` and `docs/architecture.md` §6.2,
   **When** they are read, **Then** neither says a subscription judge needs an
   observed private target.

### User Story 3 - An unavailable subscription judge falls back to the gateway judge, loudly (Priority: P1)

As the Operator, I can give a Codex or Claude Code subscription judge one
gateway `fallback:` model. A node the subscription judge cannot score on its
first scoring call because of an outage is scored by the gateway judge with
that model instead of being killed. An outage is exactly this set, by Ergane's
own classification where the transport refuses and never by a tool's message
text: the usage window exhausted or rate-limited, an authentication failure or
a revoked or missing token, the CLI missing, crashing or exiting nonzero, its
declared timeout, or its output cap. The node's verification record, its
status line and the worker log all say so. An isolation refusal (the judge
attempted a tool, or Codex sent more than one message, or Claude Code took
more than one turn, reached its one-turn limit or was denied a permission,
read from its result's documented fields although Claude Code then exits
nonzero) never falls back: it stays
UNAVAILABLE as today, and the status line and the worker log say the fallback
was refused. A re-ask that ends UNAVAILABLE also stays as today, so an answer
the subscription judge already gave is never discarded.

**Independent Test**: In a one-node epic whose judge declares a fallback,
make the subscription judge unavailable (Claude Code with no token, or Codex
whose stub exits 1) and script the gateway scoring to pass. The node passes on
the gateway judge's verdict, and the record, the status and a warning say so.
With no fallback declared, after an isolation refusal, or when only a re-ask
is unavailable, the node is killed as it is today.

**Acceptance Scenarios**:

1. **Given** an otherwise valid Codex or Claude Code subscription `judge` entry
   that declares `fallback:` with a model alias, **When** the registry is
   loaded and an epic freezes its judge, **Then** it loads, and the frozen
   judge's second model is that alias. **And** a Codex subscription judge with
   `write_scope: docs` is still refused with `ConfigError`.
2. **Given** that judge, made unavailable (Claude Code with no
   `CLAUDE_CODE_OAUTH_TOKEN`, or Codex whose stub exits 1), in a one-node epic
   whose gateway scoring is scripted to pass, **When** the node is scored,
   **Then** the node passes. **And** the judge's second key request names route
   `gateway`, models exactly the fallback alias, scoring backend
   `litellm-chat-completions`, transition reason `judge fallback scoring job`
   and an invocation id ending `:fallback`. **And** the second judge request
   names backend `litellm-chat-completions`, route `gateway`, the fallback alias
   and a nonempty key, and the history replays.
3. **Given** that fallback, **When** the attempt is recorded, **Then** its
   verification result's judge verdict names the fallback alias as
   `model_alias` and carries a `fallback_reason` beginning with the
   subscription backend, the subscription model and `unavailable: `, and
   `judge_unavailable` is false. **And** the journal holds one unavailable
   evaluation with route `subscription` and that judge's backend.
4. **Given** that fallback, **When** the epic's status is queried, **Then** the
   node's `attempt_note`, the line `ergane build status` prints under the node,
   begins `judge fallback: attempt 1` and names the fallback alias and the same
   reason. **And** the run logged a WARNING carrying that note.
5. **Given** a fallback verdict that fails a scenario, or a gateway judge that
   is itself unavailable, **When** the node is scored with one attempt allowed,
   **Then** the node does not pass, and its judge verdict still carries
   `fallback_reason`.
6. **Given** an unavailable subscription judge that declares no fallback,
   **When** the node is scored, **Then** there is exactly one judge request and
   no judge key request with route `gateway`, the node is killed with
   `judge_unavailable`, its `attempt_note` is empty and no fallback warning is
   logged, as today.
7. **Given** an epic stop while a subscription judge that declares a fallback
   is scoring, **When** the scorer is cancelled, **Then** no judge key request
   has route `gateway` and no fallback runs.
8. **Given** a verification result whose judge verdict carries a
   `fallback_reason`, one whose UNAVAILABLE verdict has `subscription_outage`
   true, and one with neither, **When** each is recorded in the evidence store
   and read back, **Then** each reads back equal to what was recorded, and the
   stored judge JSON holds the keys `fallback_reason` and `subscription_outage`
   in all three. **And** a stored judge JSON with both keys removed, as in a
   row written before this story, reads back with `fallback_reason` None and
   `subscription_outage` false.
9. **Given** `docs/subscription-judge.md` and `docs/architecture.md` §6.2,
   **When** they are read, **Then** they describe the declared gateway
   fallback, which unavailability falls back and that an isolation refusal
   never does, where it is reported, and that without one an unavailable
   subscription judge stays UNAVAILABLE. **And** `docs/subscription-judge.md`
   no longer says the gateway returns "never an automatic fallback", nor that
   an outage always fails verification, and §6.2 no longer says every new
   command is behind a patch marker.
10. **Given** a subscription judge that declares a fallback, whose first
    scoring call returns a failing verdict contradicting a gate the attempt
    recorded PASS, so that it is re-asked, and whose re-ask exits 1, **When**
    the node is scored with one attempt allowed, **Then** no judge key request
    has route `gateway`, the node is killed with `judge_unavailable`, its
    verdict carries no `fallback_reason`, and its `attempt_note` is empty, as
    today.
11. **Given** a subscription judge that declares a fallback and refuses for
    isolation (a Codex stub that emits a tool item in its scoring turn, or a
    Claude Code stub that prints an `error_max_turns` result with `is_error`
    true, `num_turns` 1 and one permission denial and then exits 1, as the CLI
    does), **When** the node is scored with one attempt allowed, **Then** no judge key
    request has route `gateway`, the node is killed with `judge_unavailable`,
    its verdict carries no `fallback_reason` and `subscription_outage` false,
    its `attempt_note` begins `judge fallback refused: attempt 1` and names the
    refusal's reason, and the run logged a WARNING carrying that note. **And**
    each transport's `JudgeUnavailableError` has `outage` true for a missing
    token, a CLI that cannot start, a nonzero exit, the timeout, the output
    cap and a failed turn the CLI reports, Claude Code's exit 1 after a
    `success` result with `is_error` true or after output that is not JSON
    included, and false for an isolation refusal, `error_max_turns` and output
    from a zero exit that is not the CLI's documented shape, Claude Code's
    exit 1 after an `error_max_turns` result, a permission denial or
    `num_turns` 2 included.

## Functional Requirements

- **FR-001**: The registry MUST accept a subscription `judge` whose agent is
  `codex` or `claude-code`, with a declared effort from that runner's own
  levels (Codex's seven, Claude Code's five), a timeout from 1 to 600 seconds,
  read scope and no worktree, and MUST refuse every other agent on that route.
  It MUST leave the judge's fallback rule as it is; FR-016 changes that rule.
- **FR-002**: A new transport, `factory/verify/claude_judge.py`, MUST expose
  `BACKEND = "claude-code-subscription"` and `complete(prompt, *, model_alias,
  reasoning_effort, timeout)`, returning the shared `Completion` or raising the
  shared `JudgeUnavailableError`, as the Codex transport does.
- **FR-003**: It MUST run `claude` with exactly this argv, in this order, each
  `""` an empty argument of its own: `claude`, `-p`, `--model`, the declared
  model, `--effort`, the declared effort, `--output-format`, `json`, `--tools`,
  `""`, `--permission-mode`, `dontAsk`, `--permission-prompts`, `none`,
  `--setting-sources`, `""`, `--safe-mode`, `--strict-mcp-config`,
  `--mcp-config`, `{"mcpServers":{}}`, `--disable-slash-commands`,
  `--no-session-persistence`, `--max-turns`, `1`. It MUST pass the prompt on
  stdin, with the Codex transport's instruction to score only the supplied
  evidence.
- **FR-004**: It MUST build the child's environment from the builders'
  passthrough names (`PATH`, `LANG` and `TERM`, each only when the worker has
  it), `HOME` set to a fresh empty directory inside a fresh scratch working
  directory, `CLAUDE_CODE_OAUTH_TOKEN`,
  `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1` and
  `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`, and nothing else, and MUST delete the
  scratch directory when scoring returns.
- **FR-005**: It MUST authenticate only with the worker's
  `CLAUDE_CODE_OAUTH_TOKEN`. It MUST NOT read, copy or refresh any saved login
  file, and MUST NOT use an Anthropic API key, the gateway or any other
  credential. With no token it MUST be UNAVAILABLE before any child starts. A
  declared gateway fallback (FR-017) is the workflow's, never the transport's.
- **FR-006**: It MUST accept only one JSON object of type `result`, subtype
  `success`, `is_error` false, `num_turns` 1 and empty `permission_denials`,
  with a string `result` and a nonempty `session_id`, from a zero exit. An
  empty `result` MUST go to the shared parser as a malformed answer, as
  Codex's empty message does. Anything else MUST be UNAVAILABLE. It MUST read
  only those documented fields and `usage`, and MUST match no message text.
- **FR-007**: Its `Completion` MUST carry `result` as content and the session id
  as response id, and MUST map `usage` as US1 scenario 5 says, leaving a counter
  unknown when its fields are absent or not counts. It MUST NOT record the cost,
  stderr or the raw output.
- **FR-008**: It MUST reuse the Codex transport's `_invoke_cli` and
  `_unavailable`, so the process group, output bound, timeout and outage
  evidence are the same.
- **FR-009**: `run_judge` MUST send `claude-code-subscription` to the new
  transport with the same refusal of a key or a non-subscription route as
  Codex's, and MUST keep importing each transport inside the call.
- **FR-010**: The workflow MUST pick a subscription judge's backend from its
  agent: `claude-code-subscription` for `claude-code`, and `codex-subscription`
  otherwise, exactly as today. It MUST add no patch marker.
- **FR-011**: The `run_judge` activity MUST heartbeat for both subscription
  backends.
- **FR-012**: `docs/subscription-judge.md` and `docs/architecture.md` §6.2 MUST
  describe the Claude Code judge.
- **FR-013**: `EpicWorkflow.run` MUST NOT refuse a subscription judge for any
  target visibility, observed or not.
- **FR-014**: `docs/subscription-judge.md` and `docs/architecture.md` §6.2 MUST
  NOT say a subscription judge needs an observed private target.
- **FR-015**: The gateway judge, the behaviour of every builder route and
  adapter (the adapter's one token comment excepted), the live registry files,
  `collect_readiness` and the scorer-readiness requirements MUST be unchanged.
- **FR-016**: The registry MUST accept a subscription `judge`, Codex or Claude
  Code, that declares one `fallback` model alias, keeping every other rule of
  FR-001, and the epic MUST freeze that alias as the judge's second model.
- **FR-017**: When a subscription judge's scoring job ends UNAVAILABLE on its
  first scoring call because of an outage, the judge declares a fallback, and
  the epic is not being stopped, the workflow MUST run one more scoring job on
  the gateway route with the fallback alias as its only model. An outage is
  exactly this set: the usage window exhausted or rate-limited, an
  authentication failure or a revoked or missing token, the CLI missing,
  crashing or exiting nonzero, its declared timeout, or its output cap. The
  transport MUST classify it where it refuses, as `outage` on its
  `JudgeUnavailableError`, and the decision MUST NOT read a tool's message
  text (Principle II, D-098). An isolation refusal (a tool or non-scoring
  item, a model that is not tool-isolated, or more than one message from
  Codex; `num_turns` not 1, `error_max_turns` or a permission denial in
  Claude Code's result, read from its documented fields even when Claude Code
  exits nonzero, as it does whenever the result's `is_error` is true), output
  from a zero exit that is not the CLI's documented shape, and a re-ask that
  ends UNAVAILABLE MUST NOT fall back. The fallback job has its own key,
  backend `litellm-chat-completions`, invocation and scoring-job ids ending
  `:fallback`, the transition reason `judge fallback scoring job`, and the
  gateway judge's own retries and re-asks. Its verdict MUST be the attempt's
  verdict, and actual agreement MUST still be required, so a failing or
  unavailable fallback cannot yield a PASS. With no fallback declared, after a
  non-outage refusal, or on any error that propagates today, the node's
  verdict MUST be exactly today's. It MUST add no patch marker.
- **FR-018**: A fallback MUST be loud. The attempt's judge verdict MUST carry
  `fallback_reason`, reading `<subscription backend> <subscription model>
  unavailable: <Ergane's unavailable reason>`, with the fallback alias as its
  `model_alias`. An UNAVAILABLE verdict MUST carry `subscription_outage`, true
  only for a subscription transport's outage. The evidence store MUST write
  `fallback_reason` (`null` when absent) and `subscription_outage` in every
  stored judge verdict and read both back. The workflow MUST append the note
  `judge fallback: attempt <n> scored on the gateway by <alias>;
  <fallback_reason>` to the node's `attempt_note`, after any note it already
  holds, and log that note as a warning. A declared fallback that a non-outage
  refusal on the first call keeps from running MUST be as loud: the workflow
  MUST append `judge fallback refused: attempt <n>; <subscription backend>
  <subscription model> unavailable: <Ergane's unavailable reason>` the same
  way and log it as a warning. The verification row's `persona`, `model_alias`
  and `route`, which name the builder, MUST NOT change meaning.
- **FR-019**: `docs/subscription-judge.md` and `docs/architecture.md` §6.2 MUST
  describe the declared gateway fallback, which unavailability falls back, and
  where it is reported.

## Out of scope

- **The live registry files.** The live judge stays the gateway's
  `ollama-cloud/glm-5.4` (Bryan, 2026-12-11: "glm 5.4 is fine for now").
  Switching the shared registry's `judge` to a subscription entry is an
  Operator release step decided at release, with the model, effort, a timeout
  of at most 600 seconds and the fallback alias Bryan chooses then, outside
  the builders' model family (plan, "Release"). A per-target file under
  `~/.config/ergane/personas.d/` that declares its own `judge` replaces the
  registry's entry whole (D-079), so the shared switch never reaches that
  target. Plate-solver's file does today
  (`bake-072.yaml` and `bake-072b.yaml` link to it); switching it is a step
  for plate-solver's operator or Bryan, not for this spec's Operator.
- **Builders.** No builder route, adapter, target or credential changes. The
  builders keep copying `.credentials.json` as they do today.
- **The gateway judge**, its outage semantics and its default. US3 runs it
  unchanged as the fallback.
- **Dormant scorer checks.** `collect_readiness` and the scorer-readiness
  requirements in `factory/activities/verify_activities.py` still name Codex as
  the only subscription scorer. Nothing in production calls the first or sets
  the second (plan, "Deliberately unchanged").

## Work Graph

```yaml
US1:
  depends_on: []
  implements: [FR-001, FR-002, FR-003, FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-011, FR-012, FR-015]
  consumes: {}
US2:
  depends_on: []
  depends_on_merged: [US1]
  implements: [FR-013, FR-014]
  consumes:
    US1: [factory/workgraph/workflow.py, docs/subscription-judge.md, docs/architecture.md, tests/test_288_us1_claude_code_judges_on_the_subscription.py]
US3:
  depends_on: []
  depends_on_merged: [US1, US2]
  implements: [FR-016, FR-017, FR-018, FR-019]
  consumes:
    US1: [factory/config.py, factory/workgraph/workflow.py, factory/verify/claude_judge.py, factory/activities/verify_activities.py, tests/test_codex_judge.py, tests/test_288_us1_claude_code_judges_on_the_subscription.py]
    US2: [factory/workgraph/workflow.py, docs/subscription-judge.md, docs/architecture.md, tests/test_subscription_judge_workflow.py]
```
