# US2 evidence

Checkout `36d51ee974329bdc8d429c97d6927591868b76a8`; worktree over base `5e80014fc6f7c5ef2b8dd707e965b1807a39ce7a`.
Driver SHA-256 `411091b1d148af40342c6d4e2b94b43aac9f80365914ca75864d2dc9211f1d49`; validator sources are
`711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d` (models) and
`6aa7913ad2c71b52b44a0adda32f71e1f863e8fefb6af2a7386738e5c21e2e60` (layers). Target clone has same checkout; candidate is
that context plus two validator files.

`P=tests/test_219_validator_parity.py`; `uv run pytest -q $P` exit 0, 6 passed in 73.78s, with two-hop and
qualification controls. Full `uv run pytest -q` exit 0, 7480 passed, 58 skipped, 21 warnings in 748.02s. Parity enumerated
209 members (`001-usage-tracking` … `225-independent-diff-and-judge-budgets`), digest
`61b4d29f1ad27e2c5999751c2e5944a874a0f15d6febe8fa5e72d6d76fe60f3c`; manifest SHA-256
`c6d2ec77ec21baa13d3b12374c848e53e09945e547001db19fc05187f61f8994`; all executions agreed; parity SHA-256
`26f40f2afd5bd707c46f19c881dc0ecf95fdb793c5a49f75d6519fcd0d009236`.

Profiles used the full corpus, `uv.lock`
`399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44`, and three observations each. Reference had
49,560 reads / 44,897 parses in every row; candidate had 49,560 / 1,425. Selected means 109.768674096s / 4.892047018s; variances
1.2988898666474087 / 0.00013986732873169774. Elapsed means 133.756430248s / 28.840765666s; variances
1.379032814796046 / 0.00040971278067231706. All rows retained; parse count/seconds reduced and reads unchanged; no 30
percent target is claimed. Profile SHA-256
`f6bcf321ace2da53abd5ac680c5f3cbe790877a6aa4132e78b5831c046122218`.

Severity/layer/invention/removal/corpus/environment controls fail. Passing-only releases; mixed packets hold and retain
call/setup/teardown messages in raw/summary before timeout.

Canonical `judge_input`+`assembled` is 65362 bytes; unchanged phantom `.cache/us1_evidence.py` is untouched. No hosted,
merge-group or landed claim.
