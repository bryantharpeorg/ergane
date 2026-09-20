> Historical source research, retained for checked facts. Story ownership and
> dispatch order are superseded by the current spec/plan/tasks and release allocation.

> Discovery record. The refined [spec](spec.md), [plan](plan.md) and [tasks](tasks.md)
> supersede its earlier open questions and proposed ordering; current release
> status is in [readiness](../../docs/operator-release-2026-09-19/readiness.md).

# Operator subscription continuity — verified boundaries

Checked 2026-09-20 at `7cfa628139718fe79b13624b1f157d01c166c994` plus the official
client documents listed in192's [binding research](../192-one-launch-restores-the-operators-working-context/research.md).
No login/account-status read, model call, credential change or failover was
performed during this planning pass.

## Subscription must be an observed route, not absence of a key

[Codex authentication](https://learn.chatgpt.com/docs/auth.md) distinguishes
ChatGPT subscription access from usage-based API access. Its documented forced
login setting can log out a mismatched active credential. Therefore applying
that setting against an unchecked shared profile is not a read-only readiness
test. Validate the selected account/route through a supported non-refreshing
status interface and preserve credential ownership before launch. Do not copy,
replace or log out credentials just to establish the intended route.

[Claude authentication](https://code.claude.com/docs/en/authentication.md)
distinguishes Claude.ai subscription accounts from Console access. Current
Console login can use an OAuth profile without creating an API key. Thus
“logged in” or “no API key present” does not establish subscription billing.
The [CLI reference](https://code.claude.com/docs/en/cli-reference.md) documents
`claude auth status`; its actual versioned output still needs role/route
qualification before being used as the source of a subscription claim.

[Claude programmatic use](https://code.claude.com/docs/en/headless.md) documents
that bare mode does not use the subscription login. Do not copy an API-backed
bare-mode example into the197 operator binding. Preserve the native subscription
profile and refuse unsupported or ambiguous authentication rather than silently
falling through to another billing route.

Ambient API credentials, custom provider endpoints and account profiles are
relevant launch inputs.195 owns the resolved evidence and last-boundary check;
197 owns permitted provider transitions. Inspect references/typed status,
not raw credentials, and construct only the explicitly supported environment.

## Availability is not a boolean

Keep at least these distinct: not configured, missing/expired login, wrong
billing route, unsupported role/client/model, confirmed limit with reset data,
transport outage, eligible subscription with dated evidence, and unknown.
Credential-owner busy is resource contention, not proof that a provider is down.

The [Codex app-server reference](https://learn.chatgpt.com/docs/app-server.md)
documents account reads, rate-limit reads and update notifications. Those are
potential evidence sources for a qualified owned binding; they do not authorize
refresh, login, buying credits or changing the account. Do not infer equivalent
structured signals for Claude from Codex's schema. The actual supported Claude
signal contract needs a fixture and installed-client qualification.

Do not parse arbitrary assistant prose as a quota signal or test availability
with repeated model calls. Only qualified structured/error evidence may drive
deterministic switching. Unknown status needs a bounded observation policy,
not an invented reset time or an assumption that another subscription works.

## Provider switch is a new invocation with restored context

The accepted switching roles are operator agent and supervisor only. Builder and judge
records, actual routes and pending review remain frozen. Each switch records
the selected role, prior/new provider, model/route, reason/evidence, policy
revision, new invocation and restored-context identity. Previous usage/history
must remain attributed to the provider which ran it.

Use192's compact brief and visible-history references in a new provider-native
session. A Codex session id is not a Claude session id, and hidden/native state
does not migrate. Persist exact host/project/native ids; a global “resume last”
shortcut can attach unrelated work after a disconnect.

Fence or reconcile the previous owned turn before a new provider may perform
effects. If an external action may already have succeeded, use162/196's durable
action identity and owning-system observation before repeating it. A provider
change cannot reset recovery limits, expand a mandate, authorize pending
decisions or duplicate an in-doubt action.

## Quiet behavior when no route is usable

D10 requires preserving state and continuing available deterministic monitoring
when operator subscriptions are unavailable. Keep provider-neutral status and
decision access available without a model call. Do not turn that condition into
an epic failure, finished batch or repeated unchanged alert.

The selection policy still needs concrete order, cooldown/hysteresis, evidence
freshness and recovery behavior. Separate the following choices in refinement:

- Choosing a permitted alternative after a qualified failure.
- Retesting the failed provider without spending a model turn.
- Staying with a functioning alternative versus automatically switching back.
- Resuming pending agent actions only after fresh mandate/ownership checks.

The operator has approved automatic allowed-subscription failover, not every
possible failback/oscillation policy. Source research can choose implementation
mechanisms; remaining user-visible behavior belongs in the interview.

## Source and qualification ownership

Reuse `factory/workgraph/credential_status.py` for typed current credential
evidence and current159/180 ownership/fencing patterns; do not use factory
builder-home credential copying as an operator-session migration mechanism.
Reuse167/181's immutable invocation attribution.192 owns client/context binding,
195 owns launch proof,162 owns the host supervisor,196 owns action authority and
recovery counters, and194 owns required-review waiting.

The local versions/help checked for192 show that resume/programmatic commands
exist. They do not prove subscription entitlement, current quota, a functioning
operator-role turn or safe failover. Final tests must cover:

1. Subscription success, Console/API login, missing credentials and unknown
   account type: only the configured permitted subscription may start a turn.
2. Confirmed outage with one permitted alternative: one transition/new invocation,
   correct compact context and one provider-change notice.
3. Both unavailable: no provider call or paid fallback; current monitoring,
   pending decisions and durable state remain accessible.
4. Crash after external success and before outcome recording, followed by switch:
   no repeated action; uncertain completion remains explicitly unresolved.
5. Alternating availability and stale reset data: bounded checks, no switch storm
   or recovery-budget reset; actual policy decides any failback.
6. Attempted builder/judge switch: refused; preserve their work and actual route.
7. Authentication guard encounters a different active profile: no logout, token
   copying, configuration rewrite or account change as a side effect of checking.

Complete this as a sized trio after the remaining selection/ownership policies
and client contracts are settled. No competing generic provider framework,
credential store, public server or new subscription service is included.
