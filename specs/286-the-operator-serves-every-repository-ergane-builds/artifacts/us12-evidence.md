# US12 evidence — a worker deploy keeps a stable link to the build it deployed

Base: `bd774bc40e114a976856beab70e7c99fddd6936e`. All tests use
`tests/test_worker_deploy.py`'s `FakeHost`, `FakeDeployments`, `run_deploy`
and `layout`, imported unedited; every path is under `tmp_path`.

## Failing control on the unchanged base (T068)

`tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_deploy_leaves_the_current_link_naming_its_build`
run before any implementation, on the unchanged base:

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us12_a_deploy_keeps_a_current_link.py

    def test_a_deploy_leaves_the_current_link_naming_its_build(
        layout: InstallLayout,
    ) -> None:
        """US12-S1: the first half of the control."""
        host = FakeHost()
        directory = FakeDeployments(host)

        run_deploy(layout, host, directory)

        link = layout.deployments_dir / "current"
>       assert link.is_symlink()
E       AssertionError: assert False
E        +  where False = is_symlink()
E        +    where is_symlink = PosixPath('.../.local/state/ergane/supervision/deployments/current').is_symlink

tests/test_286_us12_a_deploy_keeps_a_current_link.py:35: AssertionError
=========================== short test summary info ============================
FAILED tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_deploy_leaves_the_current_link_naming_its_build
============================== 1 failed in 0.20s ==============================
```

## Passing run (T074)

Development command, from the plan:

```
$ mkdir -p .factory-tmp/pytest && TMPDIR="$PWD/.factory-tmp/pytest" uv run pytest -q -p no:cacheprovider --basetemp="$PWD/.factory-tmp/pytest/base" tests/test_286_us12_a_deploy_keeps_a_current_link.py tests/test_worker_deploy.py tests/test_worker_reap.py tests/test_the_unversioned_unit_retires.py tests/test_supervision_units.py tests/test_codex_gateway_setup_docs.py
...
============================== 100 passed in 0.40s ==============================
```

The new module's cases, each by name:

```
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_deploy_leaves_the_current_link_naming_its_build PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_the_link_is_pointed_after_set_current_and_before_the_sweep PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_an_already_current_deploy_keeps_the_link_and_makes_one_where_none_was PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_version_that_never_registers_leaves_the_link_absent PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_refused_set_current_leaves_the_link_absent PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_refused_set_current_leaves_the_previous_build_linked PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_a_real_folder_at_the_link_refuses_and_leaves_the_version_current PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_reapable_spares_the_linked_build_beside_temporals_current PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_the_probe_sweep_reaps_neither_the_linked_nor_temporals_current PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_deployed_instances_skips_the_current_link PASSED
tests/test_286_us12_a_deploy_keeps_a_current_link.py::test_the_worker_docs_carry_the_current_link_sentence PASSED
============================== 11 passed in 0.12s ==============================
```

## Diff

```
$ git diff --stat
 docs/cli/worker.md                                 |   2 +
 factory/supervision/deploy.py                      |  52 +++-
 factory/supervision/units.py                       |  26 +-
 .../test_286_us12_a_deploy_keeps_a_current_link.py | 294 ++++++++++++++++++++
 4 files changed, 372 insertions(+), 2 deletions(-)
```

Size estimate (the factory's own output check is the measurement, D-081):

```
$ git diff bd774bc40e114a976856beab70e7c99fddd6936e | wc -c
18507
```

No assertion reads a mode; the link's target is asserted, never its mode
(plan trap 32). `tests/test_worker_deploy.py`, `tests/test_worker_reap.py`,
`tests/test_the_unversioned_unit_retires.py`, `tests/test_supervision_units.py`
and `tests/test_codex_gateway_setup_docs.py` are unedited and pass.