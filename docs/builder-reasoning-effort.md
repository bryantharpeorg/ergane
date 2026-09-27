# Explicit Codex builder effort

A Codex persona on the subscription route may declare `reasoning_effort`,
including `high` or `xhigh`. It is optional: omission preserves the client's
existing behavior, and never silently selects a higher effort. Gateway and
non-Codex personas reject this setting; their routing is unchanged.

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
