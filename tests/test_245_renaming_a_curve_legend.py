# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Renaming the legend of a curve, and putting the name back from a session.

A legend's text is spelled from the path the curve was read from, and
re-spelled every time a slider re-reads the curve (`QVizCurvePlot.labelOf`,
`QVizPanel.sayWhereItStands`). A name a hand gives it therefore has to be
kept on the trace or the panel -- the same shape of state as the affine a
hand lays on its values -- or the next re-read writes the derived label
over it. `test_181` pins the affine through a session; this file pins the
name the same way, and the *Rename curve* sub-menu that asks for it.
"""

import os

import pytest
from PySide6.QtWidgets import QDialog, QWidget

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizConfigurations.QVizConfigurationFile import \
    QVizConfigurationFile
from imasviz.VizGUI.VizConfigurations.QVizSessionFile import (
    QVizSessionFigure, QVizSessionFile, QVizSessionLegendName,
    QVizSessionQuantity, CURVE)
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
    import QVizPlotOneNode
from imasviz.VizGUI.VizPlot import QVizLegendUI as legendUI
from imasviz.VizGUI.VizPlot.QVizLegendName import (replayLegendNames,
                                                   touchedLegendNames)
from imasviz.VizGUI.VizPlot.QVizLegendUI import QVizRenameDialog
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

IDS_NAME = 'magnetics'
OCCURRENCE = 0
FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'
URI = 'imas:hdf5?case=1'

pytestmark = [pytest.mark.ui]


def test_the_rename_dialogue_opens_wide_enough_for_a_path(qapp):
    """The dialog is prefilled with a path as often as with a word, so it
    opens at least 480 px wide and the field takes the row's spare width."""
    parent = QWidget()
    dialog = QVizRenameDialog('magnetics/flux_loop[3]/flux/data', parent)

    assert dialog.minimumWidth() == 480
    assert not dialog.maximumSize().isValid() or dialog.maximumWidth() > 480
    dialog.show()
    qapp.processEvents()
    assert dialog.width() >= 480
    assert dialog.lineEdit.width() > dialog.lineEdit.minimumWidth()


# ------------------------------------------------------------------ the menu

def fakeRenameDialog(monkeypatch, name, answers):
    """Stand in for QVizRenameDialog: answers `name`, execs per `answers`.

    Every instance is kept on `Fake.instances`, so a test can read what
    `setStatus` was told.
    """
    class Fake:
        instances = []

        def __init__(self, current, parent=None):
            self.current = current
            self.statuses = []
            Fake.instances.append(self)

        def exec(self):
            return answers.pop(0) if answers else QDialog.Rejected

        def name(self):
            return name

        def setStatus(self, text):
            self.statuses.append(text)

    monkeypatch.setattr(legendUI, 'QVizRenameDialog', Fake)
    return Fake


def submenusOf(menu):
    """The sub-menus of `menu`, in the order the actions hang them."""
    return [action.menu() for action in menu.actions()
            if action.menu() is not None]


def actionOf(menu, label):
    return [action for action in menu.actions() if action.text() == label][0]


# ----------------------------------------------------------------- on the figure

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
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()
    return {'view': view, 'api': api,
            'nodes': {node.getPath(): node for node in view.signalsList}}


def figureOf(session, paths=()):
    """A curve figure holding `paths`, drawn the way the shot view draws them."""
    frame = None
    for path in paths:
        frame = QVizPlotOneNode(dataTreeView=session['view'],
                                treeNode=session['nodes'][path],
                                intoFigureKey=None if frame is None
                                else frame.figureKey,
                                alongTime=True).execute()
        assert type(frame) is QVizCurvePlot
    return ownership.keep(frame)


def legendTexts(frame):
    return [text.text
            for _, text in frame.pgPlotWidget.getPlotItem().legend.items]


def openRenameMenu(frame):
    frame._renameMenu.aboutToShow.emit()
    return submenusOf(frame._renameMenu)


def test_the_submenu_lists_each_curve_by_its_legend(session):
    frame = figureOf(session, [FIRST, SECOND])

    menus = openRenameMenu(frame)

    assert [menu.title() for menu in menus] == legendTexts(frame)
    for menu in menus:
        assert [action.text() for action in menu.actions()] == ['Rename curve…']


def test_renaming_replaces_the_whole_label_and_the_menus_follow(
        session, monkeypatch):
    frame = figureOf(session, [FIRST, SECOND])
    curve = frame.curves()[0]
    assert frame.legendNameOf(curve) is None

    fakeRenameDialog(monkeypatch, 'Flux loop 3', [QDialog.Accepted])
    actionOf(openRenameMenu(frame)[0], 'Rename curve…').trigger()

    assert frame.legendNameOf(curve) == 'Flux loop 3'
    assert legendTexts(frame)[0] == 'Flux loop 3'
    assert legendTexts(frame)[1] != 'Flux loop 3'
    # The sub-menu names its curves by the legend they stand under.
    assert openRenameMenu(frame)[0].title() == 'Flux loop 3'
    # And the way back is offered only for the renamed curve.
    assert [action.text() for action in openRenameMenu(frame)[0].actions()] \
        == ['Rename curve…', 'Restore original name']
    assert [action.text() for action in openRenameMenu(frame)[1].actions()] \
        == ['Rename curve…']


def test_restore_original_name_respells_the_derived_label(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    curve = frame.curves()[0]
    derived = legendTexts(frame)[0]

    fakeRenameDialog(monkeypatch, 'Flux loop 3', [QDialog.Accepted])
    actionOf(openRenameMenu(frame)[0], 'Rename curve…').trigger()
    assert legendTexts(frame)[0] == 'Flux loop 3'

    actionOf(openRenameMenu(frame)[0], 'Restore original name').trigger()

    assert frame.legendNameOf(curve) is None
    assert legendTexts(frame)[0] == derived


def test_a_blank_name_is_refused_and_asked_again(session, monkeypatch):
    frame = figureOf(session, [FIRST])
    curve = frame.curves()[0]
    derived = legendTexts(frame)[0]

    Fake = fakeRenameDialog(monkeypatch, '   ',
                            [QDialog.Accepted, QDialog.Rejected])
    actionOf(openRenameMenu(frame)[0], 'Rename curve…').trigger()

    assert frame.legendNameOf(curve) is None
    assert legendTexts(frame)[0] == derived
    assert Fake.instances[0].statuses


def test_a_renamed_curve_keeps_its_name_when_its_neighbours_relabel(
        session, monkeypatch):
    frame = figureOf(session, [FIRST])
    curve = frame.curves()[0]
    fakeRenameDialog(monkeypatch, 'Flux loop 3', [QDialog.Accepted])
    actionOf(openRenameMenu(frame)[0], 'Rename curve…').trigger()

    # Drawing a second curve into the same figure re-spells every legend
    # (`_relabelLegends`).
    QVizPlotOneNode(dataTreeView=session['view'],
                    treeNode=session['nodes'][SECOND],
                    intoFigureKey=frame.figureKey,
                    alongTime=True).execute()

    assert legendTexts(frame)[0] == 'Flux loop 3'


def test_touched_legend_names_and_their_replay(session, monkeypatch):
    frame = figureOf(session, [FIRST, SECOND])
    fakeRenameDialog(monkeypatch, 'Flux loop 3', [QDialog.Accepted])
    actionOf(openRenameMenu(frame)[0], 'Rename curve…').trigger()

    entries = touchedLegendNames(frame)
    assert [(node.getPath(), rank, name) for node, rank, name in entries] == \
        [(FIRST, 0, 'Flux loop 3')]

    fresh = figureOf(session, [FIRST, SECOND])
    assert replayLegendNames(fresh, entries) == 1
    assert legendTexts(fresh)[0] == 'Flux loop 3'
    assert fresh.legendNameOf(fresh.curves()[1]) is None


# ------------------------------------------------------------------ on a panel

def test_a_panel_renames_one_curve_and_keeps_it_through_a_relabel(qapp):
    panel = QVizPanel(object())
    panel.plotRaw([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], 'test quantity')
    curve = panel.curves()[0]

    assert panel.setLegendName(curve, 'the quantity')
    assert panel.legendNameOf(curve) == 'the quantity'
    assert panel.transformEntries() == [('the quantity', curve)]

    with pytest.raises(ValueError):
        panel.setLegendName(curve, '  ')
    assert panel.legendNameOf(curve) == 'the quantity'

    assert panel.clearLegendName(curve)
    assert panel.legendNameOf(curve) is None
    assert panel.transformEntries() == [('test quantity', curve)]


def test_a_panel_menu_renames_and_restores(monkeypatch, qapp):
    panel = QVizPanel(object())
    panel.plotRaw([0.0, 1.0, 2.0], [1.0, 2.0, 3.0], 'test quantity')

    panel._renameMenu.aboutToShow.emit()
    menus = submenusOf(panel._renameMenu)
    assert [menu.title() for menu in menus] == ['test quantity']

    fakeRenameDialog(monkeypatch, 'renamed', [QDialog.Accepted])
    actionOf(menus[0], 'Rename curve…').trigger()

    assert panel.legendNameOf(panel.curves()[0]) == 'renamed'
    panel._renameMenu.aboutToShow.emit()
    assert submenusOf(panel._renameMenu)[0].title() == 'renamed'

    actionOf(submenusOf(panel._renameMenu)[0], 'Restore original name').trigger()
    assert panel.legendNameOf(panel.curves()[0]) is None


# -------------------------------------------------------------- the session file

def _path(name):
    return os.path.join(QVizConfigurationFile.directory(), name)


@pytest.fixture(autouse=True)
def configurationFolder(tmp_path, monkeypatch):
    """Keep the session inside the test, and out of the real ~/.imasviz."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


def _write(name, body):
    path = _path(name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as handle:
        handle.write(body)
    return path


def aRenamedFigure(*names):
    """One figure of two curves, and whatever a hand renamed on the first one."""
    return QVizSessionFigure(
        key='Plot1', kind=CURVE,
        quantities=[QVizSessionQuantity('magnetics/flux_loop(0)/flux/data', 0,
                                        URI, None, None,
                                        legendNames=names),
                    QVizSessionQuantity('magnetics/bpol_probe(0)/field/data', 0,
                                        URI, None, None)],
        axis=None, tensor=False)


def test_a_name_comes_back_through_the_file():
    """One `<Legend>` per renamed trace, ranked among the traces of its quantity."""
    written = QVizSessionFile(cases=[], figures=[aRenamedFigure(
        QVizSessionLegendName(trace=0, text='Flux loop 3'),
        QVizSessionLegendName(trace=1, text='Flux loop 3, shifted'))]).write(
        QVizSessionFile.named('renamed'))
    read = QVizSessionFile.read(written)

    assert read.figures[0].quantities[0].legendNames == (
        QVizSessionLegendName(trace=0, text='Flux loop 3'),
        QVizSessionLegendName(trace=1, text='Flux loop 3, shifted'))
    assert read.figures[0].quantities[1].legendNames == ()
    body = open(written).read()
    assert '<Legend trace="0"' in body and 'text="Flux loop 3"' in body, body


def test_a_window_nobody_renamed_writes_no_legend():
    written = QVizSessionFile(cases=[], figures=[aRenamedFigure()]).write(
        QVizSessionFile.named('plain'))
    assert '<Legend' not in open(written).read()
    assert QVizSessionFile.read(written).figures[0].quantities[0].legendNames == ()


@pytest.mark.parametrize('body,expected', [
    ('<Legend text="x"/>', 'no trace'),
    ('<Legend trace="-1" text="x"/>', 'ranked from 0'),
    ('<Legend trace="0"/>', 'naming no text'),
    ('<Legend trace="0" text="   "/>', 'naming no text'),
    ('<Legend trace="0" text="x" colour="red"/>', 'Legend'),
])
def test_a_legend_name_that_cannot_be_put_back_is_refused_at_the_file(
        body, expected):
    path = _write('legend.vsess',
                  '<IMASVizSession version="7"><Figure key="F" kind="curve">'
                  '<Quantity path="a/b" occurrence="0">%s</Quantity>'
                  '</Figure></IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)
    assert 'legend.vsess' in str(raised.value)


def test_a_legend_under_the_figure_is_refused_naming_the_figure():
    """The name belongs to a trace, not to the window."""
    path = _write('legend_on_figure.vsess',
                  '<IMASVizSession version="7"><Figure key="F" kind="curve">'
                  '<Legend trace="0" text="x"/>'
                  '<Quantity path="a/b" occurrence="0"/>'
                  '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'Legend' in str(raised.value), str(raised.value)


def test_a_version_6_file_still_reads_with_no_legend():
    """A file written before version 7 names no legend: the same answer as none."""
    path = _write('old.vsess',
                  '<IMASVizSession version="6"><Figure key="F" kind="curve">'
                  '<Quantity path="a/b" occurrence="0"/>'
                  '</Figure></IMASVizSession>')

    assert (QVizSessionFile.read(path).figures[0].quantities[0].legendNames
            == ())
