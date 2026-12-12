# Plan: A subscription judge can run Claude Code, on any target

## Reviewed source

Reviewed at `9fb6090cb04fde233a992d7f7529f9ae73376dc2` on `ergane-buildout`
(#1008), and re-checked at the ready flip at
`7a29b06958cc67c88a02d01196f8bb521e75ca0c` (#1017). There no cited factory
file, test or doc has changed, save `EXPECTED_CORPUS_SIZE` and spec 286's own
D-099 entry; `operator/turns.py` still passes `--max-turns` and reads the same
five result fields; and every anchor resolves to its symbol. Recheck every
anchor by its symbol at your assignment base; the line numbers are hints.

- `_build_persona` (`factory/config.py:516` — `_build_persona`) holds the
  judge's subscription rule: agent `codex`, no fallback, an effort from
  `codex_judge.EFFORTS`, a timeout from 1 to 600, read scope, no worktree.
  Claude Code's five levels are `CLAUDE_CODE_EFFORTS` (`factory/config.py:166`).
- The Codex transport: `complete` (`factory/verify/codex_judge.py:154` —
  `complete`), `_invoke_cli` (`factory/verify/codex_judge.py:98` —
  `_invoke_cli`), `_unavailable` (`factory/verify/codex_judge.py:60` —
  `_unavailable`) and `_completion` (`factory/verify/codex_judge.py:192` —
  `_completion`). `OUTPUT_LIMIT` (`factory/verify/codex_judge.py:22`) is 2 MiB.
- `run_judge` (`factory/verify/judge.py:901` — `run_judge`) picks the transport,
  importing `factory.verify.codex_judge.complete` inside the call.
- The workflow: the private-target refusal in `EpicWorkflow.run`
  (`factory/workgraph/workflow.py:1456` — `run`); the literal
  `codex-subscription` in `EpicWorkflow._judge`
  (`factory/workgraph/workflow.py:4293` — `_judge`) and twice in
  `EpicWorkflow._score` (`factory/workgraph/workflow.py:4505` — `_score`,
  `factory/workgraph/workflow.py:4517` — `_score`). The scorer's heartbeat
  timeout is `_SUBSCRIPTION_JUDGE_HEARTBEAT_TIMEOUT`
  (`factory/workgraph/workflow.py:537`), 15 seconds.
- The activity: `run_judge` (`factory/activities/verify_activities.py:713` —
  `run_judge`) heartbeats only when `request.backend == "codex-subscription"`.
- The builders' Claude path: `DEFAULT_EXECUTABLE` (`factory/workgraph/adapter.py:153`)
  is `claude`; `CLAUDE_CODE_OAUTH_TOKEN` (`factory/workgraph/adapter.py:159`)
  names the token; `PASSTHROUGH_ENV` (`factory/workgraph/adapter.py:149`) is
  `PATH`, `LANG`, `TERM`; `attempt_env` (`factory/workgraph/adapter.py:1211` —
  `attempt_env`) gives a subscription child the token; `_seed_node_home`
  (`factory/workgraph/adapter.py:1144` — `_seed_node_home`) copies the
  operator's credential file when one is found.
- Key issuance mints no key for a subscription route, whatever the backend:
  `_is_subscription_persona` (`factory/activities/usage_activities.py:232` —
  `_is_subscription_persona`). The launch record's runner is the scoring
  backend (`issue_attempt_key`, `factory/activities/usage_activities.py:329` —
  `issue_attempt_key`).
- The pull request body carries the judge's outcome and no feedback
  (`render_pr_body`, `factory/mergequeue/messages.py:52` — `render_pr_body`).
- For US3: `EpicWorkflow._judge` (`factory/workgraph/workflow.py:4231` —
  `_judge`) mints one lease per scoring job, runs the re-ask loop and tears the
  lease down; its ids and transition reason are set at
  `factory/workgraph/workflow.py:4313` — `_judge`. `compose_result`
  (`factory/verify/models.py:1220` — `compose_result`) needs actual agreement
  when `require_judge_pass` is set, which `EpicWorkflow._verify` does for every
  subscription-judged epic (`factory/workgraph/workflow.py:4160` — `_verify`).
  `JudgeVerdict` (`factory/verify/models.py:785` — `JudgeVerdict`) ends with
  `gates_shown`, which `_judge_to_dict` (`factory/verify/store.py:1354` —
  `_judge_to_dict`) writes in both directions and `_judge_from_dict`
  (`factory/verify/store.py:1377` — `_judge_from_dict`) reads. The row's
  `persona`, `model_alias` and `route` name the builder
  (`factory/verify/models.py:1150` — `VerificationResult`). The status query's
  `attempt_note` (`factory/workgraph/workflow.py:847` — `NodeStatus`) is
  printed under the node by `_attempt_note_lines`
  (`factory/cli/nouns/build.py:870` — `_attempt_note_lines`).
- For US3's outage classification: `JudgeUnavailableError`
  (`factory/verify/judge_transport.py:10` — `JudgeUnavailableError`) carries a
  message and deliveries and nothing else. `_read_bounded`
  (`factory/verify/codex_judge.py:67` — `_read_bounded`) raises the output
  bound; `_invoke_cli` raises the nonzero exit, the timeout and the start
  failure; `_completion` raises "CLI reported a failed turn" for an `error` or
  `turn.failed` event (`factory/verify/codex_judge.py:219` — `_completion`).
  The `run_judge` activity turns every `JudgeUnavailableError` into an
  `ApplicationError` of type `JUDGE_UNAVAILABLE` with no detail, and
  `EpicWorkflow._score` (`factory/workgraph/workflow.py:4458` — `_score`)
  turns that into the UNAVAILABLE verdict.

## Measured facts

- **Claude Code's flags, measured 2026-12-08** (spec 282's plan, "Measured
  facts"): `claude --version` is `2.1.330 (Claude Code)`. `claude -p`
  accepted `--setting-sources ""`, which loads no settings file, and
  `--permission-prompts none`, which denies anything that would prompt.
  `--permission-mode dontAsk`, `--strict-mcp-config`, `--mcp-config`,
  `--effort` and `--output-format json` are in its help. `--max-turns` is not:
  the option table defines it with `.hideHelp()`. It exists, and
  `operator/turns.py` passes it in production.
- **The JSON result, measured 2026-12-08**: one object with `type` `result`,
  `subtype` `success`, `is_error` false, `session_id`, `num_turns`,
  `total_cost_usd`, `permission_denials` (a list) and `usage` with
  `input_tokens`, `output_tokens`, `cache_read_input_tokens` and
  `cache_creation_input_tokens`. `operator/turns.py` reads five of them today.
- **Read from the installed binary, not run, 2026-12-11.** The option table of
  `~/.local/share/claude/versions/2.1.330` lists `--tools <tools...>`
  ("Built-in tools to make available: "" for none"), `--disable-slash-commands`
  ("Disable all skills and commands"), `--no-session-persistence` ("Don't save
  sessions to disk") and `--max-turns <turns>` ("Stop after this many turns").
  Its `--bare` help says "Anthropic auth is strictly ANTHROPIC_API_KEY or
  apiKeyHelper via --settings (OAuth and keychain are never read)". Its result
  object is built with `result`, `num_turns` and `is_error`, and the binary
  names `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`. When `--max-turns` stops a
  run, the binary builds the result with subtype `error_max_turns`, `is_error`
  true and `num_turns` set to its turn count. The release check confirms the
  argv and the fields on a real call.
- **The exit rule, read from the same binary, not run, 2026-12-12.** In print
  mode it exits 1 whenever the last message is a result whose `is_error` is
  true, after `--output-format json` has written that result to stdout. The
  error subtypes it builds (`error_during_execution`, `error_max_turns`,
  `error_max_budget_usd`) set `is_error` true. A tool call, denied or not,
  needs a second turn, which `--max-turns 1` stops as `error_max_turns`. So a
  Claude Code isolation refusal reaches Ergane as exit status 1 with its
  result on stdout ("The outage classification"); `_completion`'s zero-exit
  checks stay for any that does not.
- **Instruction files, read 2026-12-11, not run.** `claude --help` (2.1.330)
  lists `--safe-mode`: it starts "with all customizations (CLAUDE.md, skills,
  installed plugins, hooks, MCP servers, custom commands and agents, …)
  disabled", while "Auth, model selection, built-in tools and plugins, and
  permissions work normally"; admin-managed (policy) settings still apply. In
  the binary, the per-directory loader reads `CLAUDE.md`, `.claude/CLAUDE.md`
  and the rules files only when the project source is on, and
  `CLAUDE.local.md` only when the local source is on; the user loader reads
  `~/.claude/CLAUDE.md` only when the user source is on. `--setting-sources ""`
  leaves only the flag and policy sources. Both loaders return nothing first
  when `CLAUDE_CODE_DISABLE_CLAUDE_MDS` is set, before the managed memory is
  read. On the worker host, the live worker has no `TMPDIR`, so the scratch
  directory is under `/tmp`; neither `/tmp/CLAUDE.md` nor `/CLAUDE.md` exists,
  and `/etc/claude-code` (managed settings and memory) does not exist.
- **Per-target judges, read 2026-12-11.**
  `~/.config/ergane/personas.d/plate-solver.yaml` declares its own `judge` (`agent: claude-code`, no route,
  `ollama-cloud/glm-5.4`, timeout 3600); `bake-072.yaml` and `bake-072b.yaml`
  are links to it. Under D-079 a target file's persona replaces the registry's
  entry of the same name whole, so plate-solver's judge is that file's, not the
  shared registry's.
- **The token in an empty HOME.** On 2026-11-23 the Operator ran
  `claude -p --model haiku` in an empty HOME with only `CLAUDE_CODE_OAUTH_TOKEN`
  set, after the worker's token was replaced, and it authenticated. The revoked
  token had been refused.
- **Targets, read 2026-12-11** with `gh repo view`: `bryantharpeorg/ergane`
  `PRIVATE`, `bryantharpeorg/plate-solver` `PUBLIC`,
  `bryantharpeorg/paperpelican` `INTERNAL`.
- **The live registry, read 2026-12-11:** `judge` is `agent: claude-code`,
  `model: ollama-cloud/glm-5.4`, no `route`, `timeout: 3600`,
  `skills: [code-review]`. `haiku-implementer` is `claude-code` on
  `subscription`, `claude-haiku-5-5`, effort `xhigh`; `sonnet-implementer` is
  the same with `claude-sonnet-5-5`; `opus-closer` declares the legacy
  `agent: subscription`, which `derive_agent_and_route` loads as `claude-code`
  on `subscription`, with `claude-opus-5`. `implementer`, `closer` and
  `debugger`, and plate-solver's `implementer`, are `codex` on
  `subscription`, `gpt-6.1-sol`.

## The spec's pull request

The pull request that lands this trio, not any story:

- moves `EXPECTED_CORPUS_SIZE` (`tests/test_218_profile_validator.py:18`) from
  257 to 258, since spec 286's trio (#1012) took 257;
- appends the decision below to `docs/decisions.md` as D-100. #1005 took D-098
  and spec 286's ready flip (#1012) took D-099, so the draft's placeholder
  D-099 became D-100 at the flip, everywhere in this trio;
- amends Constitution Principle XI to 2.23.0 with the paragraph below;
- edits `tests/test_190_us3_governance.py` the way #1005 did for 2.22.0. In
  `test_d057_appends_after_d056_and_keeps_the_private_cell_closed`,
  `"**Version**: 2.22.0 |"` becomes `"**Version**: 2.23.0 |"`. In
  `test_d098_a_test_never_spells_out_a_third_party_tools_message`, the
  version-line pin becomes the history note `"2.22.0 — D-098:"`. The four
  comments that say D-098 (2.22.0) is the current version name D-100 (2.23.0).
  A new `test_d100_…` checks the entry, the paragraph and the version line;
- keeps every phrase that test pins, byte for byte: "independent gateway
  judge", "Claude/gateway rollback", D-077's sentence naming "the exact
  organization-owned private `bryantharpeorg/ergane`", and "`bryantharpeorg/ergane`
  still requires observed private visibility. No other target, public or
  private". The 2.23.0 note goes before `2.22.0 —` without reflowing any later
  line, because `test_d078_…` compares the history after `(2.17.0 —` byte for
  byte.

Bryan approved the text of both at the ready flip on 2026-12-12 (answer 5).
Answers 1 to 3 are folded into both below. No story writes
`docs/decisions.md`, `.specify/memory/constitution.md` or
`tests/test_190_us3_governance.py`.

### Draft decision

```markdown
## D-100 · A subscription judge may run Claude Code as well as Codex, on any target, with a loud gateway fallback (decided)

**Date**: 2026-12-12

**Source**: Bryan, 2026-12-11

**Decision**: Constitution Principle XI is amended (2.23.0). Four things change
for the `judge` persona's subscription route, and nothing else:
- A judge may declare `agent: claude-code` on `route: subscription`, beside
  `agent: codex`. It is a completion transport at the same scoring seam: the
  same ordered criteria, measurements and diff, the same strict parser and
  bounded re-asks, a declared model and effort, a timeout of 1–600 seconds,
  read scope and no worktree. It runs the unmodified `claude` binary headless
  with no tool offered, no user, project or local settings file, no
  `CLAUDE.md`, no MCP server, no skill and no saved session, in an empty
  scratch home, one turn at most. It authenticates only with the
  worker-declared `CLAUDE_CODE_OAUTH_TOKEN` the subscription builders use.
  Ergane never reads, copies or refreshes the operator's interactive login,
  and never uses an API key.
- A subscription judge, Codex or Claude Code, may score any target Ergane
  builds; it no longer requires a target observed private. This supersedes
  D-059's "refuses a subscription scorer for targets not observed private";
  the words "for private work" in D-059's "Live account-backed scoring stays
  on the trusted operator host for private work, outside CI", whose rest
  stands (live account-backed scoring stays on the trusted operator host,
  outside CI); and the scorer clause in the lists of what D-077 and D-080 left
  unchanged.
- Either scorer, like the gateway judge, is the independent judge D-077 and
  D-080 require before a subscription builder lands. That holds for Codex
  subscription builders and for Claude subscription builders on the scorer's
  own account. No builder and judge pair is refused for sharing a runner or an
  account.
- A subscription judge may declare one gateway `fallback` model. When the
  subscription scorer's first scoring call of an attempt ends in an outage
  (its window exhausted or rate-limited, an authentication failure or a
  revoked or missing token, the CLI missing, crashing or exiting nonzero, its
  timeout or its output cap, as Ergane classifies it where the transport
  refuses, never from a tool's message text), the gateway judge scores the
  node with that model, in a scoring job of its own. An isolation refusal (a
  tool attempt, a second message or turn, a permission denial, read from the
  CLI's documented result fields even when it exits nonzero) never falls
  back: it stays UNAVAILABLE, a security signal, and is reported as a refused
  fallback. Neither does a re-ask that ends UNAVAILABLE, so an answer the
  scorer already gave is never discarded. The fallback is never silent: the
  verification record names the model that scored and the unavailable reason,
  the node's status shows it, and the worker logs a warning. Actual judge
  agreement is still required, so an unavailable or failing fallback cannot
  yield a PASS. With no fallback declared, an unavailable scorer stays
  UNAVAILABLE. This supersedes D-059's "no fallback" for a declared gateway
  fallback, and Principle XI's "without provider keys or fallback" to the same
  extent.

Unchanged:
- the gateway judge is the default; switching the live registry's judge is an
  Operator step decided at release;
- no judge's outage yields a PASS, and the subscription transports themselves
  try no other credential or provider;
- deterministic gates, native merge-group checks and protected landing; the
  judge never runs in CI;
- every builder route and target of D-077 and D-080, D-057's PaperPelican cell
  and D-079; account usage stays unknown where unavailable;
- no raw stderr, transcript, cost or credential is recorded.

**Why**: Bryan, 2026-12-11: "i want a claude code judge that works like the
codex judge. i also dont want to keep it to private only. we can expand to any
repos unless theres some security risk." Asked whether that means any target,
whether a subscription scorer counts as the independent judge, and what
happens when the shared window runs out, he answered "Yes", "Yes for both" and
"Loudly fall back". The judge reads only what Ergane assembles: a diff an
Ergane builder wrote, criteria from the target's landing branch and Ergane's
gate output, never an outside pull request, issue or fork. It holds no tool,
so the content can at most steer a verdict, which the gateway judge is exposed
to as well and the gates and merge-group checks still bound. Visibility
decides who else can read that content, not what the judge reads, and a pull
request carries only the judge's outcome. The private rule had already
drifted: D-059's own pilot, PaperPelican, now reads internal and is refused by
it. Bryan accepted the residual: on a target whose merged content others
write, enforcement that text triggers lands on the account that also runs
operator turns and the Claude builders. Spec 288 lands the code.
```

### Draft Principle XI paragraph

Appended after D-080's paragraph, which stays as it is:

```markdown
D-100 widens the scoring-only exception, and nothing else. An operator may
select a Codex/subscription or a Claude Code/subscription **scorer** for any
target; observed visibility no longer decides it. Either scorer declares model,
reasoning effort and a timeout of at most 600 seconds, runs tool-free on the
evidence Ergane assembles, and may declare one gateway fallback model. When the
scorer's first call of an attempt is an outage, the gateway judge scores with
that model, and the fallback is recorded, shown on the node and logged, never
silent; an isolation refusal never falls back, and with none declared an
unavailable scorer stays unavailable. Actual judge agreement is required
either way. The Claude Code scorer authenticates only with the
worker-declared long-lived token the subscription builders use, in an empty
scratch home, and never with the operator's interactive login or an API key.
Either scorer may be the independent judge a subscription builder's landing
requires, including on the account a Claude subscription builder also uses,
and is "the independent gateway judge" D-077 and D-080 require; its declared
gateway fallback is the one exception to "without provider keys or fallback"
above. Builder routes, targets and landing are unchanged.
```

The version line's new note: `2.23.0 — D-100: Principle XI widens the
scoring-only exception to a Claude Code/subscription scorer and to any target,
lets either scorer be the independent judge, and lets it declare a loud
gateway fallback for an outage, never for an isolation refusal; builder routes
and targets are unchanged.`

## Dispatch

Three stories. The preferred change is 65,536 bytes, and the refusal is above
98,304 (`diff_refusal_bytes` in `ergane.yaml`). Comparables, measured with
`git show --format= <sha> | wc -c`: 191 US1, which landed the Codex judge,
79,344 bytes, 68,790 of them code, tests and docs; 284 US1 13,303 bytes; 287
US1 53,021 bytes, 43,802 of them evidence. 285's stories ran 6% to 74% over
their estimates.

| Story | Estimate | Comparable |
| --- | --- | --- |
| US1 the Claude Code transport | 32 to 42 KB | 191 US1 less its workflow, parser and journal work; the transport reuses Codex's process code |
| US2 any target | 7 to 11 KB | five deleted lines, one test branch, one test module, two doc lines |
| US3 the loud fallback | 38 to 48 KB | one rule clause, the outage classification at seven refusal sites, Claude Code's failed-process read and the activity, two verdict fields, one workflow branch, one test module, two doc paragraphs |

US1's parts: `claude_judge.py` 6 to 9 KB; its test module 14 to 20 KB (the
review's estimate is 19 to 20); the registry, `run_judge`, workflow, activity
and comment edits about 6 to 7 KB with diff context; docs about 3 to 4 KB;
evidence at most 4 KB (trap 14). US1's top is plain: about 41 to 42 KB, and at
285's worst overrun (74%) about 71 to 73 KB, over the preferred 65,536 and
under the 98,304 refusal. Trap 14's evidence cap is firm. Merging US2 into US1
would be worse, so the split stays. US2 starts once US1 is merged:
both write `factory/workgraph/workflow.py` and the two docs, and US2's test
imports US1's stub.

The fallback (answer 3) is its own story, US3, not part of US1. Its parts:
the workflow branch, the refused branch, the note helper and the per-persona
check about 6 to 7 KB with diff context; the outage classification in
`judge_transport.py`, `codex_judge.py`, `claude_judge.py` and the activity,
Claude Code's failed-process read and `_invoke_cli`'s opt-in included, about
6 to 7 KB; the rule clause, the two verdict fields and their four store
lines about 3 KB; docs about 3 KB; one replaced test case; its test module 19
to 23 KB, its exit-1 cases included; evidence at most 4 KB. Review 2 put the
story, before the classification and the refused branch, at about 25 to 33
KB; this adds them, and review 3's failed-process read adds about 2 KB. That
is about 38 to 48 KB plain, under the preferred 65,536; at 285's worst
overrun (74%) about 84 KB, over it and under the 98,304 refusal, like US1's
top. In US1 it would push US1 past the refusal at that
overrun. US3 needs none of US2's behaviour, but it waits on US2's merge: both
write `factory/workgraph/workflow.py`, `docs/subscription-judge.md` and the
one paragraph of `docs/architecture.md` §6.2, so whichever landed second would
be rejected for the other's change. The deriver would infer that edge from
the shared task slices anyway (declaration order); it is declared so the order
is visible. Build all three on the registry's implementer.

## US1 design

### The transport, `factory/verify/claude_judge.py`

A completion transport like `codex_judge.py`, not a builder adapter. It imports
`_invoke_cli` and `_unavailable` from `factory.verify.codex_judge`,
`DEFAULT_EXECUTABLE`, `CLAUDE_CODE_OAUTH_TOKEN` and `PASSTHROUGH_ENV` from
`factory.workgraph.adapter`, `CLAUDE_CODE_EFFORTS` from `factory.config`, and
`Completion` from `factory.verify.judge_transport`.

```python
BACKEND = "claude-code-subscription"

async def complete(prompt, *, model_alias: str, reasoning_effort: str, timeout: float):
    if not model_alias or reasoning_effort not in CLAUDE_CODE_EFFORTS or not 0 < timeout <= 600:
        raise ValueError("subscription judge needs a model, reasoning effort and timeout in (0, 600]")
    token = os.environ.get(CLAUDE_CODE_OAUTH_TOKEN)
    if not token:
        raise _unavailable("subscription token is not configured")
    with tempfile.TemporaryDirectory(prefix="ergane-judge-") as working:
        home = Path(working) / "home"
        home.mkdir(mode=0o700)
        env = {name: os.environ[name] for name in PASSTHROUGH_ENV if os.environ.get(name)}
        env.update({"HOME": str(home), CLAUDE_CODE_OAUTH_TOKEN: token,
                    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
                    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1"})
        instruction = (<the Codex transport's instruction, word for word>
                       + "\n\n".join(message["content"] for message in prompt.messages))
        stdout = await _invoke_cli(_argv(model_alias, reasoning_effort), env=env,
                                   cwd=working, prompt=instruction.encode("utf-8"),
                                   timeout=timeout)
        return _completion(stdout)
```

The argv, exactly, in this order (24 elements; spec FR-003 and US1-S2 carry
the same list, because the judge sees those and not this plan):

```python
[DEFAULT_EXECUTABLE, "-p", "--model", model_alias, "--effort", reasoning_effort,
 "--output-format", "json", "--tools", "", "--permission-mode", "dontAsk",
 "--permission-prompts", "none", "--setting-sources", "", "--safe-mode",
 "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}',
 "--disable-slash-commands", "--no-session-persistence", "--max-turns", "1"]
```

`_completion(stdout)` reads one JSON object and refuses, through
`_unavailable` with Ergane's own reason, each of these, checked in this order
(US3 classifies them by it, a failed process's printed result included, so
the isolation checks come before the failed-turn check): output that is not
one JSON object; `type` not `result`;
`num_turns` not exactly the int 1; `permission_denials` not exactly `[]`;
`subtype` not `success` or `is_error` not exactly `False`; `result` not a
string; `session_id` not a nonempty string. An empty `result` is not refused:
it is returned as the content, and the shared parser treats it as a malformed
answer, re-asked or failed, as it does Codex's empty message. It then
returns:

```python
Completion(document["result"], response_id=session_id,
           prompt_tokens=<fresh + written + read, or None if any is None>,
           completion_tokens=counter("output_tokens"),
           deliveries=(JudgeDelivery(1, "delivered", response_id=session_id),),
           cached_input_tokens=counter("cache_read_input_tokens"))
```

`counter(name)` re-implements the rule of the `counter` nested inside Codex's
`_completion`, which cannot be imported: the value when it is an `int` of 0 or
more, else `None`. `fresh`, `written` and `read` are `input_tokens`,
`cache_creation_input_tokens` and `cache_read_input_tokens`; Claude Code
counts cached tokens outside `input_tokens`, so the sum is the prompt the
gateway and Codex count. `total_cost_usd` is never read.

The module docstring says: it is the second reader of the builders' token; it
copies no credential file, which the builders do; `--bare` is not used because
it refuses the subscription login; `--setting-sources ""`, `--safe-mode` and
`CLAUDE_CODE_DISABLE_CLAUDE_MDS` keep every `CLAUDE.md` out; and
`--strict-mcp-config` is what keeps the account's claude.ai connectors out, so
it must not be dropped as redundant.

### `run_judge`

In `factory/verify/judge.py`, the Codex branch becomes:

```python
        if backend in ("codex-subscription", "claude-code-subscription"):
            if route != "subscription" or virtual_key:
                raise ValueError("subscription judge refuses gateway credentials or route")
            if backend == "codex-subscription":
                from factory.verify.codex_judge import complete
            else:
                from factory.verify.claude_judge import complete
            completion = await complete(
                prompt, model_alias=model_alias, reasoning_effort=reasoning_effort,
                timeout=timeout,
            )
```

The docstring's paragraph on the Codex backend names both.

### The registry

In `_build_persona`, the judge's subscription rule becomes:

```python
        if agent not in ("codex", "claude-code") or fallback is not None:
            raise fail("subscription judging requires codex or claude-code and no fallback model")
        supported = EFFORTS if agent == "codex" else CLAUDE_CODE_EFFORTS
        if not isinstance(reasoning_effort, str) or reasoning_effort not in supported:
            raise fail("subscription judging requires a declared reasoning_effort")
```

The timeout, scope and worktree lines after it are unchanged. US1 keeps the
fallback clause; US3 drops it (FR-016), which is why US1's own test asserts no
fallback refusal.

### The workflow

Add beside `JUDGE_SCORING_BACKEND`:

```python
def _subscription_scoring_backend(agent: str) -> str:
    """288 FR-010: Claude Code's transport for `claude-code`; every other
    subscription judge keeps the Codex value 191 recorded."""
    return "claude-code-subscription" if agent == "claude-code" else "codex-subscription"
```

Replace the three `"codex-subscription"` literals in `_judge` and `_score` with
`_subscription_scoring_backend(judge.agent)`. Nothing else changes: no patch
marker, and every Codex history sends the same value (trap 8).

### The activity and the token's comment

In the `run_judge` activity, heartbeat when
`request.backend in ("codex-subscription", "claude-code-subscription")`.

Above `CLAUDE_CODE_OAUTH_TOKEN` in `factory/workgraph/adapter.py`, the comment
says the factory carries the token "into subscription-routed attempts and
nowhere else". Change only that clause to say it also reaches the Claude Code
subscription judge (spec 288). Change nothing else in the adapter.

### Docs

- `docs/subscription-judge.md`: a section for the Claude Code judge, with its
  registry entry (a placeholder model, `reasoning_effort` from the five levels,
  a timeout of at most 600), the argv above, the token-only login in an empty
  scratch HOME, the result checks, the usage mapping, and the token as a
  prerequisite on the worker. One line says the release's real call is
  repeated after a Claude Code update: the worker resolves `claude` through a
  symlink the operator's own Claude Code rewrites, and a changed flag or JSON
  field fails closed as UNAVAILABLE, which kills nodes. Leave the
  private-target sentence for US2.
- `docs/architecture.md` §6.2: one sentence naming the Claude Code transport
  beside Codex's.

### The test module

`tests/test_288_us1_claude_code_judges_on_the_subscription.py`. A helper,
`fake_claude(tmp_path, monkeypatch, *, document=None, raw=None, exit_code=0,
extra_script="")`, writes an executable `claude` into `tmp_path / "bin"`, on
`PATH`. It records `argv`, the environment, `cwd`, a listing of `HOME` at start
and stdin into a JSON file, runs `extra_script`, and prints `raw` or
`json.dumps(document)`. The default document is a success result whose `result`
is `verdict_json(scenarios=(("US1-S1", True),))` from `tests/judge_proxy.py`.
The helper sets `CLAUDE_CODE_OAUTH_TOKEN` to a synthetic token, sets the parent
credentials of US1-S3 to synthetic values, and points `HOME` at
`tmp_path / "account"` holding a synthetic `.claude/.credentials.json` and
`.claude/settings.json`. Reuse `CRITERIA` from `tests/test_codex_judge.py` and
`SubscriptionWorld` from `tests/test_subscription_judge_workflow.py`.

| Test | Scenario |
| --- | --- |
| `test_the_registry_admits_a_claude_code_subscription_judge_and_nothing_wider` | S1 |
| `test_the_judge_runs_claude_with_the_declared_argv_and_the_evidence_on_stdin` | S2 |
| `test_the_child_gets_the_token_in_an_empty_scratch_home_and_nothing_else` | S3 |
| `test_no_token_is_unavailable_before_any_child_starts` | S4 |
| `test_a_complete_result_passes_and_records_usage_without_cost` | S5 |
| `test_any_other_result_is_unavailable_and_echoes_nothing` (parametrized) | S6 |
| `test_the_shared_parser_still_owes_every_scenario` (parametrized) | S7 |
| `test_timeout_and_oversized_output_are_unavailable` | S8 |
| `test_scoring_reaps_its_own_descendants` (timeout, cancel, success) | S8 |
| `test_run_judge_refuses_a_key_or_the_gateway_route` | S9 |
| `test_the_activity_heartbeats_while_claude_scores` | S10 |
| `test_an_epic_scores_with_the_claude_judge_on_a_private_target` | S11 |

S2 compares the recorded `argv` (the stub's arguments after its own name) with
the whole 23-element list, so a dropped `--setting-sources`, `""`,
`--safe-mode` or `--strict-mcp-config` fails it. S3 asserts the recorded
environment's names and values exactly, `CLAUDE_CODE_DISABLE_CLAUDE_MDS=1`
included. S2 and S3 are the test of the instruction-file switches; neither
spells out any Claude Code wording (trap 5). S3 compares the planted files'
bytes and `stat` before and after, and asserts the listing of the child's HOME
at start is empty. S5 gives `total_cost_usd` the value `7.654321` and asserts
that text is absent from `repr` of the evaluation record, and reads the
session id from the record's `deliveries[0].response_id`. S6's stub text is
`synthetic-sensitive-text`, asserted absent from the error and the records.
S7's cases include a success result whose `result` is `""`: the verdict is
not PASS and its evaluation's status is `parse_error`, not `unavailable`.
S10 builds `ActivityEnvironment()` inline, as `tests/test_codex_judge.py:141`
does, with `on_heartbeat` recording, as `tests/test_verify_activities.py`
does, and a stub that sleeps 1.5 seconds; it does not use the `env` fixture of
trap 18. S11 follows
`test_native_workflow_scores_without_a_gateway_key` with a Claude Code registry
entry and visibility `PRIVATE`, and replays the history.

### Writes

- `factory/verify/claude_judge.py` (new)
- `factory/verify/judge.py`
- `factory/config.py`
- `factory/workgraph/workflow.py`
- `factory/activities/verify_activities.py`
- `factory/workgraph/adapter.py` (the one comment)
- `docs/subscription-judge.md`
- `docs/architecture.md`
- `tests/test_288_us1_claude_code_judges_on_the_subscription.py` (new)
- `tests/test_codex_judge.py` (one parametrize case, trap 6)
- `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us1-evidence.md`

Any other path needs refinement first.

## US2 design

Delete the refusal from `EpicWorkflow.run`, all five lines:

```python
        if self._subscription_judging and profile.visibility.lower() != "private":
            raise ApplicationError(
                "subscription judge requires an observed private target",
                type=GRAPH_INVALID, non_retryable=True,
            )
```

Leave `self._subscription_judging` and its `workflow.patched` marker as they are.

In `tests/test_subscription_judge_workflow.py`'s
`test_native_workflow_scores_without_a_gateway_key`, delete only the
`if visibility == "PUBLIC":` branch and its `return`, so `PUBLIC` runs the same
assertions as `PRIVATE`. Keep the name and both parametrizations.

`tests/test_288_us2_a_subscription_judge_scores_any_target.py` parametrizes the
judge (Codex with `fake_codex`, Claude Code with US1's `fake_claude`) over
visibility `PUBLIC`, `INTERNAL`, `PRIVATE` and `""`: the epic completes, the
node passes, the request names that judge's backend with no key, and the
history replays.

In `docs/subscription-judge.md`, the first paragraph's "and an observed private
target" goes, and the prerequisite names the token or the Codex login. In
`docs/architecture.md` §6.2, "refuses targets not observed private" goes.

### Writes

- `factory/workgraph/workflow.py`
- `tests/test_subscription_judge_workflow.py`
- `tests/test_288_us2_a_subscription_judge_scores_any_target.py` (new)
- `docs/subscription-judge.md`
- `docs/architecture.md`
- `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us2-evidence.md`

## US3 design

### Why the existing `fallback:` field fits

A persona's `fallback` is its second gateway alias. `_build_persona` reads it,
the epic freezes it as the persona's second model (`ResolvedPersona.models`),
the recorded routing snapshot re-validates it through `_build_persona`, and a
gateway persona's key may call it. For a subscription judge nothing reads it,
because the registry refuses one. A subscription judge's `fallback` keeps the
meaning "one gateway alias": the alias the gateway judge scores with when the
subscription judge is unavailable. US3 adds no registry field and changes no
snapshot.

### The registry

US1's rule loses its fallback clause, and nothing else changes:

```python
        if agent not in ("codex", "claude-code"):
            raise fail("subscription judging requires codex or claude-code")
```

### The verdict fields

`JudgeVerdict` gains, after `gates_shown`:

```python
    #: 288 FR-018: None when the declared judge scored. Otherwise the
    #: subscription judge's unavailable reason, "<backend> <model> unavailable:
    #: <reason>", and `model_alias` is the gateway fallback alias that scored.
    fallback_reason: str | None = None
    #: 288 FR-017: True only on an UNAVAILABLE verdict a subscription transport
    #: classed as an outage; False for every other verdict, a gateway outage
    #: and an isolation refusal included.
    subscription_outage: bool = False
```

`_judge_to_dict` writes `"fallback_reason": judge.fallback_reason` and
`"subscription_outage": judge.subscription_outage` in both directions, as it
writes `gates_shown`, and `_judge_from_dict` reads
`data.get("fallback_reason")` and `bool(data.get("subscription_outage",
False))`, so a row written before US3 reads `None` and `False` (S8's fourth
case). They ride in
the `judge_verdict` JSON column, which is the judge's own record. The row's
`persona`, `model_alias` and `route` columns stay the builder's (trap 19). No
schema, column or other key changes.

### The outage classification

Only an outage falls back (answer 3, the Operator's reading). The transport
classifies it where it refuses, as a typed flag; nothing reads a message to
decide (trap 23).

- `JudgeUnavailableError.__init__` gains a keyword-only `outage: bool = False`
  and keeps it as `self.outage`. The gateway transport never sets it; nothing
  falls back from the gateway.
- `codex_judge._unavailable(reason, *, outage=False)` passes it through.
  `outage=True` is passed at exactly five sites: `_read_bounded`'s output
  bound; `_invoke_cli`'s nonzero exit, its timeout and its start failure; and
  `_completion`'s failed turn (an `error` or `turn.failed` event). A crash is a
  nonzero exit (a signal is a negative status), and a CLI that is missing
  cannot start.
- `claude_judge.py` passes `outage=True` at exactly two: the missing token,
  and the failed-turn check (`subtype` not `success` or `is_error` not
  `False`) unless `subtype` is `error_max_turns`. The second fires only on a
  zero exit, which 2.1.330 never gives a failed result; real output is classed
  by the failed-process table below. An exhausted or rate-limited window and
  a refused token show as a nonzero exit or as one of those failed turns.
  Ergane reads no message text, so it does not tell them apart, and it does
  not try.
- Every other refusal keeps `outage` false: the isolation refusals (Codex: a
  tool or non-scoring item, an item outside the scoring turn, a model that is
  not tool-isolated, anything but one message; Claude Code: `num_turns` not
  1, `error_max_turns`, a permission denial, from a zero exit or a failed
  process's result), output from a zero exit that is not the CLI's
  documented shape, an unreadable model catalog and an unsupported effort.
  Claude Code's checks run in US1's order, so an isolation signal in a result
  wins over its failed-turn flag.
- The `run_judge` activity raises its `ApplicationError` with one detail,
  `SUBSCRIPTION_OUTAGE = "subscription-outage"` (a new constant beside
  `JUDGE_UNAVAILABLE`), when `exc.outage` is true, and with none otherwise.
  The type stays `JUDGE_UNAVAILABLE`, so every reader of the type is
  unchanged.
- `_score`'s UNAVAILABLE verdict sets
  `subscription_outage=SUBSCRIPTION_OUTAGE in outage.details`. The workflow
  imports the constant beside `JUDGE_UNAVAILABLE`.

A Codex process that exits nonzero is classed by its exit status alone, as
specified: `_invoke_cli` raises before it returns stdout
(`factory/verify/codex_judge.py:108` — `_invoke_cli`), Codex does not opt in
below, and nothing a failed Codex process printed is read.

A Claude Code process that exits nonzero is classed by its printed result,
because Claude Code exits 1 whenever the result's `is_error` is true, and
every isolation shape above has it true (measured facts, the exit rule). So
`_invoke_cli` gains one keyword-only opt-in, `failed_stdout: list[bytes] |
None = None`. When it is a list, the nonzero-exit branch appends the stdout it
read and then raises the same `outage=True` error as today. Nothing else in
`_invoke_cli` changes, and `tests/test_codex_judge.py:208`, which calls it
with the existing keywords, is unaffected. `claude_judge.complete` passes an
empty list and catches `JudgeUnavailableError` around the call. If the list
is still empty (the timeout, the output cap, a start failure), it re-raises.
Otherwise it reads the captured stdout once, by documented fields only, never
its text, with US1's checks in US1's order:

| A failed Claude Code process printed | Class | `complete` raises |
| --- | --- | --- |
| one JSON object of `type` `result` whose `num_turns` is not exactly the int 1 | isolation | `_completion`'s `num_turns` refusal, `outage` false |
| such a result with `num_turns` 1 and `permission_denials` not exactly `[]` | isolation | `_completion`'s denial refusal, `outage` false |
| such a result with `num_turns` 1, no denial and subtype `error_max_turns` | isolation | `_completion`'s failed-turn refusal, `outage` false |
| such a result with `num_turns` 1, no denial and any other subtype, whatever its `is_error` (`success` with `is_error` true, `error_during_execution`, `error_max_budget_usd`) | outage | the exit-status error, re-raised, `outage` true |
| anything else: nothing, output that is not JSON, more than one object, or an object whose `type` is not `result` | outage | the exit-status error, re-raised, `outage` true |

An isolation row never falls back: the verdict is UNAVAILABLE with
`subscription_outage` false, and the refused note and WARNING follow ("The
workflow"). An outage row falls back when one is declared. A failed process
never yields a `Completion`, whatever it printed. What is captured goes into
no message, delivery, record or log: each raised error carries only Ergane's
own reason (US1-S6). With `--tools ""`, an empty strict MCP config and
Codex's disabled features, the model is offered no tool; the result checks
are the second line.

### The workflow

Rename `EpicWorkflow._judge` to `_scoring_job`, adding one keyword-only
parameter, `fallback: bool = False`. Its body is unchanged except in two ways:
- with `fallback`, `invocation_id` and `scoring_job_id` end `:fallback`, and
  `transition_reason` is `"judge fallback scoring job"`;
- `scoring_backend` takes the subscription backend only when the persona it
  scores is itself on the subscription route (`subscribed` below).

The same per-persona check replaces the three `self._subscription_judging`
tests in `_score`:

```python
subscribed = (self._subscription_judging
              and effective_route(judge.route, judge.agent) == ROUTE_SUBSCRIPTION)
```

For every judge an epic freezes, `subscribed` equals
`self._subscription_judging`, so no existing call changes. Only the gateway
persona below reads False in a subscription-judged epic. `_scoring_job` keeps
`agent` and `route` on the key request as they are, so the fallback's request
carries route `gateway` and is minted a real key.

A new `_judge`, with `_scoring_job`'s signature less `fallback`. Import
`ROUTE_GATEWAY` beside `ROUTE_SUBSCRIPTION`:

```python
        verdict = await self._scoring_job(<the same arguments>)
        if (verdict.outcome != JudgeOutcome.UNAVAILABLE or not self._subscription_judging
                or len(judge.models) != 2 or self._kill_requested
                or verdict.judge_attempt != 1):
            return verdict
        reason = (f"{_subscription_scoring_backend(judge.agent)} {judge.model_alias} "
                  f"unavailable: {verdict.feedback}")
        if not verdict.subscription_outage:
            self._judge_note(node.id, f"judge fallback refused: attempt {attempt}; {reason}")
            return verdict
        gateway = replace(judge, route=ROUTE_GATEWAY, model_alias=judge.models[1],
                          models=[judge.models[1]], reasoning_effort=None)
        verdict = replace(
            await self._scoring_job(<the same arguments, gateway for judge>, fallback=True),
            fallback_reason=reason,
        )
        self._judge_note(node.id, f"judge fallback: attempt {attempt} scored on the "
                                  f"gateway by {gateway.model_alias}; {reason}")
        return verdict

    def _judge_note(self, node_id: str, note: str) -> None:
        held = self._nodes[node_id].attempt_note
        self._nodes[node_id].attempt_note = f"{held}; {note}" if held else note
        workflow.logger.warning("%s", note)
```

`verdict.judge_attempt != 1` is the first-call rule: the loop returns its last
verdict, and an UNAVAILABLE at a later call means the subscription judge
answered first and was re-asked. That answer (a contradiction beside a real
failing finding, say) is kept, and the node goes as it does today. A parse
error followed by an outage is also killed, as today. `_judge_note` appends
rather than replaces, so an owner-retain note `_OwnerBracket.retain()`
(`factory/workgraph/workflow.py:976` — `retain`) wrote earlier in the same
attempt survives. `verdict.feedback` of an UNAVAILABLE verdict is the outage
message the library already scrubbed, Ergane's own words. The fallback runs
the gateway branch of `_score` unchanged: `run_judge` under `_JUDGE`, route `gateway`, backend
`litellm-chat-completions`, its own key, its own re-asks and teardown. Its key
alias differs from the subscription lease's by the invocation id, and the
subscription lease is torn down first. `_verify` is unchanged:
`require_judge_pass` still holds for the whole epic, so the fallback's PASS is
the only way through, and its UNAVAILABLE fails the node as today.

No fallback runs on an epic stop, on a verdict that is not UNAVAILABLE (a
FAIL, a RETRY or a parse-exhausted FAIL is an answer), on an UNAVAILABLE after
a re-ask, on a non-outage refusal (the refused note instead), on any error
that propagates today (it still does), or for a judge with no fallback.

### Where it is loud

| Surface | What it shows | New? |
| --- | --- | --- |
| verification row, `judge_verdict` JSON | `model_alias` is the fallback alias; `fallback_reason` names the backend, model and reason; `subscription_outage` marks an outage's UNAVAILABLE | two keys |
| evaluation journal | the subscription call's `unavailable` evaluation (route, backend, model, reason), then the fallback's (route `gateway`, backend `litellm-chat-completions`, the alias) | no |
| launch journal | a second judge launch: runner `litellm-chat-completions`, route `gateway`, the alias, transition reason `judge fallback scoring job` | no |
| `ergane build status` | the node's `attempt_note` line | no |
| worker log | one WARNING | no |

A refused fallback (an isolation refusal or another non-outage refusal on the
first call) is as loud, on surfaces that already exist: the `attempt_note`
line `judge fallback refused: attempt <n>; …` and one WARNING; the row's
judge verdict, UNAVAILABLE with Ergane's refusal reason as its feedback and
`subscription_outage` false, with `judge_unavailable` true; the journal's
`unavailable` evaluation naming the same reason; and the node failing on the
ladder as today.

The row's `persona`, `model_alias` and `route` columns are not used: they name
the builder (117 US2), and `ergane build status` and the observability bundle
read them that way. `judge_unavailable` keeps its meaning: true only when the
verdict that decided the attempt is UNAVAILABLE. Its readers take it that way:
the attempt summary `_attempt_row`
(`factory/activities/observability_activities.py:194` — `_attempt_row`) and
the node's judge summary in the same module report it beside the deciding
verdict's outcome, so a fallback's PASS or FAIL leaves it false. A note names
its attempt because `attempt_note` persists until another note is written.

### Docs

- `docs/subscription-judge.md`: the sentence "Returning to the gateway entry is
  an explicit operator change, never an automatic fallback." becomes a short
  fallback section. An entry may declare `fallback:` with a gateway alias.
  When the subscription judge's first scoring call is an outage (the set in
  "The outage classification"), the gateway judge scores that node with it in
  a scoring job of its own, and actual agreement is still required. An
  isolation refusal or a re-ask's outage never falls back, and a refused
  fallback is reported. The section lists where each is reported (above).
  With `fallback: null`, an unavailable judge stays UNAVAILABLE and the node
  is killed. Returning to the gateway for good is still an explicit registry
  change. Preflight does not check a subscription judge's fallback alias, so a
  wrong one fails closed at the first fallback.
- `docs/subscription-judge.md`: "An outage is recorded as UNAVAILABLE and
  fails verification for this route." gains "unless it is the first scoring
  call's and the entry declares a gateway fallback (below)".
- `docs/architecture.md` §6.2: one sentence after "cannot yield a PASS" saying
  a declared gateway fallback model scores in its place after an outage,
  loudly. "The new command and verdict choices are gated by a Temporal patch
  marker." keeps the sentence for 191's commands and adds: the fallback's
  commands are not behind one, because no history before 288 can hold a
  subscription judge with a fallback.

### The test module

`tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`. A world,
`FallbackWorld(SubscriptionWorld)`, sends a judge key request whose route is
`gateway`, and a judge request whose backend is `litellm-chat-completions`, to
`ScriptedWorld`'s own scripted activities, recording each request once. It also
sends a judge teardown whose lease key is not empty, the fallback's, to
`ScriptedWorld`'s own teardown, which frees the scripted alias and calls no
proxy (trap 12). Every other judge request goes to the real activities, as in
`SubscriptionWorld`. The gateway scoring is scripted with `judge_pass("synthetic-gateway-judge")`,
`judge_retry(...)` or `judge_unavailable()` from `tests/test_interpreter.py`.
The registry entry is US1's Claude Code entry, or the Codex entry of
`tests/test_subscription_judge_workflow.py`, with `fallback:
synthetic-gateway-judge` (or `null` for S6). Claude Code is made unavailable
by deleting `CLAUDE_CODE_OAUTH_TOKEN` after `fake_claude` sets it, and Codex by
`fake_codex(..., exit_code=1)`.

| Test | Scenario |
| --- | --- |
| `test_a_subscription_judge_may_declare_a_gateway_fallback` (codex, claude-code) | S1 |
| `test_an_unavailable_subscription_judge_falls_back_to_the_gateway_and_says_so` (codex, claude-code) | S1 to S4 |
| `test_a_failing_or_unavailable_fallback_does_not_pass` (retry, unavailable) | S5 |
| `test_without_a_fallback_an_unavailable_judge_still_kills_the_node` (codex, claude-code) | S6 |
| `test_an_epic_stop_never_falls_back` | S7 |
| `test_the_stored_verdict_keeps_the_fallback_reason` | S8 |
| `test_an_outage_on_a_re_ask_keeps_the_answer_already_given` | S10 |
| `test_an_isolation_refusal_never_falls_back_and_says_so` (codex, claude-code) | S11 |
| `test_only_an_outage_is_classed_for_the_fallback` (parametrized) | S11 |

S1's frozen alias is read from the first judge key request's `models`, which
is the subscription model and then the fallback. S2 to S4 run with
`VerificationConfig(max_attempts=1, debugger_cycles=0)`, assert on
`world.key_requests`, `world.judge_requests`, `world.records`, the returned
status's `nodes["us1"].attempt_note` and `read_scoring_evaluations(journal)`,
and replay the history. S4's warning is read with
`caplog.at_level(logging.WARNING, logger="temporalio.workflow")` during the run
(trap 20). The reason is asserted only by its prefix and Ergane's own words,
never by a CLI's text (trap 5). S7 follows
`test_epic_kill_reaches_and_reaps_an_in_flight_subscription_scorer` with a
fallback declared, and asserts no judge key request with route `gateway`. S8
records `make_result` from `tests/test_verify_store.py`, with a
`fallback_reason` on its judge, with an UNAVAILABLE judge whose
`subscription_outage` is true, and with neither, into a store under
`tmp_path`, reads each back, and reads the raw `judge_verdict` text. Its
fourth case pops both keys from one stored judge JSON, writes it back, and
reads `fallback_reason is None` and `subscription_outage is False`, as
`test_a_row_written_before_this_spec_still_reads_back`
(`tests/test_116_the_record_says_what_the_judge_saw.py:295` —
`test_a_row_written_before_this_spec_still_reads_back`) does for
`gates_shown`.

S10 uses `fake_codex` with a call counter in `extra_script`: the first scoring
call prints a failing verdict whose finding carries `CONTRADICTION`
(`tests/test_116_gate_is_ground_truth.py:196`), naming the gate the scripted
attempt recorded PASS, so the job re-asks; the second exits 1. S11's epic
test uses a Codex stub whose scoring turn holds a `command_execution` item, and
a Claude Code stub that prints an `error_max_turns` result with `is_error`
true, `num_turns` 1 and one synthetic `permission_denials` entry and then
exits 1 (`fake_claude(..., exit_code=1)`), the real CLI's shape, each with
`fallback: synthetic-gateway-judge`, and asserts the refused note's prefix
(the Claude Code note names Ergane's denial reason), the WARNING and no
gateway key request.
The classification test calls each transport's `complete` directly and
asserts `exc.outage` on the raised `JudgeUnavailableError`. Zero-exit cases:
true for Claude Code with no token, a missing executable, an exit of 1, a
stub that sleeps past a 1-second timeout, output over the bound, a Codex
`turn.failed` event and a Claude Code `is_error` result with one turn and no
denial; false for a Codex tool item, a model that is not tool-isolated, a
Claude Code permission denial with one turn, `num_turns` 2, `error_max_turns`
with `num_turns` 1 and no denial, and output that is not JSON. Exit-1 cases,
Claude Code only, the stub printing its document and then exiting 1: false
for `num_turns` 2, for one permission denial with `num_turns` 1, and for
`error_max_turns` with `is_error` true, `num_turns` 1 and no denial; true for
a `success` result with `is_error` true, `num_turns` 1 and no denial, and for
output that is not JSON.

### Writes

- `factory/config.py`
- `factory/workgraph/workflow.py`
- `factory/verify/models.py`
- `factory/verify/store.py`
- `factory/verify/judge_transport.py` (the `outage` keyword)
- `factory/verify/codex_judge.py` (`_unavailable`'s keyword, five call sites and `_invoke_cli`'s `failed_stdout` keyword, trap 23)
- `factory/verify/claude_judge.py` (two call sites and the failed-process read)
- `factory/activities/verify_activities.py` (the detail and its constant)
- `docs/subscription-judge.md`
- `docs/architecture.md`
- `tests/test_288_us3_a_subscription_judge_falls_back_loudly.py` (new)
- `tests/test_codex_judge.py` (one parametrize case, trap 21)
- `specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us3-evidence.md`

## Deliberately unchanged

- **`collect_readiness`** (`factory/supervision/readiness_checks.py:129` —
  `collect_readiness`). Its `_runner_role_check`
  (`factory/supervision/readiness_checks.py:215` — `_runner_role_check`)
  admits only a Codex subscription scorer, and it already omits the Codex and
  Antigravity subscription builders that run in production. Nothing in
  production calls it; `tests/test_201_us3_readiness_checks.py` pins it.
- **The scorer-readiness requirements.** `_scoring_requirements`
  (`factory/activities/verify_activities.py:806` — `_scoring_requirements`)
  refuses a subscription route with any backend but Codex's, and the receipt's
  owner check expects a Codex owner. Nothing in production sets
  `EpicInput.scoring_requirements`, so the check is dormant, and a Claude Code
  judge there would fail closed as UNAVAILABLE. If it is ever wired, the owner
  check needs the fix #921 gave the builders (`_OWNED_SUBSCRIPTION_RUNNERS`,
  `factory/supervision/worker_readiness.py:80`).
- **The builders.** `attempt_env`, `ClaudeCodeAdapter` and `_seed_node_home`
  are unchanged, the credential copy included.
- **The gateway judge** and `JUDGE_SCORING_BACKEND`. US3 runs it unchanged as
  the fallback.
- **Preflight's alias check.** `aliases_to_check`
  (`factory/workgraph/preflight.py:899` — `aliases_to_check`) skips every
  persona not on the gateway, so a subscription judge's fallback alias is not
  checked at epic start. A wrong alias fails closed at the first fallback, as
  the gateway judge's own outage or error, never as a PASS. Checking it would
  widen US3 into the preflight and its pins for an alias the live gateway judge
  already exercises.
- **`gather_gateway_aliases`** (`factory/controlplane/verify.py:400` —
  `gather_gateway_aliases`) skips subscription personas for the same reason,
  so `ergane init --verify` and `--requirements` never list a subscription
  judge's fallback alias either.
- **`compose_result`, `judge_unavailable` and the pull request body** (US3
  design, "Where it is loud").
- **The observability bundle's judge events and the complete-input
  provenance.** `_verify` still emits `judge started` and `judge ended` with
  the declared judge's `model_alias`, and the provenance's
  `independent_invocation` still names the declared judge's scoring
  invocation, not the `:fallback` one. The row's judge verdict and the launch
  journal's `:fallback` launch are the fallback's record.
- **The comments on `NodeStatus.attempt_note` and `_attempt_note_lines`** that
  call the note absent for an attempt that reached the agent. The
  owner-retain notes already contradict them; US3 leaves them.

## Release

Owner: the Operator, after all three stories land, each step on Bryan's yes.

**Anthropic's terms: done, 2026-12-11.** The Operator read them before the
flip, as spec 275 read Google's for Antigravity:
- the authentication docs (code.claude.com/docs/en/authentication) name
  `claude setup-token` and `CLAUDE_CODE_OAUTH_TOKEN` for "CI pipelines,
  scripts";
- the legal-and-compliance page
  (code.claude.com/docs/en/legal-and-compliance) reserves subscription OAuth
  for "ordinary, individual usage", points developers building products or
  services to API keys, and says enforcement may come "without prior notice";
- the consumer terms (anthropic.com/legal/consumer-terms) bar automated access
  except through an API key "or where we otherwise explicitly permit it".

Bryan accepted continuing 288 as a capability, with GLM staying the judge and
the switch decided at release.

1. The spec's pull request, with D-100 and 2.23.0, landed before dispatch.
2. With no attempt in flight, one worker redeploy at or after US3's merge
   serves all three stories.
3. **One real call** on the worker host, from the deployed tree, with the model
   and effort Bryan chooses at release: call `factory.verify.claude_judge.complete` once on
   a two-scenario synthetic criteria set and diff, with `TMPDIR` pointed at a
   fresh directory whose parent holds a canary `CLAUDE.md` asking for a failing
   verdict. It returns a `Completion`, which by construction passed the result
   checks (one turn, no permission denial, a session id); its counters are not
   null; and `parse_verdict` on its content yields the synthetic passing
   verdict, not the canary's. The scratch directory is gone afterwards, and the
   `stat` of `~/.claude/.credentials.json` is unchanged. A refusal here is
   UNAVAILABLE, not a PASS; report it and stop. The call certifies the one
   Claude Code version `~/.local/bin/claude` resolves to; repeat it after any
   Claude Code update on the worker host.
4. **The registry switch: a release-time question, not a pre-flip one.**
   Bryan, 2026-12-11: "glm 5.4 is fine for now", so the live judge stays the
   gateway's `ollama-cloud/glm-5.4` until he decides at release. If he says
   yes then, the shared registry's `judge` becomes `agent: claude-code`,
   `route: subscription`, his model and `reasoning_effort`, a `timeout` of at
   most 600 (today's entry has 3600), a gateway `fallback:` alias that sits
   outside the model family of every builder rung it may score, for the
   reason `ergane.yaml`'s ladder comment gives for the judge's null fallback:
   a judge that joined the builders' lineage could end up reviewing the
   author's own family (today's judge model, `ollama-cloud/glm-5.4`, is clear
   of today's Codex and Claude builders; also his call),
   `write_scope: read`, `needs_worktree: false`. The model, effort, timeout and
   fallback are chosen then, not before the flip. Before switching, the
   Operator checks whether the account has extra usage turned on, because
   overage would be metered spend. Skills are
   ignored by both subscription transports. The next epic dispatched takes it;
   a running epic keeps the judge it froze. A target file's `judge` wins over
   the registry's (D-079): every `~/.config/ergane/personas.d/*.yaml` that
   declares a `judge` keeps its own until that file is switched too.
   Plate-solver's does today, and `bake-072.yaml` and `bake-072b.yaml` link to
   it. The Operator does not edit it; switching it is a step for plate-solver's
   operator or Bryan, with the same entry.
5. Rollback, switching back for good, is the gateway entry restored by hand,
   in the registry and in each target file that was switched. US3's per-node
   fallback is not a rollback: it scores one node while the subscription judge
   is unavailable and leaves the registry as it is.

## Named traps

1. **Reuse the Codex transport's process code; do not copy or move it.**
   Import `_invoke_cli` and `_unavailable` from `factory.verify.codex_judge`.
   US1 does not edit `codex_judge.py`: `tests/test_codex_judge.py` calls
   `codex_judge._invoke_cli` directly. US3 changes only what trap 23 names.
2. **Keep each transport's import inside `run_judge`.**
   `tests/test_195_us5_scorer_boundary.py` replaces
   `factory.verify.codex_judge.complete` with `monkeypatch.setattr`, which
   reaches the call only because the name is imported at call time.
3. **Never write `ANTHROPIC_API_KEY` in factory code.**
   `test_no_anthropic_api_key_introduced` (`tests/test_us1_long_lived_token.py:402`
   — `test_no_anthropic_api_key_introduced`) fails on the name as an
   identifier or in any non-docstring string under `factory/`. The environment
   is built from an allowlist, so nothing needs to name a key to drop it. Tests
   may set it in the parent environment.
4. **The argv is exactly the plan's** (and spec FR-003's), `--safe-mode`
   included. No `--bare`, which refuses the subscription login. No
   `--dangerously-skip-permissions`, the builders' flag. No `--settings`,
   `--allowedTools`, `--session-id` or `--json-schema`: its output field is not
   measured, and the shared parser owns the verdict. Keep `""` as its own argv
   element after `--tools` and `--setting-sources`.
5. **Match no message text (Principle II, D-098).** Decide from the exit status
   and the documented JSON fields only. A test never spells out Claude Code's
   wording; the stub prints the test's own synthetic JSON, and Ergane's own
   `JudgeUnavailableError` reasons are Ergane's to assert.
6. **One registry test case becomes valid.**
   `test_subscription_judge_requires_a_complete_explicit_declaration`
   (`tests/test_codex_judge.py:310` —
   `test_subscription_judge_requires_a_complete_explicit_declaration`)
   expects `{"agent": "claude-code"}` with effort `high` to be refused. Replace
   that one case, in its place, with
   `{"agent": "antigravity", "model": "gemini-synthetic"}`: it passes the
   Antigravity rule and reaches the judge rule, which `opencode` would not,
   because the factory cannot run `opencode` at all. Append
   `{"agent": "claude-code", "reasoning_effort": "minimal"}` at the end of the
   parametrize, so the positional ids (`change0`…) of the cases before it do
   not shift (trap 15). Keep the name and every other case.
7. **One workflow test branch becomes wrong (US2).**
   `test_native_workflow_scores_without_a_gateway_key`
   (`tests/test_subscription_judge_workflow.py:68` —
   `test_native_workflow_scores_without_a_gateway_key`) asserts the private
   refusal for `PUBLIC`. Delete only that branch.
8. **Replay.** Add no patch marker and touch no existing one
   (`subscription-backed-judge`, `judge-scoring-boundary`). The Codex value is
   unchanged, so a running Codex-judged history replays. US2's deleted raise
   does end its workflow, as a failure, but only epics that failed at start
   ever took that branch, and `EpicWorkflow` is pinned
   (`VersioningBehavior.PINNED`), so no running epic replays on the new build.
9. **The scorer must heartbeat.** The workflow starts a subscription scorer
   with a 15-second heartbeat timeout. Without FR-011 a Claude Code scorer is
   killed 15 seconds in, whatever its own timeout.
10. **Builders stay as they are.** Do not edit `attempt_env`,
    `ClaudeCodeAdapter` or `_seed_node_home`. The judge does not copy the
    credential file, which they do; that difference is this spec's, not theirs.
11. **Leave the dormant checks** (`collect_readiness` and
    `_scoring_requirements`, "Deliberately unchanged"). Their tests stay
    unedited.
12. **Never run the real thing.** No test runs `claude`, `codex` or `ergane`,
    even `--help`. Every call goes through a stub on `PATH`. `HOME`,
    `ERGANE_PERSONAS_PATH`, `ERGANE_ATTESTATION_DB` and `ERGANE_LEDGER_PATH`
    point under `tmp_path`, as `tests/test_codex_judge.py` does; an activity
    test without `ERGANE_ATTESTATION_DB` writes the real journal.
13. **Run pytest with the temp-folder recipe.** Every development command
    below sets `TMPDIR` and `--basetemp` under `.factory-tmp/pytest`, which git
    ignores. Leftover pytest folders have exhausted `/tmp`'s inodes before. No
    assertion may depend on a fixture path's length.
14. **Keep the evidence short.** Paste the red run with `--tb=line` and the
    green run's `pytest -q` summary, and `git status --short`, nothing more:
    at most about 4 KB. 287 US1's evidence file was 43,802 bytes of its 53,021.
15. **Rename no test.** A module's hosted timing hint is keyed by its node ids.
    New modules may make `tests/test_251_balanced_shards.py` warn about hosted
    coverage; that is a warning (D-091). Do not edit it or
    `scripts/ci_evidence/hosted-timings.json`.
16. **The judge sees only the diff and the gate results (D-037).** Every
    scenario is proved by a test in the diff, which the declared `test` gate
    runs, or by the diff's own text.
17. **Not a story's writes:** `docs/decisions.md`,
    `.specify/memory/constitution.md` and `tests/test_190_us3_governance.py`.
    The spec's pull request carries them.
18. **Import fixtures as the precedent does.** For the epic tests (US1-S11 and
    US2), import `env` from `tests.test_interpreter`, as
    `tests/test_subscription_judge_workflow.py` does; that `env` is a
    time-skipping workflow environment. The activity test (US1-S10) needs an
    `ActivityEnvironment` instead: build `ActivityEnvironment()` inline, as
    `tests/test_codex_judge.py:141` does. Never import a name starting with
    `test_` from another module, or pytest collects that test again in yours.
19. **The row's builder columns are not the judge's (US3).**
    `VerificationResult.persona`, `model_alias` and `route`, and their columns,
    say who built the attempt (117 US2). Write the fallback only into the judge
    verdict (`model_alias`, `fallback_reason`) and the status note. Touch no
    store schema, no `compose_result` and no `judge_unavailable` rule.
20. **Assert the warning from the run, not the replay (US3).**
    `workflow.logger` writes nothing while a history replays. Capture the
    WARNING with `caplog` on the `temporalio.workflow` logger during
    `run_epic`, before the `Replayer` runs. In `FallbackWorld`, record each
    judge and key request once: `ScriptedWorld`'s own activities already
    append to `judge_requests` and `key_requests`. Send the fallback's
    teardown, a judge lease with a nonempty key, to `ScriptedWorld`'s own
    teardown too: the real one would read spend and revoke against a proxy,
    and the scripted alias would stay live.
21. **One more registry case becomes valid (US3).**
    `test_subscription_judge_requires_a_complete_explicit_declaration`
    expects `{"fallback": "another-model"}` on a Codex subscription judge to be
    refused. Replace that one case, in its place, with
    `{"write_scope": "docs"}`, a valid scope the judge rule refuses, so no
    positional id shifts (trap 15). US1's module asserts no fallback refusal,
    so it needs no edit.
22. **Replay (US3).** Add no patch marker. No history recorded before US3
    holds a subscription judge with a fallback: the registry refused one, and
    so did the recorded snapshot's re-validation through `_build_persona`. So
    the new branch is unreachable in every older history. `subscribed` equals
    `self._subscription_judging` for every frozen judge, `attempt_note` is
    workflow state, `workflow.logger` writes nothing on replay, and
    `fallback_reason` and `subscription_outage` default to `None` and `False`,
    so older payloads decode. An older history's failure carries no detail,
    and the branches that read `subscription_outage` need a judge with two
    models. `EpicWorkflow` is pinned besides.
23. **Classify outages where the transport refuses, never by text (US3).** Add
    `outage: bool = False` to `JudgeUnavailableError` and to `_unavailable`,
    and pass `outage=True` at the seven sites "The outage classification"
    names and nowhere else. No code reads a `JudgeUnavailableError`'s message,
    a CLI's output text or stderr to decide; a failed Claude Code process's
    stdout is read only for its documented result fields, by the table in
    "The outage classification". Do not rename `_invoke_cli` or change its
    signature, except for the one keyword-only `failed_stdout: list[bytes] |
    None = None` that only `claude_judge` passes, and change no reason string,
    delivery or event check in `codex_judge.py`. Keep Claude Code's checks in
    US1's order. A test
    asserts `exc.outage` and Ergane's own reason prefixes, never a CLI's
    wording (trap 5).

## Bryan's answers (2026-12-11)

Answered about 10:48 to 11:00 PM CST. His words come first, then what the
trio does with them.

1. **What "any repository" covers: "Yes".** Option (a), any target Ergane
   builds. The residual risk is accepted: enforcement triggered by
   third-party text lands on the one account that also runs operator turns and
   the Claude builders. spec.md Assumptions say so.
2. **Independence under Principle XI: "Yes for both"**, and "Accept as
   drafted". A Claude subscription judge counts as the independent judge for
   Codex subscription builders and for Claude subscription builders on the
   same account (`haiku-implementer`, `sonnet-implementer`, `opus-closer`).
   There is no same-runner refusal. Folded into D-100 and the 2.23.0
   paragraph.
3. **The shared window: "Loudly fall back".** When a subscription judge,
   Claude Code or Codex, is unavailable, the gateway judge scores the node
   with a declared fallback model instead of the node going UNAVAILABLE and
   being killed, and the fallback is loud. US3 builds it, and D-100 supersedes
   D-059's "no fallback" for this case.

   **The Operator's reading of answer 3, 2026-12-11.** This is the Operator's
   interpretation, made after check pass 2, not Bryan's words:
   - **The first scoring call only.** The fallback runs only when the
     subscription judge's first scoring call of the attempt is UNAVAILABLE
     (`verdict.judge_attempt == 1`). A re-ask that ends UNAVAILABLE keeps
     today's behaviour, so a failing finding the subscription judge already
     gave is never discarded.
   - **Outages only.** It falls back only for unavailability: the usage
     window exhausted or rate-limited, an authentication failure or a revoked
     token (a missing token is one), the CLI missing, crashing or exiting
     nonzero, a timeout, and the output cap. Ergane classifies these where the
     transport refuses, never from a tool's message text (Constitution 2.22.0,
     D-098).
   - **Isolation refusals never fall back.** The model attempted a tool,
     Codex sent more than one message, or any equivalent "the judge broke its
     sandbox" refusal stays as today, UNAVAILABLE and then the ladder, because
     it is a security signal. It is loud on surfaces that already exist: the
     node's status note, a worker warning, the row's judge verdict and the
     journal's unavailable evaluation ("Where it is loud").
   - **Claude Code's empty `result`** goes to the shared verdict parser as a
     malformed answer, as Codex's empty message does, not to the fallback.
   - **The fallback alias** must sit outside the builders' model family
     (Release, step 4).
4. **The live switch: "glm 5.4 is fine for now".** The live judge stays
   `ollama-cloud/glm-5.4` on the gateway. Switching is decided at release, and
   the model, effort, timeout and fallback alias are release-time questions
   (Release, step 4).
5. **Approve D-100 and 2.23.0: "1. yes".** Bryan answered on 2026-12-12, about
   10:55 AM CST: mark 288 ready now, with the decision entry and the Principle
   XI 2.23.0 amendment carried in the spec's pull request. He approved the
   text with answers 1 to 3 folded in. The draft's placeholder D-099 became
   D-100 because spec 286's ready flip (#1012) took D-099.

Still open, none of which blocks a story's code:
- at release, whether and when to switch, with which model, effort, timeout
  and fallback alias; whether plate-solver's own judge follows; and whether
  the account has extra usage turned on.

## Refinement Record

```yaml
version: 1
reviewed_revision: 7a29b06958cc67c88a02d01196f8bb521e75ca0c
stories:
  US1:
    tests:
    - path: tests/test_288_us1_claude_code_judges_on_the_subscription.py
      status: new
      disposition: add
      assertion: A claude-code subscription judge with a Claude Code effort, a 1-600 timeout, no fallback, read scope and no worktree loads, and with no effort, effort minimal, timeout 601 or none, worktree scope, a worktree or agent antigravity with a gemini- model is refused, while a Codex judge with effort minimal loads; scoring runs the stub claude with exactly the 23 arguments after its name that spec FR-003 lists, --setting-sources with an empty argument and --safe-mode included, and the scenarios and diff on stdin; the child's environment is exactly the parent's PATH, LANG and TERM, HOME, the parent's CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 and CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 and none of the parent's Anthropic, gateway, OpenAI, XDG or Claude config variables; its HOME was empty, sits inside its working directory, is neither the parent HOME nor the caller's cwd, and both are gone after; the parent HOME's planted credential and settings files are unchanged and not copied; with no token scoring is unavailable before any child starts; a success result with one turn and no denial passes and records route subscription, backend claude-code-subscription, model, effort, tested revision, the session id as deliveries[0].response_id, the three-part prompt sum, output tokens, cache-read tokens and partial usage, and no cost; every other result shape but an empty result, a nonzero exit, a timeout and output over 2 MiB are unavailable and echo none of the stub's text; an empty, non-JSON, scenario-less or contradictory verdict is not PASS, an empty one recorded as a parse error and not unavailable; the stub's forked child is reaped on timeout, cancel and success; run_judge raises ValueError for the Claude backend with a key or the gateway route and starts no child; the activity heartbeats while the stub sleeps 1.5 s; a one-node epic on a private target with the Claude judge passes with a keyless claude-code-subscription request, matching launch and evaluation, and replays.
      decision: spec.md FR-001 to FR-011; Bryan 2026-12-11; D-100 in the spec's pull request
    - path: tests/test_codex_judge.py
      status: existing
      disposition: replace
      assertion: test_subscription_judge_requires_a_complete_explicit_declaration replaces its agent claude-code case, which FR-001 now admits, in place with agent antigravity and a gemini- model, which reaches the judge rule, and appends agent claude-code with effort minimal at the end of the parametrize; both are refused, and every other case, its position and every other test in the module are unchanged.
      decision: spec.md FR-001; D-100 in the spec's pull request
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: preserve
      assertion: A Codex subscription judge still sends codex-subscription with no key, its launch and evaluation still match, and an epic kill still reaps the scorer within 1.25 s with a 15 s heartbeat timeout.
      decision: spec.md FR-010 and FR-011
    - path: tests/test_195_us5_scorer_boundary.py
      status: existing
      disposition: preserve
      assertion: Every scorer-readiness test passes unedited, its monkeypatch of factory.verify.codex_judge.complete still reaching the call, and the requirements still refuse a subscription route with a non-Codex backend.
      decision: spec.md FR-009 and FR-015
    - path: tests/test_us1_long_lived_token.py
      status: existing
      disposition: preserve
      assertion: ANTHROPIC_API_KEY still appears nowhere in factory code outside a docstring, and the builders' token and credential-copy behaviour is unchanged.
      decision: spec.md FR-005 and FR-015
    - path: tests/test_201_us3_readiness_checks.py
      status: existing
      disposition: preserve
      assertion: collect_readiness and its runner-role check are unchanged and pass unedited.
      decision: spec.md FR-015
    preserved_behavior:
    - The Codex judge's argv, environment, model check, event grammar and backend value codex-subscription are unchanged, and so are its evaluation and launch records.
    - The gateway judge and every builder route, adapter and credential path are unchanged.
    - An unavailable subscription judge still cannot yield a PASS, the scorer is still delivered once with a 15 s heartbeat timeout, and an epic stop still reaps it.
    - The private-target refusal is unchanged until US2.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_288_us1_claude_code_judges_on_the_subscription.py tests/test_codex_judge.py tests/test_subscription_judge_workflow.py tests/test_195_us5_scorer_boundary.py tests/test_us1_long_lived_token.py tests/test_201_us3_readiness_checks.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator, each step on Bryan''s yes. Anthropic''s terms for headless subscription use through a setup-token token were read on 2026-12-11, and Bryan accepted continuing (plan, Release). The spec''s pull request with D-100 and constitution 2.23.0 lands before dispatch. After US3 merges, one worker redeploy with no attempt in flight serves all three stories. One real call of factory.verify.claude_judge.complete on the worker host, with TMPDIR in a fresh directory whose parent holds a canary CLAUDE.md asking for a failing verdict, returns a Completion, which by construction passed the result checks, its counters are not null, and parse_verdict on its content yields the synthetic passing verdict and not the canary''s; the scratch directory is gone and the stat of the operator''s .claude/.credentials.json is unchanged. The call certifies the one Claude Code version ~/.local/bin/claude resolves to and is repeated after a Claude Code update. Only then, and only if Bryan decides at release to switch (the live judge stays the gateway''s ollama-cloud/glm-5.4 for now), the shared registry''s judge may be switched to the Claude Code entry with the model, effort, a timeout of at most 600 and a gateway fallback alias outside the builders'' model family, which he chooses then. A ~/.config/ergane/personas.d/*.yaml that declares its own judge, plate-solver''s today, wins over the registry (D-079) and keeps its judge until that target''s operator or Bryan switches it; the Operator does not edit it.'
    writes:
    - factory/verify/claude_judge.py
    - factory/verify/judge.py
    - factory/config.py
    - factory/workgraph/workflow.py
    - factory/activities/verify_activities.py
    - factory/workgraph/adapter.py
    - docs/subscription-judge.md
    - docs/architecture.md
    - tests/test_288_us1_claude_code_judges_on_the_subscription.py
    - tests/test_codex_judge.py
    - specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us1-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US2
      disposition: merge_order
      reason: US2 deletes the refusal in EpicWorkflow.run after US1's backend change in _judge and _score is merged.
    - path: docs/subscription-judge.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US2
      disposition: merge_order
      reason: US2 removes the private-target sentence after US1's Claude Code section is merged.
    - path: docs/architecture.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US2
      disposition: merge_order
      reason: US2 removes the private-target clause from section 6.2 after US1's sentence is merged.
    - path: factory/config.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 drops the fallback clause from the judge rule US1 rewrote, after US1 is merged.
    - path: factory/workgraph/workflow.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 splits _judge and adds the fallback branch around US1's backend change, after US1 is merged.
    - path: docs/subscription-judge.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 adds the fallback section after US1's Claude Code section is merged.
    - path: docs/architecture.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 adds the fallback sentence to section 6.2 after US1's sentence is merged.
    - path: tests/test_codex_judge.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 replaces the fallback case of the parametrize US1 edited, after US1 is merged.
    - path: factory/verify/claude_judge.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 passes outage=True at two of the refusal sites US1 wrote and classes a failed process's printed result, after US1 is merged.
    - path: factory/activities/verify_activities.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 adds the outage detail to the run_judge activity whose heartbeat US1 widened, after US1 is merged.
    open_questions: []
  US2:
    tests:
    - path: tests/test_288_us2_a_subscription_judge_scores_any_target.py
      status: new
      disposition: add
      assertion: A one-node epic whose judge is the Codex or the Claude Code subscription entry, on a target observed PUBLIC, INTERNAL, PRIVATE or with an empty visibility, does not fail at start; its node is scored with that judge's backend and no key and passes, and the history replays.
      decision: spec.md FR-013; Bryan 2026-12-11; D-100 in the spec's pull request
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: replace
      assertion: test_native_workflow_scores_without_a_gateway_key runs the same assertions for PUBLIC as for PRIVATE, a passing node for exit 0 and a node killed as judge unavailable for exit 1, in place of the observed-private refusal; its name, both parametrizations and every other test are unchanged.
      decision: spec.md FR-013; D-100 in the spec's pull request
    - path: tests/test_195_us5_scorer_boundary.py
      status: existing
      disposition: preserve
      assertion: The scorer-readiness tests, which run on PRIVATE targets, pass unedited.
      decision: spec.md FR-015
    preserved_behavior:
    - US1's test module, tests/test_288_us1_claude_code_judges_on_the_subscription.py, passes unedited, its private-target epic included; the development command runs it.
    - The subscription-backed-judge patch marker, the scorer's single delivery, heartbeat and kill path are unchanged.
    - A gateway judge's epic is unchanged on every target.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_288_us2_a_subscription_judge_scores_any_target.py tests/test_subscription_judge_workflow.py tests/test_288_us1_claude_code_judges_on_the_subscription.py tests/test_195_us5_scorer_boundary.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The same single redeploy as US1''s release serves this story. What the first epic proves depends on its target. On Ergane, observed PRIVATE, the first epic after the shared registry''s judge is switched proves US1 live and not US2, because a private target never took the deleted refusal. Plate-solver, observed PUBLIC, does not take the shared switch: ~/.config/ergane/personas.d/plate-solver.yaml declares its own judge, which replaces the registry''s whole (D-079), and bake-072.yaml and bake-072b.yaml link to it. Only after plate-solver''s operator or Bryan switches that file to a subscription judge does its first epic, starting and scoring its nodes instead of failing at start, prove US2 on a public target. Until then US2 is proved by its tests alone, and the release reports it as not yet observed live.'
    writes:
    - factory/workgraph/workflow.py
    - tests/test_subscription_judge_workflow.py
    - tests/test_288_us2_a_subscription_judge_scores_any_target.py
    - docs/subscription-judge.md
    - docs/architecture.md
    - specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us2-evidence.md
    no_write_reason: ""
    shared_writes:
    - path: factory/workgraph/workflow.py
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 edits _judge and _score after US2's deletion in EpicWorkflow.run is merged; it needs none of US2's behaviour.
    - path: docs/subscription-judge.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 adds the fallback section after US2 removes the private-target sentence.
    - path: docs/architecture.md
      other_spec: 288-a-subscription-judge-can-run-claude-code-on-any-target
      other_story: US3
      disposition: merge_order
      reason: US3 edits the same section 6.2 paragraph after US2's change is merged.
    open_questions: []
  US3:
    tests:
    - path: tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
      status: new
      disposition: add
      assertion: A Codex or Claude Code subscription judge declaring a fallback alias loads and the epic freezes the alias as its second model, while write_scope docs is still refused; with the subscription judge's first scoring call an outage (Claude Code with no token, Codex whose stub exits 1) and gateway scoring scripted to pass, the node passes, a second judge key request names route gateway, models exactly the fallback alias, backend litellm-chat-completions, transition reason judge fallback scoring job and an invocation id ending :fallback, the second judge request names backend litellm-chat-completions, route gateway, the alias and a nonempty key, the recorded judge verdict names the alias as model_alias with a fallback_reason beginning with the subscription backend, its model and the word unavailable, judge_unavailable is false, the journal holds one unavailable subscription evaluation, the node's attempt_note opens with the judge fallback prefix for attempt 1 and names the alias and the reason, a WARNING carries that note, and the history replays; a fallback that fails a scenario or is itself unavailable does not pass and still carries fallback_reason; with no fallback there is one judge request, no gateway key, a killed node with judge_unavailable, no attempt_note and no warning; an epic stop requests no gateway key; a first call that contradicts a recorded PASS gate and a re-ask that exits 1 request no gateway key and kill the node with judge_unavailable, no fallback_reason and no attempt_note; an isolation refusal (a Codex tool item, a Claude Code error_max_turns result with is_error true, one turn and a permission denial printed before exit 1) requests no gateway key, kills the node with judge_unavailable, leaves subscription_outage false and no fallback_reason, and appends an attempt_note opening with the judge fallback refused prefix for attempt 1 and the refusal's reason and a WARNING carrying it; each transport's JudgeUnavailableError has outage true exactly for the outage set (the usage window exhausted or rate-limited, an authentication failure or a revoked or missing token, the CLI missing, crashing or exiting nonzero, its timeout, its output cap; in Ergane's terms a missing token, a CLI that cannot start, a nonzero exit, the timeout, the 2 MiB bound and a failed turn the CLI reports, Claude Code's exit 1 after a success result with is_error true or after non-JSON output included) and false for an isolation refusal, error_max_turns and output from a zero exit that is not the CLI's documented shape, Claude Code's exit 1 after num_turns 2, a permission denial or error_max_turns with one turn included, decided from Ergane's own classification and documented result fields and never from a tool's message text; a verdict with a fallback_reason, an UNAVAILABLE verdict with subscription_outage true, and one with neither round-trip through the evidence store, whose JSON holds both keys in all three, and a stored judge JSON with both keys removed reads back fallback_reason None and subscription_outage false.
      decision: spec.md FR-016 to FR-018; Bryan 2026-12-11, Loudly fall back, with the Operator's reading of answer 3 (2026-12-11); D-100 in the spec's pull request
    - path: tests/test_codex_judge.py
      status: existing
      disposition: replace
      assertion: test_subscription_judge_requires_a_complete_explicit_declaration replaces its fallback another-model case, which FR-016 now admits, in place with write_scope docs, which the judge rule refuses; every other case, its position and every other test in the module are unchanged.
      decision: spec.md FR-016; D-100 in the spec's pull request
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: preserve
      assertion: A subscription judge with fallback null still makes one judge request and kills its node as judge unavailable when the stub exits 1, still sends codex-subscription with no key when it exits 0, and an epic kill still reaps the scorer within 1.25 s.
      decision: spec.md FR-017
    - path: tests/test_verify_store.py
      status: existing
      disposition: preserve
      assertion: Every stored verification result, its judge verdict included, still round-trips unedited, and the schema and columns are unchanged.
      decision: spec.md FR-018
    - path: tests/test_116_the_record_says_what_the_judge_saw.py
      status: existing
      disposition: preserve
      assertion: The stored judge JSON still writes gates_shown in both directions and still reads a row written before that field.
      decision: spec.md FR-018
    - path: tests/test_239_recorded_persona_snapshot.py
      status: existing
      disposition: preserve
      assertion: The recorded routing snapshot still re-validates every persona through _build_persona and still refuses a noncanonical one.
      decision: spec.md FR-016
    - path: tests/test_195_us5_scorer_boundary.py
      status: existing
      disposition: preserve
      assertion: The scorer-readiness tests pass unedited; the per-persona subscription check sends the same backend and route for every frozen judge.
      decision: spec.md FR-017
    - path: tests/test_verify_activities.py
      status: existing
      disposition: preserve
      assertion: Every run_judge activity test passes unedited; an outage still raises ApplicationError of type JUDGE_UNAVAILABLE.
      decision: spec.md FR-017
    - path: tests/test_judge.py
      status: existing
      disposition: preserve
      assertion: The gateway transport's JudgeUnavailableError cases pass unedited, outage false by default.
      decision: spec.md FR-017
    preserved_behavior:
    - US1's and US2's test modules pass unedited; the development command runs both.
    - A gateway-judged epic, and a subscription judge with no fallback, behave exactly as before, call for call; every Codex refusal keeps its reason string, delivery and event check, and _invoke_cli called without failed_stdout behaves exactly as before.
    - require_judge_pass still holds for every subscription-judged epic, so no judge's outage yields a PASS, and judge_unavailable keeps its meaning.
    - The verification row's persona, model_alias and route still name the builder, and the evidence store's schema is unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_288_us3_a_subscription_judge_falls_back_loudly.py tests/test_codex_judge.py tests/test_subscription_judge_workflow.py tests/test_288_us1_claude_code_judges_on_the_subscription.py tests/test_288_us2_a_subscription_judge_scores_any_target.py tests/test_verify_store.py tests/test_116_the_record_says_what_the_judge_saw.py tests/test_239_recorded_persona_snapshot.py tests/test_195_us5_scorer_boundary.py tests/test_verify_activities.py tests/test_judge.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The single redeploy of US1''s release, after US3 merges, serves this story. The fallback is observed live only once a subscription judge that declares a fallback is switched in (release step 4, decided at release) and later goes unavailable; until then US3 is proved by its tests alone, and the release reports it as not yet observed live. The Operator never forces an outage to observe it.'
    writes:
    - factory/config.py
    - factory/workgraph/workflow.py
    - factory/verify/models.py
    - factory/verify/store.py
    - factory/verify/judge_transport.py
    - factory/verify/codex_judge.py
    - factory/verify/claude_judge.py
    - factory/activities/verify_activities.py
    - docs/subscription-judge.md
    - docs/architecture.md
    - tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
    - tests/test_codex_judge.py
    - specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
