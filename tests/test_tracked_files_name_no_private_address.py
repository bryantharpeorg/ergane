"""No file git tracks, or would add next, names a machine on a private network.

Constitution Principle VIII asks for evidence as pasted tool output, and test
fixtures are asked to look real. Both have carried the operator's own network
into the tree. The builder prompt now says to replace such details before a
commit. This module holds the one part of that rule a check can decide without
knowing the operator's names: an address in a private range.

Host names and home paths are not checked. Hundreds of landed files hold them,
and landed evidence is not rewritten.
"""

from __future__ import annotations

import ipaddress
import re
import subprocess
from pathlib import Path

from tests.page_holds_true import REPO_ROOT

#: Home, office and overlay networks. 172.16.0.0/12 is left out on purpose:
#: Docker's default bridges live there, the same on every host, so an address in
#: it says nothing about whose machine it is.
PRIVATE_RANGES = tuple(
    ipaddress.ip_network(text)
    for text in ("10.0.0.0/8", "100.64.0.0/10", "192.168.0.0/16")
)

#: Four dotted numbers that are not part of a longer dotted number.
_DOTTED_QUAD = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d{1,3}){3}(?!\d|\.\d)")

REMEDY = (
    "A file in this repository names an address on a private network. In an example "
    "or a fixture, use a documentation address (RFC 5737): 192.0.2.x, 198.51.100.x "
    "or 203.0.113.x. In pasted evidence, replace it with a placeholder, and do the "
    "same for host names, user names and home paths. A note that is not meant to be "
    "committed belongs outside the checkout or in an ignored path."
)


def private_addresses(text: str) -> list[tuple[int, str]]:
    """Each private address in `text`, with the line it is on.

    A range's own name (`10.0.0.0/8`) is not a machine, so it is not reported.
    """
    found = []
    for number, line in enumerate(text.splitlines(), start=1):
        for quad in _DOTTED_QUAD.findall(line):
            try:
                address = ipaddress.IPv4Address(quad)
            except ValueError:  # 10.0.19045.1 and the like: a version, not a host
                continue
            if any(
                address in network and address != network.network_address
                for network in PRIVATE_RANGES
            ):
                found.append((number, quad))
    return found


def tracked_private_addresses(root: Path) -> tuple[int, list[str]]:
    """How many text files were read, and every `file:line` that offends.

    Files git does not track yet count unless they are ignored. A node's gate runs
    before the factory commits what the builder left uncommitted, so a tracked-only
    scan would pass there and first fail on the pull request.
    """
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=root, check=True, capture_output=True,
    ).stdout.decode("utf-8")
    read, offenders = 0, []
    for name in filter(None, listed.split("\0")):
        path = root / name
        if path.is_symlink() or not path.is_file():
            continue
        content = path.read_bytes()
        if b"\0" in content:
            continue
        read += 1
        offenders += [
            f"{name}:{line}: {address}"
            for line, address in private_addresses(content.decode("utf-8", "replace"))
        ]
    return read, offenders


def test_no_tracked_file_names_a_private_address() -> None:
    read, offenders = tracked_private_addresses(REPO_ROOT)

    assert read, "git listed no text file; the check read nothing"
    assert not offenders, "\n".join([REMEDY, *offenders])


# --- the matcher --------------------------------------------------------------

# Joined at run time, so this file does not report itself.
LAN = ".".join(("192", "168", "1", "5"))
OFFICE = ".".join(("10", "20", "30", "40"))
OVERLAY = ".".join(("100", "101", "102", "103"))


def test_an_address_in_each_private_range_is_caught_with_its_line() -> None:
    text = f"first line\nproxy http://{LAN}:4000\nssh me@{OFFICE}, then {OVERLAY}.\n"

    assert private_addresses(text) == [(2, LAN), (3, OFFICE), (3, OVERLAY)]
    # Output pasted into a JSON or Python string keeps its escapes.
    assert private_addresses(f'"tail": "up\\n{LAN}\\n"') == [(1, LAN)]


def test_other_dotted_numbers_are_left_alone() -> None:
    for text in (
        "http://198.51.100.10:4000",  # documentation range
        "http://127.0.0.1:4000",
        "bridge 172.18.0.4",  # Docker
        "ruff 10.2.1",
        "Windows 10.0.19045.1",
        "schema 1.10.20.30.40",
        "refuses 10.0.0.0/8, 100.64.0.0/10 and 192.168.0.0/16",
    ):
        assert private_addresses(text) == [], text


def test_the_scan_reads_the_text_git_would_commit_and_nothing_else(tmp_path: Path) -> None:
    (tmp_path / "evidence.md").write_text(f"# Run\n\n$ curl {LAN}\n")
    (tmp_path / "clean.md").write_text("$ curl 198.51.100.10\n")
    (tmp_path / "image.bin").write_bytes(b"\0" + LAN.encode())
    (tmp_path / "gone.md").write_text(LAN)
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    (tmp_path / "gone.md").unlink()
    # Not added yet. A node's gate runs before the factory commits what the
    # builder left behind, so this is the first check that can see it.
    (tmp_path / "left-behind.md").write_text(f"proxy {OFFICE}\n")
    (tmp_path / ".gitignore").write_text("/scratch.md\n")
    (tmp_path / "scratch.md").write_text(LAN)

    read, offenders = tracked_private_addresses(tmp_path)

    assert read == 4
    assert sorted(offenders) == [
        f"evidence.md:3: {LAN}",
        f"left-behind.md:1: {OFFICE}",
    ]
