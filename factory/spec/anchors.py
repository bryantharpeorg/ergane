"""The anchor layers' shared vocabulary and the symbol-anchor checker (072's tier).

US2 of 133 moves the symbol tier out of `factory/cli/nouns/spec.py`: the
citation grammar, the state/severity helpers both anchor tiers read, the
citation-file reader, and the four module-level names. `_check_anchor_resolution`
still runs in the CLI module until US7, and it reads `_spec_state` and
`_severity_for_state` from here through the import-back, so those two are
shared vocabulary, not symbol-tier internals.

Nothing here imports from `factory.cli.nouns.spec` (plan trap 17): the CLI
module imports from `factory.spec` at module scope, so an import back re-enters
a half-initialised module before its names exist. A moved body that needs a
CLI-module name means that name moves too.
"""

from __future__ import annotations

import ast
import posixpath
import re
from functools import lru_cache
from pathlib import Path, PurePosixPath

import yaml

from factory.roadmap.models import _split_frontmatter
from factory.verify.criteria import mask_fences
from factory.verify.diffcheck import _git as _git_answer
from factory.workgraph.contention import named_files
from factory.workgraph.prompt import TASKS_DOCUMENT
from factory.workgraph.worktree import (
    WorktreeError,
    _default_branch,
    _git,
    resolve_landing_base,
)

from factory.spec import SpecFinding as _ValidateFinding

#: A citation inside an inline code span: `path:NN` or `path:NN-MM`.
_ANCHOR_RE = re.compile(r"`([^`]+?:\d+(?:-\d+)?)`")

#: A bare line reference inside an inline code span: `:NN` or `:NN-MM`.
_BARE_LINE_RE = re.compile(r"`:(\d+(?:-\d+)?)`")


#: Whitespace inside one line, as `_SYMBOL_ANCHOR_RE` spells it.
_INLINE_SPACE = r"[^\S\n]*"

#: A citation written as `path.py:NN` — `symbol` or `path.py:NN` -- `symbol`.
#: Group 1 is the path, group 2 is the line number, group 3 is the symbol name.
#:
#: Read over the whole document, because prose wraps: the separator may cross one
#: line break, on either side of the dash. A second break is a blank line, which
#: ends the paragraph and so the citation. A single `-` that *starts* a line is a
#: list bullet and not a dash, so only an em dash, an en dash or `--` may lead a
#: continuation line. The symbol is matched ahead without being consumed: one
#: that turns out to be the next citation's path still gets read as that citation.
_SYMBOL_ANCHOR_RE = re.compile(
    r"`([^`\n]+\.py):(\d+)`" + _INLINE_SPACE
    + rf"(?:[-–—]{{1,2}}{_INLINE_SPACE}(?:\n{_INLINE_SPACE})?"
    + rf"|\n{_INLINE_SPACE}(?:[–—]{{1,2}}|--){_INLINE_SPACE})"
    + r"(?=`([^`\n]+)`)"
)

#: States that can still dispatch; anchor findings for these are refusals.
_DISPATCHABLE_STATES = {"draft", "ready"}


def _spec_state(spec_text: str) -> str | None:
    """The declared state from frontmatter, or None when there is none."""
    block_text, _body = _split_frontmatter(spec_text)
    if block_text is None:
        return None
    try:
        loaded = yaml.safe_load(block_text)
    except yaml.YAMLError:
        return None
    if not isinstance(loaded, dict):
        return None
    state = loaded.get("state")
    return state if isinstance(state, str) else None


def _numbered_body(spec_text: str) -> str:
    """spec.md without its frontmatter, every line still at its own number.

    The frontmatter is blanked and not cut off: a finding names a line for an
    author to go to, and the other layers count from the top of the file.
    """
    block_text, body = _split_frontmatter(spec_text)
    if block_text is None:
        return body
    # The body is lines joined by "\n", so counting those keeps a blank last line.
    return "\n" * (len(spec_text.splitlines()) - body.count("\n") - 1) + body


def _severity_for_state(state: str | None) -> str:
    """Refusal for dispatchable states, advisory otherwise (072 FR-010)."""
    if state in _DISPATCHABLE_STATES:
        return "refusal"
    return "advisory"


def _symbol_spans(
    module_text: str,
) -> tuple[dict[str, list[tuple[int, int]]], set[str]] | None:
    """Map each defined name to its 1-indexed line-span ranges.

    Names are resolved from `FunctionDef`, `AsyncFunctionDef` and `ClassDef`
    nodes using `lineno` and `end_lineno`.  A dotted citation is resolved on
    its last segment: `Widget.do_thing` is accepted if `do_thing` is defined
    inside a class named `Widget`.  None means the module does not parse, so
    nothing can be said about where its names are.
    """
    try:
        tree = ast.parse(module_text)
    except SyntaxError:
        return None

    by_name: dict[str, list[tuple[int, int]]] = {}
    class_names: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            class_names.add(node.name)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            # `end_lineno` may be None in very old Python versions; the runtime
            # here is 3.12, but the defensive value keeps the type narrow.
            end = node.end_lineno if node.end_lineno is not None else node.lineno
            by_name.setdefault(node.name, []).append((node.lineno, end))

    return by_name, class_names


def _line_hits_symbol(
    line: int, symbol: str, spans: dict[str, list[tuple[int, int]]], class_names: set[str]
) -> tuple[bool, str | None]:
    """True when `line` falls inside any definition of `symbol`.

    For a dotted name the last segment must have a span and the first segment
    must name a class.  A duplicate definition is satisfied by any matching
    span.
    """
    parts = symbol.split(".")
    root = parts[0] if len(parts) > 1 else None
    name = parts[-1]

    if root is not None and root not in class_names:
        # The first segment does not name a class; treat as absent so the
        # operator sees a distinct repair.
        return False, None

    ranges = spans.get(name, [])
    if not ranges:
        return False, "absent"

    for start, end in ranges:
        if start <= line <= end:
            return True, None

    # Outside every span: report the first known span as the actual location.
    actual = ranges[0]
    return False, f"{actual[0]}-{actual[1]}"


def _check_symbol_anchors(
    spec_dir: Path,
    spec_text: str,
    target_repo: str,
    findings: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> None:
    """Report backticked Python citations whose cited line is outside the named symbol's span.

    The convention is `` `path.py:NN` — `symbol` `` or `` `path.py:NN` -- `symbol` ``,
    wrapped across one line break or not; a finding names the line it starts on.
    A citation with no symbol name in its prose is left to the resolution check
    (072-US1).  Paths are resolved against `target_repo`; an unreadable target
    repo causes the whole layer to be skipped rather than reporting every
    citation as an absent file (072 FR-011).
    """
    target_path = Path(target_repo)
    if not target_path.is_dir():
        skipped.append(
            {
                "layer": "symbol_anchors",
                "reason": f"target repository {target_repo} is not a readable directory",
            }
        )
        return

    severity = _severity_for_state(_spec_state(spec_text))
    layer_ran = False

    # Read the authored documents, masking fenced blocks and spec.md frontmatter.
    documents: list[tuple[str, str]] = []
    for name in ("spec.md", "plan.md", TASKS_DOCUMENT):
        path = spec_dir / name
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if name == "spec.md":
            text = _numbered_body(text)
        documents.append((name, text))

    if not documents:
        # No authored documents were read; nothing to check.
        return

    layer_ran = True

    # Cache: one AST parse per cited path, and one file read per path.
    file_cache: dict[str, str | None] = {}
    span_cache: dict[str, tuple[dict[str, list[tuple[int, int]]], set[str]] | None] = {}

    for doc_name, doc_text in documents:
        lines = doc_text.splitlines()
        # A fenced line is blanked, never dropped: the numbering holds, and the
        # blank it leaves keeps an anchor above a fence from reaching past it.
        prose = "\n".join(
            "" if fenced else line for line, fenced in zip(lines, mask_fences(lines))
        )
        for match in _SYMBOL_ANCHOR_RE.finditer(prose):
            # Where the citation starts, however many lines it runs to.
            line_no = prose.count("\n", 0, match.start()) + 1
            cited_path = match.group(1)
            cited_line = int(match.group(2))
            symbol = match.group(3)

            full_path = target_path / cited_path
            path_key = str(full_path)

            if path_key not in file_cache:
                try:
                    file_cache[path_key] = full_path.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    file_cache[path_key] = None

            module_text = file_cache[path_key]
            if module_text is None:
                # The file is absent or unreadable; leave that to US1's
                # resolution check rather than double-reporting here.
                continue

            if path_key not in span_cache:
                span_cache[path_key] = _symbol_spans(module_text)

            cached = span_cache[path_key]
            if cached is None:
                # Syntax error: the layer cannot answer for this file.
                continue

            spans, class_names = cached
            hit, reason = _line_hits_symbol(cited_line, symbol, spans, class_names)
            if hit:
                continue

            if reason == "absent":
                message = (
                    f"{doc_name}:{line_no}: `cited symbol {symbol}` in "
                    f"{cited_path}:{cited_line} is not defined in that file"
                )
            elif reason is not None:
                message = (
                    f"{doc_name}:{line_no}: {cited_path}:{cited_line} cites "
                    f"`{symbol}` which actually occupies lines {reason}"
                )
            else:
                # Dotted root did not name a class; report as absent symbol.
                message = (
                    f"{doc_name}:{line_no}: `cited symbol {symbol}` in "
                    f"{cited_path}:{cited_line} is not defined in that file"
                )

            findings.append(_ValidateFinding("symbol_anchors", message, severity=severity))

    if layer_ran:
        checked.append("symbol_anchors")


def _read_citation_files(target_repo: Path, paths: set[str]) -> dict[str, list[str] | None]:
    """Read every cited file once; None means the file could not be read."""
    contents: dict[str, list[str] | None] = {}
    for relative in paths:
        path = target_repo / relative
        try:
            contents[relative] = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            contents[relative] = None
    return contents


def _check_anchor_resolution(
    spec_dir: Path,
    spec_text: str,
    target_repo: str,
    findings: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> None:
    """Report every `path:NN` and `path:NN-MM` citation that does not resolve.

    Citations are read from the body of `spec.md` (frontmatter skipped),
    `plan.md`, and `tasks.md`. Citations inside fenced code blocks are ignored
    by reusing the criteria parser's fence mask. Paths are resolved against the
    target repository the command was given. When that repository cannot be read,
    the layer reports itself as skipped and produces no findings (FR-011).
    """
    target_root = Path(target_repo)

    docs: dict[str, str] = {}
    for name in ("plan.md", "tasks.md"):
        path = spec_dir / name
        try:
            docs[name] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            # An absent authored document has no citations, per trap 9.
            continue

    # spec.md body, not frontmatter.
    body = _numbered_body(spec_text)
    if body:
        docs["spec.md"] = body

    if not docs:
        # Nothing to scan, but the layer still ran.
        checked.append("anchor_resolution")
        return

    # Collect citations with their line numbers first, then read each file once.
    #
    # A bare `:NN` reference carries the most recently cited *path* forward within
    # the same markdown section. "Section" is bounded by a markdown heading (any
    # line starting with one or more `#` characters): that is wide enough for a
    # trap several paragraphs below its path (068's traps 3 and 4) and narrow
    # enough that a heading change is a deliberate context switch. A bullet alone
    # is too narrow — a path in one bullet should still resolve a bare reference in
    # the prose or bullets that follow under the same heading (trap 3).
    citations: list[tuple[str, int, str, str, int]] = []
    # Ranges written backwards. Held apart because they are decidable without
    # opening anything, but they are still this layer's findings and so are
    # withheld with the rest when the layer skips.
    inverted: list[tuple[str, int, str, int, int]] = []
    # Bare `:NN` or `:NN-MM` references that cannot be resolved in their section.
    unanchored: list[tuple[str, int, str]] = []
    cited_paths: set[str] = set()
    for doc_name, text in docs.items():
        lines = text.splitlines()
        in_code = mask_fences(lines)
        current_path: str | None = None
        for index, line in enumerate(lines, start=1):
            if in_code[index - 1]:
                continue
            # A heading starts a new section, so any bare reference after it must
            # find a path *below* that heading, not one carried from above.
            if line.lstrip().startswith("#"):
                current_path = None
                continue
            # Resolve bare references first, before this line's own path citation
            # updates the carrier. A bare `:NN` on the same line as a `path:NN` is
            # governed by the path on that line or an earlier one, not by itself.
            bare_match = _BARE_LINE_RE.search(line)
            if bare_match:
                bare_raw = bare_match.group(1)
                if "-" in bare_raw:
                    try:
                        bare_start = int(bare_raw.split("-", 1)[0])
                        bare_end = int(bare_raw.split("-", 1)[1])
                    except ValueError:
                        pass
                    else:
                        if current_path is None:
                            unanchored.append((doc_name, index, bare_match.group(0)))
                        else:
                            citation = f"{current_path}:{bare_raw}"
                            cited_paths.add(current_path)
                            if bare_end < bare_start:
                                inverted.append((doc_name, index, citation, bare_start, bare_end))
                            citations.append((doc_name, index, current_path, citation, bare_start))
                            citations.append((doc_name, index, current_path, citation, bare_end))
                else:
                    try:
                        bare_line = int(bare_raw)
                    except ValueError:
                        pass
                    else:
                        if current_path is None:
                            unanchored.append((doc_name, index, bare_match.group(0)))
                        else:
                            citation = f"{current_path}:{bare_raw}"
                            cited_paths.add(current_path)
                            citations.append((doc_name, index, current_path, citation, bare_line))
            for match in _ANCHOR_RE.finditer(line):
                citation = match.group(1)
                if ":" not in citation:
                    continue
                raw_path, raw_lines = citation.rsplit(":", 1)
                # Update the carrier *after* resolving any bare reference on this
                # line, so a path cited on line N governs a bare `:NN` on line N.
                current_path = raw_path
                if "-" in raw_lines:
                    try:
                        start_line, end_line = raw_lines.split("-", 1)
                        start_int = int(start_line)
                        end_int = int(end_line)
                    except ValueError:
                        continue
                    cited_paths.add(raw_path)
                    # FR-005: both endpoints are checked, and a range that runs
                    # backwards is reported on its own account — a span whose
                    # end precedes its start names no lines at all, so neither
                    # endpoint resolving would otherwise say anything.
                    if end_int < start_int:
                        inverted.append((doc_name, index, citation, start_int, end_int))
                    citations.append((doc_name, index, raw_path, citation, start_int))
                    citations.append((doc_name, index, raw_path, citation, end_int))
                else:
                    try:
                        line_int = int(raw_lines)
                    except ValueError:
                        continue
                    cited_paths.add(raw_path)
                    citations.append((doc_name, index, raw_path, citation, line_int))

    if not citations and not unanchored:
        checked.append("anchor_resolution")
        return

    # FR-010: a refusal only for a spec that can still dispatch. The 998 broken
    # anchors in landed specs are reported, but they do not fail a validate.
    severity = _severity_for_state(_spec_state(spec_text))

    # A range is two entries against one citation, so an absent file would
    # otherwise be reported twice for the same anchor. FR-004 wants the citation
    # named, not counted.
    said: set[str] = set()

    def report(message: str) -> None:
        if message in said:
            return
        said.add(message)
        findings.append(_ValidateFinding("anchor_resolution", message, severity=severity))

    for doc_name, citing_line, citation, start_int, end_int in inverted:
        report(
            f"{doc_name}:{citing_line}: `{citation}` is a range whose end "
            f"({end_int}) precedes its start ({start_int})"
        )

    # FR-009: unanchored bare references are reported even when no file can be
    # opened. They name no path, so the target-repo skip does not apply to them.
    for doc_name, citing_line, bare_text in unanchored:
        report(
            f"{doc_name}:{citing_line}: {bare_text} is unanchorable: no path was cited "
            "before it in the same section"
        )

    if not citations:
        checked.append("anchor_resolution")
        return

    contents = _read_citation_files(target_root, cited_paths)
    any_readable = any(lines is not None for lines in contents.values())
    if not any_readable:
        # FR-011: when *none* of the cited files can be read, the tree the
        # command was given is not the tree the specs cite. Skip the whole layer
        # rather than report every citation as an absent file — validate's
        # `--target-repo` default is a path most hosts do not carry, and a layer
        # that refuses instead of skipping turns every spec into a wall of false
        # refusals (trap 11).
        reason = (
            f"target repository {target_repo} is not a readable directory"
            if not target_root.is_dir()
            else f"none of the cited paths exist under target repository {target_repo}"
        )
        skipped.append({"layer": "anchor_resolution", "reason": reason})
        return

    for doc_name, citing_line, raw_path, citation, line_no in citations:
        file_lines = contents.get(raw_path)
        if file_lines is None:
            # A cited file that does not exist is a finding, even when some
            # other cited files could be read (FR-011 says skip only when the
            # tree as a whole cannot be read).
            report(
                f"{doc_name}:{citing_line}: `{citation}` points at absent file `{raw_path}`"
            )
        elif line_no < 1 or line_no > len(file_lines):
            report(
                f"{doc_name}:{citing_line}: `{citation}` line {line_no} is past end of file "
                f"({len(file_lines)} lines in `{raw_path}`)"
            )
        elif file_lines[line_no - 1].strip() == "":
            report(
                f"{doc_name}:{citing_line}: `{citation}` line {line_no} is blank in `{raw_path}`"
            )

    checked.append("anchor_resolution")


# --- is the cited file on the branch the work will be built from? --------------
#
# Every layer above opens `target_repo / path`, which is whatever the operator has
# checked out. A builder's worktree is cut from the landing branch. Between the
# two, seven specs were once planned against an architecture that existed only on
# an operator's branch, and every layer passed all seven.


@lru_cache(maxsize=8)
def _tree_paths(repo: str, commit: str) -> frozenset[str]:
    """Every path one commit's tree lists. Cached: a commit's tree cannot change."""
    listing = _git(Path(repo), "ls-tree", "-r", "-z", "--name-only", commit)
    return frozenset(path for path in listing.split("\0") if path)


def _landing_ref(target: Path) -> tuple[str, str] | str:
    """`(origin/<branch>, commit)` for the declared landing branch, or why not.

    The branch is the one the target's manifest declares, never the checked-out
    one: that would compare the operator's branch with itself and certify the
    very case this exists to catch (constitution IX). The ref is read as this
    clone last saw it, because validating a document must not reach the network.
    The target has to be a repository's own root: a plain directory inside
    another checkout would be answered with that checkout's refs.
    """
    try:
        top_level = _git(target, "rev-parse", "--show-toplevel").strip()
    except WorktreeError:
        top_level = ""
    if not top_level or Path(top_level).resolve() != target.resolve():
        return "the target repository is not the root of a git repository"

    base = resolve_landing_base(target)
    if not base.declared:
        return (
            "the target repository has no manifest that can be read, so it "
            "declares no landing branch"
        )
    ref = f"origin/{base.branch}"
    try:
        commit = _git(
            target, "rev-parse", "--verify", "--quiet", f"refs/remotes/{ref}^{{commit}}"
        ).strip()
    except WorktreeError:
        return f"this clone holds no {ref}, so there is no landing branch to compare with"
    return ref, commit


def _ignored_paths(target: Path, paths: set[str]) -> set[str]:
    """Those of `paths` git is told to ignore: installed or generated, never landed."""
    if not paths:
        return set()
    asked = {path: _through_no_link(target, path) for path in paths}
    answer = _git_answer(
        target,
        "check-ignore",
        "-z",
        "--stdin",
        stdin="".join(f"{name}\0" for name in sorted(set(asked.values()))),
        allowed_codes=(0, 1),  # 1 is git's answer for "none of these"
    )
    if answer is None:
        raise WorktreeError("`git check-ignore` gave no answer")
    ignored = set(answer.split("\0"))
    return {path for path, name in asked.items() if name in ignored}


def _through_no_link(target: Path, path: str) -> str:
    """`path`, or the first symlink on the way to it: git answers for nothing beneath one."""
    for parent in reversed(PurePosixPath(path).parents[:-1]):
        if (target / parent).is_symlink():
            return str(parent)
    return path


def _repo_path(target: Path, cited: str) -> str | None:
    """`cited` as git would list it, or None when it names nothing in the target."""
    if posixpath.isabs(cited):
        try:
            cited = str(Path(cited).relative_to(target.resolve()))
        except ValueError:
            return None
    relative = posixpath.normpath(cited)
    return None if relative == ".." or relative.startswith("../") else relative


def _check_landing_reachability(
    spec_dir: Path,
    spec_text: str,
    target_repo: str,
    findings: list[_ValidateFinding],
    skipped: list[dict[str, str]],
    checked: list[str],
) -> None:
    """Report files the trio relies on that the declared landing branch lacks.

    A `path:NN` citation claims the file is there to be read, so one that exists
    only in this checkout is graded as the other anchor findings are. A path named
    without a line may be a file the story is meant to create, so that is an
    advisory, whichever document names it. A file absent from this checkout too is
    either still to be written or already reported by the resolution check, and is
    left alone.

    Documents under the spec's own corpus are not asked about: a trio lands with
    its own documents, and often with the other trios of one planning change. Nor
    is a file git ignores, such as an installed dependency: it is in no commit, and
    asking would make the answer depend on what this host has installed.
    """
    target = Path(target_repo)
    landing = _landing_ref(target)
    if isinstance(landing, str):
        skipped.append({"layer": "landing_reachability", "reason": landing})
        return
    ref, commit = landing
    try:
        landed = _tree_paths(str(target.resolve()), commit)
    except (WorktreeError, UnicodeDecodeError) as error:
        skipped.append(
            {"layer": "landing_reachability", "reason": f"{ref} cannot be listed: {error}"}
        )
        return

    corpus = _repo_path(target, str(spec_dir.resolve().parent))
    if corpus == ".":
        # A trio at the repository's own top level: the corpus is not a directory
        # that can be told from the code, so only the trio itself is left out.
        corpus = _repo_path(target, str(spec_dir.resolve()))

    def only_here(cited: str) -> str | None:
        """The path git would use, when the file is in this checkout and not on `ref`."""
        path = _repo_path(target, cited)
        if path is None or path in landed:
            return None
        try:
            if not (target / path).is_file():
                return None
        except OSError:
            # A directory this user cannot enter, or a name no file could have.
            # Nothing can be said about it, as for any file these layers cannot read.
            return None
        # Git lists a symlink or a submodule as one entry and nothing beneath it.
        parents = {str(parent) for parent in PurePosixPath(path).parents}
        return None if parents & landed or corpus in parents else path

    texts = {"spec.md": _numbered_body(spec_text)}
    for name in ("plan.md", TASKS_DOCUMENT):
        try:
            texts[name] = (spec_dir / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

    cited: dict[str, str] = {}
    named: dict[str, list[str]] = {}
    for document, text in texts.items():
        lines = text.splitlines()
        prose = ["" if fenced else line for line, fenced in zip(lines, mask_fences(lines))]
        for line_no, line in enumerate(prose, start=1):
            for match in _ANCHOR_RE.finditer(line):
                path = only_here(match.group(1).rsplit(":", 1)[0])
                if path is not None:
                    cited.setdefault(path, f"{document}:{line_no}")
        for path in {only_here(token) for token in named_files("\n".join(prose))}:
            if path is not None:
                named.setdefault(path, []).append(document)

    try:
        ignored = _ignored_paths(target, {*cited, *named})
    except (WorktreeError, UnicodeDecodeError) as error:
        skipped.append(
            {
                "layer": "landing_reachability",
                "reason": f"git cannot say which files it ignores: {error}",
            }
        )
        return
    named = {
        path: documents
        for path, documents in named.items()
        if path not in cited and path not in ignored
    }
    cited = {path: where for path, where in cited.items() if path not in ignored}

    if cited or named:
        missing = (
            f"not on the landing branch {ref} ({commit[:8]}), which is what a story "
            f"is built from. This checkout is on {_default_branch(target)}"
        )
        severity = _severity_for_state(_spec_state(spec_text))
        for path, where in cited.items():
            findings.append(
                _ValidateFinding(
                    "landing_reachability",
                    f"{where}: `{path}` is cited and is in this checkout, but it is "
                    f"{missing}. Land the file first, run `git fetch origin` if it "
                    "has landed since, or re-author this against the landing branch",
                    severity=severity,
                )
            )
        if named:
            files = ", ".join(
                f"`{path}` ({', '.join(named[path])})" for path in sorted(named)
            )
            findings.append(
                _ValidateFinding(
                    "landing_reachability",
                    f"{files}: in this checkout but {missing}. Fine for a file a story "
                    "is to create; a story that expects to find it there will not",
                    severity="advisory",
                )
            )
    checked.append("landing_reachability")
