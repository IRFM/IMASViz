#!/usr/bin/env bash
# IMASViz — the single launcher, from sources.
#
# CeCILL-C open source license — CEA (France) and LECAD / University of
# Ljubljana (Slovenia). See License.txt at the repository root.
#
# One entry point, thin on purpose: it finds the repository root, settles the
# common environment, and hands off to the GUI. The Python/IMAS module stack
# is the caller's job -- on a node with environment modules,
# `scripts/{,iter,west}/run_imasviz.sh` loads it and delegates here; on a node
# where the stack is already on the path, run this file directly.
#
# The application settles VIZ_HOME from its own position when it is not
# exported (QVizGlobalValues), so a fresh clone runs with no environment of
# its own. Everything here can be overridden from the environment.
#
#   ./launch.sh                        # the GUI (needs an X display)
#   ./launch.sh -u <u> -d <db> ...     # arguments pass straight to the GUI
set -euo pipefail

# --- locate the repository -------------------------------------------------
# The script lives at <repo>/launch.sh; the top-level package is <repo>/imasviz.
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$repo"

# --- common environment (every one overridable from the environment) -------
export VIZ_HOME="${VIZ_HOME:-$repo}"
# UDA is off unless the caller asks for it; it is read by the HLI, not here.
export UDA_DISABLED="${UDA_DISABLED:-1}"
# The window title carries this; a clone of the repository runs the released
# version, 3.0.0.
export IMAS_VIZ_VERSION="${IMAS_VIZ_VERSION:-3.0.0}"
# The app appends VIZ_HOME to sys.path itself; do not replace the PYTHONPATH
# the modules export, it would drop the PySide6/IMAS paths.
export PYTHONPATH="$VIZ_HOME${PYTHONPATH:+:$PYTHONPATH}"

# --- the python package the analysis cache needs ----------------------------
# The intermediate-data store of the analysis gestures
# (imasviz/VizAgent/data_cache.py) is py-lmdb: a wheel that carries its own
# LMDB C library, so no system module is needed. It is a requirement of the
# application, not an extra -- installed here on first run, and a node that
# will not take it is refused by name rather than started without it.
if ! uv run python -c 'import lmdb' >/dev/null 2>&1; then
    echo "IMASViz: lmdb is missing -- installing it into your user site"
    echo "        (pip install --user lmdb)..."
    # pip's own error stays on the screen when it fails; the named refusal
    # below is the answer either way.
    uv run python -m pip install --user --quiet lmdb || true
    if ! uv run python -c 'import lmdb' >/dev/null 2>&1; then
        echo "" >&2
        echo "IMASViz: lmdb is required -- it is the store the analysis" >&2
        echo "gestures keep their results in -- and it could not be" >&2
        echo "installed here. Install it with:" >&2
        echo "" >&2
        echo "    pip install --user lmdb" >&2
        echo "" >&2
        echo "and start IMASViz again." >&2
        exit 1
    fi
    echo "IMASViz: lmdb installed."
fi

# --- the visible window (arguments pass straight through) ------------------
exec uv run python "$VIZ_HOME/imasviz/VizGUI/QtVIZ_GUI.py" "$@"
