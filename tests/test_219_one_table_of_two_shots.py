# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""One table of two shots: `into_figure_key` merges panels into an open window.

The field shape (2026-12-07, « à partir de l'équilibre, sur un plot table,
compare j_tor pour 65930 et 65931 »): the model drew the table of the first
shot and then reported it could not add the second -- `plot(mode="table")`
took no `into_figure_key`, so the merge was inexpressible and the answer a
dead end. The merge itself was already drawn architecturally: a panel holds
its own `(view, node)` pair, `all_DTV` fills a window from several views,
and `AddNodeToFigure` records the case each quantity came from. What was
missing was the gesture -- a command that adds panels to an **existing**
window instead of opening one.

`into_figure_key` is that gesture now, on both `plot_table` and
`plot_stacked`. The quantities are read from the case the call names and
laid in the free cells of the window it names -- which may be a window of
another case. The window is the user's, and the rule the merge follows is
the one that follows from it:

* a key no window answers is refused by name, pointing at the *Windows*
  menu;
* a key that answers a window of another kind is refused by name, saying
  which gesture that window takes;
* a call that adds no curve is refused ("Nothing to add") and takes the
  panels it added back out -- the window goes back to the state it had, and
  a window this command did not draw is never deleted;
* a `rows` no added panel walked is refused the same way: judged on the
  panels **this call** drew, the earlier ones belonging to an earlier call.

Pinned here on two levels. Hermetically, on real frames and stub reads --
the reference case holds no two-axis leaf the suite may load, and the merge
mechanism is case-independent. On the case, the field's own shape: `j_tor`
of `equilibrium` measured filled in west/3/54924/0 **and** west/3/55799/0
(probe of 2026-12-07), so the cross-shot table runs on shots this node
holds -- 65930 and 65931 are the field's, not this node's.
"""

import inspect

import numpy as np
import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.tools_tables import ACTION_PARAMETERS
from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis, QVizAxesSpec
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsTable import \
    QVizPlotAsTable
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizTablePlot import QVizTablePlot

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

from support import ownership

JTOR = 'equilibrium.time_slice[0].profiles_1d.j_tor'
BASE = '/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/west/3'
SECOND_URI = 'imas:hdf5?path=%s/55799/0' % BASE


# ------------------------------------------------------------- the stubs

class StubNode:
    """The tree node the panel is drawn from: the spellings the label reads."""

    def getName(self):
        return 'equilibrium.time_slice[0].profiles_1d.j_tor'

    def getParametrizedDataPath(self):
        return 'equilibrium.time_slice[itime].profiles_1d.j_tor'

    def getUnits(self):
        return 'A'

    def getData(self):
        return None

    def getDataSource(self):
        # The case prefix reads a source's uri through the node. A stub
        # stands for a node of the view it is handed to, and that view's
        # uri is what the prefix asks for -- answered by the view's owner.
        return None


class StubAccess:
    """The read the panel asks: the `hard_x_rays` field shape of test_217 --
    a leaf whose rows walk one band coordinate, drawn along the clock."""

    def plan(self, treeNode, plotWidget, as_function_of_time=None):
        axes = [QVizAxis(origin=QVizAxis.AOS, level=1, placeholder='i',
                         name='channel', idsName='hard_x_rays'),
                QVizAxis(origin=QVizAxis.LEAF, level=1,
                         coordinate='hard_x_rays.energy_band',
                         idsName='hard_x_rays')]
        return QVizAxesSpec(axes, idsName='hard_x_rays'), None, True, [1]

    def GetSignal(self, treeNode=None, plotWidget=None,
                  as_function_of_time=None):
        x = np.array([np.arange(10.0)])
        y = np.arange(80.0).reshape(8, 10)
        return x, y

    def slicesFor(self, treeNode, plotWidget=None, as_function_of_time=None):
        return []


class RefusingAccess(StubAccess):
    """A read the panel's plot raises on: the quantity that drew nothing."""

    def plan(self, treeNode, plotWidget, as_function_of_time=None):
        raise ValueError('the read refused this quantity')


class StubDataSource:
    def __init__(self, uri):
        self.uri = uri

    def dataKey(self, treeNode):
        return 'key/%s' % treeNode.getName()


class StubView:
    """One shot view as the command reads it: its api, its selection."""

    def __init__(self, api, uri, nodes):
        self.imas_viz_api = api
        self.uri = uri
        self.selectedItem = None
        self.dataSource = StubDataSource(uri)
        self.selectedSignalsDict = {
            self.dataSource.dataKey(node): {'QTreeWidgetItem': node}
            for node in nodes}


class StubApi:
    """The api as the command and the window read it."""

    def __init__(self):
        self.figureframes = {}
        self.added = []
        self.deleted = []
        self._next = 1

    def FigureKeyFor(self, figureType, key=None):
        if key is not None:
            return key
        figureKey = '%s%d' % (figureType, self._next)
        self._next += 1
        return figureKey

    def AddNodeToFigure(self, figureKey, dataKey, value):
        self.added.append((figureKey, dataKey, value))

    def DeleteFigure(self, figureKey):
        self.deleted.append(figureKey)
        self.figureframes.pop(figureKey, None)


def table_command(api, view, into_figure_key=None, rows=None):
    """A `QVizPlotAsTable` over one stub view, as the gesture builds it."""
    return QVizPlotAsTable(view, all_DTV=False, plotAxis=None,
                           rows=rows, intoFigureKey=into_figure_key)


@pytest.fixture
def window(qapp, monkeypatch):
    """One open Table Plot View holding one panel, and the api of the stubs.

    The frame is real -- the merge lays its panels out, takes them back out
    and shows the window -- and the read under it is the stub, patched at the
    class so the panels the frame builds ask it too. The frame is kept for
    the whole session: `execute` shows it, and a shown frame that dies while
    on screen is the paint-queue hazard `support/ownership.py` exists for.
    """
    monkeypatch.setattr(QVizPanel, 'accessFor',
                        lambda self, treeNode: StubAccess())
    api = StubApi()
    view = StubView(api, 'imas:hdf5?path=case-a', [StubNode()])
    frame = table_command(api, view).execute()
    ownership.keep(frame)
    assert frame.panelCount() == 1
    return api, view, frame


# ------------------------------------------- the merge, on stubs of cases

@pytest.mark.ui
def test_a_merge_adds_its_panel_to_the_open_window(qapp, window):
    """The field's ask, on stubs: a second call over a second view adds its
    panel to the window the first call drew -- one window, two panels, no
    key handed out, the merged window the same object it was."""
    api, viewA, frame = window
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    merged = table_command(api, viewB,
                           into_figure_key=frame.figureKey).execute()
    assert merged is frame
    assert frame.panelCount() == 2
    assert all(panel.curveCount() == 8 for panel in frame.panels())
    assert list(api.figureframes) == [frame.figureKey], \
        'the merge added no window of its own'


@pytest.mark.ui
def test_a_merge_honours_rows_on_its_own_panels(qapp, window):
    """`rows` on a merge judges the panels this call drew: the added panel
    walks `energy_band`, keeps the two named bands, and the merge stands."""
    api, viewA, frame = window
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    merged = table_command(api, viewB, into_figure_key=frame.figureKey,
                           rows={'energy_band': [0, 1]}).execute()
    assert merged is frame
    assert frame.panelCount() == 2
    assert frame.panels()[1].rowsApplied == [0, 1]
    assert api.deleted == []


@pytest.mark.ui
def test_a_merge_refuses_an_unknown_key_by_name(qapp, window):
    """A key no window answers names the key and points at the menu that
    lists the ones that do."""
    api, view, frame = window
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    with pytest.raises(ValueError, match='No open figure "Ghost9"'):
        table_command(api, viewB, into_figure_key='Ghost9').execute()
    assert frame.panelCount() == 1, 'the refusal costs the window nothing'


@pytest.mark.ui
def test_a_merge_refuses_a_window_of_another_kind(qapp, window, monkeypatch):
    """A key that answers a curve window says what the window is and which
    gesture fills it -- the mirror of the curve gesture's refusal of a
    table (`QVizPlotOneNode.frameFor`)."""
    api, view, frame = window
    curve = ownership.keep(QVizCurvePlot(title='Plot1'))
    api.figureframes['Plot1'] = curve
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    with pytest.raises(ValueError, match='is not a table window'):
        table_command(api, viewB, into_figure_key='Plot1').execute()
    assert frame.panelCount() == 1, 'the refusal costs both windows nothing'


@pytest.mark.ui
def test_a_refused_rows_leaves_the_merged_window_as_it_was(qapp, window):
    """A `rows` no added panel walked: the call is refused by name, the
    panels it added leave the window, and the window -- which is the user's
    -- keeps the panel it already held. It is not deleted: a window this
    command did not draw is never deleted."""
    api, view, frame = window
    key = frame.figureKey
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    with pytest.raises(ValueError, match='no panel drawn walks it'):
        table_command(api, viewB, into_figure_key=key,
                      rows={'channel': [0]}).execute()
    assert frame.panelCount() == 1, 'the added panel was taken back out'
    assert key in api.figureframes, 'the window was not deleted'
    assert api.deleted == []


@pytest.mark.ui
def test_a_merge_that_drew_nothing_leaves_the_window_as_it_was(
        qapp, window, monkeypatch):
    """A quantity the read refuses adds no curve: the call is refused
    ("Nothing to add"), the refusal panel leaves with it, and the window
    keeps the state it had -- not a hole where the ask would have been."""
    api, view, frame = window
    key = frame.figureKey
    monkeypatch.setattr(QVizPanel, 'accessFor',
                        lambda self, treeNode: RefusingAccess())
    viewB = StubView(api, 'imas:hdf5?path=case-b', [StubNode()])
    with pytest.raises(ValueError, match='Nothing to add'):
        table_command(api, viewB, into_figure_key=key).execute()
    assert frame.panelCount() == 1
    assert key in api.figureframes
    assert api.deleted == []


def test_both_gestures_accept_and_declare_into_figure_key():
    """The schema declares `into_figure_key` for both members of the plot
    group and both gestures take it -- a member that does not would answer a
    TypeError at dispatch, which is the defect this file fixes."""
    for name in ('plot_table', 'plot_stacked'):
        parameters = inspect.signature(getattr(McpGuiCore, name)).parameters
        assert 'into_figure_key' in parameters, \
            '%s does not take into_figure_key, but the schema declares it' \
            % name
        assert 'into_figure_key' in ACTION_PARAMETERS[name][0], \
            '%s declares no into_figure_key parameter row' % name


# --------------------------------------------- the field's shape, on cases

@pytest.fixture(scope='module')
def session(qapp, tmp_path_factory):
    """One session with both shots open and `equilibrium` loaded in each --
    the field's own shape, on the two shots this node holds. Measured filled
    in both (probe 2026-12-07): `equilibrium.time_slice[0].profiles_1d.j_tor`.
    Each case keeps its own IDS cache, so the two opens do not interfere."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    import os
    if not os.path.exists(SECOND_URI.split('path=', 1)[-1] + '/master.h5'):
        pytest.skip('second case not reachable: %s' % SECOND_URI)
    home = tmp_path_factory.mktemp('oneTableTwoShotsHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    core = McpGuiCore()
    core.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    core.load_ids(CASE_URI, 'equilibrium', 0)
    core.open_case(SECOND_URI, CASE_DATA_DICTIONARY_VERSION)
    core.load_ids(SECOND_URI, 'equilibrium', 0)
    try:
        yield core
    finally:
        for key in list(getattr(core.api, 'figureframes', []) or {}):
            try:
                core.close_window(key)
            except Exception:
                pass
        patch.undo()


@pytest.mark.case
@pytest.mark.ui
def test_one_table_of_two_shots_is_one_table(session):
    """The field's ask: the table of `j_tor` of the first shot, then the
    second shot's `j_tor` added to **that** window. One window, two panels,
    no key handed out -- and before the merge the model had no call to make
    that could say any of this."""
    first = session.plot_table(CASE_URI, [JTOR])
    key = first['figure']
    assert key in session.api.figureframes
    assert first['panels'] == 1

    second = session.plot_table(SECOND_URI, [JTOR], into_figure_key=key)
    assert second['figure'] == key, 'the merge added no window of its own'
    assert second['panels'] == 2
    assert len(second['drawn']) == 2
    assert all(entry['curves'] >= 1 for entry in second['drawn'])
    assert sum(1 for k in session.api.figureframes
               if k.startswith('TablePlotView')) == 1


@pytest.mark.case
@pytest.mark.ui
def test_a_table_gesture_refuses_a_curve_window_by_name(session):
    """The mirror refusal on the case: a curve window named by a table call
    says what it is and which gesture fills it."""
    drawn = session.plot_one(CASE_URI, JTOR)
    curveKey = drawn['figure']
    with pytest.raises(ValueError, match='is not a table window'):
        session.plot_table(CASE_URI, [JTOR], into_figure_key=curveKey)


@pytest.mark.case
@pytest.mark.ui
def test_a_merge_refuses_a_path_the_second_case_does_not_hold(session):
    """The quantities are read from the case the call names: a path that
    case's tree does not hold is refused by the selection, before the window
    is touched -- the merge does not widen what a case can answer."""
    first = session.plot_table(CASE_URI, [JTOR])
    key = first['figure']
    panels_before = session.api.figureframes[key].panelCount()
    with pytest.raises(ValueError):
        session.plot_table(SECOND_URI, ['magnetics.flux_loop[3].flux.data'],
                           into_figure_key=key)
    assert session.api.figureframes[key].panelCount() == panels_before