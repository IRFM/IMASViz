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
"""The §6.9 probe: what source pruning of the empty nodes would keep.

§6.8 measured the wall of `load_ids_all` and found the tree mostly
empty -- 141 243 empty nodes of 164 792 (86%). The lever it designated,
(i) "do not build the empty nodes", rests on a question §6.8 did not
answer: the backend's filled-paths oracle (`DBEntry.list_filled_paths`)
answers at **family** granularity -- one path names a family of slice
elements, its arrays of structures written without an index -- while the
tree is built per **leaf** and per **element**. Source pruning on the
filled set therefore does not remove all 141 243 empty nodes: it removes
the empty *families* and keeps the filled families whole, empty
elements and all. This probe simulates that pruning on the reference
case and answers, with numbers:

* **how many nodes survive** family-granularity pruning -- the leaves
  whose normalized family key is one the backend names as filled -- and
  how many it would take out;
* **the cross-tabulation** of the tree's own filled flag
  (`hasAvailableData`, the read that settles a leaf's colour) against
  the backend's filled set. A leaf the tree holds as filled but whose
  family the backend does not name is a **disagreement**: pruning on the
  filled set would lose it. That count is what says whether the oracle
  is clean enough to prune by;
* **the split of the empty** -- those in a pruned (empty) family, the
  ceiling of the gain, against those in a kept (filled) family, the part
  family granularity cannot reach without reading every element;
* **the per-group** survivors -- where pruning pays the most;
* **the wall** -- the measured baseline, and a labelled projection of
  the pruned wall (the real pruned wall is measured when the pruning is
  implemented; this probe does not build a pruned tree).

The normalization is the tree's own -- `QVizDataTreeViewBuilder
._tensorKeyOf`, the same one the shipped tensor filter uses to match a
leaf against the filled paths -- so what is measured is the mechanism a
pruning would run, not a copy of it.

Run it to regenerate the pinned snapshot:

    python3 tests/support/emptyNodesProfiler.py \
        --out tests/fixtures/empty_nodes_profile_2026_12.json

The suite does not re-run it (`test_209`/`test_210`'s pattern: the test
pins the snapshot). The counts are deterministic for the pinned case and
are pinned exactly; the wall is node-bound and pinned by order and
margin, not by value.
"""

import argparse
import json
import os
import platform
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
#: `ids_properties`). Duplicated from loadAllProfiler to keep this probe
#: standalone; the two answer the same grouping.
SLICE_LEVEL = re.compile(r'^time_slice\(\d+\)$')

#: §6.8 measured where the load-all wall goes: the view pass
#: (`updateView`, tree construction) stands behind 86% of the profiled
#: time and the IMAS read pass (`loadIDS`) behind 14. The projection below
#: holds the read pass fixed (a pruned load still walks the dictionary) and
#: scales the construction pass by the share of nodes that survive. These
#: two shares are the §6.8 finding, quoted here as the projection's basis.
STAGE_READ_SHARE = 0.14
STAGE_BUILD_SHARE = 0.86


def _groupOf(path):
    """The group of a node's display path, the slice level set aside."""
    parts = path.split('/')
    rest = [part for part in parts[1:] if not SLICE_LEVEL.match(part)]
    return rest[0] if rest else '(root)'


def _classify(nodes, filledSet, builder):
    """Cross-tabulate the tree's filled flag against the backend's set.

    Every leaf of `signalsList` is placed in one of four buckets, by two
    questions: does the tree hold this leaf as filled (`hasAvailableData`,
    settled by reading it while the tree was built), and is its normalized
    family key one the backend names as filled (`list_filled_paths`)? The
    two answers disagree on the leaves that matter -- a filled leaf the
    backend does not name would be lost by pruning on the filled set.

    Returns the bucket counts, the survivor and pruned totals, the
    per-group breakdown, and the number of leaves whose family key came
    out empty (a leaf with no path to name -- an anomaly, counted apart
    rather than silently pruned).
    """
    buckets = {'filled_family_filled': 0,
               'filled_family_empty': 0,
               'empty_family_filled': 0,
               'empty_family_empty': 0}
    groups = {}
    noKey = 0
    for node in nodes:
        key = builder._tensorKeyOf(node) or ''
        filled = bool(node.hasAvailableData())
        familyFilled = key in filledSet
        if not key:
            noKey += 1
        if filled and familyFilled:
            bucket = 'filled_family_filled'
        elif filled:
            bucket = 'filled_family_empty'
        elif familyFilled:
            bucket = 'empty_family_filled'
        else:
            bucket = 'empty_family_empty'
        buckets[bucket] += 1
        group = _groupOf(node.getPath())
        entry = groups.setdefault(group, {'group': group, 'nodes': 0,
                                          'filled': 0, 'survivors': 0})
        entry['nodes'] += 1
        entry['filled'] += filled
        entry['survivors'] += familyFilled

    filledTotal = buckets['filled_family_filled'] + buckets['filled_family_empty']
    survivors = buckets['filled_family_filled'] + buckets['empty_family_filled']
    ordered = sorted(groups.values(), key=lambda entry: entry['nodes'],
                     reverse=True)
    return {
        'buckets': buckets,
        'total': len(nodes),
        'filled': filledTotal,
        'empty': len(nodes) - filledTotal,
        'survivors': survivors,
        'pruned': len(nodes) - survivors,
        'no_family_key': noKey,
        'groups': ordered,
    }


def snapshot():
    """The full snapshot: the baseline wall, the pruning simulation."""
    # A private HOME, the way the §6.7/§6.8 probes give it: the session reads
    # the configuration from HOME and the probe should not depend on what
    # the user's own ~/.imasviz holds.
    os.environ['HOME'] = tempfile.mkdtemp(prefix='emptyNodesProfileHome')
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from mcp_server.core import McpGuiCore
    session = McpGuiCore()

    # The baseline: a fresh case, the open then the all load, nothing
    # instrumented -- the wall §6.8 pinned at 22.5 s and test_46 at 26 s.
    session.open_case(CASE_URI, CASE_DD)
    started = time.perf_counter()
    answer = session.load_ids(CASE_URI, IDS_NAME, OCCURRENCE, 'all')
    baselineWall = time.perf_counter() - started

    view = session.api.DTVlist[0]
    nodes = list(view.signalsList)

    # The backend's own answer to "what does this occurrence hold", and the
    # tree's own normalization of a leaf path to a comparable family key.
    started = time.perf_counter()
    filledPaths = view.dataSource.db_entry.list_filled_paths(IDS_NAME,
                                                             OCCURRENCE)
    filledWall = time.perf_counter() - started
    filledSet = set(filledPaths)

    from imasviz.VizGUI.VizTreeView.QVizDataTreeViewBuilder import \
        QVizDataTreeViewBuilder
    builder = QVizDataTreeViewBuilder()
    classified = _classify(nodes, filledSet, builder)

    total = classified['total']
    survivors = classified['survivors']
    ratio = (survivors / total) if total else None
    projected = (baselineWall * (STAGE_READ_SHARE
                                 + STAGE_BUILD_SHARE * ratio)) if ratio is not None else None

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
        'baseline_run': {
            'wall_s': round(baselineWall, 3),
            'signals': answer.get('signals'),
            'note': ('a fresh case: open_case then the all load, nothing '
                     'instrumented. §6.8 pinned 22.5 s and 164 792 signals; '
                     'test_46 pins 26 s of walking.'),
        },
        'filled_paths': {
            'method': 'DBEntry.list_filled_paths(ids_name, occurrence)',
            'count': len(filledPaths),
            'wall_s': round(filledWall, 3),
            'note': ('family-granularity: one path names a family of slice '
                     'elements, arrays of structures written without an '
                     'index. §6.8 pinned 133 for this occurrence.'),
        },
        'pruning_simulation': classified,
        'wall_projection': {
            'baseline_wall_s': round(baselineWall, 3),
            'survivor_ratio': round(ratio, 4) if ratio is not None else None,
            'stage_read_share': STAGE_READ_SHARE,
            'stage_build_share': STAGE_BUILD_SHARE,
            'projected_wall_s': round(projected, 3) if projected is not None else None,
            'formula': ('baseline * (stage_read_share + '
                        'stage_build_share * survivor_ratio)'),
            'note': ('a projection, not a measurement: the read pass stays '
                     'fixed (a pruned load still walks the dictionary) and '
                     'the construction pass scales by the surviving share. '
                     'The real pruned wall is measured when the pruning is '
                     'implemented -- this probe builds no pruned tree.'),
        },
    }


def main():
    parser = argparse.ArgumentParser(description='the §6.9 empty-nodes probe')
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