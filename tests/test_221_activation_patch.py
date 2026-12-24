from __future__ import annotations
import json
import os
import runpy
import shutil
import sys
import subprocess
import types
from copy import deepcopy
from pathlib import Path
from typing import Any
import pytest
import yaml
from scripts.ci_evidence import prepare_activation
from scripts.ci_evidence import test_lanes
REPO_ROOT = Path(__file__).resolve().parents[1]
POLICY = REPO_ROOT / 'scripts/ci_evidence/test-lanes.json'
SERIAL_WORKFLOW = REPO_ROOT / 'tests/fixtures/233_serial_workflow.yml'
SERIAL_WORKFLOW_SHA256 = '77bc6948cf1b2854ad5cbe5fa62231f3951051580685caa84b2b24de415e5314'
WORKFLOW = SERIAL_WORKFLOW
TEMPLATE = REPO_ROOT / 'docs/ci/activation-template.yml'
# A hosted partition once sat for 40 minutes in a test built on this fixture
# (run 44763700268). What blocked was not established; these were its unbounded waits.
UV_LOCK_TIMEOUT_S = 120
GIT_TIMEOUT_S = 60
# Literal pre-237 activation fixture; FR-003 successor assertions live in test_237.
LEGACY_TEMPLATE = r"""# Inert reviewed candidate workflow.  This file is not an activated workflow.
name: test

x-checkout: &checkout
  uses: actions/checkout@v4
  with:
    ref: ${{ github.sha }}
    fetch-depth: 0
x-upload-common: &upload-common
  retention-days: 7
  if-no-files-found: error
x-actions:
  setup-uv: &setup-uv astral-sh/setup-uv@v5
  upload: &upload actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02
  download: &download actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093
x-conditions:
  active: &active >-
    always() && needs.route.outputs.route == 'active' &&
    (github.event_name == 'pull_request' || github.event_name == 'merge_group')
  pr-native-active: &pr-native-active >-
    needs.route.outputs.route == 'active' &&
    (github.event_name == 'pull_request' || github.event_name == 'merge_group')

on:
  pull_request:
  merge_group:
  push:
    branches: [ergane-buildout, main]

permissions:
  contents: read
  actions: write

jobs:
  route:
    if: always()
    runs-on: ubuntu-latest
    timeout-minutes: 60
    outputs:
      base: ${{ steps.source-head.outputs.base }}
      head: ${{ steps.source-head.outputs.head }}
      route: ${{ steps.route.outputs.route }}
    steps:
      - id: checkout
        <<: *checkout
      - id: source-head
        run: |
          echo "base=$(jq -r '.pull_request.base.sha // .merge_group.base_sha // .after // "<unavailable>"' "${{ github.event_path }}")" >> "$GITHUB_OUTPUT"
          echo "head=$(jq -r '.pull_request.head.sha // .merge_group.head_sha // .after // "<unavailable>"' "${{ github.event_path }}")" >> "$GITHUB_OUTPUT"
      - uses: *setup-uv
      - run: uv sync --locked
      - id: route
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation route
          --event-name ${{ github.event_name }}
          --event-file ${{ github.event_path }}
          --repo-root .
          --checked-out '${{ steps.checkout.outputs.commit }}'
          --report planning-only-route.json
          && echo "route=$(jq -r '.route' planning-only-route.json)" >> "$GITHUB_OUTPUT"
      - id: upload-route-report
        if: always()
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-230-route-${{ github.run_id }}-${{ github.run_attempt }}-${{ github.job }}
          path: planning-only-route.json

  test:
    if: always()
    needs: [route, collect, worker]
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - id: checkout
        <<: *checkout
      - uses: *setup-uv
      - run: uv sync --locked
      - id: download-route-report
        if: always()
        uses: actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093
        with:
          name: ergane-230-route-${{ github.run_id }}-${{ github.run_attempt }}-route
          path: .activation/route
      - id: route-preflight
        if: always()
        run: |
          set -euo pipefail
          case '${{ needs.route.result }}' in
            success) ;;
            *) echo "required route was ${{ needs.route.result }}"; exit 1 ;;
          esac
          actual_route="$(jq -r '.route' .activation/route/planning-only-route.json)"
          test "$actual_route" = '${{ needs.route.outputs.route }}'
          jq -e '.verdict == "pass"' .activation/route/planning-only-route.json >/dev/null
      - id: serial
        if: >-
          github.event_name == 'push' &&
          needs.route.outputs.route == 'full_pytest'
        env:
          SERIAL_REPOSITORY: ${{ github.workspace }}
          SERIAL_CHECKOUT_SHA: ${{ steps.checkout.outputs.commit }}
          SERIAL_SOURCE_HEAD: ${{ github.event.after }}
          SERIAL_EVENT_SHA: ${{ github.event.after }}
          SERIAL_RUNNER: ${{ runner.name || runner.os }}
        run: >-
          uv run python scripts/ci_evidence/record_serial.py
          --record-dir .activation/serial
          --repo "$SERIAL_REPOSITORY"
          --checkout-sha "$SERIAL_CHECKOUT_SHA"
          --source-head "$SERIAL_SOURCE_HEAD"
          --event-sha "$SERIAL_EVENT_SHA"
          --workflow test
          --run-id ${{ github.run_id }}
          --attempt ${{ github.run_attempt }}
          --job-id test
          --runner "$SERIAL_RUNNER"
          --dependency-lock uv.lock
          --run-input mode=protected-serial
          --timeout-seconds 3300
          -- -q
      - id: upload-serial
        if: >-
          always() && github.event_name == 'push' &&
          needs.route.outputs.route == 'full_pytest'
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-221-serial-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation/serial
      - id: fallback
        if: >-
          github.event_name != 'push' &&
          needs.route.outputs.route == 'full_pytest'
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation fallback
          --repo . --route-report .activation/route/planning-only-route.json
          --output-dir .activation/fallback
      - id: upload-fallback
        if: >-
          always() && github.event_name != 'push' &&
          needs.route.outputs.route == 'full_pytest'
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-221-fallback-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation/fallback
      - id: download-collection
        if: *pr-native-active
        uses: *download
        with:
          name: ergane-221-collection-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation
          merge-multiple: true
      - id: download-workers
        if: *pr-native-active
        uses: *download
        with:
          pattern: ergane-221-worker-${{ github.run_id }}-${{ github.run_attempt }}-*
          path: .activation/download
          merge-multiple: false
      - id: restore-workers
        if: *pr-native-active
        run: |
          set -euo pipefail
          mkdir -p .activation
          for partition in 0 1 2 3; do
            mv ".activation/download/ergane-221-worker-${{ github.run_id }}-${{ github.run_attempt }}-${partition}" ".activation/worker-${partition}"
          done
      - id: preflight
        if: >-
          github.event_name != 'push' &&
          needs.route.outputs.route == 'active'
        run: |
          set -euo pipefail
          for state in \
            '${{ needs.collect.result }}' \
            '${{ needs.worker.result }}'
          do
            case "$state" in
              success) ;;
              skipped|cancelled|missing|failure) echo "required dependency was $state"; exit 1 ;;
              *) echo "required dependency was $state"; exit 1 ;;
            esac
          done
      - id: aggregate
        if: >-
          github.event_name != 'push' &&
          needs.route.outputs.route == 'active'
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation aggregate
          --plan .activation/collection/plan.json
          --workers 4
          --repo .
          --work-root .activation
          --output .activation/aggregate.json
      - id: upload-aggregate
        if: >-
          always() &&
          needs.route.outputs.route == 'active' &&
          github.event_name != 'push'
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-221-aggregate-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation/aggregate.json

  collect:
    if: *active
    needs: [route]
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - id: checkout
        <<: *checkout
      - id: source-checkout
        if: github.event_name == 'pull_request'
        uses: actions/checkout@v4
        with:
          repository: ${{ github.repository }}
          ref: ${{ github.event.pull_request.head.sha }}
          path: .event-source
          fetch-depth: 0
      - id: source-checkout-merge-group
        if: github.event_name == 'merge_group'
        uses: actions/checkout@v4
        with:
          repository: ${{ github.repository }}
          ref: ${{ github.event.merge_group.head_sha }}
          path: .event-source
          fetch-depth: 0
      - uses: *setup-uv
      - run: uv sync --locked
      - id: event
        env:
          SOURCE_PATH: ${{ github.workspace }}/.event-source
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation event
          --event-file ${{ github.event_path }}
          --event-name ${{ github.event_name }}
          --repo "$SOURCE_PATH"
          --output .activation/event.json
      - id: select
        env:
          SOURCE_PATH: ${{ github.workspace }}/.event-source
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation select
          --repo "$SOURCE_PATH"
          --event-json .activation/event.json
          --base "${{ needs.route.outputs.base }}"
          --head "${{ needs.route.outputs.head }}"
          --output .activation/selection.json
      - id: plan
        env:
          SOURCE_PATH: ${{ github.workspace }}/.event-source
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation plan
          --repo .
          --selection .activation/selection.json
          --checkout-sha "${{ steps.checkout.outputs.commit }}"
          --source-repo "$SOURCE_PATH"
          --source-head "${{ needs.route.outputs.head }}"
          --event-sha "${{ needs.route.outputs.head }}"
          --event-name ${{ github.event_name }}
          --event-file .activation/event.json
          --workflow test
          --run-id ${{ github.run_id }}
          --run-attempt ${{ github.run_attempt }}
          --output .activation/collection
      - id: upload
        if: always()
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-221-collection-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation

  worker:
    if: >-
      github.event_name == 'pull_request' ||
      github.event_name == 'merge_group'
    needs: [collect]
    runs-on: ubuntu-latest
    timeout-minutes: 60
    strategy:
      fail-fast: false
      max-parallel: 4
      matrix:
        partition: [0, 1, 2, 3]
    name: worker-${{ matrix.partition }}
    steps:
      - id: checkout
        <<: *checkout
      - uses: *setup-uv
      - run: uv sync --locked
      - id: download-collection
        uses: *download
        with:
          name: ergane-221-collection-${{ github.run_id }}-${{ github.run_attempt }}
          path: .activation
          merge-multiple: true
      - id: test
        env:
          SOURCE_HEAD: ${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after }}
        run: >-
          uv run python -m scripts.ci_evidence.prepare_activation worker
          --plan .activation/collection/plan.json
          --partition-index ${{ matrix.partition }}
          --repo .
          --checkout-sha "${{ steps.checkout.outputs.commit }}"
          --source-head "$SOURCE_HEAD"
          --event-sha "$SOURCE_HEAD"
          --workflow test
          --run-id ${{ github.run_id }}
          --run-attempt ${{ github.run_attempt }}
          --job-id worker-${{ matrix.partition }}
          --runner "${{ runner.name || runner.os }}"
          --timeout-seconds 1800
          --output .activation/worker-${{ matrix.partition }}
      - id: upload
        if: always()
        uses: *upload
        with:
          <<: *upload-common
          name: ergane-221-worker-${{ github.run_id }}-${{ github.run_attempt }}-${{ matrix.partition }}
          path: .activation/worker-${{ matrix.partition }}
"""
CORRECTNESS_SCHEMA = 'ergane.ci-evidence.activation-proposal/1'

def _sha(path: Path) -> str:
    return prepare_activation._sha256_file(path)

def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(['git', '-C', str(root), *arguments], text=True, timeout=GIT_TIMEOUT_S).strip()

def _uv_lock(root: Path) -> None:
    """Lock the fixture project, which may need the network, without waiting on it forever."""
    def lock() -> None:
        subprocess.run(['uv', 'lock'], cwd=root, check=True, capture_output=True, text=True, timeout=UV_LOCK_TIMEOUT_S)
    try:
        lock()
    except subprocess.TimeoutExpired:
        lock()

def _step(steps: list[dict[str, Any]], step_id: str) -> dict[str, Any]:
    return next((step for step in steps if step.get('id') == step_id))

def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()

def _packet(**changes: object) -> dict[str, Any]:
    packet = {'schema': CORRECTNESS_SCHEMA, 'workflow_sha256': _sha(WORKFLOW), 'policy_sha256': _sha(POLICY), 'approval': {'status': 'approved', 'approved_by': 'Operator'}, 'correctness': {'status': 'proved', 'evidence_sha256': '0' * 64}, 'plausibility': {'status': 'demonstrated', 'evidence_sha256': '1' * 64}}
    packet.update(changes)
    return packet

def _activation_baseline(baseline: Path, source_root: Path = REPO_ROOT, *, template_text: str = LEGACY_TEMPLATE) -> Path:
    """Prepare an offline serial review, including from a generated active tree.

    Undo only the exact emitted test adapters in this disposable baseline. The
    real generator still reads and refuses the actual hashes/anchors it is given.
    """
    baseline.mkdir(parents=True)
    baseline.joinpath('.github/workflows').mkdir(parents=True)
    serial = source_root / 'tests/fixtures/233_serial_workflow.yml'
    assert _sha(serial) == SERIAL_WORKFLOW_SHA256, 'reviewed serial fixture hash drift'
    shutil.copyfile(serial, baseline / '.github/workflows/test.yml')
    baseline.joinpath('tests/fixtures').mkdir(parents=True)
    shutil.copyfile(serial, baseline / 'tests/fixtures/233_serial_workflow.yml')
    baseline.joinpath('docs/ci').mkdir(parents=True)
    (baseline / 'docs/ci/activation-template.yml').write_text(template_text, encoding='utf-8')
    shutil.copyfile(source_root / 'docs/ci/activation-policy.md', baseline / 'docs/ci/activation-policy.md')
    baseline.joinpath('scripts/ci_evidence').mkdir(parents=True)
    shutil.copyfile(source_root / 'scripts/ci_evidence/test-lanes.json', baseline / 'scripts/ci_evidence/test-lanes.json')
    shutil.copyfile(source_root / 'scripts/ci_evidence/test_lanes.py', baseline / 'scripts/ci_evidence/test_lanes.py')
    for relative in prepare_activation.POLICY_OWNER_PATHS:
        destination = baseline / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        source = (source_root / relative).read_text(encoding='utf-8')
        helper = '\n' + prepare_activation.POLICY_HELPER.strip() + '\n'
        if source.endswith(helper):
            source = source.removesuffix(helper)
            for marker in prepare_activation.POLICY_OWNERS[relative]:
                adapter = prepare_activation._active_policy_owner(marker, relative)
                assert source.count(adapter) == 1, f'generated owner adapter drift: {relative}'
                source = source.replace(adapter, marker, 1)
        destination.write_text(source, encoding='utf-8')
    return baseline

def _prepare(tmp_path: Path, packet: dict[str, Any] | None=None) -> Path:
    if packet is None:
        packet = _packet()
    baseline = _activation_baseline(tmp_path / 'activation-baseline')
    path = tmp_path / 'proposal.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(packet), encoding='utf-8')
    return prepare_activation.prepare(baseline, path, tmp_path / 'review')

def _apply_patch(root: Path, path: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(['git', '-C', str(root), 'apply', '-p0', '--verbose', str(path)], capture_output=True, text=True, check=False)

def _git_commit(root: Path, message: str) -> str:
    _git(root, 'init', '-q', '-b', 'main')
    _git(root, 'config', 'user.name', 'Activation Controls')
    _git(root, 'config', 'user.email', 'activation@example.invalid')
    _git(root, 'add', '-A')
    _git(root, 'commit', '-qm', message)
    return _git(root, 'rev-parse', 'HEAD')

def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')

def _arguments(command: str, values: dict[str, object]) -> list[str]:
    return [command, *(part for flag, value in values.items() for part in (flag, str(value)))]

def _prepare_policy(path: Path) -> dict[str, Any]:
    policy = json.loads(POLICY.read_text(encoding='utf-8'))
    policy['path_routing']['validator_corpus'].append('tests/test_validator_*.py')
    family_members = {'219-full-corpus-members': ['tests/test_219_validator_parity.py::test_full_corpus_member'], '218-full-profiler': ['tests/test_profile_1.py::test_profile_member_1'], '089-real-corpus': ['tests/test_validator_1.py::test_validator_member_1'], '102-real-corpus': ['tests/test_validator_0.py::test_validator_member_0_changed'], '133-real-corpus-parity': ['tests/test_validator_3.py::test_validator_member_3'], 'container-real-images': [f'tests/test_container_{index}.py::test_container_member_{index}' for index in range(4)]}
    for family in policy['families']:
        members = family_members.get(family['id'])
        if members:
            family['members'] = members
            family.pop('nodeid_prefix', None)
    policy['expected_live_skips']['tests/test_live.py::'] = {'reasons': ['live-merge smoke needs declared sample repo and gh authentication'], 'environment': 'This fixture deliberately omits live prerequisites.'}
    path.write_text(json.dumps(policy), encoding='utf-8')
    return policy

def _fixture_source(kind: str, index: int, markers: str='') -> str:
    return f'import pytest\n{markers}def test_{kind}_member_{index}(): assert True\n'

def _run_aggregate(review: Path, activation_repo: types.SimpleNamespace, *, remove: str | None=None) -> dict[str, Any]:
    arguments = _arguments('aggregate', {'--plan': review / 'pull_request-plan/plan.json', '--workers': 4, '--repo': activation_repo.fixtures['tested_root'], '--work-root': review, '--output': review / 'aggregate.json'})
    process = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.prepare_activation', *arguments], cwd=activation_repo.fixtures['tested_root'], capture_output=True, text=True, check=False)
    if remove == 'aggregate':
        (review / 'aggregate.json').unlink(missing_ok=True)
    return {'returncode': process.returncode, 'output': process.stdout + process.stderr}

def _rendered_command(command: str, *, root: Path, event_name: str, event_file: Path, sha: str, render_env: dict[str, str] | None=None) -> subprocess.CompletedProcess[str]:
    rendered = command
    for placeholder, value in (('${{ github.event_name }}', event_name), ('${{ github.event_path }}', event_file), ('${{ steps.checkout.outputs.commit }}', sha), ('${{ github.workspace }}', root), ('${{ github.repository }}', root), ('${{ github.run_id }}', 'run-1'), ('${{ github.run_attempt }}', '1')):
        rendered = rendered.replace(placeholder, str(value))
    environment = dict(os.environ)
    environment.update({'GITHUB_RUN_ID': 'run-1', 'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_OUTPUT': str(root / 'github-output.txt'), 'GITHUB_ENV': str(root / 'github-env.txt')})
    if render_env:
        environment.update({key: value.replace('${{ github.workspace }}', str(root)).replace('${{ steps.checkout.outputs.commit }}', sha).replace('${{ github.event.after }}', sha).replace('${{ runner.name || runner.os }}', 'local') for key, value in render_env.items()})
    return subprocess.run(rendered, cwd=root, shell=True, env=environment, capture_output=True, text=True, check=False)

def test_push_route_records_serial_producer(tmp_path: Path, activation_repo: types.SimpleNamespace) -> None:
    head = activation_repo.fixtures['head']
    event_file = tmp_path / 'push-event.json'
    event_file.write_text(json.dumps({'after': head}), encoding='utf-8')
    steps = yaml.safe_load(LEGACY_TEMPLATE)['jobs']['test']['steps']
    serial = _step(steps, 'serial')
    process = _rendered_command(serial['run'], root=activation_repo.fixtures['tested_root'], event_name='push', event_file=event_file, sha=head, render_env=serial['env'])
    assert process.returncode == 0, process.stdout + process.stderr
    packet = prepare_activation._read_json(activation_repo.fixtures['tested_root'] / '.activation/serial/packet.json', 'push serial packet')
    assert packet['identity']['checkout_sha'] == head
    assert packet['terminal']['state'] == 'complete'
    upload = _step(steps, 'upload-serial')
    assert upload['if'] == "always() && github.event_name == 'push' && needs.route.outputs.route == 'full_pytest'"
    assert upload['with']['path'] == '.activation/serial'
    assert upload['with']['if-no-files-found'] == 'error'

@pytest.fixture()
def activation_repo(tmp_path: Path) -> types.SimpleNamespace:
    root = tmp_path / 'activation-repository'
    root.mkdir()
    (root / '.gitignore').write_text('.venv/\n__pycache__/\n', encoding='utf-8')
    (root / 'tests').mkdir(parents=True)
    shutil.copytree(REPO_ROOT / 'scripts/ci_evidence', root / 'scripts/ci_evidence', ignore=shutil.ignore_patterns('__pycache__'))
    (root / 'scripts/ci_evidence/groups.json').write_text(json.dumps({'version': 1, 'default_grouping': 'module', 'coupled_groups': [], 'corpus_splits': []}))
    policy = _prepare_policy(root / 'scripts/ci_evidence/test-lanes.json')
    markers = '\n'.join((f'  "{name}: fixture marker",' for name in policy['lane_markers'] + policy['live_markers']))
    _write(root / 'pyproject.toml', f'[project]\nname = "activation-fixture"\nversion = "0.0.0"\nrequires-python = ">=3.11"\ndependencies = ["pytest>=9.1.1"]\n\n[tool.pytest.ini_options]\ntestpaths = ["tests"]\naddopts = ""\nmarkers = [\n{markers}\n]\n')
    for index in range(4):
        validator_markers = '' if index == 2 else '@pytest.mark.extended_regression\n@pytest.mark.validator_corpus\n'
        _write(root / 'tests' / f'test_validator_{index}.py', _fixture_source('validator', index, validator_markers))
        _write(root / 'tests' / f'test_container_{index}.py', _fixture_source('container', index, '@pytest.mark.extended_regression\n@pytest.mark.container_image\n'))
        _write(root / 'tests' / f'test_profile_{index}.py', _fixture_source('profile', index))
    _write(root / 'tests' / 'test_profile_1.py', 'import pytest\n@pytest.mark.extended_regression\ndef test_profile_member_1(): assert True\n')
    _write(root / 'tests' / 'test_219_validator_parity.py', "import pytest\n@pytest.mark.extended_regression\n@pytest.mark.validator_corpus\n@pytest.mark.parametrize('value', [1])\ndef test_full_corpus_member(value): assert True\n")
    _write(root / 'tests' / 'test_routine.py', 'def test_existing_routine(): assert True\n')
    _write(root / 'tests' / 'test_live.py', "import pytest\n@pytest.mark.live_merge\ndef test_live_merge():\n    pytest.skip('live-merge smoke needs declared sample repo and gh authentication')\n")
    _uv_lock(root)
    _git_commit(root, 'base')
    base = _git(root, 'rev-parse', 'HEAD')
    _write(root / 'tests' / 'test_new.py', 'def test_new_routine(): assert True\n')
    _write(root / 'tests' / 'test_validator_0.py', _fixture_source('validator', 0, '@pytest.mark.extended_regression\n@pytest.mark.validator_corpus\n').replace('test_validator_member_0', 'test_validator_member_0_changed'))
    head = _git_commit(root, 'candidate')
    _git(root, 'switch', '-C', 'tested', base)
    _git(root, 'merge', head, '--no-ff', '--no-edit', '-m', 'tested checkout')
    tested = _git(root, 'rev-parse', 'HEAD')
    source = tmp_path / 'event-source'
    _git(root, 'worktree', 'add', str(source), head)
    fixtures = {'base': base, 'head': head, 'source': source, 'tested_sha': tested, 'tested_root': root}
    return types.SimpleNamespace(root=root, fixtures=fixtures)

def _select(tmp_path: Path, root: Path, fixtures: dict[str, str], event_name: str='pull_request', **event_changes: object) -> dict[str, Any]:
    selection_repository = Path(fixtures['source']) if event_name == 'pull_request' else Path(fixtures['tested_root'])
    head = fixtures['head'] if event_name == 'pull_request' else fixtures['tested_sha']
    policy, digest = test_lanes.load_policy(selection_repository)
    event = tmp_path / f'event-{event_name}.json'
    event_identity = {'pull_request': {'base': {'sha': fixtures['base']}, 'head': {'sha': head}}} if event_name == 'pull_request' else {'merge_group': {'base_sha': fixtures['base'], 'head_sha': head}}
    event.write_text(json.dumps(event_identity | {'policy_digest': digest} | event_changes), encoding='utf-8')
    selection = test_lanes.select(selection_repository, event, fixtures['base'], head, tmp_path / f'selection-{event_name}.json')
    inventory = test_lanes.inventory(Path(root), tmp_path / f'lane-inventory-{event_name}.json')
    return {'selection': selection, 'inventory': inventory, 'event_path': event, 'event': json.loads(event.read_text(encoding='utf-8'))}

def _plan_for(review: Path, repo: Path, fixtures: dict[str, str], documents: dict[str, Any], event_name: str) -> dict[str, Any]:
    native = event_name == 'merge_group'
    head = fixtures['tested_sha'] if native else fixtures['head']
    source = str(repo) if native else str(fixtures['source'])
    selection = review / f'{event_name}-selection.json'
    _write(selection, json.dumps(documents['selection']))
    return prepare_activation._plan(types.SimpleNamespace(repo=repo, selection=selection, checkout_sha=fixtures['tested_sha'], source_repo=source, source_head=head, event_sha=head, event_name=event_name, event_file=documents['event_path'], workflow='test', run_id='run-1', run_attempt=1, output=review / f'{event_name}-plan'))

def test_event_command_accepts_real_tuple_identity(tmp_path: Path, activation_repo: types.SimpleNamespace) -> None:
    fixtures = activation_repo.fixtures
    for event_name, repository, head in (('pull_request', fixtures['source'], fixtures['head']), ('merge_group', fixtures['tested_root'], fixtures['tested_sha'])):
        event_file = tmp_path / f'real-{event_name}.json'
        payload = {'pull_request': {'base': {'sha': fixtures['base']}, 'head': {'sha': head}}} if event_name == 'pull_request' else {'merge_group': {'base_sha': fixtures['base'], 'head_sha': head}}
        event_file.write_text(json.dumps(payload), encoding='utf-8')
        output = tmp_path / f'event-output-{event_name}.json'
        process = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.prepare_activation', *_arguments('event', {'--event-file': event_file, '--event-name': event_name, '--repo': repository, '--output': output})], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        assert process.returncode == 0, process.stdout + process.stderr
        report = prepare_activation._read_json(output, 'event output')
        assert report['identity_available'] is True, report
        assert (report['base'], report['head']) == (fixtures['base'], head)

def test_planning_route_failure_is_consumed_by_required_test(tmp_path: Path) -> None:
    planning = runpy.run_path(str(REPO_ROOT / 'tests/test_229_planning_only_ci.py'))
    fixture = planning['_new_fixture'](tmp_path / 'planning-fixture')
    fixture.source = planning['_planning_change'](fixture)
    planning['_merge_into_tested'](fixture)
    event_file = planning['_event_file'](tmp_path / 'planning-event', 'merge_group', fixture)
    report = tmp_path / 'planning-pass.json'
    passing = types.SimpleNamespace(event_name='merge_group', event_file=event_file, repo_root=fixture.root, checked_out=fixture.tested, report=report)
    assert prepare_activation._route(passing) == 0
    assert prepare_activation._read_json(report, 'route report')['verdict'] == 'pass'
    negative = planning['_new_fixture'](tmp_path / 'planning-negative')
    planning['_apply_mutation'](negative, 'planning-deletion')
    event_file = planning['_event_file'](tmp_path / 'planning-negative-event', 'merge_group', negative)
    report = tmp_path / 'planning-fail.json'
    failing = types.SimpleNamespace(event_name='merge_group', event_file=event_file, repo_root=negative.root, checked_out=negative.tested, report=report)
    assert prepare_activation._route(failing) == 2
    failed = prepare_activation._read_json(report, 'route report')
    assert failed['route'] == 'planning_checks'
    assert failed['verdict'] == 'fail'
    test_job = yaml.safe_load(LEGACY_TEMPLATE)['jobs']['test']
    preflight = _step(test_job['steps'], 'route-preflight')
    for step_id in ('download-collection', 'download-workers'):
        step = _step(test_job['steps'], step_id)
        assert step['if'] == "needs.route.outputs.route == 'active' && (github.event_name == 'pull_request' || github.event_name == 'merge_group')"
    push_preflight = preflight['run']
    push_preflight = push_preflight.replace('${{ github.event_name }}', 'push')
    push_preflight = push_preflight.replace('${{ needs.route.result }}', 'failure')
    push_process = subprocess.run(['bash', '-c', push_preflight], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert push_process.returncode != 0, push_process.stdout + push_process.stderr
    rendered = preflight['run']
    rendered = rendered.replace('${{ needs.route.result }}', 'failure')
    rendered = rendered.replace('${{ needs.route.outputs.route }}', 'planning_checks')
    process = subprocess.run(['bash', '-c', rendered], cwd=tmp_path, capture_output=True, text=True, check=False)
    assert process.returncode != 0, process.stdout + process.stderr

def test_unknown_identity_fallback_runs_one_real_child(tmp_path: Path, activation_repo: types.SimpleNamespace) -> None:
    fixtures = activation_repo.fixtures
    root = Path(fixtures['tested_root'])
    event_file = tmp_path / 'malformed-event.json'
    event_file.write_text('not json', encoding='utf-8')
    route_report = tmp_path / 'unknown-route.json'
    assert prepare_activation._route(types.SimpleNamespace(event_name='pull_request', event_file=event_file, repo_root=root, checked_out=fixtures['tested_sha'], report=route_report)) == 0
    route = prepare_activation._read_json(route_report, 'route report')
    assert route['route'] == 'full_pytest'
    assert route['identity_available'] is False
    steps = yaml.safe_load(LEGACY_TEMPLATE)['jobs']['test']['steps']
    serial = _step(steps, 'serial')
    fallback = _step(steps, 'fallback')
    assert serial['if'] == "github.event_name == 'push' && needs.route.outputs.route == 'full_pytest'"
    assert fallback['if'] == "github.event_name != 'push' && needs.route.outputs.route == 'full_pytest'"
    report_root = root / '.activation' / 'route'
    report_root.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(route_report, report_root / 'planning-only-route.json')
    process = subprocess.run(['bash', '-c', fallback['run']], cwd=root, capture_output=True, text=True, check=False)
    assert process.returncode == 0, process.stdout + process.stderr
    fallback = root / '.activation' / 'fallback'
    report = prepare_activation._read_json(fallback / 'report.json', 'fallback report')
    assert report['exit_code'] == 0
    assert report['identity_available'] is False
    assert report['source_head'] is None
    assert report['event_sha'] is None
    output = (fallback / 'output.txt').read_text()
    assert 'passed' in output
    restore = _step(steps, 'restore-workers')
    assert restore['if'] == "needs.route.outputs.route == 'active' && (github.event_name == 'pull_request' || github.event_name == 'merge_group')"

def test_inert_patch_binds_exact_envelopes_and_push_routes(tmp_path: Path, activation_repo: types.SimpleNamespace) -> Path:
    live_before = (REPO_ROOT / '.github/workflows/test.yml').read_bytes()
    policy_before = POLICY.read_bytes()
    review = _prepare(tmp_path)
    disposable = tmp_path / 'disposable'
    disposable.mkdir()
    (disposable / '.github' / 'workflows').mkdir(parents=True)
    (disposable / '.github' / 'workflows' / 'test.yml').write_bytes(WORKFLOW.read_bytes())
    applied = _apply_patch(disposable, review / 'forward.patch')
    assert applied.returncode == 0, applied.stdout + applied.stderr
    template = yaml.safe_load((disposable / '.github/workflows/test.yml').read_text(encoding='utf-8'))
    assert list(template['jobs']) == ['route', 'test', 'collect', 'worker']
    assert template['jobs']['route']['outputs'] == {'route': '${{ steps.route.outputs.route }}', 'base': '${{ steps.source-head.outputs.base }}', 'head': '${{ steps.source-head.outputs.head }}'}
    route_command = _step(template['jobs']['route']['steps'], 'route')['run']
    assert 'prepare_activation route' in route_command
    assert 'planning_only.py' not in route_command
    assert template['jobs']['collect']['if'] == "always() && needs.route.outputs.route == 'active' && (github.event_name == 'pull_request' || github.event_name == 'merge_group')"
    assert template['jobs']['collect']['steps'][0]['with']['ref'] == '${{ github.sha }}'
    checkout_refs = {'source-checkout': '${{ github.event.pull_request.head.sha }}', 'source-checkout-merge-group': '${{ github.event.merge_group.head_sha }}'}
    for step_id, expected_ref in checkout_refs.items():
        step = _step(template['jobs']['collect']['steps'], step_id)
        assert step['with']['ref'] == expected_ref
    assert template['jobs']['worker']['strategy']['matrix']['partition'] == [0, 1, 2, 3]
    assert template['jobs']['worker']['strategy']['max-parallel'] == 4
    assert 'concurrency' not in template
    worker_command = _step(template['jobs']['worker']['steps'], 'test')['run']
    assert '--plan .activation/collection/plan.json' in worker_command
    assert (REPO_ROOT / '.github/workflows/test.yml').read_bytes() == live_before
    assert POLICY.read_bytes() == policy_before
    fixtures = activation_repo.fixtures
    documents = _select(tmp_path, activation_repo.root, fixtures)
    envelope = prepare_activation.validate_envelope(documents['inventory'], documents['selection'])
    routine = documents['inventory']['envelopes']['routine']['nodeids']
    extended = {node['nodeid'] for node in documents['inventory']['nodes'] if 'validator_corpus' in node.get('markers', [])}
    assert documents['selection']['identity_verified'] is True
    assert documents['selection']['run_validator_corpus'] is True
    assert envelope == sorted(routine + sorted(extended))
    retained = sorted({node['nodeid'] for node in documents['inventory']['nodes']} - set(envelope))
    all_ids = {node['nodeid'] for node in documents['inventory']['nodes']}
    assert set(retained) == all_ids - set(envelope)
    assert not set(retained) & set(envelope)
    assert set(retained) | set(envelope) == all_ids
    ambiguous_event = tmp_path / 'ambiguous-event.json'
    ambiguous_event.write_text('not json', encoding='utf-8')
    ambiguous_selection = test_lanes.select(Path(fixtures['source']), ambiguous_event, fixtures['base'], fixtures['head'], tmp_path / 'ambiguous-selection.json')
    assert ambiguous_selection['identity_verified'] is False
    assert ambiguous_selection['run_routine'] is True
    assert ambiguous_selection['run_all_extended'] is True
    assert prepare_activation.validate_envelope(documents['inventory'], ambiguous_selection) == sorted(all_ids)
    assert prepare_activation._partition_arguments(ambiguous_selection) == ('-q',)
    filtered_inventory = deepcopy(documents['inventory'])
    filtered_inventory['nodes'] = filtered_inventory['nodes'][:len(envelope)]
    with pytest.raises(prepare_activation.ActivationError, match='post-filtered'):
        prepare_activation.validate_envelope(filtered_inventory, documents['selection'])
    foreign_inventory = deepcopy(documents['inventory'])
    foreign_inventory['schema'] = 'foreign'
    with pytest.raises(prepare_activation.ActivationError, match='foreign'):
        prepare_activation.validate_envelope(foreign_inventory, documents['selection'])
    merge_documents = _select(tmp_path, activation_repo.root, fixtures, event_name='merge_group')
    merge_envelope = prepare_activation.validate_envelope(merge_documents['inventory'], merge_documents['selection'], event_name='merge_group')
    assert merge_envelope == envelope
    assert merge_documents['selection']['candidate']['commit'] == fixtures['tested_sha']
    assert merge_documents['selection']['identity_verified'] is True
    merge_plan = _plan_for(review, activation_repo.root, fixtures, merge_documents, 'merge_group')
    assert set((nodeid for entry in merge_plan['partitions'] for nodeid in entry['nodeids'])) == set(envelope)
    _plan_for(review, activation_repo.root, fixtures, documents, 'pull_request')
    stored_plan = prepare_activation._read_json(review / 'pull_request-plan/plan.json', 'plan')
    assert stored_plan['workers'] == 4
    assigned = {nodeid for entry in stored_plan['partitions'] for nodeid in entry['nodeids']}
    binding = prepare_activation._read_json(review / 'pull_request-plan/activation-binding.json', 'binding')
    assert assigned == set(envelope)
    assert binding['deselected_sha256'] == prepare_activation.partition._sha256(retained)

def test_activation_is_authority_bound_and_serial_route_remains(tmp_path: Path) -> None:
    before = WORKFLOW.read_bytes()
    for name, packet in (('missing-approval', _packet(approval={'status': 'pending', 'approved_by': 'Operator'})), ('missing-correctness', (lambda value: (value.pop('correctness'), value)[1])(_packet())), ('missing-plausibility', (lambda value: (value.pop('plausibility'), value)[1])(_packet())), ('workflow-drift', _packet(workflow_sha256='0' * 64)), ('policy-drift', _packet(policy_sha256='0' * 64))):
        with pytest.raises(prepare_activation.ActivationError, match='authorized|drift'):
            _prepare(tmp_path / name, packet)
    assert WORKFLOW.read_bytes() == before
    review = _prepare(tmp_path / 'authorized')
    packet = prepare_activation._read_json(review / 'review-packet.json', 'packet')
    assert packet['authority'] == {'automatic_application': False, 'execution_authorized': False, 'live_file_edited': False, 'live_rule_edited': False, 'pilot_authorized': False}
    template = yaml.safe_load(LEGACY_TEMPLATE)
    workflow = template['jobs']['test']
    serial = _step(workflow['steps'], 'serial')
    aggregate = _step(workflow['steps'], 'aggregate')
    assert serial['run'].endswith('-- -q')
    assert 'record_serial.py' in serial['run']
    assert serial['if'] == "github.event_name == 'push' && needs.route.outputs.route == 'full_pytest'"
    assert aggregate['run'] == 'uv run python -m scripts.ci_evidence.prepare_activation aggregate --plan .activation/collection/plan.json --workers 4 --repo . --work-root .activation --output .activation/aggregate.json'
    assert aggregate['if'] == "github.event_name != 'push' && needs.route.outputs.route == 'active'"

def _run_worker(review: Path, activation_repo: types.SimpleNamespace, index: int, *, remove: str | None=None) -> dict[str, Any]:
    fixtures = activation_repo.fixtures
    output = review / f'worker-{index}'
    arguments = _arguments('worker', {'--plan': review / 'pull_request-plan/plan.json', '--partition-index': index, '--repo': fixtures['tested_root'], '--checkout-sha': fixtures['tested_sha'], '--source-head': fixtures['head'], '--event-sha': fixtures['head'], '--workflow': 'test', '--run-id': 'run-1', '--run-attempt': 1, '--job-id': f'worker-{index}', '--runner': 'fixture-runner', '--timeout-seconds': 30, '--output': output})
    process = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.prepare_activation', *arguments], env=os.environ | {'GITHUB_RUN_ID': 'run-1', 'GITHUB_RUN_ATTEMPT': '1'}, cwd=fixtures['tested_root'], capture_output=True, text=True, check=False)
    assert process.returncode == 0, process.stdout + process.stderr
    result = prepare_activation._read_json(output / 'result.json', 'worker result')
    if remove:
        _remove(output / remove)
    return result

def test_pipeline_requires_four_complete_workers_and_no_cancel(tmp_path: Path, activation_repo: types.SimpleNamespace):
    fixtures = activation_repo.fixtures
    review = _prepare(tmp_path)
    documents = _select(tmp_path, activation_repo.root, fixtures)
    _plan_for(review, activation_repo.root, fixtures, documents, 'pull_request')
    results = [_run_worker(review, activation_repo, index) for index in range(4)]
    aggregate = _run_aggregate(review, activation_repo)
    assert aggregate['returncode'] == 0, aggregate['output']
    report = prepare_activation._read_json(review / 'aggregate.json', 'aggregate')
    assert report['verdict'] == 'PASS'
    assert len(report['worker_records']) == 4
    assert set(report['selected_nodeids']) == set(prepare_activation.validate_envelope(documents['inventory'], documents['selection']))
    assert all((result['process']['observed_exit_code'] == 0 for result in results))
    assert all((result['terminal_state'] == 'complete' for result in results))
    (review / 'aggregate.json').unlink()
    template = yaml.safe_load(LEGACY_TEMPLATE)
    assert 'concurrency' not in template
    assert template.get('on', template.get(True))['merge_group'] is None
    preflight = _step(template['jobs']['test']['steps'], 'preflight')
    for dependency in ('collect', 'worker'):
        assert f'needs.{dependency}.result' in preflight['run']
    for state in ('skipped', 'cancelled', 'missing', 'failure'):
        assert state in preflight['run']
    for remove in (None, 'record', 'result', 'lane-results.json'):
        mutable = tmp_path / f'negative-{remove or "complete"}'
        shutil.copytree(review, mutable)
        if remove:
            _remove(mutable / 'worker-3' / remove)
        aggregate = _run_aggregate(mutable, activation_repo)
        if remove:
            assert aggregate['returncode'] != 0, aggregate['output']
            assert 'worker 3' in aggregate['output']

def test_rollback_restores_serial_policy_without_publication_change(tmp_path: Path) -> None:
    manifest = _prepare(tmp_path)
    baseline = tmp_path / 'activation-baseline'
    owned_paths = [WORKFLOW, *map(baseline.joinpath, prepare_activation.POLICY_OWNER_PATHS)]
    original = {path: path.read_bytes() for path in owned_paths}
    policy = POLICY.read_bytes()
    disposable = tmp_path / 'forward-rollback'
    disposable.mkdir()
    (disposable / '.github/workflows').mkdir(parents=True)
    target = disposable / '.github/workflows/test.yml'
    target.write_bytes(original[WORKFLOW])
    assert _apply_patch(disposable, manifest / 'forward.patch').returncode == 0
    assert target.read_bytes() != original[WORKFLOW]
    assert _apply_patch(disposable, manifest / 'rollback.patch').returncode == 0
    assert target.read_bytes() == original[WORKFLOW]
    for path in prepare_activation.POLICY_OWNER_PATHS:
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original[baseline / path])
        assert _apply_patch(disposable, manifest / 'policy-forward' / path).returncode == 0, path
        assert destination.read_bytes() != original[baseline / path]
        assert _apply_patch(disposable, manifest / 'policy-rollback' / path).returncode == 0, path
        assert destination.read_bytes() == original[baseline / path]
    assert not (disposable / '.github/workflows/regression.yml').exists()
    assert not (disposable / '.github/workflows/release.yml').exists()

def test_policy_owners_accept_only_reviewed_active_stage(tmp_path: Path) -> None:
    review = _prepare(tmp_path)
    workflow = yaml.safe_load(LEGACY_TEMPLATE)
    disposable = tmp_path / 'policy-owner'
    disposable.mkdir()
    disposable.joinpath('.github/workflows').mkdir(parents=True)
    disposable.joinpath('docs/ci').mkdir(parents=True)
    (disposable / '.github/workflows/test.yml').write_text(LEGACY_TEMPLATE)
    (disposable / 'docs/ci/activation-template.yml').write_text(LEGACY_TEMPLATE)
    fixture = disposable / 'tests/fixtures/233_serial_workflow.yml'
    fixture.parent.mkdir(parents=True)
    shutil.copyfile(SERIAL_WORKFLOW, fixture)
    for path in prepare_activation.POLICY_OWNER_PATHS:
        destination = disposable / path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes((tmp_path / 'activation-baseline' / path).read_bytes())
        applied = _apply_patch(disposable, review / 'policy-forward' / path)
        assert applied.returncode == 0, path
        namespace = runpy.run_path(str(destination))
        if path.name == 'test_185_required_ci_headroom.py':
            namespace['_protected_workflow_surface'](workflow)
        elif path.name == 'test_229_planning_only_ci.py':
            namespace['test_required_sources_one_always_existent_route_command'](tmp_path)
        elif path.name == 'test_220_shadow_workflow.py':
            namespace['_required_job'](workflow)
            namespace['_shadow_policy'](workflow)
        else:
            namespace['_required_surface'](workflow)
        with pytest.raises(AssertionError):
            namespace['_activation_policy']({'jobs': {}})
