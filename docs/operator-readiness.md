# Operator readiness requirements

Schema v2 targets may declare extra executable readiness requirements without
changing gates. Leave `readiness` absent until the installed worker parser is
upgraded; then a minimal opt-in is:

```yaml
readiness:
  required_tools:
    - codex
  static_cache_ttl_s: 300
```

Names are executable names resolved on the worker's filesystem, not shell
commands or absolute paths. Declaring `codex` checks for that executable; it
does not prove account qualification or install a browser. Empty and omitted
requirements preserve existing behavior.

An epic freezes its launch settings when it is dispatched: `runtime`, `standards` and
`required_tools`. Before each builder starts, they are compared with the manifest in
the target checkout as it stands then. Any other edit to that manifest, such as a gate
command, stops nothing; the receipt says `manifest changed; launch settings unchanged`.
An edit to one of the three, or one that leaves a manifest this worker cannot read,
refuses the launch. No agent starts, no attempt is spent, and one page says what was
refused and offers `KILL`, `PAUSE_EPIC` and `KILL_EPIC`; silence ends that story. An
epic dispatched before the comparison was narrowed still compares the whole file.

`static_cache_ttl_s` is 0–3600 and defaults to 300. Zero disables reuse. Static
identity includes the executable, manifest and standards fingerprints, policy
version, host boot/deployment identity and credential-owner generation/expiry.
Owner and admission state are rechecked on every use; a cached readiness result
never authorizes a later effect.
