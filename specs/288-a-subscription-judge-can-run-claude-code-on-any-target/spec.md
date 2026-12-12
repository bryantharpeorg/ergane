---
state: draft
depends_on_landed: []
---

# A subscription judge can run Claude Code, on any target

## Scope and authority

On 2026-12-11 Bryan asked, in his words: "i want a claude code judge that works
like the codex judge. i also dont want to keep it to private only. we can expand
to any repos unless theres some security risk." Earlier that evening he had
asked for a small spec adding a Claude-subscription judge backend like Codex's,
with no API spend. Opus runs only on the subscription, never on an Anthropic API
key.

This spec makes exactly two changes:

1. **A third judge backend.** The `judge` persona may declare `agent:
   claude-code` on `route: subscription`. Scoring then runs the unmodified
   `claude` binary headless on the subscription, shaped like the Codex
   subscription judge: the same evidence (the node's diff, its criteria and the
   gate measurements, D-037), the same verdict contract and parser, the same
   failure handling and the same evidence records.
2. **Any target.** A subscription judge, Codex or Claude Code, no longer
   requires a target observed private.

Both change recorded decisions (D-059, and the scorer clauses of D-077 and
D-080) and Constitution Principle XI. The spec's pull request, not a story,
records a new decision, D-099 (a placeholder: it takes the next free number at
the ready flip), and amends Principle XI to 2.23.0. Both need Bryan's approval
of their text (plan, "The spec's pull request").

Out of scope: the live persona registry files (switching the live judge to the
new backend after landing is a release step that needs Bryan's yes), the
behaviour of every builder route and adapter, and the gateway judge's behaviour.

## What happens today

Read at `9fb6090c` on `ergane-buildout`, 2026-12-11:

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
  UNAVAILABLE, and nothing else is tried.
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
  and an unavailable subscription judge cannot pass a node.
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

### What this does not cover

These are plan questions for Bryan, listed and not decided:
- "any target" includes repositories whose merged content other people write.
  On such a target the subscription account processes text the Operator did not
  write. The argument above rests on Ergane's own builders and Ergane's own
  specs (question 1).
- Principle XI requires "the independent gateway judge" before a subscription
  builder lands on Ergane or plate-solver. A Claude Code judge in the live
  registry needs that clause widened, and the same question covers a judge on
  the account a Claude subscription builder also uses (question 2).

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
   the registry is loaded, **Then** it loads. **And** the same entry with a
   fallback, no effort, the effort `minimal`, a timeout of 601 or none, worktree
   scope, a worktree, or the agent `antigravity` with a `gemini-` model is
   refused with `ConfigError`, and a Codex entry with the effort `minimal` still
   loads.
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
   `result` is empty or missing, or with no `session_id`, or a nonzero exit,
   **When** it is scored, **Then** scoring is UNAVAILABLE, an unavailable
   evaluation is recorded, and the stub's text appears in neither the error nor
   the record.
7. **Given** a result whose verdict is not JSON, scores no scenario, or says
   `pass` beside a failing scenario, **When** it is scored, **Then** the verdict
   is not PASS.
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

## Functional Requirements

- **FR-001**: The registry MUST accept a subscription `judge` whose agent is
  `codex` or `claude-code`, with no fallback, a declared effort from that
  runner's own levels (Codex's seven, Claude Code's five), a timeout from 1 to
  600 seconds, read scope and no worktree, and MUST refuse every other agent on
  that route.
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
  file, and MUST NOT use an Anthropic API key, the gateway or any fallback. With
  no token it MUST be UNAVAILABLE before any child starts.
- **FR-006**: It MUST accept only one JSON object of type `result`, subtype
  `success`, `is_error` false, `num_turns` 1 and empty `permission_denials`,
  with a nonempty `result` and `session_id`, from a zero exit. Anything else MUST
  be UNAVAILABLE. It MUST read only those documented fields and `usage`, and
  MUST match no message text.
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

## Out of scope

- **The live registry files.** Switching the shared registry's `judge` to the
  Claude Code entry is an Operator release step that needs Bryan's yes, with
  the model, effort and a timeout of at most 600 seconds he chooses (plan,
  "Release"). A per-target file under `~/.config/ergane/personas.d/` that
  declares its own `judge` replaces the registry's entry whole (D-079), so the
  shared switch never reaches that target. Plate-solver's file does today
  (`bake-072.yaml` and `bake-072b.yaml` link to it); switching it is a step
  for plate-solver's operator or Bryan, not for this spec's Operator.
- **Builders.** No builder route, adapter, target or credential changes. The
  builders keep copying `.credentials.json` as they do today.
- **The gateway judge**, its outage semantics and its default.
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
```
