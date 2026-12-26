# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

from functools import partial
import logging
from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QApplication
from imasviz.VizUtils import GlobalIcons

from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsSlices import QVizPlotAsSlices
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsStacked import QVizPlotAsStacked
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsTable import QVizPlotAsTable
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode import QVizPlotOneNode
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPreviewPlot import QVizPreviewPlot
from imasviz.VizGUI.VizGUICommands.VizDataSelection.QVizSelectNodes import QVizSelectNodes
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizPluginMenu import QVizPluginMenu
from imasviz.VizDataAccess.QVizCurveAbscissa import axisPhrase, TIME
from imasviz.VizDataAccess.QVizNodePlotting import QVizNodePlotting
from imasviz.VizUtils import FigureTypes


class QVizSignalHandling(QObject):
    def __init__(self, dataTreeView, treeNode=None):
        """
        Arguments:
            dataTreeView (QTreeWidget) : DataTreeView object of the QTreeWidget.
        """
        super(QVizSignalHandling, self).__init__(parent=dataTreeView)
        self.dataTreeView = dataTreeView
        self.imas_viz_api = self.dataTreeView.imas_viz_api
        self.plotFrame = None
        # Get signal node (tree item) data
        if self.dataTreeView.selectedItem is not None:
            self.nodeData = self.dataTreeView.selectedItem.getInfoDict()
        elif treeNode is not None:
            self.nodeData = treeNode.getInfoDict()
        if treeNode is not None:
           self.treeNode = treeNode
        else:
           self.treeNode = self.dataTreeView.selectedItem
        # The menus name the node they act on, so the title belongs to the node,
        # not to whoever happened to build the context menu: an entry triggered
        # on its own (the preview panel, a plugin) used to die on an attribute
        # only buildContextMenu sets.
        if self.treeNode is not None:
            self.signalNodeName = self.treeNode.getDataName()

    def buildContextMenu(self, signalNode):
        """Build context menu.

        What the menu offers is decided by the axes the read would walk along the
        quantity (QVizNodePlotting), not by the dimension the data dictionary
        spells on the leaf. The two differ whenever arrays of structures hold the
        leaf: a three-axes quantity used to answer "nothing to do here" and came
        out with no entry to select it and no entry to draw it.

        :param signalNode: the node under the mouse
        """

        # The node under the mouse is the one the menu is about, and it is the
        # one every entry acts on. Measured, the constructor had taken the view's
        # selection into self.treeNode and buildContextMenu only refreshed the
        # title from its argument: right-clicking a node that was not the
        # selected one offered the entries of the other, and right-clicking with
        # nothing selected answered AttributeError on None before the menu
        # existed -- plugins included, since a plugin decides from the node it is
        # handed.
        self.treeNode = signalNode
        self.signalNodeName = signalNode.getDataName()

        # Set new popup menu
        self.contextMenu = QMenu()

        plotting = QVizNodePlotting(self.treeNode)
        signal = plotting.isPlottable()

        # The tensor view of this tree, not the preference the application
        # started with: the checkbox of one shot view answers for its own tree,
        # and a menu that asked the preference would keep offering tensor-only
        # lines to a view whose checkbox is off.
        if getattr(self.dataTreeView, 'showOnlyTensorsRankGe1', False):
            if signal:
                # No 'select all nodes from the same AOS' here: this view shows
                # one node per tensor -- it keeps the first element of each
                # structure array and takes the rest out of the tree -- so the
                # family is the node itself. The entry above is the whole of
                # what it can select, and the family entry would promise to
                # select the elements the view took away.
                self.contextMenu.addAction(self.actionSelectOrUnselectSignalNode())
            if plotting.isPlottable():
                if plotting.curveAbscissae():
                    # The abscissa items do not leave the pop-up with the
                    # window menu: a tensor with a time base still draws its
                    # history, and a profile of the dynamic array still draws
                    # against the coordinate the dictionary names -- the
                    # tensor entry asks the other question (the arrays under
                    # the sliders) and does not replace either.
                    action_plotTime = self.actionPlotAsFunctionOfTime()
                    if action_plotTime is not None:
                        self.contextMenu.addAction(action_plotTime)
                    action_plotCoordinate = \
                        self.actionPlotAsFunctionOfCoordinate()
                    if action_plotCoordinate is not None:
                        self.contextMenu.addAction(action_plotCoordinate)
                    # The tensor entry follows the items it complements.
                    self.menuExploreThisTensor(self.contextMenu)
                    # The window menu stays as well: one tensor is one node in
                    # this view, and the tensor entry opens the window it fills
                    # for it -- but a figure that already draws a curve of this
                    # quantity, or one the node can run along, is a window the
                    # node can *join*, and "which window" still has to have an
                    # answer. Asked with no stand-alone entries, because those
                    # are in the pop-up above: the view used to take the menu
                    # away with the entry it duplicates, and that is how a node
                    # that shares an abscissa with an open curve had no menu
                    # line pointing at the figure.
                    self.contextMenu.addMenu(
                        self.menuPlotCurrentSignalNode(standalone=False))
                else:
                    # A dataset with two axes of its own has no abscissa a
                    # curve figure can run along: it is an image, and the
                    # tensor entry above refuses it by name. The view keeps it
                    # in the tree (it owns an axis), so it must be drawable --
                    # this is the entry the plain view hands it, the one that
                    # draws the picture.
                    self.contextMenu.addMenu(
                        self.menuPlotCurrentSignalNode(
                            parentMenu=self.contextMenu))
            if signal:
                self.contextMenu.addMenu(self.menuUnselectSignalNodes())
            self.menusPlugins()
            return self.contextMenu

        # SET TOP ACTIONS
        # - Add action for setting signal node select/unselect status
        if signal:
            self.contextMenu.addAction(self.actionSelectOrUnselectSignalNode())

        # - Add action for selection of all signals from the same array of
        #   structures
        if signal and plotting.inArrayOfStructures():
            self.contextMenu.addAction(self.actionSelectAllSignalNodesFromSameAOS())

        # SET TOP MENU ITEMS
        # - Add menu for handling plotting using the under-the-mouse selected
        #   signal node. The entry is offered whenever the read has an axis to
        #   draw along, and the command it triggers picks the frame from the same
        #   answer: which frame a quantity needs is not something the menu has to
        #   know, and the legacy curve figure (one slider group for everything
        #   but its curve, so one-dimension leaves only) and the legacy image
        #   frame (two of its own) are why there used to be one menu per leaf
        #   shape. What the read leaves out gets a control of its own -- see
        #   "Curves and images with slice controls" under the selection menu.
        if plotting.isPlottable():
            self.contextMenu.addMenu(
                self.menuPlotCurrentSignalNode(parentMenu=self.contextMenu))
            if plotting.legacyCanDrawAsCurve() and plotting.hasOwnCoordinate():
                self.contextMenu.addMenu(self.menuSetCoordinate1DNode())

        if signal:
            # - Add menu for handling unselection of signal nodes
            self.contextMenu.addMenu(self.menuUnselectSignalNodes())

            # - Add menu for handling plotting a selection of signal nodes
            self.contextMenu.addMenu(
                self.menuPlotSelectedSignalNodes(parentMenu=self.contextMenu))

        # The open windows are not listed here any more: this pop-up is about
        # the node under the mouse, and the windows of the run are on the
        # *Windows* menu -- the application's bar and each shot view's, both
        # filled by ``QVizWindowMenu`` from ``Viz_API.openWindows``. It used to
        # be the widest part of this menu, offered whether or not anything was
        # open, and one of three places a user had to think about before knowing
        # where to look.
        self.menusPlugins()

        # TODO:
        """
        - 'Show/Hide subplots'
        - 'Add selection to TablePlotView'
        - 'Delete subplot'
        - 'Open subplots manager'
        """
        return self.contextMenu

    def menusPlugins(self):
        # The sub-menu is added before the plugins are asked, and taken back out
        # when none of them has anything to offer for this node: measured, the
        # framework left the "Plugins" heading there with nothing under it for
        # the 42 IDS names of the reference case that no plugin claims.
        self.pluginsMenu = QVizPluginMenu()
        self.pluginsMenu.addPluginsMenu(self.treeNode, self.dataTreeView,
                                        self.contextMenu)

    def actionPlotAsFunctionOfTime(self):
        """The entry for a quantity with a time base to read along.

        Asked of the axes, not of the leaf spelling: the gate used to be
        is1DAndDynamic() and a string test on the path, which together offered
        nothing for a number held by the dynamic array -- plainly a history --
        and offered the entry for shapes whose history was then refused by the
        command behind it.
        """
        plotting = QVizNodePlotting(self.treeNode)
        if not (plotting.isPlottable() and plotting.hasTimeAxis()):
            return None
        icon = GlobalIcons.getCustomQIcon(QApplication, 'plotSingle')
        action_plotAsFunctionOfTime = QAction(icon,
                                              'Plot as function of time',
                                              self)
        action_plotAsFunctionOfTime.triggered.connect(self.plotAlongTimeCommand)
        action_plotAsFunctionOfTime.setDisabled(False)

        return action_plotAsFunctionOfTime

    def actionPlotAsFunctionOfCoordinate(self):
        """The entry for a quantity with an abscissa of its own to read along.

        The other half of the pair, and the one this menu never had: both plot
        entries ended in the figure's default abscissa, which is the clock, so a
        profile held by the dynamic array could only be drawn as a history --
        while the preview panel next to the tree drew it along its own coordinate.
        The command behind it already answered (`alongTime=False`, what the
        Profiles plugin's two entries have always used); the entry was missing.

        Named after the abscissa it draws against, so the two entries say which
        curve each opens. Asked of the abscissae and not of the leaf shape: a
        quantity whose coordinate *is* a time base has one abscissa, not two, and
        a second entry would offer the same curve twice.
        """
        plotting = QVizNodePlotting(self.treeNode)
        if not plotting.isPlottable():
            return None
        abscissae = plotting.coordinateAbscissae()
        if not abscissae:
            return None
        icon = GlobalIcons.getCustomQIcon(QApplication, 'plotSingle')
        action = QAction(icon, 'Plot as function of ' + axisPhrase(abscissae[0]),
                         self)
        action.triggered.connect(self.plotAlongCoordinateCommand)
        action.setToolTip('Draw this quantity along %s instead of along time'
                          % axisPhrase(abscissae[0]))

        return action

    def menuExploreThisTensor(self, parentMenu):
        """The entry that puts the arrays holding the quantity under sliders.

        The other question about the same quantity. Every plot entry draws the
        **element** the tree is standing on, with those arrays fixed and spelled
        out in the legend; this one draws the **tensor** they belong to, with a
        slider per array the curve leaves out, opened on the element the tree is
        on. Offered from the axes alone, and only when a curve figure would have
        such an array to pin: for a quantity held only by the dynamic array, the
        curve is already running along it, so there is nothing left to explore.

        **One entry per abscissa the quantity can run along**, because which
        arrays a figure leaves out is a property of the abscissa it runs against:
        the profile of the dynamic array leaves out nothing along time and leaves
        the dynamic array itself out along `psi`. It used to answer for one abscissa
        only -- the quantity's default, which is the clock -- so the entry the
        manual promises on a figure drawn along `psi` ("Explore this tensor along
        psi, which puts a slider on time_slice") appeared only once such a figure
        happened to be open, and there was no entry left to open it with.

        A tensor is not tied to a new window either: a slider drives the curves of
        the array it names only, so a tensor of another array joins the figure
        with its own slider beside the ones already there -- and one line under
        the heading reaches it. Under each heading, then: *New*, and one line per
        open figure drawn along that abscissa. The gate the menu asks is what the
        figure draws -- the abscissa only -- because the arrays are not a refusal
        anymore, they are a band the figure grows.
        """
        plotting = QVizNodePlotting(self.treeNode)
        if not (plotting.isPlottable() and plotting.curveAbscissae()):
            return None

        destinations = {}
        for abscissa in plotting.curveAbscissae():
            if plotting.tensorAxes(abscissa):
                destinations[abscissa] = []
        for figureKey in self.imas_viz_api.GetFiguresKeys(
                figureType=FigureTypes.CURVEPLOTTYPE):
            frame = self.imas_viz_api.figureframes.get(figureKey)
            abscissa = getattr(frame, 'abscissa', None)
            # A figure along an abscissa this quantity cannot run along explores
            # no set of arrays worth offering it for -- and it is the figure that
            # answers what it draws.
            if abscissa not in destinations:
                continue
            if not self.imas_viz_api.figureDrawsSameCurveAxis(figureKey,
                                                              self.treeNode,
                                                              tensor=True):
                continue
            destinations[abscissa].append(figureKey)
        if not destinations:
            return None

        # Every menu here is a Python-owned QMenu the pop-up would otherwise drop
        # with the local variable that made it -- the dangling submenu T0 removed.
        # The heading names the abscissa, so a line under it needs no suffix
        # saying which abscissa its sliders belong to: they are the heading's.
        self.exploreTensorMenus = []
        first = None
        for abscissa, figureKeys in destinations.items():
            menu = QMenu('Explore this tensor along ' + axisPhrase(abscissa),
                         parentMenu)
            self.exploreTensorMenus.append(menu)
            first = first if first is not None else menu
            if parentMenu is not None:
                # Hanging it here, because the constructor only sets the Qt
                # parent: nothing put the submenu into the pop-up. Asked to hang
                # itself, it keeps its place in the order: the two abscissa
                # entries, these ones, then the windows.
                parentMenu.addMenu(menu)
            menu.setIcon(GlobalIcons.getCustomQIcon(QApplication, 'plotSingle'))
            menu.setToolTip('Draw this quantity on a figure of curves with a '
                            'slider per array that holds it, starting at the '
                            'element the tree is on')
            actionNew = QAction(GlobalIcons.getCustomQIcon(QApplication, 'new'),
                                'New', self)
            # The heading is a promise about the abscissa, so the figure it opens
            # has to run along it: asked with no opinion, a quantity of the
            # dynamic array would settle on the clock under a heading naming its
            # coordinate, and the sliders would be the clock's leftovers.
            actionNew.triggered.connect(partial(self.exploreTensorCommand,
                                                intoFigureKey=None,
                                                alongTime=abscissa == TIME))
            menu.addAction(actionNew)
            for figureKey in figureKeys:
                action = QAction(figureKey, self)
                action.triggered.connect(partial(self.exploreTensorCommand,
                                                 intoFigureKey=figureKey,
                                                 alongTime=abscissa == TIME))
                menu.addAction(action)
        return first

    def actionSelectOrUnselectSignalNode(self):
        """Set action to select/unselect signal node.

        Asked of the view's selection, which is what every plot command reads.
        The flag this used to ask (`infoDict['isSelected']`) was a second record
        of the same fact, written by the selection commands beside it and never
        cleared when the selection was: measured, a node the selection had lost
        was still offered as "Unselect ...", and the entry it triggered answered
        with a KeyError instead of clearing the flag.
        """
        s = ''
        if QVizSelectNodes(self.dataTreeView,
                           self.treeNode).isSelected(self.treeNode):
            # If the node is selected, show unselect menu
            s = 'Unselect '
            # Bitmap icon
            icon = GlobalIcons.getCustomQIcon(QApplication, 'unselect')
        else:
            # The node is unselected, show select menu
            s = 'Select '
            # Bitmap icon
            icon = GlobalIcons.getCustomQIcon(QApplication, 'select')

        # Set action for selection/unselection of the node
        action = QAction(icon, s + self.signalNodeName + '...', self)
        action.triggered.connect(self.selectOrUnselectSignal)

        return action

    def actionSelectAllSignalNodesFromSameAOS(self):
        # Set action for selection of all signals from the same array of
        # structures
        icon = GlobalIcons.getCustomQIcon(QApplication, 'selectAOS')
        action = QAction(icon, 'Select all nodes from the same AOS', self)
        action.triggered.connect(
            self.selectAllSignalsFromSameAOS)
        # TODO
        # Set bitmap to menu item

        return action

    def menuSetCoordinate1DNode(self):
        """Set menu for setting the coordinate1 (under the mouse selected) 1D node.

        Offers the dictionary's coordinate, the substitutes the walk
        harvested (the other references of an `OR` declaration, the
        declared substitutes and the grid-mates of the coordinate), and
        `1..N` for an index axis. An alternative is applied only once the
        case holds values for it at this node's position: a substitute
        that is empty in the loaded IDS is refused by name in the log,
        and the coordinate stays where it was.
        """
        menu = QMenu('Set coordinate1 of ' + self.signalNodeName + ' to ', self.contextMenu)
        default_coordinate = self.treeNode.default_coordinates.get(0)

        if default_coordinate is not None:
            action_setDefaultCoordinate = QAction(default_coordinate, self)
            action_setDefaultCoordinate.triggered.connect(self.default_setCoordinate1)
            menu.addAction(action_setDefaultCoordinate)

        for alternative in self.treeNode.getCoordinateAlternatives(1):
            action = QAction(alternative, self)
            action.triggered.connect(partial(self.setCoordinate1, alternative))
            menu.addAction(action)

        action_setCoordinate = QAction('1..N', self)
        action_setCoordinate.triggered.connect(partial(self.setCoordinate1, '1..N'))
        menu.addAction(action_setCoordinate)
        return menu

    def default_setCoordinate1(self):
        self.treeNode.setDefaultCoordinate(1)
        self.plotPreviewSignalCommand()

    def setCoordinate1(self, alternative_coordinate):
        if alternative_coordinate not in ('1..N', '1...N'):
            try:
                self._coordinateValuesOf(alternative_coordinate)
            except ValueError as error:
                logging.getLogger(self.dataTreeView.uri).error(str(error))
                return
        self.treeNode.setCoordinate(1, alternative_coordinate)
        self.plotPreviewSignalCommand()

    def _coordinateValuesOf(self, candidate):
        """The values an alternative coordinate holds at this node's position.

        A substitute is offered on the strength of the dictionary, but the
        case may hold nothing for it at this node's slice -- a grid that
        was never written, an occurrence that stopped short. The candidate
        is evaluated the way `coordinateValues` evaluates the current
        coordinate, and refused by name when it cannot be read or holds
        no value: a coordinate with no values draws an axis of nothing.
        """
        path = self.treeNode.evaluatePath(candidate)
        if self.treeNode.time_dependent(candidate):
            path = path.replace('[itime]', '[' + str(self.treeNode.timeValue()) + ']')
        try:
            value = self.treeNode.resolvePath(self.treeNode.getIDSName() + '.' + path)
        except Exception as error:
            raise ValueError('Cannot set coordinate1 of %s to %s: the case does '
                             'not hold it at this position (%s: %s)'
                             % (self.signalNodeName, candidate,
                                type(error).__name__, error))
        try:
            filled = len(value) > 0
        except TypeError:
            filled = False
        if not filled:
            raise ValueError('Cannot set coordinate1 of %s to %s: it holds no '
                             'value at this position.'
                             % (self.signalNodeName, candidate))
        return value

    def menuPlotCurrentSignalNode(self, parentMenu=None, standalone=True):
        """The menu that plots the node the right click was built on.

        One menu for every shape. The command behind 'New' picks the frame from
        the axes the read would walk, so what used to be three menus -- one per
        leaf shape the dictionary spells -- is one entry now, and the submenu
        lists the frames that command can actually fill: the windows the old
        path used to hand out are gone with it, so the only kind offered here is
        the one this command builds and knows how to fill.

        Arguments:
            parentMenu (QMenu) : the menu to hang the node's stand-alone entries
                                 from. They belong to the context menu, not to
                                 this submenu -- but they are handed by the
                                 caller, because reading self.contextMenu made this
                                 method work only after buildContextMenu had run.
            standalone (bool)  : whether the node's stand-alone entries -- the
                                 abscissa items and the tensor heading -- are
                                 added from this call. The tensor view adds them
                                 itself, in the order it wants, and then asks for
                                 the window menu alone: a call that both added
                                 them and asked for the menu would show each one
                                 twice in the same pop-up.
        """
        # The questions the node answers before any window is picked: run along
        # time, run along its own coordinate, or explore the arrays that hold it.
        # They hang off the pop-up because neither answer needs a window chosen --
        # the submenu built below is the one that asks which window. The tensor
        # entry is a submenu of its own for the same reason: it asks *which
        # figure*, and a tensor is not tied to a new window.
        action_plotTime = self.actionPlotAsFunctionOfTime()
        if standalone and action_plotTime is not None \
                and parentMenu is not None:
            parentMenu.addAction(action_plotTime)
        action_plotCoordinate = self.actionPlotAsFunctionOfCoordinate()
        if standalone and action_plotCoordinate is not None \
                and parentMenu is not None:
            parentMenu.addAction(action_plotCoordinate)
        if standalone and parentMenu is not None:
            self.menuExploreThisTensor(parentMenu)

        menu = QMenu('Plot ' + self.signalNodeName + ' to', parentMenu)
        if parentMenu is None:
            # Parentless menus are owned by Python: held here, a caller that
            # builds this menu on its own still has something to click.
            self.plotMenu = menu
        menu.setIcon(GlobalIcons.getCustomQIcon(QApplication, 'plotSingle'))

        # Built as a child of the menu it belongs to: the QMenu that addMenu()
        # makes from a title is owned by Python, which is the dangling submenu T0
        # removed from the *Windows* menu -- there to look at, gone to click.
        #
        # The submenu is named after the frame the entry is about to open, since
        # the two frames answer different questions and nothing else in the menu
        # says which window is coming. A quantity with two axes to draw needs the
        # image frame, and that frame holds one quantity per figure, so no window
        # is already open that its axes could join: 'New' is the whole menu. Which
        # frame it is comes from the axes alone -- curveAbscissae() answers nothing
        # as soon as the leaf has more than one axis of its own -- because the
        # answer that measures values, plottedAxes(), would extract a tensor for a
        # right click that may never draw anything.
        plotting = QVizNodePlotting(self.treeNode)
        abscissae = plotting.curveAbscissae()
        frameType = 'Figure' if abscissae else 'Image'
        menu_frame = QMenu(frameType, menu)
        menu_frame.setIcon(GlobalIcons.getCustomQIcon(QApplication, frameType))
        menu.addMenu(menu_frame)

        # Add action to plot the signal data to a new figure
        icon_new = GlobalIcons.getCustomQIcon(QApplication, 'new')
        action_plotNewFigure = QAction(icon_new, 'New', self)
        action_plotNewFigure.triggered.connect(self.plotSignalCommand)
        menu_frame.addAction(action_plotNewFigure)

        for figureKey in self.imas_viz_api.GetFiguresKeys(
                figureType=FigureTypes.CURVEPLOTTYPE):

            # Add menu item to add plot to specific existing figure. A figure has
            # one abscissa, settled by the first curve drawn in it, and it is the
            # figure that is asked whether this quantity can be read along it --
            # not a spelling of this quantity's own axis, which is what used to
            # answer "no" for two quantities of one and same array. A quantity
            # with more than one axis of its own has no abscissa to share: it is
            # a picture, not a curve.
            if not abscissae:
                continue
            if not self.imas_viz_api.figureDrawsSameCurveAxis(figureKey,
                                                              self.treeNode):
                continue

            # Get figure number out from the figureKey string
            # (e.g. 'SlicesPlot1' -> 1)
            id_Fig = self.imas_viz_api.getFigureKeyNum(figureKey,
                                                       FigureTypes.CURVEPLOTTYPE)
            # Set action
            action_addSignalPlotToFig = QAction(figureKey, self)
            action_addSignalPlotToFig.triggered.connect(
                partial(self.addSignalPlotToFig, id_Fig))
            # Add to submenu
            menu_frame.addAction(action_addSignalPlotToFig)

        return menu

    def menuUnselectSignalNodes(self):
        """Set menu for selected signal nodes unselection.
        """

        # Set menu
        menu = QMenu('Unselect Nodes', self.contextMenu)
        menu.setIcon(GlobalIcons.getCustomQIcon(QApplication,
                                                'unselectMultiple'))
        # Set disables as default
        menu.setDisabled(True)

        # If selected signals list exists, set actions for unselection of all
        # selected signals and enable the menu item
        if len(self.dataTreeView.selectedSignalsDict) > 0:
            menu.setDisabled(False)

            # Add menu item to unselect all signals - This/Current DTV
            icon_thisDTV = GlobalIcons.getCustomQIcon(QApplication, 'thisDTV')
            action_onUnselectSignals = QAction(icon_thisDTV,
                                               'This IMAS Database',
                                               self)
            action_onUnselectSignals.triggered.connect(
                partial(self.onUnselectSignals, False))
            # Add to submenu
            menu.addAction(action_onUnselectSignals)

            # Add menu item to unselect all signals - All DTVs
            icon_allDTV = GlobalIcons.getCustomQIcon(QApplication, 'allDTV')
            action_onUnselectSignalsAll = QAction(icon_allDTV,
                                                  'All IMAS Databases', self)
            action_onUnselectSignalsAll.triggered.connect(
                partial(self.onUnselectSignals, True))
            # Add to submenu
            menu.addAction(action_onUnselectSignalsAll)
            # TODO
            # Set bitmap to menu item

        return menu

    def menuPlotSelectedSignalNodes(self, parentMenu):
        """Set menu for handling plotting a selection of signal nodes.
        """

        menu = QMenu('Plot selected nodes to', parentMenu)
        menu.setIcon(GlobalIcons.getCustomQIcon(QApplication, 'plotMultiple'))
        menu.setDisabled(True)
        menu.setObjectName('Plot selected nodes to')

        if len(self.dataTreeView.selectedSignalsDict) > 0:
            menu.setDisabled(False)

            # One entry per intent, not two. This branch built its windows
            # through the old frame factory and hid them behind
            # shareSameCoordinates, while a second branch just below drew the
            # same selection through the tensor read -- two entries, two key
            # namespaces, two answers for one gesture. A user selects quantities
            # and not figure types, so the command picks the frame: a curve
            # figure for what has one axis to draw, one window per picture. And
            # there is nothing left to gate: the gate kept one slider group from
            # mixing quantities with different coordinates, and each quantity now
            # carries the controls for the axes its frame leaves out.
            #
            # Submenus built as QMenu(title, parent) -- the dangling submenu T0
            # removed from the *Windows* menu.
            subMenu_figure = QMenu('Figure', menu)
            subMenu_figure.setIcon(GlobalIcons.getCustomQIcon(QApplication,
                                                              'Figure'))
            menu.addMenu(subMenu_figure)

            subMenu_figure_new = QMenu('New', subMenu_figure)
            subMenu_figure_new.setIcon(GlobalIcons.getCustomQIcon(QApplication,
                                                                  'new'))
            subMenu_figure.addMenu(subMenu_figure_new)

            icon_thisDTV = GlobalIcons.getCustomQIcon(QApplication, 'thisDTV')
            icon_allDTV = GlobalIcons.getCustomQIcon(QApplication, 'allDTV')

            # --------------------------------------------------------------
            # Add menu item to plot selected signals to single
            # plot - This DTV, then all DTVs
            for icon, label, all_DTV in ((icon_thisDTV, 'This IMAS Database',
                                          False),
                                         (icon_allDTV, 'All IMAS Databases',
                                          True)):
                action_figure = QAction(icon, label, self)
                action_figure.triggered.connect(
                    partial(self.plotSelectedSignals, all_DTV))
                subMenu_figure_new.addAction(action_figure)

            for figureKey in self.imas_viz_api.GetFiguresKeys(
                    figureType=FigureTypes.CURVEPLOTTYPE):

                # Only the frames this command can fill. A picture window holds
                # one quantity, with its colour scale and its controls, so it is
                # not offered here -- and no other prefix is offered either,
                # because the kind that used to answer this entry was drawn by
                # a path no gesture reaches any more.
                id_Fig = self.imas_viz_api.getFigureKeyNum(figureKey,
                                                           FigureTypes.CURVEPLOTTYPE)
                subMenu_figure_existing = QMenu(figureKey, subMenu_figure)
                subMenu_figure.addMenu(subMenu_figure_existing)
                for icon, label, all_DTV in ((icon_thisDTV,
                                              'This IMAS Database', False),
                                             (icon_allDTV, 'All IMAS Databases',
                                              True)):
                    action_figure_existing = QAction(icon, label, self)
                    action_figure_existing.triggered.connect(
                        partial(self.addSelectedSignalsPlotToFig, id_Fig,
                                all_DTV))
                    subMenu_figure_existing.addAction(action_figure_existing)

            # ------------------------------------------------------------------

            # TablePlotView: one panel per quantity, each read on the axes it
            # sits on. Two strategies stay because the user is the one who says
            # whether a quantity in a dynamic array is followed along time or
            # along its own coordinate; 'DEFAULT' leaves that answer to the read
            # per quantity, which is what lets a selection mixing coordinates
            # come out with one labelled panel each.
            #
            # The gate this branch used to hide behind -- do these signals share
            # coordinates? -- is gone: a panel shares nothing, so there is
            # nothing to agree on. Measured on the old window, that gate returned
            # False for a selection it drew correctly anyway.
            subMenu_TPV = QMenu('TablePlotView', menu)
            subMenu_TPV.setIcon(GlobalIcons.getCustomQIcon(QApplication, 'TPV'))
            menu.addMenu(subMenu_TPV)

            for title, plotAxis in (("New (default axis)", 'DEFAULT'),
                                    ("New ('TIME' axis)", 'TIME')):
                subMenu_TPV_new = QMenu(title, subMenu_TPV)
                subMenu_TPV_new.setIcon(GlobalIcons.getCustomQIcon(QApplication,
                                                                   'new'))
                subMenu_TPV.addMenu(subMenu_TPV_new)
                for icon, label, all_DTV in ((icon_thisDTV,
                                              'This IMAS Database', False),
                                             (icon_allDTV,
                                              'All IMAS Databases', True)):
                    action_TPV = QAction(icon, label, self)
                    action_TPV.triggered.connect(
                        partial(self.onPlotToTablePlotView, all_DTV=all_DTV,
                                configFile=None, plotAxis=plotAxis))
                    subMenu_TPV_new.addAction(action_TPV)

            # ------------------------------------------------------------------
            # StackedPlotView: the same panels as the table, stacked in one
            # column against one abscissa. The two strategies stay for the same
            # reason as above; what differs is that the abscissa is shared here,
            # so the command refuses by name a quantity the read would take
            # along another axis, and sends the user to TablePlotView.
            #
            # The gate this branch hid behind -- do these signals share
            # coordinates? -- is gone. Measured, it answered False for the very
            # selection the old window drew, and it picked which of the four
            # entries asked for the time axis: three of them asked for it
            # whatever the selection was.
            subMenu_SPV = QMenu('StackedPlotView', menu)
            subMenu_SPV.setIcon(GlobalIcons.getCustomQIcon(QApplication, 'SPV'))
            menu.addMenu(subMenu_SPV)

            for title, plotAxis in (("New (default axis)", 'DEFAULT'),
                                    ("New ('TIME' axis)", 'TIME')):
                subMenu_SPV_new = QMenu(title, subMenu_SPV)
                subMenu_SPV_new.setIcon(GlobalIcons.getCustomQIcon(QApplication,
                                                                   'new'))
                subMenu_SPV.addMenu(subMenu_SPV_new)
                for icon, label, all_DTV in ((icon_thisDTV,
                                              'This IMAS Database', False),
                                             (icon_allDTV,
                                              'All IMAS Databases', True)):
                    action_SPV = QAction(icon, label, self)
                    action_SPV.triggered.connect(
                        partial(self.onPlotToStackedPlotView, all_DTV=all_DTV,
                                plotAxis=plotAxis))
                    subMenu_SPV_new.addAction(action_SPV)


        return menu

    # The Show/Hide and Delete builders that used to sit here are gone: the open
    # windows of a run are one list, case views and figures together, and it is
    # drawn by ``QVizWindowMenu`` on the *Windows* menu of the application bar
    # and of each shot view. Two copies of that walk -- one here, one on the
    # "Plot windows" menu bar of the view -- is how a kind of window could be
    # on one menu and not the other.

    def selectSignal(self):
        QVizSelectNodes(self.dataTreeView, self.treeNode).execute()

    @Slot()
    def selectOrUnselectSignal(self):
        QVizSelectNodes(self.dataTreeView, self.treeNode).execute()

    @Slot(bool)
    def onUnselectSignals(self, all_DTV=False):
        """Unselect all signals (single or all DTVs)."""
        QVizSelectNodes(self.dataTreeView, all_DTV=all_DTV).unselectAll()

    @Slot()
    def selectAllSignalsFromSameAOS(self):
        QVizSelectNodes(self.dataTreeView, self.treeNode).sameAos()

    @Slot()
    def plotSignalCommand(self):
        """Draw the node the menu was built on, in the frame its axes call for."""
        self.plotNodeCommand()

    def plotAlongTimeCommand(self):
        """Draw the node the menu was built on as a history along time."""
        self.plotNodeCommand(alongTime=True)

    def plotAlongCoordinateCommand(self):
        """Draw the node the menu was built on along its own coordinate.

        The profile the manual draws from a quantity of the dynamic array, and
        the reading the preview panel already answers. It asks for the abscissa of
        a figure that has none yet: an open figure has one, and it decides.
        """
        self.plotNodeCommand(alongTime=False)

    def exploreTensorCommand(self, intoFigureKey=None, alongTime=None):
        """Walk the tensor that holds the node, on a figure of curves.

        The element entries above draw one element and fix the arrays around it;
        this asks the other question, so the figure opens at the element the tree
        is standing on and the user walks the arrays from there. `intoFigureKey`
        is the open figure the menu offered: a slider drives the curves of the
        array it names only, so a figure whose arrays differ from this tensor's
        takes it in with its own slider beside the ones it already holds, and
        only an abscissa the quantity cannot run along keeps it out -- the frame
        still saying so by name before a window is opened.

        `alongTime` carries the abscissa the heading of the entry names. Which
        arrays a figure leaves out is that abscissa's doing, so an entry titled
        along a coordinate that let the figure settle on its default would put one
        abscissa's arrays under the sliders it promises for another.
        """
        self.plotNodeCommand(intoFigureKey=intoFigureKey, tensor=True,
                             alongTime=alongTime)

    def plotNodeCommand(self, alongTime=None, intoFigureKey=None, tensor=False):
        """Run the one-node command and show what it drew.

        The frame is embedded only once it holds something, so a node the read
        cannot answer for costs no window; and an open figure is not embedded
        again, which is how one window ends up inside two subwindows.

        No entry of this menu asks for the abscissa to be anything but the
        figure's: *New* leaves the figure's own rule standing -- the history for
        a quantity of the dynamic array, as the manual draws it -- and the two
        entries that name an abscissa (*as a function of time*, *as a function of
        <coordinate>*) are the only ones stating which curve to open. Asked for a
        quantity whose coordinate is a time base, the second has nothing to say
        and is not built.
        """
        command = QVizPlotOneNode(dataTreeView=self.dataTreeView,
                                  treeNode=self.treeNode,
                                  intoFigureKey=intoFigureKey,
                                  alongTime=alongTime,
                                  tensor=tensor)
        plotWidget = command.execute()
        if plotWidget is None:
            # The reason is in the log panel of this shot view already.
            return
        if command.builtFigure:
            self.imas_viz_api.addPlotWidgetToMDI(plotWidget)
        plotWidget.show()

    def plotPreviewSignalCommand(self):
        """Show preview plot.
        """
        try:
            # The panel answers for the node it is handed: it decides from the
            # axes the read would walk, draws what they allow, and says which
            # refusal it made. Nothing here has to know how big the leaf is.
            QVizPreviewPlot.forView(self.dataTreeView).showNode(self.treeNode)

        except ValueError as e:
            logging.getLogger(self.dataTreeView.uri).error(str(e))

    # @Slot(bool)
    def plotSelectedSignals(self, all_DTV=True, intoFigureKey=None):
        """Plot the selected nodes, in the frame each quantity needs.

        The old entry asked the api for a figure and embedded it in the MDI area
        before anything had been read, so a selection that could not be read still
        cost the user a window to close -- and an empty selection died on a
        `str(e)` written outside any except. Here the command reads first and
        builds whatever the selection needs: one curve figure for the quantities
        with one axis to draw, one window per picture. Only the frames it built
        are embedded, so adding to a figure already on screen does not embed it a
        second time.

        Arguments:
            all_DTV (bool) : Whether to consider the current or all DTVs.
            intoFigureKey (str) : an open curve figure to add the selection to.
        """
        if len(self.dataTreeView.selectedSignalsDict) == 0:
            # Not an error to report through the exception path: the menu holds
            # this entry disabled when nothing is selected, so reaching here means
            # the selection went away between the menu and the click.
            logging.getLogger(self.dataTreeView.uri).error("No selection found.")
            return
        try:
            command = QVizPlotAsSlices(dataTreeView=self.dataTreeView,
                                       all_DTV=all_DTV,
                                       intoFigureKey=intoFigureKey)
            for plotWidget in command.execute():
                self.imas_viz_api.addPlotWidgetToMDI(plotWidget)
        except ValueError as e:
            logging.getLogger(self.dataTreeView.uri).error(str(e))

    @Slot(bool)
    def onPlotToTablePlotView(self, all_DTV=False, configFile=None,
                              plotAxis=None):
        """Plot selected nodes from single/all opened DTVs to a Table Plot View.

        The command reads the quantities first and gives each one a panel of its
        own, read on the axes it actually sits on; the old path built the window
        before reading anything, so a selection that could not be read still cost
        the user a window to close, and a quantity with two axes to draw either
        died on the read or came back as a curve of one of its elements.

        Arguments:
            all_DTV (bool) : Whether to consider the current or all DTVs.
            configFile (str) : a saved plot configuration: it names the
                               quantities by path instead of taking them from
                               the selection.
            plotAxis (str) : 'TIME' to read every quantity along time, anything
                             else to let the read answer per quantity.
        """
        try:
            command = QVizPlotAsTable(dataTreeView=self.dataTreeView,
                                      all_DTV=all_DTV,
                                      plotAxis=plotAxis,
                                      configFile=configFile)
            frame = command.execute()
            if frame is not None:
                self.imas_viz_api.addPlotWidgetToMDI(frame)
        except ValueError as e:
            logging.getLogger(self.dataTreeView.uri).error(str(e))

    @Slot(bool)
    def onPlotToStackedPlotView(self, all_DTV=False, plotAxis='TIME'):
        """Plot selected nodes from single/all opened DTVs to a Stacked Plot View.

        The command reads the quantities first, then stacks one panel per
        quantity against the abscissa the first one gives: the old path built the
        window before reading anything, so an unreadable selection still cost the
        user a registered window with no plot in it, and a quantity the window
        could not share was drawn against another quantity's abscissa and
        labelled with it.

        The default stays 'TIME' because that is what the scripting entry has
        always asked for; the menu says which of the two strategies it wants.

        Arguments:
            all_DTV (bool) : Whether to consider the current or all DTVs.
            plotAxis (str) : 'TIME' to read every quantity along time, anything
                             else to let the read answer per quantity.
        """
        try:
            command = QVizPlotAsStacked(dataTreeView=self.dataTreeView,
                                        all_DTV=all_DTV,
                                        plotAxis=plotAxis)
            frame = command.execute()
            if frame is not None:
                self.imas_viz_api.addPlotWidgetToMDI(frame)
        except ValueError as e:
            logging.getLogger(self.dataTreeView.uri).error(str(e))

    @Slot(int)
    def addSignalPlotToFig(self, numFig):
        """Add the node the menu was built on to a figure that is already open.

        Arguments:
            numFig (int) : Number identification of the existing figure.
        """
        # The number is read back in the namespace of the frames this command
        # fills, which is the namespace the submenu listed them from.
        self.plotNodeCommand(
            intoFigureKey=self.imas_viz_api.GetFigureKey(
                str(numFig), FigureTypes.CURVEPLOTTYPE))

    @Slot(int)
    def addSelectedSignalsPlotToFig(self, numFig, all_DTV=False):
        """Add the selected nodes to an already open curve figure.

        Arguments:
            numFig (int) : Number identification of the existing figure.
            all_DTV (bool) : Whether to consider the current or all DTVs.
        """
        # The figure the entry listed is one of the frames this command builds:
        # the entry is built from the curve kind, so the key it names is a key
        # this command can fill.
        try:
            self.plotSelectedSignals(
                all_DTV=all_DTV,
                intoFigureKey=self.imas_viz_api.GetFigureKey(
                    str(numFig), FigureTypes.CURVEPLOTTYPE))
        except ValueError as e:
            logging.getLogger(self.dataTreeView.uri).error(str(e))

    # The show/hide and delete slots that used to follow went with the menus that
    # fed them. ``QVizWindowMenu`` acts on the window itself, addressed through
    # ``Viz_API.showHideWindow`` and ``closeWindow``, so a menu line no longer has
    # to take a number back out of a figure key to find the window it stands for.
