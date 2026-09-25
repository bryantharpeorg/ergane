# Validator qualification

`compare_validator.py` dynamically enumerates the corpus and stages separate
candidate/baseline trees, target contexts and stores. A shallow clone
probes/fetches only baseline `787ba8503855dca30a5b67c39feca463d0663666` and
requires `factory/roadmap/models.py` SHA-256
`1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`.

```bash
uv run python scripts/ci_evidence/compare_validator.py parity --target "$TARGET" --baseline-revision 787ba8503855dca30a5b67c39feca463d0663666 --baseline-repository "$ORIGIN" --work-dir "$TARGET/.us2-work" --output "$TARGET/.us2-work/parity.json"
uv run python scripts/ci_evidence/compare_validator.py profiles --target "$TARGET" --baseline-revision 787ba8503855dca30a5b67c39feca463d0663666 --baseline-repository "$ORIGIN" --work-dir "$TARGET/.us2-work" --output "$TARGET/.us2-work/profiles.json" --observations 3
```

Parity compares all library channels and CLI streams/exits, normalizing only
tree prefixes. Repeats use new output; nested staging excludes work and
preserves unrelated paths; audits fail. Each profile row retains environment,
schema, corpus, lock, side, revision, source and completion; later-row changes
fail without reduction. The later 30 percent target is unclaimed.

`serial` delegates to the 218 recorder. `qualification` holds every
failed/incomplete/timed-out packet, requires a valid complete seal, and keeps
earlier assertions and raw-output hashes visible. The full gate remains
`uv run pytest -q` at 1800 seconds; timing never substitutes and legacy
tests/runtime settings are unchanged.
