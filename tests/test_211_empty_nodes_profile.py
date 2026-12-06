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
"""The empty-nodes pruning potential, pinned -- chantier 6.9.

§6.8 measured that `load_ids_all` builds 164 792 nodes of which 141 243
(86%) are empty, and designated the lever (i): do not build the empty
nodes. But the backend's filled-paths oracle answers at **family**
granularity -- one path names a family of slice elements -- while the
tree is built per **leaf** and per **element**, so the question §6.8 left
open was: how much of the empty does family-granularity pruning actually
remove, and does it lose any filled data?

The probe (`support/emptyNodesProfiler.py`) simulated that pruning on the
reference case: it cross-tabulated the tree's own filled flag
(`hasAvailableData`, settled by reading each leaf) against the backend's
filled set (`list_filled_paths`), matching each leaf's family key with
the tree's own normalization (`QVizDataTreeViewBuilder._tensorKeyOf`, the
same one the shipped tensor filter uses). This file pins the snapshot
(`fixtures/empty_nodes_profile_2026_12.json`, taken 2026-12-06 on WEST
54924 run 0, dd 3.35.0), the way test_210 pins the load-all profile. The
suite does not re-run the probe. The counts are deterministic for the
pinned case and are pinned exactly; the walls are node-bound and are
pinned by order and margin, not by value.

What is pinned:

* the snapshot carries what the report reads -- the date, the case, the
  gesture it simulates, the stack;
* the baseline is §6.8's wall and count: over 10 s (measured 22.6) for
  164 792 signals, the tree's own count;
* **the oracle is clean**: not one leaf the tree holds as filled has a
  family key the backend does not name (`filled_family_empty == 0`), so
  pruning on the filled set loses no filled data -- the fact that makes
  the lever safe;
* **the gain is real and near the paper ceiling**: 23 817 of 164 792
  nodes survive family-granularity pruning (14.45%) and 140 975 (85.5%)
  are pruned -- and of the 141 243 empty, only 268 (0.19%) sit in a
  kept (filled) family, the part family granularity cannot reach without
  reading every element;
* the group breakdown holds: `constraints` (81% of the tree) prunes from
  133 770 to 18 669, and `coordinate_system` and
  `boundary_secondary_separatrix` prune to zero;
* the backend cross-check holds: 133 filled family paths, answered in
  under a second;
* the wall projection sits below the baseline -- the read pass stays
  fixed and the construction pass scales by the surviving share. It is a
  projection, not a measurement;
* the registry section §6.9 names what it measured.
"""

import json
import os

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures',
                       'empty_nodes_profile_2026_12.json')
REGISTRY = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        os.pardir, 'code_analysis.md')

#: The counts the measurement stands on (2026-12-06, WEST 54924 run 0).
#: The signals total is test_46's and test_210's pin too -- the files
#: anchor on the same number from three directions.
SIGNALS_TOTAL = 164792
FILLED = 23549
EMPTY = 141243
FILLED_PATHS = 133
SURVIVORS = 23817
PRUNED = 140975
FILLED_FAMILY_FILLED = 23549
FILLED_FAMILY_EMPTY = 0
EMPTY_FAMILY_FILLED = 268
EMPTY_FAMILY_EMPTY = 140975
CONSTRAINTS_NODES = 133770
CONSTRAINTS_SURVIVORS = 18669


def _snapshot():
    with open(FIXTURE, encoding='utf-8') as handle:
        return json.load(handle)


def _groupOf(snapshot, group):
    for entry in snapshot['pruning_simulation']['groups']:
        if entry['group'] == group:
            return entry
    return None


def test_the_snapshot_carries_what_the_report_reads():
    """Date, case, the gesture it simulates, the stack."""
    data = _snapshot()
    assert data['measured'] == '2026-12-06'
    assert data['case']['dd_version'] == '3.35.0'
    assert 'west/3/54924/0' in data['case']['uri']
    assert 'slices="all"' in data['gesture']
    for name in ('python', 'numpy', 'PySide6', 'pyqtgraph', 'imas'):
        assert data['stack'][name], 'the stack must name %s' % name


def test_the_baseline_is_the_wall_and_count_6_8_pinned():
    """The uninstrumented wall, and the signals it reports.

    The wall is node-bound and pinned by a generous floor (measured
    22.6 s, beside §6.8's 22.5 s and test_46's 26 s of walking); the
    signals are deterministic and are the tree's own count -- the two
    numbers must agree, or the run measured something else than the tree
    the report reads.
    """
    data = _snapshot()
    baseline = data['baseline_run']
    assert baseline['wall_s'] > 10.0
    assert baseline['signals'] == SIGNALS_TOTAL
    assert data['pruning_simulation']['total'] == baseline['signals']


def test_the_oracle_is_clean_pruning_loses_no_filled_data():
    """The headline: `filled_family_empty == 0`.

    Every leaf the tree holds as filled (`hasAvailableData`, settled by
    reading it while the tree was built) has a family key the backend
    names as filled. So pruning on the filled set takes out no filled
    node -- the fact that makes the lever safe. Pinned exactly: a
    disagreement here is a finding, not a flake.
    """
    buckets = _snapshot()['pruning_simulation']['buckets']
    assert buckets['filled_family_empty'] == FILLED_FAMILY_EMPTY
    assert buckets['filled_family_filled'] == FILLED_FAMILY_FILLED


def test_the_gain_is_near_the_paper_ceiling():
    """23 817 survive, 140 975 are pruned, and the empty split holds.

    Family-granularity pruning keeps 14.45% of the nodes and takes out
    85.5% -- near the 86% the empty nodes are of the tree, because only
    268 of the 141 243 empty (0.19%) sit in a kept (filled) family: the
    part family granularity cannot reach without reading every element.
    Deterministic for the pinned case, pinned exactly.
    """
    sim = _snapshot()['pruning_simulation']
    assert sim['total'] == SIGNALS_TOTAL
    assert sim['filled'] == FILLED
    assert sim['empty'] == EMPTY
    assert sim['filled'] + sim['empty'] == sim['total']
    assert sim['survivors'] == SURVIVORS
    assert sim['pruned'] == PRUNED
    assert sim['survivors'] + sim['pruned'] == sim['total']
    assert sim['no_family_key'] == 0
    buckets = sim['buckets']
    assert buckets['empty_family_filled'] == EMPTY_FAMILY_FILLED
    assert buckets['empty_family_empty'] == EMPTY_FAMILY_EMPTY
    # The surviving share is the gain, as a proportion: well under a fifth.
    assert sim['survivors'] / sim['total'] < 0.2


def test_the_group_breakdown_holds():
    """constraints prunes from 133 770 to 18 669; two groups to zero.

    `constraints` alone is 81% of the tree, and pruning takes 115 101 of
    its nodes; `coordinate_system` (3 969 nodes, none filled) and
    `boundary_secondary_separatrix` (784, none filled) prune entirely.
    """
    sim = _snapshot()['pruning_simulation']
    constraints = _groupOf(_snapshot(), 'constraints')
    assert constraints is not None
    assert constraints['nodes'] == CONSTRAINTS_NODES
    assert constraints['survivors'] == CONSTRAINTS_SURVIVORS
    assert sim['groups'][0]['group'] == 'constraints'
    coordinate = _groupOf(_snapshot(), 'coordinate_system')
    assert coordinate is not None
    assert coordinate['survivors'] == 0
    secondary = _groupOf(_snapshot(), 'boundary_secondary_separatrix')
    assert secondary is not None
    assert secondary['survivors'] == 0


def test_the_backend_cross_check_stands():
    """The backend's own answer: 133 filled family paths, fast.

    `DBEntry.list_filled_paths` answers at family granularity -- one path
    for a family of slice elements -- and is what the pruning would run
    on. Pinned exactly, and pinned to be fast: under a second.
    """
    backend = _snapshot()['filled_paths']
    assert backend['count'] == FILLED_PATHS
    assert backend['wall_s'] < 1.0


def test_the_wall_projection_is_below_the_baseline():
    """A projection, not a measurement: pinned by direction and formula.

    The read pass stays fixed (a pruned load still walks the dictionary)
    and the construction pass scales by the surviving share, so the
    projected wall sits below the baseline. The formula and the surviving
    share must agree with the snapshot's own counts, or the projection is
    not the one the report quotes.
    """
    data = _snapshot()
    projection = data['wall_projection']
    assert projection['baseline_wall_s'] > 10.0
    assert projection['projected_wall_s'] < projection['baseline_wall_s']
    sim = data['pruning_simulation']
    ratio = sim['survivors'] / sim['total']
    assert abs(projection['survivor_ratio'] - ratio) < 0.001
    expected = projection['baseline_wall_s'] * (
        projection['stage_read_share']
        + projection['stage_build_share'] * ratio)
    assert abs(projection['projected_wall_s'] - expected) < 0.05


def test_the_registry_section_names_what_it_measured():
    """The §6.9 report cannot drift from the measurement it reports.

    The facts the report rests on must each appear in the registry
    section, the way test_210 checks the gesture names: a number the
    report stops quoting, or a claim the snapshot does not hold, is a
    drift between the two.
    """
    with open(REGISTRY, encoding='utf-8') as handle:
        text = handle.read()
    start = text.find('### 6.9')
    assert start != -1, 'code_analysis.md carries no section 6.9'
    end = text.find('\n### ', start + 1)
    section = text[start:] if end == -1 else text[start:end]
    for word in ('constraints', 'list_filled_paths', '164 792', '23 817',
                 '140 975', 'load_ids_all'):
        assert word in section, \
            'the §6.9 section does not name %r' % word