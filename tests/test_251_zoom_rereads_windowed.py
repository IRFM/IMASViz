# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Zooming re-reads a dynamic curve on the window the view is showing.

A curve drawn through `QVizTensorDataAccess.GetSignal` holds at most
one sample per pixel over the whole history (the LTTB cap of
`test_250`): zooming in spreads those samples and thins the curve.
The fix is a second read, on the visible span only, through
`DBEntry.get_sample` asked with the native time base as an explicit
`dtime` -- interpolating at the knots returns the native values, so
the read is windowed, not resampled. Two layers are pinned here,
the way the code is built: the pure decision (`QVizZoomReload.
zoomDecision`, no Qt, no IMAS) and the windowed read on the
reference case, in both time regimes the dictionary knows --
`magnetics` (`homogeneous_time = 1`) and `equilibrium`
(`homogeneous_time = 0`, whose per-element times the sample leaves
at -9e40 and whose clock the read must take from `IDS.time`).
Then the two frames that draw time curves -- the curve figure and
a table/stacked panel -- are zoomed for real and answer denser
samples inside the window, and the whole history again when the
zoom comes back out.
"""

import numpy as np
import pyqtgraph as pg
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from imasviz.VizDataAccess.QVizTensorDataAccess import QVizTensorDataAccess
from imasviz.VizGUI.VizPlot.QVizZoomReload import (
    DEBOUNCE, ZOOM_THRESHOLD, ZoomReload, zoomDecision)
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership
from support.caseTrees import leafByText, loadCaseTrees, nodeAsTheBuilderBuildsIt
from support.fakes import FakeTreeView

MAGNETICS_PATH = 'magnetics.flux_loop[i].flux.data'
EQUILIBRIUM_PATH = 'equilibrium.time_slice[i].global_quantities.ip'


@pytest.fixture(autouse=True)
def downsampling_on(monkeypatch):
    # This file pins the LTTB + zoom machinery, which only runs when
    # the switch is on; off is the default since the preference was
    # flipped, so turn it on for every test here.
    monkeypatch.setattr(QVizPreferences, 'Downsample_curves', 1)


# --------------------------------------------------------- the decision

def test_a_view_showing_most_of_the_drawn_span_is_a_noop():
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (0.0, 10.0), False) == ('noop', None)
    assert zoomDecision(drawn, (0.0, 8.0), False) == ('noop', None)


def test_a_view_below_the_threshold_asks_for_a_window():
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (2.0, 4.0), False) == ('window', (2.0, 4.0))
    assert ZOOM_THRESHOLD == 0.7


def test_a_windowed_read_zoomed_back_out_asks_for_the_whole_history():
    drawn = np.linspace(2.0, 4.0, 21)
    assert zoomDecision(drawn, (0.0, 10.0), True,
                        cover=(2.0, 4.0),
                        historyCover=(0.0, 10.0)) == ('whole', None)
    assert zoomDecision(drawn, (2.5, 3.5), True,
                        cover=(2.0, 4.0),
                        historyCover=(0.0, 10.0)) == ('window', (2.5, 3.5))


def test_a_view_grown_past_the_window_but_inside_the_history_is_a_window():
    # The 'whole' rule judges against the whole history's cover,
    # not against the last window: a view grown past the window
    # but still inside the history is a wider window read, and
    # only past the history is a whole read -- a window read on
    # the full history would return every native sample,
    # uncapped. This is what a zoom back out from (30, 32) to
    # (29, 35) asks for: a pad of 50 % of the drawn span on each
    # side is a zoom back out, not an auto-range fit.
    drawn = np.linspace(30.0, 32.0, 21)
    assert zoomDecision(drawn, (29.0, 35.0), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('window', (29.0, 35.0))
    # A view that fits the drawn samples with only the padding
    # an auto-range adds (measured 2,9 % .. 11,9 % of the drawn
    # span per side, by viewport width) is the auto-range
    # button: the whole history goes back on screen, re-fitted
    # onto the view. A 3 % pad is inside that band, whatever the
    # 5 % pan tolerance would have said.
    assert zoomDecision(drawn, (29.94, 32.06), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('whole_refit', None)
    # Just below the fit band the view has not moved: a pan.
    assert zoomDecision(drawn, (29.99, 32.01), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('noop', None)
    # Just above the fit band it is a zoom back out, a window.
    assert zoomDecision(drawn, (29.6, 32.4), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('window', (29.6, 32.4))
    # A fit needs the view wider than the drawn extent on both
    # sides: exactly the drawn extent is a pan, not a fit.
    assert zoomDecision(drawn, (30.0, 32.0), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('noop', None)
    assert zoomDecision(drawn, (20.0, 55.0), True,
                        cover=(30.0, 32.0),
                        historyCover=(20.0, 55.0)) == ('whole', None)


def test_a_windowed_read_is_judged_against_its_window_not_the_drawn_span():
    # The native samples inside a window stop short of its edges, so
    # the drawn span is narrower than the window: a 0,6 zoom measured
    # 0,709 against the drawn span and stayed on the old window.
    drawn = np.linspace(38.4988, 42.1831, 12)
    assert zoomDecision(drawn, (39.0359, 41.6460), True,
                        cover=(38.1659, 42.5161)) == ('window',
                                                      (39.0359, 41.6460))
    # A view that still shows the drawn samples is a pan, not a zoom.
    assert zoomDecision(drawn, (38.6, 42.0), True,
                        cover=(38.1659, 42.5161)) == ('noop', None)
    # A whole read judged against the padded view it was drawn into:
    # one 0,6 zoom is a zoom, not a noop against the drawn span.
    assert zoomDecision(np.linspace(32.13, 48.55, 49),
                        (35.31, 45.38), False,
                        cover=(30.27, 50.41)) == ('window', (35.31, 45.38))


def test_a_windowed_read_panned_off_the_drawn_samples_is_a_window():
    drawn = np.linspace(10.0, 20.0, 11)
    assert zoomDecision(drawn, (12.0, 22.0), True,
                        cover=(10.0, 20.0)) == ('window', (12.0, 22.0))
    assert zoomDecision(drawn, (10.0, 20.0), True,
                        cover=(10.0, 20.0)) == ('noop', None)


def test_density_asks_for_a_window_when_a_whole_read_has_narrowed():
    # A whole read narrowed past the cover it was drawn for and
    # holding fewer than 0,7 drawn sample per pixel is a zoom
    # the span threshold has not caught yet -- one wheel tick
    # narrows the span by only 3,6 %: a window read on exactly
    # that span. A filled view needs nothing, and a view that
    # still spans the cover is the opening state, not a zoom,
    # however sparse the pixels hold.
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (0.0, 9.6), False,
                        cover=(0.0, 10.0), viewport_width=800) == (
                            'window', (0.0, 9.6))
    assert zoomDecision(drawn, (0.0, 10.0), False,
                        cover=(0.0, 10.0), viewport_width=800) == ('noop', None)
    assert zoomDecision(drawn, (0.0, 9.6), False,
                        cover=(0.0, 10.0), viewport_width=10) == ('noop', None)
    # The span decides before the density: a view narrowed
    # past the threshold is a window whatever the pixels hold,
    # and a windowed read narrowed the same way re-reads on
    # the narrower window -- the successive zooms pin this.
    assert zoomDecision(np.linspace(2.0, 4.0, 800), (2.5, 3.5), True,
                        cover=(2.0, 4.0), viewport_width=200) == (
                            'window', (2.5, 3.5))
    assert zoomDecision(np.linspace(2.0, 4.0, 800), (2.2, 3.8), True,
                        cover=(2.0, 4.0), viewport_width=200) == ('noop', None)


def test_a_refit_is_a_noop_however_sparse_or_narrow_the_view_is():
    # Opening a figure and resizing it re-fits the view onto
    # the same history, but the curve was capped at the
    # geometry it was drawn into: judged by density alone,
    # the first range change after opening would re-read the
    # whole history at full resolution, before any zoom. A
    # refit is a noop whatever the density or the span, and
    # the frame adopts the view as its new cover. The
    # whole-history rule still answers first: a windowed read
    # zoomed back out past its window is a whole read again.
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (0.0, 10.0), False,
                        cover=(0.0, 10.0), viewport_width=800,
                        refit=True) == ('noop', None)
    assert zoomDecision(drawn, (2.0, 4.0), False,
                        cover=(0.0, 10.0), viewport_width=800,
                        refit=True) == ('noop', None)
    assert zoomDecision(np.linspace(2.0, 4.0, 21), (2.5, 3.5), True,
                        cover=(2.0, 4.0), viewport_width=800,
                        refit=True) == ('noop', None)
    assert zoomDecision(np.linspace(2.0, 4.0, 21), (0.0, 10.0), True,
                        cover=(2.0, 4.0), viewport_width=800,
                        refit=True,
                        historyCover=(0.0, 10.0)) == ('whole', None)


def test_without_a_viewport_width_the_decision_falls_back_to_the_span():
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (2.0, 4.0), False,
                        cover=(0.0, 10.0)) == ('window', (2.0, 4.0))
    assert zoomDecision(drawn, (0.0, 10.0), False,
                        cover=(0.0, 10.0)) == ('noop', None)


def test_a_degenerate_drawn_or_view_span_is_a_noop():
    assert zoomDecision(np.array([5.0]), (0.0, 10.0), False) == ('noop', None)
    assert zoomDecision(np.array([5.0, 5.0]), (0.0, 10.0), False) == ('noop', None)
    drawn = np.linspace(0.0, 10.0, 11)
    assert zoomDecision(drawn, (4.0, 2.0), False) == ('noop', None)


# ------------------------------------------------- the windowed read

@pytest.fixture(scope='module')
def case(qapp, request):
    return loadCaseTrees(qapp, ('magnetics', 'equilibrium'), request=request)


@pytest.fixture
def treeView(qapp, case):
    # The source loadCaseTrees holds open: a fresh source would answer
    # db_entry None (its registry key differs), and the windowed read
    # is the one road that asks the entry, not just the runtime handle.
    view = FakeTreeView(uri=case['uri'])
    view.dataSource = case['source']
    return view


def _node(case, treeView, idsName, text):
    element = leafByText(case['trees'][idsName], text)
    return nodeAsTheBuilderBuildsIt(element, idsName, case['runtime'][idsName],
                                    treeView)


def _assertWindowedIsNative(access, node, window):
    """Windowed values are the native values, inside the window only."""
    whole_x, whole_y = access.GetSignal(treeNode=node, plotWidget=None,
                                        as_function_of_time=True, max_points=0)
    x, y = access.GetSignal(treeNode=node, plotWidget=None,
                            as_function_of_time=True, max_points=0,
                            window=window)
    assert x.shape == y.shape == (1, len(x[0]))
    assert 2 <= len(x[0]) < len(whole_x[0])
    assert x[0, 0] >= window[0] and x[0, -1] <= window[1]
    assert np.all(np.diff(x[0]) > 0)
    # Every windowed sample sits on a native knot of the whole read,
    # with the value the whole read holds there: no resampling.
    positions = np.searchsorted(whole_x[0], x[0])
    assert np.all(whole_x[0][positions] == x[0])
    np.testing.assert_allclose(y[0], whole_y[0][positions])


@pytest.mark.case
def test_a_window_on_a_homogeneous_time_quantity_reads_native_samples(
        case, treeView):
    access = QVizTensorDataAccess(treeView.dataSource)
    _assertWindowedIsNative(access, _node(case, treeView, 'magnetics',
                                          MAGNETICS_PATH), (10.0, 20.0))


@pytest.mark.case
def test_a_window_on_a_per_element_time_quantity_reads_native_samples(
        case, treeView):
    access = QVizTensorDataAccess(treeView.dataSource)
    # The equilibrium time base starts near 32 s, not at 0.
    _assertWindowedIsNative(access, _node(case, treeView, 'equilibrium',
                                          EQUILIBRIUM_PATH), (40.0, 50.0))


@pytest.mark.case
def test_a_window_on_a_leaf_time_quantity_of_a_homogeneous_time_zero_ids(
        qapp):
    """The leaf road under `homogeneous_time = 0`, where `get_sample`
    answers values that do not match the history.

    `bolometer/power_radiated_total` is a plain 1D leaf whose
    coordinate is `time`, with no dynamic array to walk: measured
    on WEST 54924, a `get_sample` window on it returned attenuated,
    shifted values (max 19 755 where the whole read holds 472 274
    in the same window), lazy or not -- the zoom then drew a signal
    near zero with noise. The window is taken off the read just
    taken instead, which is exact by construction.
    """
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='bolometer',
                       occurrence=0, asynch=False).execute()
    nodes = {node.getPath(): node for node in view.signalsList}
    node = nodes['bolometer/power_radiated_total']
    access = QVizTensorDataAccess(view.dataSource)
    for window in ((29.0, 35.0), (30.0, 32.0)):
        whole_x, whole_y = access.GetSignal(
            treeNode=node, plotWidget=None, as_function_of_time=True,
            max_points=0)
        x, y = access.GetSignal(treeNode=node, plotWidget=None,
                                as_function_of_time=True, max_points=0,
                                window=window)
        assert 2 <= len(x[0]) < len(whole_x[0])
        assert x[0, 0] >= window[0] and x[0, -1] <= window[1]
        positions = np.searchsorted(whole_x[0], x[0])
        assert np.all(whole_x[0][positions] == x[0])
        np.testing.assert_allclose(y[0], whole_y[0][positions])


@pytest.mark.case
def test_a_windowed_read_is_not_reduced_again(case, treeView):
    """A windowed read asked with no explicit cap returns every native
    sample inside the window -- the window is the budget.

    With `plotWidget=None` the display cap falls back to 1024, so a
    window holding more than that many native samples proves the cap
    is not re-applied after `get_sample`: before this rule, a zoom
    kept the point count of the whole-history draw, whatever the
    zoom.
    """
    access = QVizTensorDataAccess(treeView.dataSource)
    node = _node(case, treeView, 'magnetics', MAGNETICS_PATH)
    whole_x, _ = access.GetSignal(treeNode=node, plotWidget=None,
                                  as_function_of_time=True, max_points=0)
    window = (float(whole_x[0, 0]), float(whole_x[0, 2000]))
    inside = whole_x[0][(whole_x[0] >= window[0]) & (whole_x[0] <= window[1])]
    assert len(inside) > 1024
    x, y = access.GetSignal(treeNode=node, plotWidget=None,
                            as_function_of_time=True, window=window)
    np.testing.assert_allclose(x[0], inside)
    assert y.shape == (1, len(inside))


@pytest.mark.case
def test_a_window_holding_fewer_than_two_native_samples_is_refused_by_name(
        case, treeView):
    access = QVizTensorDataAccess(treeView.dataSource)
    node = _node(case, treeView, 'magnetics', MAGNETICS_PATH)
    with pytest.raises(ValueError, match='holds 0 native'):
        access.GetSignal(treeNode=node, plotWidget=None,
                         as_function_of_time=True,
                         window=(1.000001, 1.000002))


@pytest.mark.case
def test_a_window_on_a_case_nobody_holds_open_is_refused_by_name(case, treeView):
    # Only the dynamic-array road asks the entry: the leaf road
    # windows off the read just taken, so a case nobody holds
    # open still refuses on equilibrium, where `get_sample` is
    # the window.
    node = _node(case, treeView, 'equilibrium', EQUILIBRIUM_PATH)
    with pytest.raises(ValueError, match='not open'):
        QVizTensorDataAccess(None).GetSignal(treeNode=node, plotWidget=None,
                                             as_function_of_time=True,
                                             window=(40.0, 50.0))


# --------------------------------------------------- the frames, zoomed

@pytest.fixture(scope='module')
def session(qapp):
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='magnetics', occurrence=0,
                       asynch=False).execute()
    return {'view': view,
            'nodes': {node.getPath(): node for node in view.signalsList}}


def _waitForZoom():
    QTest.qWait(DEBOUNCE + 200)


def _zoomTo(viewBox, x0, x1):
    viewBox.setXRange(x0, x1, padding=0.0)
    _waitForZoom()


@pytest.mark.case
@pytest.mark.ui
def test_zooming_a_curve_figure_rereads_inside_the_window_and_back_out(
        session):
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    frame = QVizPlotOneNode(
        dataTreeView=session['view'],
        treeNode=session['nodes']['magnetics/flux_loop(0)/flux/data'],
        alongTime=True).execute()
    assert type(frame) is QVizCurvePlot
    ownership.keep(frame)
    viewBox = frame.pgPlotWidget.getViewBox()
    drawn = np.asarray(frame.curves()[0].getData()[0], dtype=float)
    assert len(drawn) >= 2
    # The view range the whole read was drawn into: zooming back
    # out past it is a whole read again, zooming back out to the
    # drawn span alone is only a wider window.
    history = tuple(viewBox.state['viewRange'][0])
    span = drawn[-1] - drawn[0]
    _zoomTo(viewBox, drawn[0], drawn[0] + 0.1 * span)
    zoomed = np.asarray(frame.curves()[0].getData()[0], dtype=float)
    assert frame._curves[0].windowed
    assert zoomed[0] >= drawn[0] and zoomed[-1] <= drawn[0] + 0.1 * span
    assert np.all(np.diff(zoomed) > 0)
    # Denser inside the window than the whole history was: the spacing
    # shrinks by roughly the window's share of the span.
    assert (zoomed[-1] - zoomed[0]) / (len(zoomed) - 1) \
        < 0.3 * (drawn[-1] - drawn[0]) / (len(drawn) - 1)
    _zoomTo(viewBox, history[0], history[1])
    restored = np.asarray(frame.curves()[0].getData()[0], dtype=float)
    assert not frame._curves[0].windowed
    np.testing.assert_allclose(restored, drawn)


@pytest.mark.case
@pytest.mark.ui
@pytest.mark.case
@pytest.mark.ui
def test_successive_wheel_zooms_each_reread_on_the_new_window(qapp):
    """Two 0,6 ticks in a row: the second must re-read, not stay.

    Judging a windowed read against the span drawn (narrower than
    the window, whose native samples stop short of its edges) made
    the second tick measure 0,709 -- above the 0,7 threshold -- and
    the curve stayed on the first window, outside the view.
    """
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='equilibrium',
                       occurrence=0, asynch=False).execute()
    nodes = {node.getPath(): node for node in view.signalsList}
    node = nodes['equilibrium/time_slice(0)/global_quantities/ip']
    figure = QVizPlotOneNode(dataTreeView=view, treeNode=node,
                             alongTime=True).execute()
    assert type(figure) is QVizCurvePlot
    ownership.keep(figure)
    viewBox = figure.pgPlotWidget.getViewBox()
    for _ in range(2):
        viewBox.scaleBy((0.6, 0.6))
        QTest.qWait(DEBOUNCE + 200)
        x, y = figure.curves()[0].getData()
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        x0, x1 = viewBox.state['viewRange'][0]
        assert figure._curves[0].windowed
        assert len(x) >= 2
        assert x[0] >= x0 - 1e-6 and x[-1] <= x1 + 1e-6
        # The values drawn are the native values on the knots drawn,
        # not the previous window's.
        truth_x, truth_y = QVizTensorDataAccess(view.dataSource).GetSignal(
            treeNode=node, plotWidget=None, as_function_of_time=True,
            max_points=0, window=(x0, x1))
        positions = np.searchsorted(truth_x[0], x)
        assert np.all(truth_x[0][positions] == x)
        np.testing.assert_allclose(truth_y[0][positions], y)
        # The window is the budget: every native sample inside the
        # window is drawn, not a viewport-width subset of them.
        assert len(x) == len(truth_x[0])


@pytest.mark.case
@pytest.mark.ui
def test_zooming_back_out_to_a_wider_window_stays_windowed(qapp):
    """The user's case: `bolometer/power_radiated_total`, WEST 54924.

    Zooming in to (29, 35) and then to (30, 32) re-reads each
    window, with the values the whole read holds at those
    knots -- `get_sample` on this leaf road answers attenuated
    values, so the window is taken off the read just taken.
    Zooming back out to (29, 35) -- wider than the window,
    still inside the history -- must re-read that wider
    window, not the whole history: a whole-history LTTB draw
    re-ranges the Y axis on the global maximum and the window
    looks flat at zero. The auto-range button fits the view
    to the samples drawn, edge to edge: that asks for
    everything, so the whole history goes back on screen,
    capped, and the view re-fits onto it. Only a view grown
    past the whole history reads the whole history again by
    itself, capped.
    """
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='bolometer',
                       occurrence=0, asynch=False).execute()
    nodes = {node.getPath(): node for node in view.signalsList}
    node = nodes['bolometer/power_radiated_total']
    figure = QVizPlotOneNode(dataTreeView=view, treeNode=node,
                             alongTime=True, tensor=True).execute()
    assert type(figure) is QVizCurvePlot
    ownership.keep(figure)
    access = QVizTensorDataAccess(view.dataSource)
    viewBox = figure.pgPlotWidget.getViewBox()

    def zoom_to(window):
        viewBox.setXRange(window[0], window[1], padding=0.0)
        QTest.qWait(DEBOUNCE + 200)
        return figure.curves()[0].getData()

    # The ground truth is the whole read, never the windowed
    # read itself: a windowed read that answered wrong values
    # would agree with itself.
    x_all, y_all = access.GetSignal(treeNode=node, plotWidget=None,
                                    as_function_of_time=True, max_points=0)
    x_all = np.asarray(x_all[0], dtype=float)
    y_all = np.asarray(y_all[0], dtype=float)
    for window in ((29.0, 35.0), (30.0, 32.0), (29.0, 35.0)):
        drawn_x, drawn_y = zoom_to(window)
        drawn_x = np.asarray(drawn_x, dtype=float)
        drawn_y = np.asarray(drawn_y, dtype=float)
        assert figure._curves[0].windowed
        assert drawn_x.size >= 2
        positions = np.searchsorted(x_all, drawn_x)
        assert np.all(x_all[positions] == drawn_x)
        np.testing.assert_allclose(y_all[positions], drawn_y)
    viewBox.autoRange()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    x0, x1 = viewBox.state['viewRange'][0]
    assert x0 <= x_all[0] and x1 >= x_all[-1]
    assert np.asarray(figure.curves()[0].getData()[0]).size <= 1024
    # Past the whole history again: the capped whole read.
    viewBox.setXRange(0.0, 100.0, padding=0.0)
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    drawn = np.asarray(figure.curves()[0].getData()[0], dtype=float)
    assert drawn.size <= 1024


@pytest.mark.case
@pytest.mark.ui
def test_auto_range_after_a_zoom_restores_the_opening_draw(qapp):
    """The 'A' button restores the draw the figure opened with.

    The first draw is capped at the hidden geometry (98 px), and
    showing the figure keeps that draw by design. A whole re-read
    capped at the viewport width the figure is shown at (1292 px
    here) densified the curve on every return to the whole
    history -- a slight pan past the history, or 'A' after a
    zoom -- although nothing about the history had changed. A
    whole re-read now takes the cap of the first draw, so 'A'
    puts back exactly the opening samples, and a slight pan
    keeps them too. Only the harness geometry hides the defect:
    at a 98 px viewport the two caps are the same number.
    """
    from PySide6.QtWidgets import QMainWindow, QMdiArea
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='bolometer',
                       occurrence=0, asynch=False).execute()
    nodes = {node.getPath(): node for node in view.signalsList}
    figure = QVizPlotOneNode(
        dataTreeView=view,
        treeNode=nodes['bolometer/power_radiated_total'],
        alongTime=True, tensor=True).execute()
    assert type(figure) is QVizCurvePlot
    ownership.keep(figure)
    opening = np.asarray(figure.curves()[0].getData()[0], dtype=float)
    assert len(opening) < 200
    main = QMainWindow()
    mdi = QMdiArea()
    main.setCentralWidget(mdi)
    main.resize(1400, 900)
    main.show()
    QTest.qWait(100)
    sub = mdi.addSubWindow(figure)
    sub.resize(1300, 800)
    sub.show()
    main.show()
    QTest.qWait(DEBOUNCE + 200)
    ownership.keep(main)
    ownership.keep(mdi)
    ownership.keep(sub)
    # Shown at a real viewport, the opening draw is kept.
    assert figure.pgPlotWidget.viewport().width() > 1000
    np.testing.assert_array_equal(
        np.asarray(figure.curves()[0].getData()[0], dtype=float), opening)
    viewBox = figure.pgPlotWidget.getViewBox()
    # A slight pan keeps the opening draw.
    x0, x1 = viewBox.state['viewRange'][0]
    span = x1 - x0
    viewBox.setXRange(x0 - 0.03 * span, x1 - 0.03 * span, padding=0.0)
    QTest.qWait(DEBOUNCE + 200)
    np.testing.assert_array_equal(
        np.asarray(figure.curves()[0].getData()[0], dtype=float), opening)
    # A zoom densifies; 'A' restores the opening draw, not a
    # denser whole-history read.
    viewBox.setXRange(29.0, 35.0, padding=0.0)
    QTest.qWait(DEBOUNCE + 200)
    assert figure._curves[0].windowed
    assert len(np.asarray(figure.curves()[0].getData()[0])) > len(opening)
    viewBox.autoRange()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    np.testing.assert_array_equal(
        np.asarray(figure.curves()[0].getData()[0], dtype=float), opening)


def _open_tf_figure(qapp):
    """A curve figure of the 17344-sample tf field, not yet shown."""
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='tf', occurrence=0,
                       asynch=False).execute()
    nodes = {node.getPath(): node for node in view.signalsList}
    node = nodes['tf/b_field_tor_vacuum_r/data']
    figure = QVizPlotOneNode(dataTreeView=view, treeNode=node,
                             alongTime=True).execute()
    assert type(figure) is QVizCurvePlot
    ownership.keep(figure)
    return view, node, figure


@pytest.mark.case
@pytest.mark.ui
def test_showing_and_resizing_the_figure_keeps_the_lttb_draw(qapp):
    """Opening a figure is not a zoom.

    The first draw is capped at the hidden geometry (98 samples).
    Showing and resizing the figure re-fits the view onto the
    same history, so the curve keeps that capped draw: it does
    not become windowed, and it does not come back denser.
    Only a zoom earns a denser read.
    """
    view, node, figure = _open_tf_figure(qapp)
    before = np.asarray(figure.curves()[0].getData()[0], dtype=float)
    assert 0 < len(before) < 1000
    figure.show()
    figure.resize(900, 600)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    after = np.asarray(figure.curves()[0].getData()[0], dtype=float)
    np.testing.assert_array_equal(after, before)


@pytest.mark.case
@pytest.mark.ui
def test_a_right_click_after_opening_keeps_the_lttb_draw(qapp):
    """The reported gesture: right-clicking must not densify.

    A right-click that does not drag changes no range at all,
    and the opening refit keeps the LTTB draw it was made
    with: nothing re-reads before any zoom.
    """
    view, node, figure = _open_tf_figure(qapp)
    figure.show()
    figure.resize(900, 600)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    before = np.asarray(figure.curves()[0].getData()[0], dtype=float)
    viewport = figure.pgPlotWidget.viewport()
    point = QPoint(viewport.width() // 2, viewport.height() // 2)
    QTest.mousePress(viewport, Qt.RightButton, Qt.NoModifier, point)
    QTest.mouseRelease(viewport, Qt.RightButton, Qt.NoModifier, point)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    np.testing.assert_array_equal(
        np.asarray(figure.curves()[0].getData()[0], dtype=float), before)


@pytest.mark.case
@pytest.mark.ui
def test_a_rectangle_zoom_rereads_on_the_window_it_draws(qapp):
    """The user's gesture: '1 button' mode, left drag of a rectangle.

    The figure is shown and resized first, and the debounce of
    the resize settles: that refit keeps the LTTB draw it was
    made with, and the cover adopts the view on screen. The
    drag then lands on a view narrower than that cover, and
    the curve comes back with every native sample inside the
    rectangle's window. The drag targets the viewport --
    events on the view widget never reach the scene -- with
    pauses between moves for the scene's mouseRateLimit.
    """
    view, node, figure = _open_tf_figure(qapp)
    figure.show()
    figure.resize(900, 600)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    viewBox = figure.pgPlotWidget.getViewBox()
    viewport = figure.pgPlotWidget.viewport()
    assert viewport.width() > 0 and viewport.height() > 0
    viewBox.setMouseMode(pg.ViewBox.RectMode)
    start = QPoint(viewport.width() // 3, viewport.height() // 4)
    end = QPoint(2 * viewport.width() // 3, 3 * viewport.height() // 4)
    QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 6):
        point = QPoint(
            start.x() + (end.x() - start.x()) * step // 5,
            start.y() + (end.y() - start.y()) * step // 5)
        QTest.mouseMove(viewport, point)
        QTest.qWait(50)
    QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, end)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    x0, x1 = viewBox.state['viewRange'][0]
    x, y = figure.curves()[0].getData()
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    assert figure._curves[0].windowed
    assert len(x) >= 2
    assert x[0] >= x0 - 1e-6 and x[-1] <= x1 + 1e-6
    # The window is the budget: every native sample inside the
    # rectangle's window is drawn, not a viewport-width subset.
    truth_x, truth_y = QVizTensorDataAccess(view.dataSource).GetSignal(
        treeNode=node, plotWidget=None, as_function_of_time=True,
        max_points=0, window=(x0, x1))
    positions = np.searchsorted(truth_x[0], x)
    assert np.all(truth_x[0][positions] == x)
    np.testing.assert_allclose(truth_y[0][positions], y)
    assert len(x) == len(truth_x[0])


@pytest.mark.case
@pytest.mark.ui
def test_one_wheel_tick_after_opening_rereads_denser(qapp):
    """A single wheel notch densifies, once the view has narrowed.

    A single wheel notch shrinks the span by only 3,6 % (the
    `1.02 ** (-15 / 8)` factor of pyqtgraph's wheelEvent), so
    a decision by span against the cover waits for some ten
    ticks. But the opening refit has adopted the view as the
    cover, so one notch narrows the view past that cover, and
    the 98-sample draw is sparse in the 900 px viewport: the
    density reads it as a zoom and re-reads the window at
    full resolution.
    """
    view, node, figure = _open_tf_figure(qapp)
    figure.show()
    figure.resize(900, 600)
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    assert not figure._curves[0].windowed
    assert len(np.asarray(figure.curves()[0].getData()[0])) < 1000
    figure.pgPlotWidget.getViewBox().scaleBy((0.96, 0.96))
    QApplication.processEvents()
    QTest.qWait(DEBOUNCE + 200)
    x0, x1 = figure.pgPlotWidget.getViewBox().state['viewRange'][0]
    x, _ = figure.curves()[0].getData()
    x = np.asarray(x, dtype=float)
    assert figure._curves[0].windowed
    assert x[0] >= x0 - 1e-6 and x[-1] <= x1 + 1e-6
    truth_x, _ = QVizTensorDataAccess(view.dataSource).GetSignal(
        treeNode=node, plotWidget=None, as_function_of_time=True,
        max_points=0, window=(x0, x1))
    assert len(x) == len(truth_x[0])


@pytest.mark.case
@pytest.mark.ui
def test_zooming_a_panel_rereads_inside_the_window_and_back_out(session):
    class TimeFrame:
        def __init__(self, panel):
            self._panel = panel

        def getPlotAxis(self):
            return 'TIME'

        def panels(self):
            return [self._panel]

    panel = ownership.keep(QVizPanel(None))
    panel._frame = TimeFrame(panel)
    node = session['nodes']['magnetics/flux_loop(0)/flux/data']
    assert panel.plot(node, 0, as_function_of_time=True) == 1
    viewBox = panel.pgPlotWidget.getViewBox()
    drawn = np.asarray(panel.curves()[0].getData()[0], dtype=float)
    assert len(drawn) >= 2 and panel.abscissa[0] == ('time',) \
        and not panel._windowed
    # The view range the whole read was drawn into: zooming back
    # out past it is a whole read again, zooming back out to the
    # drawn span alone is only a wider window.
    history = tuple(viewBox.state['viewRange'][0])
    span = drawn[-1] - drawn[0]
    _zoomTo(viewBox, drawn[0], drawn[0] + 0.1 * span)
    zoomed = np.asarray(panel.curves()[0].getData()[0], dtype=float)
    assert panel._windowed
    assert zoomed[0] >= drawn[0] and zoomed[-1] <= drawn[0] + 0.1 * span
    assert np.all(np.diff(zoomed) > 0)
    _zoomTo(viewBox, history[0], history[1])
    assert not panel._windowed
