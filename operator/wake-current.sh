#!/bin/sh
# Run the current worker version's deployed operator/wake.py, in dry-run.
#
# The timer (operator/systemd/ergane-operator-wake.timer) runs this every two
# minutes. The launcher stays a version lookup and one exec: the deployed tree
# holds its own venv, but the wake needs only the system python3.
#
# Exit status 4: the current worker version, or its operator/wake.py, was not
# found. Nothing ran.
set -eu

checkout="${ERGANE_OPERATOR_CHECKOUT:-$HOME/code/ergane}"
deployments="${ERGANE_DEPLOYMENTS_DIR:-$HOME/.local/state/ergane/supervision/deployments}"
temporal="${ERGANE_TEMPORAL_BIN:-$HOME/.temporalio/bin/temporal}"

# The version Temporal holds current, which decides which tree is running.
# ergane-env.sh prints export lines; they are evaluated silently.
version=$(cd "$checkout" && eval "$(scripts/ergane-env.sh)" >/dev/null 2>&1 \
    && "$temporal" worker deployment describe --namespace factory --name ergane-worker \
    | awk '$1 == "CurrentVersionBuildID" {print $2}')

if [ -z "$version" ]; then
    echo "ergane-operator-wake: no current worker version: $temporal named no CurrentVersionBuildID for ergane-worker (is the checkout at $checkout and is Temporal up?)" >&2
    exit 4
fi

tree="$deployments/$version/tree"
if [ ! -f "$tree/operator/wake.py" ]; then
    echo "ergane-operator-wake: no operator/wake.py in the current worker version's tree: $tree" >&2
    exit 4
fi

if [ -n "${ERGANE_OPERATOR_LANES:-}" ]; then
    exec python3 -I "$tree/operator/wake.py" --act "$ERGANE_OPERATOR_LANES" --checkout "$checkout"
fi
exec python3 -I "$tree/operator/wake.py" --dry-run --checkout "$checkout"
