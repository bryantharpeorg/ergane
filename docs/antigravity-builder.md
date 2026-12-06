# Antigravity as a builder

A persona may declare `agent: antigravity` (D-089). Ergane then runs Google's
`agy` binary headless in the node's worktree and reads the result from the
stream it prints. Antigravity is a third builder runner beside Claude Code and
Codex. It changes nothing for a persona that does not name it.

## The persona

Add the persona to the worker host's registry. Nothing selects the runner
until a persona names it.

```yaml
antigravity-implementer:
  agent: antigravity
  route: subscription
  model: gemini-4-neon
  reasoning_effort: high
  write_scope: worktree
  needs_worktree: true
  timeout: 14400
```

The registry refuses an Antigravity persona that breaks any of these rules,
and names what it saw:

- **Route.** `route: subscription` is the only route. A declared `gateway` is
  refused, and so is a missing `route`, which reads as the gateway route.
- **Model.** The model must start with `gemini-`.
- **Fallback.** There is no fallback model.
- **Effort.** `reasoning_effort` is optional. When it is declared it must be
  one of `low`, `medium`, `high`, `xhigh` or `max`.

The model name above is an example. Declare the Gemini model your account
offers.

## The login

Ergane never reads, copies or refreshes the Antigravity login. `agy` fetches
it from the desktop keyring over the session bus.

On the worker host:

1. Run `agy` once, interactively, and log in.
2. Unlock the desktop keyring. A locked keyring holds a login `agy` cannot
   read, and the attempt fails as if nobody had logged in.
3. Install `xdg-dbus-proxy`. Inside `bwrap`, `agy` reaches the keyring through
   one `xdg-dbus-proxy` per attempt, which passes `org.freedesktop.secrets`
   and nothing else. Its socket is bound read-only at `/run/user/<uid>/bus`.
   No other runner's sandbox gets a bus.

An Antigravity attempt's home holds the git identity and no credential file.
Its environment holds `HOME`, the pass-through variables and the archive
directory, and no Claude, gateway or Codex variable.

## The terms (D-089)

Google's Antigravity Additional Terms, as read on 2026-12-06, permit using
the Antigravity CLI in headless mode and calling it as a tool from another
harness. They forbid using Antigravity's OAuth tokens outside the official
runtime, and pooling an entitlement across users.

Ergane stays inside both lines by running the unmodified `agy` binary and by
never reading a token. The terms say nothing about concurrent sessions. The
one lease is therefore prudence, not a term.

**Residual risk.** The Secret Service API is the keyring's own API. An
unlocked keyring answers any secret it holds, not only Antigravity's, so a
builder attempt on this host can read them. The proxy limits which service
the sandbox reaches; it cannot limit which secret that service returns. Read
this before adding an Antigravity persona to a worker host.

## The launch

The attempt runs:

```
agy -p= --input-format stream-json --output-format stream-json --model <model> --dangerously-skip-permissions --disable-slash-commands --print-timeout 0s
```

With a declared effort, `--effort <level>` follows the model. The prompt
travels on stdin as one stream-json user message, never on the command line.

`agy` exits 0 when it fails as well as when it succeeds. Ergane reads the
`status` of the `result` event instead of the exit status. A logged-out `agy`
writes "Authentication required" to stderr.

## One attempt at a time

At most one Antigravity attempt runs on a host at any moment. The lease is
the runner's own and is separate from every Codex lease.

- **Before an attempt is charged**, the worker takes the lease. A second
  attempt while the lease is held is busy: it waits and is charged no attempt.
- **A lease past its expiry** is replaced, and the old one is journaled.
- **Before the lease is taken**, Ergane reads `agy usage --output-format json`,
  which spends no model turn. A missing login stops the node with a reason.
- **A used-up Gemini limit** takes no lease and charges no attempt. The node
  waits until the limit's reset time, or six hours if that is sooner, then
  tries again.
- **When the attempt ends**, the lease is released.

An epic with no Antigravity persona never takes the lease.

## Readiness

For a graph with an Antigravity runner, builder readiness requires `agy` and
`xdg-dbus-proxy` on the worker host. It refuses an `agy` older than 1.5.25,
and it refuses a limits read that fails, naming the reason.

## What does not change

- Every Claude Code and Codex rule, route and lease.
- The judge, which stays on its own persona.
- Every persona that names no Antigravity runner.
