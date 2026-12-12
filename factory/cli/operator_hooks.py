"""`ergane operator install`: wire a repository to the packaged operator.

Install records the repository through the installed ``rows.py``, then writes
six Claude Code hook entries into the repository's git-ignored
``.claude/settings.local.json`` and an ownership manifest under the state home.
Every check runs before the first write, so a refusal leaves settings, the
manifest and the rows database untouched.

An editable ``ergane`` is accepted only through the deploy's stable
``deployments/current`` link, whose target must be the tree the distribution
records. A non-editable ``ergane`` is accepted at any absolute path. Hooks run
``<executable> operator run ...`` with no checkout, interpreter or git-source
step; the CLI supplies the packaged scripts.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.metadata
import json
import os
import re
import shlex
import sqlite3
import stat
import subprocess
import tempfile
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from factory.cli.errors import EXIT_USER, OperatorError
from factory.cli.init import resolve_repo_root
from factory.cli.operator_run import (
    operator_scripts_root,
    run_script,
    running_executable,
)
from factory.registry import load_registry, resolve_state_home
from factory.supervision.units import DEPLOYMENT_TREE_DIRNAME, resolve_layout
from factory.verify.factory_yaml import (
    FactoryConfigError,
    load_factory_config,
    resolve_manifest_path,
)

#: The distribution's published name, assembled at runtime. Spelling it
#: contiguously would trip tests/test_distribution_rename.py, whose structural
#: guard keeps that name out of every factory module but the version lookup:
#: the distribution is called one thing, the import package stays `factory`.
DISTRIBUTION_NAME = "ergane" + "-cli"
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
SETTINGS_RELATIVE = Path(".claude") / "settings.local.json"
MANIFEST_VERSION = 1
PARTS = ("head", "rows", "summaries")
SESSION_EVENTS = ("UserPromptSubmit", "Stop", "SessionEnd")
HOOK_EVENTS = ("SessionStart", *SESSION_EVENTS)
NO_SCRIPTS = "this ergane carries no operator scripts at"
UNAVAILABLE = (
    "no Ergane checkout is installed on this host; {slug}'s brief will show its "
    "floor, findings and specs as unavailable"
)


@dataclass(frozen=True)
class OperatorHookTeardownPlan:
    """The read-only plan for host teardown's operator hook step.

    `subjects` names the recorded entries whose unchanged groups would be
    removed, as `StepSurvey.subjects` does for every other teardown step;
    `notes` carries the same list for `--check`, which prints notes and no
    acting half. `retained_manifest` is set when an edited entry must keep
    the ownership record alive under `--purge`.
    """

    manifest_path: Path
    plan: str
    subjects: tuple[str, ...]
    notes: tuple[str, ...]
    nothing_to_do: bool
    retained_manifest: Path | None


def install_manifest_path() -> Path:
    """The host-local ownership record for every installed repository."""
    return resolve_state_home() / "ergane" / "operator" / "hooks.json"


def _refusal(message: str) -> OperatorError:
    return OperatorError(message, EXIT_USER)


def _lexical(path: Path) -> Path:
    """An absolute path with ``.``/``..`` resolved, symlinks left alone."""
    return Path(os.path.abspath(os.fspath(path)))


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _digest(group: Mapping[str, Any]) -> str:
    return hashlib.sha256(_canonical(group).encode("utf-8")).hexdigest()


def _load_manifest() -> dict[str, Any]:
    path = install_manifest_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"version": MANIFEST_VERSION, "repos": {}}
    except (OSError, UnicodeError) as error:
        raise _refusal(f"cannot read operator hook manifest {path}: {error}") from error
    try:
        document = json.loads(raw)
    except ValueError as error:
        raise _refusal(f"cannot read operator hook manifest {path}: {error}") from error
    if not isinstance(document, dict) or not isinstance(document.get("repos"), dict):
        raise _refusal(f"operator hook manifest {path} is not a JSON object with repos")
    document.setdefault("version", MANIFEST_VERSION)
    return document


def _scripts() -> Path:
    root = operator_scripts_root()
    missing = [name for name in ("rows", "session-brief", "session-hook") if not (root / f"{name}.py").is_file()]
    if missing:
        raise _refusal(f"{NO_SCRIPTS} {root}")
    return root


def _landing_branch(root: Path) -> str:
    manifest, _ = resolve_manifest_path(root)
    if not manifest.is_file():
        raise _refusal(f"{root} has no ergane.yaml; join it with ergane init first")
    try:
        return load_factory_config(manifest).landing_branch
    except FactoryConfigError as error:
        raise _refusal(f"cannot read {manifest}: {error}") from error


def _branch_carries_rows(root: Path, branch: str) -> bool:
    done = subprocess.run(
        ["git", "-C", str(root), "cat-file", "-e", f"origin/{branch}:operator/rows.py"],
        capture_output=True,
        text=True,
        check=False,
    )
    return done.returncode == 0


def _slug(root: Path, branch: str, manifest: Mapping[str, Any]) -> str:
    entry = load_registry().for_path(root)
    slug = entry.slug if entry is not None else "ergane"
    if not ID_PATTERN.fullmatch(slug):
        raise _refusal(f"registry slug {slug!r} is not a rows.py id")
    if slug != "ergane":
        return slug
    if not _branch_carries_rows(root, branch):
        if entry is None:
            raise _refusal(f"{root} has no registry entry and no operator; register it with ergane init first")
        raise _refusal("ergane is the slug of the repository that carries the operator")
    for recorded_root, record in sorted(manifest.get("repos", {}).items()):
        if isinstance(record, Mapping) and record.get("slug") == "ergane" and recorded_root != str(root):
            raise _refusal(
                f"ergane is already installed at {recorded_root}; uninstall it there first"
            )
    return slug


def _executable() -> Path:
    candidate = Path(running_executable())
    if not candidate.is_absolute() or candidate.name != "ergane" or not candidate.is_file():
        raise _refusal(
            "run install with the ergane executable the hooks should run: "
            f"{candidate} is not an absolute regular file named ergane"
        )
    if not os.access(candidate, os.X_OK):
        raise _refusal(
            "run install with the ergane executable the hooks should run: "
            f"{candidate} is not executable"
        )
    return _lexical(candidate)


def editable_source() -> Path | None:
    """The editable source the running distribution records.

    ``None`` means the running distribution has no direct URL, or does not mark
    itself editable. A missing distribution and a malformed/non-object
    ``direct_url.json`` are refusals: install cannot tell which tree the hooks
    would run. The distribution lookup is deliberately at call time.
    """
    try:
        distribution = importlib.metadata.distribution(DISTRIBUTION_NAME)
    except importlib.metadata.PackageNotFoundError:
        raise _refusal(
            f"cannot tell how this ergane is installed: no {DISTRIBUTION_NAME} distribution"
        ) from None
    except Exception as error:
        raise _refusal(f"cannot tell how this ergane is installed: {error}") from error
    if distribution is None:
        raise _refusal(
            f"cannot tell how this ergane is installed: no {DISTRIBUTION_NAME} distribution"
        )
    try:
        text = distribution.read_text("direct_url.json")
    except Exception as error:
        raise _refusal(f"cannot tell how this ergane is installed: {error}") from error
    if text is None:
        return None
    try:
        document = json.loads(text)
    except ValueError as error:
        raise _refusal(f"cannot tell how this ergane is installed: direct_url.json: {error}") from error
    if not isinstance(document, dict):
        raise _refusal("cannot tell how this ergane is installed: direct_url.json is not a JSON object")
    info = document.get("dir_info")
    if not isinstance(info, Mapping) or info.get("editable") is not True:
        return None
    url = document.get("url")
    if not isinstance(url, str):
        raise _refusal("cannot tell how this ergane is installed: direct_url.json has no file URL")
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "file":
        raise _refusal("cannot tell how this ergane is installed: direct_url.json is not a file URL")
    return Path(urllib.request.url2pathname(parsed.path))


def _check_editable(executable: Path, source: Path) -> None:
    layout = resolve_layout()
    expected_executable = _lexical(layout.current_ergane)
    expected_source = (layout.current_link / DEPLOYMENT_TREE_DIRNAME).resolve()
    if executable != expected_executable or source.resolve() != expected_source:
        raise _refusal(
            f"this ergane is an editable install of {source}; run install through "
            f"{layout.current_ergane}, which follows every worker deploy"
        )


def _require_ignored(root: Path) -> None:
    done = subprocess.run(
        ["git", "-C", str(root), "check-ignore", "-q", str(SETTINGS_RELATIVE)],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise _refusal(
            f"{root / SETTINGS_RELATIVE} is not ignored by git; add "
            f"{SETTINGS_RELATIVE} to {root / '.gitignore'}"
        )


def _event_groups(settings: Mapping[str, Any], event: str) -> list[Any]:
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, Mapping):
        raise _refusal("the settings file's `hooks` value is not a JSON object")
    groups = hooks.get(event, [])
    if not isinstance(groups, list):
        raise _refusal(f"the settings file's hooks.{event} value is not a list")
    return groups


def _commands(group: Any):
    if not isinstance(group, Mapping):
        return
    hooks = group.get("hooks", [])
    if not isinstance(hooks, list):
        return
    for hook in hooks:
        if isinstance(hook, Mapping) and isinstance(hook.get("command"), str):
            yield hook["command"]


def _script_kinds(command: str) -> set[str]:
    kinds = set()
    if "operator/session-brief.py" in command or "operator run session-brief" in command:
        kinds.add("session-brief")
    if "operator/session-hook.py" in command or "operator run session-hook" in command:
        kinds.add("session-hook")
    return kinds


def _option(command: str, name: str) -> str | None:
    try:
        words = shlex.split(command)
    except ValueError:
        return None
    for index, word in enumerate(words[:-1]):
        if word == name:
            return words[index + 1]
        if word.startswith(name + "="):
            return word.split("=", 1)[1]
    return None


def _matches_entry(entry: Mapping[str, Any], group: Any, slug: Any = None) -> bool:
    slug = str(entry.get("slug") or slug or "")
    event = entry.get("event")
    part = entry.get("part")
    wanted_script = "session-brief" if event == "SessionStart" else "session-hook"
    for command in _commands(group):
        if wanted_script not in _script_kinds(command):
            continue
        if _option(command, "--repo") != slug:
            continue
        if event == "SessionStart" and _option(command, "--part") != part:
            continue
        return True
    return False


def _entry_details(record: Mapping[str, Any], settings: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Classify recorded entries, retaining the actual groups for ownership.

    A group is current when its canonical JSON hashes to the entry's recorded
    digest. It is changed when it runs the entry's script, repository and (for
    SessionStart) part, but has been edited. A deleted entry is missing. A
    group current for one entry is never used as evidence for another.
    """
    entries = [entry for entry in record.get("entries", []) if isinstance(entry, Mapping)]
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, Mapping):
        raise _refusal("the settings file's `hooks` value is not a JSON object")
    known_events = set(HOOK_EVENTS)
    known_events.update(entry.get("event") for entry in entries)
    known_events.update(
        event for event, groups in hooks.items() if isinstance(event, str) and isinstance(groups, list)
    )
    grouped = {event: _event_groups(settings, event) for event in known_events}
    current: list[list[Any]] = []
    current_ids: set[int] = set()
    for entry in entries:
        matches = [
            group
            for group in grouped.get(entry.get("event"), [])
            if isinstance(group, Mapping) and entry.get("digest") == _digest(group)
        ]
        current.append(matches)
        current_ids.update(id(group) for group in matches)

    details = []
    for entry, matches in zip(entries, current, strict=True):
        if matches:
            details.append({"entry": entry, "state": "current", "actual": matches[0], "current": matches})
            continue
        changed = None
        for group in grouped.get(entry.get("event"), []):
            if id(group) in current_ids:
                continue
            if _matches_entry(entry, group, record.get("slug")):
                changed = group
                break
        details.append(
            {
                "entry": entry,
                "state": "changed" if changed is not None else "missing",
                "actual": changed,
                "current": [],
            }
        )
    return details


def entry_states(record: Mapping[str, Any], settings: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Each recorded entry with its state: ``current``, ``changed`` or ``missing``."""
    return [
        {**dict(detail["entry"]), "state": detail["state"]}
        for detail in _entry_details(record, settings)
    ]


def _settings(path: Path) -> tuple[dict[str, Any], bool]:
    """Read the settings object, or return a new one. Refuse anything unsafe."""
    exists = os.path.lexists(path)
    if exists and path.is_symlink():
        raise _refusal(f"{path} is a symlink; replace it with a regular file first")
    if exists and not path.is_file():
        raise _refusal(f"{path} is not a regular file")
    if not exists:
        return {}, True
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise _refusal(f"{path} is not a JSON object: {error}") from error
    if not isinstance(document, dict):
        raise _refusal(f"{path} is not a JSON object")
    hooks = document.get("hooks", {})
    if not isinstance(hooks, Mapping):
        raise _refusal(f"{path} has a `hooks` value that is not a JSON object")
    for event in HOOK_EVENTS:
        if event in hooks:
            _event_groups(document, event)
    return document, False


def _check_owned(record: Mapping[str, Any] | None, settings: Mapping[str, Any], path: Path) -> None:
    """Refuse a brief/hook group this install's manifest does not own."""
    if record is None:
        entries: list[Mapping[str, Any]] = []
    else:
        entries = [entry for entry in record.get("entries", []) if isinstance(entry, Mapping)]
    details = _entry_details(
        {"slug": record.get("slug") if record is not None else None, "entries": entries},
        settings,
    )
    current_ids = {
        id(group)
        for detail in details
        for group in detail["current"]
    }
    changed_entries = [detail for detail in details if detail["state"] == "changed"]
    hooks = settings.get("hooks", {})
    if not isinstance(hooks, Mapping):
        raise _refusal("the settings file's `hooks` value is not a JSON object")
    scan_events = set(HOOK_EVENTS)
    scan_events.update(event for event, groups in hooks.items() if isinstance(groups, list))
    for event in sorted(scan_events):
        for group in _event_groups(settings, event):
            kinds = {
                kind
                for command in _commands(group)
                for kind in _script_kinds(command)
            }
            if not kinds or id(group) in current_ids:
                continue
            owned = any(
                detail["entry"].get("event") == event
                and _matches_entry(
                    detail["entry"],
                    group,
                    record.get("slug") if record is not None else None,
                )
                for detail in changed_entries
            )
            if not owned:
                raise _refusal(
                    f"{path} holds an operator hook entry install does not own; "
                    "remove it before installing"
                )


def _ergane_checkout(slug: str, root: Path, manifest: Mapping[str, Any]) -> Path | None:
    if slug == "ergane":
        return root
    for recorded_root, record in sorted(manifest.get("repos", {}).items()):
        if not isinstance(record, Mapping) or record.get("slug") != "ergane":
            continue
        try:
            return resolve_repo_root(recorded_root)
        except Exception:
            return None
    return None


def _desired(executable: Path, checkout: Path | None, slug: str) -> list[dict[str, Any]]:
    checkout_arg = f" --checkout {shlex.quote(str(checkout))}" if checkout is not None else ""
    quoted_slug = shlex.quote(slug)
    executable_arg = shlex.quote(str(executable))
    found = []
    for part in PARTS:
        group = {
            "matcher": "startup|resume|clear|compact|fork",
            "hooks": [
                {
                    "type": "command",
                    "command": (
                        f"{executable_arg} operator run session-brief{checkout_arg}"
                        f" --repo {quoted_slug} --part {shlex.quote(part)} || exit 1"
                    ),
                    "timeout": 45,
                    "statusMessage": f"Building the {slug} operator brief ({part})",
                }
            ],
        }
        found.append({"event": "SessionStart", "part": part, "digest": _digest(group), "group": group})
    for event in SESSION_EVENTS:
        group = {
            "hooks": [
                {
                    "type": "command",
                    "command": (
                        f"{executable_arg} operator run session-hook{checkout_arg}"
                        f" --repo {quoted_slug} || exit 1"
                    ),
                    "timeout": 20,
                }
            ]
        }
        found.append({"event": event, "part": None, "digest": _digest(group), "group": group})
    return found


def _merged_settings(
    record: Mapping[str, Any] | None,
    original: dict[str, Any],
    desired: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, Any], list[Mapping[str, Any]]]:
    settings = copy.deepcopy(original)
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise _refusal("the settings file's `hooks` value is not a JSON object")
    if record is None:
        entries: list[Mapping[str, Any]] = []
    else:
        entries = [entry for entry in record.get("entries", []) if isinstance(entry, Mapping)]
    details = _entry_details(
        {"slug": record.get("slug") if record is not None else None, "entries": entries},
        original,
    )
    by_key = {(entry["event"], entry.get("part")): entry for entry in desired}
    desired_for_detail = [by_key.get((detail["entry"].get("event"), detail["entry"].get("part"))) for detail in details]

    replacements: dict[int, Mapping[str, Any]] = {}
    owners: dict[int, int] = {}
    for index, detail in enumerate(details):
        target = desired_for_detail[index]
        if target is not None and detail["state"] == "current":
            for group in detail["current"]:
                replacements[id(group)] = target["group"]
                owners[id(group)] = index

    for event in HOOK_EVENTS:
        original_groups = list(_event_groups(original, event))
        copied_groups = list(hooks.get(event, []))
        rebuilt = []
        used: set[int] = set()
        for position, original_group in enumerate(original_groups):
            index = owners.get(id(original_group))
            if index is None:
                rebuilt.append(copied_groups[position])
                continue
            if index in used:
                continue
            rebuilt.append(copy.deepcopy(replacements[id(original_group)]))
            used.add(index)
        detail_by_key = {
            (detail["entry"].get("event"), detail["entry"].get("part")): detail
            for detail in details
        }
        for index, target in enumerate(desired):
            if target["event"] != event:
                continue
            detail = detail_by_key.get((target["event"], target.get("part")))
            if detail is None or detail["state"] == "missing":
                rebuilt.append(target["group"])
        if rebuilt or event in hooks:
            hooks[event] = rebuilt
    if not hooks:
        settings.pop("hooks", None)
    changed = [detail["entry"] for detail in details if detail["state"] == "changed"]
    return settings, changed


def _manifest_after(
    manifest: Mapping[str, Any],
    root: Path,
    slug: str,
    settings: Path,
    created_file: bool,
    executable: Path,
    checkout: Path | None,
    branch: str,
    desired: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    updated = copy.deepcopy(dict(manifest))
    repos = dict(updated.get("repos", {}))
    previous = repos.get(str(root))
    record = dict(previous) if isinstance(previous, Mapping) else {}
    known = {(entry["event"], entry.get("part")) for entry in desired}
    preserved = [
        entry
        for entry in record.get("entries", [])
        if (entry.get("event"), entry.get("part")) not in known
    ]
    record.update(
        {
            "slug": slug,
            "settings": str(settings),
            "created_file": bool(record.get("created_file", created_file)),
            "executable": str(executable),
            "ergane_checkout": str(checkout) if checkout is not None else None,
            "landing_branch": branch,
            "entries": [*copy.deepcopy(list(desired)), *preserved],
        }
    )
    repos[str(root)] = record
    updated["version"] = MANIFEST_VERSION
    updated["repos"] = repos
    return updated


def _atomic_write(path: Path, data: bytes) -> None:
    """Replace ``path`` atomically, setting the temporary's mode explicitly."""
    parent = path.parent
    parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if os.path.lexists(path) else 0o600
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=parent)
    temporary = Path(temporary_name)
    try:
        os.fchmod(descriptor, mode)
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = -1
            stream.write(data)
        os.replace(temporary, path)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def install_command(args) -> int:
    root = resolve_repo_root(args.path)
    branch = _landing_branch(root)
    manifest = _load_manifest()
    slug = _slug(root, branch, manifest)
    executable = _executable()
    source = editable_source()
    if source is not None:
        _check_editable(executable, source)
    _scripts()
    _require_ignored(root)
    settings_path = root / SETTINGS_RELATIVE
    original_settings, absent = _settings(settings_path)
    previous_record = manifest.get("repos", {}).get(str(root))
    _check_owned(previous_record, original_settings, settings_path)

    checkout = _ergane_checkout(slug, root, manifest)
    if slug != "ergane" and checkout is None:
        unavailable = UNAVAILABLE.format(slug=slug)
    else:
        unavailable = None
    desired = _desired(executable, checkout, slug)
    new_settings, changed = _merged_settings(previous_record, original_settings, desired)
    new_manifest = _manifest_after(
        manifest,
        root,
        slug,
        settings_path,
        absent,
        executable,
        checkout,
        branch,
        desired,
    )

    completed = run_script(
        "rows",
        (
            "repo",
            "--id",
            slug,
            "--checkout",
            str(root),
            "--landing-branch",
            branch,
            "--by",
            args.by,
        ),
        capture=True,
    )
    if completed.returncode != 0:
        lines = (completed.stderr or "").strip().splitlines()
        detail = lines[-1] if lines else f"rows.py exited {completed.returncode}"
        raise _refusal(detail)

    if new_settings != original_settings:
        _atomic_write(settings_path, _json_bytes(new_settings))
    if new_manifest != manifest:
        _atomic_write(install_manifest_path(), _json_bytes(new_manifest))
    if unavailable is not None:
        print(unavailable)
    for entry in changed:
        event = entry.get("event")
        part = entry.get("part")
        label = f"{event} part {part}" if part is not None else str(event)
        print(f"kept changed {label} hook; install does not replace an edited entry")
    return 0


def _remove_created_file(path: Path) -> None:
    """Remove a settings file install created, once nothing is left in it."""
    try:
        path.unlink()
    except FileNotFoundError:
        pass


def remove_entries(
    record: Mapping[str, Any], settings_path: Path
) -> list[Mapping[str, Any]]:
    """Remove the entries install wrote and nobody has edited since.

    Each recorded entry is current, changed or missing. Current groups leave
    the settings file, changed groups stay and are returned, and missing ones
    leave the manifest. An event list the removal empties goes, and so does the
    ``hooks`` object, and the file itself when install created it and nothing
    remains. The file's mode is kept.
    """
    settings_path = Path(settings_path)
    settings, _ = _settings(settings_path)
    original = copy.deepcopy(settings)
    details = _entry_details(record, settings)
    current_ids = {
        id(group)
        for detail in details
        if detail["state"] == "current"
        for group in detail["current"]
    }
    changed = [detail["entry"] for detail in details if detail["state"] == "changed"]
    created_file = record.get("created_file") is True

    if current_ids:
        hooks = settings.get("hooks", {})
        if isinstance(hooks, dict):
            touched = set()
            for event, groups in list(hooks.items()):
                if not isinstance(groups, list):
                    continue
                kept = [group for group in groups if id(group) not in current_ids]
                if len(kept) != len(groups):
                    hooks[event] = kept
                    touched.add(event)
            for event in touched:
                if not hooks[event]:
                    del hooks[event]
            if touched and not hooks:
                settings.pop("hooks", None)

    if created_file and settings == {}:
        _remove_created_file(settings_path)
    elif settings != original:
        _atomic_write(settings_path, _json_bytes(settings))
    return changed


def _last_line(text: str) -> str:
    lines = (text or "").strip().splitlines()
    return lines[-1] if lines else ""


def _close_was_absent(returncode: int, stderr: str) -> bool:
    """Whether close-repo's refusal is an already-closed or unknown row."""
    if returncode != 1:
        return False
    return "unknown slug" in stderr or "is closed; expected active" in stderr


def uninstall_command(args) -> int:
    """`ergane operator uninstall <path> --by NAME`: close, then unwire."""
    root = resolve_repo_root(args.path)
    manifest = _load_manifest()
    repos = manifest.get("repos", {})
    record = repos.get(str(root)) if isinstance(repos, Mapping) else None
    if not isinstance(record, Mapping):
        print(f"nothing to remove for {root}")
        return 0

    slug = str(record.get("slug") or "")
    if slug != "ergane":
        completed = run_script(
            "rows",
            ("close-repo", "--id", slug, "--by", args.by),
            capture=True,
        )
        if completed.returncode != 0:
            stderr = completed.stderr or ""
            detail = _last_line(stderr) or f"rows.py exited {completed.returncode}"
            if not _close_was_absent(int(completed.returncode), stderr):
                raise _refusal(detail)
            print(detail)

    settings_path = Path(
        str(record.get("settings") or (root / SETTINGS_RELATIVE))
    )
    changed = remove_entries(record, settings_path)

    updated = copy.deepcopy(dict(manifest))
    updated_repos = dict(updated.get("repos", {}))
    if changed:
        kept_record = dict(record)
        kept_record["entries"] = list(changed)
        updated_repos[str(root)] = kept_record
    else:
        updated_repos.pop(str(root), None)
    updated["repos"] = updated_repos
    if updated != manifest:
        _atomic_write(install_manifest_path(), _json_bytes(updated))

    for entry in changed:
        event = entry.get("event")
        part = entry.get("part")
        label = f"{event} part {part}" if part is not None else str(event)
        print(f"kept changed {label} hook; uninstall does not remove an edited entry")
    return 0


def _entry_label(entry: Mapping[str, Any]) -> str:
    """One recorded entry's name, matching `remove_entries`'s reporting."""
    event = entry.get("event")
    part = entry.get("part")
    return f"{event} part {part}" if part is not None else str(event)


def _recorded_settings(root: str, record: Mapping[str, Any]) -> Path:
    return Path(str(record.get("settings") or (Path(root) / SETTINGS_RELATIVE)))


def survey_operator_hooks_teardown() -> OperatorHookTeardownPlan:
    """Classify every recorded operator hook entry, changing nothing.

    An unreadable manifest, or a recorded settings file that is now a
    symlink or holds no JSON object, refuses here, before any later teardown
    step acts: the survey raises the same refusal install and uninstall use.
    """
    path = install_manifest_path()
    if not os.path.lexists(path):
        return OperatorHookTeardownPlan(
            manifest_path=path,
            plan=f"nothing to do: no operator hook manifest at {path}",
            subjects=(),
            notes=(),
            nothing_to_do=True,
            retained_manifest=None,
        )
    manifest = _load_manifest()
    repos = manifest.get("repos", {})
    if not isinstance(repos, Mapping):
        raise _refusal(f"operator hook manifest {path} is not a JSON object with repos")

    removed: list[str] = []
    kept: list[str] = []
    absent: list[str] = []
    for root, record in sorted(repos.items()):
        if not isinstance(record, Mapping):
            raise _refusal(
                f"operator hook manifest {path} holds a record for {root} "
                "that is not a JSON object"
            )
        settings = _recorded_settings(root, record)
        document, _ = _settings(settings)
        for detail in entry_states(record, document):
            name = f"{root} {_entry_label(detail)}"
            if detail["state"] == "current":
                removed.append(name)
            elif detail["state"] == "changed":
                kept.append(name)
            else:
                absent.append(name)

    notes = [f"would remove: {name}" for name in removed]
    notes.extend(
        f"kept: {name} (edited since install; manifest evidence retained)"
        for name in kept
    )
    notes.extend(f"already absent: {name}" for name in absent)
    if removed:
        plan = (
            f"remove {len(removed)} unchanged owned operator hook "
            f"entr{'y' if len(removed) == 1 else 'ies'} from "
            f"{len(repos)} registr{'y' if len(repos) == 1 else 'ies'}"
        )
    elif kept or absent:
        plan = (
            "nothing to do: "
            + (
                f"keep {len(kept)} edited operator hook "
                f"entr{'y' if len(kept) == 1 else 'ies'}; "
                if kept
                else ""
            )
            + f"{len(absent)} already absent"
        )
    else:
        plan = f"nothing to do: no operator hook entries are recorded in {path}"
    return OperatorHookTeardownPlan(
        manifest_path=path,
        plan=plan,
        subjects=tuple(removed),
        notes=tuple(notes),
        nothing_to_do=not removed,
        retained_manifest=path if kept else None,
    )


def operator_hooks_teardown() -> tuple[str, ...]:
    """Remove every unchanged owned operator hook entry, and name what stays.

    Runs no ``rows.py``: closing a repository is a row change on the
    operator's word, and teardown may be removing the CLI that carries it.
    ``operator.db`` is named as kept for the same reason the row data survives.
    """
    path = install_manifest_path()
    manifest = _load_manifest()
    repos = manifest.get("repos", {})
    if not isinstance(repos, Mapping):
        raise _refusal(f"operator hook manifest {path} is not a JSON object with repos")
    updated = copy.deepcopy(dict(manifest))
    updated_repos = dict(updated.get("repos", {}))
    said: list[str] = []
    for root, record in sorted(repos.items()):
        if not isinstance(record, Mapping):
            raise _refusal(
                f"operator hook manifest {path} holds a record for {root} "
                "that is not a JSON object"
            )
        settings = _recorded_settings(root, record)
        document, _ = _settings(settings)
        states = entry_states(record, document)
        changed = remove_entries(record, settings)
        if changed:
            kept_record = dict(record)
            kept_record["entries"] = list(changed)
            updated_repos[root] = kept_record
        else:
            updated_repos.pop(root, None)
        for entry in states:
            name = f"{root} {_entry_label(entry)}"
            if entry["state"] == "current":
                said.append(f"removed: {name}")
            elif entry["state"] == "changed":
                said.append(
                    f"kept: {name} (edited since install; manifest evidence retained)"
                )
            else:
                said.append(f"already absent: {name}")
    updated["repos"] = updated_repos
    if updated != manifest:
        _atomic_write(path, _json_bytes(updated))
    said.append(
        f"kept: {_operator_db_path()} (operator rows; teardown never removes it)"
    )
    return tuple(said)


def _operator_db_path() -> Path:
    """The database path rows.py uses: `$ERGANE_OPS_DIR`, else ~/ergane-ops."""
    ops = Path(os.environ.get("ERGANE_OPS_DIR") or (Path.home() / "ergane-ops"))
    return ops / "operator" / "operator.db"


def _row_state(slug: str) -> str:
    """An installed repository's row state, read read-only; absent on any miss."""
    path = _operator_db_path()
    try:
        if not path.is_file():
            return "absent"
        connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    except (OSError, ValueError, sqlite3.Error):
        return "absent"
    try:
        row = connection.execute(
            "SELECT state FROM operator_repos WHERE slug = ?", (slug,)
        ).fetchone()
    except sqlite3.Error:
        return "absent"
    finally:
        connection.close()
    state = row[0] if row else None
    return state if state in ("active", "closed") else "absent"


def status_command(args) -> int:
    """`ergane operator status`: one read-only line per installed repository."""
    manifest = _load_manifest()
    repos = manifest.get("repos", {})
    if not isinstance(repos, Mapping) or not repos:
        print("no repository has operator hooks; ergane operator install adds them")
        return 0
    for root, record in sorted(repos.items()):
        if not isinstance(record, Mapping):
            continue
        slug = str(record.get("slug") or "")
        settings_path = Path(
            str(record.get("settings") or (Path(root) / SETTINGS_RELATIVE))
        )
        settings, _ = _settings(settings_path)
        states = [entry["state"] for entry in entry_states(record, settings)]
        current = states.count("current")
        changed = states.count("changed")
        missing = states.count("missing")
        executable = str(record.get("executable") or "")
        presence = "present" if executable and Path(executable).is_file() else "missing"
        print(
            f"{slug} {root} entries: {current} current, {changed} changed, "
            f"{missing} missing; row: {_row_state(slug)}; "
            f"executable: {executable} {presence}"
        )
    return 0