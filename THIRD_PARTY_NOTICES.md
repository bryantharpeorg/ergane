# Third-party notices

Ergane itself is licensed under the Apache License, Version 2.0 — see `LICENSE`.

This repository also **redistributes** material written by other people. That
material is not Ergane's to relicense: it stays under its own terms, which is why
it is listed here rather than folded into the top-level license. Spec Kit is
MIT-licensed, and MIT's one obligation is that its copyright notice and
permission notice travel with the copy. The Moby profiles are Apache-2.0, which
asks for a copy of the license, a statement of what was changed, and the
upstream notices. This file is how they travel.

If you vendor further third-party material into this tree, add it here in the
same commit. A notice added later is a notice that was missing in between.

---

## Spec Kit — Copyright GitHub, Inc.

- **Upstream:** <https://github.com/github/spec-kit>
- **License:** MIT
- **Where it lives here:**
  - `.specify/` — templates, shell scripts and workflow definitions for spec-driven
    development. The constitution in `.specify/memory/` is Ergane's own, written
    on Spec Kit's template.

Ergane's spec workflow is built on Spec Kit's structure; `specs/<feature>/` and
the `.specify/` layout are its conventions, not Ergane's inventions.

Spec Kit's authoring *skills* are no longer vendored here. They are a tool an
operator installs, not material this repository redistributes, so they are named
as a prerequisite in `README.md` and left to the operator's own agent
configuration. The same went for the third-party skill collection this tree used
to carry under `.agents/skills/`: removed rather than relicensed, because a
development-time convenience is not something a repository should be shipping on
someone else's behalf.

---

## Moby — Copyright Docker, Inc.

- **Upstream:** <https://github.com/moby/moby>, version v28.3.3
- **License:** Apache License, Version 2.0. The full text is in `LICENSE`, which
  is the same license Ergane uses.
- **Where it lives here, and what was changed:**
  - `container/seccomp-ergane.json` — from Moby's `profiles/seccomp/default.json`.
    The rule that refuses `clone3` was removed, and a rule was added that always
    allows `unshare`, `clone`, `clone3`, `mount`, `umount2`, `pivot_root` and
    `setns`.
  - `container/ergane-engine.profile` — from Moby's
    `profiles/apparmor` `docker-default` template. It was written out as a
    stand-alone profile under a new name, with `abi <abi/4.0>` and rules allowing
    `userns`, `mount` and `pivot_root` added.

`ergane install` copies both files next to the compose project it generates, and
the wheel carries them under `factory/container/`.

Moby's own NOTICE file says, in the part that applies to these two files:

```
Docker
Copyright 2012-2017 Docker, Inc.

This product includes software developed at Docker, Inc. (https://www.docker.com).
```

Its license file carries `Copyright 2013-2018 Docker, Inc.`

---

## Contributor Covenant

- **Upstream:** <https://www.contributor-covenant.org>, version 2.1
- **License:** [Creative Commons Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
- **Where it lives here:** `CODE_OF_CONDUCT.md`. The only change is the contact
  for reports.

---

## MIT License

Spec Kit is distributed under the following terms.

```
MIT License

Copyright (c) GitHub, Inc.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## Runtime dependencies

Ergane's declared dependencies are installed from PyPI rather than vendored, so
their licenses are not reproduced here — they travel with the packages. For the
record, none of them is copyleft:

| Package | License |
| --- | --- |
| `temporalio` | MIT |
| `httpx` | BSD-3-Clause |
| `pyyaml` | MIT |
| `python-telegram-bot` | LGPL-3.0 (used unmodified, as a library) |

`python-telegram-bot` is the one worth naming explicitly: it is LGPL, which is
compatible with Apache-2.0 for a project that merely *uses* the library without
modifying it, as Ergane does. Modifying it in-tree would change that analysis.
