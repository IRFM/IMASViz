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
# where the stack is already on the path, run this file directly. The interpreter is picked by what it can import,
# not by which tool is on the path: an explicit `VIRTUAL_ENV` wins, then the
# first of `python3`/`python` that imports `imas`, and `uv` is only the
# fallback for a bare node with no module stack (see below).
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

# --- the interpreter ---------------------------------------------------------
# Everything below goes through "$PY", so the lmdb check and the final exec
# follow the same interpreter. The interpreter is picked by what it can
# import, not by which tool is on the path: `uv run python` would answer
# with a fresh interpreter of its own (a 3.13 here), which carries neither
# the IMAS stack — built for the module's python3.11 — nor the packages
# installed in the user site. An explicit VIRTUAL_ENV wins, then the first
# of python3/python that imports imas — the module stack's interpreter on a
# node with modules. Only when no interpreter on the path imports imas is
# `uv run python` tried, for a bare node with no module stack.
if [ -n "${VIRTUAL_ENV:-}" ] && [ -x "$VIRTUAL_ENV/bin/python" ]; then
    PY=("$VIRTUAL_ENV/bin/python")
else
    PY=()
    for cand in python3 python; do
        if command -v "$cand" >/dev/null 2>&1 \
                && "$cand" -c 'import imas' >/dev/null 2>&1; then
            PY=("$cand")
            break
        fi
    done
    if [ ${#PY[@]} -eq 0 ] && command -v uv >/dev/null 2>&1; then
        PY=(uv run python)
    fi
    if [ ${#PY[@]} -eq 0 ] && command -v python3 >/dev/null 2>&1; then
        PY=(python3)
    elif [ ${#PY[@]} -eq 0 ] && command -v python >/dev/null 2>&1; then
        PY=(python)
    fi
fi
if [ ${#PY[@]} -eq 0 ] || ! "${PY[@]}" -c '' >/dev/null 2>&1; then
    echo "IMASViz: no usable Python interpreter found (looked for" >&2
    echo "         \$VIRTUAL_ENV, a python3/python importing imas," >&2
    echo "         uv, then python3/python)." >&2
    exit 1
fi

# --- the python package the analysis cache needs ----------------------------
# The intermediate-data store of the analysis gestures
# (imasviz/VizAgent/data_cache.py) is py-lmdb: a wheel that carries its own
# LMDB C library, so no system module is needed. It is a requirement of the
# application, not an extra -- installed here on first run, and a node that
# will not take it is refused by name rather than started without it.
if ! "${PY[@]}" -c 'import lmdb' >/dev/null 2>&1; then
    echo "IMASViz: lmdb is missing -- installing it into your user site"
    echo "        (pip install --user lmdb)..."
    # pip's own error stays on the screen when it fails; the named refusal
    # below is the answer either way.
    "${PY[@]}" -m pip install --user --quiet lmdb || true
    if ! "${PY[@]}" -c 'import lmdb' >/dev/null 2>&1 \
            && command -v uv >/dev/null 2>&1; then
        # The interpreter's own pip may be absent (a bare uv environment);
        # `uv pip` installs into the same user site.
        uv pip install --user --quiet lmdb || true
    fi
    if ! "${PY[@]}" -c 'import lmdb' >/dev/null 2>&1; then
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
exec "${PY[@]}" "$VIZ_HOME/imasviz/VizGUI/QtVIZ_GUI.py" "$@"
