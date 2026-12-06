# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""An `all` load over a `first` replaces the view instead of stacking it.

The slice choice is part of a view's identity (`QVizDataTreeView.viewKeyFor`),
so a load that shows an occurrence another way used to leave the occurrence's
earlier view on the tree beside the new one -- nothing took the old one down.
Measured on the reference case (WEST 54924 run 0, `equilibrium` occurrence 0,
49 `time_slice`): a plain load keeps slice 0 (**489** signals), an `all` load
keeps all 49 (**23 817**) -- the pruned counts of chantier 6.9, the default.
Loading `all` over `first` left both up, so the first slice stood twice and the
tree answered 489 + 23 817 = **24 306** signals -- a count no tree shows, 489
of them duplicates of the first slice, and every later *Plot* and family walk
over `signalsList` paid for them.

The agent's `load_ids` now retires the occurrence's earlier views when it puts a
new one up (`QVizDataTreeView.retireOtherViewsOf`): the retired root goes to
`discardedViews`, kept readable for whatever still holds one of its nodes (a
figure's trace reads its node again on every slider move, and a node Qt has
deleted answers "Internal C++ object already deleted"), its signals leave
`signalsList`, and the selection is re-pointed onto the view that stays by the
same `dataKey` a redraw uses.

The retirement is on the **agent** side, not in `QVizLoadOccurrence` or
`showOccurrenceView`, because two views of one occurrence side by side are the
documented *Add a new view* feature -- `test_46` pins that raw behaviour (a
second overlapping view duplicates the slices, as today). This file pins the
agent asking for ONE presentation of the occurrence.

What is pinned, through the agent gesture and on the real case:

* the signal count after the `all` load is the fresh-`all` figure, 23 817, not
  the stacked 24 306 the defect gave;
* the occurrence keeps exactly one view, and it is the `all` one;
* the retired root is kept alive in `discardedViews` and its nodes stay
  readable -- a leaf of the retired slice still answers its path;
* a quantity selected from the retired slice is re-pointed onto the view that
  stays -- still selected, no longer the retired node -- rather than left on a
  branch the tree no longer shows or dropped out of the selection.
"""

import pytest

from imasviz.VizAgent.core import ALL, FIRST, McpGuiCore
from imasviz.VizDataAccess.VizTimeSlices import ALL_SLICES, FIRST_SLICE

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

IDS_NAME = 'equilibrium'
OCC = 0
FIRST_LABEL = FIRST_SLICE.viewLabel()   # 'displaying first time slice'
ALL_LABEL = ALL_SLICES.viewLabel()      # 'displaying all time slices'
#: What a plain load of occurrence 0 keeps, and what a fresh `all` keeps --
#: the pruned numbers `test_46` measures on this same case (chantier 6.9, the
#: default; 3368 and 164792 before it). The defect stacked them.
ONE_SLICE_SIGNALS = 489
ALL_SLICES_SIGNALS = 23817
STACKED_SIGNALS = ONE_SLICE_SIGNALS + ALL_SLICES_SIGNALS   # 24 306

pytestmark = [pytest.mark.case, pytest.mark.ui]


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One session of the core on the reference case, with its own `HOME`.

    The suite does not isolate `$HOME`; the helpers read it when called. The
    case is opened here and the loads happen in the test, so the sequence the
    defect lived in -- `first`, a selection, then `all` -- is the one written.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('replaceViewHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    try:
        yield session
    finally:
        patch.undo()


def test_an_all_load_over_a_first_replaces_the_view(core):
    view = core._viewForUri(CASE_URI)

    # -- the plain load: the first slice only, and its view on the tree.
    first = core.load_ids(CASE_URI, IDS_NAME, OCC, slices=FIRST)
    assert first['signals'] == ONE_SLICE_SIGNALS, first
    firstRoot = view.occurrenceViews[(IDS_NAME, OCC, FIRST_LABEL)]

    # -- a quantity of that slice, selected: the entry the redraw re-points.
    slice0 = [node for node in view.signalsList
              if '/time_slice(0)/' in node.getPath() and node.hasAvailableData()]
    assert slice0, 'the first slice holds no leaf with data to select'
    node0 = slice0[0]
    node0Path = node0.getPath()
    key0 = view.dataSource.dataKey(node0)
    core.select_signals(CASE_URI, [node0Path], additive=False)
    assert key0 in view.selectedSignalsDict, 'the selection did not take the node'

    # -- the `all` load over it: it replaces the `first` view, it does not stack.
    whole = core.load_ids(CASE_URI, IDS_NAME, OCC, slices=ALL)

    # The count is the fresh-`all` one. The defect answered the stacked one,
    # with the first slice standing twice.
    assert whole['signals'] == ALL_SLICES_SIGNALS, (
        'the tree answers %d signals; the defect stacked the two views to %d, '
        'and a fresh `all` is %d'
        % (whole['signals'], STACKED_SIGNALS, ALL_SLICES_SIGNALS))

    # The occurrence keeps exactly one view, and it is the `all` one.
    kept = [key for key in view.occurrenceViews
            if key[0] == IDS_NAME and key[1] == OCC]
    assert kept == [(IDS_NAME, OCC, ALL_LABEL)], (
        'the occurrence keeps %s' % kept)

    # The retired root is kept alive, and what it holds stays readable -- a
    # leaf of the retired slice still answers its path, not a deleted C++ object.
    assert any(retired is firstRoot for retired in view.discardedViews), (
        'the retired root left no trace in discardedViews')
    assert node0.getPath() == node0Path, (
        'a node of the retired slice is no longer readable')

    # The selection was re-pointed onto the view that stays: still selected, no
    # longer the retired node, same quantity.
    entry = view.selectedSignalsDict.get(key0)
    assert entry is not None, 'the selected quantity left the selection'
    assert entry['QTreeWidgetItem'] is not node0, (
        'the selection still points at the retired node')
    assert entry['QTreeWidgetItem'].getPath() == node0Path, (
        'the re-pointed node is not the same quantity')