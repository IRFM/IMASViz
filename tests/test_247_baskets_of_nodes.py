# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Baskets of nodes: search the tree by name, keep the pick, put it back.

A basket stores only the identity of a node -- path and occurrence -- and
resolves it against the view's `signalsList` whenever a gesture is made.
That is what makes the tests here possible without a case: a stub view
with four fake leaves answers the search, the duplicate rule and the
resolution exactly as the real one does, and the case fixture at the end
pins the two things a stub cannot: the dock on the frame, and the
save/restore round trip through `QVizSaveSession` / `QVizRestoreSession`.
"""

import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QWidget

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
from imasviz.VizGUI.VizWidgets import QVizBasketPanel as basketUI
from imasviz.VizGUI.VizWidgets.QVizBasketPanel import (
    QVizBasket, QVizBasketEntry, QVizBasketPanel)
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

pytestmark = [pytest.mark.ui]

FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'
THIRD = 'magnetics/bpol_probe(1)/field/data'


class _FakeNode:
    """A leaf as the search answers it: a path, an occurrence, a parametrized path."""

    def __init__(self, path, occurrence, parametrized=None):
        self._path = path
        self._occurrence = occurrence
        self._parametrized = parametrized if parametrized is not None \
            else path.replace('(0)', '[i]').replace('(1)', '[i]')

    def getPath(self):
        return self._path

    def getOccurrence(self):
        return self._occurrence

    def getParametrizedDataPath(self):
        return self._parametrized


class _FakeDataSource:
    def dataKey(self, node):
        return 'fake::' + node.getPath() + '::' + str(node.getOccurrence())


class _FakeView:
    """The view as a basket answers it: signals, selection, a uri."""

    uri = 'imas:hdf5?case=1'

    def __init__(self, nodes):
        self.signalsList = nodes
        self.selectedSignalsDict = {}
        self.dataSource = _FakeDataSource()

    def setCurrentItem(self, item):
        self.current = item

    def scrollToItem(self, item):
        pass


@pytest.fixture
def panel(qapp):
    view = _FakeView([
        _FakeNode(FIRST, 0),
        _FakeNode(SECOND, 0),
        _FakeNode(THIRD, 1),
        _FakeNode('equilibrium/time_slice(0)/profiles_1d/f', 0),
    ])
    parent = QWidget()
    panel = QVizBasketPanel(view, parent)
    # The parent must outlive the fixture's frame, or Qt takes the panel
    # with it: keep it on the panel itself.
    panel._testParent = parent
    return panel


def test_the_search_filters_live_and_excludes_what_the_basket_holds(panel):
    widget = panel.createBasket('probes')
    widget.searchEdit.setText('bpol')
    assert widget.results.count() == 2

    widget.searchEdit.setText('FLUX')
    assert widget.results.count() == 1

    panel.addEntry(widget, QVizBasketEntry(SECOND, 0))
    widget.searchEdit.setText('bpol')
    assert widget.results.count() == 1
    assert widget.results.item(0).data(Qt.UserRole) == QVizBasketEntry(THIRD, 1)


def test_add_refuses_a_duplicate_and_remove_takes_it_out(panel):
    widget = panel.createBasket('probes')
    entry = QVizBasketEntry(FIRST, 0)
    assert panel.addEntry(widget, entry)
    assert not panel.addEntry(widget, entry)
    assert widget.basket.entries == [entry]
    assert panel.removeEntry(widget, entry)
    assert widget.basket.entries == []
    assert not panel.removeEntry(widget, entry)


def test_resolve_node_answers_the_live_node_or_none(panel):
    entry = QVizBasketEntry(SECOND, 0)
    assert panel.resolveNode(entry) is panel.view.signalsList[1]
    assert panel.resolveNode(QVizBasketEntry(SECOND, 7)) is None
    assert panel.resolveNode(QVizBasketEntry('wall/segmentation', 0)) is None


def test_the_panel_hides_when_its_last_basket_goes(panel):
    widget = panel.createBasket('probes')
    assert not panel.isHidden()
    panel.removeBasket(widget)
    assert panel.isHidden()


def test_rename_refuses_a_blank_name_and_keeps_the_old_one(panel, monkeypatch):
    widget = panel.createBasket('probes')

    class Fake:
        instances = []

        def __init__(self, current, parent=None):
            self.statuses = []
            self._asked = 0
            Fake.instances.append(self)

        def exec(self):
            # Accepted once, then cancelled: the blank ask is refused, and
            # the loop asks again before giving up.
            self._asked += 1
            return QDialog.Accepted if self._asked == 1 else QDialog.Rejected

        def name(self):
            return '   '.strip()

        def setStatus(self, text):
            self.statuses.append(text)

    monkeypatch.setattr(basketUI, 'QVizBasketNameDialog', Fake)
    panel.renameBasket(widget)

    assert widget.basket.name == 'probes'
    assert Fake.instances[0].statuses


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


def test_the_dock_is_on_the_frame_and_hidden_until_a_basket_exists(session):
    frame = session['frame']
    assert frame.dockWidget_baskets.isHidden()
    assert frame.basketPanel.view is session['view']

    widget = frame.basketPanel.createBasket('probes')
    assert not frame.basketPanel.isHidden()
    assert frame.basketPanel.basketData() == [('probes', [])]

    frame.basketPanel.removeBasket(widget)
    assert frame.basketPanel.isHidden()


def test_baskets_survive_the_save_and_the_restore(session):
    view = session['view']
    panel = view.parent.basketPanel

    widget = panel.createBasket('probes')
    assert panel.addEntry(widget, QVizBasketEntry(FIRST, 0))
    assert panel.addEntry(widget, QVizBasketEntry(SECOND, 0))

    case = QVizSaveSession(session['api']).caseOf(view)
    assert case.baskets == [QVizSessionBasket(
        'probes', [QVizSessionBasketNode(FIRST, 0),
                   QVizSessionBasketNode(SECOND, 0)])]

    for other in list(panel._baskets):
        panel.removeBasket(other)
    assert panel.basketData() == []

    restored = QVizRestoreSession(session['api']).restoreBaskets(case, view)
    assert restored == 1
    assert panel.basketData() == [('probes', [
        QVizBasketEntry(FIRST, 0), QVizBasketEntry(SECOND, 0)])]
