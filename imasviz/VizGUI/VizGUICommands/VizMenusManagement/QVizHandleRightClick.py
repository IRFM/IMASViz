# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

from PySide6.QtWidgets import QMenu
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizOccurrenceMenu import QVizOccurrenceMenu
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizSignalHandling import QVizSignalHandling
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizPluginMenu import QVizPluginMenu


class QVizHandleRightClick:
    """ Handle the mouse right click event on a PyQt5 QTreeWidget.
    TODO: currently the right click menu creation is done in QVizSignalHandling
          (as right click are currently performed only on signal nodes).
    """

    def execute(self, node, dataTreeView, onMenuBuilt=None):
        """
        Arguments:
            node (QVizTreeNode) : Item (node) from in the QTreeWidget.
            dataTreeView (QVizDataTreeView) : DataTreeView object to which the
            node belongs.
            onMenuBuilt (callable) : called with the menu once it is built
            and before it is shown -- the caller adds its own line (a
            basket entry adds *Remove from basket*) to the menu the node
            itself offers, without rebuilding it.
        """

        self.popupmenu = dataTreeView.popupmenu
        if self.popupmenu is None:
            self.popupmenu = QMenu()
        else:
            self.popupmenu.clear()

        # Show tool tips that are set to menu actions etc.
        self.popupmenu.setToolTipsVisible(True)

        showMenu = False

        # If the node is a signal and occurrence contains data, call
        # showPopUpMenu function for plotting data
        if not node.isIDSRoot() and node.hasAvailableData():
            handling = QVizSignalHandling(dataTreeView=dataTreeView)
            self.popupmenu = handling.buildContextMenu(node)
            showMenu = True
        elif node.isOccurrenceEntry() and node.isIDSDynamic():
             subMenu1 = QMenu('Add a new view for ' + node.getIDSName())
             self.popupmenu.addMenu(subMenu1)
             QVizOccurrenceMenu().buildViewsMenu(node, dataTreeView, subMenu1)
             # The occurrence entry is the place that says which occurrence a
             # plugin is offered on: the node carries it, and an entry built
             # from it draws that occurrence -- so the Plugins sub-menu
             # belongs here, beside the new-view one, not only on the bare
             # IDS root, which carries no occurrence and falls back to the
             # first one the case holds. An empty one is taken back out by
             # `addPluginsMenu` itself.
             QVizPluginMenu().addPluginsMenu(node, dataTreeView,
                                             self.popupmenu)
             showMenu = True
        else:
            # If the node is a IDS node, call showPopMenu for loading IDS data
            if node.isIDSRoot() and node.hasAvailableData() and not(node.isOccurrenceEntry()):
                subMenu = QMenu('Get ' + node.getIDSName() +
                                ' data for occurrence')
                self.popupmenu.addMenu(subMenu)
                QVizOccurrenceMenu().buildOccurrencesMenu(node, dataTreeView,
                                                          subMenu)
                # The sub-menu is added before the plugins are asked -- that is
                # what lets an empty one be taken back out. Measured, the
                # framework added it unconditionally, so an IDS no plugin claims
                # showed a "Plugins" heading with nothing under it.
                QVizPluginMenu().addPluginsMenu(node, dataTreeView,
                                                self.popupmenu)
                showMenu = True

        if showMenu:
            if onMenuBuilt is not None:
                onMenuBuilt(self.popupmenu)
            self.popupmenu.exec_(
                dataTreeView.viewport().mapToGlobal(dataTreeView.pos))
