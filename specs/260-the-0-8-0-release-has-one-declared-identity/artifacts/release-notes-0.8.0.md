# Ergane 0.8.0

Ergane 0.8.0 is the first release from 0.7.0. It is a stability release: a
verified story is no longer lost to a cancelled check, a failed cleanup, a forge
outage or a merge-queue ejection, and the size limit on a change is now
separate from the limit on what the judge reads.

## Upgrade

If you installed the published package, upgrade in place:

```bash
uv tool upgrade ergane-cli
```

For a new installation, follow [operator setup](../getting-started.md) and the
[installation reference](../cli/install.md).

## What changed since 0.7.0

- **Cancelled checks end the wait.** A required check that is cancelled or
  times out is recorded at once as a terminal result, instead of leaving a
  verified story to wait for the stall timer. The cause is recorded as an
  execution failure, not blamed on the story's code (247).
- **Cleanup cannot kill a landing.** A merged story stays merged when removing
  its worktree fails afterwards. A dependent story that can never run now ends
  with a reason that names the dependency, instead of staying pending (255).
- **Forge outages do not discard verified work.** When GitHub cannot be reached
  while a verified story is landing, the factory keeps trying and still sees a
  merge that happened during the outage. If the outage outlasts a new landing
  dial, `--forge-unavailable-after-s` (default 30 minutes), it pages the
  Operator (256).
- **Merge-queue ejections are noticed.** When the merge queue drops a verified
  story's pull request, the next landing poll notices and routes it by the
  removal reason. `ergane build status` says which waiting state an enqueued
  story is in (258).
- **A gate waiting for a slot stays alive.** A gate queued for its host's gate
  slot stays alive while it waits, and starts only if its whole deadline still
  fits. A wait that runs out ends the story with a named reason, not as a failed
  gate (257).
- **Gates run at the host's declared width.** `ERGANE_LOCAL_PROFILE` in the
  worker's environment now reaches the factory gate, which no longer falls back
  to `local-4`. No other worker variable reaches the gate (259).
- **A story cannot move its own bar.** A change that edits the spec, plan or
  tasks its story is measured against is refused before it can land. Criteria
  drift is measured against the bytes the story started from (137).
- **Independent size limits.** A change above the preferred 65,536 bytes is
  admitted with a warning, and one above the hard ceiling (98,304 bytes unless
  declared) is refused before the expensive gates. The judge reads the complete
  diff and gate evidence under its own 131,072-byte limit (225).
- **Test reliability.** Three intermittent test failures are fixed, and the
  hosted timing hints that balance the CI partitions were refreshed.

## Release scope

0.8 is the two-week stability plan plus independent size limits (D-076). The
plan's third item, that the judge cannot waive a concrete counterexample, was
already delivered by 173 in 0.6.0. The maintenance fixes 241–245, 248 and 249,
and spec 252, are not part of 0.8.0. Generated CI activation (233), the
remaining recovery-pilot admission work (239) and the qualification programme
(222) remain deferred.

## Known issues

- The stack probe still watches only the legacy `ergane-worker.service` unit.
  A host that runs only versioned workers (`ergane-worker@<version>`) is
  reported as degraded even when those workers are healthy. A fix is planned
  for a later release.

## Support boundary

Docker/container support is not included in 0.8.0. No 0.8.0 GHCR image or
Compose release asset is published. Docker/container operation is not qualified.
Deferred specs 178 and 179 own container repair and lifecycle qualification for a
future release.
