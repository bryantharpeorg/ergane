"""Current documentation is executable reference; history keeps its own contract.

These checks import parsers/loaders only. They never dispatch, deploy, query a
production store or execute the shell commands printed in a guide.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

import pytest

from factory.cli.main import _build_parser
from scripts.docs_audit import (
    ROOT, build_inventory, command_examples, example_errors, link_errors, metadata,
)
from scripts.docs_cli_reference import render
from tests.target_repo import git


CURRENT = metadata()['active_documents']


def test_complete_cli_reference_is_generated_from_current_parser():
    assert (ROOT / 'docs/cli/options.md').read_text() == render()


@pytest.mark.parametrize('document', CURRENT)
def test_current_reference_links_anchors_and_images_resolve(document):
    assert not link_errors(ROOT / document)


@pytest.mark.parametrize('document', CURRENT)
def test_current_fenced_commands_parse_without_running_handlers(document):
    errors, _ = example_errors(ROOT / document, _build_parser())
    assert not errors, '\n'.join(errors)


def test_every_noun_has_a_guide_and_a_navigation_link():
    import argparse
    parser = _build_parser()
    index = (ROOT / 'docs/cli/README.md').read_text()
    nouns = next(a.choices for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert nouns
    for name in nouns:
        assert (ROOT / 'docs/cli' / f'{name}.md').is_file(), name
        assert f'({name}.md)' in index, name


def test_link_guard_detects_missing_paths_and_anchors(tmp_path):
    target = tmp_path / 'target.md'
    target.write_text('# A valid heading\n')
    page = tmp_path / 'page.md'
    page.write_text('[valid](target.md#a-valid-heading)\n')
    assert not link_errors(page, tmp_path)
    page.write_text('[bad anchor](target.md#does-not-exist)\n![bad image](missing.svg)\n')
    errors = link_errors(page, tmp_path)
    assert any('missing anchor' in e for e in errors)
    assert any('missing link' in e for e in errors)


@pytest.mark.parametrize('markup', [
    '[guide](<target file.md#a-valid-heading>)',
    '[guide](target.md#a-valid-heading "Double quoted title")',
    "[guide](target.md#a-valid-heading 'Single quoted title')",
    '[guide](target.md#a-valid-heading (Parenthesized title))',
    '[guide](target(nested(pair)).md#a-valid-heading)',
    r'[guide](target\(nested\(pair\)\).md#a-valid-heading)',
    '![diagram](<target file.md#a-valid-heading> "Caption")',
])
def test_link_guard_checks_complete_markdown_destinations(tmp_path, markup):
    for name in ('target file.md', 'target.md', 'target(nested(pair)).md'):
        (tmp_path/name).write_text('# A valid heading\n')
    page=tmp_path/'page.md'
    page.write_text(markup+'\n')
    assert not link_errors(page,tmp_path)
    page.write_text(markup.replace('a-valid-heading','absent-heading')+'\n')
    assert any('missing anchor' in error for error in link_errors(page,tmp_path))
    page.write_text(markup.replace('target','missing')+'\n')
    assert any('missing link' in error for error in link_errors(page,tmp_path))


def test_reference_links_resolve_labels_and_report_missing_definitions(tmp_path):
    (tmp_path/'target file.md').write_text('# A heading\n')
    page=tmp_path/'page.md'
    page.write_text(
        '[full][  My  Guide ]\n![image][My Guide]\n[My Guide][]\n[My Guide]\n\n'
        '[my guide]: <target file.md#a-heading> \'Title\'\n'
    )
    assert not link_errors(page,tmp_path)
    page.write_text('[full][unresolved]\n[collapsed][]\n')
    errors=link_errors(page,tmp_path)
    assert any('undefined reference: unresolved' in error for error in errors)
    assert any('undefined reference: collapsed' in error for error in errors)
    page.write_text('[full][guide]\n\n[guide]: <target file.md#missing> "Title"\n')
    assert any('missing anchor' in error for error in link_errors(page,tmp_path))


def test_reference_guard_ignores_literal_code_and_bracketed_prose(tmp_path):
    page=tmp_path/'page.md'
    page.write_text(
        '[ordinary prose]\n`[example][not-a-reference]`\n'
        '``[code with ` inside][also-not-a-reference]``\n'
        '```markdown\n[example][missing]\n```\n'
        r'\[escaped][ordinary]'+'\n'
    )
    assert not link_errors(page,tmp_path)


def test_inventory_uses_owning_spec_state_for_every_companion(tmp_path,monkeypatch):
    import scripts.docs_audit as audit
    documents={
        'specs/001-landed/spec.md':'---\nstate: "landed" # declaration\n---\n# Spec\n',
        'specs/001-landed/plan.md':'# Plan\n',
        'specs/001-landed/tasks.md':'# Tasks\n',
        'specs/001-landed/contracts/api.md':'# Contract\nstate: draft\n',
        'specs/002-draft/spec.md':'---\nstate: draft\n---\n```yaml\nstate: landed\n```\n',
        'specs/002-draft/plan.md':'# Plan\nstate: landed\n',
        'specs/002-draft/tasks.md':'# Tasks\n',
        'docs/cli/options.md':'# Generated options\n',
        'LICENSE':'License terms\n',
        'THIRD_PARTY_NOTICES.md':'Attribution terms\n',
    }
    for name,text in documents.items():
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
    monkeypatch.setattr(audit,'ROOT',tmp_path)
    monkeypatch.setattr(audit,'git',lambda *args: (
        ''.join(f'100644 blob abc\t{name}\n' for name in documents)
        if args[0]=='ls-tree' else '\n'.join(documents)
    ))
    data={'source_revision':'fixture','review_date':'2026-09-26',
          'active_documents':['docs/cli/options.md','THIRD_PARTY_NOTICES.md'],'issues':[]}
    inventory=build_inventory(data)
    rows={row['path']:row for row in inventory['documents']}
    for name in documents:
        if name.startswith('specs/001-landed/'):
            assert rows[name]['classification']=='historical evidence',name
        elif name.startswith('specs/002-draft/'):
            assert rows[name]['classification']=='proposal',name
    assert rows['docs/cli/options.md']['classification']=='generated output'
    assert rows['docs/cli/options.md']['canonical_source']=='scripts/docs_cli_reference.py'
    for name in ('LICENSE','THIRD_PARTY_NOTICES.md'):
        assert rows[name]['classification']=='legal notice'


def test_inventory_retains_visual_sources_and_canonical_skill_aliases(tmp_path,monkeypatch):
    import scripts.docs_audit as audit
    names=[
        'docs/engineering-overview/render.py',
        'docs/engineering-overview/figures/render_figures.py',
        'docs/engineering-overview/figures/01-example.svg',
        'docs/engineering-overview/ergane-logo.svg',
        'docs/engineering-overview/overview.css',
        'docs/engineering-overview/overview.js',
        'docs/engineering-overview/artifact-sources.json',
        '.agents/skills/example/SKILL.md',
    ]
    for name in names:
        path=tmp_path/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('')
    alias=tmp_path/'.claude/skills/example';alias.parent.mkdir(parents=True)
    alias.symlink_to('../../.agents/skills/example')
    names.append('.claude/skills/example')
    monkeypatch.setattr(audit,'ROOT',tmp_path)
    monkeypatch.setattr(audit,'git',lambda *args: '' if args[0]=='ls-tree' else '\n'.join(names))
    inventory=build_inventory({'source_revision':'fixture','review_date':'2026-09-26',
                               'active_documents':[],'issues':[]})
    assets={row['path']:row for row in inventory['documentation_assets']}
    assert set(assets)==set(names)-{'.agents/skills/example/SKILL.md'}
    assert assets['.claude/skills/example']['canonical_source']=='.agents/skills/example'
    assert assets['.claude/skills/example']['validation']=='Alias target exists'
    assert assets['docs/engineering-overview/figures/01-example.svg']['canonical_source']=='docs/engineering-overview/figures/render_figures.py'
    assert assets['docs/engineering-overview/ergane-logo.svg']['classification']=='vendored branding'


def test_audit_artifacts_detect_staleness_and_include_first_history_page(tmp_path,monkeypatch):
    import scripts.docs_audit as audit
    record=tmp_path/'docs/old-report.md'
    record.parent.mkdir(parents=True)
    record.write_text('# Recorded result\n')
    monkeypatch.setattr(audit,'ROOT',tmp_path)
    monkeypatch.setattr(audit,'git',lambda *args: '' if args[0]=='ls-tree' else '\n'.join(
        sorted(str(path.relative_to(tmp_path)) for path in tmp_path.rglob('*') if path.is_file())
    ))
    data={'source_revision':'fixture','review_date':'2026-09-26',
          'active_documents':['docs/history.md'],'issues':[]}
    _,errors=audit.audit_artifacts(data)
    assert len(errors)==2
    inventory,errors=audit.audit_artifacts(data,write=True)
    assert not errors
    assert 'docs/history.md' in {row['path'] for row in inventory['documents']}
    assert not audit.audit_artifacts(data)[1]
    # Headings are history content, even when the inventory metadata is unchanged.
    record.write_text('# Changed record title\n')
    assert any('history.md' in error for error in audit.audit_artifacts(data)[1])
    audit.audit_artifacts(data,write=True)
    (tmp_path/'docs/new-report.md').write_text('# Newly discovered record\n')
    errors=audit.audit_artifacts(data)[1]
    assert len(errors)==2
    assert any('inventory.json' in error for error in errors)


def test_audit_draft_snapshot_changes_only_with_an_explicit_root(tmp_path,monkeypatch):
    import scripts.docs_audit as audit
    monkeypatch.setattr(audit,'ROOT',tmp_path)
    monkeypatch.setattr(audit,'build_inventory',lambda data: {
        'source_revision':'fixture','documents':[],
    })
    observed=[]
    def draft_inventory(root):
        observed.append(root)
        return {'documents':[{'path':'new-draft.md'}]}
    monkeypatch.setattr(audit,'draft_inventory',draft_inventory)
    snapshot=tmp_path/'docs/audit/local-drafts.json'
    snapshot.parent.mkdir(parents=True)
    snapshot.write_text('Frozen local snapshot\n')
    audit.audit_artifacts({},write=True)
    assert not audit.audit_artifacts({})[1]
    assert not observed
    assert snapshot.read_text()=='Frozen local snapshot\n'
    draft_root=tmp_path/'other-checkout'
    errors=audit.audit_artifacts({},draft_root=draft_root)[1]
    assert len(errors)==1 and 'local-drafts.json' in errors[0]
    assert snapshot.read_text()=='Frozen local snapshot\n'
    audit.audit_artifacts({},write=True,draft_root=draft_root)
    assert json.loads(snapshot.read_text())=={'documents':[{'path':'new-draft.md'}]}
    assert not audit.audit_artifacts({},draft_root=draft_root)[1]
    assert observed==[draft_root]*3


def test_command_guard_keeps_paths_values_and_continuations():
    text = '```bash\nergane spec derive specs/example \\\n  --target-repo "$PWD" --json | jq .\n```\n'
    examples = command_examples(text)
    assert examples == [['ergane','spec','derive','specs/example','--target-repo','$PWD','--json']]
    parser = _build_parser()
    parser.parse_args(examples[0][1:])
    with pytest.raises(SystemExit):
        parser.parse_args(examples[0][1:] + ['--nonexistent-documentation-option'])


def test_footnote_prose_is_not_a_reference_link(tmp_path):
    page = tmp_path/'page.md'
    page.write_text('A statement.[^evidence]\n\n[^evidence]: Observed by the operator.\n')
    assert not link_errors(page,tmp_path)


def test_worked_spec_trio_validates_in_an_isolated_target(tmp_path, monkeypatch):
    from factory.spec import validate_spec
    target = tmp_path / 'target'
    spec_dir = target / 'specs/001-greeting'
    spec_dir.mkdir(parents=True)
    page = (ROOT / 'docs/spec-authoring.md').read_text()
    for name in ('spec.md', 'plan.md', 'tasks.md'):
        section = page.split(f'### `{name}`',1)[1]
        match = re.search(r'\n(`{3,4})markdown\n(.*?)\n\1(?:\n|$)', section, re.S)
        assert match, name
        (spec_dir/name).write_text(match[2]+'\n')
    (target/'ergane.yaml').write_text('version: 1\nruntime: bwrap\ngates:\n  test: "python -m pytest -q"\n')
    # Ignore operator signing, hook and template settings for every Git command.
    git(target,'init','-q')
    git(target,'add','.')
    git(target,'commit','-qm','Seed documented trio')
    for key in ('ERGANE_PERSONAS_PATH','FACTORY_PERSONAS_PATH'):
        monkeypatch.setenv(key,str(ROOT/'personas.example.yaml'))
    report = validate_spec(spec_dir, target_repo=str(target), specs_root=str(target/'specs'))
    assert report.verdict == 'pass', report
    assert not report.refusals
    assert not report.advisories


def test_portable_overview_matches_its_declared_source_hashes():
    root=ROOT/'docs'
    manifest=json.loads((root/'engineering-overview/artifact-sources.json').read_text())
    assert manifest['inputs']
    for name, expected in manifest['inputs'].items():
        assert hashlib.sha256((root/name).read_bytes()).hexdigest() == expected, name
    assert hashlib.sha256((root/'engineering-overview.html').read_bytes()).hexdigest() == manifest['output_sha256']


def test_portable_overview_embeds_runtime_assets_and_has_unique_ids():
    from html.parser import HTMLParser
    class Page(HTMLParser):
        def __init__(self):
            super().__init__(); self.ids=[]; self.runtime=[]; self.images=[]
        def handle_starttag(self, tag, attrs):
            a=dict(attrs)
            if 'id' in a: self.ids.append(a['id'])
            if tag=='script' and a.get('src'): self.runtime.append(a['src'])
            if tag=='link' and a.get('rel')=='stylesheet': self.runtime.append(a.get('href'))
            if tag=='img': self.images.append(a)
    page=Page(); page.feed((ROOT/'docs/engineering-overview.html').read_text())
    assert page.ids and len(page.ids)==len(set(page.ids))
    assert not page.runtime
    assert all(i.get('alt') and i.get('src','').startswith('data:') for i in page.images)


@pytest.mark.parametrize('name', ['control-plane', 'personas', 'manifest-v1', 'manifest-v2'])
def test_documented_configuration_examples_load_without_services(name, tmp_path):
    from factory.config import load_personas
    from factory.controlplane.config import parse_controlplane_config
    from factory.verify.factory_yaml import parse_factory_config
    page=(ROOT/'docs/configuration.md').read_text()
    examples=dict((label, body) for label, body in re.findall(
        r'```(?:yaml|toml)\n# example: ([\w-]+)\n(.*?)\n```',page,re.S))
    assert name in examples
    if name=='control-plane':
        result=parse_controlplane_config(examples[name])
        assert result.llm.mode=='gateway'
    elif name=='personas':
        path=tmp_path/'personas.yaml'; path.write_text(examples[name])
        result=load_personas(path)
        assert {'implementer','debugger','judge'} <= result.keys()
    else:
        result=parse_factory_config(examples[name])
        assert result.version==int(name[-1])
        assert 'test' in result.gates


def test_inventory_covers_structured_contracts_graphs_and_raw_evidence():
    from scripts.docs_audit import build_inventory, metadata, git, DOC_SUFFIXES
    inventory=build_inventory(metadata())
    assets={row['path'] for row in inventory['documentation_assets']}
    baseline=metadata()['source_revision']
    expected={p for p in git('ls-tree','-r','--name-only',baseline,'docs','specs').splitlines() if Path(p).suffix not in DOC_SUFFIXES}
    assert expected and expected <= assets, sorted(expected-assets)
