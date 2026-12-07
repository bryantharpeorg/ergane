"""A red CI worker names its failing tests in the job log (specs 025/071, 2026-12-07).

The factory quotes the last 4096 bytes of `gh run view --log-failed` to a recovery
agent. Since spec 221 the worker step sent every pytest line to files, so that tail
named no test. The summary goes to stdout, compact `FAILED` lines last.
"""
import subprocess
from pathlib import Path
from types import SimpleNamespace

from scripts.ci_evidence import parallel_gate, prepare_activation

NODE = 'tests/test_x.py::test_x[busy]'
CLASS_NODE = 'tests/sub/test_y.py::TestY::test_method'
SETUP_NODE = 'tests/test_x.py::test_setup'


def _case(nodeid, classname, name, *children):
    prop = (f'<properties><property name="test_lanes_nodeid" value="{nodeid}"/></properties>'
            if nodeid else '')
    return f'<testcase classname="{classname}" name="{name}" time="0.1">{prop}{"".join(children)}</testcase>'


def _junit(path: Path, *cases: str) -> Path:
    path.write_text('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
                    + ''.join(cases) + '</testsuite></testsuites>', encoding='utf-8')
    return path


def _red_lane(output: Path) -> Path:
    """Shapes pytest's xunit2 writer really emits, with the lanes plugin's node-id property."""
    output.mkdir(parents=True, exist_ok=True)
    return _junit(output / 'lane-junit.xml',
        _case('tests/test_x.py::test_passes', 'tests.test_x', 'test_passes'),
        _case(NODE, 'tests.test_x', 'test_x[busy]',
              '<failure message="AssertionError: mode was \'busy\'">mode = \'busy\'\n'
              '&gt;       assert mode == "idle"\nE       AssertionError: mode was \'busy\'\n\n'
              'tests/test_x.py:8: AssertionError</failure>'),
        _case(CLASS_NODE, 'tests.sub.test_y.TestY', 'test_method',
              '<failure message="RuntimeError: boom">E   RuntimeError: boom\n'
              'tests/sub/test_y.py:12: RuntimeError</failure>'),
        _case(SETUP_NODE, 'tests.test_x', 'test_setup',
              '<error message="failed on setup with &quot;OSError: setup broke&quot;">'
              'E       OSError: setup broke</error>'),
        # pytest writes a second testcase for a teardown error after a failure.
        _case(NODE, 'tests.test_x', 'test_x[busy]',
              '<error message="failed on teardown with &quot;ValueError: late&quot;">E  ValueError: late</error>'),
        _case('tests/test_x.py::test_skip', 'tests.test_x', 'test_skip',
              '<skipped type="pytest.skip" message="nope">nope</skipped>'))


def test_failing_names_are_printed_and_compact_failed_lines_come_last(tmp_path):
    output = tmp_path / 'worker-3'
    _red_lane(output)
    text = prepare_activation.failure_summary(output)
    lines = text.splitlines()
    assert lines[-3:] == [f'FAILED {NODE}', f'FAILED {CLASS_NODE}', f'FAILED {SETUP_NODE}']
    assert not any('test_passes' in line or 'test_skip' in line for line in lines)
    assert f'::group::FAILED {NODE}' in lines and '::endgroup::' in lines
    assert "AssertionError: mode was 'busy'" in text and 'ValueError: late' in text
    assert 'tests/sub/test_y.py:12: RuntimeError' in text
    errors = [line for line in lines if line.startswith('::error ')]
    assert len(errors) == 3
    assert lines.index(errors[-1]) < lines.index(f'FAILED {NODE}')
    assert max(i for i, line in enumerate(lines) if line == '::endgroup::') < lines.index(errors[0])


def test_raw_failure_text_cannot_issue_workflow_commands(tmp_path):
    output = tmp_path / 'worker-0'
    output.mkdir()
    _junit(output / 'lane-junit.xml', _case(NODE, 'tests.test_x', 'test_x[busy]',
        '<failure message="x">::endgroup::\n::stop-commands::guess\n::error::forged</failure>'))
    lines = prepare_activation.failure_summary(output).splitlines()
    start = lines.index('::endgroup::')  # the forged one, inside a stop-commands block
    stop = next(line for line in lines[:start] if line.startswith('::stop-commands::'))
    token = stop.removeprefix('::stop-commands::')
    assert len(token) >= 32 and lines.index(f'::{token}::') > lines.index('::error::forged')
    assert lines[-1] == f'FAILED {NODE}'


def test_annotations_escape_per_workflow_command_rules(tmp_path):
    output = tmp_path / 'worker-1'
    output.mkdir()
    nodeid = 'tests/t.py::test_p[a:b,c%d]'
    _junit(output / 'lane-junit.xml', _case(nodeid, 'tests.t', 'test_p[a:b,c%d]',
        '<failure message="first&#10;sec&#13;ond 100%">text</failure>'))
    text = prepare_activation.failure_summary(output)
    [annotation] = [line for line in text.splitlines() if line.startswith('::error ')]
    title, message = annotation.removeprefix('::error title=').split('::', 1)
    assert title == 'tests/t.py%3A%3Atest_p[a%3Ab%2Cc%25d]'
    assert message == 'tests/t.py::test_p[a:b,c%25d]: first%0Asec%0Dond 100%25'
    assert prepare_activation._escape_property('a:b,c%\r\n') == 'a%3Ab%2Cc%25%0D%0A'
    assert prepare_activation._escape_data('a:b,c%\r\n') == 'a:b,c%25%0D%0A'


def test_many_failures_are_bounded_and_the_first_few_end_the_log(tmp_path):
    output = tmp_path / 'worker-2'
    output.mkdir()
    ids = [f'tests/test_many.py::test_{index:02d}' for index in range(30)]
    _junit(output / 'lane-junit.xml', *(
        _case(nodeid, 'tests.test_many', nodeid.split('::')[1],
              f'<failure message="m{index}">{"x" * 50_000}\nE   tail-of-{index}</failure>')
        for index, nodeid in enumerate(ids)))
    text = prepare_activation.failure_summary(output)
    lines = text.splitlines()
    shown = prepare_activation._SUMMARY_FAILED_LINES
    assert lines[-shown:] == [f'FAILED {nodeid}' for nodeid in ids[:shown]]
    assert sum(line.startswith('FAILED ') for line in lines) == shown
    assert sum(line.startswith('::group::') for line in lines) == prepare_activation._SUMMARY_TESTS
    assert sum(line.startswith('::error ') for line in lines) == prepare_activation._SUMMARY_ANNOTATIONS
    assert 'E   tail-of-0' in text and 'tail-of-29' not in text and '30 failing' in text
    assert len(text.encode()) < prepare_activation._SUMMARY_TESTS * (prepare_activation._SUMMARY_TEXT_BYTES + 1024)


def test_compact_lines_fit_the_measured_log_failed_tail():
    # Run 47841688658: every worker line carries a 480-byte `job<TAB>step<TAB>time `
    # prefix, and the step's own `##[error]Process completed...` line follows ours.
    prefix, closing = 480, 480 + len('##[error]Process completed with exit code 1.') + 1
    longest = prefix + len('FAILED ') + prepare_activation._SUMMARY_NODEID_CHARS + len('...') + 1
    assert prepare_activation._SUMMARY_FAILED_LINES * longest + closing <= 4096


def test_missing_or_garbled_junit_falls_back_to_raw_output_tails(tmp_path):
    for name, junit in (('missing', None), ('garbled', '<testsuites><testcase name="x"'),
                        ('empty', '')):
        output = tmp_path / name
        (output / 'record/artifacts').mkdir(parents=True)
        (output / 'supervisor-output.txt').write_text('watcher said ' + 's' * 9000 + 'END-SUPERVISOR\n')
        (output / 'record/artifacts/child-output.txt').write_text(
            'c' * 9000 + '\nFAILED tests/test_x.py::test_x - boom\n= 1 failed in 2s =\n')
        if junit is not None:
            (output / 'lane-junit.xml').write_text(junit)
        text = prepare_activation.failure_summary(output)
        assert 'lane-junit.xml' in text, name
        assert 'END-SUPERVISOR' in text and text.rstrip().splitlines()[-2:] == [
            'FAILED tests/test_x.py::test_x - boom', '= 1 failed in 2s ='], name
        assert len(text.encode()) < 2 * prepare_activation._SUMMARY_OUTPUT_BYTES + 2048, name
    bare = tmp_path / 'bare'
    bare.mkdir()
    assert 'lane-junit.xml' in prepare_activation.failure_summary(bare)


def test_junit_naming_no_failure_on_a_red_exit_still_explains(tmp_path):
    output = tmp_path / 'worker-5'
    output.mkdir()
    _junit(output / 'lane-junit.xml', _case('tests/a.py::test_a', 'tests.a', 'test_a'))
    (output / 'supervisor-output.txt').write_text('ownership refused\n')
    text = prepare_activation.failure_summary(output)
    assert 'names no failing' in text and 'ownership refused' in text
    assert not any(line.startswith('FAILED ') for line in text.splitlines())


def test_without_the_lanes_property_the_id_is_rebuilt_from_classname(tmp_path):
    output = tmp_path / 'worker-6'
    output.mkdir()
    _junit(output / 'lane-junit.xml',
           _case(None, 'tests.test_x', 'test_x[busy]', '<failure message="m">t</failure>'),
           _case(None, '', 'tests.test_broken', '<error message="collection failure">t</error>'))
    lines = prepare_activation.failure_summary(output).splitlines()
    assert lines[-2:] == ['FAILED tests.test_x::test_x[busy]', 'FAILED tests.test_broken']


# --- the wiring in `_worker` -------------------------------------------------


def _worker_args(output: Path) -> SimpleNamespace:
    return SimpleNamespace(repo=str(output.parent), plan=str(output.parent / 'plan.json'),
        partition_index=3, checkout_sha='c' * 40, source_head='h' * 40, event_sha='h' * 40,
        workflow='test', run_id='47841688658', run_attempt=1, job_id='worker-3',
        runner='fixture', timeout_seconds=30.0, output=str(output))


def _drive_worker(monkeypatch, tmp_path, code, *, summary=None):
    plan = {'workers': 4, 'inventory': {'selected': [{'nodeid': NODE}]}}
    binding = {'checkout_sha': 'c' * 40, 'source_head': 'h' * 40, 'event_sha': 'h' * 40,
               'workflow': 'test', 'run_id': '47841688658', 'run_attempt': 1}
    monkeypatch.setattr(prepare_activation, '_plan_and_assignment',
                        lambda args: (plan, binding, [NODE], 3))
    seen = {}

    def run_owned(command, repo, root, timeout, entries, *, cpus_per_vm=1):
        if code:
            _red_lane(root)
        (root / 'supervisor-output.txt').write_text('watcher\n')
        result = subprocess.CompletedProcess(command, code, 'watcher\n', '')
        result.pid = 4242
        return result
    monkeypatch.setattr(parallel_gate, 'run_owned', run_owned)
    real = getattr(prepare_activation, 'failure_summary', None)

    def spy(output):
        seen['files'] = {path: path.read_bytes() for path in output.rglob('*') if path.is_file()}
        if summary is not None:
            return summary(output)
        return real(output)
    monkeypatch.setattr(prepare_activation, 'failure_summary', spy, raising=False)
    output = tmp_path / 'worker-3'
    returned = prepare_activation._worker(_worker_args(output))
    after = {path: path.read_bytes() for path in output.rglob('*') if path.is_file()}
    return returned, seen, after, output


def test_red_worker_prints_the_summary_after_its_evidence_and_keeps_its_code(
        monkeypatch, tmp_path, capsys):
    returned, seen, after, output = _drive_worker(monkeypatch, tmp_path, 1)
    out = capsys.readouterr().out
    assert returned == 1
    assert out.rstrip('\n').splitlines()[-3:] == [f'FAILED {NODE}', f'FAILED {CLASS_NODE}',
                                                  f'FAILED {SETUP_NODE}']
    assert output / 'result.json' in seen['files']  # evidence written before the summary
    assert seen['files'] == after  # the summary wrote and changed no file
    result = prepare_activation._read_json(output / 'result.json', 'result')
    assert result['process']['observed_exit_code'] == 1 and result['trusted_job_conclusion'] == 'failure'


def test_green_worker_prints_nothing(monkeypatch, tmp_path, capsys):
    returned, seen, _, _ = _drive_worker(monkeypatch, tmp_path, 0)
    assert returned == 0 and seen == {} and capsys.readouterr().out == ''


def test_a_broken_summary_never_changes_the_exit_code(monkeypatch, tmp_path, capsys):
    def broken(output):
        raise RuntimeError('summary exploded')
    returned, _, _, output = _drive_worker(monkeypatch, tmp_path, 1, summary=broken)
    assert returned == 1 and (output / 'result.json').is_file()
    assert 'summary exploded' in capsys.readouterr().out


def test_an_outsized_node_id_is_shortened_only_on_its_compact_line(tmp_path):
    output = tmp_path / 'worker-7'
    output.mkdir()
    nodeid = 'tests/test_x.py::test_x[' + 'p' * 400 + ']'
    _junit(output / 'lane-junit.xml', _case(nodeid, 'tests.test_x', nodeid.split('::')[1],
                                            '<failure message="m">t</failure>'))
    text = prepare_activation.failure_summary(output)
    limit = prepare_activation._SUMMARY_NODEID_CHARS
    assert text.splitlines()[-1] == f'FAILED {nodeid[:limit]}...'
    assert f'::group::FAILED {nodeid}' in text
