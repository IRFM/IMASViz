#!/usr/bin/env bash
# IMASViz — ITER HPC launcher (visible window), from sources.
#
# CeCILL-C open source license — CEA (France) and LECAD / University of
# Ljubljana (Slovenia). See License.txt at the repository root.
#
# Loads the ITER HPC module stack, then delegates to the single launcher at
# the repository root. `module` is a shell function — it is never piped.
set -euo pipefail

# --- modules (ITER HPC stack) ----------------------------------------------
module load IMAS-Core
module load IMAS-Python
module load PyQtGraph
module load matplotlib

# --- delegate ----------------------------------------------------------------
# The script lives in <repo>/scripts/iter; the launcher is <repo>/launch.sh.
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
exec bash "$repo/launch.sh" "$@"
