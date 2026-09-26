# Validator qualification evidence

`scripts/ci_evidence/compare_validator.py` writes bounded evidence only in a
work directory nested beneath a disposable git target. Candidate staging applies
the target US1 implementation files (`factory/roadmap/models.py` and
`factory/spec/layers.py`) to the pinned baseline context.

- `parity` enumerates the corpus and stages both sides with separate stores;
  it compares every report channel and the CLI stdout, stderr and exit status.
- `profiles` runs matched observations and checks every retained identity field
  before supporting a reduction; the later 30 percent target is not claimed.
- `qualification` requires every packet to close and retains every failure,
  packet and child-output hash, and captured assertion text.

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
