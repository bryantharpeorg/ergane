"""US4: inert complete comparison profiles and exact authority-bound review."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from scripts.ci_evidence import prepare_activation as activation
from scripts.ci_evidence import pilot_preflight as pilot
from tests.test_221_activation_patch import _activation_baseline, _packet
from tests.test_239_prospective_pilot import START, _admit, _declaration


ROOT = Path(__file__).resolve().parents[1]
PARALLEL_TEMPLATE = ROOT / "docs/ci/activation-template.yml"
SERIAL_TEMPLATE = ROOT / "docs/ci/pilot-serial-template.yml"
INHERITED_PARAMETER_TESTS = (
    "test_both_profiles_retain_complete_contracts_and_exact_checkouts",
    "test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped",
)
INHERITED_PARAMETER_IDS = {
    f"tests/test_239_serial_comparison.py::{name}[{profile}-path{index}]"
    for name in INHERITED_PARAMETER_TESTS
    for index, profile in enumerate(("serial", "parallel"))
}


def _profile_bytes(profile: str) -> bytes:
    return activation.render_comparison_profile(
        profile, PARALLEL_TEMPLATE.read_bytes(),
        SERIAL_TEMPLATE.read_bytes() if profile == "serial" else b"",
    )


def _step(job: dict[str, Any], name: str) -> dict[str, Any]:
    return next(step for step in job["steps"] if step.get("id") == name)


def test_inherited_comparison_parameter_ids_remain_exact():
    collected: list[str] = []

    class Collector:
        def pytest_collection_finish(self, session):
            collected.extend(item.nodeid for item in session.items)

    assert pytest.main(
        ["--collect-only", str(__file__), "-p", "no:cacheprovider"],
        plugins=[Collector()],
    ) == 0
    assert INHERITED_PARAMETER_IDS <= set(collected)


def _git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *arguments], text=True, timeout=60).strip()


def _packet_bytes(packet: dict[str, Any]) -> bytes:
    return json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _pins(source, commit, receipt, receipt_bytes, proposal, references):
    """Trusted-invocation fixture, generated separately from review code."""
    frozen = receipt.get("frozen", receipt)
    owner = frozen.get("owner_task_id", frozen.get("separate_operator_approval", {}).get("approver"))
    return {
        "schema": "ergane.ci-evidence.comparison-pins/1",
        "receipt_sha256": hashlib.sha256(receipt_bytes).hexdigest(),
        "proposal_sha256": hashlib.sha256(proposal.read_bytes()).hexdigest(),
        "source": {**frozen["source"], "commit": commit,
                   "tree": _git(source, "rev-parse", commit + "^{tree}")},
        "target": frozen["target"], "owner_task_id": owner,
        "approval_owner_task_id": frozen.get("approval_owner_task_id", owner),
        "controls": frozen["controls"],
        "receipt_protection_snapshot": frozen["protection_snapshot"],
        "protection_snapshot": {"workflow_sha256": hashlib.sha256(
            (source / activation.WORKFLOW_PATH).read_bytes()).hexdigest(),
            "required_check": "test", "full_parallel_push_protection": True},
        "references": references,
    }


def _bind(receipt, receipt_bytes, packet, raw, source):
    return pilot.bind_comparison_review(receipt, receipt_bytes, packet, raw, source,
        pins=json.loads((source.parent / "comparison-pins.json").read_bytes()),
        now=START, reference_root=source.parent)


def _comparison_source(destination: Path) -> tuple[Path, str]:
    root = _activation_baseline(
        destination, template_text=PARALLEL_TEMPLATE.read_text(encoding="utf-8")
    )
    (root / activation.WORKFLOW_PATH).write_bytes(PARALLEL_TEMPLATE.read_bytes())
    (root / SERIAL_TEMPLATE.relative_to(ROOT)).write_bytes(SERIAL_TEMPLATE.read_bytes())
    (root / "unrelated-fix.txt").write_bytes(b"previously corrected independent work\n")
    (root / "unrelated-fix.txt").chmod(0o755)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Comparison Fixture")
    _git(root, "config", "user.email", "comparison@example.invalid")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "corrected parallel source")
    return root, _git(root, "rev-parse", "HEAD")


def _prospective_receipt(
    tmp_path: Path, source_commit: str
) -> tuple[dict[str, Any], bytes, Path]:
    _, _, review_dir, review_packet, review_bytes, _, _ = _admit(tmp_path / "prospective")
    declaration = _declaration(review_dir, review_packet, source_commit)
    receipt = pilot.admit_prospective(declaration, START, review_packet, review_bytes)
    receipt_bytes = _packet_bytes(receipt)
    path = tmp_path / "prospective-receipt.json"
    path.write_bytes(receipt_bytes)
    return receipt, receipt_bytes, path


def _review(
    tmp_path: Path,
) -> tuple[Path, str, Path, dict[str, Any], bytes, Path]:
    source, source_commit = _comparison_source(tmp_path / "source")
    receipt, receipt_bytes, receipt_path = _prospective_receipt(tmp_path, source_commit)
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(_packet(
        approval={"status": "approved", "approved_by": "operator"},
        workflow_sha256=activation._sha256_file(source / activation.WORKFLOW_PATH),
        policy_sha256=activation._sha256_file(source / "scripts/ci_evidence/test-lanes.json"))))
    authority = receipt["frozen"]["activation_review"]
    pins = _pins(source, source_commit, receipt, receipt_bytes, proposal,
        {"activation_review": {"path": authority["path"],
         "sha256": authority["review_packet_sha256"], "origin": authority["path"]}})
    (tmp_path / "comparison-pins.json").write_bytes(_packet_bytes(pins))
    review = activation.prepare_comparison(source, proposal, receipt_path, source_commit,
        tmp_path / "comparison-review", pins=pins, now=START)
    raw = (review / "comparison-review.json").read_bytes()
    return source, source_commit, review, json.loads(raw), raw, receipt_path


@pytest.mark.parametrize("profile,path", [
    ("serial", SERIAL_TEMPLATE),
    ("parallel", PARALLEL_TEMPLATE),
])
def test_both_profiles_retain_complete_contracts_and_exact_checkouts(tmp_path, profile, path):
    source, _ = _comparison_source(tmp_path / f"source-{profile}")
    validated = activation.validate_comparison_templates(source)

    assert validated[profile]["name"] == profile
    workflow = yaml.safe_load(_profile_bytes(profile))
    expected = yaml.safe_load(_profile_bytes("parallel"))
    for name in ("worker", "full"):
        expected["jobs"][name]["strategy"]["max-parallel"] = validated[profile]["max_parallel"]
    assert workflow == expected
    assert workflow.get("on", workflow.get(True)) == {"pull_request": None,
        "merge_group": None, "push": {"branches": ["ergane-buildout", "main"]}}
    required = workflow["jobs"]["test"]
    assert required["if"] == "always()"
    assert required["needs"] == ["route", "collect", "worker", "full", "boundary"]
    assert all(job["timeout-minutes"] <= 60 and not job.get("continue-on-error", False)
               for job in workflow["jobs"].values())
    assert all(not step.get("continue-on-error", False)
               for job in workflow["jobs"].values() for step in job["steps"])
    assert all(workflow["jobs"][name]["strategy"]["fail-fast"] is False
               for name in ("worker", "full"))
    for name in ("collect", "worker", "full", "boundary"):
        assert _step(workflow["jobs"][name], "checkout")["with"] == {
            "ref": "${{ github.sha }}", "fetch-depth": 0}
    for name in ("worker", "full"):
        upload = _step(workflow["jobs"][name], "upload")
        assert upload["if"] == "always()"
        assert upload["with"]["if-no-files-found"] == "error"
    for name in ("plan", "full-plan"):
        plan_command = _step(workflow["jobs"]["collect"], name)["run"]
        assert "--profile hosted-8" in plan_command
        assert "--checkout-sha" in plan_command
        assert "${{ steps.checkout.outputs.commit }}" in plan_command
    assert _step(workflow["jobs"]["worker"], "test")["run"] == _step(workflow["jobs"]["full"], "test")["run"]
    assert "--profile hosted-8" in _step(workflow["jobs"]["worker"], "test")["run"]
    assert "uv sync --locked" in workflow["jobs"]["worker"]["steps"][2]["run"]
    assert validated["serial"]["max_parallel"] == 1
    assert validated["parallel"]["max_parallel"] == 8


def test_profile_validator_refuses_drift_missing_and_unsafe_fanout(tmp_path):
    source, _ = _comparison_source(tmp_path / "source")
    activation.validate_comparison_templates(source)

    live = source / activation.WORKFLOW_PATH
    original = live.read_bytes()
    live.write_bytes(original + b"\n")
    with pytest.raises(activation.ActivationError, match="live parallel workflow"):
        activation.validate_comparison_templates(source)

    serial = source / SERIAL_TEMPLATE.relative_to(ROOT)
    serial.write_bytes(serial.read_bytes().replace(b"max-parallel: 1", b"max-parallel: 2"))
    with pytest.raises(activation.ActivationError):
        activation.validate_comparison_templates(source)

    workflow = yaml.safe_load(_profile_bytes("serial"))
    for mutation in (
        lambda job: job["steps"].__setitem__(0, job["steps"][0] | {"with": {"ref": "wrong", "fetch-depth": 1}}),
        lambda job: job["steps"].__setitem__(-1, job["steps"][-1] | {"if": "always()", "with": {"if-no-files-found": "warn"}}),
    ):
        foreign = copy.deepcopy(workflow)
        mutation(foreign["jobs"]["worker"])
        with pytest.raises(activation.ActivationError):
            activation.validate_comparison_document(foreign, "serial")

    with pytest.raises(activation.ActivationError, match="foreign profile"):
        activation.validate_comparison_document(copy.deepcopy(workflow), "hosted-foreign")
    collision = copy.deepcopy(workflow)
    collision['on'] = {'push': None}
    collision[True] = {'merge_group': None}
    with pytest.raises(activation.ActivationError, match="conflicting event"):
        activation.validate_comparison_document(collision, "serial")


@pytest.mark.parametrize("profile,path", [
    ("serial", SERIAL_TEMPLATE),
    ("parallel", PARALLEL_TEMPLATE),
])
def test_rendered_boundaries_refuse_missing_failed_cancelled_and_skipped(profile, path):
    workflow = yaml.safe_load(_profile_bytes(profile))
    command = _step(workflow["jobs"]["test"], "preflight")["run"]
    assert "prepare_activation dependencies" in command
    for event, route, required in (
        ("push", "planning_checks", ["route", "collect", "full", "boundary"]),
        ("pull_request", "active", ["route", "collect", "worker", "boundary"]),
        ("merge_group", "active", ["route", "collect", "worker", "boundary"]),
    ):
        states = dict.fromkeys(("route", "collect", "worker", "full", "boundary"), "skipped")
        states.update(dict.fromkeys(required, "success"))
        def render(values):
            rendered = command.replace("${{ github.event_name }}", event)
            rendered = rendered.replace("${{ needs.route.outputs.route }}", route)
            for name, value in values.items():
                rendered = rendered.replace("${{ needs." + name + ".result }}", value)
            return rendered

        def exit_code(values):
            # This suite itself runs on hosted re-runs, whose attempt number is not under test here.
            return subprocess.run(["bash", "-c", render(values)], capture_output=True, text=True,
                                  env=os.environ | {"GITHUB_RUN_ATTEMPT": "1"}).returncode

        assert exit_code(states) == 0
        for name in required:
            for value in ("failure", "cancelled", "missing", "skipped"):
                assert exit_code(states | {name: value}) != 0


def test_comparison_review_round_trips_and_binds_the_finite_cohort(tmp_path):
    source, source_commit, review, packet, raw, receipt_path = _review(tmp_path)
    receipt = json.loads(receipt_path.read_bytes())
    receipt_bytes = receipt_path.read_bytes()
    bound = _bind(receipt, receipt_bytes, packet, raw, source)
    assert bound == packet
    assert packet["schema"] == activation.COMPARISON_REVIEW_SCHEMA
    assert packet["prospective_receipt_sha256"] == receipt["receipt_sha256"]
    assert packet["source"]["commit"] == source_commit
    assert packet["protection_snapshot"] == {
        "workflow_sha256": packet["baseline"]["workflow_sha256"],
        "required_check": "test",
        "full_parallel_push_protection": True,
    }
    assert packet["qualification"]["status"] == "PENDING"
    assert packet["authority"] == {
        "automatic_application": False,
        "execution_authorized": False,
        "live_file_edited": False,
        "live_rule_edited": False,
        "pilot_authorized": False,
        "hosted_comparison_authorized": False,
    }

    workflow = source / activation.WORKFLOW_PATH
    original = workflow.read_bytes()
    sentinel = source / "owned-unrelated.txt"
    sentinel.write_bytes(b"unrelated production fix\n")
    sentinel_mode = sentinel.stat().st_mode
    for profile in ("serial", "parallel"):
        subprocess.run(["git", "-C", str(source), "apply", "-p0", "--allow-empty",
                        str(review / f"{profile}-forward.patch")], check=True)
        assert workflow.read_bytes() == _profile_bytes(profile)
        subprocess.run(["git", "-C", str(source), "apply", "-p0", "--allow-empty",
                        str(review / f"{profile}-rollback.patch")], check=True)
        assert workflow.read_bytes() == original
        assert sentinel.read_bytes() == b"unrelated production fix\n"
        assert sentinel.stat().st_mode == sentinel_mode

    for field, value, refused in (("source.commit", "0" * 40, "source commit"),
                                  ("profiles.serial.forward_patch.sha256", "0" * 64, "profile patch"),
                                  ("target.repository", "example/foreign", "target")):
        changed = copy.deepcopy(packet)
        section = changed
        keys = field.split(".")
        for key in keys[:-1]:
            section = section[key]
        section[keys[-1]] = value
        with pytest.raises(pilot.Refusal, match=refused):
            _bind(receipt, receipt_bytes, changed, _packet_bytes(changed), source)

    drifted = raw.replace(b'"status": "PENDING"', b'"status": "PASS"')
    with pytest.raises(pilot.Refusal, match="review bytes"):
        _bind(receipt, receipt_bytes, packet, drifted, source)


def test_comparison_review_refuses_receipt_drift_and_foreign_source(tmp_path):
    source, _, review, packet, raw, receipt_path = _review(tmp_path)
    receipt_bytes = receipt_path.read_bytes()
    receipt = json.loads(receipt_bytes)
    assert _bind(receipt, receipt_bytes, packet, raw, source) == packet

    modified_receipt = copy.deepcopy(receipt)
    modified_receipt["frozen"]["cohort"]["label"] = "foreign-cohort"
    with pytest.raises(pilot.Refusal, match="receipt bytes"):
        _bind(modified_receipt, receipt_bytes, packet, raw, source)

    foreign_source = tmp_path / "foreign-source"
    foreign_source.mkdir()
    _git(foreign_source, "init", "-q", "-b", "main")
    (foreign_source / "source.txt").write_text("foreign\n")
    _git(foreign_source, "add", "-A")
    _git(foreign_source, "-c", "user.name=Foreign", "-c", "user.email=foreign@example.invalid",
         "commit", "-qm", "foreign")
    with pytest.raises(pilot.Refusal, match="source commit"):
        _bind(receipt, receipt_bytes, packet, raw, foreign_source)


def test_pending_qualification_does_not_invent_success_or_timing(tmp_path):
    _, _, review, packet, _, _ = _review(tmp_path)
    assert packet["qualification"] == {
        "status": "PENDING",
        "required_evidence": [
            "complete_parallel_builder_pass",
            "complete_local_serial_pass",
            "unchanged_native_gate",
            "independent_kimi",
            "remaining_comparison_cells",
            "actual_raw_outcomes",
            "actual_runner_minutes",
        ],
        "unknown_money": "unknown",
    }
    assert not (review / "qualification-result.json").exists()
    assert "seconds" not in json.dumps(packet["qualification"])
    assert '"runner_minutes":' not in json.dumps(packet["qualification"])


def _qualification_inputs(tmp_path):
    source, commit = _comparison_source(tmp_path / 'source')
    original, current = 'original-approval-owner', 'current-operator-owner'
    documents = {
        'size_override': {'state': 'USER_REQUESTED_THREE_FIX_DIRECTIONAL_PILOT_DEFERRED_TO_CONVENIENT_PILOT_PREPARATION_BOUNDARY',
            'owner_task_id': original, 'pilot_story_count': 3, 'previous_story_count': 10,
            'production_or_CI_changes': False, 'current_native_dispatches': 0,
            'broader_0_7_resume_or_publication_authorized': False},
        'selection': {'state': 'USER_SELECTED_THREE_KNOWN_FIXES_FOR_DIRECTIONAL_PILOT',
            'owner_task_id': original, 'stories': list(pilot.SELECTED_STORIES),
            'assignment_clock_started': False, 'source_or_criteria_frozen': False,
            'all_required_tests_judgment_and_protected_acceptance_preserved': True},
        'successor': {'schema': 'ergane.operator.transfer-acceptance/1', 'state': 'ACCEPTED',
            'owner_task_id': current, 'predecessor_task_id': original,
            'scope_unchanged': True, 'approval_receipts_changed': False},
    }
    references = {}
    for name, document in documents.items():
        if name == 'selection':
            document['size_override'] = {'path': references['size_override']['origin'],
                                         'sha256': references['size_override']['sha256']}
        raw = _packet_bytes(document)
        path = tmp_path / (name + '.json')
        path.write_bytes(raw)
        references[name] = {'path': path.name, 'sha256': hashlib.sha256(raw).hexdigest(),
                            'origin': '/immutable/operator/' + path.name}
    protection = {'workflow_sha256': hashlib.sha256(
        (source / activation.WORKFLOW_PATH).read_bytes()).hexdigest(),
        'required_check': 'test', 'full_parallel_push_protection': True}
    body = {'schema': 'ergane.ci-evidence.qualification-selection/1',
        'target': {'repository': 'bryantharpeorg/ergane', 'landing_branch': 'ergane-buildout', 'protected': True},
        'source': {'branch': 'ergane-buildout', 'root_commit': commit,
                   'advancement': 'accepted_cohort_heads_only'},
        'owner_task_id': current, 'approval_owner_task_id': original,
        'stories': list(pilot.SELECTED_STORIES), 'authority_references': references,
        'protection_snapshot': protection,
        'controls': {'starts_at': START, 'expires_at': '2026-10-11T00:00:00Z', 'max_attempts_per_story': 1},
        'qualification_only': True, 'automatic': dict(pilot.COMPARISON_AUTHORITY)}
    # Independently build receipt bytes, rather than sharing a literal digest.
    receipt = body | {'receipt_sha256': hashlib.sha256(_packet_bytes(body)).hexdigest()}
    raw = _packet_bytes(receipt)
    receipt_path = tmp_path / 'receipt.json'
    receipt_path.write_bytes(raw)
    proposal = tmp_path / 'proposal.json'
    proposal.write_bytes(_packet_bytes(_packet(
        workflow_sha256=protection['workflow_sha256'],
        policy_sha256=hashlib.sha256((source / 'scripts/ci_evidence/test-lanes.json').read_bytes()).hexdigest(),
        approval={'status': 'approved', 'approved_by': current})))
    pins = _pins(source, commit, receipt, raw, proposal, copy.deepcopy(references))
    return source, commit, receipt_path, proposal, pins


def _generate(inputs, output, *, now=START):
    source, commit, receipt, proposal, pins = inputs
    return activation.prepare_comparison(source, proposal, receipt, commit, output, pins=pins, now=now)


def _reseal(inputs, *, document=None):
    source, commit, path, proposal, pins = inputs
    receipt = json.loads(path.read_bytes())
    if document:
        ref = receipt['authority_references'][document]
        ref['sha256'] = hashlib.sha256((path.parent / ref['path']).read_bytes()).hexdigest()
        pins['references'][document] = copy.deepcopy(ref)
        if document == 'size_override':
            selection_ref = receipt['authority_references']['selection']
            selection_path = path.parent / selection_ref['path']
            selection = json.loads(selection_path.read_bytes())
            selection['size_override'] = {'path': ref['origin'], 'sha256': ref['sha256']}
            selection_path.write_bytes(_packet_bytes(selection))
            selection_ref['sha256'] = hashlib.sha256(selection_path.read_bytes()).hexdigest()
            pins['references']['selection'] = copy.deepcopy(selection_ref)
    body = {k: v for k, v in receipt.items() if k != 'receipt_sha256'}
    receipt['receipt_sha256'] = hashlib.sha256(_packet_bytes(body)).hexdigest()
    path.write_bytes(_packet_bytes(receipt))
    pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    return receipt


@pytest.mark.parametrize('authority_type', ['prospective', 'qualification'])
def test_actual_review_library_and_cli_bind_independent_authority_bytes(tmp_path, authority_type):
    if authority_type == 'prospective':
        source, commit, review, packet, raw, receipt_path = _review(tmp_path)
        proposal = tmp_path / 'proposal.json'
        pins = json.loads((tmp_path / 'comparison-pins.json').read_bytes())
    else:
        inputs = _qualification_inputs(tmp_path)
        source, commit, receipt_path, proposal, pins = inputs
        receipt = json.loads(receipt_path.read_bytes())
        body = {k: v for k, v in receipt.items() if k != 'receipt_sha256'}
        assert pilot.qualification_selection(body, reference_root=tmp_path,
            expected_references=pins['references']) == receipt
        review = _generate(inputs, tmp_path / 'review')
        raw = (review / 'comparison-review.json').read_bytes()
        packet = json.loads(raw)
        assert packet['schema'] == pilot.QUALIFICATION_REVIEW_SCHEMA
        assert 'prospective_receipt_sha256' not in packet and 'cohort' not in packet
        assert packet['authority_type'] == 'qualification_selection'
    receipt_raw = receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    assert packet['receipt_bytes_sha256'] == hashlib.sha256(receipt_raw).hexdigest()
    assert packet['owner_task_id'] == pins['owner_task_id']
    assert packet['approval_owner_task_id'] == pins['approval_owner_task_id']
    assert packet['authority_references'] == pins['references']
    assert pilot.bind_comparison_review(receipt, receipt_raw, packet, raw, source,
        pins=pins, now=START, reference_root=tmp_path) == packet
    pins_path = tmp_path / 'trusted-pins.json'
    pins_path.write_bytes(_packet_bytes(pins))
    result = subprocess.run([sys.executable, '-m', 'scripts.ci_evidence.prepare_activation',
        'comparison', '--repo', str(source), '--correctness', str(proposal),
        '--receipt', str(receipt_path), '--source-commit', commit,
        '--pins', str(pins_path), '--now', START, '--output', str(tmp_path / 'cli-review')],
        cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / 'cli-review/comparison-review.json').read_bytes() == raw
    assert packet['authority'] == pilot.COMPARISON_AUTHORITY
    assert packet['qualification'] == pilot.PENDING_COMPARISON_QUALIFICATION
    before = {p.relative_to(source): (p.read_bytes(), p.stat().st_mode)
              for p in source.rglob('*') if p.is_file() and '.git' not in p.parts}
    for profile in ('serial', 'parallel'):
        for direction in ('forward', 'rollback'):
            patch = review / f'{profile}-{direction}.patch'
            assert hashlib.sha256(patch.read_bytes()).hexdigest() == packet['profiles'][profile][f'{direction}_patch']['sha256']
            subprocess.run(['git', '-C', str(source), 'apply', '-p0', '--allow-empty', str(patch)], check=True)
        assert {p: ((source / p).read_bytes(), (source / p).stat().st_mode) for p in before} == before
        # Begin at the candidate and verify inverse/forward restoration too.
        subprocess.run(['git', '-C', str(source), 'apply', '-p0', '--allow-empty', str(review / f'{profile}-forward.patch')], check=True)
        candidate = (source / activation.WORKFLOW_PATH).read_bytes()
        for direction in ('rollback', 'forward'):
            subprocess.run(['git', '-C', str(source), 'apply', '-p0', '--allow-empty', str(review / f'{profile}-{direction}.patch')], check=True)
        assert (source / activation.WORKFLOW_PATH).read_bytes() == candidate
        subprocess.run(['git', '-C', str(source), 'apply', '-p0', '--allow-empty', str(review / f'{profile}-rollback.patch')], check=True)
        assert {p: ((source / p).read_bytes(), (source / p).stat().st_mode) for p in before} == before
    (review / 'serial-rollback.patch').write_bytes(b'substituted\n')
    with pytest.raises(activation.ActivationError, match='patch bytes'):
        activation.prepare_comparison(source, proposal, receipt_path, commit, review, pins=pins, now=START)


@pytest.mark.parametrize('change,reason', [
    ('receipt_bytes', 'receipt bytes'), ('receipt_digest', 'receipt digest'),
    ('target', 'target'), ('owner', 'owner'), ('root', 'source'),
    ('protection', 'protection'), ('selection_owner', 'owner'),
    ('selection_stories', 'selection'), ('selection_clock', 'clock'),
    ('override_count', 'three'), ('override_chain', 'size override'),
    ('successor_owner', 'owner'), ('successor_scope', 'scope'),
    ('unknown_field', 'unexpected'), ('missing_reference', 'reference'),
    ('authority_flag', 'authority'),
    ('reference_bytes', 'digest'), ('reference_origin', 'reference'),
])
def test_qualification_review_refuses_independently_resealed_substitutions(tmp_path, change, reason):
    inputs = _qualification_inputs(tmp_path)
    source, commit, path, proposal, pins = inputs
    _generate(inputs, tmp_path / 'positive')
    receipt = json.loads(path.read_bytes())
    if change == 'receipt_bytes':
        path.write_bytes(path.read_bytes() + b' ')
    elif change == 'receipt_digest':
        receipt['receipt_sha256'] = '0' * 64
        path.write_bytes(_packet_bytes(receipt))
        pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    elif change in {'selection_owner', 'selection_stories', 'selection_clock', 'override_count', 'override_chain', 'successor_owner', 'successor_scope'}:
        name = 'size_override' if change == 'override_count' else 'successor' if change.startswith('successor') else 'selection'
        ref = receipt['authority_references'][name]
        doc_path = tmp_path / ref['path']
        doc = json.loads(doc_path.read_bytes())
        field, value = {
            'selection_owner': ('owner_task_id', 'foreign'),
            'selection_stories': ('stories', ['foreign/US1']),
            'selection_clock': ('assignment_clock_started', True),
            'override_count': ('pilot_story_count', 5),
            'override_chain': ('size_override', {'path': '/foreign', 'sha256': '0' * 64}),
            'successor_owner': ('predecessor_task_id', 'foreign'),
            'successor_scope': ('scope_unchanged', False),
        }[change]
        doc[field] = value
        doc_path.write_bytes(_packet_bytes(doc))
        _reseal(inputs, document=name)
    elif change == 'missing_reference':
        (tmp_path / receipt['authority_references']['selection']['path']).unlink()
    elif change == 'reference_bytes':
        (tmp_path / receipt['authority_references']['selection']['path']).write_bytes(b'{}')
    else:
        if change == 'target': receipt['target']['repository'] = 'foreign/repository'
        elif change == 'owner': receipt['owner_task_id'] = 'foreign'
        elif change == 'root': receipt['source']['root_commit'] = '0' * 40
        elif change == 'protection': receipt['protection_snapshot']['full_parallel_push_protection'] = False
        elif change == 'unknown_field': receipt['extra_authority'] = True
        elif change == 'authority_flag': receipt['automatic']['execution_authorized'] = 0
        elif change == 'reference_origin': receipt['authority_references']['selection']['origin'] = '/foreign/selection.json'
        path.write_bytes(_packet_bytes(receipt))
        _reseal(inputs)
    with pytest.raises(activation.ActivationError, match=reason):
        _generate(inputs, tmp_path / 'refused')
    assert not (tmp_path / 'refused').exists()


@pytest.mark.parametrize('authority_type', ['prospective', 'qualification'])
def test_review_refuses_unpinned_source_owner_protection_and_clock(tmp_path, authority_type):
    if authority_type == 'qualification':
        inputs = _qualification_inputs(tmp_path)
    else:
        source, commit, _, _, _, receipt = _review(tmp_path)
        inputs = source, commit, receipt, tmp_path / 'proposal.json', json.loads((tmp_path / 'comparison-pins.json').read_bytes())
    source, commit, receipt_path, proposal, pins = inputs
    review = _generate(inputs, tmp_path / 'positive')
    raw = (review / 'comparison-review.json').read_bytes()
    packet = json.loads(raw)
    receipt_raw = receipt_path.read_bytes()
    receipt = json.loads(receipt_raw)
    for now in ('2026-10-09T00:00:00Z', pins['controls']['expires_at']):
        with pytest.raises(activation.ActivationError, match='start|expired'):
            _generate(inputs, tmp_path / 'refused-clock', now=now)
        with pytest.raises(pilot.Refusal, match='start|expired'):
            pilot.bind_comparison_review(receipt, receipt_raw, packet, raw, source,
                pins=pins, now=now, reference_root=tmp_path)
    for field in ('owner_task_id', 'target', 'source', 'protection_snapshot'):
        altered = copy.deepcopy(packet)
        if field == 'owner_task_id': altered[field] = 'foreign'
        elif field == 'target': altered[field]['repository'] = 'foreign/repository'
        elif field == 'source': altered[field]['root_commit'] = '0' * 40
        else: altered[field]['required_check'] = 'other'
        with pytest.raises(pilot.Refusal):
            pilot.bind_comparison_review(receipt, receipt_raw, altered, _packet_bytes(altered), source,
                pins=pins, now=START, reference_root=tmp_path)
    with pytest.raises(activation.ActivationError, match='pins'):
        activation.prepare_comparison(source, proposal, receipt_path, commit, tmp_path / 'unpinned')
    (source / 'unrelated-fix.txt').write_bytes(b'preserve this separately accepted fix\n')
    _git(source, 'add', '.')
    _git(source, 'commit', '-qm', 'unrelated correction')
    foreign = _git(source, 'rev-parse', 'HEAD')
    with pytest.raises(activation.ActivationError, match='source'):
        activation.prepare_comparison(source, proposal, receipt_path, foreign, tmp_path / 'descendant', pins=pins, now=START)
    repinned = copy.deepcopy(pins)
    repinned['source'].update(commit=foreign, tree=_git(source, 'rev-parse', 'HEAD^{tree}'))
    with pytest.raises(activation.ActivationError, match='source chain'):
        activation.prepare_comparison(source, proposal, receipt_path, foreign, tmp_path / 'repinned-descendant', pins=repinned, now=START)


def test_legacy_receipt_keeps_minimum_five_pairs_and_genuine_review(tmp_path):
    source, commit, _, _, _, path = _review(tmp_path)
    receipt = json.loads(path.read_bytes())
    assert len(receipt['frozen']['cohort']['pairs']) == 5
    receipt['frozen']['cohort']['pairs'] = receipt['frozen']['cohort']['pairs'][:3]
    receipt['receipt_sha256'] = hashlib.sha256(_packet_bytes(receipt['frozen'])).hexdigest()
    path.write_bytes(_packet_bytes(receipt))
    pins = json.loads((tmp_path / 'comparison-pins.json').read_bytes())
    pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(activation.ActivationError, match='five'):
        _generate((source, commit, path, tmp_path / 'proposal.json', pins), tmp_path / 'three-pair')


def test_rendered_profile_outcomes_refuse_foreign_owner_inventory_and_uncertain_cleanup(tmp_path):
    from tests.test_221_activation_patch import activation_repo, _git_commit
    # The existing real fixture factory builds tiny owned histories and test
    # processes. It supplies no actual hosted qualification or pilot credit.
    fixture = activation_repo.__wrapped__(tmp_path)
    repo = fixture.root
    with (repo / '.gitignore').open('a') as stream:
        stream.write('.cache/\n')
    head = _git_commit(repo, 'owned rendered-boundary source')
    event = tmp_path / 'push.json'
    event.write_bytes(_packet_bytes({'after': head}))
    work = repo / '.cache/activation'
    work.mkdir(parents=True)
    values = {'${{ steps.checkout.outputs.commit }}': head,
        '${{ github.event.pull_request.head.sha || github.event.merge_group.head_sha || github.event.after || steps.checkout.outputs.commit }}': head,
        '${{ github.event_name }}': 'push', '${{ github.event_path }}': str(event),
        '${{ github.run_id }}': 'owned-us4', '${{ github.run_attempt }}': '1',
        '${{ runner.name || runner.os }}': 'owned-fixture-vm'}
    environment = os.environ | {'SOURCE_HEAD': head, 'GITHUB_RUN_ID': 'owned-us4', 'GITHUB_RUN_ATTEMPT': '1'}
    def invoke(command, index=None):
        for expression, value in values.items():
            command = command.replace(expression, value)
        if index is not None:
            command = command.replace('${{ matrix.partition }}', str(index))
        assert '${{' not in command
        return subprocess.run(['bash', '-c', command], cwd=repo, env=environment,
                              capture_output=True, text=True, timeout=120)
    parallel = yaml.safe_load(_profile_bytes('parallel'))
    result = invoke(_step(parallel['jobs']['collect'], 'full-plan')['run'])
    assert result.returncode == 0, result.stdout + result.stderr
    plan = json.loads((work / 'collection/plan.json').read_bytes())
    assert plan['inventory']['deselected'] == []
    assert len(plan['partitions']) == 8
    assert len({node for part in plan['partitions'] for node in part['nodeids']}) == len(plan['inventory']['selected'])
    for index in range(8):
        result = invoke(_step(parallel['jobs']['full'], 'test')['run'], index)
        assert result.returncode == 0, result.stdout + result.stderr
        ownership = json.loads((work / f'worker-{index}/ownership.json').read_bytes())
        assert ownership['remaining'] == [] and ownership['test_tmpdir_removed'] is True
    # Both schedules execute the identical real collector, recorder and audit
    # boundaries. Local sequential fixtures establish correctness only.
    for profile in ('serial', 'parallel'):
        workflow = yaml.safe_load(_profile_bytes(profile))
        command = _step(workflow['jobs']['test'], 'aggregate')['run']
        result = invoke(command)
        assert result.returncode == 0, result.stdout + result.stderr
        report = json.loads((work / 'aggregate.json').read_bytes())
        assert report['verdict'] == 'PASS'
        assert report['selected_nodeids'] == sorted(e['nodeid'] for e in plan['inventory']['selected'])
        worker = work / 'worker-0'
        result_path = worker / 'result.json'
        packet = json.loads(result_path.read_bytes())
        ownership_path = worker / 'ownership.json'
        ownership = json.loads(ownership_path.read_bytes())
        lane_path = worker / 'lane-results.json'
        lane = json.loads(lane_path.read_bytes())
        mutations = [('missing', result_path, None)]
        for state in ('failure', 'cancelled', 'skipped'):
            mutations.append((state, result_path, packet | {'trusted_job_conclusion': state}))
        mutations.extend([
            ('owner', result_path, packet | {'identity': packet['identity'] | {'run_id': 'foreign'}}),
            ('revision', result_path, packet | {'identity': packet['identity'] | {'checkout_sha': '0' * 40}}),
            ('exit', result_path, packet | {'process': packet['process'] | {'observed_exit_code': 1}}),
            ('cleanup', ownership_path, ownership | {'test_tmpdir_removed': False}),
            ('descendant', ownership_path, ownership | {'remaining': [{'pid': 1, 'start_tick': 'uncertain'}]}),
            ('reader', ownership_path, ownership | {'reader_path': '/foreign/reader.py'}),
            ('inventory', lane_path, lane | {'collected_nodeids': lane['collected_nodeids'][1:]}),
        ])
        for outcome in ('failed', 'skipped'):
            changed = copy.deepcopy(lane)
            call = next(row for row in changed['phases'] if row['phase'] == 'call')
            call['outcome'] = outcome
            mutations.append((outcome, lane_path, changed))
        for label, path, altered in mutations:
            original = path.read_bytes()
            result_before = result_path.read_bytes()
            try:
                if altered is None:
                    path.unlink()
                else:
                    path.write_bytes(_packet_bytes(altered))
                # Reach outcome semantics, rather than a first stale digest.
                if path == lane_path:
                    current = copy.deepcopy(packet)
                    current['evidence_sha256']['lane_results'] = hashlib.sha256(path.read_bytes()).hexdigest()
                    result_path.write_bytes(_packet_bytes(current))
                rejected = invoke(command)
                assert rejected.returncode != 0, label
                refusal = json.loads((work / 'aggregate.json').read_bytes())
                assert refusal['verdict'] == 'FAIL' and refusal['reasons'], label
                assert 'worker 0' in rejected.stderr or 'raw/lane disagreement' in rejected.stderr, (label, rejected.stderr)
            finally:
                path.write_bytes(original)
                result_path.write_bytes(result_before)
        changed = copy.deepcopy(plan)
        changed['execution_profile']['executors_per_vm'] = 2
        path = work / 'collection/plan.json'
        original = path.read_bytes()
        path.write_bytes(_packet_bytes(changed))
        try:
            rejected = invoke(command)
            assert rejected.returncode != 0 and 'profile' in rejected.stderr
        finally:
            path.write_bytes(original)
        assert invoke(command).returncode == 0


def test_legacy_review_refuses_resealed_receipt_and_original_authority_substitutions(tmp_path):
    source, commit, _, _, _, path = _review(tmp_path)
    original_raw = path.read_bytes()
    original = json.loads(original_raw)
    pins = json.loads((tmp_path / 'comparison-pins.json').read_bytes())
    for field, value in [('separate_operator_approval', {'status': 'approved', 'approver': 'foreign', 'expires_at': original['frozen']['controls']['expires_at']}),
                         ('protection_snapshot', original['frozen']['protection_snapshot'] | {'workflow_sha256': '0' * 64}),
                         ('target', original['frozen']['target'] | {'repository': 'foreign/repo'}),
                         ('controls', original['frozen']['controls'] | {'max_attempts_per_story': 10})]:
        receipt = copy.deepcopy(original)
        receipt['frozen'][field] = value
        receipt['receipt_sha256'] = hashlib.sha256(_packet_bytes(receipt['frozen'])).hexdigest()
        path.write_bytes(_packet_bytes(receipt))
        changed_pins = copy.deepcopy(pins)
        changed_pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
        with pytest.raises(activation.ActivationError, match='owner|protection|target|controls|snapshot'):
            _generate((source, commit, path, tmp_path / 'proposal.json', changed_pins), tmp_path / ('refused-' + field))
    path.write_bytes(original_raw)
    raw_drift = copy.deepcopy(original)
    raw_drift['receipt_sha256'] = '0' * 64
    path.write_bytes(_packet_bytes(raw_drift))
    changed_pins = copy.deepcopy(pins)
    changed_pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(activation.ActivationError, match='receipt hash'):
        _generate((source, commit, path, tmp_path / 'proposal.json', changed_pins), tmp_path / 'wrong-digest')
    path.write_bytes(original_raw)
    # A separately mapped same-byte copy preserves the immutable origin.
    reference = pins['references']['activation_review']
    original_review = Path(reference['path']).read_bytes()
    accessible = tmp_path / 'copied-legacy-review.json'
    accessible.write_bytes(original_review)
    reference['path'] = accessible.name
    _generate((source, commit, path, tmp_path / 'proposal.json', pins), tmp_path / 'mapped-positive')
    changed = json.loads(original_review)
    changed['authority']['execution_authorized'] = True
    accessible.write_bytes(_packet_bytes(changed))
    # Re-pin all hashes while keeping their actual original review semantics.
    reference['sha256'] = hashlib.sha256(accessible.read_bytes()).hexdigest()
    receipt = copy.deepcopy(original)
    receipt['frozen']['activation_review']['review_packet_sha256'] = reference['sha256']
    receipt['receipt_sha256'] = hashlib.sha256(_packet_bytes(receipt['frozen'])).hexdigest()
    path.write_bytes(_packet_bytes(receipt))
    pins['receipt_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(activation.ActivationError, match='unauthorized action'):
        _generate((source, commit, path, tmp_path / 'proposal.json', pins), tmp_path / 'forged-activation')


def test_exact_source_and_genuine_proposal_refuse_even_with_resealed_pins(tmp_path):
    inputs = _qualification_inputs(tmp_path)
    source, commit, receipt, proposal, pins = inputs
    _generate(inputs, tmp_path / 'positive')
    lock = source / 'uv.lock'
    lock.write_bytes(b'actual fixture lock\n')
    _git(source, 'add', '.')
    _git(source, 'commit', '-qm', 'separately corrected lock')
    # A different immutable source cannot be admitted by HEAD or bare ancestry.
    with pytest.raises(activation.ActivationError, match='working source'):
        _generate(inputs, tmp_path / 'wrong-source')
    _git(source, 'reset', '--hard', commit)
    original = proposal.read_bytes()
    changed = json.loads(original)
    changed['approval']['approved_by'] = 'candidate-declared-owner'
    proposal.write_bytes(_packet_bytes(changed))
    pins['proposal_sha256'] = hashlib.sha256(proposal.read_bytes()).hexdigest()
    with pytest.raises(activation.ActivationError, match='approval bytes or owner'):
        _generate(inputs, tmp_path / 'wrong-proposal')
