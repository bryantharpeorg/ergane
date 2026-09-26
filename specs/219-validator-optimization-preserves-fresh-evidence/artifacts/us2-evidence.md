# US2 evidence

Local uncommitted revision `5e80014fc6f7c5ef2b8dd707e965b1807a39ce7a`; target clone shares it. Reference/candidate models are
`1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e` / `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d`.

`P=tests/test_219_validator_parity.py`; `uv run pytest -q $P` exit 0, 6 passed in 582.55s. Full `uv run pytest -q` exit 0,
7480 passed, 58 skipped, 22 warnings in 1265.77s. Parity freshly enumerated 209 members (`001-usage-tracking` … `225-independent-diff-and-judge-budgets`),
input manifest SHA-256 `8a42d3982da8bd8b301b789516fcc7c81192b054cf7c50e939c79b9fe307a18f`; every channel agreed. Parity SHA-256
`9b2f95fb49cb69a5a582f8069d01f27fb9f870af3326bf3ad88c6146a44a0036`.

Profiles 2×3 matched, corpus digest `2ba113ce3fe4640b3211627ac3513acab5747e364c90ab8d0795cf26ad817b22`; selected times ref/cand
mean `0.000998998s` / `0.000845399s`, variance `5.028e-10` / `7.536e-10`, max `0.001035204s` / `0.000886067s`; reductions true,
raw reads false. Profiles SHA-256 `04f21f678ed989debe756040f073800efd034244a07f115eb30581412544df38`.

Preserved 089/102/133 controls passed in the full gate. Controls individually fail severity/layer/invention/removal/corpus/environment;
passing releases; call/setup/teardown, timeout, collection and opaque packets hold with exact retained messages.

Canonical `judge_input` + `assembled` measured the final tree at `65356` bytes; the unchanged base-tracked ignored phantom
`.cache/us1_evidence.py` remains untouched. No hosted, merge-group or landing claim is made.
