# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The substitutes a coordinate may be switched to, harvested at read time.

IMAS-Python has no `alternatives` property: a coordinate declared `a OR b`
carries its substitutes in `IDSCoordinate.references`, and a coordinate
node's substitutes live in `IDSMetadata.alternative_coordinates` -- an
attribute that only exists from DD 4.0.0. The 3.35.0 dictionary the
reference case was written with declares neither, yet the grid-mates of
`profiles_1d/grid/rho_tor_norm` are plainly there to be read against:
the other one-dimensional numbers of the same structure, indexed by the
coordinate itself or by the anonymous `1...N`. The inference reproduces
exactly the list the 4.0.0 dictionary declares for the same node, so one
harvest serves both dictionaries.

The walk writes the substitutes on the shadow tree as
`coordinateN_alternatives`, the builder carries them onto the tree node,
and the right click of the leaf offers them -- but only once the case
holds values for the substitute at this node's position.
"""

import xml.etree.ElementTree as ET

import pytest

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip

from imasviz.VizDataAccess.QVizAccessLayerHLI import IDSDataType
from imasviz.VizDataAccess.QVizIDSViewParser import (dataTypeName,
                                                     gridAlternatives,
                                                     QVizIDSViewParser)
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizSignalHandling import (
    QVizSignalHandling)
from imasviz.VizGUI.VizTreeView.QVizDataTreeViewBuilder import (
    QVizDataTreeViewBuilder)
from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode


# ---------------------------------------------------------------------------
# The harvest, on stubs shaped like the 3.35.0 `grid/` structure.
# ---------------------------------------------------------------------------

class FakeCoord:
    def __init__(self, spec):
        self._spec = spec

    def __str__(self):
        return self._spec


class FakeMeta:
    """Enough of IDSMetadata for `gridAlternatives`: name, type, rank, coord."""

    def __init__(self, name, data_type, ndim, coord=None, alternatives=()):
        self.name = name
        self.data_type = data_type
        self.ndim = ndim
        self.coordinates = [FakeCoord(coord)] if coord is not None else []
        self.alternative_coordinates = list(alternatives)
        self._children = []

    def __iter__(self):
        return iter(self._children)


EFFECTIVE = 'profiles_1d(itime)/grid/rho_tor_norm'


def gridTree():
    grid = FakeMeta('grid', IDSDataType.STRUCTURE, 0)
    grid._children = [
        FakeMeta('rho_tor_norm', IDSDataType.FLT, 1, coord='1...N'),
        FakeMeta('rho_tor_norm_error_upper', IDSDataType.FLT, 1, coord='1...N'),
        FakeMeta('rho_tor', IDSDataType.FLT, 1, coord=EFFECTIVE),
        FakeMeta('psi', IDSDataType.FLT, 1, coord=EFFECTIVE),
        FakeMeta('psi_magnetic_axis', IDSDataType.FLT, 0, coord=None),
        FakeMeta('time', IDSDataType.FLT, 1, coord='time'),
    ]
    root = FakeMeta('core_profiles', IDSDataType.STRUCTURE, 0)
    profiles = FakeMeta('profiles_1d', IDSDataType.STRUCT_ARRAY, 0)
    root._children = [profiles]
    profiles._children = [grid]
    return root, grid


def test_the_grid_mates_are_the_alternatives_on_an_undeclared_dictionary():
    root, grid = gridTree()
    assert gridAlternatives(EFFECTIVE, grid._children[0], root) == [
        'profiles_1d(itime)/grid/rho_tor',
        'profiles_1d(itime)/grid/psi']


def test_declared_alternatives_come_first_and_grid_mates_do_not_duplicate():
    root, grid = gridTree()
    grid._children[0].alternative_coordinates = [
        'profiles_1d(itime)/grid/rho_tor',
        'profiles_1d(itime)/grid/psi',
        'profiles_1d(itime)/grid/volume']
    assert gridAlternatives(EFFECTIVE, grid._children[0], root) == [
        'profiles_1d(itime)/grid/rho_tor',
        'profiles_1d(itime)/grid/psi',
        'profiles_1d(itime)/grid/volume']


def test_an_unbounded_coordinate_and_an_unknown_one_have_no_alternatives():
    root, grid = gridTree()
    assert gridAlternatives('1...N', None, root) == []
    assert gridAlternatives('profiles_1d(itime)/grid/nope', None, root) == []


# ---------------------------------------------------------------------------
# The walk: an `OR` declaration is spelled by its first reference, and the
# rest are the alternatives. `buildLeaf` on real dictionary metadata.
# ---------------------------------------------------------------------------

def buildLeafOnMetadata(childMeta, pathText):
    import imas
    from PySide6.QtCore import QThread

    parser = QVizIDSViewParser.__new__(QVizIDSViewParser)
    QThread.__init__(parser)
    parser.metadataDescents = 0
    parser.indexStack = [0, 0]
    parser.maxStack = [1, 1]
    parser._structureCoordinates = []
    parser._coordinateMetaData = {}
    parser._coordinateAlternatives = {}
    parser.rootMetaData = imas.IDSFactory().distributions().metadata
    parser.sliceSelection = None
    parser.ggd_warning_done = 0
    parent = ET.Element('root')
    parser.buildLeaf(parent, childMeta, None, pathText,
                     2, dataTypeName(childMeta))
    return parent[0]


def test_an_or_coordinate_is_spelled_by_its_first_reference():
    import imas
    density = imas.IDSFactory().distributions().metadata[
        'distribution/profiles_2d/density']
    element = buildLeafOnMetadata(density, 'distribution.profiles_2d[i]')

    assert element.get('coordinate1') == \
        'distribution(i1)/profiles_2d(itime)/grid/r'
    assert element.get('coordinate2') == \
        'distribution(i1)/profiles_2d(itime)/grid/z'
    assert 'distribution(i1)/profiles_2d(itime)/grid/rho_tor_norm' in \
        element.get('coordinate1_alternatives').split('|')
    assert 'distribution(i1)/profiles_2d(itime)/grid/theta_geometric' in \
        element.get('coordinate2_alternatives').split('|')
    # The current coordinate is never offered as its own substitute.
    assert 'distribution(i1)/profiles_2d(itime)/grid/r' not in \
        element.get('coordinate1_alternatives').split('|')


# ---------------------------------------------------------------------------
# The builder carries the substitutes onto the node.
# ---------------------------------------------------------------------------

def buildNodeWithAlternatives():
    element = ET.Element('pressure_thermal')
    element.text = 'core_profiles.profiles_1d[i].pressure_thermal'
    element.set('coordinate1', 'profiles_1d(itime)/grid/rho_tor_norm')
    element.set('coordinate1_alternatives',
                'profiles_1d(itime)/grid/rho_tor|'
                'profiles_1d(itime)/grid/psi')
    element.set('parametrizedPath', 'core_profiles.profiles_1d[i].pressure_thermal')
    element.set('itime_index', '0')
    element.set('aos_parents_count', '1')
    element.set('i', '0')
    element.set('max_i', '1')
    nameChild = ET.SubElement(element, 'name')
    nameChild.text = 'pressure_thermal'
    itemDataDict = {'IDSName': 'core_profiles', 'occurrence': 0,
                    'Tag': 'pressure_thermal', 'isSignal': 0,
                    'isIDSRoot': 0, 'isSelected': 0,
                    'dataName': 'pressure_thermal'}
    _, extraAttributes = QVizDataTreeViewBuilder().buildNamedDataElement(
        element.text, element, itemDataDict, 'core_profiles', 0)
    return QVizTreeNode(None, ['pressure_thermal'], itemDataDict,
                        extraAttributes)


def test_the_builder_puts_the_alternatives_on_the_node_in_dot_spelling():
    node = buildNodeWithAlternatives()
    assert node.getCoordinate(1) == 'profiles_1d(itime).grid.rho_tor_norm'
    assert node.getCoordinateAlternatives(1) == [
        'profiles_1d(itime).grid.rho_tor',
        'profiles_1d(itime).grid.psi']
    assert node.getCoordinateAlternatives(2) == []


def test_a_node_without_alternatives_answers_none():
    node = QVizTreeNode(None, ['leaf'], {'IDSName': 'core_profiles',
                                         'occurrence': 0, 'Tag': 'leaf'})
    assert node.getCoordinateAlternatives(1) == []


def test_evaluate_path_spells_out_integer_aos_indices():
    """The runtime check for a substitute ran into `evaluatePath` with
    integer indices and crashed spelling them into a path.

    The walk writes the indices as the text of the shadow tree, but
    other producers of a node -- a basket representative, a hand-built
    node -- hold them as integers. `evaluatePath` spells every path
    out, so it normalises the values to text itself: a node whose
    `parameters_values` are integers must answer the same paths as
    one whose are strings.
    """
    node = buildNodeWithAlternatives()
    node.parameters_values = {'i': 0}
    node.parametrizedPath = 'core_profiles.profiles_1d[i]'
    node.getName = lambda: 'pressure_thermal'
    assert node.evaluatePath('profiles_1d(itime).grid.psi') == \
        'profiles_1d[itime].grid.psi'
    assert node.evaluatePath('core_profiles.profiles_1d[i].grid.psi') == \
        'core_profiles.profiles_1d[0].grid.psi'
    assert node.evaluateDataPath() == \
        'core_profiles.profiles_1d[0].pressure_thermal'


def test_set_coordinate1_applies_on_a_node_with_integer_indices(qtbot):
    """The reported failure, end to end: `core_profiles.profiles_1d[i].
    electrons.density` picking `psi` crashed in `_coordinateValuesOf`
    because `evaluatePath` concatenated an integer index onto a string.
    With integer indices, the substitute is checked and applied."""
    node = buildNodeWithAlternatives()
    node.parameters_values = {'i': 0}
    node.resolvePath = lambda path: [0.1, 0.2, 0.3]
    node.getName = lambda: 'pressure_thermal'
    # Record the application the way the StubNode tests do: on the
    # node, not on a list the real node's setCoordinate does not keep.
    applied = []
    node.setCoordinate = lambda number, value: applied.append((number, value))
    handling = makeHandling(node)
    handling.setCoordinate1('profiles_1d(itime).grid.psi')
    assert applied == [(1, 'profiles_1d(itime).grid.psi')]
    assert handling.previews == [True]


# ---------------------------------------------------------------------------
# The runtime menu: default, substitutes, `1..N` -- and a substitute is
# applied only once the case holds values for it.
# ---------------------------------------------------------------------------

class StubNode:
    """Enough of QVizTreeNode for the coordinate menu."""

    def __init__(self, values=None, unreadable=()):
        self.default_coordinates = {0: 'profiles_1d(itime).grid.rho_tor_norm'}
        self.alternatives = ['profiles_1d(itime).grid.rho_tor',
                             'profiles_1d(itime).grid.psi']
        self.values = values or {}
        self.unreadable = set(unreadable)
        self.applied = []

    def getCoordinateAlternatives(self, coordinateNumber):
        return list(self.alternatives)

    def evaluatePath(self, path):
        return path.replace('(', '[').replace(')', ']')

    def time_dependent(self, path):
        return 'itime' in path

    def timeValue(self):
        return 0

    def getIDSName(self):
        return 'core_profiles'

    def resolvePath(self, path):
        if path in self.unreadable:
            raise ValueError('Cannot read %s: not a node of the dictionary.'
                             % path)
        return self.values[path]

    def setCoordinate(self, coordinateNumber, value):
        self.applied.append((coordinateNumber, value))

    def setDefaultCoordinate(self, coordinateNumber):
        self.applied.append((coordinateNumber, 'DEFAULT'))


class StubView:
    uri = 'imas:hdf5?path=/nowhere/54924/0'


def makeHandling(node):
    from PySide6.QtCore import QObject

    handling = QVizSignalHandling.__new__(QVizSignalHandling)
    QObject.__init__(handling)
    handling.treeNode = node
    handling.dataTreeView = StubView()
    handling.signalNodeName = 'pressure_thermal'
    from PySide6.QtWidgets import QMenu
    handling.contextMenu = QMenu()
    handling.previews = []
    handling.plotPreviewSignalCommand = lambda: handling.previews.append(True)
    return handling


def menuLabels(handling):
    return [action.text()
            for action in handling.menuSetCoordinate1DNode().actions()]


def test_the_menu_offers_default_substitutes_and_index_axis(qtbot):
    handling = makeHandling(StubNode())
    assert menuLabels(handling) == [
        'profiles_1d(itime).grid.rho_tor_norm',
        'profiles_1d(itime).grid.rho_tor',
        'profiles_1d(itime).grid.psi',
        '1..N']


def test_a_filled_substitute_is_applied_and_the_preview_redrawn(qtbot):
    node = StubNode(values={
        'core_profiles.profiles_1d[0].grid.rho_tor': [0.1, 0.2]})
    handling = makeHandling(node)
    handling.setCoordinate1('profiles_1d(itime).grid.rho_tor')
    assert node.applied == [(1, 'profiles_1d(itime).grid.rho_tor')]
    assert handling.previews == [True]


def test_an_empty_substitute_is_refused_by_name_and_not_applied(qtbot, caplog):
    node = StubNode(values={'core_profiles.profiles_1d[0].grid.rho_tor': []})
    handling = makeHandling(node)
    with caplog.at_level('ERROR', logger=StubView.uri):
        handling.setCoordinate1('profiles_1d(itime).grid.rho_tor')
    assert node.applied == []
    assert handling.previews == []
    assert 'Cannot set coordinate1 of pressure_thermal to ' \
           'profiles_1d(itime).grid.rho_tor' in caplog.text
    assert 'holds no value' in caplog.text


def test_an_unreadable_substitute_is_refused_by_name_and_not_applied(qtbot,
                                                                     caplog):
    node = StubNode(unreadable={
        'core_profiles.profiles_1d[0].grid.psi'})
    handling = makeHandling(node)
    with caplog.at_level('ERROR', logger=StubView.uri):
        handling.setCoordinate1('profiles_1d(itime).grid.psi')
    assert node.applied == []
    assert 'Cannot set coordinate1 of pressure_thermal to ' \
           'profiles_1d(itime).grid.psi' in caplog.text
    assert 'the case does not hold it at this position' in caplog.text


def test_the_index_axis_needs_no_value_check(qtbot):
    node = StubNode()
    handling = makeHandling(node)
    handling.setCoordinate1('1..N')
    assert node.applied == [(1, '1..N')]
    assert handling.previews == [True]


# ---------------------------------------------------------------------------
# On the reference case: the walk harvests the grid-mates of rho_tor_norm
# for a profiles_1d leaf, and a grid leaf is never offered itself.
# ---------------------------------------------------------------------------

@pytest.fixture
def dataSource(qapp):
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('reference case not reachable')
    from imasviz.VizDataSource.QVizIMASDataSource import QVizIMASDataSource
    source = QVizIMASDataSource('west 54924', uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    return source


def parsedElement(dataSource, idsName, elementText):
    from imasviz.VizDataAccess.QVizIDSViewParser import QVizIDSViewParser
    from imasviz.VizUtils import QVizPreferences
    from support.fakes import FakeTreeView

    QVizPreferences.Ignore_GGD = 1
    parser = QVizIDSViewParser(dataSource.uri, FakeTreeView(dataSource.uri),
                               idsName, 0, None, False)
    parser.dataSource = dataSource
    root, _ = parser.loadIDS(idsName, 0)
    for element in root.iter():
        if element.text == elementText:
            return element
    raise AssertionError('no element %r in the %s shadow tree'
                         % (elementText, idsName))


@pytest.mark.case
def test_a_profiles_1d_leaf_carries_its_grid_mates(dataSource):
    element = parsedElement(
        dataSource, 'core_profiles',
        'core_profiles.profiles_1d[i].pressure_thermal')
    assert element.get('coordinate1') == \
        'profiles_1d(itime)/grid/rho_tor_norm'
    alternatives = element.get('coordinate1_alternatives').split('|')
    assert 'profiles_1d(itime)/grid/rho_tor' in alternatives
    assert 'profiles_1d(itime)/grid/psi' in alternatives
    assert 'profiles_1d(itime)/grid/rho_tor_norm' not in alternatives


@pytest.mark.case
def test_a_grid_leaf_is_not_offered_itself(dataSource):
    element = parsedElement(
        dataSource, 'core_profiles', 'core_profiles.profiles_1d[i].grid.rho_tor')
    alternatives = element.get('coordinate1_alternatives').split('|')
    assert 'profiles_1d(itime)/grid/rho_tor' not in alternatives
    assert 'profiles_1d(itime)/grid/psi' in alternatives
