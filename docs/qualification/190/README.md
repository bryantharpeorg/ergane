# Redacted supported-version Codex event fixture

The bounded fixture is derived from the externally supplied successful private
pilot record for standalone Codex CLI `0.154.0`. It retains the current thread
identity, four agent messages, six successful commands, two file-change events,
and complete token usage while replacing private values. The observed raw stream
was 4,294 bytes with no stderr; the raw stream, prompts, credentials, and
repository content remain in the authorized private store. The worker identity is
separate from the landed candidate source used by the successful external harness.
The packet records the judge identity and configuration without claiming the
current EpicWorkflow judge verdict.
