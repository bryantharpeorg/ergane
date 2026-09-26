#!/usr/bin/env python3
"""Render the editable Markdown as one portable, offline-capable HTML file.

Run: python3 docs/engineering-overview/render.py
Dependency: Python-Markdown (python3 -m pip install Markdown).
The operator dashboard's logo is vendored here; all runtime assets are embedded.
"""
from __future__ import annotations

import argparse
import base64
from datetime import datetime
import hashlib
import json
import html
from pathlib import Path
import re
import markdown

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'engineering-overview.md'
OUTPUT = SOURCE.with_suffix('.html')


def inline_figure(match: re.Match) -> str:
    path = (SOURCE.parent / html.unescape(match['src'])).resolve()
    if not path.is_relative_to(HERE / 'figures') or path.suffix != '.svg':
        raise ValueError(f'Unexpected figure path: {path}')
    svg = path.read_text()
    prefix = path.stem + '-'
    # SVGs share marker and accessibility IDs when viewed separately. Namespace
    # every ID before embedding them into the same HTML document.
    ids = re.findall(r'\bid="([^"]+)"', svg)
    for ident in ids:
        svg = svg.replace(f'id="{ident}"', f'id="{prefix}{ident}"')
        svg = svg.replace(f'url(#{ident})', f'url(#{prefix}{ident})')
    svg = re.sub(r'aria-labelledby="([^"]+)"',
                 lambda m: 'aria-labelledby="' + ' '.join(prefix + x for x in m[1].split()) + '"', svg)
    svg = svg.replace('<svg ', '<svg class="diagram" ', 1)
    caption = match['alt']
    return (f'<figure><div class="figure-scroll" tabindex="0" role="region" aria-label="Scrollable diagram">{svg}</div>'
            f'<div class="figure-caption"><figcaption>{caption}</figcaption>'
            f'<button class="expand" type="button" aria-label="Expand diagram: {caption}">Expand diagram ↗</button>'
            '</div></figure>')


def render(*, check: bool = False) -> bool:
    md = markdown.Markdown(extensions=['tables', 'fenced_code', 'footnotes', 'toc'],
                           extension_configs={'toc': {'permalink': False}})
    source = SOURCE.read_text()
    stamp = re.search(r'Implementation reviewed: \*\*([^*]+)\*\* · Source revision: \[`([^`]+)`\]', source)
    if stamp is None:
        raise ValueError('Source must declare a reviewed date and source revision')
    reviewed, revision = stamp.groups()
    compact_date = datetime.strptime(reviewed, '%d %B %Y').strftime('%d %B %Y').upper()
    body = md.convert(source)
    body = re.sub(r'<p><img alt="(?P<alt>[^"]*)" src="(?P<src>[^"]+)"\s*/></p>', inline_figure, body)
    body = re.sub(r'<table>(.*?)</table>', r'<div class="table-wrap" tabindex="0" role="region" aria-label="Scrollable comparison table"><table>\1</table></div>', body, flags=re.S)
    chunks = re.split(r'(?=<h2 id=)', body)
    intro = chunks.pop(0)
    title_match = re.search(r'<h1[^>]*>(.*?)</h1>', intro, re.S)
    title = title_match[1]
    intro = intro.replace(title_match[0], '')
    publication_match = re.search(r'<p><strong>Ergane · Engineering overview</strong>.*?</p>', intro, re.S)
    publication = re.sub(r'<strong>Ergane · Engineering overview</strong>\s*<br\s*/>', '', publication_match[0])
    intro = intro.replace(publication_match[0], '').strip()
    intro = intro.replace('<p>', '<p class="lead">', 1)
    reading_match = re.search(r'<p><strong>Reading paths\.</strong>.*?</p>', intro, re.S)
    reading = reading_match[0]
    intro = intro.replace(reading, '')
    sections = []
    nav = []
    core_id = ''
    for chunk in chunks:
        heading = re.match(r'<h2 id="([^"]+)">(.*?)</h2>', chunk)
        ident, label = heading[1], heading[2]
        if not core_id: core_id = ident
        deep = label == 'Temporal deep dive'
        sources = label == 'Evidence and source notes'
        cls = 'chapter' + (' deep-dive' if deep else ' source-notes' if sources else '')
        if deep: chunk = '<p class="eyebrow deep-label">Optional technical chapter</p>' + chunk
        sections.append(f'<section class="{cls}" aria-labelledby="{ident}">{chunk}</section>')
        short_label = re.sub(r'<[^>]+>', '', label)
        nav.append(f'<a href="#{ident}"' + (' class="divider"' if deep or sources else '') + f'>{short_label}</a>')
        if deep:
            for sub_id, sub_label in re.findall(r'<h3 id="([^"]+)">(.*?)</h3>', chunk):
                nav.append(f'<a class="sub" href="#{sub_id}">{sub_label}</a>')
    nav_html = '<nav class="contents" aria-label="Contents">' + ''.join(nav) + '</nav>'
    logo = (HERE / 'ergane-logo.svg').read_text()
    logo = re.sub(r'<\?xml[^>]+\?>', '', logo).strip()
    favicon = base64.b64encode((HERE / 'ergane-owl.svg').read_bytes()).decode()
    css = (HERE / 'overview.css').read_text()
    js = (HERE / 'overview.js').read_text()
    page = f'''<!doctype html>
<html lang="en" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<meta name="description" content="How Ergane carries ideas through reviewed specifications, agent implementation, verification and integration—with a technical examination of Temporal's role.">
<title>Ergane · From idea to production software</title>
<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{favicon}">
<script>try{{const t=localStorage.getItem('ergane-overview-theme');document.documentElement.dataset.theme=t==='light'||t==='dark'?t:matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}}catch{{document.documentElement.dataset.theme=matchMedia('(prefers-color-scheme: light)').matches?'light':'dark'}}</script>
<style>{css}</style>
</head>
<body>
<a class="skip" href="#overview">Skip to overview</a>
<header class="masthead"><div class="masthead-inner">
<a class="brand" href="#overview" aria-label="Ergane overview">{logo}</a>
<span class="masthead-label">Engineering<br>Overview</span>
<button class="theme-toggle" type="button" aria-label="Switch to light mode">
<svg class="sun" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/></svg>
<svg class="moon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M20 15.3A8.5 8.5 0 0 1 8.7 4 8.5 8.5 0 1 0 20 15.3Z"/></svg>
<span>Light mode</span></button></div></header>
<div class="page">
<aside class="sidebar"><div class="sidebar-inner"><p class="nav-label">Inside the factory</p>{nav_html}<p class="nav-foot">{compact_date}<br>REVISION {revision}</p></div></aside>
<main id="overview">
<details class="mobile-nav"><summary>Explore this overview</summary>{nav_html}</details>
<div class="hero"><p class="eyebrow">Ergane / Engineering overview</p><h1>{title}</h1>{intro}
<div class="reading">{reading}<div class="reader-links"><a href="#{core_id}">Read the overview ↓</a><a href="#temporal-deep-dive">Explore Temporal ↓</a></div></div>
<div class="publication">{publication}</div></div>
{''.join(sections)}
<footer>Ergane · Engineering overview · {reviewed}<br>Source revision {revision} · <a href="#overview">Back to the beginning ↑</a></footer>
</main></div>
<dialog aria-label="Expanded engineering diagram"><div class="dialog-head"><span>ERGANE / ENGINEERING DIAGRAM</span><button type="button" autofocus>Close ×</button></div><div class="dialog-body"></div></dialog>
<script>{js}</script>
</body></html>
'''
    inputs = [SOURCE, *sorted(p for p in HERE.rglob('*') if p.is_file() and p.suffix in {'.py', '.svg', '.css', '.js'})]
    record = {'source_revision': revision, 'reviewed': reviewed,
              'inputs': {str(p.relative_to(SOURCE.parent)): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
              'output_sha256': hashlib.sha256(page.encode()).hexdigest()}
    manifest = HERE / 'artifact-sources.json'
    rendered_record = json.dumps(record, indent=2) + '\n'
    if check:
        matches = OUTPUT.read_text() == page and manifest.exists() and manifest.read_text() == rendered_record
        print('Engineering overview: ' + ('current' if matches else 'stale; regenerate from source'))
        return matches
    OUTPUT.write_text(page)
    manifest.write_text(rendered_record)
    print(f'{OUTPUT} ({len(page.encode()):,} bytes)')
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='compare generated bytes without writing')
    args = parser.parse_args()
    raise SystemExit(0 if render(check=args.check) else 1)
