# 237 US2 evidence

## Admission

- Sealed input revision 7, manifest SHA-256 `400b3cf3cc0dc530b0ccddb43bc05f735d8b4fee9c1d6f1128e0de7cf11daa8b`: all 33 declared files matched their declared byte counts and SHA-256 hashes before and after admission.
- Eleven destination spec directories were new; all 33 authored files remain byte-identical to the sealed inputs. No existing trio, criterion, numbered task, runtime, CI, standard, or release declaration was changed.
- The ten approved maintenance scopes have immutable `US1` identities in specs 240–249. The prospective-admission trio keeps `US1` and `US2`. The selected release remains 42/47 and broader 0.7 work stays deferred.

## Corpus and validator controls

- Before metadata reconciliation, the existing complete-corpus assertion failed at `assert 229 == 218` on the added eleven members.
- After changing only `EXPECTED_CORPUS_SIZE` from 218 to 229, all four tests in `tests/test_218_profile_validator.py` passed (4 passed, 1 warning, 33.42s). The full enumeration, execution, result, and identity assertions remain active.
- Actual `ergane spec validate` ran for all eleven admitted trios against the current worktree: ten passed; 239 truthfully refused at a stale plan line anchor, because `test_successor_template_and_live_owners` now occupies lines 227–236. The sealed bytes were not edited to manufacture a pass. Actual `ergane spec derive --json` completed for all eleven.
- Validator skips were preserved: `refinement_record` for 239, and `fixes` plus `refinement_record` for 240–249.
- Owned temporary refusal controls refused missing, equal-length changed, foreign, and undeclared inputs, with a valid baseline admitted and no owned-fixture residue.

## Final verification

- The exact ordinary output/hygiene check before the complete declared gate passed: 84,307/98,304 bytes.
- The unchanged declared gate `uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400` completed PASS in about 1,700 seconds with four workers: 8,596 IDs, 8,538 passed, 58 skipped, no errors, and all worker exits 0.
- Final exact ordinary output/hygiene: PASS within the 98,304-byte ordinary limit. No independent native, Kimi, protected-delivery, pilot, defect-implementation, worker-deployment, or broader-release outcome is claimed.
