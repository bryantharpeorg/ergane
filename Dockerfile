# 088-US3: the Ergane engine container.
#
# This Dockerfile is the source of truth for what the image installs.  It is
# parsed by a committed drift test; removing a required binary fails the test.

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# Install the host-probed and sandbox-toolchain binaries.  Required binary
# names are derived from factory.controlplane.verify._inspect_host and
# factory.workgraph.adapter.BwrapBackend._toolchain:
#   bwrap, git, gh, claude, uv, node, python
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bubblewrap \
        git \
        curl \
        ca-certificates \
        python3 \
        python3-pip \
        python3-venv \
    && rm -rf /var/lib/apt/lists/*

# bubblewrap must land at the path the adapter and the gate both pin.
RUN test -f /usr/bin/bwrap

# gh comes from GitHub's own repository. Ubuntu's is years older and does not
# declare every field the landing poller asks for, so each landing from this
# container failed on its first poll. The step after the ergane install below
# asks this binary whether it does.
RUN install -d -m 755 /etc/apt/keyrings \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
        -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && chmod 644 /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
        > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends gh \
    && rm -rf /var/lib/apt/lists/*

# Node.js is required by the agent toolchain; use the NodeSource LTS install.
RUN curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

# uv is the package manager the factory gates use.
ADD --chmod=755 https://astral.sh/uv/install.sh /tmp/uv-install.sh
RUN /tmp/uv-install.sh \
    && install -m 755 "$HOME/.local/bin/uv" /usr/local/bin/uv \
    && rm /tmp/uv-install.sh

# The agent runners. The first is named by
# factory.workgraph.adapter.DEFAULT_EXECUTABLE; the second (155-US4) is
# factory.verify.toolchain.CODEX_RUNNER, pinned by CODEX_RUNNER_VERSION — the
# container drift test keeps this line in step with those constants.
RUN npm install -g @anthropic-ai/claude-code @openai/codex@0.153.4

# The factory's own distribution (ergane-cli).
COPY . /opt/ergane
WORKDIR /opt/ergane
RUN python3 -m venv .venv \
    && .venv/bin/pip install --no-cache-dir -e /opt/ergane \
    && .venv/bin/pip show ergane-cli >/dev/null \
    && .venv/bin/ergane --help >/dev/null

# Fail the build on a `gh` that cannot answer the landing poller. Offline: it
# reads the fields the binary declares, and the poller's own list of them.
RUN .venv/bin/python -c "import sys; from factory.mergequeue import gh; \
found = gh.inspect_forge_capability(); \
sys.exit(None if found.condition == gh.FORGE_CAPABLE else found.detail)"

# Runtime user: non-root, fixed uid for compose file ownership parity.
#
# The uid is what matters and the account name is not: compose declares
# `user: 1000:1000`, the AppArmor profile and the seccomp policy are written
# against that uid, and `USER` below is numeric. ubuntu:24.04 already ships an
# account at uid 1000 (`ubuntu`), so `useradd -u 1000` fails the build outright
# with `UID 1000 is not unique` — which is why this creates the home directory
# and takes ownership instead of minting a second account for an occupied id.
#
# $HOME is set below and nothing else creates it: `useradd -m` used to, so it is
# made explicitly here. An unwritable $HOME is not cosmetic in this image — the
# agent adapter writes a per-node home under it.
# Every path a compose project mounts a named volume at must ALSO exist here,
# owned by 1000. Docker seeds a fresh named volume from the image's contents at
# that path -- ownership included -- but when the path is absent from the image
# it creates the mount point root-owned, and this container runs as uid 1000.
# All four demo volumes landed root-owned for exactly that reason and the engine
# died on its first write:
#
#   PermissionError: [Errno 13] Permission denied:
#     '/home/ergane/.local/state/ergane/temporal'
#
# Measured 2026-08-26. The paths below are the mount points in
# container/compose.demo.yaml; tests/test_container_volume_ownership.py asserts
# the two files agree, because nothing else connects them and the failure only
# appears on a cold volume.
RUN install -d -m 755 -o 1000 -g 1000 \
        /home/ergane \
        /home/ergane/.local \
        /home/ergane/.local/state \
        /home/ergane/.local/state/ergane \
        /home/ergane/.local/state/ergane/supervision \
        /home/ergane/.config \
        /home/ergane/.config/ergane \
        /home/ergane/repo \
    && chown -R 1000:1000 /opt/ergane
USER 1000:1000

ENV PATH="/opt/ergane/.venv/bin:/usr/local/bin:/usr/bin:$PATH"
ENV HOME="/home/ergane"

ENTRYPOINT ["python3", "-m", "factory.supervision.container_supervisor"]
