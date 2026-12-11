# US5 evidence

## Failing control on unchanged implementation

Command:

```sh
mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_285_us5_stale_and_done_items_come_first.py
```

Output excerpt:

```text
tests/test_285_us5_stale_and_done_items_come_first.py::test_an_eight_day_ask_is_stale FAILED [100%]
>       assert body.items[0].full.startswith("- old-ask STALE — close or keep (")
E       AssertionError: assert False
E        +      where '- old-ask (8 d old): Question?' = Item(id='old-ask', full='- old-ask (8 d old): Question?', short='- old-ask (8 d old): Question?', tiny='- old-ask', flag='').full
FAILED tests/test_285_us5_stale_and_done_items_come_first.py::test_an_eight_day_ask_is_stale
============================== 1 failed in 0.24s ===============================
```

All sources were stubbed; the clock, database, checkout and both temporary brief
folders were test-owned. No live operator state or factory CLI was used.
