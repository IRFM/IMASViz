# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The table and stacked answers say what they drew.

The field shape (west 54924, `hard_x_rays`, "Fais une table pour comparer la
radiance du canal 0 et du canal 1 pour energy_band=0 à energy_band=4"): the
model asked for one band in a table, the window drew every band -- a two-axis
leaf draws one curve per element of its non-time coordinate -- and the answer
named the figure and the panel count and said nothing about what the panels
held. The model could not tell whether its band ask had been honoured, and
retried the identical call into further identical windows (three Table Plot
Views, each answer saying `panels: 2` and nothing else).

The answer carries the panels' own words now, read through the same surface
the window's title is spelled from: one entry per panel -- the path with the
indices it pins (`displayedPath`), how many curves it holds, the axis its
curves run along, and, when it holds several, the axis those curves walk one
per element of it (`rowAxis`, the name the legend suffixes carry). "curves:
8, rows: energy_band" is the sentence that says a band cannot be pinned in a
table and every band is drawn instead -- a model reading it answers the ask
from the answer instead of opening a second window for it.

Three readings, pinned here. The report itself, on stub panels -- hermetic.
The storage of the row axis a panel names: `QVizPanel.plot` fills `rowAxis`
beside the legend suffixes it is the same reading of, on a stub of the field's
shape -- the reference case holds no two-axis leaf the suite may load,
`hard_x_rays` being the IDS whose whole re-read the backend refuses. And the
wiring of the two gestures on the reference case, through the real commands,
pinning what the probe measured: one curve along `time`, `axis` named, no
`rows` on a single-curve panel.
"""

import numpy as np
import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis, QVizAxesSpec
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel

from conftest import CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip

FLUX_3 = 'magnetics.flux_loop[3].flux.data'


# ---------------------------------------------- the report, on stub panels

class StubPanel:
    """A panel as the report reads it: its words, its curve count, the axes
    it names, and the refusal a read left in its place."""

    def __init__(self, path, curves, along=None, rows=None, refused=None):
        self._path = path
        self._curves = curves
        self.abscissa = (('time',), along) if along else (None, None)
        self.rowAxis = rows
        self.refusalText = refused

    def displayedPath(self):
        return self._path

    def curveCount(self):
        return self._curves


class StubFrame:
    """A window as the report reads it: its panels, its figure key, its axis."""

    def __init__(self, panels, axis='DEFAULT', key='TablePlotView:1'):
        self._panels = list(panels)
        self.figureKey = key
        self.plotAxis = axis

    def panels(self):
        return list(self._panels)

    def panelCount(self):
        return len(self._panels)

    def getPlotAxis(self):
        return self.plotAxis


@pytest.mark.ui
def test_a_single_curve_panel_names_what_it_holds(qapp):
    """One curve along its abscissa: the entry says the path, the count and
    the axis, and names no row axis -- a single curve walks no rows."""
    core = McpGuiCore()
    panel = StubPanel(FLUX_3, 1, along='time')
    drawn = core._drawnReport(StubFrame([panel]))
    assert drawn == [{'path': FLUX_3, 'curves': 1, 'along': 'time'}]


@pytest.mark.ui
def test_a_multi_curve_panel_names_the_axis_its_curves_walk(qapp):
    """The field sentence: eight curves, one per band. The entry says the
    count and the axis the curves walk -- "curves: 8, rows: energy_band" --
    which is what tells a model that asked for one band that the window drew
    every band and a band cannot be pinned in a table."""
    core = McpGuiCore()
    panel = StubPanel('hard_x_rays.channel[0].radiance.data', 8,
                      along='time', rows='energy_band')
    drawn = core._drawnReport(StubFrame([panel]))
    assert drawn == [{'path': 'hard_x_rays.channel[0].radiance.data',
                      'curves': 8, 'along': 'time', 'rows': 'energy_band'}]


@pytest.mark.ui
def test_a_refused_panel_says_why_in_place_of_a_curve(qapp):
    """A read the window refused keeps its panel and says why: the entry
    carries the words the panel holds in its place, and no axis it never
    drew."""
    core = McpGuiCore()
    path = 'core_profiles.profiles_1d[0].electrons.temperature'
    panel = StubPanel(path, 0,
                      refused='no values along the plotted axis')
    drawn = core._drawnReport(StubFrame([panel]))
    assert drawn == [{'path': path, 'curves': 0,
                      'refused': 'no values along the plotted axis'}]


@pytest.mark.ui
def test_the_window_report_carries_the_figure_count_axis_and_panels(qapp):
    """The whole answer: the figure key, the panel count, the abscissa
    strategy the window was asked for, and the panel report, entry by
    entry."""
    core = McpGuiCore()
    panels = [StubPanel('a.data', 1, along='time'),
              StubPanel('b.data', 3, along='psi', rows='channel')]
    answer = core._windowReport(StubFrame(panels, axis='TIME',
                                          key='StackedPlotView:2'))
    assert answer['figure'] == 'StackedPlotView:2'
    assert answer['panels'] == 2
    assert answer['axis'] == 'TIME'
    assert answer['drawn'][0] == {'path': 'a.data', 'curves': 1,
                                  'along': 'time'}
    assert answer['drawn'][1] == {'path': 'b.data', 'curves': 3,
                                  'along': 'psi', 'rows': 'channel'}


# ------------------------------ the row axis a panel stores, on a stub read

class StubNode:
    """The tree node the panel is drawn from: the spellings the label reads."""

    def getName(self):
        return 'hard_x_rays.channel[3].radiance.data'

    def getParametrizedDataPath(self):
        return 'hard_x_rays.channel[i].radiance.data'

    def getUnits(self):
        return 'W'

    def getDataSource(self):
        # The case prefix reads a source's uri through the node; no case
        # stands behind a stub, so there is none to spell.
        return None


class StubPanelFrame:
    """The frame a panel is drawn into: the panel itself, nothing else.

    `QVizPanel._casePrefix` asks `self._frame.panels()` for the window's
    cases; a panel drawn on its own is a window of one, whose prefix is
    empty whatever the node answers.
    """

    def __init__(self, panel):
        self._panel = panel

    def panels(self):
        return [self._panel]


class StubAccess:
    """The read the panel asks: a leaf whose rows walk one band coordinate,
    drawn along the clock -- the `hard_x_rays` field shape, eight bands."""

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


@pytest.mark.ui
def test_a_panel_of_a_two_axis_leaf_stores_the_row_axis(qapp):
    """The storage the report reads, pinned where it is written: `plot()`
    names the axis its legend suffixes carry -- `(energy_band=3)` on every
    curve -- and keeps that name on the panel (`rowAxis`), the one the table
    and stacked answers report as `rows`. The reference case holds no
    two-axis leaf the suite may load -- `hard_x_rays` is the IDS whose whole
    re-read the backend refuses -- so the shape is a stub of the field's,
    not a walk of the case."""
    panel = QVizPanel(None)
    panel.accessFor = lambda node: StubAccess()
    panel._frame = StubPanelFrame(panel)
    drawn = panel.plot(StubNode(), 0)
    assert drawn == 8
    assert panel.curveCount() == 8
    assert panel.rowAxis == 'energy_band', \
        'the panel keeps the axis its legend suffixes name'
    legend = panel.plotItem().legend
    texts = [item.text for _sample, item in legend.items]
    assert texts == ['hard_x_rays.channel[i].radiance.data (energy_band=%d)'
                     % index for index in range(8)]


# ---------------------------------------- the wiring, on the reference case

@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open, magnetics loaded -- the
    IDS of the leaf the answer is read off, the way test_208's is."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('windowReportHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, 'magnetics', 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


@pytest.mark.case
@pytest.mark.ui
def test_the_table_answer_says_what_its_panel_drew(core):
    """The wiring, on the case: the table's answer carries the panel's own
    words. Measured: the panel of `magnetics.flux_loop[3].flux.data` draws
    one curve along `time` under the title the answer spells, and the answer
    said `panels: 1` and nothing else before this."""
    answer = core.plot_table(CASE_URI, [FLUX_3])
    assert answer['figure'] in core.api.figureframes
    assert answer['panels'] == 1
    assert answer['axis'] == 'DEFAULT'
    assert answer['drawn'] == [{'path': FLUX_3, 'curves': 1, 'along': 'time'}]


@pytest.mark.case
@pytest.mark.ui
def test_the_stacked_answer_says_what_its_panel_drew(core):
    """The same wiring through the stacked window: the axis the window was
    asked for is named back, and the panel report is the same reading."""
    answer = core.plot_stacked(CASE_URI, [FLUX_3], plot_axis='TIME')
    assert answer['figure'] in core.api.figureframes
    assert answer['panels'] == 1
    assert answer['axis'] == 'TIME'
    assert answer['drawn'] == [{'path': FLUX_3, 'curves': 1, 'along': 'time'}]


@pytest.mark.case
@pytest.mark.ui
def test_a_single_curve_panel_names_no_row_axis_on_the_case(core):
    """The storage on a real panel: a single curve walks no rows, so the
    panel names no row axis and the report says no `rows` -- the key is
    there for the field's eight-band shape, not for every panel."""
    answer = core.plot_table(CASE_URI, [FLUX_3])
    panel = core.api.figureframes[answer['figure']].panels()[0]
    assert panel.rowAxis is None
    assert 'rows' not in answer['drawn'][0]