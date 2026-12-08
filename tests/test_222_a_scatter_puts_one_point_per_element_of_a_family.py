# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A scatter puts one point per element of an array of structures.

The field loop this grew out of (west 65782, « trace les positions des
sondes poloidales ») : the model asked `get_signal` and `plot(mode="single")`
for `magnetics.b_field_pol_probe[i].position.r` and `.z`, element after
element, and got the scalar refusal twenty times -- a refusal that pointed at
the sibling `…/data` the family does not have -- and answered it with a table
of (r, z) it typed by hand. The pair is a point cloud, not a curve: one value
per element, no axis to run along, and the shape that draws it is
`plot(mode="scatter")` -- which the scalar refusal now names, with the filled
siblings, when the tree holds them.

What is pinned here, layer by layer:

* the family resolution -- the concrete (`[3]`), the family (`[i]`) and the
  index-less spellings all name the WHOLE family, sorted by the element
  index, because a scatter plots the family and not the one element its
  caller happened to name; a leaf that is not under one array of structures
  has no elements to put one point per, and is refused by name;
* the refusals of the gesture -- two leaves under different structures, an
  `elements` index past the family -- both before any window is opened;
* the wiring, on the case that holds the family (west 65782, dd 3.42.2,
  110 probes measured 2026-12-08): the cloud draws one point per probe with
  probe 0 first, `elements` bounds it, `into_figure_key` joins it,
  `aspect_locked` holds the geometry, and the scalar refusal on the case
  points at the mode.
"""

import os

import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.tools import (
    missingParameters,
    resolveCall,
    unknownParameters,
)

from conftest import caseOnDisk

SCATTER_CASE_URI = os.environ.get(
    'IMASVIZ_TEST_SCATTER_URI',
    'imas:hdf5?path=/afs/eufus.eu/g2itmdev/user/g2lfleur/public/imasdb/'
    'west/3/65782/0')
SCATTER_CASE_DD_VERSION = os.environ.get(
    'IMASVIZ_TEST_SCATTER_DD_VERSION', '3.42.2')

R_FAMILY = 'magnetics.b_field_pol_probe[i].position.r'
Z_FAMILY = 'magnetics.b_field_pol_probe[i].position.z'
R_CONCRETE = 'magnetics.b_field_pol_probe[1].position.r'
R_INDEXLESS = 'magnetics.b_field_pol_probe.position.r'
FLUX_DATA = 'magnetics.flux_loop[i].flux.data'


# ------------------------------------------------------- the family, on stubs

class StubNode:
    """A tree leaf as the family resolution sees it: the three spellings,
    the occurrence, the availability flag and the unit."""

    def __init__(self, display, data, param, occurrence=0, filled=True,
                 units=None):
        self._display, self._data, self._param = display, data, param
        self._occ = occurrence
        self._filled = filled
        self._units = units

    def getPath(self):
        return self._display

    def getDataName(self):
        return self._data

    def getParametrizedDataPath(self):
        return self._param

    def getOccurrence(self):
        return self._occ

    def hasAvailableData(self):
        return self._filled

    def getUnits(self):
        return self._units

    def getIDSName(self):
        return self._data.split('.', 1)[0]


def probeFamily(count=3):
    """The `b_field_pol_probe` family the field walk asked: `count`
    elements, each holding a `position.r` and a `position.z` leaf, plus one
    `flux_loop` leaf of another structure beside them."""
    nodes = []
    for i in range(count):
        for leaf in ('r', 'z'):
            nodes.append(StubNode(
                'magnetics/b_field_pol_probe(%d)/position/%s' % (i, leaf),
                'magnetics.b_field_pol_probe[%d].position.%s' % (i, leaf),
                'magnetics.b_field_pol_probe[i].position.%s' % leaf,
                units='m'))
    nodes.append(StubNode(
        'magnetics/flux_loop(0)/flux/data',
        'magnetics.flux_loop[0].flux.data',
        FLUX_DATA))
    return nodes


class StubView:
    """A shot view as the family resolution sees it: a list of leaves."""

    def __init__(self, nodes, uri='imas:hdf5?path=/stub/case'):
        self.signalsList = nodes
        self.uri = uri


@pytest.fixture(scope='module')
def core(qapp):
    return McpGuiCore()


def test_every_spelling_names_the_whole_family(core):
    """The concrete, the family and the index-less spellings all answer the
    family, sorted by the element index -- a scatter plots the family, not
    the one element the path happened to name (the silent channel 0 of
    test_216 is the ask here, not the error)."""
    view = StubView(probeFamily())
    for spelling in (R_CONCRETE, R_FAMILY, R_INDEXLESS):
        node, pattern, members = core._scatterFamily(
            view, spelling, 0, 'plot_scatter')
        assert pattern == R_FAMILY
        assert [member.getDataName() for member in members] == [
            'magnetics.b_field_pol_probe[%d].position.r' % i
            for i in range(3)]


def test_a_leaf_outside_one_array_is_refused_by_name(core):
    """A leaf with no array of structures under it has no elements to put
    one point per: refused by name, before any window is opened."""
    view = StubView([StubNode('magnetics.wall', 'magnetics.wall', None)])
    with pytest.raises(ValueError) as refused:
        core._scatterFamily(view, 'magnetics.wall', 0, 'plot_scatter')
    assert 'not a leaf under one array of structures' in str(refused.value)


def test_a_path_the_tree_does_not_hold_is_refused_by_name(core):
    view = StubView(probeFamily())
    with pytest.raises(ValueError) as refused:
        core._scatterFamily(view, 'magnetics.b_field_pol_probe[99].no_such',
                            0, 'plot_scatter')
    assert 'not a leaf of the case' in str(refused.value)


# ------------------------------------------- the gesture's refusals, on stubs

def _stubCore(view):
    core = McpGuiCore()
    core._viewForUri = lambda uri: view
    return core


def test_two_leaves_of_different_structures_are_refused(core):
    """`position.r` against `flux.data`: the pair does not sit under one
    structure, so there is no family to put one point per -- refused by
    naming both, before any window is opened."""
    gesture = _stubCore(StubView(probeFamily()))
    with pytest.raises(ValueError) as refused:
        gesture.plot_scatter('imas:hdf5?path=/stub/case',
                             R_CONCRETE, FLUX_DATA)
    message = str(refused.value)
    assert 'do not sit under the same structure' in message
    assert R_CONCRETE in message and FLUX_DATA in message


def test_an_elements_index_past_the_family_is_refused_by_name(core):
    gesture = _stubCore(StubView(probeFamily()))
    with pytest.raises(ValueError) as refused:
        gesture.plot_scatter('imas:hdf5?path=/stub/case',
                             R_FAMILY, Z_FAMILY, elements=[0, 5])
    message = str(refused.value)
    assert 'outside the family' in message
    assert '5' in message and '3' in message


# --------------------------------------------- the scalar refusal, on stubs

def test_the_scalar_refusal_names_the_scatter_mode_and_the_siblings(core):
    """The refusal the field loop hit twenty times now ends the loop: it
    names the filled siblings under the same element -- the concrete `z`
    path -- and the mode that draws the pair."""
    view = StubView(probeFamily())
    node = view.signalsList[0]
    message = core._scalarRefusal(
        'magnetics.b_field_pol_probe[0].position.r', view, node)
    assert 'plot(mode="scatter"' in message
    assert ('"magnetics.b_field_pol_probe[0].position.z"' in message), \
        'the refusal names the sibling by its concrete path'


def test_the_scalar_refusal_stands_without_a_view(core):
    """The old words stand when there is no tree to ask: a refusal never
    promises a sibling it did not check for."""
    message = core._scalarRefusal('some.scalar')
    assert 'is a scalar' in message
    assert 'scatter' not in message


# --------------------------------------------- the call, on the tool table

def test_the_scatter_call_resolves_to_its_gesture_and_is_measured():
    member, args = resolveCall(
        'plot', {'mode': 'scatter', 'uri': 'imas:hdf5',
                 'x_path': R_FAMILY, 'y_path': Z_FAMILY})
    assert member == 'plot_scatter'
    assert args == {'uri': 'imas:hdf5', 'x_path': R_FAMILY,
                    'y_path': Z_FAMILY}
    assert missingParameters('plot_scatter', {'uri': 'imas:hdf5'}) == \
        ['x_path', 'y_path']
    # `path` is a legal name of every other mode and a stray here: the row
    # is what the call is measured against.
    assert unknownParameters(
        'plot_scatter', {'uri': 'imas:hdf5', 'x_path': R_FAMILY,
                         'y_path': Z_FAMILY, 'path': 'magnetics.x'}) == \
        ['path']


# ------------------------------------------------- the wiring, on the case

@pytest.fixture(scope='module')
def scatter_core(qapp, tmp_path_factory):
    """One self-contained session on the case that holds the family: west
    65782 at dd 3.42.2, `magnetics` loaded -- 110 `b_field_pol_probe`
    elements measured 2026-12-08, each holding `position.r` and
    `position.z`."""
    if not caseOnDisk(SCATTER_CASE_URI):
        pytest.skip('scatter case not reachable: %s' % SCATTER_CASE_URI)
    home = tmp_path_factory.mktemp('scatterHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(SCATTER_CASE_URI, SCATTER_CASE_DD_VERSION)
    session.load_ids(SCATTER_CASE_URI, 'magnetics', 0)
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
def test_the_probe_cloud_draws_one_point_per_probe(scatter_core):
    """The field ask, end to end: the (r, z) pair of the whole family, one
    point per probe, probe 0 first -- the values the case holds for it
    (measured 2026-12-08: r 3.3751 m, z 0.0816 m)."""
    answer = scatter_core.plot_scatter(SCATTER_CASE_URI, R_FAMILY, Z_FAMILY)
    assert answer['points'] == 110
    assert answer['figure'] in scatter_core.api.figureframes
    assert answer['kind'] == 'QVizCurvePlot'
    frame = scatter_core.api.figureframes[answer['figure']]
    items = frame.pgPlotWidget.getPlotItem().listDataItems()
    assert len(items) == 1
    drawn_x, drawn_y = items[0].getData()
    assert drawn_x[0] == pytest.approx(3.3750998973846436, abs=1e-9)
    assert drawn_y[0] == pytest.approx(0.08158300071954727, abs=1e-9)
    plot_item = frame.pgPlotWidget.getPlotItem()
    assert 'position.r' in plot_item.getAxis('bottom').label.toPlainText()
    assert 'position.z' in plot_item.getAxis('left').label.toPlainText()


@pytest.mark.case
@pytest.mark.ui
def test_elements_bound_the_cloud(scatter_core):
    """« étendre l'analyse aux sondes 30-109 »: the family bounded to its
    tail, 80 points and no more."""
    answer = scatter_core.plot_scatter(
        SCATTER_CASE_URI, R_FAMILY, Z_FAMILY,
        elements=list(range(30, 110)))
    assert answer['points'] == 80
    assert answer['elements'] == 80


@pytest.mark.case
@pytest.mark.ui
def test_a_second_scatter_joins_the_open_figure(scatter_core):
    """`into_figure_key` adds the cloud to the window that stands: one
    figure, two point items -- not a second window."""
    first = scatter_core.plot_scatter(SCATTER_CASE_URI, R_FAMILY, Z_FAMILY)
    key = first['figure']
    before = len(scatter_core.api.figureframes)
    second = scatter_core.plot_scatter(
        SCATTER_CASE_URI, R_FAMILY, Z_FAMILY, elements=[0],
        into_figure_key=key)
    assert second['figure'] == key
    assert len(scatter_core.api.figureframes) == before
    frame = scatter_core.api.figureframes[key]
    assert len(frame.pgPlotWidget.getPlotItem().listDataItems()) == 2


@pytest.mark.case
@pytest.mark.ui
def test_aspect_locked_holds_the_geometry(scatter_core):
    """The geometry reading: one metre on x equal to one metre on y, held
    on the figure's view box."""
    answer = scatter_core.plot_scatter(
        SCATTER_CASE_URI, R_FAMILY, Z_FAMILY, aspect_locked=True)
    frame = scatter_core.api.figureframes[answer['figure']]
    assert frame.pgPlotWidget.getViewBox().state['aspectLocked'] == 1


@pytest.mark.case
@pytest.mark.ui
def test_the_scalar_refusal_on_the_case_points_at_the_mode(scatter_core):
    """The refusal the field loop hit, on the case: `get_signal` on
    `position.r` now names the mode and the concrete `position.z` sibling,
    so the loop ends at one call instead of twenty."""
    with pytest.raises(ValueError) as refused:
        scatter_core.get_signal(
            SCATTER_CASE_URI, 'magnetics.b_field_pol_probe[0].position.r')
    message = str(refused.value)
    assert 'plot(mode="scatter"' in message
    assert 'magnetics.b_field_pol_probe[0].position.z' in message