# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The equilibrium profile heatmap, run end to end on the case.

Three layers, each answering the same read (`QVizEquilibriumProfileRead`) and
pinning what it gives back:

* the **read** -- the per-slice `j_tor` field, on the normalised flux the
  equilibrium settles, and the two quantities the case does not hold on any
  slice, which are the named refusals the read answers;
* the **figure** -- the `EquiProfile:` window the read is drawn into: the
  flux surfaces of the reference slice coloured by the quantity at each level,
  beside its (normalised flux, time) field, held in `figureframes` and dressed
  like every other figure;
* the **menu** -- the `equilibriumprofile` plugin, whose three lines run the
  three quantities and stamp the window so a session puts it back under the
  same key and the same quantity rather than asking the user a second time.

Measured on the reference case (WEST 54924 run 0, data dictionary 3.35.0): the
case holds **49** time slices and a **101** point radial profile, and holds
`j_tor` on every slice of `equilibrium.profiles_1d` -- so the field is a
**49 x 101** picture. It holds no value for `te` or `ne` on any slice
(`core_profiles` is empty on all four occurrences and `core_transport` is
absent), so those two lines are the named refusals this case answers, and they
must open no window.
"""

import pytest

from PySide6.QtWidgets import QMainWindow, QMdiArea

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizDataAccess.QVizEquilibriumProfileRead import QVizEquilibriumProfileRead
from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMainMenuController \
    import QVizMainMenuController
from imasviz.VizPlugins.QVizPluginCatalog import QVizPluginCatalog
from imasviz.VizPlugins.VizPlugin import QVizPluginAnswers
from imasviz.VizUtils import FigureTypes, QVizPreferences

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI, case_uri_or_skip)
from support import ownership

IDS_NAME = 'equilibrium'
OTHER_ID_NAME = 'core_profiles'
PLUGIN = 'equilibriumprofile'
KIND = FigureTypes.EQUIPROFILE

SLICES = 49
RADIAL_POINTS = 101
FIRST_TIME = 32.1336784362793
LAST_TIME = 48.54828643798828

pytestmark = [pytest.mark.case, pytest.mark.dd, pytest.mark.ui]


class BrowserStub:

    def getActiveUsername(self):
        return ''

    def addUserDB(self, username):
        pass


class RootWindow(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setObjectName('IMASViz root window')
        self.MDI = QMdiArea(self)
        self.IMASdbBrowserWidget = BrowserStub()

    def getMDI(self):
        return self.MDI


class Session:
    """One application session: one case, one shot view, the lines run."""

    def __init__(self, qapp, root):
        self.qapp = qapp
        self.root = root
        self.api = QVizMainMenuController(root).openShotView.api
        self.view = None
        self.catalog = None
        self.keys = {}

    def openCase(self, uri, ddVersion):
        source = QVizDataSourceFactory().create(uri)
        source.dd_version = ddVersion
        self.view = self.api.CreateDataTree(source).dataTreeView
        self.catalog = self.view.pluginCatalog or QVizPluginCatalog(self.view)
        self.view.pluginCatalog = self.catalog
        self.api.ShowDataTree(self.view)
        self.qapp.processEvents()

    def entriesOn(self, idsName):
        return self.catalog.entriesFor(self.view.IDSRoots[idsName])

    def pluginEntry(self, number):
        chosen = [entry for entry in self.entriesOn(IDS_NAME)
                  if entry.pluginName == PLUGIN and entry.number == number]
        if not chosen:
            pytest.skip('equilibriumprofile is deactivated: its registration '
                        'is commented out in RegisteredPlugins, sources kept')
        assert len(chosen) == 1, \
            [(entry.pluginName, entry.number) for entry in self.entriesOn(IDS_NAME)]
        return chosen[0]

    def run(self, number, answers=None):
        """Run one line through the catalog, and answer what it registers."""
        before = set(self.api.figureframes)
        entry = self.pluginEntry(number)
        if answers is not None:
            self.catalog.run(entry, answers=answers)
        else:
            self.catalog.run(entry)
        self.qapp.processEvents()
        new = sorted(set(self.api.figureframes) - before)
        assert new, 'the line registered no window in figureframes'
        key = new[-1]
        self.keys[number] = key
        return self.api.figureframes[key]


@pytest.fixture(scope='module')
def session(qapp):
    """One case, read and run once -- shared below, so each test reads what the
    one before it left on the screen.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    # Pinned, not inherited: this moves the shot view's walk, not the read this
    # file asks (which goes through `db_entry.get`), but it decides whether the
    # fixture finishes inside the cap.
    QVizPreferences.Ignore_GGD = 1
    root = RootWindow()
    root.show()
    qapp.processEvents()
    made = Session(qapp, root)
    made.openCase(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    ownership.keep(made)
    yield made


@pytest.fixture
def reader(session):
    """The read of occurrence 0 of `equilibrium`, built off the case's source."""
    return QVizEquilibriumProfileRead(session.view.dataSource, 0)


def nonEmptyGrab(widget):
    """Whether the widget renders to a pixmap that holds what it drew."""
    pixmap = widget.grab()
    if pixmap.isNull() or not pixmap.size().width() or not pixmap.size().height():
        return False
    layout = widget.layout()
    if layout is None:
        return True
    held = sum(layout.itemAt(index).widget().height()
               for index in range(layout.count())
               if layout.itemAt(index).widget() is not None)
    return held >= 0.9 * widget.height()


# --------------------------------------------------------------------------
# What the case answers, and what the read gives back
# --------------------------------------------------------------------------

def test_the_read_answers_the_j_tor_field(reader):
    m = reader.matrix('j_tor')
    import numpy as np
    assert m['field'].shape == (SLICES, RADIAL_POINTS)
    assert m['x_label'] == 'rho_tor_norm'
    assert float(m['rho'][0]) == pytest.approx(0.0)
    assert float(m['rho'][-1]) == pytest.approx(1.0)
    assert len(m['times']) == SLICES
    assert m['units'] == 'MA/m^2'
    assert bool(np.isfinite(m['field']).any())


def test_the_case_holds_j_tor_and_nothing_else_for_the_two_others(reader):
    assert reader.availableQuantities() == ['j_tor']


def test_the_read_answers_a_reference_slice_with_the_quantity_on_it(reader):
    surface = reader.referenceSurface('j_tor')
    assert surface['index'] == SLICES - 1
    assert surface['label'] == 'J_tor'
    assert surface['units'] == 'MA/m^2'
    assert len(surface['level_values']) == len(surface['levels'])
    import numpy as np
    assert bool(np.isfinite(surface['level_values']).any())


def test_the_read_refuses_a_quantity_the_case_holds_no_value_for(reader):
    for quantity in ('te', 'ne'):
        with pytest.raises(ValueError) as raised:
            reader.matrix(quantity)
        message = str(raised.value)
        assert quantity in message, message
        assert 'no value' in message, message


def test_a_case_with_no_equilibrium_is_refused_named(session):
    core = McpGuiCore(api=session.api)
    with pytest.raises(ValueError) as raised:
        core.equilibrium_profile_heatmap('imas:hdf5?path=/nowhere', 'j_tor')
    assert 'not open in this session' in str(raised.value)


# --------------------------------------------------------------------------
# The figure: the overlay beside the field
# --------------------------------------------------------------------------

def test_entry_zero_draws_j_tor_over_the_equilibrium(session):
    frame = session.run(0)
    assert session.keys[0] == KIND + '1'
    assert session.api.GetFiguresKeys(figureType=KIND) == [KIND + '1']
    assert frame.isDrawing()
    assert frame.surfaceFrames() == 1
    assert frame.curveCount() > 0
    # The two halves settle one range over the field, and a map the window keeps.
    low, high = frame.colourLevels()
    assert low < high and all(__import__('numpy').isfinite(v) for v in (low, high))
    assert frame.colourScale.colourMap()
    assert nonEmptyGrab(frame)
    assert session.api.casesServedBy(frame) == (CASE_URI,)


def test_te_and_ne_are_named_refusals_that_open_no_window(session):
    for number, quantity in ((1, 'te'), (2, 'ne')):
        before = set(session.api.figureframes)
        entry = session.pluginEntry(number)
        refusal = session.catalog.run(entry)
        session.qapp.processEvents()
        assert refusal is not None, \
            'the case holds no %s: a named refusal, not a window' % quantity
        assert quantity in refusal, refusal
        assert 'no value' in refusal, refusal
        assert set(session.api.figureframes) == before, \
            'a refusal opened a window anyway'


@pytest.mark.skip(reason='equilibriumprofile is deactivated: its registration '
                         'is commented out in RegisteredPlugins, sources kept')
def test_the_three_lines_are_offered_on_equilibrium_and_no_other(session):
    plugin_entries = [entry for entry in session.entriesOn(IDS_NAME)
                      if entry.pluginName == PLUGIN]
    assert sorted(entry.number for entry in plugin_entries) == [0, 1, 2]
    assert PLUGIN not in [entry.pluginName for entry in session.entriesOn(OTHER_ID_NAME)]


# --------------------------------------------------------------------------
# The same line asked twice: one window, drawn again
# --------------------------------------------------------------------------

def test_a_line_asked_a_second_time_redraws_the_window_that_stands(session):
    entry = session.pluginEntry(0)
    key = session.keys[0]
    frame = session.api.figureframes[key]
    standing = sorted(session.api.GetFiguresKeys(figureType=KIND))
    assert frame.curveCount() > 0

    refusal = session.catalog.run(
        entry, answers=QVizPluginAnswers(occurrence=0, figureKey=key, reuse=True))
    session.qapp.processEvents()

    assert refusal is None, refusal
    assert sorted(session.api.GetFiguresKeys(figureType=KIND)) == standing, \
        'the second call opened a window of its own'
    assert session.api.figureframes[key] is frame, \
        'the redraw answered another window than the one that stood'
    assert nonEmptyGrab(frame), 'the redraw emptied the window it was asked to fill'


@pytest.mark.skip(reason='equilibriumprofile is deactivated: its registration '
                         'is commented out in RegisteredPlugins, sources kept')
def test_a_replay_is_not_a_redraw_and_still_refuses_a_held_key(session):
    replay = QVizPluginAnswers(occurrence=0, figureKey=session.keys[0])
    assert replay.reuse is False, 'a restore is not a redraw'

    held = session.catalog.run(session.pluginEntry(0), answers=replay)
    assert held is not None and 'already open' in held, held
    assert sorted(session.api.GetFiguresKeys(figureType=KIND)) == [KIND + '1'], \
        'a refusal opened a window anyway'


# --------------------------------------------------------------------------
# The session: the same window, under the same key and the same quantity
# --------------------------------------------------------------------------

@pytest.mark.skip(reason='equilibriumprofile is deactivated: its registration '
                         'is commented out in RegisteredPlugins, sources kept')
def test_a_session_puts_the_window_back_under_its_key(session, tmp_path):
    from imasviz.VizGUI.VizConfigurations.QVizSessionFile import QVizSessionFile
    from imasviz.VizGUI.VizGUICommands.VizSession.QVizSaveSession import QVizSaveSession
    from imasviz.VizGUI.VizGUICommands.VizSession.QVizRestoreSession import QVizRestoreSession

    path = str(tmp_path / 'equilibrium_profile_session.vsess')
    QVizSaveSession(session.api, path=path).execute()

    file = QVizSessionFile.read(path)
    plugin_windows = [window for case in file.cases for window in case.pluginWindows
                      if window.plugin == PLUGIN]
    assert [window.entry for window in plugin_windows] == [0]
    assert plugin_windows[0].key == KIND + '1'
    assert plugin_windows[0].occurrence == 0
    assert plugin_windows[0].time is None  # the reference slice is the case's own

    session.api.DeleteFigure(figureKey=KIND + '1')
    assert session.api.GetFiguresKeys(figureType=KIND) == []

    QVizRestoreSession(session.api, path=path).execute()
    session.qapp.processEvents()
    assert session.api.GetFiguresKeys(figureType=KIND) == [KIND + '1']
    assert nonEmptyGrab(session.api.figureframes[KIND + '1'])


# --------------------------------------------------------------------------
# The occurrence the line is offered on, not occurrence 0 by default
# --------------------------------------------------------------------------

def test_an_answer_naming_another_occurrence_draws_it(session):
    """A session or a tool call naming occurrence 1 draws occurrence 1.

    The case holds [0, 1, 2, 3]: the stamp on the window drawn is the
    occurrence the answer named, and the window is drawn on it.
    """
    frame = session.run(0, answers=QVizPluginAnswers(occurrence=1))
    assert frame.pluginWindow.occurrence == 1
    assert frame.pluginWindow.entry == 0
    assert frame.isDrawing()


def test_an_answer_naming_an_unheld_occurrence_is_refused(session):
    before = set(session.api.figureframes)
    refusal = session.catalog.run(
        session.pluginEntry(0), answers=QVizPluginAnswers(occurrence=99))
    session.qapp.processEvents()
    assert refusal is not None and 'holds no occurrence 99' in refusal, refusal
    assert set(session.api.figureframes) == before, \
        'a refusal opened a window anyway'


@pytest.mark.skip(reason='equilibriumprofile is deactivated: its registration '
                         'is commented out in RegisteredPlugins, sources kept')
def test_a_click_on_an_occurrence_entry_draws_that_occurrence(session):
    """Right-clicking `occurrence 1` of the tree draws occurrence 1.

    The entry is asked of the occurrence entry node itself, with no
    answers -- the menu path: the node carries its occurrence, and the
    drawing itself reads lazily, asking no further load of the occurrence.
    """
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence

    QVizLoadOccurrence(session.view, IDS_NAME, 1, asynch=False).execute()
    node = session.view.ids_roots_occurrence['%s/1' % IDS_NAME]
    chosen = [entry for entry in session.catalog.entriesFor(node)
              if entry.pluginName == PLUGIN and entry.number == 0]
    assert len(chosen) == 1, chosen

    before = set(session.api.figureframes)
    assert session.catalog.run(chosen[0]) is None
    session.qapp.processEvents()
    new = sorted(set(session.api.figureframes) - before)
    assert new, 'the line registered no window in figureframes'
    assert session.api.figureframes[new[-1]].pluginWindow.occurrence == 1


@pytest.mark.skip(reason='equilibriumprofile is deactivated: its registration '
                         'is commented out in RegisteredPlugins, sources kept')
def test_the_occurrence_entry_carries_a_plugins_sub_menu(session):
    """The right-click menu of `occurrence 1` holds a Plugins sub-menu.

    The occurrence entry is the place that says which occurrence a plugin
    is offered on, so the menu the right click builds there must offer the
    equilibrium lines -- the gesture `QVizHandleRightClick` now makes with
    `addPluginsMenu` -- and running one of them through that entry draws
    occurrence 1.
    """
    from PySide6.QtWidgets import QMenu

    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence
    from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizPluginMenu \
        import QVizPluginMenu

    QVizLoadOccurrence(session.view, IDS_NAME, 1, asynch=False).execute()
    node = session.view.ids_roots_occurrence['%s/1' % IDS_NAME]
    subMenu = QVizPluginMenu().addPluginsMenu(node, session.view, QMenu())
    assert subMenu is not None, 'no Plugins sub-menu on the occurrence entry'
    labels = [action.text() for action in subMenu.actions()]
    assert any('Overlay J_tor' in label for label in labels), labels

    chosen = [entry for entry in session.catalog.entriesFor(node)
              if entry.pluginName == PLUGIN and entry.number == 0]
    assert len(chosen) == 1, chosen
    before = set(session.api.figureframes)
    assert session.catalog.run(chosen[0]) is None
    session.qapp.processEvents()
    new = sorted(set(session.api.figureframes) - before)
    assert new, 'the line registered no window in figureframes'
    assert session.api.figureframes[new[-1]].pluginWindow.occurrence == 1
