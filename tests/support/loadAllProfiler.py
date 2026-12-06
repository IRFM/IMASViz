# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The §6.8 probe: where the wall of the all load goes.

§6.7 measured that `manage_idss(action="load", slices="all")` is the
slowest gesture of a turn -- 22.5 s, more than eight times the next --
and §6.8 opens that wall. This probe runs the gesture three ways on the
reference case and answers, with numbers:

* the **plain wall** -- a fresh case, the open then the all load, nothing
  instrumented. The number to quote beside §6.7's 22.5 s and `test_46`'s
  26 s;
* **where the time goes** -- the same gesture on a fresh view under
  `cProfile`, the walk running on the calling thread (`asynch=False`
  reaches `QVizIDSViewParser.run()` directly, the old `QThreadPool`
  override is gone). The wall of this run carries the profiler's own
  overhead and is not the number to quote -- the **shares** are;
* **what the walk builds versus what the case holds** -- the node counts
  per group of the tree the load leaves, filled against empty
  (`hasAvailableData`, the flag `search_nodes` answers), and the
  backend's own view of the same question through
  `DBEntry.list_filled_paths` -- structure paths, a different count than
  tree nodes: one path stands for a family of slice elements.

Run it to regenerate the pinned snapshot:

    python3 tests/support/loadAllProfiler.py \
        --out tests/fixtures/load_all_profile_2026_12.json

The suite does not re-run it (`test_209`'s pattern: the test pins the
snapshot). The counts are deterministic for the pinned case and are
pinned exactly; the walls and the shares are node-bound and are pinned
by order and name, not by value.
"""

import argparse
import cProfile
import json
import os
import platform
import pstats
import re
import sys
import tempfile
import time

TESTS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

# The harness is the single source of the environment and of the reference
# case: importing it sets VIZ_HOME, the platform, the dictionary pins, and
# answers CASE_URI and the data dictionary the case was written with.
import conftest

CASE_URI = conftest.CASE_URI
CASE_DD = conftest.CASE_DATA_DICTIONARY_VERSION

IDS_NAME = 'equilibrium'
OCCURRENCE = 0

#: The slice level of a display path carries a (N) decoration; the group a
#: node belongs to is the component under it (`time_slice(48)/constraints/…`
#: is `constraints`), or the component itself for the roots (`time`,
#: `ids_properties`).
SLICE_LEVEL = re.compile(r'^time_slice\(\d+\)$')

#: How many rows of the profile are kept, per ordering.
TOP = 20


def _groupOf(path):
    """The group of a node's display path, the slice level set aside."""
    parts = path.split('/')
    rest = [part for part in parts[1:] if not SLICE_LEVEL.match(part)]
    return rest[0] if rest else '(root)'


def _profileRows(profiler):
    """The profile as rows, through `pstats` and not through the raw stats.

    The raw `getstats()` entries are `_lsprof` objects whose sixth field
    is a code descriptor, a string or a list of subentries depending on
    the call -- measured on this Python 3.11.5, and the reason this goes
    through `pstats.Stats`, whose `stats` dict is keyed by
    `(file, lineno, function)` and carries the self time (`tt`) and the
    cumulative time (`ct`) apart. C and builtin calls are rows too: where
    the time goes includes what the interpreter spends below Python.
    """
    ps = pstats.Stats(profiler)
    total = ps.total_tt
    rows = []
    for (filePart, lineno, funcname), entry in ps.stats.items():
        tt, ct = entry[2], entry[3]
        rows.append({
            'function': funcname,
            'file': filePart,
            'lineno': lineno,
            'ncalls': entry[1],
            'tottime_s': round(tt, 4),
            'cumtime_s': round(ct, 4),
            'share_of_profiled': round(tt / total, 4) if total else None,
        })
    return rows, total


def _topRows(rows, index):
    """The TOP rows of the profile under one ordering.

    `index` is `tottime_s` (where the time is spent) or `cumtime_s` (what
    the call stands behind). The shares were computed against the
    profiled total in `_profileRows`, so the rows read as proportions
    even though the profiler inflates the seconds around them.
    """
    return sorted(rows, key=lambda row: row[index], reverse=True)[:TOP]


def _countsOf(view):
    """What the tree holds after the load: totals, and counts per group."""
    nodes = list(view.signalsList)
    total = len(nodes)
    groups = {}
    filled = 0
    for node in nodes:
        isFilled = bool(node.hasAvailableData())
        filled += isFilled
        group = _groupOf(node.getPath())
        entry = groups.setdefault(group, {'group': group, 'nodes': 0,
                                          'filled': 0})
        entry['nodes'] += 1
        entry['filled'] += isFilled
    ordered = sorted(groups.values(), key=lambda entry: entry['nodes'],
                     reverse=True)
    return {'signals_total': total,
            'filled': filled,
            'empty': total - filled,
            'groups': ordered}


def snapshot():
    """The full snapshot: the plain wall, the profile, the counts."""
    # A private HOME, the way the §6.7 probe gives it: the session reads
    # the configuration from HOME and the probe should not depend on what
    # the user's own ~/.imasviz holds.
    os.environ['HOME'] = tempfile.mkdtemp(prefix='loadAllProfileHome')
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from mcp_server.core import McpGuiCore
    session = McpGuiCore()

    # Run 1 -- the plain wall, on a fresh case: the open, then the gesture.
    session.open_case(CASE_URI, CASE_DD)
    started = time.perf_counter()
    answer = session.load_ids(CASE_URI, IDS_NAME, OCCURRENCE, 'all')
    plainWall = time.perf_counter() - started

    # Run 2 -- the same gesture on a fresh view under cProfile. The close
    # and the reopen are what makes the view fresh: a view that holds the
    # occurrence already answers `already` without walking.
    session.close_case(CASE_URI)
    session.open_case(CASE_URI, CASE_DD)
    profiler = cProfile.Profile()
    started = time.perf_counter()
    profiler.enable()
    session.load_ids(CASE_URI, IDS_NAME, OCCURRENCE, 'all')
    profiler.disable()
    profiledWall = time.perf_counter() - started
    rows, total = _profileRows(profiler)

    # What the walk built, and what the backend says the case holds.
    view = session.api.DTVlist[0]
    counts = _countsOf(view)
    started = time.perf_counter()
    filledPaths = view.dataSource.db_entry.list_filled_paths(IDS_NAME,
                                                             OCCURRENCE)
    filledWall = time.perf_counter() - started

    import imas
    import numpy
    import PySide6
    import pyqtgraph
    return {
        'measured': time.strftime('%Y-%m-%d'),
        'case': {'uri': CASE_URI, 'dd_version': CASE_DD},
        'stack': {
            'python': platform.python_version(),
            'numpy': numpy.__version__,
            'PySide6': PySide6.__version__,
            'pyqtgraph': pyqtgraph.__version__,
            'imas': imas.__version__,
        },
        'gesture': ('manage_idss(action="load", ids_name="%s", '
                    'occurrence=%d, slices="all")' % (IDS_NAME, OCCURRENCE)),
        'plain_run': {
            'wall_s': round(plainWall, 3),
            'signals': answer.get('signals'),
            'note': ('a fresh case: open_case then the all load, nothing '
                     'instrumented. §6.7 pinned 22.5 s for the same gesture '
                     'after a first load; test_46 pins 26 s of walking.'),
        },
        'profiled_run': {
            'wall_s': round(profiledWall, 3),
            'profiled_total_s': round(total, 3),
            'note': ('cProfile around the gesture on a fresh view; the wall '
                     'carries the profiler overhead -- read the shares, not '
                     'the seconds.'),
            'top_by_tottime': _topRows(rows, 'tottime_s'),
            'top_by_cumtime': _topRows(rows, 'cumtime_s'),
        },
        'tree': counts,
        'backend': {
            'method': 'DBEntry.list_filled_paths(ids_name, occurrence)',
            'filled_paths_count': len(filledPaths),
            'wall_s': round(filledWall, 3),
            'note': ('structure paths the backend holds data for -- a '
                     'different count than the tree nodes: one path stands '
                     'for a family of slice elements.'),
        },
    }


def main():
    parser = argparse.ArgumentParser(description='the §6.8 load-all probe')
    parser.add_argument('--out', help='write the snapshot JSON here '
                                      '(default: stdout)')
    args = parser.parse_args()
    data = snapshot()
    text = json.dumps(data, indent=2)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as handle:
            handle.write(text + '\n')
        print('wrote %s' % args.out)
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())