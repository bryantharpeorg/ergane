# Explicit builder effort

A Codex persona on the subscription route may declare `reasoning_effort`,
including `high` or `xhigh`. It is optional: omission preserves the client's
existing behavior, and never silently selects a higher effort. Gateway
personas reject this setting; their routing is unchanged.

A Claude Code persona on the subscription route may declare it too (D-085),
from Claude Code's own levels: `low`, `medium`, `high`, `xhigh` or `max`. The
adapter passes it as `claude -p … --effort <level>`. Codex's `none` and
`minimal` are refused for Claude. Without a declaration the argv is unchanged
and the CLI picks its own default for the model, which for Claude Haiku 5.5 is
`medium`. The per-node home does not inherit the operator's own Claude
settings, so an `effortLevel` there never reaches a builder. The judge's rules
are unchanged. The rest of this page is about Codex.

Declare the effort beside the operator-selected model in `personas.yaml`.
The model and installed client must support that level. Registry validation
checks the known setting vocabulary, not live account access or model capability.
Codex's [`model_reasoning_effort` documentation](https://learn.chatgpt.com/docs/config-file/config-reference)
describes that capability boundary.

The ordinary node's activity resolution freezes effort alongside its model.
Debugger and promotion personas retain their own effort in the epic snapshot.
Both ordinary dispatch and merge-conflict recovery pass the effective rung's
value through the typed attempt payload to `codex exec -c
model_reasoning_effort=\"xhigh\"`; this is an argument value, not a shell command
assembled from configuration. The builder readiness receipt names the declared
effort beside the model and route. It is dispatch evidence, not a claim that a
provider accepted the request.

Changing the registry affects the next epic, not an already running one.
No default model, credential owner, route, judge setting, gate or retry cap is
changed by enabling this field. A bounded routing trial still needs its own
attempt accounting and must not claim exact per-attempt expiry from an epic-wide
registry snapshot. Qualify the chosen model/client against the separately managed
factory credential before activation; never substitute the operator login.

The operator-approved three-attempt Ergane Sol/xhigh trial is defined by D-061
and constitution XI. These instructions and the configurable field do not
activate it: exact-route qualification, protected code/policy landing and
enforceable attempt accounting are prerequisites. The gateway judge and all
gates remain unchanged, and deferred 219-US4 is not dispatched by this approval.

## Bounded launch allowance

A producing persona may declare `launch_allowance: <64-character policy digest>`.
All build rungs participating in one trial declare the **same** digest. The field
requires one explicit Codex/subscription model and effort, worktree scope, and no
fallback; it is invalid on the judge. Resolution and both ordinary/recovery
dispatch freeze it beside the model. Omitted legacy fields do not invent a limit.

Before activation, the Operator explicitly calls
`factory.workgraph.builder_allowance.initialize_allowance(factory_root, policy)`
using the accepted implementation. The closed version-1 policy declares
`trial_id`, canonical absolute `target_repo`, `model_alias`, `reasoning_effort`,
canonical `owner_directory`, `owner_id`, `host_id`, and integer `limit` from one
to three. Its canonical SHA-256 is the registry value. Initialization is an
authorized operator action, never an implicit part of dispatch. Reinitializing
the same policy preserves consumed slots; it cannot refill the allowance.

State lives at `<factory_root>/builder-allowances/<digest>.json`, private to the
Operator, outside agent worktrees and sandboxes. Use the same persistent factory
root across deployments. `read_allowance(factory_root, digest)` reads the bound
policy and reservations without mutation; a missing or corrupt file is a refusal,
not zero usage. Preserve this file after expiry and during rollback.

The actual shared launch boundary requires the exact target/model/effort and an
active lease for the declared dedicated credential owner. Bounded epics resolve
the existing owner on the worker after freezing their registry, so direct CLI
and roadmap dispatch use the same declaration. The worker must explicitly name
both `ERGANE_CODEX_BOOTSTRAP_SOURCE` and `ERGANE_CODEX_OWNER_PATH`; source identity,
host, owner, root inode and private permissions must match its existing manifest.
On a host where no attempt has been admitted yet there is no manifest: dispatch
accepts that as generation 1, the first admission writes the manifest, and a
launch still needs it. The `owner_id` and `host_id` in the policy must be the last
two names in `owner_directory` either way.
This read does not initialize an owner or read authentication bytes. A conflicting
supplied epic declaration refuses. The ordinary/recovery attempt carries the
exact redacted lease, not merely a claim that somebody holds the account.
Readiness accepts that attempt's admitted ownership; another holder remains a
mismatch. Activity readiness, credential discovery and launch recheck ownership.

A short exclusive
transaction durably reserves a slot **before** spawning the child. Concurrent
epics, ordinary retries, questions, recovery and Temporal redeliveries share the
same file. Each delivery's derived session is recorded beside its invocation;
a duplicate invocation/session refuses. The fourth reservation cannot launch.
Crashes and launch failures after reservation consume a slot conservatively:
there is no automatic refund or fallback. Reservations are not successful model
turns and never become fabricated provider usage. Expiry needs Operator review,
not an escalation answer inferred by the agent.

## Credential handback and interrupted deliveries

Bounded deliveries retain their workflow's owner lease until normal teardown.
After the entire child process group is proved dead, the existing owner journal
commits its valid refreshed candidate as the next generation. Normal completion,
timeout, cancellation and ordinary failures all use that same fence. A typed
provider rejection or invalid candidate is quarantined, not promoted.

A private `builder-current.json` inside the owner directory records only lease,
intent, candidate path, generation and process-group identity before a launch.
Redelivery fences the recorded prior writer and finalizes its candidate before
seeding from the latest committed owner generation. A completed intent replays
idempotently. An unknown spawn, missing process identity, failed fence, failed
handback or quarantine retains the owner and candidate for explicit recovery;
it cannot authorize a fresh seed or refund a reservation. The workflow stops
that bounded node before verification/requeue and retains its worktree.
Ordinary teardown also refuses to release an owner with an unsettled delivery,
including when the adapter's final response was lost. No code here logs in,
performs an HTTP refresh, answers an escalation, or automatically clears a hold.
