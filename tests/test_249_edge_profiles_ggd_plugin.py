# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The `edgeprofiles` plugin: GGD fields of an `edge_profiles` occurrence.

The grid is not the triangular mesh of `equilibrium`: `space[0]` holds
points, lines and quadrangles, and a field is an array of structures, one
per `grid_subset`. Two measurements on IDS_1111 (data dictionary 3.42.0,
occurrence 0) decide the read, and both are pinned below.

**A `grid_subset_index` names a subset by `identifier.index`, not by position.**
`grid_subset[23]` carries `identifier.index` 7 and `zeff[23]` holds 18
values on it; the positional reading answered 864 objects for that element
and refused the field. The first six indices happen to match their
positions, which is what made the positional reading look right. Negative
indices (the "implicit" subsets -- Core, Scrape-Off Layer, the divertors)
are present in `grid_subset` with their elements and are drawn the same
way.

**Vector currents carry no `values`.** `j_total` and its siblings carry one
flat array per component at the same `grid_subset_index`; the plugin draws
the poloidal one. `j_parallel` is the exception: its elements carry a plain
`values` array, like the scalar fields.

What the case answers, measured: 10 slices (t = 0.001 to 10.0 s), 3588
points, 7044 lines, 3456 quads. Every scalar field fills all 50 subsets
(29348 values, 8 point subsets, 33 line subsets, 9 quad subsets); the
currents fill the 33 line subsets (15312 values). The whole occurrence is
38.5 s to read whole, against about 2 s for the lazy handle, so the read is
per slice through `dataSource.get`.

The unit tests below use stub IDS handles, so they answer without the case;
the case test opens IDS_1111 the way the application opens a case and
skips when the pulse files are not mounted.
"""

import os
import types

import numpy as np
import pytest

from PySide6.QtWidgets import QMainWindow, QMdiArea

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMainMenuController \
    import QVizMainMenuController
from imasviz.VizPlugins.QVizPluginCatalog import QVizPluginCatalog
from imasviz.VizPlugins.VizPlugin import QVizPluginAnswers, QVizPluginContext
from imasviz.VizPlugins.viz_edge_profiles.QVizEdgeProfilesRead import (
    QVizEdgeProfilesRead)
from imasviz.VizPlugins.viz_edge_profiles.edgeprofiles import (
    ALL_FIELDS_ENTRY, FIELDS, EdgeProfilesFrame, EdgeProfilesGridFrame,
    edgeprofiles)
from imasviz.VizUtils import FigureTypes, QVizPreferences

from conftest import caseOnDisk
from support import ownership

EDGE_CASE_URI = os.environ.get(
    'IMASVIZ_TEST_EDGE_URI',
    'imas:hdf5?path=/afs/eufus.eu/user/g/g2lfleur/public/IDS_1111')
EDGE_CASE_DATA_DICTIONARY_VERSION = os.environ.get(
    'IMASVIZ_TEST_EDGE_DD_VERSION', '3.42.0')

PLUGIN = 'edgeprofiles'
KIND = FigureTypes.EDGEPROFILESPLOTTYPE
FIRST_KEY = KIND + '1'
SECOND_KEY = KIND + '2'
SLICES = 10
POINTS = 3588
LINES = 7044
QUADS = 3456
FIRST_TIME = 0.001
LAST_TIME = 10.0

pytestmark = [pytest.mark.case, pytest.mark.dd, pytest.mark.ui]


def edge_case_uri_or_skip():
    return EDGE_CASE_URI if caseOnDisk(EDGE_CASE_URI) else None


# ---------------------------------------------------------------------------
# Stub IDS handle: one slice, three points, three objects, three subsets.
# Subset positions deliberately differ from their identifier.index values:
# position 0 carries index 1 (points), position 1 carries index 7 (lines),
# position 2 carries index 13 (quads) -- the shape IDS_1111 has at its
# positions 23 and 27.
# ---------------------------------------------------------------------------

def _subset(identifier_index, dimension, object_indices):
    return types.SimpleNamespace(
        identifier=types.SimpleNamespace(index=identifier_index),
        element=[types.SimpleNamespace(
            object=[types.SimpleNamespace(dimension=dimension,
                                          index=object_index,
                                          space=1)])
            for object_index in object_indices])


def _stub_ids():
    # Dimension 1 objects carry `nodes` too: the read asks every object
    # for its node indices, whatever its dimension.
    points = types.SimpleNamespace(
        objects_per_dimension=[types.SimpleNamespace(object=[
            types.SimpleNamespace(geometry=[1.0, 0.0, 0.0, 0.0], nodes=[1]),
            types.SimpleNamespace(geometry=[1.5, 0.2, 0.0, 0.0], nodes=[2]),
            types.SimpleNamespace(geometry=[2.0, 0.4, 0.0, 0.0], nodes=[3]),
        ])])
    lines = types.SimpleNamespace(
        objects_per_dimension=[types.SimpleNamespace(object=[
            types.SimpleNamespace(nodes=[1, 2]),
            types.SimpleNamespace(nodes=[2, 3]),
        ])])
    quads = types.SimpleNamespace(
        objects_per_dimension=[types.SimpleNamespace(object=[
            types.SimpleNamespace(nodes=[1, 2, 3, 1]),
        ])])
    space = types.SimpleNamespace(
        objects_per_dimension=[points.objects_per_dimension[0],
                               lines.objects_per_dimension[0],
                               quads.objects_per_dimension[0]])
    grid_ggd = [types.SimpleNamespace(
        space=[space],
        grid_subset=[
            # identifier.index 1, position 0: the three points.
            _subset(1, 1, [1, 2, 3]),
            # identifier.index 7, position 1: the two lines.
            _subset(7, 2, [1, 2]),
            # identifier.index 13, position 2: the one quad.
            _subset(13, 3, [1]),
            # implicit Core-like subset, position 3.
            _subset(-1, 2, [1, 2]),
        ])]
    slice0 = types.SimpleNamespace(
        time=0.5,
        zeff=[
            types.SimpleNamespace(grid_subset_index=1,
                                  values=np.array([1.0, 2.0, 3.0])),
            # index 7 lives at position 1, not at position 7: two values,
            # the line subset's two objects.
            types.SimpleNamespace(grid_subset_index=7,
                                  values=np.array([4.0, 5.0])),
            types.SimpleNamespace(grid_subset_index=13,
                                  values=np.array([6.0])),
            types.SimpleNamespace(grid_subset_index=-1,
                                  values=np.array([7.0, 8.0])),
        ],
        j_total=[
            types.SimpleNamespace(grid_subset_index=1,
                                  poloidal=np.array([1.0, 2.0, 3.0])),
            types.SimpleNamespace(grid_subset_index=7,
                                  poloidal=np.array([4.0, 5.0])),
        ])
    return types.SimpleNamespace(
        time=np.array([0.5, 1.5]), ggd=[slice0], grid_ggd=grid_ggd)


def _stub_ids_two_slices():
    """`_stub_ids` plus a second ggd slice on the same grid, values x100.

    The second slice's values sit far outside the first slice's range, so
    a colour scale that follows the slice drawn answers a different clim
    than one frozen to the first slice -- the distinction the fixed-range
    tests pin. The grid_ggd entry is shared with slice 0: the read only
    reads the grid, it never writes it.
    """
    ids = _stub_ids()
    ids.ggd.append(types.SimpleNamespace(
        time=1.5,
        zeff=[
            types.SimpleNamespace(grid_subset_index=1,
                                  values=np.array([100.0, 200.0, 300.0])),
            types.SimpleNamespace(grid_subset_index=7,
                                  values=np.array([400.0, 500.0])),
            types.SimpleNamespace(grid_subset_index=13,
                                  values=np.array([600.0])),
            types.SimpleNamespace(grid_subset_index=-1,
                                  values=np.array([700.0, 800.0])),
        ],
        j_total=[
            types.SimpleNamespace(grid_subset_index=1,
                                  poloidal=np.array([100.0, 200.0, 300.0])),
            types.SimpleNamespace(grid_subset_index=7,
                                  poloidal=np.array([400.0, 500.0])),
        ]))
    ids.grid_ggd.append(ids.grid_ggd[0])
    return ids


class StubDataSource:
    """A data source answering one stub IDS handle, like the registry does."""

    def __init__(self, ids):
        self._ids = ids
        self.uri = 'stub://edge'

    def get(self, name, occurrence=0):
        if name != 'edge_profiles':
            raise ValueError('no such IDS in the stub')
        return self._ids


def stubRead():
    return QVizEdgeProfilesRead(StubDataSource(_stub_ids()), 0)


# ---------------------------------------------------------------------------
# The read, on stubs
# ---------------------------------------------------------------------------

def test_grid_subset_is_found_by_identifier_index_not_position():
    read = stubRead()
    # index 7 is at position 1: a positional reading would look for a
    # seventh subset that does not exist.
    assert read.gridSubset(0, 7) == (2, [0, 1])
    assert read.gridSubset(0, 13) == (3, [0])
    assert read.gridSubset(0, 1) == (1, [0, 1, 2])
    # The implicit subset is present and drawn like the others.
    assert read.gridSubset(0, -1) == (2, [0, 1])
    # An index no subset answers is refused by name.
    with pytest.raises(ValueError, match='identifier.index 42'):
        read.gridSubset(0, 42)


def test_field_slice_draws_points_lines_and_quads_by_dimension():
    result = stubRead().fieldSlice(0, 'zeff')
    assert result['time'] == pytest.approx(0.5)
    assert result['points'].shape == (3, 2)
    assert [d['dimension'] for d in result['drawings']] == [1, 2, 3, 2]
    assert np.allclose(result['drawings'][0]['values'], [1.0, 2.0, 3.0])
    assert result['drawings'][0]['geometry'] == [[1], [2], [3]]
    assert result['drawings'][1]['geometry'] == [[1, 2], [2, 3]]
    assert result['drawings'][2]['geometry'] == [[1, 2, 3, 1]]


def test_vector_field_is_read_through_its_named_component():
    result = stubRead().fieldSlice(0, 'j_total', component='poloidal')
    assert [d['dimension'] for d in result['drawings']] == [1, 2]
    assert np.allclose(result['drawings'][1]['values'], [4.0, 5.0])
    # A vector field asked as a scalar is refused by name, not guessed at.
    with pytest.raises(ValueError, match='holds no `values`'):
        stubRead().fieldSlice(0, 'j_total')
    # A component the field does not answer is refused by name too.
    with pytest.raises(ValueError, match="no component 'toroidal'"):
        stubRead().fieldSlice(0, 'j_total', component='toroidal')


def test_field_slice_refuses_a_count_the_grid_does_not_agree_with():
    ids = _stub_ids()
    ids.ggd[0].zeff[1].values = np.array([1.0])  # subset 7 holds 2 objects
    read = QVizEdgeProfilesRead(StubDataSource(ids), 0)
    with pytest.raises(ValueError, match='holds 1 values for a subset of 2'):
        read.fieldSlice(0, 'zeff')


def test_field_slice_refuses_a_field_with_no_value_at_all():
    ids = _stub_ids()
    for element in ids.ggd[0].zeff:
        element.values = np.array([])
    read = QVizEdgeProfilesRead(StubDataSource(ids), 0)
    with pytest.raises(ValueError, match='holds no element with values'):
        read.fieldSlice(0, 'zeff')


def test_resolve_nearest_slice_and_clamps():
    read = stubRead()
    assert read.resolve(0.6) == (0, 0.5, False)
    assert read.resolve(1.4) == (1, 1.5, False)
    assert read.resolve(9.0) == (1, 1.5, True)


def test_fields_table_is_scalar_or_named_component():
    # Every line of the plugin names one field; the vector currents name
    # the component they are drawn through, the scalar fields name none.
    assert all(len(item) == 4 for item in FIELDS)
    byName = {item[0]: item for item in FIELDS}
    assert byName['j_parallel'][3] is None  # values, not a component
    assert byName['j_total'][3] == 'poloidal'
    assert byName['zeff'][3] is None
    assert len(byName) == len(FIELDS), 'one action per field: keys are unique'


# ---------------------------------------------------------------------------
# The offer, probed on the first slice
# ---------------------------------------------------------------------------

def _offerContext(dataSource, occurrence=0):
    """A context the way the catalog builds it for an IDS root."""
    return QVizPluginContext(
        api=None, view=types.SimpleNamespace(dataSource=dataSource),
        occurrence=occurrence)


def test_offered_offers_only_the_fields_the_first_slice_can_draw():
    # The stub holds zeff and j_total only: the other fields have no array
    # on the slice, so they earn no line -- and the all-fields page, which
    # at least one field can fill, earns the line after them.
    actions = edgeprofiles().offered(_offerContext(StubDataSource(_stub_ids())))
    assert [action.key for action in actions] == [0, 8, ALL_FIELDS_ENTRY]
    assert [action.label for action in actions] == [
        'Edge profiles: Z_eff on the GGD grid...',
        'Edge profiles: j_total (poloidal) on the GGD grid...',
        'Edge profiles: all fields on the GGD grid...']


def test_offered_refuses_when_no_field_draws():
    ids = _stub_ids()
    for element in ids.ggd[0].zeff:
        element.values = np.array([])
    for element in ids.ggd[0].j_total:
        element.poloidal = np.array([])
    with pytest.raises(ValueError, match='no field of the first slice'):
        edgeprofiles().offered(_offerContext(StubDataSource(ids)))


def test_offered_refuses_without_a_shot_view():
    with pytest.raises(ValueError, match='no shot view'):
        edgeprofiles().offered(QVizPluginContext(api=None, view=None,
                                                 occurrence=0))


def test_grid_frame_draws_one_panel_per_field_and_refuses_per_panel(qapp):
    # The stub holds zeff and j_total only: their panels draw, the other
    # eleven say why in the panel itself, and the window still opens.
    class DummyApi:
        pass

    frame = EdgeProfilesGridFrame(DummyApi(), StubDataSource(_stub_ids()), 0)
    ownership.keep(frame)
    assert len(frame.panels) == len(FIELDS) == 13
    assert frame.slider_time.maximum() == 1  # the stub's two times
    assert len(frame._colourbars) == 2
    assert frame.panels['zeff'].collections
    refusal = frame.panels['electrons.density']
    assert 'n_e' in refusal.get_title()
    texts = '\n'.join(text.get_text() for text in refusal.texts)
    assert 'ggd[0].electrons.density' in texts
    # The stub holds one ggd slice: moving to the second time refuses
    # every panel by name, and the slider still answers.
    frame.slider_time.setValue(1)
    qapp.processEvents()
    assert all('t = 1.5' in axes.get_title()
               for axes in frame.panels.values())


def _clims(axes):
    return {tuple(collection.get_clim()) for collection in axes.collections}


def test_fixed_range_holds_the_first_slice_scale_when_the_slider_moves(qapp):
    class DummyApi:
        pass

    frame = EdgeProfilesFrame(DummyApi(),
                              StubDataSource(_stub_ids_two_slices()), 0,
                              'zeff')
    ownership.keep(frame)
    assert frame._frozenClim == (0.0, 8.0)
    assert not frame.cb_fixed_range.isChecked()
    # Automatic: the second slice answers its own range.
    frame.slider_time.setValue(1)
    qapp.processEvents()
    assert _clims(frame.axes) == {(0.0, 800.0)}
    # Frozen: back on the first slice's range, whatever the slider stands on.
    frame.cb_fixed_range.setChecked(True)
    qapp.processEvents()
    assert _clims(frame.axes) == {(0.0, 8.0)}
    frame.slider_time.setValue(0)
    qapp.processEvents()
    frame.slider_time.setValue(1)
    qapp.processEvents()
    assert _clims(frame.axes) == {(0.0, 8.0)}
    # Unchecking returns to the slice's own range at once.
    frame.cb_fixed_range.setChecked(False)
    qapp.processEvents()
    assert _clims(frame.axes) == {(0.0, 800.0)}


def test_grid_fixed_range_holds_each_field_to_its_first_slice(qapp):
    class DummyApi:
        pass

    frame = EdgeProfilesGridFrame(DummyApi(),
                                  StubDataSource(_stub_ids_two_slices()), 0)
    ownership.keep(frame)
    # Only the two fields the stub holds draw on slice 0, so only they
    # earn a frozen range; the refusal panels hold none.
    assert frame._frozenClims == {'zeff': (0.0, 8.0),
                                  'j_total': (0.0, 5.0)}
    frame.cb_fixed_range.setChecked(True)
    qapp.processEvents()
    frame.slider_time.setValue(1)
    qapp.processEvents()
    assert _clims(frame.panels['zeff']) == {(0.0, 8.0)}
    assert _clims(frame.panels['j_total']) == {(0.0, 5.0)}
    assert 't = 1.5' in frame.panels['electrons.density'].get_title()
    frame.cb_fixed_range.setChecked(False)
    qapp.processEvents()
    assert _clims(frame.panels['zeff']) == {(0.0, 800.0)}


# ---------------------------------------------------------------------------
# The plugin on the real case
# ---------------------------------------------------------------------------

class BrowserStub:
    """The database browser, reduced to what the session reads from it."""

    def getActiveUsername(self):
        return ''

    def addUserDB(self, username):
        pass


class RootWindow(QMainWindow):
    """The application's root window, named the way the application names it."""

    def __init__(self):
        super().__init__()
        self.setObjectName('IMASViz root window')
        self.MDI = QMdiArea(self)
        self.IMASdbBrowserWidget = BrowserStub()

    def getMDI(self):
        return self.MDI


class Session:
    """One application session: one case, one shot view, one plugin entry."""

    def __init__(self, qapp, root):
        self.qapp = qapp
        self.root = root
        self.api = QVizMainMenuController(root).openShotView.api
        self.view = None
        self.catalog = None
        self.entry = None
        self.frame = None
        self.keys = []

    def openCase(self):
        source = QVizDataSourceFactory().create(EDGE_CASE_URI)
        source.dd_version = EDGE_CASE_DATA_DICTIONARY_VERSION
        self.view = self.api.CreateDataTree(source).dataTreeView
        self.catalog = self.view.pluginCatalog or QVizPluginCatalog(self.view)
        self.view.pluginCatalog = self.catalog
        self.api.ShowDataTree(self.view)
        self.qapp.processEvents()

    def entriesForPlugin(self, pluginName):
        return [entry for entry in self.catalog.entriesFor(
            self.view.IDSRoots['edge_profiles'])
            if entry.pluginName == pluginName]

    def run(self, entry):
        before = set(self.api.figureframes)
        refused = self.catalog.run(entry)
        self.qapp.processEvents()
        new = sorted(set(self.api.figureframes) - before)
        self.keys.extend(new)
        if new:
            self.frame = self.api.figureframes[new[-1]]
        return refused, new


@pytest.fixture(scope='module')
def session(qapp):
    if edge_case_uri_or_skip() is None:
        pytest.skip('edge_profiles case not reachable: %s' % EDGE_CASE_URI)
    QVizPreferences.Ignore_GGD = 1
    root = RootWindow()
    root.show()
    qapp.processEvents()
    made = Session(qapp, root)
    made.openCase()
    entries = made.entriesForPlugin(PLUGIN)
    assert entries, 'edgeprofiles offers no line on the edge_profiles root'
    made.entry = next(entry for entry in entries
                      if entry.label == 'Edge profiles: Z_eff on the GGD grid...')
    refused, new = made.run(made.entry)
    assert refused is None and new == [FIRST_KEY], (refused, new)
    ownership.keep(made)
    yield made


def test_the_case_answers_the_numbers_the_read_is_written_against(session):
    assert session.view.occurrences.occurrencesOf('edge_profiles') == [0]
    ids = session.view.dataSource.get('edge_profiles', 0)
    assert len(ids.time) == len(ids.ggd) == SLICES
    assert len(ids.ggd[0].zeff) == 50
    assert float(ids.time[0]) == pytest.approx(FIRST_TIME)
    assert float(ids.time[-1]) == pytest.approx(LAST_TIME)
    space = ids.grid_ggd[0].space[0]
    assert len(space.objects_per_dimension[0].object) == POINTS
    assert len(space.objects_per_dimension[1].object) == LINES
    assert len(space.objects_per_dimension[2].object) == QUADS


def test_one_action_per_field_on_the_edge_profiles_root(session):
    entries = session.entriesForPlugin(PLUGIN)
    assert [entry.label for entry in entries] == [
        'Edge profiles: %s on the GGD grid...' % label
        for _field, label, _units, _component in FIELDS] + [
        'Edge profiles: all fields on the GGD grid...']
    assert [entry.number for entry in entries] == list(range(len(FIELDS) + 1))
    # Offered nowhere else: the equilibrium root earns no edgeprofiles line.
    others = [entry for entry in session.catalog.entriesFor(
        session.view.IDSRoots['equilibrium']) if entry.pluginName == PLUGIN]
    assert others == []


def test_the_window_is_registered_and_stamped(session):
    assert session.keys == [FIRST_KEY]
    assert session.api.GetFiguresKeys(figureType=KIND) == [FIRST_KEY]
    assert KIND in [prefix for _label, _icon, prefix in FigureTypes.MENU_ORDER]
    frame = session.frame
    assert type(frame).__name__ == 'EdgeProfilesFrame'
    assert frame.isVisible()
    # A plugin window stands on the shot view, not in the MDI area.
    assert frame.parent() is session.view
    assert session.api.mdiWindowOf(frame) is None
    stamp = frame.pluginWindow
    assert (stamp.plugin, stamp.entry, stamp.ids, stamp.occurrence) == (
        PLUGIN, 0, 'edge_profiles', 0)
    assert frame.windowTitle().startswith(FIRST_KEY)


def test_the_heading_names_the_field_and_its_dimension(session):
    title = session.frame.axes.get_title()
    assert title.startswith('Z_eff at t = 0.001 s (zeff, 29348 ')
    assert 'points' in title and 'lines' in title and 'quads' in title
    # One collection per dimension: points scattered, lines, quads.
    kinds = {type(collection).__name__ for collection in session.frame.axes.collections}
    assert kinds == {'PathCollection', 'LineCollection', 'PolyCollection'}
    assert session.frame.slider_time.maximum() == SLICES - 1


def test_the_slider_moves_the_drawn_slice(session):
    session.frame.slider_time.setValue(SLICES - 1)
    session.qapp.processEvents()
    assert 't = 9.99' in session.frame.axes.get_title()
    session.frame.slider_time.setValue(0)
    session.qapp.processEvents()
    assert 't = 0.001' in session.frame.axes.get_title()


def test_the_colourbar_does_not_duplicate_when_the_slider_moves(session):
    # `fig.colorbar` makes a new Axes on every call and `axes.clear()` does
    # not touch it: before the fix, each slider step added one more palette
    # on the right and shrunk the main axes by one. Walk the slider several
    # times and the window must still hold exactly one colourbar and the
    # same main axes it opened with.
    frame = session.frame
    frame.resize(900, 700)
    session.qapp.processEvents()
    frame.canvas.draw()
    first_position = frame.axes.get_position()
    assert len(frame.fig.axes) == 2, 'one main axes, one colourbar'
    for index in (1, 2, 3, SLICES - 1, 0):
        frame.slider_time.setValue(index)
        session.qapp.processEvents()
        assert len(frame.fig.axes) == 2, index
        position = frame.axes.get_position()
        assert position == first_position or all(
            abs(a - b) < 1e-9 for a, b in zip(position.bounds,
                                              first_position.bounds)), index
    assert frame._colorbar is not None
    assert frame._colorbar.ax in frame.fig.axes


def test_the_text_box_draws_the_nearest_slice(session):
    session.frame.textbox.setText('4.5')
    session.frame._on_text_enter()
    session.qapp.processEvents()
    assert session.frame.slider_time.value() == 4
    assert 't = 4.44' in session.frame.axes.get_title()


def test_a_vector_field_draws_through_its_poloidal_component(session):
    entry = next(entry for entry in session.entriesForPlugin(PLUGIN)
                 if entry.label.startswith('Edge profiles: j_total'))
    refused, new = session.run(entry)
    assert refused is None and len(new) == 1
    frame = session.frame
    # The currents stand on lines only: one LineCollection, no quads.
    kinds = {type(collection).__name__ for collection in frame.axes.collections}
    assert kinds == {'LineCollection'}, kinds
    assert 'j_total' in frame.axes.get_title()
    assert '15312 lines' in frame.axes.get_title()


def test_the_all_fields_window_is_one_grid_with_a_shared_slider(session):
    entry = next(entry for entry in session.entriesForPlugin(PLUGIN)
                 if entry.number == ALL_FIELDS_ENTRY)
    refused, new = session.run(entry)
    assert refused is None and len(new) == 1
    frame = session.frame
    assert type(frame).__name__ == 'EdgeProfilesGridFrame'
    assert len(frame.panels) == len(FIELDS)
    assert frame.slider_time.maximum() == SLICES - 1
    assert (frame.pluginWindow.plugin, frame.pluginWindow.entry,
            frame.pluginWindow.ids, frame.pluginWindow.occurrence) == (
                PLUGIN, ALL_FIELDS_ENTRY, 'edge_profiles', 0)
    assert all('t = 0.001' in axes.get_title()
               for axes in frame.panels.values())
    # One slider moves every panel: the last slice draws everywhere, and
    # no panel keeps the first instant's heading.
    frame.slider_time.setValue(SLICES - 1)
    session.qapp.processEvents()
    assert all('t = 9.99' in axes.get_title()
               for axes in frame.panels.values())
    frame.slider_time.setValue(0)
    session.qapp.processEvents()


def test_fixed_range_holds_the_first_slice_scale_on_the_case(session):
    entry = next(entry for entry in session.entriesForPlugin(PLUGIN)
                 if entry.label.startswith('Edge profiles: Z_eff'))
    refused, new = session.run(entry)
    assert refused is None and len(new) == 1
    frame = session.frame
    frozen = frame._frozenClim
    frame.cb_fixed_range.setChecked(True)
    session.qapp.processEvents()
    frame.slider_time.setValue(SLICES - 1)
    session.qapp.processEvents()
    assert 't = 9.99' in frame.axes.get_title()
    assert all(tuple(collection.get_clim()) == frozen
               for collection in frame.axes.collections)
    assert len(frame.fig.axes) == 2, 'one main axes, one colourbar'


def test_grid_fixed_range_holds_each_field_on_the_case(session):
    entry = next(entry for entry in session.entriesForPlugin(PLUGIN)
                 if entry.number == ALL_FIELDS_ENTRY)
    refused, new = session.run(entry)
    assert refused is None and len(new) == 1
    frame = session.frame
    frozen = dict(frame._frozenClims)
    assert frozen, 'the first slice drew no field to freeze'
    frame.cb_fixed_range.setChecked(True)
    session.qapp.processEvents()
    frame.slider_time.setValue(SLICES - 1)
    session.qapp.processEvents()
    for field, clim in frozen.items():
        assert all(tuple(collection.get_clim()) == clim
                   for collection in frame.panels[field].collections)
    assert all('t = 9.99' in axes.get_title()
               for axes in frame.panels.values())


def test_a_tool_call_for_the_all_fields_window_gets_it_back(session):
    # The grid window that stands is the one a tool call for it gets back,
    # as the single-field windows answer: no second copy.
    entry = next(entry for entry in session.entriesForPlugin(PLUGIN)
                 if entry.number == ALL_FIELDS_ENTRY)
    frame = session.api.figureframes[session.keys[-1]]
    before = set(session.api.figureframes)
    session.api.setWindowVisible(frame, False)
    assert not frame.isVisible()
    refused = session.catalog.run(
        entry,
        answers=QVizPluginAnswers(occurrence=0, figureKey=session.keys[-1],
                                  reuse=True))
    session.qapp.processEvents()
    assert refused is None
    assert frame.isVisible()
    assert set(session.api.figureframes) == before


def test_a_second_click_gets_its_own_key(session):
    expected = KIND + str(len(session.api.figureframes) + 1)
    refused, new = session.run(session.entry)
    assert refused is None and new == [expected]


def test_a_tool_call_for_the_window_that_stands_gets_it_back(session):
    # The newest window of this field is the one standing; a tool call for
    # it gets it back, not a second copy.
    frame = session.api.figureframes[session.keys[-1]]
    before = set(session.api.figureframes)
    session.api.setWindowVisible(frame, False)
    assert not frame.isVisible()
    refused = session.catalog.run(
        session.entry,
        answers=QVizPluginAnswers(occurrence=0, figureKey=session.keys[-1],
                                  reuse=True))
    session.qapp.processEvents()
    assert refused is None
    assert frame.isVisible()
    assert set(session.api.figureframes) == before
