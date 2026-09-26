#!/usr/bin/env python3
"""Inventory documentation and check current-guide links/examples, without handlers.

Run from a checkout: python scripts/docs_audit.py [--write] [--draft-root PATH].
The optional draft root is read only. --write updates only docs/audit outputs.
No network, environment loading, agent execution or service calls are performed.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import hashlib
from html import unescape
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import shlex
import string
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
COVERAGE = ROOT / 'docs/audit/coverage.json'
DOC_SUFFIXES = {'.md', '.txt', '.html', '.rst', '.adoc', '.mdx'}
FENCES = re.compile(r'^(`{3,}|~{3,})([^\n]*)\n(.*?)^\1\s*$', re.M | re.S)


def git(*args: str, root: Path = ROOT) -> str:
    return subprocess.check_output(['git', '-C', str(root), *args], text=True)


def metadata() -> dict:
    return json.loads(COVERAGE.read_text())


def without_fences(text: str) -> str:
    return FENCES.sub('', text)


class HTMLReferences(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.targets: list[str] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list) -> None:
        for key, value in attrs:
            if key in {'href', 'src'} and value:
                self.targets.append(value)
            if key == 'id' and value:
                self.ids.add(value)


def anchors(path: Path) -> set[str]:
    text = path.read_text(errors='replace')
    html = HTMLReferences()
    html.feed(without_fences(text) if path.suffix != '.html' else text)
    result = html.ids
    if path.suffix == '.html':
        return result
    counts: Counter = Counter()
    for heading in re.findall(r'^#{1,6}\s+(.+?)\s*#*$', without_fences(text), re.M):
        label = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', heading)
        label = re.sub(r'<[^>]+>', '', unescape(label)).lower()
        slug = re.sub(r'[^\w\- ]', '', label).replace(' ', '-')
        count = counts[slug]
        counts[slug] += 1
        result.add(slug + (f'-{count}' if count else ''))
    return result


def _markdown_unescape(value: str) -> str:
    return re.sub(r'\\([' + re.escape(string.punctuation) + r'])', r'\1', value)


def _label_end(text: str, start: int) -> int | None:
    """Find a balanced link label, respecting escaped brackets."""
    depth = 1
    index = start + 1
    while index < len(text):
        char = text[index]
        if char == '\\':
            index += 2
            continue
        if char == '[':
            depth += 1
        elif char == ']':
            depth -= 1
            if not depth:
                return index
        index += 1
    return None


def _destination(text: str, start: int) -> tuple[str, int] | None:
    """Read an angle destination or a bare destination with balanced parentheses."""
    index = start
    if index < len(text) and text[index] == '<':
        index += 1
        while index < len(text):
            if text[index] == '\\':
                index += 2
                continue
            if text[index] == '>':
                return _markdown_unescape(text[start + 1:index]), index + 1
            if text[index] in {'\n', '<'}:
                return None
            index += 1
        return None
    depth = 0
    while index < len(text):
        char = text[index]
        if char == '\\':
            index += 2
            continue
        if char.isspace() or (char == ')' and not depth):
            break
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
        index += 1
    if depth:
        return None
    return _markdown_unescape(text[start:index]), index


def _inline_destination(text: str, opening: int) -> tuple[str, int] | None:
    index = opening + 1
    while index < len(text) and text[index].isspace():
        index += 1
    result = _destination(text, index)
    if result is None:
        return None
    destination, end = result
    index = end
    while index < len(text) and text[index].isspace():
        index += 1
    # Optional titles are separated from the destination by whitespace.
    if index > end and index < len(text) and text[index] in {'"', "'", '('}:
        closing = ')' if text[index] == '(' else text[index]
        index += 1
        while index < len(text):
            if text[index] == '\\':
                index += 2
            elif text[index] == closing:
                index += 1
                break
            else:
                index += 1
        else:
            return None
        while index < len(text) and text[index].isspace():
            index += 1
    if index < len(text) and text[index] == ')':
        return destination, index + 1
    return None


def markdown_references(text: str) -> tuple[list[str], set[str]]:
    """Extract local/remote targets and unresolved explicit reference labels.

    Full and collapsed references must resolve. Shortcut labels are links only
    when a matching definition exists; ordinary bracketed prose stays prose.
    """
    clean = without_fences(text)
    clean = re.sub(r'(`+)([^`]|(?!\1)`)*?\1', '', clean)
    definitions: dict[str, str] = {}
    targets: list[str] = []
    lines = []

    def label_key(label: str) -> str:
        return ' '.join(_markdown_unescape(label).split()).casefold()

    for line in clean.splitlines(keepends=True):
        definition = re.match(r'^ {0,3}\[(?!\^)((?:\\.|[^\]\\])+)\]:[ \t]*(.*)', line)
        if definition:
            parsed = _destination(definition[2], 0)
            if parsed is not None and parsed[0]:
                # Markdown gives the first definition ownership of a label.
                definitions.setdefault(label_key(definition[1]), parsed[0])
                targets.append(parsed[0])
                lines.append('\n')
                continue
        lines.append(line)
    clean = ''.join(lines)
    missing: set[str] = set()
    index = 0
    while index < len(clean):
        if clean[index] == '\\':
            index += 2
            continue
        if clean[index] != '[':
            index += 1
            continue
        end = _label_end(clean, index)
        if end is None:
            index += 1
            continue
        label = clean[index + 1:end]
        following = end + 1
        if label.startswith('^'):
            index = following
            continue
        if following < len(clean) and clean[following] == '(':
            parsed = _inline_destination(clean, following)
            if parsed is not None:
                targets.append(parsed[0])
                index = parsed[1]
                continue
        if following < len(clean) and clean[following] == '[':
            reference_end = _label_end(clean, following)
            if reference_end is not None:
                reference = clean[following + 1:reference_end] or label
                key = label_key(reference)
                if key in definitions:
                    targets.append(definitions[key])
                else:
                    missing.add(reference)
                index = reference_end + 1
                continue
        key = label_key(label)
        if key in definitions:
            targets.append(definitions[key])
        index = following
    return targets, missing


def link_errors(path: Path, root: Path = ROOT) -> list[str]:
    text = path.read_text(errors='replace')
    clean = without_fences(text)
    html = HTMLReferences()
    html.feed(text if path.suffix == '.html' else clean)
    targets = html.targets
    errors = []
    if path.suffix != '.html':
        markdown_targets, missing = markdown_references(text)
        targets += markdown_targets
        errors.extend(f'{path.relative_to(root)}: undefined reference: {label}'
                      for label in sorted(missing))
    for target in targets:
        parts = urlsplit(unescape(target))
        if parts.scheme or parts.netloc:
            continue
        relative = unquote(parts.path)
        dest = (path.parent / relative).resolve() if relative else path.resolve()
        if not dest.is_relative_to(root.resolve()):
            errors.append(f'{path.relative_to(root)}: link escapes repository: {target}')
        elif not dest.exists():
            errors.append(f'{path.relative_to(root)}: missing link: {target}')
        elif parts.fragment and dest.is_file() and dest.suffix in {'.md', '.html'}:
            if unquote(parts.fragment) not in anchors(dest):
                errors.append(f'{path.relative_to(root)}: missing anchor: {target}')
    return sorted(set(errors))


def command_examples(text: str) -> list[list[str]]:
    examples = []
    for match in FENCES.finditer(text):
        if match[2].strip().lower() not in {'bash', 'sh', 'shell', 'console'}:
            continue
        block = re.sub(r'\\\n\s*', ' ', match[3])
        for line in block.splitlines():
            line = line.strip().removeprefix('$ ')
            if not line or line.startswith('#'):
                continue
            argv = shlex.split(line, comments=True)
            while argv and re.match(r'^\w+=', argv[0]):
                argv.pop(0)
            if argv[:2] == ['uv', 'run']:
                argv = argv[2:]
            if argv and argv[0] == 'ergane':
                # Shell redirection/pipeline belongs to the shell, not argparse.
                boundary = next((i for i, word in enumerate(argv) if word in {'|', '>', '>>', '2>', '2>>', '&&', ';'}), len(argv))
                examples.append(argv[:boundary])
    return examples


def example_errors(path: Path, parser: argparse.ArgumentParser) -> tuple[list[str], int]:
    errors = []
    try:
        examples = command_examples(path.read_text())
    except ValueError as exc:
        return [f'{path.relative_to(ROOT)}: shell example: {exc}'], 0
    for argv in examples:
        stream = io.StringIO()
        try:
            with redirect_stderr(stream), redirect_stdout(stream):
                parser.parse_args(argv[1:])
        except SystemExit as exc:
            if exc.code:
                errors.append(f'{path.relative_to(ROOT)}: {shlex.join(argv)}: {stream.getvalue().strip().splitlines()[-1]}')
    return errors, len(examples)


def frontmatter_state(text: str) -> str | None:
    """Read only the owning spec's top-level frontmatter, never quoted examples."""
    frontmatter = re.match(r'\A---[ \t]*\n(.*?)^---[ \t]*(?:\n|$)', text, re.M | re.S)
    if frontmatter is None:
        return None
    states = re.findall(r'^state:[ \t]*(?:"([^"\n]+)"|\'([^\'\n]+)\'|([^\s#]+))', frontmatter[1], re.M)
    return next((value for value in states[0] if value), None) if len(states) == 1 else None


def classification(path: str, active: set[str], text: str,
                   *, spec_state: str | None = None) -> tuple[str, str, str]:
    if path in {'LICENSE', 'THIRD_PARTY_NOTICES.md'}:
        return 'legal notice', 'All audiences', 'Preserve license and attribution terms; audit links and provenance without rewriting legal text.'
    if '/fixtures/' in path or path.startswith('tests/'):
        return 'test fixture', 'Developers', 'Preserve fixture/evidence semantics; see its owning tests.'
    if path in {'AGENTS.md','CLAUDE.md','default_floor.md','ralph/PROMPT.md'} or path.startswith(('.agents/', '.claude/', '.specify/')):
        return 'instruction', 'Operators and implementers', 'Preserve active bytes; review proposed changes separately.'
    if path.startswith('specs/'):
        if spec_state == 'landed' or any(x in path for x in ('/evidence/', 'attempt-report')):
            return 'historical evidence', 'Operators and maintainers', 'Preserve dated/landed evidence and immutable story identity.'
        return 'proposal', 'Spec authors and implementers', 'Preserve declared intent; structural audit only, separate refinement for changes.'
    if path == 'docs/cli/options.md' or path.endswith('.html') or '/figures/' in path:
        return 'generated output', 'All audiences', 'Regenerate current output from its source; preserve historical renderings.'
    if path == 'docs/instruction-amendments.md':
        return 'proposal', 'Operator', 'Review concrete amendments separately; not active policy.'
    if path in active:
        return 'current guidance', 'All audiences', 'Maintain canonical guide; validate links, examples and source claims.'
    if path.endswith('README.md'):
        return 'current guidance', 'Developers', 'Retain focused local guide; check paths and owning source.'
    if any(x in path.lower() for x in ('plan', 'proposal', 'brief', 'design', 'requirements')):
        return 'proposal', 'Operators and maintainers', 'Keep original review scope; do not present as accepted implementation.'
    return 'historical evidence', 'Operators and maintainers', 'Retain original facts, dates and qualification limits; index as history.'


def build_inventory(data: dict) -> dict:
    revision = data['source_revision']
    baseline = {line.split('\t', 1)[1]: line.split()[2]
                for line in git('ls-tree','-r',revision).splitlines() if '\t' in line}
    work = set(git('ls-files','--cached','--others','--exclude-standard').splitlines())
    documents = sorted(p for p in work | baseline.keys()
                       if Path(p).suffix in DOC_SUFFIXES or p == 'LICENSE')
    active = set(data['active_documents'])
    spec_states = {}
    for name in documents:
        parts = Path(name).parts
        if len(parts) == 3 and parts[0] == 'specs' and parts[2] == 'spec.md':
            path = ROOT / name
            if path.is_file():
                spec_states[parts[1]] = frontmatter_state(path.read_text(errors='replace'))
    issues = {p: [x['id'] for x in data['issues'] if p in x['paths']]
              for p in documents}
    rows = []
    for name in documents:
        path = ROOT / name
        if not path.is_file():
            continue
        text = path.read_text(errors='replace')
        parts = Path(name).parts
        state = spec_states.get(parts[1]) if len(parts) > 1 and parts[0] == 'specs' else None
        kind, audience, action = classification(name, active, text, spec_state=state)
        canonical = name
        if path.is_symlink():
            canonical = str(path.resolve().relative_to(ROOT))
        elif name == 'docs/engineering-overview.html':
            canonical = 'docs/engineering-overview.md'
        elif name == 'docs/cli/options.md':
            canonical = 'scripts/docs_cli_reference.py'
        rows.append(dict(path=name, classification=kind, audience=audience,
                         authority=('normative' if name == '.specify/memory/constitution.md' else
                                    'immutable decision log' if name == 'docs/decisions.md' else
                                    'runtime intent' if name.startswith('specs/') else
                                    'instruction' if kind == 'instruction' else 'descriptive/evidence'),
                         source_revision=revision if name in baseline else 'documentation-refresh',
                         baseline_blob=baseline.get(name), canonical_source=canonical,
                         issues=issues[name], missing_coverage=('See linked audit issues' if issues[name] else 'No gap identified by structural classification'),
                         disposition=action,
                         validation=('Current-guide links and fenced CLI examples; source review in coverage matrix' if name in active else
                                     'Path/classification/companion audit; historical and instruction bytes preserved')))
    source_rows=[]
    for name in sorted(work):
        path=ROOT/name
        if name.startswith(('factory/', 'scripts/', '.github/', 'container/', '.agents/', '.specify/', 'ralph/')) or name in {'ergane.yaml','factory.yaml','personas.example.yaml','pyproject.toml'}:
            if path.suffix not in {'.py','.yaml','.yml','.toml','.sh','.json','.profile'} and name not in {'scripts/gate-commit','scripts/hooks/pre-push'}:
                continue
            symbols=[]
            if path.suffix=='.py':
                tree=ast.parse(path.read_text())
                for node in ast.walk(tree):
                    if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and ast.get_docstring(node):
                        symbols.append(getattr(node,'name','<module>'))
            source_rows.append(dict(path=name,classification='source documentation',audience='Developers',authority='implementation',
                source_revision=revision if name in baseline else 'documentation-refresh',canonical_source=name,
                issues=[x['id'] for x in data['issues'] if name in x['paths']],
                missing_coverage='See topic map; internal symbols are source reference, not a supported public API by default',
                documented_symbols=symbols,disposition='Retain runtime bytes; guide contracts cite source symbols; discrepancies recorded separately',
                validation='Static source inventory; reviewed integration contracts listed in coverage matrix'))
    assets=[]
    for name in sorted(work):
        path=ROOT/name
        if name.startswith('.claude/skills/') and path.is_symlink():
            resolved=path.resolve()
            canonical=str(resolved.relative_to(ROOT)) if resolved.is_relative_to(ROOT) else str(resolved)
            assets.append(dict(path=name,classification='compatibility alias',authority='instruction',
                canonical_source=canonical,source_revision=revision if name in baseline else 'documentation-refresh',
                disposition='Preserve alias to the canonical skill; edit instructions only through their owner.',
                validation='Alias target exists' if path.exists() else 'Missing alias target'))
            continue
        # Structured contracts, frozen graphs and raw qualification evidence
        # are part of the corpus even though they are not prose files.
        if not name.startswith(('docs/', 'specs/')) or path.suffix in DOC_SUFFIXES:
            continue
        if not path.is_file():
            continue
        kind='structured documentation/evidence'
        canonical=name
        disposition='Preserve contract or evidence bytes; source review is recorded at its owning guide/spec.'
        validation='Structural inventory only; no execution or reinterpretation of recorded evidence.'
        if name.startswith('docs/audit/'):
            kind='audit data'
            canonical='scripts/docs_audit.py' if name.endswith(('inventory.json','local-drafts.json')) else name
        elif name.startswith('specs/') and path.name=='workgraph.json':
            kind='compiled graph'
            canonical=str(path.relative_to(ROOT).parent/'spec.md')
        elif '/contracts/' in name:
            kind='interface contract'
        elif path.suffix in {'.svg','.css','.js','.png','.jpg','.jpeg','.webp','.gif'}:
            kind='visual source asset'
        if name.startswith('docs/engineering-overview/figures/') and path.suffix=='.svg':
            kind='generated diagram'
            canonical='docs/engineering-overview/figures/render_figures.py'
        elif name in {'docs/engineering-overview/ergane-logo.svg','docs/engineering-overview/ergane-owl.svg'}:
            kind='vendored branding'
        elif name=='docs/engineering-overview/artifact-sources.json':
            kind='generated artifact manifest'
            canonical='docs/engineering-overview/render.py'
        elif path.suffix=='.py' and name.startswith('docs/engineering-overview/'):
            kind='renderer source'
        if name.startswith('docs/engineering-overview/'):
            disposition='Maintain canonical source; regenerate derived output and preserve supplied branding provenance.'
            validation='Overview input/output hash manifest and renderer parity for incorporated visual assets'
        assets.append(dict(path=name,classification=kind,authority='source/evidence',audience='Operators and developers',
            canonical_source=canonical,source_revision=revision if name in baseline else 'documentation-refresh',
            issues=[x['id'] for x in data['issues'] if name in x['paths']],
            missing_coverage='Source qualification is retained, not re-executed by this inventory.',
            disposition=disposition,validation=validation))
    companions=[]
    for name in documents:
        if name.startswith('specs/') and name.endswith('/spec.md'):
            parent=Path(name).parent
            missing=[x for x in ('plan.md','tasks.md') if not (ROOT/parent/x).is_file()]
            if missing:
                text=(ROOT/name).read_text()
                state=frontmatter_state(text)
                companions.append(dict(spec=str(parent),state=state or 'undeclared',missing=missing,
                    disposition='Record incomplete trio; preserve declared state and historical scope. Complete only during separately authorized refinement before dispatch.'))
    return dict(source_revision=revision,review_date=data['review_date'],
                method='Exhaustive path/classification/source-docstring/companion inventory with visual assets and compatibility aliases; semantic review concentrated on current canonical guides. This is not a claim of line-by-line revalidation of historical evidence.',
                documents=rows,source_documentation=source_rows,documentation_assets=assets,missing_spec_companions=companions)


def draft_inventory(root: Path) -> dict:
    rows=[]
    for name in sorted(git('ls-files','--others','--exclude-standard',root=root).splitlines()):
        if name.startswith(('.operator-worktrees/','.factory-tmp/')) or Path(name).suffix not in DOC_SUFFIXES:
            continue
        path=root/name
        if not path.is_file():
            continue
        rows.append(dict(path=name,classification='local draft',audience='Operator',authority='unreviewed unless explicitly incorporated',
            source_revision='local untracked snapshot',canonical_source=name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            issues=['DOC-012'] if name.startswith('docs/engineering-overview') else [],missing_coverage='Local draft is not evidence of published coverage',
            disposition='Reviewed and incorporated with source assets' if name.startswith('docs/engineering-overview') else 'Preserved in original checkout; no wholesale import',
            validation='Metadata and content fingerprint only; incorporated overview reviewed separately'))
    return dict(review_date=metadata()['review_date'],method='Read-only inventory of local untracked document paths; no private contents copied.',documents=rows)


def history_index(inventory: dict) -> str:
    lines = ['# History and evidence index', '',
             'Indexed at the documentation source revision `' + inventory['source_revision'][:10] + '`.',
             'These records retain their original paths and claims. Dates and qualification',
             'limits belong to the record; a historical result does not establish current behavior.',
             'Use the [manual](README.md) for current procedures and [audit](documentation-audit.md)',
             'for the complete inventory and dispositions.', '',
             'The [decision log](decisions.md) is immutable. Disambiguate repeated identifiers',
             'by title and date; do not renumber them. [Release notes](releases/README.md)',
             'describe published support. The [spec corpus](../specs/) and its evidence are',
             'indexed individually in [the inventory](audit/inventory.json).', '']
    for kind, title in [('historical evidence', 'Recorded evidence and qualification'), ('proposal', 'Plans and proposals')]:
        lines += ['## ' + title, '', '| Record | Path |', '| --- | --- |']
        for row in inventory['documents']:
            name = row['path']
            if row['classification'] != kind or not name.startswith('docs/') or name == 'docs/decisions.md':
                continue
            text = (ROOT / name).read_text(errors='replace')
            heading = re.search(r'^#\s+(.+)$', text, re.M)
            label = (heading[1] if heading else Path(name).stem).replace('|', '/').replace('[', '').replace(']', '')
            lines.append(f"| [{label}]({name.removeprefix('docs/')}) | `{name}` |")
        lines.append('')
    return '\n'.join(lines)


def audit_artifacts(data: dict, *, write: bool = False,
                    draft_root: Path | None = None) -> tuple[dict, list[str]]:
    """Generate or compare deterministic outputs; keep local draft snapshots frozen."""
    inventory = build_inventory(data)
    history = ROOT / 'docs/history.md'
    if write:
        reserved = [ROOT / 'docs/audit/inventory.json']
        if draft_root is not None:
            reserved.append(ROOT / 'docs/audit/local-drafts.json')
        for output in reserved:
            output.parent.mkdir(parents=True, exist_ok=True)
            if not output.exists():
                output.write_text('{}\n')
        history.parent.mkdir(parents=True, exist_ok=True)
        history.write_text(history_index(inventory))
        # A first generation includes its history and structured output paths.
        inventory = build_inventory(data)
    outputs = {
        history: history_index(inventory),
        ROOT / 'docs/audit/inventory.json': json.dumps(inventory, indent=2) + '\n',
    }
    if draft_root is not None:
        outputs[ROOT / 'docs/audit/local-drafts.json'] = (
            json.dumps(draft_inventory(draft_root), indent=2) + '\n'
        )
    errors = []
    for path, expected in outputs.items():
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(expected)
        elif not path.is_file() or path.read_text() != expected:
            errors.append(f'Stale generated audit artifact: {path.relative_to(ROOT)}; '
                          'run python scripts/docs_audit.py --write'
                          + (' --draft-root PATH' if path.name == 'local-drafts.json' else ''))
    return inventory, errors


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--write',action='store_true')
    ap.add_argument('--draft-root',type=Path)
    args=ap.parse_args()
    data=metadata()
    inv,errors=audit_artifacts(data,write=args.write,draft_root=args.draft_root)
    sys.path.insert(0,str(ROOT))
    from factory.cli.main import _build_parser
    parser=_build_parser()
    examples=0
    for name in data['active_documents']:
        path=ROOT/name
        if not path.is_file():
            errors.append(f'Missing current guide: {name}')
            continue
        errors.extend(link_errors(path))
        found,count=example_errors(path,parser)
        errors.extend(found)
        examples+=count
    for topic in data['topics']:
        for name in [topic['canonical'],*topic['sources']]:
            if not (ROOT/name).exists():
                errors.append(f'{topic["topic"]}: missing canonical/source path {name}')
    print(f'{len(inv["documents"])} documents; {len(inv["source_documentation"])} source surfaces; '
          f'{len(inv["documentation_assets"])} assets/aliases; {len(data["active_documents"])} current guides; '
          f'{examples} fenced CLI examples; {len(errors)} errors')
    for error in errors:
        print(error)
    return bool(errors)


if __name__=='__main__':
    raise SystemExit(main())
