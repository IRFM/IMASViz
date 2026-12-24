# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The application's *Plugins* menu is hidden while it holds no line.

Since the campaign-trend plugin was removed, IMASViz ships no ``APP``-scoped
plugin, so the *Plugins* title on the application's bar promised a menu that
opened on nothing. The menu is therefore taken off the bar while
``appEntries()`` answers no offer -- and put back when one does.

Two things make that more than a visibility toggle. A hidden menu never
emits ``aboutToShow``, so the refill that would bring it back never runs;
the visibility is re-asked on every plugin reload, through
``QVizPluginWatcher.pluginsReloaded``. And the menu itself is never
deleted: only its action on the bar is taken out, so the slot that refills
it survives the empty state.
"""

import importlib
import os
import sys
import types

import pytest
from PySide6.QtWidgets import QMenuBar, QWidget

from imasviz.VizGUI.QtVIZ_GUI import QVizMainWindow
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizPluginMenu import \
    QVizPluginMenu
from imasviz.VizPlugins.QVizPluginSource import forgetUserModules
from imasviz.VizPlugins.QVizPluginWatcher import QVizPluginWatcher
from imasviz.VizPlugins.VizPlugin import (APP, QVizPluginAction,
                                          QVizPluginScope, VizPlugin)

from support import ownership

CATALOG = importlib.import_module('imasviz.VizPlugins.QVizPluginCatalog')
STUB_PACKAGE = 'viz_stubs_for_the_app_menu_tests.stub'


@pytest.fixture(autouse=True)
def privatePlugins(tmp_path, monkeypatch):
    home = tmp_path / 'home'
    home.mkdir()
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setattr(CATALOG, 'getRegisteredPlugins', lambda: {})
    forgetUserModules()
    yield home
    forgetUserModules()


def registerAppPlugin(monkeypatch):
    """One APP-scoped stub plugin, the way the catalog reads a Python plugin."""
    class AppLinePlugin(VizPlugin):
        def __init__(self):
            super().__init__()
            self.SCOPE = QVizPluginScope(APP)
            self.ACTIONS = (QVizPluginAction(0, 'App line',
                                             run=lambda ctx: None),)

    module = types.ModuleType('imasviz.VizPlugins.' + STUB_PACKAGE)
    setattr(module, AppLinePlugin.__name__, AppLinePlugin)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(CATALOG, 'getRegisteredPlugins',
                        lambda: {AppLinePlugin.__name__: STUB_PACKAGE})


def makeApi():
    return types.SimpleNamespace(DTVlist=[])


def makeMenu(qtbot):
    bar = ownership.keep(QMenuBar())
    return bar.addMenu('Plugins')


def makeWindow(qtbot):
    # The filler parents its actions on this window: with `window=None` an
    # action has no Qt owner and dies as soon as `_hang` returns, which is
    # why the production call passes the window itself.
    window = QWidget()
    qtbot.addWidget(window)
    return window


def test_refill_hides_the_menu_when_there_is_no_offer(qtbot):
    menu = makeMenu(qtbot)
    filler = QVizPluginMenu()
    assert filler.refillAppPluginMenu(makeApi(), menu) == 0
    assert menu.menuAction().isVisible() is False
    assert menu.actions() == []


def test_refill_shows_the_menu_when_an_offer_arrives(qtbot, monkeypatch):
    registerAppPlugin(monkeypatch)
    menu = makeMenu(qtbot)
    window = makeWindow(qtbot)
    filler = QVizPluginMenu()
    assert filler.refillAppPluginMenu(makeApi(), menu, window=window) == 1
    assert menu.menuAction().isVisible() is True
    assert [action.text() for action in menu.actions()] == ['App line']


def test_visibility_is_re_asked_without_refilling(qtbot, monkeypatch):
    """A hidden menu never opens, so a reload must be able to bring it back.

    The visibility check answers the question from the catalog the reload
    just put back, and leaves the actions alone: the next opening refills
    them, which is what the count it answers is for.
    """
    api = makeApi()
    menu = makeMenu(qtbot)
    filler = QVizPluginMenu()
    window = makeWindow(qtbot)
    assert filler.refillAppPluginMenu(api, menu, window=window) == 0
    assert menu.menuAction().isVisible() is False

    registerAppPlugin(monkeypatch)
    api.appPluginCatalog.reload()
    assert filler.refreshAppPluginMenuVisibility(api, menu) == 1
    assert menu.menuAction().isVisible() is True
    assert menu.actions() == [], 'visibility alone must not refill the menu'

    assert filler.refillAppPluginMenu(api, menu, window=window) == 1
    assert [action.text() for action in menu.actions()] == ['App line']


# ---------------------------------------------------------------------------
# The hang point: QVizMainWindow.addAppPluginMenu, on a stand-in window.
# ---------------------------------------------------------------------------

class AController:
    def __init__(self, api):
        self.openShotView = types.SimpleNamespace(api=api)


class AFrame:
    def __init__(self, api):
        self.mainMenuController = AController(api)


class AStartWindow:
    def __init__(self, api):
        self.central = AFrame(api)

    def centralWidget(self):
        return self.central


class AWindow(QWidget):
    """What ``addAppPluginMenu`` asks of the application window.

    A widget, not a plain Python object: the filler parents its actions on
    the window, and Qt refuses a parent that is not a ``QObject``.
    ``QVizMainWindow()`` itself would be the whole application, as
    ``test_75`` says of the same methods. The real method is borrowed, so
    the wiring of the bar is what runs.
    """

    addAppPluginMenu = QVizMainWindow.addAppPluginMenu
    sessionApi = QVizMainWindow.sessionApi
    startMenuController = QVizMainWindow.startMenuController

    def __init__(self, api):
        super().__init__()
        self.bar = ownership.keep(QMenuBar())
        self.startWindow = AStartWindow(api)

    def menuBar(self):
        return self.bar


def test_the_application_window_hides_an_empty_plugins_menu(qtbot):
    window = AWindow(makeApi())
    qtbot.addWidget(window)
    window.addAppPluginMenu()
    assert window.appPluginMenu.menuAction().isVisible() is False
    assert window.appPluginMenu.actions() == []


def test_the_application_window_shows_a_plugins_menu_with_an_offer(qtbot,
                                                                  monkeypatch):
    registerAppPlugin(monkeypatch)
    window = AWindow(makeApi())
    qtbot.addWidget(window)
    window.addAppPluginMenu()
    assert window.appPluginMenu.menuAction().isVisible() is True
    assert [action.text() for action in window.appPluginMenu.actions()] == \
        ['App line']


# ---------------------------------------------------------------------------
# The reload: a watcher that puts the catalogs back says so.
# ---------------------------------------------------------------------------

def test_a_reload_says_so(qtbot, tmp_path):
    window = QWidget()
    qtbot.addWidget(window)
    watcher = QVizPluginWatcher(lambda: makeApi(), parent=window)
    heard = []
    watcher.pluginsReloaded.connect(lambda: heard.append(True))
    assert watcher.reload() == 0
    assert heard == [True]


def test_a_flush_that_reloads_says_so(qtbot, tmp_path):
    window = QWidget()
    qtbot.addWidget(window)
    watcher = QVizPluginWatcher(lambda: makeApi(), parent=window)
    path = os.path.join(str(tmp_path), 'SomePlugin.py')
    with open(path, 'w', encoding='utf-8') as handle:
        handle.write('class SomePlugin:\n    pass\n')
    heard = []
    watcher.pluginsReloaded.connect(lambda: heard.append(True))
    watcher._pending.add(path)
    assert watcher.flush() == 1
    assert heard == [True]
