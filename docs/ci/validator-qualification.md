# Validator qualification

The US2 driver is `scripts/ci_evidence/compare_validator.py`. It never reuses a
cached verdict: every run stages fresh trees and reads a fresh, dynamically
enumerated corpus. The baseline is the exact pinned revision below.

```text
baseline: 787ba8503855dca30a5b67c39feca463d0663666
models:   1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e
```

The driver probes the commit object. If a declared baseline repository lacks
it, it resolves the repository's Git config path with Git itself and queries
remote name `origin` from that repository's own Git context, which advertises
the symbolic default branch. Only the disposable relay's `ls-remote` and
`fetch` subprocesses receive that config path, read-only, through
`GIT_CONFIG_GLOBAL`; the relay fetches only the advertised default branch by
remote name `origin` with `--no-tags --refmap=`, so no tracking ref appears,
and its own local config is verified to retain no remote, URL rewrite, HTTP
header or credential setting. The verified pin travels under an ephemeral
private transport ref to the declared repository and then to the independent
target under default Git settings. The driver never resolves or fetches a raw
origin URL from the relay, requests an unadvertised raw SHA, widens history,
writes or reconstructs `.git/shallow`, uses `HEAD^`, pushes a support ref,
copies or parses transport configuration, or changes upload-pack
configuration. The driver removes every transport ref and the relay in
`finally` and refuses unless both repositories' refs, HEAD, shallow bytes and
checked-out worktrees are byte-identical afterwards. It refuses on a missing
or nonsymbolic default, an absent pin or wrong hash at any hop, unavailable
transport context, or unproved cleanup, and it verifies the expected source
hash at every hop.

## Parity

```bash
uv run python scripts/ci_evidence/compare_validator.py parity \
  --target "$TARGET" \
  --baseline-revision 787ba8503855dca30a5b67c39feca463d0663666 \
  --baseline-repository "$ORIGIN" \
  --work-dir "$TARGET/.us2-work" \
  --output "$TARGET/.us2-work/parity.json"
```

The driver stages the candidate and pinned baseline separately beneath the
nested work directory. Each side gets the same target context under
`anchor-context` and its own SQLite findings store. Candidate source is copied
from the declared target; the old `factory/roadmap/models.py` is then restored
in the reference tree, so only the selected parser differs while both sides use
the candidate runtime configuration. The library and CLI validate that target
context, so implementation-only source movement does not masquerade as a report
change. Only the declared tree and per-face store prefixes are normalized; ordering and every
semantic report field are compared byte-for-byte. Omitting `--members` uses
every directory under the specs root containing `spec.md`.

A repeat invocation may be issued with a new `--output`. The stage ignores the
declared work directory, so it neither copies prior output back into inputs nor
mutates source/unrelated paths. `audit` revalidates immutable comparison
output; `--corrupt severity|missing-layer|invented-finding|removed-member`
must produce an explicit mismatch.

`--workers` accepts only explicit integers 1..4 and defaults to one. Each
worker keeps one reference and one candidate library process for the lifetime
of that immutable invocation. Source setup is shared, but each member and each
library/CLI face receives a separate findings store copied from the empty template.
Each exact store prefix maps to the predecessor's logical `findings-store/`
prefix before tree normalization, including real CLI bytes. Filenames, diagnostic
content and foreign store paths remain distinguishable. Execution rows retain
the actual `library_store` and `cli_store` paths as isolation evidence.
The real CLI still runs separately for every member. One task per worker executes
its members serially; a library pipe is never shared by concurrent requests.
`--hosted` forces one internal worker and creates no thread pool. The real corpus
pytest family calls this same single-worker session once per selected partition,
then compares each freshly enumerated member as a separate pytest case. It neither
stages nor reruns the full corpus per case. A separate actual pytest-collection
control checks the exact member union against disk, independently of the driver.

The document records worker batches and their complete durations, actual per-row
process IDs, separate library/CLI launch counts and startup/member/merge times.
Startup covers transport, staging and process launch; first-request imports remain
in member time. Per-member time includes both sides, and longest-batch time is
the maximum whole-worker interval, not the longest individual member. Tests check
deterministic counts and identities, not a wall-clock performance threshold.

`cases --specs-root "$SPECS_ROOT"` writes the exact, freshly enumerated member
identities to stdout. `merge-cases` combines independently assignable parity
case documents only when they form the explicitly required `--expected` set once.
It orders the combined rows by member and checks matching revision/source/context
identities, the complete report channels and both real CLI stream hashes/statuses.
It recomputes agreement rather than trusting supplied success bits, and refuses
failed, missing, duplicate, foreign or unevidenced results. It does not create a
cached verdict or replace the complete serial gate. Reference staging removes only
its own temporary Git worktree; it never globally prunes sibling registrations.

The two-hop controls build a named, symbolic fixture origin from local history
when it contains the pin. From a shallow checkout they instead fetch configured
remote `origin`'s `HEAD` into that disposable bare origin through the same
read-only config view; they never push from or deepen the invoking checkout.

## Profiles

```bash
uv run python scripts/ci_evidence/compare_validator.py profiles \
  --target "$TARGET" \
  --baseline-revision 787ba8503855dca30a5b67c39feca463d0663666 \
  --baseline-repository "$ORIGIN" \
  --work-dir "$TARGET/.us2-work" \
  --output "$TARGET/.us2-work/profiles.json" \
  --observations 3
```

Each side runs `scripts/ci_evidence/profile_validator.py` in its own process
and tree. The pair document validates schema, complete corpus membership and
source digest, revision and source identity, side, dependency lock, and
completion of every observation before computing a reduction. It reports every
observation, elapsed and selected-symbol time distributions, and variance. It
does not claim the later 30 percent delivery target. `audit-profiles --corrupt
corpus` must fail when a later observation on either side is changed.

## Serial qualification

`serial` delegates to the existing 218 recorder and loads a report hook that
flushes each failed phase's real pytest report before a later test can time out.
`qualification` reads its packet files and writes a bounded JSON summary. It holds the optimization on
every call, setup, or teardown assertion failure and on every incomplete or
timed-out run. The timeout must be armed by readiness after those reds are
recorded; it never substitutes a startup deadline for a complete run. Only a
complete passing control releases the hold. Earlier failed tests, phases and
assertions remain in the summary beside the timeout.

The full serial gate remains `uv run pytest -q` with the unchanged 1800-second
local declaration and the separately evaluated 60-minute hosted/queue policy.
Focused timing is not a substitute for it. Legacy corpus tests and generic
runtime configuration are not modified by this story.
