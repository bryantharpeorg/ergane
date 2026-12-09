# US1 development evidence

Base: `52ba2a26904c440afd93f5d815e89ee73b23e195`. Only the four test files
were edited before this first run; the implementation was still 0.8.0.

## Test-first run

```text
$ uv run pytest -q tests/test_release_identity.py tests/test_release_notes.py tests/test_release_path.py tests/test_087_us3_skills_status.py tests/test_219_test_lanes.py
=========================== short test summary info ============================
FAILED tests/test_release_identity.py::test_portable_artifacts_carry_one_release_identity_and_skills
FAILED tests/test_release_identity.py::test_project_declares_the_release_exactly
FAILED tests/test_release_identity.py::test_current_version_surfaces_read_installed_metadata
FAILED tests/test_release_notes.py::test_release_note_index_lists_the_070_notes_before_060_history
FAILED tests/test_release_notes.py::test_release_notes_are_byte_identical_to_the_approved_artifact
FAILED tests/test_release_notes.py::test_notes_summarize_the_verified_delta_and_upgrade_path
FAILED tests/test_release_notes.py::test_release_metadata_points_at_the_note_index
FAILED tests/test_release_notes.py::test_changed_links_and_documented_commands_resolve
FAILED tests/test_release_notes.py::test_support_boundary_is_explicit_and_deferral_is_named
FAILED tests/test_release_notes.py::test_public_bytes_have_no_private_or_unsupported_release_claims
FAILED tests/test_release_notes.py::test_current_onboarding_examples_and_commands_are_reconciled
FAILED tests/test_release_path.py::test_github_release_job_is_post_package_and_uses_canonical_notes
FAILED tests/test_release_path.py::test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on
FAILED tests/test_release_path.py::test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off
=================== 14 failed, 90 passed in 75.20s (0:01:15) ===================
```

Assertion excerpts copied from that run (repeated traceback frames and long
rendered file contents omitted; the full log stays in ignored `.cache/us1-red.log`):

```text
________ test_portable_artifacts_carry_one_release_identity_and_skills _________
>       assert wheel.name == f"ergane_cli-{RELEASE_VERSION}-py3-none-any.whl"
E       AssertionError: assert 'ergane_cli-0...-none-any.whl' == 'ergane_cli-0...-none-any.whl'
E
E         - ergane_cli-0.9.0-py3-none-any.whl
E         ?              ^
E         + ergane_cli-0.8.0-py3-none-any.whl
E         ?              ^
tests/test_release_identity.py:87: AssertionError

__________________ test_project_declares_the_release_exactly ___________________
>       assert _declared_version() == RELEASE_VERSION
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_identity.py:170: AssertionError

____________ test_current_version_surfaces_read_installed_metadata _____________
>       assert installed == RELEASE_VERSION
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_identity.py:187: AssertionError

________ test_release_note_index_lists_the_070_notes_before_060_history ________
>       assert "## v0.9.0" in index
E       AssertionError: assert '## v0.9.0' in '# Release notes\n\nCanonical release notes for tagged `ergane-cli` releases are indexed here.\n\n## v0.8.0\n\n- [0.8.0](0.8.0.md)\n\n## v0.7.0\n\n- [0.7.0](0.7.0.md)\n\n## v0.6.0\n\n- [0.6.0](0.6.0.md)\n'
tests/test_release_notes.py:24: AssertionError

________ test_release_notes_are_byte_identical_to_the_approved_artifact ________
>       assert RELEASE_NOTES.read_bytes() == APPROVED_NOTES.read_bytes()
tests/test_release_notes.py:39:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

___________ test_notes_summarize_the_verified_delta_and_upgrade_path ___________
>       notes = RELEASE_NOTES.read_text(encoding="utf-8")
tests/test_release_notes.py:43:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

________________ test_release_metadata_points_at_the_note_index ________________
>       assert metadata["project"]["version"] == "0.9.0"
E       AssertionError: assert '0.8.0' == '0.9.0'
E
E         - 0.9.0
E         ?   ^
E         + 0.8.0
E         ?   ^
tests/test_release_notes.py:73: AssertionError

______________ test_changed_links_and_documented_commands_resolve ______________
>           source = source_path.read_text(encoding="utf-8")
tests/test_release_notes.py:82:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

___________ test_support_boundary_is_explicit_and_deferral_is_named ____________
>       notes = RELEASE_NOTES.read_text(encoding="utf-8")
tests/test_release_notes.py:103:
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

_______ test_public_bytes_have_no_private_or_unsupported_release_claims ________
>       public_bytes = "\n".join(
tests/test_release_notes.py:122:
tests/test_release_notes.py:123: in <genexpr>
>       return io.open(self, mode, buffering, encoding, errors, newline)
E       FileNotFoundError: [Errno 2] No such file or directory: '/home/tharpeboxadmin/code/ergane/.factory/worktrees/283-the-0-9-0-release-reaches-pypi-only-when-asked/us1/docs/releases/0.9.0.md'

_________ test_current_onboarding_examples_and_commands_are_reconciled _________
>       assert "[docs/releases/0.9.0.md](docs/releases/0.9.0.md)" in readme
tests/test_release_notes.py:151: AssertionError

_______ test_github_release_job_is_post_package_and_uses_canonical_notes _______
>       assert "--notes-file docs/releases/0.9.0.md" in _job_text("publish-github-release")
tests/test_release_path.py:729: AssertionError

_____ test_publish_to_pypi_step_runs_only_when_the_repository_switch_is_on _____
>       assert publish_step["if"] == (
E       assert "github.event...refs/tags/v')" == "github.event...YPI == 'true'"
E
E         - github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v') && vars.PUBLISH_TO_PYPI == 'true'
E         ?                                                                     ----------------------------------
E         + github.event_name == 'push' && startsWith(github.ref, 'refs/tags/v')
tests/test_release_path.py:767: AssertionError

____ test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off ____
>       assert any(
E       assert False
E        +  where False = any(<generator object test_a_matching_tag_with_a_credential_stops_while_pypi_is_switched_off.<locals>.<genexpr> at 0x7d29110b1700>)
tests/test_release_path.py:788: AssertionError
```
