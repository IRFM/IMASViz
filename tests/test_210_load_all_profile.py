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
"""The load-all wall profile, pinned -- chantier 6.8.

§6.7 measured that `manage_idss(action="load", slices="all")` is the
slowest gesture of a turn -- 22.5 s -- and §6.8 opened that wall. The
probe (`support/loadAllProfiler.py`) ran the gesture three ways on the
reference case: a plain run (the wall), the same gesture on a fresh view
under `cProfile` (the walk runs on the calling thread when `asynch=False`
reaches `QVizIDSViewParser.run()` directly), and the counts of what the
tree holds afterwards -- per group, filled against empty, and the
backend's own view through `DBEntry.list_filled_paths`.

The suite does not re-run the probe: this file pins the snapshot
(`fixtures/load_all_profile_2026_12.json`, taken 2026-12-06 on WEST
54924 run 0, dd 3.35.0), the way test_209 pins the latency audit. The
counts are deterministic for the pinned case and are pinned exactly;
the walls and the shares are node-bound and are pinned by order, ratio
and margin, not by value.

What is pinned:

* the snapshot carries what the report reads -- the date, the case, the
  gesture it profiles, the stack;
* the plain run is the wall the registry quotes: over 10 s (measured
  22.5, beside §6.7's 22.5 and test_46's 26), and the signals it
  reports are the tree's own count;
* **tree construction owns the walk**: the view's `updateView` stands
  behind over 70% of the profiled time, and the IMAS read pass
  (`loadIDS`) behind far less -- the wall is what IMASViz does with
  what it read, not the reading;
* **the read that colours a leaf is the biggest cost inside it**:
  `updateStyle`'s cumulative time is over 30% of the profiled total and
  more than `buildNamedDataElement`'s, which is the biggest self-time
  consumer of the walk;
* the call counts are the striking fact: `getDataType` is called tens
  of millions of times for one load;
* the tree counts stand: 164 792 signals of which 23 549 filled and
  141 243 empty, `constraints` alone over 75% of the nodes, and
  `coordinate_system` holding no filled node at all;
* the backend cross-check stands: 133 filled structure paths, answered
  in under a second;
* the registry section §6.8 names what it measured.
"""

import json
import os

FIXTURE = os.path.join(os.path.dirname(__file__), 'fixtures',
                       'load_all_profile_2026_12.json')
REGISTRY = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        os.pardir, 'code_analysis.md')

#: The counts the measurement stands on (2026-12-06, WEST 54924 run 0).
#: The signals total is test_46's pin too -- the two files anchor on the
#: same number from two directions.
SIGNALS_TOTAL = 164792
FILLED = 23549
EMPTY = 141243
CONSTRAINTS_NODES = 133770
CONSTRAINTS_FILLED = 18669
FILLED_PATHS = 133


def _snapshot():
    with open(FIXTURE, encoding='utf-8') as handle:
        return json.load(handle)


def _rows(snapshot, key):
    return snapshot['profiled_run'][key]


def _rowOf(rows, function):
    for row in rows:
        if row['function'] == function:
            return row
    return None


def _groupOf(snapshot, group):
    for entry in snapshot['tree']['groups']:
        if entry['group'] == group:
            return entry
    return None


def test_the_snapshot_carries_what_the_report_reads():
    """Date, case, the gesture it profiles, the stack."""
    data = _snapshot()
    assert data['measured'] == '2026-12-06'
    assert data['case']['dd_version'] == '3.35.0'
    assert 'west/3/54924/0' in data['case']['uri']
    assert 'slices="all"' in data['gesture']
    for name in ('python', 'numpy', 'PySide6', 'pyqtgraph', 'imas'):
        assert data['stack'][name], 'the stack must name %s' % name


def test_the_plain_run_is_the_wall_the_registry_quotes():
    """The uninstrumented wall, and the signals it reports.

    The wall is node-bound and pinned by a generous floor (measured
    22.5 s, beside §6.7's 22.5 s and test_46's 26 s of walking); the
    signals are deterministic and are the tree's own count -- the two
    numbers must agree, or the run measured something else than the tree
    the report reads.
    """
    data = _snapshot()
    plain = data['plain_run']
    assert plain['wall_s'] > 10.0
    assert plain['signals'] == SIGNALS_TOTAL
    assert data['tree']['signals_total'] == plain['signals']


def test_tree_construction_owns_the_walk():
    """Applying the tree to the view stands behind most of the profile.

    `updateView` is the pass that takes the shadow tree the walk built
    and puts it on the Qt view; its cumulative time is over 70% of the
    profiled total, while the IMAS read pass (`loadIDS` -> `walkIDS` ->
    `buildLeaf`) stands behind a small fraction of it. The wall is what
    IMASViz does with what it read, not the reading.
    """
    data = _snapshot()
    total = data['profiled_run']['profiled_total_s']
    cumtimes = _rows(data, 'top_by_cumtime')
    updateView = _rowOf(cumtimes, 'updateView')
    assert updateView is not None, 'the walk must reach the view pass'
    assert updateView['cumtime_s'] > 0.7 * total
    loadIDS = _rowOf(cumtimes, 'loadIDS')
    assert loadIDS is not None
    assert loadIDS['cumtime_s'] < 0.5 * updateView['cumtime_s']
    # The profiled run carries the profiler's own overhead: its wall is
    # above the plain one, which is why the shares are the deliverable.
    assert data['profiled_run']['wall_s'] > data['plain_run']['wall_s']


def test_the_read_that_colours_a_leaf_is_the_biggest_cost_inside():
    """`updateStyle` cumulative over `buildNamedDataElement` self.

    The colour of a leaf is settled by reading it: `updateStyle` is the
    pass that asks, and its cumulative time -- over 30% of the profiled
    total -- is the biggest single cost inside tree construction, more
    than the builder's own element pass. Its self time is a fraction of
    its cumulative: the time is in its callees, the path resolution and
    the IMAS read.
    """
    data = _snapshot()
    total = data['profiled_run']['profiled_total_s']
    cumtimes = _rows(data, 'top_by_cumtime')
    tottimes = _rows(data, 'top_by_tottime')
    updateStyle = _rowOf(cumtimes, 'updateStyle')
    element = _rowOf(cumtimes, 'buildNamedDataElement')
    assert updateStyle is not None and element is not None
    assert updateStyle['cumtime_s'] > 0.3 * total
    assert updateStyle['cumtime_s'] > element['cumtime_s']
    # The biggest self-time consumer of the walk is the builder's own
    # element pass -- the per-node machinery, not the reading.
    assert tottimes[0]['function'] == 'buildNamedDataElement'
    assert updateStyle['tottime_s'] < updateStyle['cumtime_s']


def test_the_call_counts_are_the_striking_fact():
    """`getDataType` is called tens of millions of times for one load.

    One load of one occurrence builds 164 792 signals; the type query
    alone is asked over ten million times. The count is deterministic
    for the pinned case and the code, and pinned by a floor so a refactor
    that merely renames does not break it while a walk that grows the
    calls does show here.
    """
    rows = _rows(_snapshot(), 'top_by_tottime')
    getDataType = _rowOf(rows, 'getDataType')
    assert getDataType is not None
    assert getDataType['ncalls'] > 10000000


def test_the_tree_counts_stand():
    """What the walk builds, and how much of it the case holds.

    Deterministic for the pinned case, pinned exactly: 164 792 signals
    of which 23 549 filled and 141 243 empty -- the tree is mostly
    nodes the case holds nothing for -- and `constraints` alone over
    three quarters of them, while `coordinate_system` holds no filled
    node at all.
    """
    tree = _snapshot()['tree']
    assert tree['signals_total'] == SIGNALS_TOTAL
    assert tree['filled'] == FILLED
    assert tree['empty'] == EMPTY
    assert tree['filled'] + tree['empty'] == tree['signals_total']
    constraints = _groupOf(_snapshot(), 'constraints')
    assert constraints is not None
    assert constraints['nodes'] == CONSTRAINTS_NODES
    assert constraints['filled'] == CONSTRAINTS_FILLED
    assert tree['groups'][0]['group'] == 'constraints'
    assert constraints['nodes'] > 0.75 * tree['signals_total']
    coordinate = _groupOf(_snapshot(), 'coordinate_system')
    assert coordinate is not None
    assert coordinate['filled'] == 0


def test_the_backend_cross_check_stands():
    """The backend's own answer: 133 filled structure paths, fast.

    `DBEntry.list_filled_paths` is the backend's view of the same
    question -- structure paths, a different count than tree nodes, one
    path standing for a family of slice elements. Pinned exactly, and
    pinned to be fast: the question it answers costs less than a second.
    """
    backend = _snapshot()['backend']
    assert backend['filled_paths_count'] == FILLED_PATHS
    assert backend['wall_s'] < 1.0


def test_the_registry_section_names_what_it_measured():
    """The §6.8 report cannot drift from the measurement it reports.

    The facts the report rests on must each appear in the registry
    section, the way test_209 checks the gesture names: a number the
    report stops quoting, or a claim the snapshot does not hold, is a
    drift between the two.
    """
    with open(REGISTRY, encoding='utf-8') as handle:
        text = handle.read()
    start = text.find('### 6.8')
    assert start != -1, 'code_analysis.md carries no section 6.8'
    end = text.find('\n### ', start + 1)
    section = text[start:] if end == -1 else text[start:end]
    for word in ('constraints', 'updateStyle', 'buildNamedDataElement',
                 'getDataType', 'list_filled_paths', '164 792',
                 'load_ids_all'):
        assert word in section, \
            'the §6.8 section does not name %r' % word