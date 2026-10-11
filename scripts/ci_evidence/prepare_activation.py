from __future__ import annotations
import argparse
import copy
import difflib
import hashlib
import json
import subprocess
import sys
import types
import time
from pathlib import Path
from typing import Any, Sequence
from scripts.ci_evidence import partition
from scripts.ci_evidence import run_partition
from scripts.ci_evidence import test_lanes
from scripts.ci_evidence import execution_profiles, timing_history
PROPOSAL_SCHEMA = 'ergane.ci-evidence.activation-proposal/1'
EVENT_SCHEMA = 'ergane.ci-evidence.selection-event/1'
WORKER_SCHEMA = 'ergane.ci-evidence.221-worker-result/1'
AGGREGATE_SCHEMA = 'ergane.ci-evidence.221-aggregate/1'
FALLBACK_SCHEMA = 'ergane.ci-evidence.221-full-fallback/1'
BINDING_SCHEMA = 'ergane.ci-evidence.activation-binding/1'
ARTIFACT_SCHEMA = 'ergane.ci-evidence.activation-artifact-manifest/1'
COMPARISON_REVIEW_SCHEMA = 'ergane.ci-evidence.pilot-comparison-review/1'
PROSPECTIVE_RECEIPT_SCHEMA = 'ergane.ci-evidence.prospective-pilot-receipt/1'
SERIAL_TEMPLATE_SCHEMA = 'ergane.ci-evidence.pilot-serial-template/1'
WORKFLOW_PATH = Path('.github/workflows/test.yml')
TEMPLATE_PATH = Path('docs/ci/activation-template.yml')
SERIAL_TEMPLATE_PATH = Path('docs/ci/pilot-serial-template.yml')
POLICY_DOCUMENT_PATH = Path('docs/ci/activation-policy.md')
POLICY_OWNER_PATHS = (Path('tests/test_185_required_ci_headroom.py'), Path('tests/test_229_planning_only_ci.py'), Path('tests/test_220_shadow_workflow.py'), Path('tests/test_230_required_ci_evidence.py'))
POLICY_OWNERS = {Path('tests/test_185_required_ci_headroom.py'): ['def _protected_workflow_surface(workflow: dict[str, Any]) -> None:'], Path('tests/test_229_planning_only_ci.py'): ['def test_required_sources_one_always_existent_route_command(tmp_path: Path) -> None:'], Path('tests/test_220_shadow_workflow.py'): ['def _required_job(workflow: dict[str, Any]) -> dict[str, Any]:', 'def _shadow_policy(workflow: dict[str, Any]) -> None:'], Path('tests/test_230_required_ci_evidence.py'): ['def _required_surface(workflow: dict[str, Any]) -> None:']}
UPLOAD_SHA = 'ea165f8d65b6e75b540449e92b4886f43607fa02'
DOWNLOAD_SHA = 'd3f86a106a0bac45b974a628896c90dbdf5c8093'
CHECKOUT_SHA = 'b3ca2f5e1b5f1e77b2b0fa2c26a6d7c3b4a3a25b'
COMPARISON_TEMPLATE_PATHS = {'serial': SERIAL_TEMPLATE_PATH, 'parallel': TEMPLATE_PATH}

class ActivationError(Exception):
    pass


def _profile(args, plan=None):
    """Missing profile is the immutable four-worker historical fixture policy."""
    name = getattr(args, 'profile', None)
    try:
        if name is None:
            if plan is not None and ('execution_profile' in plan or plan.get('workers') != 4):
                raise ValueError('legacy four-worker fixture received a foreign profile')
            return None
        allocation = execution_profiles.profile(name)
        if name != execution_profiles.HOSTED:
            raise ValueError('hosted runtime requires the hosted profile')
        if plan is not None:
            execution_profiles.validate(plan.get('execution_profile'), plan.get('workers'), expected=name)
        return allocation
    except ValueError as error:
        raise ActivationError(str(error)) from error


def _inputs(args, repo):
    path = Path(args.output).resolve().parent / 'inputs' if getattr(args, 'profile', None) else repo
    path.mkdir(parents=True, exist_ok=True)
    return path

def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()

def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())

def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ActivationError(f'cannot read {label} {path}') from error
    if not isinstance(value, dict):
        raise ActivationError(f'{label} is not a JSON object')
    return value

def _write_json(path: Path, value: object) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + '\n', encoding='utf-8')

def _accepted_policy_identity(repo_root: Path) -> tuple[dict[str, Any], str]:
    try:
        return test_lanes.load_policy(repo_root)
    except Exception as error:
        raise ActivationError(f'accepted test-lane policy refused: {error}') from error

def _validate_proposal(value: Any, workflow_hash: str, policy_hash: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ActivationError('approval/correctness packet is not an object')
    if value.get('schema') != PROPOSAL_SCHEMA:
        raise ActivationError('approval/correctness packet has an unsupported schema')
    for key in ('workflow_sha256', 'policy_sha256'):
        digest = value.get(key)
        if not isinstance(digest, str) or len(digest) != 64:
            raise ActivationError(f'pinned {key.removesuffix('_sha256')} hash is absent')
    for field, status in (('approval', 'approved'), ('correctness', 'proved'), ('plausibility', 'demonstrated')):
        block = value.get(field)
        if not isinstance(block, dict) or block.get('status') != status:
            raise ActivationError(f'{field} is missing or not authorized')
        if field != 'approval' and (not isinstance(block.get('evidence_sha256'), str)):
            raise ActivationError(f'{field} evidence identity is incomplete')
    approval = value['approval']
    approver = approval.get('approved_by')
    if not isinstance(approver, str) or not approver.strip():
        raise ActivationError('approval has no approver identity')
    if value['workflow_sha256'] != workflow_hash:
        raise ActivationError('workflow hash drift; this proposal is not authorized')
    if value['policy_sha256'] != policy_hash:
        raise ActivationError('policy hash drift; this proposal is not authorized')
    return value

def _patch(source: bytes, target: bytes, filename: str) -> bytes:
    lines = list(difflib.unified_diff(source.decode('utf-8').splitlines(keepends=True), target.decode('utf-8').splitlines(keepends=True), fromfile=filename, tofile=filename))
    return ''.join(lines).encode('utf-8')

def _active_policy_owner(marker: str, policy_path: Path) -> str:
    if policy_path.name == 'test_229_planning_only_ci.py':
        return marker + "\n    document = yaml.safe_load((REPO_ROOT / '.github/workflows/test.yml').read_text(encoding='utf-8'))\n    if 'worker' in document['jobs']:\n        return _activation_policy(document)\n"
    return marker + "\n    if 'worker' in workflow.get('jobs', {}):\n        return _activation_policy(workflow)\n"
POLICY_HELPER = 'def _activation_policy(workflow):\n    expected = yaml.safe_load((REPO_ROOT / "docs/ci/activation-template.yml").read_text(encoding=\'utf-8\'))\n    assert workflow == expected, "activated workflow is not the reviewed hash-bound stage"\n    return workflow\n'

def prepare(repo_root: Path, correctness_path: Path, output_dir: Path) -> Path:
    repo_root = repo_root.resolve()
    output_dir = output_dir.resolve()
    workflow_path = repo_root / WORKFLOW_PATH
    workflow_hash = _sha256_file(workflow_path)
    _, policy_hash = _accepted_policy_identity(repo_root)
    proposal = _validate_proposal(_read_json(correctness_path, 'approval/correctness packet'), workflow_hash, policy_hash)
    template_bytes = (repo_root / TEMPLATE_PATH).read_bytes()
    policy_document_bytes = (repo_root / POLICY_DOCUMENT_PATH).read_bytes()
    workflow_bytes = workflow_path.read_bytes()
    policy_targets: dict[Path, bytes] = {}
    for policy_path in POLICY_OWNER_PATHS:
        target_source = (repo_root / policy_path).read_text(encoding='utf-8')
        for marker in POLICY_OWNERS[policy_path]:
            if marker not in target_source:
                raise ActivationError(f'policy owner anchor is missing: {policy_path}:{marker}')
            target_source = target_source.replace(marker, _active_policy_owner(marker, policy_path), 1)
        policy_targets[policy_path] = (target_source + '\n' + POLICY_HELPER.strip() + '\n').encode('utf-8')
    policy_forward: dict[str, bytes] = {}
    policy_rollback: dict[str, bytes] = {}
    for policy_path, target_bytes in policy_targets.items():
        source_bytes = (repo_root / policy_path).read_bytes()
        relative = policy_path.as_posix()
        policy_forward[relative] = _patch(source_bytes, target_bytes, relative)
        policy_rollback[relative] = _patch(target_bytes, source_bytes, relative)
    forward = _patch(workflow_bytes, template_bytes, str(WORKFLOW_PATH))
    rollback = _patch(template_bytes, workflow_bytes, str(WORKFLOW_PATH))
    if not forward or not rollback:
        raise ActivationError('a nonempty hash-bound activation patch is required')
    manifest = {'schema': PROPOSAL_SCHEMA, 'activation_patch': {'path': 'forward.patch', 'sha256': _sha256_bytes(forward)}, 'rollback_patch': {'path': 'rollback.patch', 'sha256': _sha256_bytes(rollback)}, 'policy_patches': {'forward': {path: _sha256_bytes(value) for path, value in policy_forward.items()}, 'rollback': {path: _sha256_bytes(value) for path, value in policy_rollback.items()}}, 'candidate': {'template': {'path': 'docs/ci/activation-template.yml', 'sha256': _sha256_bytes(template_bytes)}, 'policy_document': {'path': 'docs/ci/activation-policy.md', 'sha256': _sha256_bytes(policy_document_bytes)}, 'selector': {'path': 'scripts/ci_evidence/test-lanes.json', 'sha256': policy_hash}}, 'policy_owners': {policy_path.as_posix(): _sha256_bytes((repo_root / policy_path).read_bytes()) for policy_path in POLICY_OWNER_PATHS}, 'baseline': {'workflow_sha256': workflow_hash, 'policy_sha256': policy_hash}, 'approval': proposal['approval'], 'correctness': proposal['correctness'], 'plausibility': proposal['plausibility'], 'authority': {'automatic_application': False, 'execution_authorized': False, 'live_file_edited': False, 'live_rule_edited': False, 'pilot_authorized': False}}
    if b'# verification-contract: full-parallel-237' in template_bytes:
        manifest['candidate']['verification_contract'] = 'full-parallel-237'
    if output_dir.exists():
        prior = _read_json(output_dir / 'review-packet.json', 'prior review packet')
        if prior != manifest:
            raise ActivationError('prior activation output disagrees with pinned input')
        return output_dir
    output_dir.mkdir(parents=True)
    (output_dir / 'forward.patch').write_bytes(forward)
    (output_dir / 'rollback.patch').write_bytes(rollback)
    for relative, value in policy_forward.items():
        destination = output_dir / 'policy-forward' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value)
    for relative, value in policy_rollback.items():
        destination = output_dir / 'policy-rollback' / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(value)
    _write_json(output_dir / 'review-packet.json', manifest)
    return output_dir


def _load_workflow_document(value: bytes, description: str) -> dict[str, Any]:
    import yaml

    try:
        document = yaml.safe_load(value)
    except (OSError, UnicodeError, yaml.YAMLError) as error:
        raise ActivationError(f'cannot read {description}') from error
    if not isinstance(document, dict):
        raise ActivationError(f'{description} is not a mapping')
    return document


def _load_workflow(path: Path) -> dict[str, Any]:
    try:
        value = path.read_bytes()
    except OSError as error:
        raise ActivationError(f'cannot read workflow {path}') from error
    return _load_workflow_document(value, f'workflow {path}')


def render_comparison_profile(
    profile: str, source_bytes: bytes, descriptor_bytes: bytes
) -> bytes:
    if profile == 'parallel':
        return source_bytes
    if profile != 'serial':
        raise ActivationError(f'foreign profile {profile!r}')
    descriptor = _load_workflow_document(descriptor_bytes, 'serial template descriptor')
    expected = [
        {'old': '# verification-contract: full-parallel-237',
         'new': '# verification-contract: full-serial-239', 'count': 1},
        {'old': 'max-parallel: 8', 'new': 'max-parallel: 1', 'count': 2},
    ]
    if descriptor != {'schema': SERIAL_TEMPLATE_SCHEMA, 'source': TEMPLATE_PATH.as_posix(),
                      'replacements': expected}:
        raise ActivationError('serial template descriptor is foreign')
    rendered = source_bytes
    for replacement in expected:
        old = replacement['old'].encode()
        if rendered.count(old) != replacement['count']:
            raise ActivationError('serial template source no longer matches the reviewed profile')
        rendered = rendered.replace(old, replacement['new'].encode())
    return rendered


def comparison_profile_bytes(repo_root: Path, profile: str) -> bytes:
    source_bytes = (repo_root / TEMPLATE_PATH).read_bytes()
    descriptor_bytes = (repo_root / SERIAL_TEMPLATE_PATH).read_bytes() if profile == 'serial' else b''
    return render_comparison_profile(profile, source_bytes, descriptor_bytes)


def _validate_profile_common(workflow: dict[str, Any]) -> None:
    if set(workflow) != {'name', 'on', 'permissions', 'jobs'}:
        raise ActivationError('profile workflow surface is foreign')
    if workflow['name'] != 'test':
        raise ActivationError('profile does not retain the sole test required context')
    jobs = workflow['jobs']
    if set(jobs) != {'route', 'test', 'collect', 'worker', 'full'}:
        raise ActivationError('profile job inventory is incomplete')
    events = workflow.get('on', workflow.get(True))
    if events != {
        'pull_request': None,
        'merge_group': None,
        'push': {'branches': ['ergane-buildout', 'main']},
    }:
        raise ActivationError('profile changes a protected boundary')
    if 'concurrency' in workflow:
        raise ActivationError('profile can cancel a required native run')
    required = jobs['test']
    if required['if'] != 'always()':
        raise ActivationError('required context is not always evaluated')
    if required['needs'] != ['route', 'collect', 'worker', 'full']:
        raise ActivationError('required context omits a dependency')
    preflight = _step_run(required, 'preflight')
    for name in ('route', 'collect', 'worker', 'full'):
        marker = '${{ needs.' + name + '.result }}'
        if marker not in preflight:
            raise ActivationError(f'required context omits {name} outcome')
    if 'prepare_activation dependencies' not in preflight:
        raise ActivationError('required context bypasses the dependency boundary')
    for name, job in jobs.items():
        if not isinstance(job, dict) or not isinstance(job.get('steps'), list):
            raise ActivationError(f'{name} job has no bounded step inventory')
        if job.get('continue-on-error', False):
            raise ActivationError(f'{name} job can be ignored')
        if not isinstance(job.get('timeout-minutes'), int) or job['timeout-minutes'] > 60:
            raise ActivationError(f'{name} job changes the finite watchdog')
        for step in job['steps']:
            if not isinstance(step, dict) or step.get('continue-on-error', False):
                raise ActivationError(f'{name} contains an ignorable step')
            if step.get('uses') == f'actions/upload-artifact@{UPLOAD_SHA}':
                if step.get('with', {}).get('if-no-files-found') != 'error':
                    raise ActivationError(f'{name} can omit raw evidence')
                if name in ('route', 'worker', 'full') and step.get('if') != 'always()':
                    raise ActivationError(f'{name} does not always upload raw evidence')
            if name != 'route' and step.get('id') == 'checkout':
                with_value = step.get('with')
                if with_value != {
                    'ref': '${{ github.sha }}',
                    'fetch-depth': 0,
                }:
                    raise ActivationError(f'{name} does not use the exact checkout')
    worker_test = _step_run(jobs['worker'], 'test')
    full_test = _step_run(jobs['full'], 'test')
    if worker_test != full_test:
        raise ActivationError('selected and complete routes execute different work')
    if '--profile hosted-8' not in worker_test or '--timeout-seconds 2400' not in worker_test:
        raise ActivationError('profile changes the shared execution identity')
    if '--checkout-sha "${{ steps.checkout.outputs.commit }}"' not in worker_test:
        raise ActivationError('worker does not bind its exact checkout')
    if 'parallel_gate --repo' in worker_test or 'pytest -q' in worker_test:
        raise ActivationError('profile replaces the complete raw worker boundary')
    for name in ('worker', 'full'):
        strategy = jobs[name].get('strategy')
        if not isinstance(strategy, dict) or strategy.get('fail-fast') is not False:
            raise ActivationError(f'{name} can cancel sibling work')
        if strategy.get('matrix') != {
            'partition': '${{ fromJSON(needs.collect.outputs.matrix) }}'
        }:
            raise ActivationError(f'{name} bypasses the collected inventory')
        upload = _step(jobs[name], 'upload')
        if upload.get('if') != 'always()':
            raise ActivationError(f'{name} does not preserve raw failure outcomes')
        if upload.get('with', {}).get('if-no-files-found') != 'error':
            raise ActivationError(f'{name} can omit raw outcomes')
    if jobs['full']['if'] != (
        "always() && needs.route.result == 'success' && "
        "needs.collect.result == 'success' && (github.event_name == 'push' || "
        "needs.route.outputs.route == 'full_pytest')"
    ):
        raise ActivationError('protected pushes do not retain the complete suite')
    if jobs['worker']['if'] != (
        "github.event_name != 'push' && needs.route.outputs.route == 'active'"
    ):
        raise ActivationError('PR/native scheduling boundary is foreign')
    if '--profile hosted-8' not in _step_run(jobs['collect'], 'plan'):
        raise ActivationError('selected route changes the execution profile')
    if '--profile hosted-8' not in _step_run(jobs['collect'], 'full-plan'):
        raise ActivationError('complete route changes the execution profile')
    if '--workers 8 --profile hosted-8' not in _step_run(required, 'aggregate'):
        raise ActivationError('aggregate changes the raw evidence contract')
    for name in ('collect', 'worker', 'full', 'test'):
        setup = [step for step in jobs[name]['steps'] if step.get('run') == 'uv sync --locked']
        if not setup:
            raise ActivationError(f'{name} does not use the exact locked toolchain')


def _step(job: dict[str, Any], name: str) -> dict[str, Any]:
    try:
        return next(step for step in job['steps'] if step.get('id') == name)
    except StopIteration as error:
        raise ActivationError(f'missing required step {name}') from error


def _step_run(job: dict[str, Any], name: str) -> str:
    step = _step(job, name)
    if not isinstance(step.get('run'), str) or not step['run']:
        raise ActivationError(f'step {name} has no command')
    return step['run']


def validate_comparison_document(workflow: dict[str, Any], profile: str) -> dict[str, Any]:
    expected_parallel = {'serial': 1, 'parallel': 8}.get(profile)
    if expected_parallel is None:
        raise ActivationError(f'foreign profile {profile!r}')
    _validate_profile_common(workflow)
    for name in ('worker', 'full'):
        actual = workflow['jobs'][name]['strategy'].get('max-parallel')
        if type(actual) is not int or actual != expected_parallel:
            raise ActivationError(
                f'{profile} profile changes unsafe fanout: expected {expected_parallel}, got {actual!r}'
            )
    return {'name': profile, 'max_parallel': expected_parallel}


def validate_comparison_templates(repo_root: Path) -> dict[str, dict[str, Any]]:
    repo_root = Path(repo_root).resolve()
    documents = {}
    result = {}
    for profile, relative in COMPARISON_TEMPLATE_PATHS.items():
        template_bytes = comparison_profile_bytes(repo_root, profile)
        document = _load_workflow_document(template_bytes, f'{profile} workflow template')
        documents[profile] = document
        result[profile] = {
            **validate_comparison_document(document, profile),
            'template': {'path': relative.as_posix(), 'sha256': _sha256_bytes(template_bytes)},
        }
    serial = copy.deepcopy(documents['serial'])
    for name in ('worker', 'full'):
        serial['jobs'][name]['strategy']['max-parallel'] = 8
    if serial != documents['parallel']:
        raise ActivationError('serial profile changes more than hosted scheduling')
    live = _load_workflow(repo_root / WORKFLOW_PATH)
    validate_comparison_document(live, 'parallel')
    if (repo_root / WORKFLOW_PATH).read_bytes() != (repo_root / TEMPLATE_PATH).read_bytes():
        raise ActivationError('live parallel workflow bytes drifted from the reviewed profile')
    if live != documents['parallel']:
        raise ActivationError('live parallel workflow drifted from the reviewed profile')
    return result


def _commit_exists(repo_root: Path, commit: str) -> bool:
    process = subprocess.run(
        ['git', '-C', str(repo_root), 'cat-file', '-e', commit + '^{commit}'],
        capture_output=True,
    )
    return process.returncode == 0


def _commit_is_ancestor(repo_root: Path, ancestor: str, descendant: str) -> bool:
    process = subprocess.run(
        ['git', '-C', str(repo_root), 'merge-base', '--is-ancestor', ancestor, descendant],
        capture_output=True,
    )
    return process.returncode == 0


def prepare_comparison(
    repo_root: Path,
    correctness_path: Path,
    receipt_path: Path,
    source_commit: str,
    output_dir: Path,
) -> Path:
    """Generate inert, exact, prospective-cohort-bound comparison material."""
    repo_root = repo_root.resolve()
    output_dir = output_dir.resolve()
    profiles = validate_comparison_templates(repo_root)
    workflow_path = repo_root / WORKFLOW_PATH
    workflow_hash = _sha256_file(workflow_path)
    _, policy_hash = _accepted_policy_identity(repo_root)
    proposal = _validate_proposal(
        _read_json(correctness_path, 'comparison approval/correctness packet'),
        workflow_hash,
        policy_hash,
    )
    receipt = _read_json(receipt_path, 'prospective receipt')
    if receipt.get('schema') != PROSPECTIVE_RECEIPT_SCHEMA:
        raise ActivationError('comparison review requires a prospective receipt')
    frozen = receipt.get('frozen')
    if not isinstance(frozen, dict) or not isinstance(frozen.get('source'), dict):
        raise ActivationError('prospective receipt has no frozen source identity')
    if not _commit_exists(repo_root, source_commit):
        raise ActivationError('declared source commit is unavailable')
    if not _commit_is_ancestor(repo_root, frozen['source']['root_commit'], source_commit):
        raise ActivationError('declared source commit is outside the frozen source chain')

    patches: dict[str, dict[str, bytes]] = {'serial': {}, 'parallel': {}}
    workflow_bytes = workflow_path.read_bytes()
    for profile, relative in COMPARISON_TEMPLATE_PATHS.items():
        template_bytes = comparison_profile_bytes(repo_root, profile)
        patches[profile]['forward'] = _patch(
            workflow_bytes, template_bytes, str(WORKFLOW_PATH)
        )
        patches[profile]['rollback'] = _patch(
            template_bytes, workflow_bytes, str(WORKFLOW_PATH)
        )
    manifest = {
        'schema': COMPARISON_REVIEW_SCHEMA,
        'prospective_receipt_sha256': receipt.get('receipt_sha256'),
        'source': {
            'branch': frozen['source']['branch'],
            'root_commit': frozen['source']['root_commit'],
            'commit': source_commit,
        },
        'target': frozen['target'],
        'baseline': {'workflow_sha256': workflow_hash, 'policy_sha256': policy_hash},
        'profiles': {
            profile: {
                'name': profile,
                'template': profiles[profile]['template'],
                'scheduling': {'max_parallel': profiles[profile]['max_parallel']},
                'forward_patch': {
                    'path': f'{profile}-forward.patch',
                    'sha256': _sha256_bytes(patches[profile]['forward']),
                },
                'rollback_patch': {
                    'path': f'{profile}-rollback.patch',
                    'sha256': _sha256_bytes(patches[profile]['rollback']),
                },
            }
            for profile in ('serial', 'parallel')
        },
        'protection_snapshot': {
            'workflow_sha256': workflow_hash,
            'required_check': 'test',
            'full_parallel_push_protection': True,
        },
        'qualification': {
            'status': 'PENDING',
            'required_evidence': [
                'complete_parallel_builder_pass',
                'complete_local_serial_pass',
                'unchanged_native_gate',
                'independent_kimi',
                'remaining_comparison_cells',
                'actual_raw_outcomes',
                'actual_runner_minutes',
            ],
            'unknown_money': 'unknown',
        },
        'authority': {
            'automatic_application': False,
            'execution_authorized': False,
            'live_file_edited': False,
            'live_rule_edited': False,
            'pilot_authorized': False,
            'hosted_comparison_authorized': False,
        },
    }
    if output_dir.exists():
        prior = _read_json(output_dir / 'comparison-review.json', 'prior comparison review')
        if prior != manifest:
            raise ActivationError('prior comparison output disagrees with pinned input')
        for profile in ('serial', 'parallel'):
            for direction in ('forward', 'rollback'):
                path = output_dir / f'{profile}-{direction}.patch'
                if not path.is_file() or _sha256_file(path) != manifest['profiles'][profile][f'{direction}_patch']['sha256']:
                    raise ActivationError('prior comparison patch bytes disagree with pinned input')
        return output_dir
    output_dir.mkdir(parents=True)
    for profile, values in patches.items():
        for direction, value in values.items():
            (output_dir / f'{profile}-{direction}.patch').write_bytes(value)
    _write_json(output_dir / 'comparison-review.json', manifest)
    return output_dir

def _required_envelope(inventory_document: dict[str, Any], selection: dict[str, Any]) -> set[str]:
    envelopes = inventory_document.get('envelopes')
    if not isinstance(envelopes, dict) or set(envelopes) != {'complete', 'routine', 'validator', 'container'}:
        raise ActivationError('policy-bound inventory envelopes are incomplete')
    selected = set(envelopes['routine']['nodeids'])
    if not selection.get('identity_verified') or selection.get('run_all_extended') is True:
        selected = {node['nodeid'] for node in inventory_document['nodes']}
    else:
        selected.update((node['nodeid'] for node in inventory_document['nodes'] if node.get('family') in set(selection.get('selected_families', []))))
    return selected

def validate_envelope(inventory_document: dict[str, Any], selection: dict[str, Any], event_name: str | None=None, *, full=False) -> list[str]:
    if selection.get('schema') != test_lanes.SELECTION_SCHEMA:
        raise ActivationError('policy-bound selection packet is foreign')
    if inventory_document.get('schema') != test_lanes.INVENTORY_SCHEMA:
        raise ActivationError('policy-bound inventory is foreign')
    selection_candidate = selection.get('candidate')
    inventory_candidate = inventory_document.get('candidate')
    if not isinstance(selection_candidate, dict) or not isinstance(inventory_candidate, dict):
        raise ActivationError('selection and tested identities are malformed')
    if any((not isinstance(value.get(key), str) or not value[key] for value in (selection_candidate, inventory_candidate) for key in ('commit', 'tree'))):
        raise ActivationError('selection and tested identities are malformed')
    if full and (selection.get('run_all_extended') is not True or selection.get('identity_verified') is not False):
        raise ActivationError('complete route cannot use a reduced selection')
    if not full and event_name != 'merge_group' and selection_candidate['commit'] == inventory_candidate['commit']:
        raise ActivationError('PR source and tested checkout are not separately bound')
    if selection.get('policy_digest') != inventory_document.get('policy_digest'):
        raise ActivationError('policy-bound inventory policy digest is foreign')
    if selection.get('run_routine') is not True:
        raise ActivationError('accepted selection does not retain the routine lane')
    nodes = inventory_document.get('nodes')
    selected = _required_envelope(inventory_document, selection)
    deselected = inventory_document.get('envelopes', {}).get('complete', {}).get('deselected', ())
    complete = inventory_document.get('envelopes', {}).get('complete', {}).get('nodeids', ())
    if not isinstance(nodes, list) or not nodes or (not isinstance(deselected, list)):
        raise ActivationError('policy-bound inventory is empty')
    observed = sorted({node['nodeid'] for node in nodes if isinstance(node, dict) and isinstance(node.get('nodeid'), str)})
    expected = sorted(selected)
    if observed != sorted({nodeid for nodeid in complete if isinstance(nodeid, str)}):
        raise ActivationError('policy-bound inventory was post-filtered')
    if inventory_document.get('collection_sha256') != test_lanes.nodeid_digest([node['nodeid'] for node in nodes]):
        raise ActivationError('policy-bound inventory digest is stale')
    return expected

def _partition_arguments(selection: dict[str, Any]) -> tuple[str, ...]:
    if not selection.get('identity_verified') or selection.get('run_all_extended') is True:
        return ('-q',)
    flags: list[str] = []
    if selection.get('run_validator_corpus'):
        flags.append('(extended_regression and validator_corpus)')
    if selection.get('run_container_image'):
        flags.append('(extended_regression and container_image)')
    routine = '(not extended_regression)'
    expression = ' or '.join([routine, *flags])
    return ('-q', '-m', expression)

def _event_identity(args: argparse.Namespace) -> tuple[str, str]:
    event = _read_json(args.event_file, 'GitHub event')
    pairs = test_lanes._event_pairs(event)
    if args.event_name == 'pull_request':
        pull = event.get('pull_request')
        base = pull.get('base', {}).get('sha') if isinstance(pull, dict) else None
        head = pull.get('head', {}).get('sha') if isinstance(pull, dict) else None
    elif args.event_name == 'merge_group':
        group = event.get('merge_group')
        base = group.get('base_sha') if isinstance(group, dict) else None
        head = group.get('head_sha') if isinstance(group, dict) else None
    elif args.event_name == 'push':
        base, head = ('<before>', event.get('after'))
    else:
        base, head = (None, None)
    if not (isinstance(base, str) and isinstance(head, str) and ((base, head) in pairs)):
        raise ActivationError('GitHub event has missing, ambiguous or unavailable identity')
    return (base, head)

def _plan(args: argparse.Namespace) -> dict[str, Any]:
    allocation = _profile(args)
    selection_repository = Path(args.source_repo).resolve()
    selection = _read_json(args.selection, 'accepted selection')
    selection_candidate = selection.get('candidate')
    if not isinstance(selection_candidate, dict):
        raise ActivationError('selection has no candidate identity')
    try:
        actual_source = test_lanes.candidate_identity(selection_repository)
    except Exception as error:
        raise ActivationError(f'source identity is unavailable: {error}') from error
    if actual_source != selection_candidate:
        raise ActivationError('selection source revision or tree drifted')
    event_file = Path(args.event_file)
    if _sha256_file(event_file) != selection.get('event_sha256'):
        raise ActivationError('selection event digest is stale')
    event = _read_json(event_file, 'GitHub event')
    if test_lanes._event_pairs(event) != {(selection.get('base'), selection.get('head'))} or args.event_sha != selection.get('head'):
        raise ActivationError('selection event pair is ambiguous or stale')
    checkout_repository = Path(args.repo).resolve()
    tested_identity = test_lanes.candidate_identity(checkout_repository)
    if tested_identity['commit'] != args.checkout_sha:
        raise ActivationError('tested checkout commit disagrees with the checked-out tree')
    if args.event_name != 'pull_request':
        ancestry = subprocess.run(['git', '-C', str(checkout_repository), 'merge-base', '--is-ancestor', str(selection.get('head')), tested_identity['commit']], capture_output=True, check=False)
        if ancestry.returncode != 0:
            raise ActivationError('non-PR tested checkout is not a descendant of source head')
    lane_inventory = test_lanes.inventory(checkout_repository, _inputs(args, checkout_repository) / 'activation-inventory.json')
    if selection.get('policy_digest') != lane_inventory['policy_digest']:
        raise ActivationError('selection policy digest differs from tested checkout')
    policy_digest = lane_inventory['policy_digest']
    selected = validate_envelope(lane_inventory, selection, args.event_name)
    pytest_args = _partition_arguments(selection)
    partition_inventory = partition.collect_inventory(checkout_repository, pytest_args)
    partition_selected = {entry['nodeid'] for entry in partition_inventory['selected']}
    partition_deselected = {entry['nodeid'] for entry in partition_inventory['deselected']}
    if partition_selected != set(selected):
        raise ActivationError('fresh partition collection is not the accepted lane envelope')
    full_ids = {node['nodeid'] for node in lane_inventory['nodes']}
    if partition_deselected != full_ids - set(selected):
        raise ActivationError('partition collection lost the accepted lane complement')
    return _seal_plan(args, checkout_repository, partition_inventory, lane_inventory, selection)

def _seal_plan(args, checkout_repository, partition_inventory, lane_inventory, selection, *, full=False):
    allocation = _profile(args)
    policy_digest = lane_inventory['policy_digest']
    pytest_args = tuple(partition_inventory['args'])
    inputs = _inputs(args, checkout_repository)
    _write_json(inputs / 'activation-inventory.json', lane_inventory)
    lock_path = checkout_repository / 'uv.lock'
    timing_records = timing_history.scheduling_record(timing_history.declared(checkout_repository), partition_inventory,
        {'checkout_sha': args.checkout_sha, 'dependency_lock_sha256': _sha256_file(lock_path),
         **partition_inventory['binding']}, runner_class='hosted')
    timings_path = inputs / 'activation-timings.json'
    _write_json(timings_path, timing_records)
    assignments_path = inputs / 'activation-assignments.json'
    assignments_path.write_bytes((checkout_repository / 'scripts/ci_evidence/groups.json').read_bytes())
    plan = partition.build_plan(inventory=partition_inventory, timings_path=timings_path,
        groups_path=inputs / 'activation-assignments.json', workers=allocation['workers'] if allocation else 4,
        profile=allocation['name'] if allocation else None, checkout_sha=args.checkout_sha, dependency_lock_path=lock_path)
    errors = partition.validate_plan(plan=plan, inventory=partition_inventory, groups_path=inputs / 'activation-assignments.json', checkout_sha=args.checkout_sha, dependency_lock_path=lock_path, timings_path=timings_path)
    if errors:
        raise ActivationError('active plan refused: ' + '; '.join(errors))
    output_dir = Path(args.output).resolve()
    if output_dir.exists():
        raise ActivationError('plan output already exists')
    output_dir.mkdir(parents=True)
    binding = {'schema': BINDING_SCHEMA, 'checkout_sha': args.checkout_sha, 'source_head': args.source_head, 'event_sha': args.event_sha, 'event_name': args.event_name, 'workflow': args.workflow, 'run_id': args.run_id, 'run_attempt': args.run_attempt, 'policy_sha256': policy_digest, 'selection_sha256': _sha256_file(Path(args.selection)), 'event_sha256': selection.get('event_sha256'), 'inventory_sha256': _sha256_file(inputs / 'activation-inventory.json'), 'deselected_sha256': partition._sha256(sorted((node['nodeid'] for node in partition_inventory['deselected']))), 'pytest_args_sha256': _sha256_bytes(json.dumps(list(pytest_args), sort_keys=True).encode('utf-8'))}
    if allocation:
        from scripts.ci_evidence.parallel_gate import source_identity
        binding['source'] = source_identity(checkout_repository)
    if full:
        binding['full'] = True
    (output_dir / 'groups.json').write_bytes(assignments_path.read_bytes())
    (output_dir / 'timings.json').write_bytes(timings_path.read_bytes())
    _write_json(output_dir / 'activation-binding.json', binding)
    _write_json(output_dir / 'inventory.json', lane_inventory)
    _write_json(output_dir / 'plan.json', plan)
    _write_json(output_dir / 'selection.json', selection)
    return plan

def _plan_and_assignment(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any], list[str], int]:
    plan = run_partition._load_plan(args.plan)
    _profile(args, plan)
    if plan.get('schema_version') != partition.SCHEMA_VERSION:
        raise ActivationError('active plan schema is foreign')
    binding = _read_json(Path(args.plan).resolve().parent / 'activation-binding.json', 'activation binding')
    if binding.get('schema') != BINDING_SCHEMA:
        raise ActivationError('activation binding is foreign')
    try:
        collection_root = Path(args.plan).resolve().parent
        fresh = partition.collect_inventory(Path(args.repo), tuple(plan['inventory']['args']))
        errors = partition.validate_plan(plan=plan, inventory=fresh,
            groups_path=collection_root / 'groups.json', checkout_sha=args.checkout_sha,
            dependency_lock_path=Path(args.repo) / 'uv.lock', timings_path=collection_root / 'timings.json')
        if errors:
            raise ActivationError('; '.join(errors))
    except Exception as error:
        raise ActivationError(f'partition assignment is stale: {error}') from error
    partition_index = int(args.partition_index)
    entry = next((entry for entry in plan['partitions'] if entry['index'] == partition_index), None)
    if entry is None or not entry.get('nodeids'):
        raise ActivationError('the assigned active partition is empty')
    assignment = [str(nodeid) for nodeid in entry['nodeids']]
    if len(set(assignment)) != len(assignment):
        raise ActivationError('the assigned active partition repeats a node id')
    return (plan, binding, assignment, partition_index)


def _full_plan(args):
    """Push and uncertain routes collect every test on the declared tested tree."""
    allocation = _profile(args)
    if allocation is None:
        raise ActivationError('complete hosted planning requires an explicit profile')
    repo = Path(args.repo).resolve()
    if test_lanes.candidate_identity(repo)['commit'] != args.checkout_sha:
        raise ActivationError('complete plan checkout drift')
    inputs = Path(args.output).resolve().parent / 'full-inputs'
    inputs.mkdir(parents=True, exist_ok=False)
    lane_inventory = test_lanes.inventory(repo, inputs / 'inventory.json')
    # Exercise the original selector's fail-closed channel without changing it.
    args.selection = inputs / 'selection.json'
    selection = test_lanes.select(repo, Path(args.event_file), '<unavailable>',
        '<unavailable>', args.selection)
    selected = validate_envelope(lane_inventory, selection, args.event_name, full=True)
    fresh = partition.collect_inventory(repo, ('-q',))
    if fresh['deselected'] or {e['nodeid'] for e in fresh['selected']} != set(selected):
        raise ActivationError('complete route lost full inventory')
    # The shared writer binds the independently collected lane document too.
    return _seal_plan(args, repo, fresh, lane_inventory, selection, full=True)

def _worker(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    plan, activation_binding, assignment, partition_index = _plan_and_assignment(args)
    if args.checkout_sha != activation_binding['checkout_sha'] or args.source_head != activation_binding['source_head'] or args.event_sha != activation_binding['event_sha'] or (args.workflow != activation_binding['workflow']) or (args.run_id != activation_binding['run_id']) or (str(args.run_attempt) != str(activation_binding['run_attempt'])):
        raise ActivationError('worker identity disagrees with activation binding')
    output = Path(args.output).resolve()
    if output.exists():
        raise ActivationError('worker output already exists')
    output.mkdir()
    lane_results = output / 'lane-results.json'
    junit_path = output / 'lane-junit.xml'
    pytest_args = ['-o', 'addopts=', '-p', 'scripts.ci_evidence.test_lanes', '--test-lanes-results', str(lane_results), '--junitxml', str(junit_path), *assignment]
    command = [sys.executable, str(repo / 'scripts/ci_evidence/record_serial.py')]
    options = (('--record-dir', output / 'record'), ('--repo', repo), ('--checkout-sha', args.checkout_sha), ('--source-head', args.source_head), ('--event-sha', args.event_sha), ('--workflow', args.workflow), ('--run-id', args.run_id), ('--attempt', args.run_attempt), ('--job-id', args.job_id), ('--runner', args.runner), ('--dependency-lock', repo / 'uv.lock'), ('--run-input', f'partition={partition_index}'), ('--run-input', f'assignment_sha256={run_partition._canonical_sha256(assignment)}'), ('--timeout-seconds', args.timeout_seconds))
    command.extend((flag for pair in options for flag in (pair[0], str(pair[1]))))
    if getattr(args, 'profile', None):
        from scripts.ci_evidence.parallel_gate import source_identity
        if source_identity(repo) != activation_binding['source']:
            raise ActivationError('worker source differs from frozen collection')
        command.extend(('--run-input', 'source_sha256='+activation_binding['source']['sha256']))
    command.extend(('--', *pytest_args))
    from scripts.ci_evidence.parallel_gate import run_owned
    allocation = _profile(args, plan)
    process = run_owned(command, repo, output, args.timeout_seconds,
        [entry for entry in plan['inventory']['selected'] if entry['nodeid'] in set(assignment)],
        cpus_per_vm=allocation['cpus_per_vm'] if allocation else 1)
    if allocation:
        _write_json(output / 'record/observed.json', {'exit_code': process.returncode,
            'source_before': activation_binding['source'], 'source_after': source_identity(repo)})
    record_path = output / 'record/packet.json'
    result = {'schema': WORKER_SCHEMA, 'partition_index': partition_index, 'assignment': assignment, 'identity': {'repository': str(repo), 'checkout_sha': args.checkout_sha, 'source_head': args.source_head, 'event_sha': args.event_sha, 'workflow': args.workflow, 'run_id': args.run_id, 'run_attempt': args.run_attempt, 'runner': args.runner, 'job_id': args.job_id}, 'process': {'observed_exit_code': process.returncode, 'observed_pid': process.pid}, 'trusted_job_conclusion': 'success' if process.returncode == 0 else 'failure', 'evidence_sha256': {'record': _sha256_file(record_path) if record_path.is_file() else None, 'lane_results': _sha256_file(lane_results) if lane_results.is_file() else None, 'junit': _sha256_file(junit_path) if junit_path.is_file() else None}, 'terminal_state': 'missing', 'reasons': [process.stdout[-1000:] + process.stderr[-1000:]] if process.returncode else []}
    if record_path.is_file():
        try:
            packet = run_partition._load_packet(output / 'record')
            result['terminal_state'] = packet['terminal']['state']
        except (run_partition.Refusal, KeyError, OSError) as error:
            result['reasons'].append(f'record unreadable: {error}')
    _write_json(output / 'result.json', result)
    return process.returncode

def _validate_worker(plan: dict[str, Any], args: argparse.Namespace, worker_index: int, assignment: list[str], activation_binding: dict[str, Any], selection: dict[str, Any], lane_inventory: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    reasons: list[str] = []
    label = f'worker {worker_index}'

    def fail(message: str) -> None:
        reasons.append(f'{label} {message}')
    worker_root = Path(args.work_root).resolve() / f'worker-{worker_index}'
    result_path = worker_root / 'result.json'
    record_root = worker_root / 'record'
    lane_path = worker_root / 'lane-results.json'
    if not result_path.is_file():
        return ({'worker': None}, [f'{label} result is missing'])
    try:
        result = _read_json(result_path, f'{label} result')
        partition_index = plan['partitions'][worker_index].get('index')
        expected_assignment = plan['partitions'][worker_index].get('nodeids')
        if result.get('assignment') != assignment or not assignment:
            fail('assignment is not the exact expected partition')
        if result.get('partition_index') != partition_index:
            fail('partition identity is mislabeled')
        if result.get('trusted_job_conclusion') != 'success':
            fail('trusted job conclusion is not success')
        identity = result.get('identity')
        expected_identity = {'repository': str(Path(args.repo).resolve()), 'checkout_sha': activation_binding['checkout_sha'], 'source_head': activation_binding['source_head'], 'event_sha': activation_binding['event_sha'], 'workflow': activation_binding['workflow'], 'run_id': activation_binding['run_id'], 'run_attempt': activation_binding['run_attempt'], 'runner': identity.get('runner') if isinstance(identity, dict) else None, 'job_id': f'worker-{worker_index}'}
        if not isinstance(identity, dict) or set(identity) != set(expected_identity):
            fail('identity packet is incomplete')
        else:
            for key, expected in expected_identity.items():
                if identity.get(key) != expected:
                    fail(f'identity disagrees on {key}')
        validation_args = types.SimpleNamespace(repository=identity.get('repository') if isinstance(identity, dict) else None, checkout_sha=activation_binding['checkout_sha'], source_head=activation_binding['source_head'], event_sha=activation_binding['event_sha'], workflow=activation_binding['workflow'], run_id=activation_binding['run_id'], attempt=str(activation_binding['run_attempt']), job_id=f'worker-{worker_index}', runner=identity.get('runner') if isinstance(identity, dict) else None, dependency_lock=Path(args.repo) / 'uv.lock', partition_index=partition_index, pytest_arg=['-o', 'addopts=', '-p', 'scripts.ci_evidence.test_lanes', '--test-lanes-results', str(lane_path), '--junitxml', str(worker_root / 'lane-junit.xml')])
        ownership = _read_json(worker_root / 'ownership.json', 'worker ownership')
        if (ownership['watcher_pid'] != result['process'].get('observed_pid')
                or ownership['remaining'] or ownership['reason'] != 'completed'
                or ownership['test_tmpdir_removed'] is not True or ownership['test_tmpdir_error']
                or ownership['test_tmpdir'] != _read_json(worker_root / 'launch.json', 'worker launch')['test_tmpdir']
                or len(ownership['cpus']) != (_profile(args, plan) or {'cpus_per_vm': 1})['cpus_per_vm']
                or ownership['reader_path'] != str(Path(args.repo).resolve() / 'scripts/ci_evidence/parallel_gate.py')):
            fail('independent ownership or resource evidence refused')
        packet = run_partition._load_packet(record_root)
        _, rows, _, _, _ = run_partition._events_binding(record_root, packet, label)
        run_partition._check_rows(rows)
        collection_ids, observed_session = run_partition._collection_facts(rows)
        run_partition._check_session_rows(packet, rows, observed_session, label)
        run_partition._check_assignment_rows(rows, collection_ids, assignment)
        run_partition._check_identity(packet, validation_args, partition_index, assignment)
        run_partition._check_process(packet, result['process'].get('observed_exit_code'))
        state, _ = run_partition._derive_terminal(rows, collection_ids, observed_session, assignment, packet)
        run_partition._check_summary(packet, state, rows, collection_ids, observed_session)
        run_partition._check_seal(packet)
        by_node = run_partition._by_node(rows)
        entries = {entry['nodeid']: entry for entry in plan['inventory']['selected']}
        run_partition._check_policy(entries, by_node, assignment)
        if state != 'complete':
            fail('terminal state is not complete')
        lane_results = _read_json(lane_path, f'{label} lane results')
        lane_nodes = [node for node in lane_inventory['nodes'] if node['nodeid'] in set(assignment)]
        lane_reasons: list[str] = []
        outcomes = test_lanes._result_outcomes(lane_nodes, lane_results.get('phases', []), lane_reasons)
        reasons.extend(lane_reasons)
        if set(lane_results.get('collected_nodeids', [])) != set(assignment):
            fail('lane collection is not exactly the assignment')
        if lane_results.get('candidate', {}).get('commit') != activation_binding['checkout_sha']:
            fail('lane checkout identity disagrees')
        if lane_results.get('candidate', {}).get('tree') != lane_inventory.get('candidate', {}).get('tree'):
            fail('lane tree identity disagrees')
        if lane_results.get('policy_digest') != selection.get('policy_digest'):
            fail('lane policy digest is stale')
        if lane_results.get('workflow') != {'run_id': activation_binding['run_id'], 'run_attempt': activation_binding['run_attempt']}:
            fail('lane workflow identity disagrees')
        raw_by_node = run_partition._by_node(rows)
        for nodeid in assignment:
            for phase in ('setup', 'call', 'teardown'):
                raw = raw_by_node.get(nodeid, {}).get(phase)
                lane = next((_phase for _phase in lane_results.get('phases', []) if _phase.get('nodeid') == nodeid and _phase.get('phase') == phase), None)
                if ((raw is None) != (lane is None) or
                        (raw is not None and lane is not None and
                         (raw.get('outcome') != lane.get('outcome') or raw.get('wasxfail') != lane.get('wasxfail')))):
                    fail(f'raw/lane disagreement for {nodeid}/{phase}')
    except (run_partition.Refusal, ActivationError, KeyError, OSError, TypeError, ValueError) as error:
        reasons.append(f'{label} record/lane evidence refused: {error}')
    return (result, reasons)

def _aggregate(args: argparse.Namespace) -> dict[str, Any]:
    allocation = _profile(args)
    expected_workers = allocation['workers'] if allocation else 4
    if type(args.workers) is not int or args.workers != expected_workers:
        raise ActivationError('active aggregate must use exactly the declared profile workers')
    repo = Path(args.repo).resolve()
    plan_path = Path(args.plan).resolve()
    collection_root = plan_path.parent
    plan = run_partition._load_plan(plan_path)
    _profile(args, plan)
    if plan.get('schema_version') != partition.SCHEMA_VERSION or plan.get('workers') != args.workers:
        raise ActivationError('active aggregate plan schema is foreign')
    binding = _read_json(collection_root / 'activation-binding.json', 'activation binding')
    work_root = Path(args.work_root).resolve()
    selection = _read_json(collection_root / 'selection.json', 'selection')
    lane_inventory = _read_json(collection_root / 'inventory.json', 'inventory')
    selected = validate_envelope(lane_inventory, selection, binding.get('event_name'), full=binding.get('full') is True)
    fresh_inventory = partition.collect_inventory(repo, tuple(plan['inventory']['args']))
    errors = partition.validate_plan(plan=plan, inventory=fresh_inventory,
        groups_path=collection_root / 'groups.json', checkout_sha=binding['checkout_sha'],
        dependency_lock_path=repo / 'uv.lock', timings_path=collection_root / 'timings.json')
    if errors:
        raise ActivationError('aggregate plan refused: ' + '; '.join(errors))
    fresh_selected = {entry['nodeid'] for entry in fresh_inventory['selected']}
    fresh_deselected = {entry['nodeid'] for entry in fresh_inventory['deselected']}
    all_inventory_ids = {node['nodeid'] for node in lane_inventory['nodes']}
    if fresh_selected != set(selected) or fresh_deselected != all_inventory_ids - set(selected):
        raise ActivationError('fresh aggregate inventory differs from the exact selected envelope')
    if any((len(entry.get('nodeids', [])) == 0 for entry in plan['partitions'])):
        raise ActivationError('the active four-worker plan has an empty partition')
    if len(plan['partitions']) != args.workers or {entry.get('index', -1) for entry in plan['partitions']} != set(range(args.workers)):
        raise ActivationError('active aggregate does not schedule all declared workers')
    assignments = {entry['index']: list(entry['nodeids']) for entry in plan['partitions']}
    planned_ids = {nodeid for assigned in assignments.values() for nodeid in assigned}
    if planned_ids != set(selected):
        raise ActivationError('planned assignments are not the exact selected envelope')
    reasons: list[str] = []
    worker_results: list[dict[str, Any]] = []
    observed_ids: set[str] = set()
    for worker_index in range(args.workers):
        result, worker_reasons = _validate_worker(plan, args, worker_index, assignments[worker_index], binding, selection, lane_inventory)
        reasons.extend(worker_reasons)
        if result and result.get('assignment'):
            observed_ids.update(result['assignment'])
        worker_results.append({'index': worker_index, 'assignment': assignments[worker_index], 'record_sha256': (result or {}).get('evidence_sha256', {}).get('record'), 'trusted_job_conclusion': (result or {}).get('trusted_job_conclusion'), 'terminal_state': (result or {}).get('terminal_state')})
    if observed_ids != set(selected):
        reasons.append('observed worker assignments do not equal the complete selected envelope')
    report = {'schema': AGGREGATE_SCHEMA, 'verdict': 'PASS' if not reasons else 'FAIL', 'reasons': reasons, 'selected_nodeids': sorted(observed_ids), 'selected_envelope': sorted(selected), 'worker_records': worker_results}
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    _write_json(output, report)
    if reasons:
        raise ActivationError('active aggregate refused: ' + '; '.join(reasons))
    return report

def _event(args: argparse.Namespace) -> dict[str, Any]:
    try:
        base, head = _event_identity(args)
        reasons = []
    except ActivationError as error:
        base = head = '<unavailable>'
        reasons = [str(error)]
    repository = Path(args.repo).resolve()
    policy, policy_digest = _accepted_policy_identity(repository)
    payload = {'schema': EVENT_SCHEMA, 'event_name': args.event_name, 'base': base, 'head': head, 'policy_digest': policy_digest, 'policy_sha256': _sha256_file(repository / 'scripts/ci_evidence/test-lanes.json'), 'identity_available': not reasons, 'identity_refusal': reasons}
    _write_json(args.output, payload)
    return payload

def _route(args: argparse.Namespace) -> int:
    started = time.monotonic()
    repository = Path(args.repo_root).resolve()
    report_path = Path(args.report).resolve()
    from scripts.ci_evidence import planning_only
    report: dict[str, Any] = {'schema': EVENT_SCHEMA, 'route': 'full_pytest', 'verdict': 'pass', 'reason': 'unambiguous active runtime identity was unavailable', 'event_name': args.event_name, 'changed_paths': [], 'changed_paths_status': 'unavailable', 'checkout_input': args.checked_out, 'identity_available': False}
    try:
        identity, paths = planning_only._changed_paths_for_event(args.event_name, args.event_file, repository, args.checked_out)
    except Exception as error:
        report['reason'] = str(error)
        report['duration_seconds'] = time.monotonic() - started
        planning_only._write_report(report, report_path)
        return 0
    report['identity_available'] = True
    if planning_only._classify(paths, 'specs'):
        try:
            report.update(planning_only._planning_check(repo_root=repository, identity=identity, paths=paths))
        except Exception as error:
            report['route'] = 'planning_checks'
            report['verdict'] = 'fail'
            report['reason'] = f'planning validation refused: {error}'
            report['duration_seconds'] = time.monotonic() - started
            planning_only._write_report(report, report_path)
            return 2
        else:
            report['route'] = 'planning_checks'
            report['verdict'] = 'pass'
    else:
        report['route'] = 'active'
        report['reason'] = 'exact active runtime path'
        report.update({'base_commit': identity['base'], 'source_commit': identity['source'], 'tested_commit': identity['tested'], 'checked_commit': identity['checked_out'], 'checked_tree': identity['checked_tree'], 'changed_paths': sorted(paths), 'changed_paths_status': 'available'})
    report['duration_seconds'] = time.monotonic() - started
    planning_only._write_report(report, report_path)
    return 0

def _fallback(args: argparse.Namespace) -> int:
    repository = Path(args.repo).resolve()
    route = _read_json(args.route_report, 'route report')
    if route.get('route') != 'full_pytest' or route.get('verdict') != 'pass':
        raise ActivationError('full fallback requires a truthful passing route report')
    output_dir = Path(args.output_dir).resolve()
    if output_dir.exists():
        raise ActivationError('full-fallback output already exists')
    output_dir.mkdir(parents=True)
    started = time.monotonic()
    try:
        checkout = subprocess.check_output(['git', '-C', str(repository), 'rev-parse', 'HEAD'], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        checkout = 'unavailable'
    try:
        process = subprocess.run(['uv', 'run', 'pytest', '-q'], cwd=repository, capture_output=True, text=True, check=False)
        exit_code, stdout, stderr = (process.returncode, process.stdout, process.stderr)
    except OSError as error:
        exit_code, stdout, stderr = (127, '', str(error))
    (output_dir / 'output.txt').write_text(stdout, encoding='utf-8')
    (output_dir / 'error.txt').write_text(stderr, encoding='utf-8')
    _write_json(output_dir / 'report.json', {'schema': FALLBACK_SCHEMA, 'route': 'full_pytest', 'verdict': 'pass' if exit_code == 0 else 'fail', 'reason': route.get('reason'), 'event_name': route.get('event_name'), 'identity_available': False, 'checkout_sha': checkout, 'source_head': None, 'event_sha': None, 'exit_code': exit_code, 'execution_count': 1, 'child_streams': 'captured-and-restored', 'output_sha256': _sha256_file(output_dir / 'output.txt'), 'error_sha256': _sha256_file(output_dir / 'error.txt'), 'duration_seconds': time.monotonic() - started})
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    return exit_code

def _add_arguments(parser: argparse.ArgumentParser, arguments: dict[str, dict[str, Any]]) -> None:
    for flag, options in arguments.items():
        parser.add_argument(flag, **options)

def check_dependencies(event: str, route: str, conclusions: dict[str, str]) -> None:
    """FR-003: every required native job must actually succeed on this event."""
    if event not in ('pull_request', 'merge_group', 'push') or route not in ('active', 'full_pytest', 'planning_checks'):
        raise ActivationError('unknown event or route cannot supply required success')
    required = ['route']
    if event == 'push' or route == 'full_pytest':
        required.extend(('collect', 'full'))
    elif route == 'active':
        required.extend(('collect', 'worker'))
    for name in required:
        if conclusions.get(name) != 'success':
            raise ActivationError(f'required dependency {name} was {conclusions.get(name, "missing")}')

def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    path_required = {'type': Path, 'required': True}
    required = {'required': True}
    arguments = {'prepare': {'--base': path_required, '--correctness': path_required, '--output': path_required}, 'comparison': {'--repo': path_required, '--correctness': path_required, '--receipt': path_required, '--source-commit': required, '--output': path_required}, 'event': {'--event-file': path_required, '--event-name': required, '--repo': {'type': Path, 'default': Path('.')}, '--output': path_required}, 'route': {'--event-file': path_required, '--event-name': required, '--repo-root': {'type': Path, 'default': Path('.')}, '--checked-out': required, '--report': required}, 'fallback': {'--repo': {'type': Path, 'default': Path('.')}, '--route-report': path_required, '--output-dir': path_required}, 'select': {'--repo': path_required, '--event-json': path_required, '--base': required, '--head': required, '--output': path_required}, 'plan': {'--repo': path_required, '--selection': path_required, '--checkout-sha': required, '--source-repo': path_required, '--source-head': required, '--event-sha': required, '--event-name': required, '--event-file': path_required, '--workflow': {'default': 'test'}, '--run-id': required, '--run-attempt': {'type': int, 'required': True}, '--output': path_required}, 'worker': {'--plan': path_required, '--partition-index': {'type': int, 'required': True}, '--repo': path_required, '--checkout-sha': required, '--source-head': required, '--event-sha': required, '--workflow': required, '--run-id': required, '--run-attempt': {'type': int, 'required': True}, '--job-id': required, '--runner': required, '--timeout-seconds': {'type': float, 'default': 1800.0}, '--output': path_required}, 'aggregate': {'--plan': path_required, '--workers': {'type': int, 'default': 4}, '--repo': path_required, '--work-root': path_required, '--output': path_required}}
    arguments['full-plan'] = {key: value for key, value in arguments['plan'].items()
        if key not in ('--selection', '--source-repo')}
    for name, command_arguments in arguments.items():
        if name in ('plan', 'full-plan', 'worker', 'aggregate'):
            command_arguments['--profile'] = {'choices': [execution_profiles.HOSTED]}
        _add_arguments(commands.add_parser(name), command_arguments)
    dependency_parser = commands.add_parser('dependencies')
    for flag in ('event-name', 'route', 'route-conclusion', 'collect-conclusion', 'worker-conclusion', 'full-conclusion'):
        dependency_parser.add_argument('--' + flag, required=True)
    return parser

def main(argv: Sequence[str] | None=None) -> int:
    args = _parser().parse_args(argv)
    if args.command == 'dependencies':
        check_dependencies(args.event_name, args.route, {name: getattr(args, name + '_conclusion') for name in ('route', 'collect', 'worker', 'full')})
        return 0
    if args.command == 'prepare':
        prepare(args.base, args.correctness, args.output)
        return 0
    if args.command == 'comparison':
        prepare_comparison(
            args.repo, args.correctness, args.receipt, args.source_commit, args.output
        )
        return 0
    if args.command == 'event':
        _event(args)
        return 0
    if args.command == 'route':
        return _route(args)
    if args.command == 'fallback':
        return _fallback(args)
    if args.command == 'select':
        _read_json(args.event_json, 'selection event')
        test_lanes.select(args.repo, args.event_json, args.base, args.head, args.output)
        return 0
    if args.command == 'plan':
        _plan(args)
        return 0
    if args.command == 'full-plan':
        _full_plan(args)
        return 0
    if args.command == 'worker':
        return _worker(args)
    if args.command == 'aggregate':
        _aggregate(args)
        return 0
    raise ActivationError(f'unknown command {args.command!r}')
if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except ActivationError as error:
        print(error, file=sys.stderr)
        raise SystemExit(2) from error
