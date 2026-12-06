# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A mark of the tool surface lies on every panel drawn along a clock.

« je ne peux pas tracer de marqueurs de phases sur les figures d'un table plot,
ils n'apparaissent pas ». Measured on the reference case, asking the cut for the
page the Profiles plugin opens -- two quantities of one array in one window:

    plot_table(...)                 -> TablePlotView:1, 2 panels
    find_plasma_phases(..., figure_key='TablePlotView:1')
      ValueError: The window "TablePlotView:1" is not a curve figure: a
      boundary sits on the axis a curve was drawn along, so name the figure
      a curve was drawn in.

Both mark families asked the frame for one `pgPlotWidget`. A window of curves
has one; a Table Plot View and a Stacked Plot View have **none** -- each of
their `QVizPanel`s owns a `pg.PlotWidget` of its own, and `QVizTablePlot` has no
such attribute at all. So the cut answered the page it was asked for, refused to
mark it, and pointed at a window the user had not named.

A mark is an instant, so it sits on the axis a curve runs along time. That is
the rule, and it is what the panel already knows: each panel settled its
`abscissa` when it drew, and `QVizCurveAbscissa.TIME` is answered for all three
ways IMAS writes a clock. So a boundary goes on **every panel whose abscissa is
a clock**, in the colour of the signal it came from -- the point of a page of
quantities is reading them against one another, and one of them marked while the
others are not says nothing -- and a panel running along psi gets none. A window
whose panels all run along something else is refused with the abscissae it does
answer, not sent off to "name another window": the user asked about this page,
and what they can act on is which quantity of it is drawn along time. Taking the
marks back off goes through the same rule, and answers zero for a window that
has none, as it always did.

Two facts the clearing depends on, measured on pyqtgraph 0.13.7: `InfiniteLine`
has no `getParentItem`, and its `parentItem()` answers the library's
`ChildGroup`, never the `PlotItem` it was added to -- so the plot a mark went on
is recorded on the frame (`_eventMarkPlots`), because asking the line where it
lies would remove nothing and answer that it did. And a mark laid by the
*Events* entry of a curve figure (`QVizEventMarks`) predates that record, so the
frame's own figure stays the fallback for those.

These run on the stub IDS of `test_65`, not on a pulse: what is pinned here is
which plot a line lands on, and the stub panels carry the same `abscissa` the
case panels do.
"""

import types

import pyqtgraph as pg
import pytest
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QMdiArea

from imasviz.VizAgent.core import EVENT_MARKER_CAP
from imasviz.VizAgent.core_analysis import AnalysisOps
from imasviz.VizDataAccess.QVizCurveAbscissa import TIME
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsStacked import \
    QVizPlotAsStacked
from imasviz.VizGUI.VizPlot.QVizEventMarks import QVizEventMarks
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizStackedPlot import QVizStackedPlot
from imasviz.Viz_API import Viz_API

from test_65_the_table_lays_one_panel_per_cell import (Node, RHO, TIMES, URI,
                                                       _ids, _quantities, fill)
from support.ownership import keep

IP = 'foo/time_slice(i)/ip'
LH = 'foo/time_slice(i)/lh_power'

pytestmark = pytest.mark.ui


@pytest.fixture(autouse=True)
def configurationFolder(tmp_path, monkeypatch):
    """Keep every configuration inside the test, and out of the real ~/.imasviz."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


# ---------------------------------------------------------------------------
# The window: a page of the stub IDS, two panels along the clock and one along
# a coordinate of its own.

def _profile(name):
    """One profile of the stub IDS: a FLT_1D held by `time_slice`, with a
    coordinate of its own, so its panel runs along that coordinate and not
    along the clock -- which is the panel that must not be marked."""
    return Node(_ids(name, lambda timeIndex:
                     [3. * row + timeIndex for row in range(len(RHO))]),
                'foo', 'foo.time_slice[itime]', 'FLT_1D', name=name,
                itimeIndex=0, coordinates=('rho_tor',),
                coordinateUnits={1: 'm'}, indices={'i': '0'},
                lengths={'i': str(len(TIMES))},
                infoDict={'Path': 'foo/time_slice(i)/' + name,
                          'occurrence': 0, 'name': name})


@pytest.fixture
def view(qapp):
    """One shot view, and the api its figures are registered to.

    The same stand-in as `test_65` builds: the entry shows what it fills, so the
    shot, its mdi and the frames registered in its api have to outlive the test
    -- see support/ownership.py.
    """

    class FakeSource(QObject):
        def __init__(self, uri):
            super().__init__()
            self.uri = uri
            self.name = 'NATIVE'

        def dataKey(self, treeNode):
            return treeNode.getParametrizedDataPath()

    class FakeView(QObject):
        def __init__(self):
            super().__init__()
            self.uri = URI
            self.dataSource = FakeSource(self.uri)
            self.selectedItem = None
            self.selectedSignalsDict = {}
            self.signalsList = []

    shot = FakeView()
    shot.mdi = QMdiArea()
    shot.imas_viz_api = Viz_API(parent=shot.mdi)
    shot.imas_viz_api.DTVlist = [shot]
    return keep(shot)


def select(view, nodes):
    """The selection a stacked window fills itself from."""
    view.signalsList = list(nodes)
    view.selectedSignalsDict = {n.getParametrizedDataPath():
                                {'index': index,
                                 'QTreeWidgetItem': n,
                                 'uri': URI}
                                for index, n in enumerate(nodes)}
    view.selectedItem = nodes[0]


@pytest.fixture
def page(view):
    """A table of three quantities: two along the clock, one along `rho_tor`."""
    return fill(view, _quantities(2) + [_profile('rho_profile')],
                plotAxis='DEFAULT')


@pytest.fixture
def stack(view):
    """The same page as a Stacked Plot View, which owns no figure either.

    All along the clock: a stacked window reads every display against the
    abscissa of the first quantity, so it refuses a coordinate panel out of hand
    (`QVizPlotAsStacked`) and the mixed page is a Table Plot View's -- which is
    where the coordinate half is pinned.
    """
    select(view, _quantities(3))
    frame = QVizPlotAsStacked(view, all_DTV=False, plotAxis='TIME').execute()
    assert isinstance(frame, QVizStackedPlot)
    return keep(frame)


# ---------------------------------------------------------------------------
# The marks, asked the way the cut asks them.

class MarkOps(AnalysisOps):
    """The marks need no session: only the window a key names, and a log.

    `_addPhaseMarkers` and `_addEventMarkers` are asked directly, the way
    `test_200` asks them -- the cut itself is pinned there, on the case.
    `clear_event_marks` goes through `_windowForKey`, stood in for the frame
    this file built.
    """

    def __init__(self, frame, key):
        self.frame = frame
        self.key = key
        self.logs = []

    def _windowForKey(self, key):
        if key != self.key or self.frame is None:
            raise ValueError('The session has no window "%s".' % key)
        return type(str('Record'), (), {'cases': [URI]})(), self.frame

    def _logFor(self, cases, line):
        self.logs.append(line)


def _plateaus(count):
    """`count` non-overlapping plateaus, 1 s wide and 1 s apart: `2 * count`
    boundaries, the shape the cut answers per signal."""
    return [{'t0': float(2 * i), 't1': float(2 * i + 1)}
            for i in range(count)]


def _signal(name, role, count):
    return {'name': name, 'role': role, 'plateaus': _plateaus(count)}


def _events(count):
    return {'kind': 'elm',
            'events': [{'t': float(i), 'amplitude': 1.0} for i in range(count)]}


def marksIn(plot):
    """The verticals a plot holds, whoever laid them.

    `PlotItem.items` -- measured on pyqtgraph 0.13.7, there is no `addedItems`
    to ask, and `childItems()` answers the frame's own parts (view box, axes,
    labels) rather than what was added to it.
    """
    return [item for item in plot.getPlotItem().items
            if isinstance(item, pg.InfiniteLine)]


def clockPanels(frame):
    """The panels a mark can lie on, by the abscissa each panel settled on."""
    return [panel for panel in frame.panels() if panel.abscissa[0] == TIME]


def marksByPanel(frame):
    return [len(marksIn(panel.pgPlotWidget)) for panel in frame.panels()]


def _penRGB(line):
    """The colour a mark wears. `InfiniteLine` has no `getPen` on pyqtgraph
    0.13.7; the pen it was given is its `pen` attribute."""
    colour = line.pen.color()
    return (colour.red(), colour.green(), colour.blue())


# ---------------------------------------------------------------------------
# One boundary, every clock panel.

def test_a_boundary_lies_on_every_panel_drawn_along_a_clock(page):
    """Two plateaus of one signal: 4 boundaries on each of the two clock panels.

    Measured before: the ask raised, and the window kept none of them.
    """
    count = MarkOps(page, 'TablePlotView:1')._addPhaseMarkers(
        page, 'TablePlotView:1', [_signal(IP, 'current', 2)])

    assert len(page.panels()) == 3
    assert len(clockPanels(page)) == 2
    assert count == 4 * 2
    assert marksByPanel(page) == [4, 4, 0]
    assert len(page._eventMarkers) == 8


def test_the_marked_panels_say_the_same_instants(page):
    """The page is read against one cut: each clock panel carries every boundary.

    Half of the page marked is worse than none -- the point of the window is
    comparing its quantities, and a boundary missing from one panel is a
    boundary that page does not have.
    """
    MarkOps(page, 'TablePlotView:1')._addPhaseMarkers(
        page, 'TablePlotView:1', [_signal(IP, 'current', 2)])

    instants = [sorted(round(line.pos().x(), 6) for line in marksIn(p.pgPlotWidget))
                for p in clockPanels(page)]
    assert instants[0] == instants[1] == [0., 1., 2., 3.]


def test_a_panel_running_along_a_coordinate_gets_no_boundary(page):
    """A line at 32 s under an axis of `rho_tor` is a number on the wrong axis.

    The panel says what it runs along (`abscissa`), so this is not a guess about
    the quantity: the third panel of this page answers `rho_tor`.
    """
    MarkOps(page, 'TablePlotView:1')._addPhaseMarkers(
        page, 'TablePlotView:1', [_signal(IP, 'current', 2)])

    coordinate = [panel for panel in page.panels()
                  if panel.abscissa[0] != TIME]
    assert len(coordinate) == 1
    assert coordinate[0].abscissa[1] == 'rho_tor'
    assert marksIn(coordinate[0].pgPlotWidget) == []
    assert coordinate[0].curveCount() == 1, 'drawn, just not marked'


def test_two_signals_keep_their_colour_on_every_panel(page):
    """The current's plateaus and the auxiliary's, on each panel, in two pens.

    A mark only says which signal made it if it wears its colour; on a page that
    colour has to be readable on every panel, not only on the first.
    """
    ops = MarkOps(page, 'TablePlotView:1')
    count = ops._addPhaseMarkers(
        page, 'TablePlotView:1',
        [_signal(IP, 'current', 2), _signal(LH, 'aux_lh', 3)])

    assert count == (4 + 6) * 2
    assert marksByPanel(page) == [10, 10, 0]
    bySignal = page._phaseMarkersBySignal
    assert set(bySignal) == {IP, LH}
    assert bySignal[IP]['pen'] != bySignal[LH]['pen']
    for panel in clockPanels(page):
        colours = {_penRGB(line) for line in marksIn(panel.pgPlotWidget)}
        assert colours == {bySignal[IP]['pen'], bySignal[LH]['pen']}


# ---------------------------------------------------------------------------
# Taking them back off: every panel they went on.

def test_clearing_takes_the_marks_off_every_panel(page):
    """The count is the marks across the window, not the instants behind them."""
    ops = MarkOps(page, 'TablePlotView:1')
    ops._addPhaseMarkers(page, 'TablePlotView:1',
                         [_signal(IP, 'current', 2), _signal(LH, 'aux_lh', 3)])
    before = marksByPanel(page)

    out = ops.clear_event_marks('TablePlotView:1')

    assert out == {'figure': 'TablePlotView:1',
                   'cleared': before[0] + before[1]}
    assert marksByPanel(page) == [0, 0, 0]
    assert page._eventMarkers == []
    assert page._phaseMarkersBySignal == {}
    assert '20 mark(s) off' in ops.logs[-1]


def test_clearing_one_signal_leaves_the_other_on_every_panel(page):
    """The current's marks off, the auxiliary's still lying on both panels."""
    ops = MarkOps(page, 'TablePlotView:1')
    ops._addPhaseMarkers(page, 'TablePlotView:1',
                         [_signal(IP, 'current', 2), _signal(LH, 'aux_lh', 3)])

    out = ops.clear_event_marks('TablePlotView:1', signal=IP)

    assert out['cleared'] == 4 * 2
    assert marksByPanel(page) == [6, 6, 0]
    assert set(page._phaseMarkersBySignal) == {LH}
    assert len(page._eventMarkers) == 12


# ---------------------------------------------------------------------------
# The refusal, when the page has no clock panel.

def test_a_page_with_no_clock_panel_is_refused_naming_its_abscissae(view):
    """Not "name another window": this is the window, and these are its axes.

    Before, the same ask raised "not a curve figure", which told the user their
    window was the wrong kind when what is wrong is the abscissa the page was
    drawn on.
    """
    frame = fill(view, [_profile('first'), _profile('second')],
                 plotAxis='DEFAULT')
    ops = MarkOps(frame, 'TablePlotView:1')

    with pytest.raises(ValueError) as refusal:
        ops._addPhaseMarkers(frame, 'TablePlotView:1',
                             [_signal(IP, 'current', 2)])

    assert 'none of them drawn along a clock' in str(refusal.value)
    assert 'rho_tor, rho_tor' in str(refusal.value)
    assert marksByPanel(frame) == [0, 0]
    # Taking the marks off stays safe, as it has always been: a window nobody
    # marked answers zero, it does not raise a second time.
    assert ops.clear_event_marks('TablePlotView:1')['cleared'] == 0


def test_a_window_that_holds_no_plot_at_all_is_still_refused_by_name():
    """A window of neither kind keeps the refusal it had (`test_200`)."""
    with pytest.raises(ValueError, match='not a curve figure'):
        MarkOps(None, 'EquiSurfaces:1')._addPhaseMarkers(
            types.SimpleNamespace(_eventMarkers=[]), 'EquiSurfaces:1',
            [_signal(IP, 'current', 2)])


# ---------------------------------------------------------------------------
# The other family: the events of a curve, on the same page.

def test_an_event_mark_lies_on_every_clock_panel_too(page):
    """Same host rule, same clearing -- the two families are one gesture."""
    ops = MarkOps(page, 'TablePlotView:1')
    count = ops._addEventMarkers(page, 'TablePlotView:1', _events(3))

    assert count == 3 * 2
    assert marksByPanel(page) == [3, 3, 0]
    assert ops.clear_event_marks('TablePlotView:1')['cleared'] == 6
    assert marksByPanel(page) == [0, 0, 0]


def test_the_cap_counts_the_events_and_not_the_lines(page):
    """Forty events on a page of two clock panels is eighty lines, and allowed.

    The cap is there so one figure does not become a wall; a page answers the
    same forty instants once per panel, which is not forty more events.
    """
    ops = MarkOps(page, 'TablePlotView:1')
    assert ops._addEventMarkers(page, 'TablePlotView:1',
                                _events(EVENT_MARKER_CAP)) == \
        EVENT_MARKER_CAP * 2
    assert marksByPanel(page) == [EVENT_MARKER_CAP, EVENT_MARKER_CAP, 0]

    with pytest.raises(ValueError, match='the report'):
        ops._addEventMarkers(page, 'TablePlotView:1',
                             _events(EVENT_MARKER_CAP + 1))


# ---------------------------------------------------------------------------
# The other window of panels, and the window that kept its one figure.

def test_a_stacked_window_answers_its_panels_like_a_table(stack):
    """A Stacked Plot View owns no figure either -- each display owns one."""
    ops = MarkOps(stack, 'StackedPlotView:1')
    count = ops._addPhaseMarkers(stack, 'StackedPlotView:1',
                                 [_signal(IP, 'current', 2)])

    assert len(stack.panels()) == len(clockPanels(stack)) == 3
    assert count == 4 * 3
    assert marksByPanel(stack) == [4, 4, 4]
    assert ops.clear_event_marks('StackedPlotView:1')['cleared'] == 12
    assert marksByPanel(stack) == [0, 0, 0]


def test_a_window_of_curves_still_answers_its_one_figure(qapp):
    """Nothing moved for the window that does own a plot."""
    frame = keep(QVizCurvePlot(title='Plot1'))
    ops = MarkOps(frame, 'Plot1')

    count = ops._addPhaseMarkers(frame, 'Plot1', [_signal(IP, 'current', 2)])

    assert count == 4
    assert len(marksIn(frame.pgPlotWidget)) == 4
    assert ops.clear_event_marks('Plot1')['cleared'] == 4
    assert marksIn(frame.pgPlotWidget) == []


def test_the_marks_a_hand_laid_through_the_menu_still_come_off(qapp):
    """The *Events* entry lays its own set, on the frame's own plot.

    Those marks predate the per-plot record, so the frame's figure is their
    fallback -- otherwise the tool would answer `cleared: 3` and leave three
    verticals on the screen the user then cannot remove.
    """
    frame = keep(QVizCurvePlot(title='Plot2'))
    frame._eventMarkers = []
    QVizEventMarks(frame)._addMarkers(frame, _events(3)['events'])
    ops = MarkOps(frame, 'Plot2')

    assert len(marksIn(frame.pgPlotWidget)) == 3
    assert not getattr(frame, '_eventMarkPlots', None)

    assert ops.clear_event_marks('Plot2')['cleared'] == 3
    assert marksIn(frame.pgPlotWidget) == []
