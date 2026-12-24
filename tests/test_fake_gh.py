"""The scripted `gh` answers each expectation as often as it was scripted.

`FakeGh` promised to match "the next unconsumed expectation" and consumed none,
so the first match answered every call forever. A test that scripted one command
twice read the first answer twice, and production code that issued a command more
often than its test scripted passed silently.
"""

from __future__ import annotations

import pytest

from tests.fake_gh import FakeGh


def test_the_same_command_scripted_twice_answers_in_order() -> None:
    gh = FakeGh()
    gh.expect("pr", "view", "7", stdout="first")
    gh.expect("pr", "view", "7", stdout="second")

    assert gh(["pr", "view", "7"], cwd="/clone").stdout == "first"
    assert gh(["pr", "view", "7"], cwd="/clone").stdout == "second"


def test_a_command_issued_more_often_than_scripted_is_a_failed_test() -> None:
    gh = FakeGh()
    gh.expect("pr", "merge", "7", "--auto")
    gh(["pr", "merge", "7", "--auto"], cwd="/clone")

    with pytest.raises(AssertionError) as refused:
        gh(["pr", "merge", "7", "--auto"], cwd="/clone")

    said = str(refused.value)
    assert "('pr', 'merge', '7', '--auto')" in said
    assert "scripted 1 time(s), called 2" in said


def test_times_says_how_many_calls_one_expectation_answers() -> None:
    gh = FakeGh()
    gh.expect("repo", "view", stdout="a", times=2)
    gh.expect("repo", "view", stdout="b")

    said = [gh(["repo", "view"], cwd="/clone").stdout for _ in range(3)]

    assert said == ["a", "a", "b"]


def test_a_standing_answer_is_asked_for_by_name() -> None:
    gh = FakeGh()
    gh.expect_json("repo", "view", payload={"ok": True}, times=None)
    gh.expect_error("auth", "status", times=None)

    for _ in range(3):
        assert gh(["repo", "view"], cwd="/clone").returncode == 0
        assert gh(["auth", "status"], cwd="/clone").returncode == 1


def test_a_command_nobody_scripted_is_still_refused_as_unexpected() -> None:
    gh = FakeGh()
    gh.expect("pr", "view", "7")

    with pytest.raises(AssertionError, match="unexpected gh invocation"):
        gh(["pr", "close", "7"], cwd="/clone")


def test_every_call_is_recorded_including_the_one_refused() -> None:
    gh = FakeGh()
    gh.expect("pr", "view", "7")
    gh(["pr", "view", "7"], cwd="/clone")
    with pytest.raises(AssertionError):
        gh(["pr", "view", "7"], cwd="/clone")

    assert [call.args for call in gh.calls] == [("pr", "view", "7")] * 2
    assert {call.cwd for call in gh.calls} == {"/clone"}
