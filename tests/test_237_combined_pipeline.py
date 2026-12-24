"""FR-003 successor policy controls, separate from the literal serial fixtures."""
from pathlib import Path
import copy
import json
import os
import subprocess
import sys

import pytest
import yaml

from scripts.ci_evidence import prepare_activation as activation

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / 'docs/ci/activation-template.yml'


def step(job, name):
    return next(s for s in job['steps'] if s.get('id') == name)


_APPROVED_DEMO_SKIP_LINE = (
    b'    "tests/test_109_us2_demo_compose.py::'
    b'test_demo_project_comes_up_and_install_verify_passes_inside_it": '
    b'{"reasons": ["UPSTREAM_MODEL_API_KEY is not set; cannot run live integration", '
    b'"GH_TOKEN is not set; cannot run live integration"], "environment": '
    b'"The live demo requires provider and GitHub credentials that this environment does not supply."},'
)

HISTORICAL_BASE = '0662a44e82760b81196c4e90d4cd3514a4dd7964'
HISTORICAL_END = 'b2d5368624ed8cd782a2c34bff564e34f760f4de'
HISTORICAL_PLAN = 'specs/237-combined-pipeline-verification/plan.md'


def _selector_policy_has_only_approved_demo_exception(policy, original):
    anchor = b'  "expected_live_skips": {\n'
    expected = original.replace(anchor, anchor + _APPROVED_DEMO_SKIP_LINE + b'\n', 1)
    return policy == expected


def _complete_candidate_paths_are_owned(paths, owners, required):
    paths = set(paths)
    return bool(paths) and paths <= set(owners) and set(required) <= paths


def _historical_git_process(root: Path, *arguments: str):
    return subprocess.run(
        ['git', '-C', str(root), *arguments],
        capture_output=True,
        text=True,
        check=False,
    )


def _historical_git(root: Path, *arguments: str):
    process = _historical_git_process(root, *arguments)
    assert process.returncode == 0, process.stdout + process.stderr
    return process


def _historical_git_bytes(root: Path, *arguments: str):
    process = subprocess.run(
        ['git', '-C', str(root), *arguments],
        capture_output=True,
        check=False,
    )
    assert process.returncode == 0, process.stdout + process.stderr
    return process.stdout


def _historical_candidate_fixture(destination: Path, source_repository: Path = ROOT):
    for revision in (HISTORICAL_BASE, HISTORICAL_END):
        process = subprocess.run(
            ['git', '-C', str(source_repository), 'cat-file', '-e', revision + '^{commit}'],
            capture_output=True,
            text=True,
            check=False,
        )
        assert process.returncode == 0, (
            f'missing pinned historical object {revision} in {source_repository}: '
            + process.stderr
        )
    for object_spec in (
        HISTORICAL_BASE + '^{tree}', HISTORICAL_END + '^{tree}',
        f'{HISTORICAL_END}:{HISTORICAL_PLAN}',
    ):
        process = subprocess.run(
            ['git', '-C', str(source_repository), 'cat-file', '-e', object_spec],
            capture_output=True,
            text=True,
            check=False,
        )
        assert process.returncode == 0, (
            f'missing pinned historical object {object_spec} in {source_repository}: '
            + process.stderr
        )
    clone = subprocess.run(
        ['git', 'clone', '--quiet', '--shared', '--no-checkout',
         str(source_repository), str(destination)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert clone.returncode == 0, clone.stdout + clone.stderr
    _historical_git(destination, 'checkout', '--detach', HISTORICAL_END)
    _historical_git(destination, 'add', '.')
    assert _historical_git(destination, 'write-tree').stdout == _historical_git(
        destination, 'rev-parse', HISTORICAL_END + '^{tree}'
    ).stdout

    plan = _historical_git(
        destination, 'show', f'{HISTORICAL_END}:{HISTORICAL_PLAN}'
    ).stdout
    record = yaml.safe_load(plan.split('```yaml\n', 1)[1].split('```', 1)[0])
    owners = set(record['stories']['US1']['writes'])
    # Separate explicit operator approval: omitted 184 live-command owner.
    owners.add('tests/test_184_declared_release_headroom.py')
    # Operator reconciled the omitted parser owner with the existing FR-003 scope.
    owners.add('tests/test_factory_yaml.py')
    owners.add('tests/test_121_manifest_is_not_a_fixture.py')
    owners.update({
        'scripts/ci_evidence/test-lanes.json',
        'docs/237-us2-live-demo-skip-contract-evidence.md',
        'docs/operator-specs/237-delivery-skip-contract/spec.md',
        'docs/operator-specs/237-delivery-skip-contract/plan.md',
        'docs/operator-specs/237-delivery-skip-contract/tasks.md',
        'factory/roadmap/workflow.py',
        'tests/test_ergane_roadmap.py',
        'tests/test_roadmap_operator_surface.py',
        'tests/fixtures/roadmap_signal_init/legacy_resume_before_first_task.json',
        'tests/fixtures/roadmap_signal_init/legacy_resume_after_first_task.json',
        'docs/237-us3-roadmap-signal-initialization-evidence.md',
        'docs/operator-specs/237-roadmap-signal-initialization/spec.md',
        'docs/operator-specs/237-roadmap-signal-initialization/plan.md',
        'docs/operator-specs/237-roadmap-signal-initialization/tasks.md',
        'tests/fixtures/roadmap_signal_init/legacy_pause_before_first_task_no_carry.json',
        'docs/237-us4-roadmap-signal-replay-evidence.md',
        'docs/operator-specs/237-roadmap-signal-replay/spec.md',
        'docs/operator-specs/237-roadmap-signal-replay/plan.md',
        'docs/operator-specs/237-roadmap-signal-replay/tasks.md',
        'docs/237-us5-roadmap-promotion-polling-evidence.md',
        'docs/operator-specs/237-roadmap-promotion-polling/spec.md',
        'docs/operator-specs/237-roadmap-promotion-polling/plan.md',
        'docs/operator-specs/237-roadmap-promotion-polling/tasks.md',
    })
    paths = set(_historical_git(
        destination, 'diff', '--cached', '--name-only', HISTORICAL_BASE
    ).stdout.splitlines())
    required = ('ergane.yaml', '.github/workflows/test.yml', 'scripts/ci_evidence/parallel_gate.py',
                'docs/decisions.md', '.specify/memory/constitution.md',
                'scripts/ci_evidence/test-lanes.json', 'tests/test_219_test_lanes.py',
                'docs/237-us2-live-demo-skip-contract-evidence.md',
                'tests/test_237_combined_pipeline.py',
                'docs/operator-specs/237-delivery-skip-contract/spec.md',
                'docs/operator-specs/237-delivery-skip-contract/plan.md',
                'docs/operator-specs/237-delivery-skip-contract/tasks.md')
    required += ('factory/roadmap/workflow.py', 'tests/test_ergane_roadmap.py',
                 'tests/test_roadmap_operator_surface.py',
                 'tests/fixtures/roadmap_signal_init/legacy_resume_before_first_task.json',
                 'tests/fixtures/roadmap_signal_init/legacy_resume_after_first_task.json',
                 'docs/237-us3-roadmap-signal-initialization-evidence.md',
                 'docs/operator-specs/237-roadmap-signal-initialization/spec.md',
                 'docs/operator-specs/237-roadmap-signal-initialization/plan.md',
                 'docs/operator-specs/237-roadmap-signal-initialization/tasks.md')
    required += ('tests/fixtures/roadmap_signal_init/legacy_pause_before_first_task_no_carry.json',
                 'docs/237-us4-roadmap-signal-replay-evidence.md',
                 'docs/operator-specs/237-roadmap-signal-replay/spec.md',
                 'docs/operator-specs/237-roadmap-signal-replay/plan.md',
                 'docs/operator-specs/237-roadmap-signal-replay/tasks.md')
    required += ('docs/237-us5-roadmap-promotion-polling-evidence.md',
                 'docs/operator-specs/237-roadmap-promotion-polling/spec.md',
                 'docs/operator-specs/237-roadmap-promotion-polling/plan.md',
                 'docs/operator-specs/237-roadmap-promotion-polling/tasks.md')
    patch = _historical_git_bytes(
        destination, 'diff', '--cached', '--binary', HISTORICAL_BASE
    )
    return destination, owners, required, paths, patch


def parallel_policy(workflow):
    assert set(workflow) == {'name', 'on', 'permissions', 'jobs'}
    assert workflow['name'] == 'test'
    jobs = workflow['jobs']
    assert list(jobs) == ['route', 'test', 'collect', 'worker', 'full', 'boundary']
    assert workflow.get('on', workflow.get(True)) == {
        'pull_request': None, 'merge_group': None,
        'push': {'branches': ['ergane-buildout', 'main']}}
    assert 'concurrency' not in workflow
    required = jobs['test']
    assert required['if'] == 'always()'
    assert required['needs'] == ['route', 'collect', 'worker', 'full', 'boundary']
    assert all(not j.get('continue-on-error', False) for j in jobs.values())
    assert all(not s.get('continue-on-error', False) for j in jobs.values() for s in j['steps'])
    assert all(j['timeout-minutes'] <= 60 for j in jobs.values())
    assert jobs['worker']['strategy'] == {
        'fail-fast': False, 'max-parallel': 8,
        'matrix': {'partition': '${{ fromJSON(needs.collect.outputs.matrix) }}'}}
    assert jobs['full']['if'] == "always() && needs.route.result == 'success' && needs.collect.result == 'success' && (github.event_name == 'push' || needs.route.outputs.route == 'full_pytest')"
    assert '--timeout-seconds 2400' in step(jobs['worker'], 'test')['run']
    full = step(jobs['full'], 'test')['run']
    assert full == step(jobs['worker'], 'test')['run']
    assert 'prepare_activation worker' in full and '--profile hosted-8' in full
    assert '--checkout-sha "${{ steps.checkout.outputs.commit }}"' in full
    assert '--timeout-seconds 2400' in full
    assert 'parallel_gate --repo' not in full
    assert jobs['full']['strategy'] == jobs['worker']['strategy']
    assert jobs['full']['needs'] == ['route', 'collect']
    assert 'prepare_activation full-plan' in step(jobs['collect'], 'full-plan')['run']
    assert '--profile hosted-8' in step(jobs['collect'], 'plan')['run']
    assert jobs['collect']['outputs']['matrix'] == '${{ steps.matrix.outputs.matrix }}'
    assert 'pytest -q' not in full
    assert step(jobs['full'], 'upload')['if'] == 'always()'
    assert step(jobs['full'], 'upload')['with']['if-no-files-found'] == 'error'
    check = step(required, 'preflight')['run']
    for name in ('route', 'collect', 'worker', 'full', 'boundary'):
        assert '${{ needs.' + name + '.result }}' in check
    assert 'prepare_activation dependencies' in check
    assert '--workers 8 --profile hosted-8' in step(required, 'aggregate')['run']
    assert 'full-receipt' not in [s.get('id') for s in required['steps']]
    assert 'serial' not in [s.get('id') for s in required['steps']]
    assert 'fallback' not in [s.get('id') for s in required['steps']]
    assert '--checked-out' in step(jobs['route'], 'route')['run']
    for name in ('collect', 'worker', 'full', 'boundary', 'test'):
        checkout = step(jobs[name], 'checkout')
        assert checkout['with']['ref'] == '${{ github.sha }}'
        assert checkout['with']['fetch-depth'] == 0


def test_successor_template_and_live_owners():
    expected = yaml.safe_load(TEMPLATE.read_text())
    parallel_policy(expected)
    assert yaml.safe_load((ROOT / '.github/workflows/test.yml').read_text()) == expected
    manifest = yaml.safe_load((ROOT / 'ergane.yaml').read_text())
    assert manifest['runtime'] == 'bwrap'
    assert manifest['gates'] == {'test': 'uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600'}
    assert manifest['diff_refusal_bytes'] == 98304
    assert manifest['timeouts']['test'] == 3900
    assert manifest['verify'] == ['diff_check', 'gates', 'judge']


def test_comparison_profiles_preserve_parallel_owner_and_add_serial_owner():
    profiles = activation.validate_comparison_templates(ROOT)
    assert profiles['serial']['max_parallel'] == 1
    assert profiles['parallel']['max_parallel'] == 8
    parallel = yaml.safe_load(TEMPLATE.read_text())
    serial = yaml.safe_load(activation.render_comparison_profile(
        'serial', TEMPLATE.read_bytes(),
        (ROOT / 'docs/ci/pilot-serial-template.yml').read_bytes(),
    ))
    parallel_policy(parallel)
    serial_with_parallel_scheduling = copy.deepcopy(serial)
    for name in ('worker', 'full'):
        serial_with_parallel_scheduling['jobs'][name]['strategy']['max-parallel'] = 8
    assert serial_with_parallel_scheduling == parallel
    assert yaml.safe_load((ROOT / '.github/workflows/test.yml').read_text()) == parallel


@pytest.mark.parametrize('event,route,required', [
    ('push', 'planning_checks', ['route', 'collect', 'full', 'boundary']),
    ('push', 'active', ['route', 'collect', 'full', 'boundary']),
    ('push', 'full_pytest', ['route', 'collect', 'full', 'boundary']),
    ('pull_request', 'active', ['route', 'collect', 'worker', 'boundary']),
    ('merge_group', 'active', ['route', 'collect', 'worker', 'boundary']),
    ('merge_group', 'full_pytest', ['route', 'collect', 'full', 'boundary']),
    ('pull_request', 'planning_checks', ['route']),
])
def test_rendered_required_context_refuses_dependency_failure(tmp_path, event, route, required):
    document = yaml.safe_load(TEMPLATE.read_text())
    command = step(document['jobs']['test'], 'preflight')['run']
    states = dict.fromkeys(('route', 'collect', 'worker', 'full', 'boundary'), 'skipped')
    states.update(dict.fromkeys(required, 'success'))
    def invoke(values):
        rendered = command.replace('${{ github.event_name }}', event).replace('${{ needs.route.outputs.route }}', route)
        for name, value in values.items():
            rendered = rendered.replace('${{ needs.' + name + '.result }}', value)
        # This suite itself runs on hosted re-runs, whose attempt number is not under test here.
        return subprocess.run(['bash', '-c', rendered], cwd=ROOT, capture_output=True, text=True,
                              env=os.environ | {'GITHUB_RUN_ATTEMPT': '1'})
    assert invoke(states).returncode == 0
    for name in required:
        for failure in ('skipped', 'cancelled', 'missing', 'failure'):
            process = invoke(states | {name: failure})
            assert process.returncode != 0, process.stdout + process.stderr
            assert name in process.stderr


@pytest.mark.parametrize('attempt,route_report,partial', [
    ('2', False, True),
    ('2', True, False),
    ('1', False, False),
])
def test_a_failed_only_re_run_names_the_button_that_works(tmp_path, attempt, route_report, partial):
    """`Re-run failed jobs` keeps route and collect, whose artifacts carry the earlier attempt."""
    report = tmp_path / '.cache/activation/route/planning-only-route.json'
    report.parent.mkdir(parents=True)
    if route_report:
        report.write_text('{}')
    process = subprocess.run(
        [sys.executable, '-m', 'scripts.ci_evidence.prepare_activation', 'dependencies',
         '--event-name', 'pull_request', '--route', 'active', '--route-conclusion', 'success',
         '--collect-conclusion', 'success', '--worker-conclusion', 'failure', '--full-conclusion', 'skipped',
         '--boundary-conclusion', 'success'],
        cwd=tmp_path, capture_output=True, text=True,
        env=os.environ | {'GITHUB_RUN_ATTEMPT': attempt, 'PYTHONPATH': str(ROOT)})
    assert process.returncode != 0
    if partial:
        assert process.stdout.startswith('::error title=')
        assert 'Re-run all jobs' in process.stdout and 'Re-run all jobs' in process.stderr
        assert f'attempt {attempt}' in process.stderr
    else:
        assert 'Re-run all jobs' not in process.stdout + process.stderr
        assert 'worker was failure' in process.stderr


def test_combined_generation_owns_exact_inverse_and_rejects_real_drift(tmp_path):
    import hashlib
    from tests.test_221_activation_patch import _activation_baseline, _packet
    root = _activation_baseline(tmp_path / 'source', template_text=TEMPLATE.read_text())
    proposal = tmp_path / 'proposal.json'
    proposal.write_text(json.dumps(_packet()))
    review = activation.prepare(root, proposal, tmp_path / 'review')
    manifest = json.loads((review / 'review-packet.json').read_text())
    assert manifest['candidate']['verification_contract'] == 'full-parallel-237'
    owners = [activation.WORKFLOW_PATH, *activation.POLICY_OWNER_PATHS]
    original = {name: (root / name).read_bytes() for name in owners}
    selector = (root / 'scripts/ci_evidence/test-lanes.json').read_bytes()
    def apply(name):
        process = subprocess.run(['git', 'apply', '-p0', str(review / name)], cwd=root,
                                 capture_output=True, text=True)
        assert process.returncode == 0, process.stderr
    apply('forward.patch')
    for name in activation.POLICY_OWNER_PATHS:
        apply('policy-forward/' + str(name))
    parallel_policy(yaml.safe_load((root / activation.WORKFLOW_PATH).read_text()))
    active = {name: (root / name).read_bytes() for name in owners}
    assert all(active[name] != original[name] for name in owners)
    apply('rollback.patch')
    for name in activation.POLICY_OWNER_PATHS:
        apply('policy-rollback/' + str(name))
    assert {name: (root / name).read_bytes() for name in owners} == original
    assert (root / 'scripts/ci_evidence/test-lanes.json').read_bytes() == selector
    assert activation.prepare(root, proposal, review) == review
    for name in (activation.WORKFLOW_PATH, Path('scripts/ci_evidence/test-lanes.json')):
        before = (root / name).read_bytes()
        (root / name).write_bytes(before + b'\n')
        try:
            with pytest.raises(activation.ActivationError, match='drift'):
                activation.prepare(root, proposal, tmp_path / ('invalid-' + name.name))
        finally:
            (root / name).write_bytes(before)
    for name in activation.POLICY_OWNER_PATHS:
        before = (root / name).read_bytes()
        marker = activation.POLICY_OWNERS[name][0].encode()
        assert marker in before
        (root / name).write_bytes(before.replace(marker, b'def wrong_owner():', 1))
        try:
            with pytest.raises(activation.ActivationError, match='anchor'):
                activation.prepare(root, proposal, tmp_path / ('invalid-' + name.name))
        finally:
            (root / name).write_bytes(before)


def test_parallel_pilot_cannot_reuse_serial_authority(tmp_path):
    from scripts.ci_evidence import pilot_preflight as pilot
    from tests.test_221_activation_patch import _activation_baseline, _packet
    from tests.test_221_pilot_protocol import _authority, _review_document
    root = _activation_baseline(tmp_path / 'source', template_text=TEMPLATE.read_text())
    proposal = tmp_path / 'proposal.json'
    proposal.write_text(json.dumps(_packet()))
    review = activation.prepare(root, proposal, tmp_path / 'review')
    packet, raw = _review_document(review)
    authority = _authority(review)
    # The unchanged legacy authority remains valid as a shape, but cannot bind
    # this genuinely generated successor. The positive control uses schema 2.
    with pytest.raises(pilot.ReviewBindingError, match='parallel policy'):
        pilot._bind_review(authority, packet, raw)
    authority['schema'] = pilot.PARALLEL_AUTHORITY_SCHEMA
    authority['protection_snapshot'].pop('serial_push_protection')
    authority['protection_snapshot']['full_parallel_push_protection'] = True
    assert pilot._validate_authority(authority) == authority
    pilot._bind_review(authority, packet, raw)
    authority['protection_snapshot']['full_parallel_push_protection'] = False
    with pytest.raises(pilot.Refusal, match='full_parallel_push_protection'):
        pilot._validate_authority(authority)


def test_selector_and_landed_decision_bytes_stay_immutable():
    base = '0662a44e82760b81196c4e90d4cd3514a4dd7964'
    def prior(name):
        return subprocess.check_output(['git', 'show', f'{base}:{name}'], cwd=ROOT)
    assert _selector_policy_has_only_approved_demo_exception(
        (ROOT / 'scripts/ci_evidence/test-lanes.json').read_bytes(),
        prior('scripts/ci_evidence/test-lanes.json'),
    )
    decisions = prior('docs/decisions.md')
    assert b'## D-066 ' in decisions and b'## D-067 ' not in decisions
    assert (ROOT / 'docs/decisions.md').read_bytes().startswith(decisions)
    assert (ROOT / 'docs/decisions.md').read_text().count('## D-067 ') == 1


def test_selector_guard_refuses_unrelated_wrong_reason_and_routing_policy_changes():
    original = subprocess.check_output(
        ['git', 'show', '0662a44e82760b81196c4e90d4cd3514a4dd7964:scripts/ci_evidence/test-lanes.json'],
        cwd=ROOT,
    )
    current = (ROOT / 'scripts/ci_evidence/test-lanes.json').read_bytes()
    unrelated = current.replace(
        b'"tests/test_live_capacity.py::": {',
        b'"tests/test_109_us2_demo_compose.py::test_fixture_unrelated_live_node": {"reasons": ["unrelated"], "environment": "unrelated"},\n    "tests/test_live_capacity.py::": {',
        1,
    )
    wrong_reason = current.replace(
        b'UPSTREAM_MODEL_API_KEY is not set; cannot run live integration',
        b'UPSTREAM_MODEL_API_KEY is unavailable for the live demo',
        1,
    )
    routing = current.replace(
        b'"routine_only": ["docs/**", "README.md"',
        b'"routine_only": ["docs/**", "unrelated/**", "README.md"',
        1,
    )
    for mutated in (unrelated, wrong_reason, routing):
        assert not _selector_policy_has_only_approved_demo_exception(mutated, original)
    assert _selector_policy_has_only_approved_demo_exception(current, original)


def test_successor_active_and_restored_execute_all_original_stage_ids(tmp_path):
    from tests.test_221_activation_patch import _activation_baseline, _packet
    from tests.test_233_activation_stage_regression import (
        _copy_repository, _git, _apply_patch, _module_process, _child_outcomes,
        _collected_ids, EXPECTED_CASES)
    baseline = _activation_baseline(tmp_path / 'baseline', template_text=TEMPLATE.read_text())
    proposal = tmp_path / 'proposal.json'
    proposal.write_text(json.dumps(_packet()))
    review = activation.prepare(baseline, proposal, tmp_path / 'review')
    candidate = tmp_path / 'candidate'
    _copy_repository(candidate)
    owned = [activation.WORKFLOW_PATH, *activation.POLICY_OWNER_PATHS]
    original = {name: (baseline / name).read_bytes() for name in owned}
    for name, content in original.items():
        (candidate / name).write_bytes(content)
    _git(candidate, 'config', 'user.name', 'Combined Fixture')
    _git(candidate, 'config', 'user.email', 'combined@example.invalid')
    _git(candidate, 'add', '.')
    _git(candidate, 'commit', '-qm', 'explicit preactivation source')
    source_ids = _collected_ids(candidate, tmp_path / 'source.log')
    for stage, direction, policy_direction in (
            ('active', 'forward.patch', 'policy-forward'),
            ('restored', 'rollback.patch', 'policy-rollback')):
        _apply_patch(candidate, review / direction)
        for name in activation.POLICY_OWNER_PATHS:
            _apply_patch(candidate, review / policy_direction / name)
        if stage == 'active':
            parallel_policy(yaml.safe_load((candidate / activation.WORKFLOW_PATH).read_text()))
        else:
            assert {name: (candidate / name).read_bytes() for name in owned} == original
        _git(candidate, 'add', '.')
        _git(candidate, 'commit', '-qm', stage)
        process = _module_process(candidate, tmp_path / (stage + '.log'))
        assert process.returncode == 0, process.stdout + process.stderr
        outcomes = _child_outcomes(tmp_path / (stage + '.xml'))
        assert len(outcomes) == EXPECTED_CASES == 160
        assert set(outcomes) == set(source_ids)
        assert set(outcomes.values()) == {'passed'}
        raw = json.loads((tmp_path / (stage + '.json')).read_text())
        assert raw['candidate']['commit'] == _git(candidate, 'rev-parse', 'HEAD').stdout.strip()


def test_all_planning_controls_with_synthetic_future_landings(tmp_path):
    import os
    import sys
    from tests.test_233_activation_stage_regression import _copy_repository, _git
    candidate = tmp_path / 'future-history'
    _copy_repository(candidate)
    _git(candidate, 'config', 'user.name', 'Future History Fixture')
    _git(candidate, 'config', 'user.email', 'future@example.invalid')
    _git(candidate, 'add', '.')
    _git(candidate, 'commit', '--allow-empty', '-qm', 'exact source before future landings')
    for feature in ('236-planning-protects-landings-at-pinned-base',
                    '233-generated-activation-preserves-policy-regression'):
        _git(candidate, 'commit', '--allow-empty', '-qm', feature + '/us1: US1')
    for ref in ('refs/heads/ergane-buildout', 'refs/remotes/origin/ergane-buildout'):
        _git(candidate, 'update-ref', ref, 'HEAD')
    report = tmp_path / 'future-phases.json'
    process = subprocess.run([sys.executable, '-m', 'pytest', '-q',
        'tests/test_229_planning_only_ci.py', 'tests/test_236_planning_landings_use_pinned_base.py',
        '-p', 'scripts.ci_evidence.test_lanes', '--test-lanes-results', str(report)],
        cwd=candidate, env=os.environ | {'PYTHONPATH': str(candidate)},
        capture_output=True, text=True, timeout=600)
    (tmp_path / 'future.log').write_text(process.stdout + process.stderr)
    assert process.returncode == 0, process.stdout + process.stderr
    results = json.loads(report.read_text())
    assert results['closed'] and results['pytest_exit_status'] == 0
    assert len(set(results['collected_nodeids'])) == 103
    assert len(results['phases']) == 309
    assert all(row['outcome'] == 'passed' and row['wasxfail'] is None for row in results['phases'])


def test_complete_candidate_patch_has_only_owned_paths_and_exact_inverse(tmp_path):
    candidate, owners, required, paths, patch = _historical_candidate_fixture(
        tmp_path / 'complete-candidate'
    )
    base = HISTORICAL_BASE
    assert paths and paths <= owners, sorted(paths - owners)
    assert _complete_candidate_paths_are_owned(paths, owners, required)
    for name in required:
        assert name in paths
    inverse = tmp_path / 'complete.patch'
    inverse.write_bytes(patch)
    _historical_git(candidate, 'apply', '--index', '--reverse', str(inverse))
    assert _historical_git(candidate, 'write-tree').stdout == _historical_git(
        candidate, 'rev-parse', base + '^{tree}'
    ).stdout

    foreign, _, _, foreign_paths, _ = _historical_candidate_fixture(
        tmp_path / 'foreign-inner'
    )
    foreign_inner = foreign / 'unapproved' / 'inner-future.py'
    foreign_inner.parent.mkdir()
    foreign_inner.write_bytes(b'print("foreign inner fixture")\n')
    _historical_git(foreign, 'add', str(foreign_inner))
    foreign_paths = set(_historical_git(
        foreign, 'diff', '--cached', '--name-only', base
    ).stdout.splitlines())
    assert 'unapproved/inner-future.py' in foreign_paths
    assert not _complete_candidate_paths_are_owned(foreign_paths, owners, required)

    missing_required, _, _, _, _ = _historical_candidate_fixture(
        tmp_path / 'missing-required'
    )
    removed_required = required[0]
    _historical_git(missing_required, 'checkout', base, '--', removed_required)
    _historical_git(missing_required, 'add', removed_required)
    missing_paths = set(_historical_git(
        missing_required, 'diff', '--cached', '--name-only', base
    ).stdout.splitlines())
    assert removed_required not in missing_paths
    assert not _complete_candidate_paths_are_owned(missing_paths, owners, required)

    tampered_candidate, _, _, _, tamper_patch = _historical_candidate_fixture(
        tmp_path / 'inverse-tamper'
    )
    tampered_patch = tmp_path / 'inverse-tamper.patch'
    tampered_patch.write_bytes(tamper_patch.replace(b'\n+', b'\n-', 1))
    tampered_apply = _historical_git_process(
        tampered_candidate, 'apply', '--index', '--reverse', str(tampered_patch)
    )
    assert tampered_apply.returncode != 0

    missing_source = tmp_path / 'missing-history-source'
    missing_source.mkdir()
    _historical_git(missing_source, 'init')
    with pytest.raises(AssertionError, match='missing pinned historical object'):
        _historical_candidate_fixture(tmp_path / 'missing-history-fixture', missing_source)

    outer_source = tmp_path / 'outer-source'
    root_status_before = _historical_git(ROOT, 'status', '--porcelain').stdout
    subprocess.run(
        ['git', 'clone', '--quiet', '--shared', '--no-checkout', str(ROOT), str(outer_source)],
        check=True,
    )
    _historical_git(outer_source, 'read-tree', 'HEAD')
    outer_head = _historical_git(outer_source, 'rev-parse', 'HEAD').stdout
    outer_tree = _historical_git(outer_source, 'write-tree').stdout
    outer_sentinel = outer_source / '.us3-outer-future-work.tmp'
    outer_sentinel.write_bytes(b'unrelated pre-existing outer sentinel\n')
    outer_sentinel.chmod(0o600)
    outer_bytes = outer_sentinel.read_bytes()
    outer_mode = outer_sentinel.stat().st_mode
    outer_later = outer_source / '.us3-owned-later-work.tmp'
    outer_later.write_bytes(b'harmless later outer work\n')
    outer_later_bytes = outer_later.read_bytes()
    outer_later_mode = outer_later.stat().st_mode
    outer_isolated, outer_owners, outer_required, outer_paths, outer_patch = (
        _historical_candidate_fixture(tmp_path / 'outer-isolated', outer_source)
    )
    assert outer_patch
    assert _complete_candidate_paths_are_owned(outer_paths, outer_owners, outer_required)
    assert '.us3-outer-future-work.tmp' not in outer_paths
    assert '.us3-owned-later-work.tmp' not in outer_paths
    assert outer_sentinel.read_bytes() == outer_bytes
    assert outer_sentinel.stat().st_mode == outer_mode
    assert outer_later.read_bytes() == outer_later_bytes
    assert outer_later.stat().st_mode == outer_later_mode
    assert _historical_git(outer_source, 'rev-parse', 'HEAD').stdout == outer_head
    assert _historical_git(outer_source, 'write-tree').stdout == outer_tree
    assert _historical_git(ROOT, 'status', '--porcelain').stdout == root_status_before


def test_complete_patch_guard_refuses_unapproved_path():
    paths = {
        'ergane.yaml', '.github/workflows/test.yml', 'scripts/ci_evidence/parallel_gate.py',
        'docs/decisions.md', '.specify/memory/constitution.md',
        'scripts/ci_evidence/test-lanes.json',
        'tests/test_219_test_lanes.py',
        'docs/237-us2-live-demo-skip-contract-evidence.md',
        'tests/test_237_combined_pipeline.py',
        'docs/operator-specs/237-delivery-skip-contract/spec.md',
        'docs/operator-specs/237-delivery-skip-contract/plan.md',
        'docs/operator-specs/237-delivery-skip-contract/tasks.md',
    }
    owners = set(paths)
    assert _complete_candidate_paths_are_owned(paths, owners, paths)
    assert not _complete_candidate_paths_are_owned(
        paths | {'unapproved/file.py'}, owners, paths
    )


@pytest.mark.parametrize('mutation', ['push-route', 'worker-bound', 'skip-context', 'masked-command', 'missing-full-dependency', 'missing-boundary-dependency'])
def test_successor_policy_drift_refuses_after_valid_control(mutation):
    workflow = yaml.safe_load(TEMPLATE.read_text())
    parallel_policy(workflow)
    broken = copy.deepcopy(workflow)
    if mutation == 'push-route':
        broken['jobs']['full']['if'] = "needs.route.outputs.route == 'active'"
    elif mutation == 'worker-bound':
        broken['jobs']['worker']['strategy']['max-parallel'] = 5
    elif mutation == 'skip-context':
        broken['jobs']['test']['if'] = 'success()'
    elif mutation == 'masked-command':
        step(broken['jobs']['full'], 'test')['run'] += ' || true'
    elif mutation == 'missing-boundary-dependency':
        broken['jobs']['test']['needs'].remove('boundary')
    else:
        broken['jobs']['test']['needs'].remove('full')
    with pytest.raises(AssertionError):
        parallel_policy(broken)


def test_successor_manifest_guard_keeps_unapproved_choices_refused():
    from tests.test_121_manifest_is_not_a_fixture import _classify_live_assertion
    for command in ('uv run pytest -q', 'uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 2400', 'uv run python -m scripts.ci_evidence.parallel_gate --repo . --timeout 3600'):
        assert _classify_live_assertion(f'assert config.gates["test"] == "{command}"') is None
    for assertion in ('assert config.version == 1', 'assert config.ladder == VerificationConfig()',
                      'assert config.gates["test"] == "true"', 'assert config.runtime == "other-runtime"'):
        assert _classify_live_assertion(assertion) is not None
