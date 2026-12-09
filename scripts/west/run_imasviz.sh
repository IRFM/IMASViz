#!/usr/bin/env bash
# IMASViz — WEST launcher (visible window), from sources.
#
# CeCILL-C open source license — CEA (France) and LECAD / University of
# Ljubljana (Slovenia). See License.txt at the repository root.
#
# On WEST the Python stack (PySide6, PyQtGraph, matplotlib, IMAS-Python) is
# pip-installed into a virtualenv at ~/.imasviz/venv; the IMAS core libraries
# come from `module load IMAS`. Both are set up here, then it delegates to the
# single launcher at the repository root. `module` is a shell function — never
# piped.
set -euo pipefail

# --- python virtualenv --------------------------------------------------------
# lmdb (py-lmdb, the store the analysis gestures keep their results in) is a
# requirement of the application; inside the venv `pip install --user` does
# not apply (user site-packages are not visible there), so it is part of the
# venv's own packages -- and the ensure line below covers a venv an older
# script built without it.
venv="${HOME}/.imasviz/venv"
if [ ! -d "$venv" ]; then
    python3 -m venv "$venv"
    python3 -m pip install --quiet --upgrade pip
    python3 -m pip install --quiet IMAS-Python PySide6 PyQtGraph matplotlib lmdb
fi
# Activate (always; the venv may already be loaded) and ensure packages.
source "$venv/bin/activate"
python3 -c "import imas, lmdb" 2>/dev/null || \
    python3 -m pip install --quiet IMAS-Python PySide6 PyQtGraph matplotlib lmdb

# --- modules (WEST core) -------------------------------------------------------
module load IMAS

# --- delegate ------------------------------------------------------------------
# The script lives in <repo>/scripts/west; the launcher is <repo>/launch.sh.
# The active venv stays on PATH, so launch.sh's `python` is the venv's python.
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$repo/launch.sh" "$@"
