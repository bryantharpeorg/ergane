# US2 evidence

Worktree `b1e633577b3773c2ae5a1452ffcbb9c3480faf2f`; source SHA-256:
`5ecba965d641424b4a1924b24ec69adf8f7a17960bac79c6687c4ec098f7f24f`,
`2914d7be5b0c5e799b7b0d3647ea51132087dcf1f006029957ab6c2a61f0a830`,
`309591db91404de3c95a3a566aff6b6f928c3c86d1ecd09b4269b185d0c9fe19`. Baseline
`787ba8503855dca30a5b67c39feca463d0663666` models:
`1f292162c04b200420dd0ff2ce0524d7f50f6ce9cc3b75ce3a233701e910003e`; returned
models: `711e9f463c9852afb04b2d8d9a5925cfb7ef29194969035d73546088958f537d`;
lock: `399a2e8eb8377c4da705271519157e546bf65f9416f8635682c4da437d0fec44`.

Focused controls and full profile exited 0; hashes bind
files. Focused: `6 passed in 564.01s`; preserved controls:
`31 passed, 9 warnings in 64.16s`; gate:
`7480 passed, 58 skipped, 21 warnings in 1236.12s`.

Patch: `65525` bytes (limit 65,536). Profile:
208 members, source digest
`9a60310b277a9eeb1859b7566b9807374151738c8b17b8850724a157c26a2a86`; rows
matched. Reads: 49,127; YAML parses: 44,475 reference and
1,419 candidate. Reference median/mean/variance:
`133.280448368/133.225962956/0.006939300048` seconds; candidate:
`28.971999147/28.960093155/0.002073291504`. Selected means:
109.366892827 and 5.075304757 seconds. Reductions include
`raw_file_reads: false`; later 30 percent remains unclaimed.

Parity compared 208 with separate trees/stores/process IDs;
streams/exits agreed. Repeat retained 001–003. Qualification held mixed
packets with `collection-error:test_control.py`, retained phase assertions,
and held other failures.
