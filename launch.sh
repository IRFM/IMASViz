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

# --- the visible window (arguments pass straight through) ------------------
exec python "$VIZ_HOME/imasviz/VizGUI/QtVIZ_GUI.py" "$@"
