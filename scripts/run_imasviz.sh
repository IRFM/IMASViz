#!/usr/bin/env bash
# ImasViz — launcher for the gateway (this node), from sources.
#
# CeCILL-C open source license — CEA (France) and LECAD / University of
# Ljubljana (Slovenia). See License.txt at the repository root.
#
# Loads this node's module stack, then delegates to the single launcher at
# the repository root (the environment and the exec). On this gateway the HLI
# is the **intel** one: the foss variant does not load its SciPy-bundle
# requirement here. `module` is a shell function — it is never piped, a pipe
# would run it in a subshell and lose the environment it sets.
set -euo pipefail

# --- modules (intel stack) -------------------------------------------------
module load ach-modules
module load PySide6/6.6.2-GCCcore-13.2.0
module load IMAS-Python/2.3.0-intel-2023b
module load PyQtGraph/0.13.7-intel-2023b

# --- delegate ---------------------------------------------------------------
# The script lives in <repo>/scripts; the single launcher is <repo>/launch.sh.
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec bash "$repo/launch.sh" "$@"
