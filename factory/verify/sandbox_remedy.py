"""Single source of sandbox-refusal remedy text.

The demo driver's sandbox refusal and the host probe's bwrap finding both read
from this module, so the two tiers cannot drift into two different pieces of
advice. It takes the probe's stderr and returns the remedy that matches the
failure it recognises. It prints commands and never runs one: a host's security
policy is the operator's to change.
"""

from __future__ import annotations

import re
from pathlib import Path

#: Profile this repository ships for the host's AppArmor policy.
BWRAP_APPARMOR_PROFILE_PATH = "container/ergane-bwrap.apparmor"

#: The same file as the wheel installs it (pyproject's force-include). A checkout
#: does not have this one, and an installed Ergane does not have the one above.
_PACKAGED_PROFILE = Path(__file__).resolve().parents[1] / BWRAP_APPARMOR_PROFILE_PATH

#: Where AppArmor reads profiles from when the host starts.
_HOST_PROFILE = "/etc/apparmor.d/bwrap"

#: The profile some hosts load for the same binary, under the same profile name.
_STOCK_PROFILE = "/etc/apparmor.d/bwrap-userns-restrict"

_UID_MAP_RE = re.compile(r"setting up uid map: Permission denied")
_MOUNT_PROC_RE = re.compile(r"Can't mount proc")
#: Bubblewrap up to 0.11.0 says "creating new namespace"; 0.11.1 reworded it.
_NO_NAMESPACE_RE = re.compile(r"No permissions to creat(?:e a|ing) new namespace")


def _load_profile() -> str:
    """How to load the shipped profile, and where a copy of it can be found.

    The container prints this text too, and the profile has to be loaded on the
    host outside it, so a path that exists here is said to be a path here.
    """
    steps = (
        f"copy the profile this repository ships, `{BWRAP_APPARMOR_PROFILE_PATH}`, "
        f"to `{_HOST_PROFILE}` on the host, where a restart also loads it, and run "
        f"`sudo apparmor_parser -r {_HOST_PROFILE}`."
    )
    if _PACKAGED_PROFILE.is_file():
        steps += f" A copy is at `{_PACKAGED_PROFILE}` on the machine running this command."
    return steps


_APPARMOR_REMEDY = (
    "remedy: AppArmor's unprivileged-userns restriction refused the sandbox "
    "(`kernel.apparmor_restrict_unprivileged_userns=1`). The `apparmor=unconfined` "
    "option on the container does not lift it, because AppArmor attaches by "
    "executable path on exec. To lift it, "
)

#: The order matters. Both files define a profile named `bwrap`, so unloading the
#: stock one after loading Ergane's would unload Ergane's.
_NO_NAMESPACE_REMEDY = (
    "remedy: the kernel refused `bwrap` a user namespace of its own. Where "
    f"`{_STOCK_PROFILE}` is loaded, that profile is why: it lets a sandbox start "
    "and refuses another one inside it. Replace it, in this order: "
    f"`sudo ln -s {_STOCK_PROFILE} /etc/apparmor.d/disable/`, then "
    f"`sudo apparmor_parser -R {_STOCK_PROFILE}`, and only then "
)
_NO_NAMESPACE_ELSEWHERE = (
    " Where that stock profile is not loaded, something else turns user namespaces "
    "off, such as a sysctl or a container's seccomp profile. "
)

_MASKED_PROC_REMEDY = (
    "remedy: Docker's masked `/proc` paths refused the fresh procfs mount the "
    "sandbox needs (bubblewrap#284). Add "
    "`security_opt: [systempaths=unconfined]` to the engine service — it is "
    "already set in container/compose.demo.yaml."
)


def sandbox_remedy(stderr: str) -> str:
    """Return the remedy that matches a sandbox probe's stderr.

    Three failures are recognised:
    - ``setting up uid map: Permission denied`` — AppArmor's
      ``kernel.apparmor_restrict_unprivileged_userns`` restriction.
    - ``No permissions to create a new namespace`` (``creating new namespace``
      before bubblewrap 0.11.1) — a sandbox inside a sandbox, refused by the stock
      ``bwrap-userns-restrict`` profile.
    - ``Can't mount proc`` — Docker's masked ``/proc`` paths.

    Anything else returns the probe's own stderr verbatim plus a line that admits
    the failure is unrecognised and names the remedies for the two shapes that stop
    every sandbox as candidates.
    """
    if _UID_MAP_RE.search(stderr):
        return _APPARMOR_REMEDY + _load_profile()
    if _NO_NAMESPACE_RE.search(stderr):
        # Bubblewrap can name the very sysctl. The host probe prints this text and
        # not the stderr, so what is not quoted here is lost.
        return (
            f"{_NO_NAMESPACE_REMEDY}{_load_profile()}{_NO_NAMESPACE_ELSEWHERE}"
            f"bubblewrap said: {stderr.strip()}"
        )
    if _MOUNT_PROC_RE.search(stderr):
        return _MASKED_PROC_REMEDY

    return (
        f"{stderr}\n"
        "The failure above is not one of the two known shapes. "
        "Known remedies are: load the AppArmor profile for bwrap at "
        f"`{BWRAP_APPARMOR_PROFILE_PATH}` (which allows unprivileged user namespaces "
        "despite `kernel.apparmor_restrict_unprivileged_userns=1`), or set "
        "`security_opt: [systempaths=unconfined]` on the engine service."
    )
