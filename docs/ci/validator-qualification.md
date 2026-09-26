# Validator qualification evidence

`scripts/ci_evidence/compare_validator.py` writes bounded evidence under a work
directory nested beneath a disposable git target. Output elsewhere is refused,
and the work directory is never copied back into staged inputs.

- `parity` freshly enumerates one corpus and stages candidate and pinned
  reference sides separately with separate findings stores. It runs the real
  library and CLI in separate processes and compares refusals, advisories,
  information, skipped items, checked order, findings, judge evidence, stdout,
  stderr and exit status.
- `profiles` runs matched observations on separate trees and stores and retains
  environment, schema, corpus identity, source and revision identity, lock hash,
  counters and selected-symbol timings. Every observation is checked before
  supporting a reduction; the later 30 percent target is not claimed.
- `qualification` releases only when every packet closes completely and retains
  collection, call, setup, teardown and timeout failures, packet and child-output
  hashes, and captured assertion text.

The reference must be `787ba8503855dca30a5b67c39feca463d0663666`, with
`factory/roadmap/models.py` SHA-256
`1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`. If the
target lacks that commit, fetch it into the declared repository's configured
`origin` first, verify object and source hash, then fetch only that SHA into the
target. Missing origins, failed fetches, wrong objects and wrong hashes refuse;
neither checkout changes, generic history is not deepened, and no support ref is
published.

Focused timing does not replace the unchanged 1800-second serial gate; hosted,
merge-group and landed checks are Operator work.
