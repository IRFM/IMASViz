# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Baskets of nodes: roots of the tree, entries that stand for real nodes.

A basket stores only the identity of a node -- path and occurrence -- and
resolves it against the view's `signalsList` whenever a gesture is made.
That is what makes most of the tests here possible without a case: a stub
view (a `QTreeWidget` with four fake leaves) answers the anchoring, the
clone, the duplicate rule and the resolution exactly as the real one does,
and the case fixture at the end pins what a stub cannot: the roots in a
real tree, the left click's documentation and preview, and the
save/restore round trip through `QVizSaveSession` / `QVizRestoreSession`.
"""

import os
import sys

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QDialog, QMenu, QTreeWidget, QTreeWidgetItem

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizConfigurations.QVizConfigurationFile import \
    QVizConfigurationFile
from imasviz.VizGUI.VizConfigurations.QVizSessionFile import (
    QVizSessionBasket, QVizSessionBasketNode, QVizSessionCase,
    QVizSessionFile)
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizGUICommands.VizSession.QVizRestoreSession \
    import QVizRestoreSession
from imasviz.VizGUI.VizGUICommands.VizSession.QVizSaveSession \
    import QVizSaveSession
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPreviewPlot import \
    QVizPreviewPlot
from imasviz.VizGUI.VizTreeView import QVizBaskets
from imasviz.VizGUI.VizTreeView.QVizBaskets import (
    QVizBasket, QVizBasketEntry, addEntry, basketData, createBasket,
    matchNodes, removeBasket, removeEntry, renameBasket, resolveNode,
    restoreBaskets)
from imasviz.VizGUI.VizWidgets.VizNodeDocumentation.QVizNodeDocumentationPanel \
    import QVizNodeDocumentationPanel
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

pytestmark = [pytest.mark.ui]

FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'
THIRD = 'magnetics/bpol_probe(1)/field/data'


class _FakeNode:
    """A leaf as the basket answers it: path, occurrence, parametrized path."""

    def __init__(self, path, occurrence, parametrized=None, parameters=None):
        self._path = path
        self._occurrence = occurrence
        self._parametrized = parametrized if parametrized is not None \
            else path.replace('(0)', '[i]').replace('(1)', '[i]') \
                     .replace('(2)', '[i]').replace('(3)', '[i]')
        self._info = {'Path': path, 'occurrence': occurrence,
                      'name': path.rsplit('/', 1)[-1].split('(')[0]}
        self.parametrizedPath = self._parametrized.rsplit('.', 1)[0] \
            if '.' in self._parametrized else None
        self.itime_index = None
        self.aos_parents_count = None
        self.parameters_values = dict(parameters or {})
        self.parameters_max_values = {}
        self.coordinates = []
        self.coordinates_explicitly_time_dependent = {}
        self.default_coordinates = {}
        self.coordinate_alternatives = {}
        self.idsRef = None
        self.dataTreeView = None

    def getPath(self):
        return self._path

    def getOccurrence(self):
        return self._occurrence

    def getParametrizedDataPath(self):
        return self._parametrized

    def getInfoDict(self):
        return self._info


class _FakeDataSource:
    def dataKey(self, node):
        return 'fake::' + node.getPath() + '::' + str(node.getOccurrence())


class _FakeView(QTreeWidget):
    """The view as a basket answers it: a tree, signals, selection, a uri."""

    uri = 'imas:hdf5?case=1'

    def __init__(self, nodes, parent=None):
        super().__init__(parent)
        self.signalsList = nodes
        self.selectedSignalsDict = {}
        self.dataSource = _FakeDataSource()
        self.baskets = []
        # The DTVRoot of the real view: a top-level item the baskets
        # anchor just below.
        self.DTVRoot = QTreeWidgetItem(self, ['IDSs(imas:hdf5?case=1)'])


@pytest.fixture
def view(qapp):
    # The clone styling asks the theme colours, which only exist once
    # the preferences have been built -- as the application does at
    # start-up, and as the case fixture does for its view.
    QVizPreferences().build()
    return _FakeView([
        _FakeNode(FIRST, 0, parameters={'i': 0}),
        _FakeNode(SECOND, 0, parameters={'i': 0}),
        _FakeNode(THIRD, 1, parameters={'i': 1}),
        _FakeNode('equilibrium/time_slice(0)/profiles_1d/f', 0,
                  parameters={'i': 0}),
        # Further instances of tensors already listed: the same offers.
        _FakeNode('magnetics/flux_loop(3)/flux/data', 0, parameters={'i': 3}),
        _FakeNode('magnetics/bpol_probe(2)/field/data', 0, parameters={'i': 2}),
    ])


def test_match_nodes_filters_live_and_excludes_what_the_basket_holds(view):
    nodes = view.signalsList
    assert [node.getPath() for node in matchNodes(nodes, 'bpol')] == \
        [SECOND, THIRD]
    assert [node.getPath() for node in matchNodes(nodes, 'FLUX')] == [FIRST]
    assert matchNodes(nodes, '  ') == []
    assert matchNodes(nodes, 'flux_loop[i]') == [nodes[0]]
    # One row per tensor: flux_loop(3) is flux_loop(0)'s tensor.
    assert [node.getPath() for node in matchNodes(nodes, 'flux_loop')] == [FIRST]
    assert [node.getPath() for node in
            matchNodes(nodes, 'bpol', exclude=[QVizBasketEntry(SECOND, 0)])] \
        == [THIRD]
    # Excluding one instance excludes its whole tensor.
    assert [node.getPath() for node in
            matchNodes(nodes, 'flux_loop',
                       exclude=[QVizBasketEntry(
                           'magnetics/flux_loop(3)/flux/data', 0)])] == []


def test_create_basket_anchors_below_the_dtv_root(view):
    first = createBasket(view, 'probes')
    second = createBasket(view, 'fields')

    assert view.topLevelItem(0) is view.DTVRoot
    assert view.topLevelItem(1) is first.root
    assert view.topLevelItem(2) is second.root
    assert first.root.parent() is None
    assert first.root.dataTreeView is view
    assert view.baskets == [first, second]


def test_add_entry_draws_a_clone_and_refuses_duplicates_and_unknown(view):
    basket = createBasket(view, 'probes')
    # The instance that names the entry does not matter: flux_loop(3)
    # is flux_loop(0)'s tensor, and the clone stands for it at zero.
    entry = QVizBasketEntry('magnetics/flux_loop(3)/flux/data', 0)
    assert addEntry(view, basket, entry)
    assert not addEntry(view, basket, QVizBasketEntry(FIRST, 0))
    assert not addEntry(view, basket, QVizBasketEntry(SECOND, 7))
    assert basket.entries == [entry]
    assert basket.root.childCount() == 1

    clone = basket.root.child(0)
    assert clone.basketEntry == entry
    assert clone.basketRoot is basket.root
    assert clone.getPath() == FIRST
    assert clone.parameters_values == {'i': 0}
    assert clone.text(0) == 'magnetics/flux_loop[i]/flux/data'


def test_zeroed_node_takes_every_index_to_zero(view):
    node = _FakeNode('calorimetry/group(2)/component(3)/power', 0,
                     parametrized='calorimetry.group[i].component[j].power',
                     parameters={'i': 2, 'j': 3})
    zeroed = QVizBaskets.zeroedNode(node)

    assert zeroed is not node
    assert zeroed.getPath() == 'calorimetry/group(0)/component(0)/power'
    assert zeroed.parameters_values == {'i': 0, 'j': 0}
    assert zeroed.getParametrizedDataPath() == node.getParametrizedDataPath()
    assert node.getPath() == 'calorimetry/group(2)/component(3)/power'
    assert node.parameters_values == {'i': 2, 'j': 3}


def test_remove_entry_takes_the_clone_out(view):
    basket = createBasket(view, 'probes')
    entry = QVizBasketEntry(SECOND, 0)
    assert addEntry(view, basket, entry)
    assert basket.root.childCount() == 1
    assert removeEntry(view, basket, entry)
    assert basket.entries == []
    assert basket.root.childCount() == 0
    assert not removeEntry(view, basket, entry)


def test_resolve_node_answers_the_live_node_or_none(view):
    assert resolveNode(view, QVizBasketEntry(SECOND, 0)) \
        is view.signalsList[1]
    # Any instance of the tensor resolves to its first instance.
    assert resolveNode(view, QVizBasketEntry(
        'magnetics/flux_loop(3)/flux/data', 0)) is view.signalsList[0]
    assert resolveNode(view, QVizBasketEntry(SECOND, 7)) is None
    assert resolveNode(view, QVizBasketEntry('wall/segmentation', 0)) is None


def test_rename_refuses_a_blank_name_and_keeps_the_old_one(view, monkeypatch):
    basket = createBasket(view, 'probes')

    class Fake:
        instances = []

        def __init__(self, current, parent=None):
            self.statuses = []
            self._asked = 0
            Fake.instances.append(self)

        def exec(self):
            self._asked += 1
            return QDialog.Accepted if self._asked == 1 else QDialog.Rejected

        def name(self):
            return '   '.strip()

        def setStatus(self, text):
            self.statuses.append(text)

    monkeypatch.setattr(QVizBaskets, 'QVizBasketNameDialog', Fake)
    renameBasket(view, basket)

    assert basket.name == 'probes'
    assert Fake.instances[0].statuses


def test_the_search_dialog_filters_live_and_takes_matches_in(view):
    basket = createBasket(view, 'probes')
    dialog = QVizBaskets.QVizBasketSearchDialog(view, basket, view)
    dialog.searchEdit.setText('bpol')
    assert dialog.results.count() == 2
    dialog.searchEdit.setText('flux_loop')
    assert dialog.results.count() == 1

    dialog.searchEdit.setText('bpol')
    dialog.addFromResults(dialog.results.item(0))
    assert basket.entries == [QVizBasketEntry(SECOND, 0)]

    dialog.searchEdit.setText('bpol')
    assert dialog.results.count() == 1
    assert dialog.results.item(0).data(Qt.UserRole) == \
        QVizBasketEntry(THIRD, 1)


def test_entry_right_click_asks_the_menu_of_the_real_node_plus_remove(
        view, monkeypatch):
    basket = createBasket(view, 'probes')
    entry = QVizBasketEntry(FIRST, 0)
    assert addEntry(view, basket, entry)
    clone = basket.root.child(0)

    calls = []

    class FakeHandler:
        def execute(self, node, dataTreeView, onMenuBuilt=None):
            calls.append((node, dataTreeView, onMenuBuilt))

    import imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizHandleRightClick  # noqa: F401
    handlerModule = sys.modules[
        'imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizHandleRightClick']
    monkeypatch.setattr(handlerModule, 'QVizHandleRightClick', FakeHandler)

    explored = []

    class FakeHandling:
        def __init__(self, dataTreeView=None, treeNode=None):
            self.dataTreeView = dataTreeView
            self.treeNode = treeNode

        def menuExploreThisTensor(self, menu):
            explored.append((self.dataTreeView, self.treeNode, menu))

    import imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizSignalHandling  # noqa: F401
    handlingModule = sys.modules[
        'imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizSignalHandling']
    monkeypatch.setattr(handlingModule, 'QVizSignalHandling', FakeHandling)

    QVizBaskets.entryContextMenu(view, clone, QPoint(0, 0))

    assert len(calls) == 1
    node, askedView, onMenuBuilt = calls[0]
    # The menu is built from the tensor at zero, not from the instance
    # the tree happens to stand on.
    assert node is not view.signalsList[0]
    assert node.getPath() == FIRST
    assert node.parameters_values == {'i': 0}
    assert askedView is view
    menu = QMenu(view)
    onMenuBuilt(menu)
    assert explored == [(view, node, menu)]
    assert menu.actions()[-1].text() == 'Remove from basket'
    menu.actions()[-1].trigger()
    assert basket.entries == []
    assert basket.root.childCount() == 0


def test_entry_right_click_on_an_unresolved_node_opens_no_menu(
        view, monkeypatch):
    basket = createBasket(view, 'probes')
    entry = QVizBasketEntry(FIRST, 0)
    assert addEntry(view, basket, entry)
    clone = basket.root.child(0)
    # Every instance of the tensor: one remaining instance still
    # resolves, which is the point of resolving by tensor.
    view.signalsList[:] = [
        node for node in view.signalsList
        if not node.getPath().startswith('magnetics/flux_loop(')]

    calls = []

    class FakeHandler:
        def execute(self, node, dataTreeView, onMenuBuilt=None):
            calls.append(node)

    import imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizHandleRightClick  # noqa: F401
    handlerModule = sys.modules[
        'imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizHandleRightClick']
    monkeypatch.setattr(handlerModule, 'QVizHandleRightClick', FakeHandler)

    QVizBaskets.entryContextMenu(view, clone, QPoint(0, 0))
    assert calls == []


def test_root_right_click_offers_add_rename_remove(view, monkeypatch):
    basket = createBasket(view, 'probes')
    captured = []

    class CapturingMenu(QMenu):
        def exec(self, pos=None):
            captured.append(self)
            return 0

    monkeypatch.setattr(QVizBaskets, 'QMenu', CapturingMenu)
    QVizBaskets.rootContextMenu(view, basket.root, QPoint(0, 0))

    assert [action.text() for action in captured[0].actions()] == \
        ['Add node…', 'Rename…', 'Remove basket']
    captured[0].actions()[-1].trigger()
    assert view.baskets == []
    assert view.topLevelItemCount() == 1


def test_restore_baskets_keeps_the_basket_when_an_entry_is_missing(view):
    restored = restoreBaskets(view, [
        ('probes', [QVizBasketEntry(FIRST, 0),
                    QVizBasketEntry('wall/segmentation', 0),
                    QVizBasketEntry(SECOND, 0)])])
    assert restored == 1
    assert basketData(view) == [('probes', [QVizBasketEntry(FIRST, 0),
                                            QVizBasketEntry(SECOND, 0)])]


# -------------------------------------------------------------- the session file

@pytest.fixture(autouse=True)
def configurationFolder(tmp_path, monkeypatch):
    """Keep the session inside the test, and out of the real ~/.imasviz."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


def _path(name):
    return os.path.join(QVizConfigurationFile.directory(), name)


def _write(name, body):
    path = _path(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as handle:
        handle.write(body)
    return path


def test_baskets_come_back_through_the_file():
    """One `<Basket>` per basket, one `<Node>` per entry, in the order held."""
    written = QVizSessionFile(
        cases=[QVizSessionCase(
            uri='imas:hdf5?case=1', dd_version=None, label=None, loads=[],
            expanded=[], selection=[], pluginWindows=[], baskets=[
                QVizSessionBasket('probes', [
                    QVizSessionBasketNode(FIRST, 0),
                    QVizSessionBasketNode(THIRD, 1)]),
                QVizSessionBasket('empty', [])])],
        figures=[]).write(QVizSessionFile.named('baskets'))
    read = QVizSessionFile.read(written)

    assert read.cases[0].baskets == [
        QVizSessionBasket('probes', [QVizSessionBasketNode(FIRST, 0),
                                     QVizSessionBasketNode(THIRD, 1)]),
        QVizSessionBasket('empty', [])]
    assert 'version="8"' in open(written).read()


def test_a_case_with_no_basket_writes_no_basket_element():
    written = QVizSessionFile(
        cases=[QVizSessionCase(uri='imas:hdf5?case=1', dd_version=None,
                               label=None, loads=[], expanded=[],
                               selection=[], pluginWindows=[])],
        figures=[]).write(QVizSessionFile.named('plain'))
    assert '<Basket' not in open(written).read()
    assert QVizSessionFile.read(written).cases[0].baskets == []


@pytest.mark.parametrize('body,expected', [
    ('<Basket/>', 'naming no name'),
    ('<Basket name="  "/>', 'naming no name'),
    ('<Basket name="x"><Node path="a/b"/></Basket>', 'naming no occurrence'),
    ('<Basket name="x"><Node path="a/b" occurrence="0"/>'
     '<Other/></Basket>', 'Node'),
])
def test_a_basket_that_cannot_be_put_back_is_refused_at_the_file(
        body, expected):
    path = _write('basket.vsess',
                  '<IMASVizSession version="8"><Case uri="x">%s</Case>'
                  '</IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)
    assert 'basket.vsess' in str(raised.value)


def test_a_version_7_file_still_reads_with_no_basket():
    """A file written before version 8 names no basket: the same answer as none."""
    path = _write('old.vsess',
                  '<IMASVizSession version="7"><Case uri="x"/></IMASVizSession>')

    assert QVizSessionFile.read(path).cases[0].baskets == []


# ----------------------------------------------------------------- on the case

@pytest.fixture(scope='module')
def session(qapp):
    """One shot view of the reference case, with `magnetics` loaded in it."""
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')

    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName='magnetics',
                       occurrence=0, asynch=False).execute()
    return {'view': view, 'api': api, 'frame': frame}


def _realNode(view, path, occurrence):
    return next(node for node in view.signalsList
                if node.getPath() == path
                and node.getOccurrence() == occurrence)


def test_basket_roots_live_in_the_tree_below_the_dtv_root(session):
    view = session['view']
    basket = createBasket(view, 'probes')
    assert view.topLevelItem(0).text(0).startswith('IDSs(')
    assert view.topLevelItem(1) is basket.root
    assert basket.root.parent() is None
    assert addEntry(view, basket, QVizBasketEntry(FIRST, 0))
    clone = basket.root.child(0)
    assert clone.basketEntry == QVizBasketEntry(FIRST, 0)
    assert clone.getPath() == FIRST
    assert clone.getParametrizedDataPath() == \
        _realNode(view, FIRST, 0).getParametrizedDataPath()


def test_left_click_on_a_basket_entry_shows_the_tensor_at_zero(
        session, monkeypatch):
    view = session['view']
    instance = next(
        (node for node in view.signalsList
         if node.getPath() == 'magnetics/flux_loop(3)/flux/data'
         and node.getOccurrence() == 0), None)
    if instance is None:
        pytest.skip('flux_loop(3) is not in this case')
    basket = createBasket(view, 'probes')
    assert addEntry(view, basket,
                    QVizBasketEntry('magnetics/flux_loop(3)/flux/data', 0))
    clone = basket.root.child(0)

    documented, previewed = [], []
    originalShow = QVizNodeDocumentationPanel.showNode
    monkeypatch.setattr(
        QVizNodeDocumentationPanel, 'showNode',
        lambda self, node: (documented.append(node), originalShow(self, node))[1])
    monkeypatch.setattr(QVizPreviewPlot, 'showNode',
                        lambda self, node: previewed.append(node))

    view.onLeftClickItem(clone, 0)

    assert view.selectedItem is clone
    assert view.selectedSignalsDict == {}
    # Documentation and preview both read the tensor at zero, not the
    # instance that named the entry.
    assert len(documented) == 1 and len(previewed) == 1
    assert previewed[0] is documented[0]
    assert documented[0] is not instance
    assert documented[0].getPath() == FIRST
    assert documented[0].parameters_values
    assert all(value == 0 for value in documented[0].parameters_values.values())
    assert view.ndw.displayedRows()[0].startswith('Node: ')


def test_baskets_survive_the_save_and_the_restore(session):
    view = session['view']
    # The view is shared by the module's tests: start from no basket,
    # so the save below answers for the basket this test made alone.
    for other in list(view.baskets):
        removeBasket(view, other)
    basket = createBasket(view, 'probes')
    assert addEntry(view, basket, QVizBasketEntry(FIRST, 0))
    assert addEntry(view, basket, QVizBasketEntry(SECOND, 0))
    # Another instance of the same tensor is the same entry.
    assert not addEntry(view, basket,
                        QVizBasketEntry('magnetics/flux_loop(3)/flux/data', 0))

    case = QVizSaveSession(session['api']).caseOf(view)
    assert case.baskets == [QVizSessionBasket(
        'probes', [QVizSessionBasketNode(FIRST, 0),
                   QVizSessionBasketNode(SECOND, 0)])]

    for other in list(view.baskets):
        removeBasket(view, other)
    assert basketData(view) == []

    restored = QVizRestoreSession(session['api']).restoreBaskets(case, view)
    assert restored == 1
    assert basketData(view) == [('probes', [
        QVizBasketEntry(FIRST, 0), QVizBasketEntry(SECOND, 0)])]


def test_on_new_basket_creates_a_tree_root(session, monkeypatch):
    class FakeDialog:
        def __init__(self, current, parent=None):
            self._current = current

        def exec(self):
            return QDialog.Accepted

        def name(self):
            return 'from menu'

    monkeypatch.setattr(QVizBaskets, 'QVizBasketNameDialog', FakeDialog)
    basket = session['frame'].onNewBasket()

    assert basket.name == 'from menu'
    assert basket.root is session['view'].topLevelItem(
        1 + len(session['view'].baskets) - 1)
