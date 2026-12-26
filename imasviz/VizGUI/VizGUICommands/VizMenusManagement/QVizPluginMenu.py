# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The Plugins menu, at the place one plugin is offered from.

A plugin says, in its ``SCOPE``, which place it is offered at -- an IDS root, a
quantity, the case, or the application -- and the framework that draws that place
assembles the catalog for it and hangs the lines the plugins of that place offer.

The gesture is one of three, and each draws the lines the plugins of that place
offer:

* on a node -- right click on an IDS root or a quantity, or Shift+right click,
  into a fresh pop-up the caller builds; an empty set leaves no sub-menu at all;
* on the case -- its own bar's *Plugins* line, kept filled on ``aboutToShow``
  (the same way the application's *File* and *Windows* menus keep themselves);
* on the application -- its own bar's *Plugins* line, kept the same way, and
  hidden while it holds no line at all: with no ``APP`` plugin shipped, the
  title alone on the bar is a menu that promises something it does not hold.

The lines are read off the catalog's offers for the place -- a plugin, the
action it offers, and the words it gives. That is all this menu draws: the
file of a plugin is edited from the *Plugins* window (``File > Plugins...``),
where the ``Read...`` / ``Edit...`` button says what the plugin's origin
allows, and not from here.
"""

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu

from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill import refill
from imasviz.VizPlugins.QVizPluginCatalog import QVizPluginCatalog
from imasviz.VizUtils import GlobalIcons


class QVizPluginMenu:
    """Hang the lines the plugins of a place offer, onto that place's menu."""

    # -- the node gesture: a fresh pop-up the caller builds ----------------

    def buildPluginsMenu(self, node, dataTreeView, parentMenu):
        """Fill a *fresh* menu with what this node earns, and answer how many.

        The caller adds the sub-menu before asking, so the count is what lets it
        take the empty one back out again -- the behaviour measured for every
        place no plugin claims. A node is an IDS root or a quantity, and a plugin
        is offered at the one it declared: an ``equilibrium`` root earns what
        names that IDS, and a quantity under it earns what handles it.
        """
        catalog = self.catalogOf(dataTreeView)
        return self._hang(catalog.entriesFor(node), parentMenu, catalog,
                          dataTreeView)

    def addPluginsMenu(self, node, dataTreeView, parentMenu, title='Plugins'):
        """Add a "Plugins" sub-menu, but only when a plugin has something to say.

        The sub-menu is given its parent at construction, not through
        ``parentMenu.addMenu(title)``: measured, the QMenu that call returns is
        owned by the Python wrapper it comes back in, and the three gestures drop
        that wrapper as soon as this method returns -- reading the sub-menu back
        from its action then answered ``RuntimeError: Internal C++ object
        (PySide6.QtWidgets.QMenu) already deleted``. A menu born with its parent
        belongs to Qt from the start, which is how the rest of this package
        builds a sub-menu.
        """
        subMenu = QMenu(title, parentMenu)
        parentMenu.addMenu(subMenu)
        if self.buildPluginsMenu(node, dataTreeView, subMenu) == 0:
            parentMenu.removeAction(subMenu.menuAction())
            subMenu.deleteLater()
            return None
        return subMenu

    # -- the case's own bar, kept filled while it is on screen --------------

    def refillCasePluginMenu(self, dataTreeView, menu):
        """Take the case's *Plugins* menu back and refill it with its ``CASE`` lines.

        Called on ``aboutToShow`` so what the case offers does not go stale: a
        plugin the user just edited must not wait for a restart to show on the
        bar, the way the application's *File* and *Windows* menus keep themselves.
        """
        refill(menu)
        catalog = self.catalogOf(dataTreeView)
        return self._hang(catalog.caseEntries(), menu, catalog, dataTreeView)

    # -- the application's own bar, kept filled while it is on screen -------

    def refillAppPluginMenu(self, api, menu, window=None):
        """Take the application's *Plugins* menu back and refill its ``APP`` lines.

        The catalog is built for the application, not a case, and kept on the api
        so the whole run shares one of them and a reload reaches it. The menu
        itself is hidden while it holds no line: an invisible ``menuAction``
        never opens, so a later refill has nothing to hang on -- which is why
        :meth:`refreshAppPluginMenuVisibility` re-asks the question on every
        reload, not only when the menu is opened.
        """
        refill(menu)
        catalog = self.appCatalogOf(api)
        count = self._hang(catalog.appEntries(), menu, catalog, window)
        self._setMenuVisible(menu, count > 0)
        return count

    def refreshAppPluginMenuVisibility(self, api, menu, window=None):
        """Show or hide the application's *Plugins* menu, without refilling it.

        Asked on every plugin reload, because a hidden menu never emits
        ``aboutToShow`` and so never gets the refill that would bring it back:
        the one way a plugin the user just wrote can earn its line on a bar
        that had nothing to show. The actions are left as they stand -- the
        next opening refills them -- and only the question "is there anything
        to open?" is answered, from the catalog the reload just put back.
        """
        count = len(self.appCatalogOf(api).appEntries())
        self._setMenuVisible(menu, count > 0)
        return count

    @staticmethod
    def _setMenuVisible(menu, visible):
        """Take the menu's bar entry in or out of the screen.

        The ``QMenu`` itself stays -- its ``aboutToShow`` slot and its place
        on the bar belong to it -- only its action on the bar is taken out,
        the way the shot view hides a child menu it rebuilds.
        """
        action = menu.menuAction()
        if action is not None:
            action.setVisible(visible)

    # -- the common shape: draw the offers, one plugin at a time ------------

    def _hang(self, offers, menu, catalog, parentWidget):
        """Add one line per offer."""
        if not offers:
            return 0
        for entry in offers:
            action = QAction(GlobalIcons.getCustomQIcon(QApplication, 'new'),
                             entry.label, parentWidget)
            action.setStatusTip(entry.description)
            action.setToolTip(entry.description)
            action.triggered.connect(lambda checked=False, line=entry, cat=catalog:
                                     cat.run(line))
            menu.setToolTipsVisible(True)
            menu.addAction(action)
        return len(offers)

    # -- the catalogs the places draw from ---------------------------------

    @staticmethod
    def catalogOf(dataTreeView):
        """The case's catalog: the plugins are built once for it, not per click.

        Built here rather than in the view's constructor so that a shot view
        nobody asks never pays for importing them -- measured at 0,999 s for the
        first menu of a session, most of it matplotlib.
        """
        catalog = getattr(dataTreeView, 'pluginCatalog', None)
        if catalog is None:
            catalog = QVizPluginCatalog(dataTreeView)
            dataTreeView.pluginCatalog = catalog
        return catalog

    @staticmethod
    def appCatalogOf(api):
        """The application's catalog: built once for a run, and kept on the api.

        Kept on the api -- the session's own object -- so a second *Plugins* menu
        in the same run does not import the plugins twice, and ``reloadEverywhere``
        can reach it whether or not a case is on screen.
        """
        catalog = getattr(api, 'appPluginCatalog', None)
        if catalog is None:
            catalog = QVizPluginCatalog(api=api)
            api.appPluginCatalog = catalog
        return catalog

    def run(self, dataTreeView, entry):
        """One line, run on the case it was offered on (the node gesture's path)."""
        self.catalogOf(dataTreeView).run(entry)
