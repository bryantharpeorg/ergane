# Plan: A subscription judge can run Claude Code, on any target

## Reviewed source

Reviewed at `9fb6090cb04fde233a992d7f7529f9ae73376dc2` on `ergane-buildout`
(#1008). Recheck every anchor by its symbol at your assignment base; the line
numbers are hints.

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
  names `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`. The release check confirms
  the argv and the fields on a real call.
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
  256 to 257. This draft's commit already does;
- appends the decision below to `docs/decisions.md`. **D-099 is a placeholder.**
  #1005 took D-098, and spec 286, drafted elsewhere, also plans D-099. The
  decision takes the next free number at the ready flip, and every `D-099` in
  this trio is renamed with it;
- amends Constitution Principle XI to 2.23.0 with the paragraph below;
- edits `tests/test_190_us3_governance.py` the way #1005 did for 2.22.0. In
  `test_d057_appends_after_d056_and_keeps_the_private_cell_closed`,
  `"**Version**: 2.22.0 |"` becomes `"**Version**: 2.23.0 |"`. In
  `test_d098_a_test_never_spells_out_a_third_party_tools_message`, the
  version-line pin becomes the history note `"2.22.0 — D-098:"`. The four
  comments that say D-098 (2.22.0) is the current version name D-099 (2.23.0).
  A new `test_d099_…` checks the entry, the paragraph and the version line;
- keeps every phrase that test pins, byte for byte: "independent gateway
  judge", "Claude/gateway rollback", D-077's sentence naming "the exact
  organization-owned private `bryantharpeorg/ergane`", and "`bryantharpeorg/ergane`
  still requires observed private visibility. No other target, public or
  private". The 2.23.0 note goes before `2.22.0 —` without reflowing any later
  line, because `test_d078_…` compares the history after `(2.17.0 —` byte for
  byte.

Bryan approves the text of both at the ready flip (answer 5, still pending).
Answers 1 to 3 are folded into both below. No story writes
`docs/decisions.md`, `.specify/memory/constitution.md` or
`tests/test_190_us3_governance.py`.

### Draft decision

```markdown
## D-099 · A subscription judge may run Claude Code as well as Codex, on any target, with a loud gateway fallback (decided)

**Date**: <the ready flip's date>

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
  subscription scorer is unavailable (its window exhausted, its token revoked,
  or a CLI failure its backend classes as unavailable), the gateway judge
  scores the node with that model, in a scoring job of its own. The fallback
  is never silent: the verification record names the model that scored and
  the unavailable reason, the node's status shows it, and the worker logs a
  warning. Actual judge agreement is still required, so an unavailable or
  failing fallback cannot yield a PASS. With no fallback declared, an
  unavailable scorer stays UNAVAILABLE. This supersedes D-059's "no fallback"
  for a declared gateway fallback, and Principle XI's "without provider keys
  or fallback" to the same extent.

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
D-099 widens the scoring-only exception, and nothing else. An operator may
select a Codex/subscription or a Claude Code/subscription **scorer** for any
target; observed visibility no longer decides it. Either scorer declares model,
reasoning effort and a timeout of at most 600 seconds, runs tool-free on the
evidence Ergane assembles, and may declare one gateway fallback model. When the
scorer is unavailable, the gateway judge scores with that model, and the
fallback is recorded, shown on the node and logged, never silent; with none
declared, an unavailable scorer stays unavailable. Actual judge agreement is
required either way. The Claude Code scorer authenticates only with the
worker-declared long-lived token the subscription builders use, in an empty
scratch home, and never with the operator's interactive login or an API key.
Either scorer may be the independent judge a subscription builder's landing
requires, including on the account a Claude subscription builder also uses.
Builder routes, targets and landing are unchanged.
```

The version line's new note: `2.23.0 — D-099: Principle XI widens the
scoring-only exception to a Claude Code/subscription scorer and to any target,
lets either scorer be the independent judge, and lets it declare a loud
gateway fallback; builder routes and targets are unchanged.`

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
| US3 the loud fallback | 22 to 30 KB | one rule clause, one verdict field, one workflow branch, one test module, two doc paragraphs |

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
the workflow branch and the per-persona check about 4 to 5 KB with diff
context; the rule clause, the verdict field and its two store lines about 2 KB;
docs about 2 KB; one replaced test case; its test module 12 to 16 KB; evidence
at most 4 KB. In US1 it would make US1 about 63 to 72 KB plain and above the
98,304 refusal at 285's worst overrun. Alone, US3 tops out near 52 KB at that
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
`_unavailable` with Ergane's own reason, each of: output that is not one JSON
object; `type` not `result`; `subtype` not `success` or `is_error` not exactly
`False`; `num_turns` not exactly the int 1; `permission_denials` not exactly
`[]`; `result` not a nonempty string; `session_id` not a nonempty string. It
then returns:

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

### The verdict field

`JudgeVerdict` gains, after `gates_shown`:

```python
    #: 288 FR-018: None when the declared judge scored. Otherwise the
    #: subscription judge's unavailable reason, "<backend> <model> unavailable:
    #: <reason>", and `model_alias` is the gateway fallback alias that scored.
    fallback_reason: str | None = None
```

`_judge_to_dict` writes `"fallback_reason": judge.fallback_reason` in both
directions, as it writes `gates_shown`, and `_judge_from_dict` reads
`data.get("fallback_reason")`, so a row written before US3 reads `None`. It
rides in the `judge_verdict` JSON column, which is the judge's own record. The
row's `persona`, `model_alias` and `route` columns stay the builder's (trap 19).
No schema, column or other key changes.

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
                or len(judge.models) != 2 or self._kill_requested):
            return verdict
        reason = (f"{_subscription_scoring_backend(judge.agent)} {judge.model_alias} "
                  f"unavailable: {verdict.feedback}")
        gateway = replace(judge, route=ROUTE_GATEWAY, model_alias=judge.models[1],
                          models=[judge.models[1]], reasoning_effort=None)
        verdict = replace(
            await self._scoring_job(<the same arguments, gateway for judge>, fallback=True),
            fallback_reason=reason,
        )
        note = (f"judge fallback: attempt {attempt} scored on the gateway by "
                f"{gateway.model_alias}; {reason}")
        self._nodes[node.id].attempt_note = note
        workflow.logger.warning("%s", note)
        return verdict
```

`verdict.feedback` of an UNAVAILABLE verdict is the outage message the library
already scrubbed, Ergane's own words. The fallback runs the gateway branch of
`_score` unchanged: `run_judge` under `_JUDGE`, route `gateway`, backend
`litellm-chat-completions`, its own key, its own re-asks and teardown. Its key
alias differs from the subscription lease's by the invocation id, and the
subscription lease is torn down first. `_verify` is unchanged:
`require_judge_pass` still holds for the whole epic, so the fallback's PASS is
the only way through, and its UNAVAILABLE fails the node as today.

No fallback runs on an epic stop, on a verdict that is not UNAVAILABLE (a
FAIL, a RETRY or a parse-exhausted FAIL is an answer), on any error that is
not an outage (it propagates, as today), or for a judge with no fallback.

### Where it is loud

| Surface | What it shows | New? |
| --- | --- | --- |
| verification row, `judge_verdict` JSON | `model_alias` is the fallback alias; `fallback_reason` names the backend, model and reason | one key |
| evaluation journal | the subscription call's `unavailable` evaluation (route, backend, model, reason), then the fallback's (route `gateway`, backend `litellm-chat-completions`, the alias) | no |
| launch journal | a second judge launch: runner `litellm-chat-completions`, route `gateway`, the alias, transition reason `judge fallback scoring job` | no |
| `ergane build status` | the node's `attempt_note` line | no |
| worker log | one WARNING | no |

The row's `persona`, `model_alias` and `route` columns are not used: they name
the builder (117 US2), and `ergane build status` and the observability bundle
read them that way. `judge_unavailable` keeps its meaning: true only when the
verdict that decided the attempt is UNAVAILABLE. Setting it on a fallback PASS would print "PASS
reached without judge agreement" in the pull request body, which would be
false. A fallback note names its attempt because `attempt_note` persists until
another note replaces it.

### Docs

- `docs/subscription-judge.md`: the sentence "Returning to the gateway entry is
  an explicit operator change, never an automatic fallback." becomes a short
  fallback section. An entry may declare `fallback:` with a gateway alias.
  When the subscription judge is unavailable, the gateway judge scores that
  node with it in a scoring job of its own, and actual agreement is still
  required. The section lists where it is reported (the table above). With
  `fallback: null`, an unavailable judge stays UNAVAILABLE and the node is
  killed. Returning to the gateway for good is still an explicit registry
  change. Preflight does not check a subscription judge's fallback alias, so a
  wrong one fails closed at the first fallback.
- `docs/architecture.md` §6.2: one sentence after "cannot yield a PASS" saying
  a declared gateway fallback model scores in its place, loudly.

### The test module

`tests/test_288_us3_a_subscription_judge_falls_back_loudly.py`. A world,
`FallbackWorld(SubscriptionWorld)`, sends a judge key request whose route is
`gateway`, and a judge request whose backend is `litellm-chat-completions`, to
`ScriptedWorld`'s own scripted activities, recording each request once. Every
other judge request goes to the real activities, as in `SubscriptionWorld`. The
gateway scoring is scripted with `judge_pass("synthetic-gateway-judge")`,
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
records `make_result` from `tests/test_verify_store.py`, with and without a
`fallback_reason` on its judge, into a store under `tmp_path`, reads it back,
and reads the raw `judge_verdict` text.

### Writes

- `factory/config.py`
- `factory/workgraph/workflow.py`
- `factory/verify/models.py`
- `factory/verify/store.py`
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
- **`compose_result`, `judge_unavailable` and the pull request body** (US3
  design, "Where it is loud").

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

1. The spec's pull request, with D-099 and 2.23.0, landed before dispatch.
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
   most 600 (today's entry has 3600), a gateway `fallback:` alias (today's
   judge model, `ollama-cloud/glm-5.4`, is the obvious one; also his call),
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
   Do not edit `codex_judge.py`: `tests/test_codex_judge.py` calls
   `codex_judge._invoke_cli` directly.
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
    append to `judge_requests` and `key_requests`.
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
    `fallback_reason` defaults to `None`, so older payloads decode.
    `EpicWorkflow` is pinned besides.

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
   There is no same-runner refusal. Folded into D-099 and the 2.23.0
   paragraph.
3. **The shared window: "Loudly fall back".** When a subscription judge,
   Claude Code or Codex, is unavailable, the gateway judge scores the node
   with a declared fallback model instead of the node going UNAVAILABLE and
   being killed, and the fallback is loud. US3 builds it, and D-099 supersedes
   D-059's "no fallback" for this case.
4. **The live switch: "glm 5.4 is fine for now".** The live judge stays
   `ollama-cloud/glm-5.4` on the gateway. Switching is decided at release, and
   the model, effort, timeout and fallback alias are release-time questions
   (Release, step 4).
5. **Approve D-099 and 2.23.0:** still pending Bryan at the ready flip, now
   with answers 1 to 3 folded in.

Still open, none of which blocks a story's code:
- at the ready flip, Bryan's approval of the D-099 and 2.23.0 text, and
  D-099's final number;
- at release, whether and when to switch, with which model, effort, timeout
  and fallback alias; whether plate-solver's own judge follows; and whether
  the account has extra usage turned on.

## Refinement Record

```yaml
version: 1
reviewed_revision: 9fb6090cb04fde233a992d7f7529f9ae73376dc2
stories:
  US1:
    tests:
    - path: tests/test_288_us1_claude_code_judges_on_the_subscription.py
      status: new
      disposition: add
      assertion: A claude-code subscription judge with a Claude Code effort, a 1-600 timeout, no fallback, read scope and no worktree loads, and with no effort, effort minimal, timeout 601 or none, worktree scope, a worktree or agent antigravity with a gemini- model is refused, while a Codex judge with effort minimal loads; scoring runs the stub claude with exactly the 23 arguments after its name that spec FR-003 lists, --setting-sources with an empty argument and --safe-mode included, and the scenarios and diff on stdin; the child's environment is exactly the parent's PATH, LANG and TERM, HOME, the parent's CLAUDE_CODE_OAUTH_TOKEN, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 and CLAUDE_CODE_DISABLE_CLAUDE_MDS=1 and none of the parent's Anthropic, gateway, OpenAI, XDG or Claude config variables; its HOME was empty, sits inside its working directory, is neither the parent HOME nor the caller's cwd, and both are gone after; the parent HOME's planted credential and settings files are unchanged and not copied; with no token scoring is unavailable before any child starts; a success result with one turn and no denial passes and records route subscription, backend claude-code-subscription, model, effort, tested revision, the session id as deliveries[0].response_id, the three-part prompt sum, output tokens, cache-read tokens and partial usage, and no cost; every other result shape, a nonzero exit, a timeout and output over 2 MiB are unavailable and echo none of the stub's text; a non-JSON, scenario-less or contradictory verdict is not PASS; the stub's forked child is reaped on timeout, cancel and success; run_judge raises ValueError for the Claude backend with a key or the gateway route and starts no child; the activity heartbeats while the stub sleeps 1.5 s; a one-node epic on a private target with the Claude judge passes with a keyless claude-code-subscription request, matching launch and evaluation, and replays.
      decision: spec.md FR-001 to FR-011; Bryan 2026-12-11; D-099 in the spec's pull request
    - path: tests/test_codex_judge.py
      status: existing
      disposition: replace
      assertion: test_subscription_judge_requires_a_complete_explicit_declaration replaces its agent claude-code case, which FR-001 now admits, in place with agent antigravity and a gemini- model, which reaches the judge rule, and appends agent claude-code with effort minimal at the end of the parametrize; both are refused, and every other case, its position and every other test in the module are unchanged.
      decision: spec.md FR-001; D-099 in the spec's pull request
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
      - 'release owner: Operator, each step on Bryan''s yes. Anthropic''s terms for headless subscription use through a setup-token token were read on 2026-12-11, and Bryan accepted continuing (plan, Release). The spec''s pull request with D-099 and constitution 2.23.0 lands before dispatch. After US3 merges, one worker redeploy with no attempt in flight serves all three stories. One real call of factory.verify.claude_judge.complete on the worker host, with TMPDIR in a fresh directory whose parent holds a canary CLAUDE.md asking for a failing verdict, returns a Completion, which by construction passed the result checks, its counters are not null, and parse_verdict on its content yields the synthetic passing verdict and not the canary''s; the scratch directory is gone and the stat of the operator''s .claude/.credentials.json is unchanged. The call certifies the one Claude Code version ~/.local/bin/claude resolves to and is repeated after a Claude Code update. Only then, and only if Bryan decides at release to switch (the live judge stays the gateway''s ollama-cloud/glm-5.4 for now), the shared registry''s judge may be switched to the Claude Code entry with the model, effort, a timeout of at most 600 and a gateway fallback alias he chooses then. A ~/.config/ergane/personas.d/*.yaml that declares its own judge, plate-solver''s today, wins over the registry (D-079) and keeps its judge until that target''s operator or Bryan switches it; the Operator does not edit it.'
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
    open_questions: []
  US2:
    tests:
    - path: tests/test_288_us2_a_subscription_judge_scores_any_target.py
      status: new
      disposition: add
      assertion: A one-node epic whose judge is the Codex or the Claude Code subscription entry, on a target observed PUBLIC, INTERNAL, PRIVATE or with an empty visibility, does not fail at start; its node is scored with that judge's backend and no key and passes, and the history replays.
      decision: spec.md FR-013; Bryan 2026-12-11; D-099 in the spec's pull request
    - path: tests/test_subscription_judge_workflow.py
      status: existing
      disposition: replace
      assertion: test_native_workflow_scores_without_a_gateway_key runs the same assertions for PUBLIC as for PRIVATE, a passing node for exit 0 and a node killed as judge unavailable for exit 1, in place of the observed-private refusal; its name, both parametrizations and every other test are unchanged.
      decision: spec.md FR-013; D-099 in the spec's pull request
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
      assertion: A Codex or Claude Code subscription judge declaring a fallback alias loads and the epic freezes the alias as its second model, while write_scope docs is still refused; with the subscription judge unavailable (Claude Code with no token, Codex whose stub exits 1) and gateway scoring scripted to pass, the node passes, a second judge key request names route gateway, models exactly the fallback alias, backend litellm-chat-completions, transition reason judge fallback scoring job and an invocation id ending :fallback, the second judge request names backend litellm-chat-completions, route gateway, the alias and a nonempty key, the recorded judge verdict names the alias as model_alias with a fallback_reason beginning with the subscription backend, its model and the word unavailable, judge_unavailable is false, the journal holds one unavailable subscription evaluation, the node's attempt_note opens with the judge fallback prefix for attempt 1 and names the alias and the reason, a WARNING carries that note, and the history replays; a fallback that fails a scenario or is itself unavailable does not pass and still carries fallback_reason; with no fallback there is one judge request, no gateway key, a killed node with judge_unavailable, no attempt_note and no warning; an epic stop requests no gateway key; a verdict with and without fallback_reason round-trips through the evidence store, whose JSON holds the key in both, null in the second.
      decision: spec.md FR-016 to FR-018; Bryan 2026-12-11, Loudly fall back; D-099 in the spec's pull request
    - path: tests/test_codex_judge.py
      status: existing
      disposition: replace
      assertion: test_subscription_judge_requires_a_complete_explicit_declaration replaces its fallback another-model case, which FR-016 now admits, in place with write_scope docs, which the judge rule refuses; every other case, its position and every other test in the module are unchanged.
      decision: spec.md FR-016; D-099 in the spec's pull request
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
    preserved_behavior:
    - US1's and US2's test modules pass unedited; the development command runs both.
    - A gateway-judged epic, and a subscription judge with no fallback, behave exactly as before, call for call.
    - require_judge_pass still holds for every subscription-judged epic, so no judge's outage yields a PASS, and judge_unavailable keeps its meaning.
    - The verification row's persona, model_alias and route still name the builder, and the evidence store's schema is unchanged.
    checks:
      development:
      - mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_288_us3_a_subscription_judge_falls_back_loudly.py tests/test_codex_judge.py tests/test_subscription_judge_workflow.py tests/test_288_us1_claude_code_judges_on_the_subscription.py tests/test_288_us2_a_subscription_judge_scores_any_target.py tests/test_verify_store.py tests/test_116_the_record_says_what_the_judge_saw.py tests/test_239_recorded_persona_snapshot.py tests/test_195_us5_scorer_boundary.py
      handoff: declared_gates
      independent: declared_pipeline
      release:
      - 'release owner: Operator. The single redeploy of US1''s release, after US3 merges, serves this story. The fallback is observed live only once a subscription judge that declares a fallback is switched in (release step 4, decided at release) and later goes unavailable; until then US3 is proved by its tests alone, and the release reports it as not yet observed live. The Operator never forces an outage to observe it.'
    writes:
    - factory/config.py
    - factory/workgraph/workflow.py
    - factory/verify/models.py
    - factory/verify/store.py
    - docs/subscription-judge.md
    - docs/architecture.md
    - tests/test_288_us3_a_subscription_judge_falls_back_loudly.py
    - tests/test_codex_judge.py
    - specs/288-a-subscription-judge-can-run-claude-code-on-any-target/artifacts/us3-evidence.md
    no_write_reason: ""
    shared_writes: []
    open_questions: []
```
