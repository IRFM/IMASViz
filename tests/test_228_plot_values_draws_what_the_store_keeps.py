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
"""plot_values draws the numbers the case never held, and reads the store.

The scenario this grew out of: shot 54924, `pf_passive` and `magnetics`
loaded, « la corrélation de chaque sonde de champ avec le courant passif 1
-- tracée en fonction de l'index de la sonde ». Every correlation is a
`cross_correlation` answer the store keeps under its deterministic key
(`cache_key`), and the curve of the family is one point per probe -- so the
drawing gesture takes the numbers as they stand: a list, a cache reference
`{"cache": "<key>", "field": "<name>"}`, or a list mixing the two, so the
correlations never pass through the conversation. And the general ask it
answers beside that one: a Y series against an X series, whenever both sit
in the store.

What is pinned here, layer by layer:

* the series resolution -- a cache reference reads the store, a mixed list
  assembles in order, `x` left out the abscissa is the point index 0..N-1,
  and a dotted field walks a nested block (the windowed correlation the
  `align` action keeps holds its numbers under `correlation.correlation`);
* the refusals of the gesture -- no store, a key the store does not hold,
  a dict payload that must name a field, a field that is not a series, two
  series of different lengths, a kind that is neither "line" nor "scatter"
  -- each by name, before any window is opened;
* the drawing -- the curve lands in a window of its own, kept in
  `_freeCurves` and out of `_curves` (nothing node-driven walks it), and a
  window holding only free curves is not empty;
* the tool face -- `plot_values` resolves to its own name, requires `y`,
  refuses the stray `into_figure_key` it does not offer, and stands in
  "the drawing" with no discriminant;
* the session names the limit it carries -- a window of free curves is
  named in the log of the save as the window a session cannot replay, the
  answer a plugin window without its stamp is given (restoring one is the
  follow-on chantier, not this one).
"""

import pytest

# core first, then the mixins: the entry point decides which half finds the
# name it needs defined (the pattern test_209 and test_226 set)
import imasviz.VizAgent.core  # noqa: F401
from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.core_cache import CacheOps
from imasviz.VizAgent.core_plots import PlotOps
from imasviz.VizAgent.data_cache import CACHE_HOME_ENV, AnalysisCache, makeKey
from imasviz.VizAgent.tools import (
    actionsOf,
    discriminatorOf,
    familyOf,
    missingParameters,
    resolveCall,
    unknownParameters,
)
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot


def _seed(core, payload, operation='correlation', signals=('pf_passive',),
           shot='54924_0'):
    """One entry in the session's store, kept the way `_cachePut` keeps it."""
    store = core._cacheStore()
    key = makeKey(operation, list(signals), shot)
    store.put(key, payload, operation=operation, signals=list(signals),
              shot=shot, params=None, summary='')
    return key


@pytest.fixture
def core(qapp, tmp_path, monkeypatch):
    """A session of its own on a store of its own: nothing written here ever
    reaches the user's cache."""
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return McpGuiCore()


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A real store on a temp folder, for the refusals that ask of it."""
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return AnalysisCache()


# ------------------------------------------------- the drawing, from the store

def test_a_cache_reference_draws_the_cached_series(core):
    """The family ask, end to end: three correlations kept under one key,
    drawn as one curve against the probe index -- the numbers never pass
    through the conversation, and the window holds them."""
    key = _seed(core, {'correlation': [0.9, 0.4, -0.2]})
    answer = core.plot_values({'cache': key, 'field': 'correlation'},
                              label='correlations')
    assert answer['figure'] in core.api.figureframes
    assert answer['kind'] == 'QVizCurvePlot'
    assert answer['drawing'] is True
    assert answer['points'] == 3
    assert answer['curve'] == 'correlations'
    frame = core.api.figureframes[answer['figure']]
    # `x` left out, the abscissa is the point index 0..N-1.
    items = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(items) == 1
    drawn_x, drawn_y = items[0].getData()
    assert list(drawn_x) == [0.0, 1.0, 2.0]
    assert list(drawn_y) == pytest.approx([0.9, 0.4, -0.2])
    assert items[0].name() == 'correlations'
    # The free curve is out of the node list nothing node-driven walks, and
    # the window is not empty.
    assert frame._curves == []
    assert len(frame._freeCurves) == 1
    assert frame.isDrawing()


def test_y_against_x_from_the_store(core):
    """The general ask: a Y series against an X series, both kept -- one
    spectrum entry holding its frequencies and its density."""
    key = _seed(core, {'freqs': [10.0, 20.0, 30.0],
                       'psd': [1.0, 4.0, 2.0]},
                operation='spectrum', signals=('magnetics.a',))
    answer = core.plot_values({'cache': key, 'field': 'psd'},
                              x={'cache': key, 'field': 'freqs'})
    frame = core.api.figureframes[answer['figure']]
    drawn_x, drawn_y = \
        frame.pgPlotWidget.getPlotItem().listDataItems()[0].getData()
    assert list(drawn_x) == pytest.approx([10.0, 20.0, 30.0])
    assert list(drawn_y) == pytest.approx([1.0, 4.0, 2.0])


def test_a_mixed_list_assembles_in_order(core):
    """Numbers the caller holds and cache references in one list: the points
    come out in the order given, each reference contributing its own."""
    key = _seed(core, {'correlation': [3.0, 4.0]})
    answer = core.plot_values([[1.0, 2.0], {'cache': key,
                                            'field': 'correlation'}])
    frame = core.api.figureframes[answer['figure']]
    drawn_x, drawn_y = \
        frame.pgPlotWidget.getPlotItem().listDataItems()[0].getData()
    assert list(drawn_x) == [0.0, 1.0, 2.0, 3.0]
    assert list(drawn_y) == pytest.approx([1.0, 2.0, 3.0, 4.0])


def test_scatter_is_one_symbol_per_point(core):
    """The scatter reading of the same numbers: a symbol per point, no pen,
    the palette colour of its place."""
    key = _seed(core, {'correlation': [0.9, 0.4, -0.2]})
    answer = core.plot_values({'cache': key, 'field': 'correlation'},
                              kind='scatter')
    frame = core.api.figureframes[answer['figure']]
    item = frame.pgPlotWidget.getPlotItem().listDataItems()[0]
    assert item.opts['symbol'] == 'o'
    assert item.opts['pen'] is None


def test_the_labels_reach_the_axes(core):
    key = _seed(core, {'correlation': [0.9, 0.4, -0.2]})
    answer = core.plot_values({'cache': key, 'field': 'correlation'},
                              x_label='probe index',
                              y_label='correlation')
    frame = core.api.figureframes[answer['figure']]
    plot_item = frame.pgPlotWidget.getPlotItem()
    assert 'probe index' in plot_item.getAxis('bottom').label.toPlainText()
    assert 'correlation' in plot_item.getAxis('left').label.toPlainText()


# ------------------------------------------------------- the refusals, by name

class FakeCore(CacheOps, PlotOps):
    """The two mixins on a stand-in: the store is the one handed here (None
    for "there is none"), and the refusals are what the gesture answers
    before any window is opened -- none of them reach Qt."""

    def __init__(self, store=None):
        self._fakeStore = store
        self.lines = []

    def _cacheStore(self):
        return self._fakeStore

    def _logFor(self, cases, line):
        self.lines.append(line)


def test_a_key_the_store_does_not_hold_is_refused_by_name(store):
    core = FakeCore(store)
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': 'correlation_nosuchkey_54924_0',
                          'field': 'correlation'})
    message = str(refused.value)
    assert 'correlation_nosuchkey_54924_0' in message
    assert 'inspect_cache' in message


def test_a_dict_payload_must_name_a_field_it_holds(store):
    core = FakeCore(store)
    key = makeKey('spectrum', ['x'], '54924_0')
    store.put(key, {'psd': [1.0], 'freqs': [2.0]}, operation='spectrum',
              signals=['x'], shot='54924_0')
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key})
    message = str(refused.value)
    assert 'name a field' in message
    assert '"psd"' in message and '"freqs"' in message
    # and a field the payload does not carry is refused naming what it does
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key, 'field': 'nope'})
    assert 'holds no field "nope"' in str(refused.value)


def test_a_field_that_is_not_a_series_is_refused_by_name(store):
    core = FakeCore(store)
    key = makeKey('correlation', ['x'], '54924_0')
    store.put(key, {'label': 'west 54924'}, operation='correlation',
              signals=['x'], shot='54924_0')
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key, 'field': 'label'})
    assert 'not a number' in str(refused.value) or \
        'not numbers' in str(refused.value)


def test_a_dotted_field_reaches_a_nested_block(core):
    """The windowed correlation the `align` action keeps holds its numbers
    under a `correlation` block: the dotted field walks it and the curve
    draws the coefficient -- the shape the 65930 session needed, a field
    that stops at the block being the refusal below."""
    key = _seed(core, {'correlation': {'correlation': 0.42,
                                       'lag_samples': 12,
                                       'lag_time': 0.024},
                       'fs_hz': 488.3},
                operation='align', signals=('a', 'b'))
    answer = core.plot_values({'cache': key,
                               'field': 'correlation.correlation'})
    assert answer['points'] == 1
    frame = core.api.figureframes[answer['figure']]
    drawn_x, drawn_y = \
        frame.pgPlotWidget.getPlotItem().listDataItems()[0].getData()
    assert list(drawn_x) == [0.0]
    assert list(drawn_y) == pytest.approx([0.42])


def test_a_field_that_stops_at_a_block_is_taught_the_dotted_shape(core):
    """The refusal is what teaches the shape: a field that names the block
    and not the number below it is refused naming the dotted form and what
    the block holds."""
    key = _seed(core, {'correlation': {'correlation': 0.42,
                                       'lag_time': 0.024}},
                operation='align', signals=('a', 'b'))
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key, 'field': 'correlation'})
    message = str(refused.value)
    assert 'dotted field' in message
    assert 'correlation.<name>' in message
    assert '"lag_time"' in message


def test_a_dotted_step_that_is_not_a_dict_names_what_it_is(core):
    key = _seed(core, {'correlation': 0.42}, operation='align',
                signals=('a', 'b'))
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key, 'field': 'correlation.nope'})
    message = str(refused.value)
    assert 'holds no field "correlation.nope"' in message
    assert 'float' in message


def test_a_missing_dotted_step_names_what_the_block_holds(core):
    key = _seed(core, {'correlation': {'correlation': 0.42,
                                       'lag_time': 0.024}},
                operation='align', signals=('a', 'b'))
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': key, 'field': 'correlation.nope'})
    message = str(refused.value)
    assert 'holds no field "correlation.nope"' in message
    assert '"correlation"' in message and '"lag_time"' in message


def test_two_series_of_different_lengths_are_refused():
    """A curve is one x per y: the refusal names both counts, and it is
    asked before any window opens -- no store and no api are reached."""
    core = FakeCore(None)
    with pytest.raises(ValueError) as refused:
        core.plot_values([1.0, 2.0], x=[1.0, 2.0, 3.0])
    message = str(refused.value)
    assert '2' in message and '3' in message


def test_a_store_that_is_not_there_is_refused_by_name():
    """The cache reference is an ask the gesture can only answer when the
    store can: the refusal names the absence and the package that answers
    it, instead of drawing nothing."""
    core = FakeCore(None)
    with pytest.raises(ValueError) as refused:
        core.plot_values({'cache': 'correlation_x_54924_0',
                          'field': 'correlation'})
    message = str(refused.value)
    assert 'unavailable' in message
    assert 'pip install --user lmdb' in message


def test_a_kind_that_is_neither_line_nor_scatter_is_refused():
    core = FakeCore(None)
    with pytest.raises(ValueError) as refused:
        core.plot_values([1.0], kind='bars')
    assert '"line"' in str(refused.value) and '"scatter"' in \
        str(refused.value)


def test_a_series_that_holds_no_number_is_refused():
    core = FakeCore(None)
    with pytest.raises(ValueError) as refused:
        core.plot_values(['a', 'b'])
    assert 'not a number' in str(refused.value)


# ------------------------------------------------ the widget, on its own

def test_a_free_curve_keeps_the_node_list_untouched(qapp):
    """The seam `addFreeCurve` is: a curve with no node behind it is drawn
    and listed, kept in `_freeCurves`, and out of `_curves` -- the list
    `refresh`, `accepts`, the slice controls and the tensor sliders walk --
    and a window holding only those is not empty."""
    frame = QVizCurvePlot(title='SlicesPlot99')
    assert frame.isDrawing() is False
    frame.addFreeCurve([0.0, 1.0], [1.0, 2.0], 'values')
    assert frame.isDrawing() is True
    assert frame._curves == []
    assert len(frame._freeCurves) == 1
    assert frame.curveCount() == 0
    items = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(items) == 1
    assert items[0].name() == 'values'


def test_a_free_curve_of_no_point_is_refused(qapp):
    frame = QVizCurvePlot(title='SlicesPlot98')
    with pytest.raises(ValueError) as refused:
        frame.addFreeCurve([], [], 'values')
    assert 'holds no point' in str(refused.value)


# ------------------------------------------- the session names the limit

def test_a_session_names_the_curves_it_cannot_carry(core, tmp_path, caplog):
    """The limitation named where the user meets it: a free curve is drawn
    and stays on screen, and the session written of the run names the window
    it cannot replay instead of carrying an empty figure in silence -- the
    same answer a plugin window without its stamp is given."""
    import logging

    from imasviz.VizGUI.VizGUICommands.VizSession.QVizSaveSession import \
        QVizSaveSession

    key = _seed(core, {'correlation': [0.9, 0.4, -0.2]})
    answer = core.plot_values({'cache': key, 'field': 'correlation'})
    path = str(tmp_path / 'run.vsess')
    with caplog.at_level(logging.WARNING):
        QVizSaveSession(core.api, path=path).execute()
    assert answer['figure'] in caplog.text
    assert 'plot_values' in caplog.text
    # the file is written, and the window it names carries no quantity: the
    # numbers are in the store, not in the file.
    with open(path, encoding='utf-8') as handle:
        text = handle.read()
    assert '<Figure' in text
    assert '<Quantity' not in text


# --------------------------------------------------- the call, on the table

def test_the_call_resolves_to_its_own_name_and_is_measured():
    """A standalone beside `get_signal` and `axes`: no discriminant, its own
    schema is both what is offered and what is checked, and the word it does
    NOT offer -- `into_figure_key`, the one every sibling drawing gesture
    takes -- is refused as the stray it is here."""
    member, args = resolveCall('plot_values', {'y': [1.0, 2.0]})
    assert member == 'plot_values'
    assert args == {'y': [1.0, 2.0]}
    assert discriminatorOf('plot_values') is None
    assert actionsOf('plot_values') == ()
    assert familyOf('plot_values') == 'the drawing'
    assert missingParameters('plot_values', {'kind': 'line'}) == ['y']
    assert missingParameters('plot_values', {'y': 1}) == []
    assert unknownParameters(
        'plot_values', {'y': 1, 'into_figure_key': 'SlicesPlot1'}) == \
        ['into_figure_key']