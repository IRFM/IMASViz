# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The command that fills a Table Plot View.

Two inputs name the quantities: a selection, or a configuration file saved from
an earlier window. Both end up as one panel per quantity, read through the
tensor read -- the old command read the whole selection against one abscissa
through ``Viz_API.GetSignal`` and drew whatever came back, which is why a
quantity with two axes to draw either died on the read or came back as a curve
of one of its elements.

The abscissa stays a per-selection choice, because the menu offers it that way
("New (default axis)" and "New ('TIME' axis)"), but it is a *strategy*: the read
decides per quantity what that strategy means, so a selection mixing quantities
on different coordinates gets one panel each with its own labels rather than one
label for the whole window. That is also why the old gate on this entry -- do
these signals share coordinates? -- is gone: nothing here shares an abscissa, so
there is nothing to agree on.

A configuration file names the quantities by IDS path and occurrence, and they
are looked for in the tree as it stands: a path the tree does not hold is named
in the log rather than drawn from a guess. The file also says where each panel
sat in the table and along which abscissa the window was drawn, and both are put
back -- which the old reader never did, though the old writer recorded the place:
measured, a file naming (0, 0) and (1, 1) laid its panels at (0, 0) and (0, 1),
and a window drawn along time came back along two spatial coordinates. What an
older file carries besides that -- pen, symbols, axis ranges -- is not carried
over, and the command says so rather than letting the user find out by comparing
two windows.
"""

import logging

from imasviz.VizUtils import FigureTypes
from imasviz.VizGUI.VizConfigurations.QVizConfigurationFile import \
    QVizConfigurationFile
from imasviz.VizGUI.VizGUICommands.QVizAbstractCommand import QVizAbstractCommand
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizTablePlot import QVizTablePlot


class QVizPlotAsTable(QVizAbstractCommand):
    """One panel per quantity, from a selection or from a configuration file."""

    FIGURE_TYPE = FigureTypes.TABLEPLOTTYPE

    def __init__(self, dataTreeView, all_DTV=False, plotAxis=None,
                 configFile=None, configuration=None, figureKey=None,
                 columns=None, rows=None, intoFigureKey=None):
        """
        Arguments:
            all_DTV   (bool) : draw the selection of this view, or of every
                               opened view.
            plotAxis  (str)  : 'TIME' to read every quantity along time,
                               anything else for the default strategy -- which
                               the read answers per quantity, because only the
                               read knows whether this one has a time base.
                               Left out, a configuration file's own abscissa
                               decides; a saved window was drawn along one, and
                               applying it should give that window back.
            configFile (str) : a saved plot configuration: it names the
                               quantities by path and occurrence instead of
                               taking them from the selection.
            configuration    : a configuration already read, for whoever names
                               the same things in another file. A session file
                               holds the quantities of a Table Plot View and the
                               cell each panel sat in -- the same two answers a
                               plot configuration carries -- and the places only
                               survive if they reach this command as a
                               configuration, because laying them out again by
                               hand is how two panels ended up in one cell.
            figureKey  (str) : the key the new window is to carry, for a session
                               put back under the names its file gave them.
            columns    (int) : how many panels a row is to hold. Told, the
                               window keeps that width; told none, it answers
                               the width the page size gives it, which is what
                               a window drawn without a choice has always had,
                               and keeps it for the callers who pass nothing.
            rows       (dict) : restricts which rows a two-axis panel draws --
                               the axis its rows walk, named at the 0-based
                               indices to keep (`{"energy_band": [0, 1, 2]}`).
                               A panel that does not walk the named axis draws
                               every row; a `rows` no panel walked is refused
                               by name rather than drawn as every row beside a
                               restriction that did nothing.
            intoFigureKey (str) : an open Table Plot View to add the panels
                               to, instead of opening one. The quantities are
                               read from this command's view -- the case the
                               paths belong to -- and laid in the free cells
                               of that window, which may be a window of
                               another case: a panel holds its own node, so a
                               table of two shots is one table. A refused
                               call takes its panels back out of the window
                               and leaves it as it was; a window this command
                               did not draw is never deleted.
        """
        self.api = dataTreeView.imas_viz_api
        self.all_DTV = all_DTV
        self.plotAxis = plotAxis
        self.configFile = configFile
        self.configuration = configuration
        self.figureKey = figureKey
        self.columns = columns
        self.rows = rows
        self.intoFigureKey = intoFigureKey
        self.figure = None
        QVizAbstractCommand.__init__(self, dataTreeView, None)

    def execute(self):
        """Fill one window with a panel per quantity, and show it.

        Returns the frame, or None when the quantities named turned out to be
        undrawable: the caller then has nothing to embed, and the reason is
        already in the log.
        """
        quantities = self.quantities()
        if not quantities:
            raise ValueError(
                'Nothing to plot: %s.' % (
                    '"%s" names no quantity this tree can provide'
                    % self.source() if self.namesQuantities() else
                    'no selected node to draw'))

        self.figure = self.newFigure()
        # The panels this call adds: what a merge is judged by, and what a
        # refused merge takes back out. Zero for a new window, which is why
        # the two readings below differ only in what a refusal costs.
        addedFrom = self.figure.panelCount()
        addedCurves = 0
        for dtv, node, entry, place in quantities:
            addedCurves += self.plotNode(dtv, node, entry, place)
        added = self.figure.panels()[addedFrom:]

        # The window is the user's: a call that added no curve to it is
        # refused and takes its panels back out, leaving the window the state
        # it had. This is judged before `rows` -- a call whose quantities all
        # raised was refused for those reasons, named in the log, and a `rows`
        # verdict on panels that never drew would name the wrong fault.
        # `isDrawing` cannot judge the merge -- the window was already drawing
        # before it -- so the count of what this call drew is the answer.
        if self.intoFigureKey is not None:
            if addedCurves == 0:
                self.figure.takeBack(added)
                frame, self.figure = self.figure, None
                raise ValueError(
                    'Nothing to add: none of the quantities named gave a '
                    'value along an axis a panel can draw (the reason is in '
                    'the log of the case). The window "%s" is left as it was.'
                    % self.intoFigureKey)

        self.refuseUnusedRows(added)

        if self.intoFigureKey is not None:
            self.figure.show()
            return self.figure

        if not self.figure.isDrawing():
            self.api.DeleteFigure(figureKey=self.figure.figureKey)
            frame, self.figure = self.figure, None
            raise ValueError('Nothing to plot: none of the quantities named '
                             'gave a value along an axis a panel can draw.')
        self.figure.show()
        return self.figure

    def refuseUnusedRows(self, added=None):
        """A `rows` restriction no drawn panel walked is refused by name.

        The ask said "draw these rows and no others"; if no panel walks the
        axis `rows` names, the window would silently draw every row beside a
        restriction that did nothing -- a misspelled axis the user cannot see.
        Name the axes the panels actually walk so the ask can be corrected.

        A panel the read refused for its own reason is not this: its refusal is
        already named in it and in the log, and the window is short for that
        reason, not for a `rows` nothing answered. Only the panels that drew
        and walked no named axis are the silent no-op this refuses.

        `added` is the panels this call drew -- a merge is judged by those
        alone, the panels the window already held belonging to an earlier
        call. A refused merge takes them back out (`QVizTablePlot.takeBack`):
        the window is the user's, and a call that is refused owes it its state
        back, not a deletion.
        """
        if not self.rows:
            return
        panels = self.figure.panels() if added is None else added
        if any(getattr(p, 'rowsApplied', None) for p in panels):
            return
        if any(getattr(p, 'refusalText', None) for p in panels):
            return
        walked = sorted({p.rowAxis for p in panels
                         if getattr(p, 'rowAxis', None)})
        if self.intoFigureKey is not None:
            self.figure.takeBack(panels)
            frame, self.figure = self.figure, None
            raise ValueError(
                '"rows" names %s, but no panel drawn walks it: the panels of '
                'this window walk %s. Name the axis the rows walk, or leave '
                '"rows" out to draw every row. The window "%s" is left as it '
                'was.'
                % (sorted(str(key) for key in self.rows),
                   walked or ['a single curve each -- no row axis'],
                   self.intoFigureKey))
        self.api.DeleteFigure(figureKey=self.figure.figureKey)
        frame, self.figure = self.figure, None
        raise ValueError(
            '"rows" names %s, but no panel drawn walks it: the panels of this '
            'window walk %s. Name the axis the rows walk, or leave "rows" out '
            'to draw every row.'
            % (sorted(str(key) for key in self.rows),
               walked or ['a single curve each -- no row axis']))

    def namesQuantities(self):
        return self.configFile is not None or self.configuration is not None

    def source(self):
        """The file to name when a quantity named by it is not in the tree."""
        if self.configFile is not None:
            return self.configFile
        return self.configuration.path

    def quantities(self):
        """[(view, node, selection entry, place)] for the quantities to draw.

        `place` is the (row, column) a configuration said the panel sat at, or
        None to lay it in the next free slot.
        """
        if self.namesQuantities():
            return self.quantitiesFromConfiguration()
        return [(dtv, node, self.selectionEntryOf(dtv, node), None)
                for dtv in self.views() for node in self.selectedNodes(dtv)]

    def views(self):
        return self.api.DTVlist if self.all_DTV else [self.dataTreeView]

    @staticmethod
    def selectedNodes(dtv):
        return [entry['QTreeWidgetItem'] for entry in dtv.selectedSignalsDict.values()]

    @staticmethod
    def selectionEntryOf(dtv, treeNode):
        return dtv.selectedSignalsDict.get(dtv.dataSource.dataKey(treeNode))

    def quantitiesFromConfiguration(self):
        """The quantities a configuration names, found in this tree.

        The file is read by the format, so the two shapes this application has
        written are read the same way and a file that is not a configuration is
        refused with its own reason. A path the tree does not hold is named and
        skipped: loading an IDS is another command's job, and drawing a quantity
        that is not in the tree would invent a node the user cannot select, name
        or click.
        """
        if self.configuration is None:
            self.configuration = QVizConfigurationFile.read(self.configFile)
        self.refuseConfigurationStyling()
        if self.plotAxis is None and self.configuration.abscissa:
            self.plotAxis = self.configuration.abscissa

        quantities = []
        for quantity, path in zip(self.configuration.quantities,
                                  self.configuration.treePaths()):
            node = self.findNode(path, quantity.occurrence)
            if node is None:
                logging.getLogger(self.dataTreeView.uri).error(
                    '"%s" is named by "%s" but is not in this tree: load the '
                    'IDS it belongs to before applying the configuration.'
                    % (path, self.source()))
                continue
            quantities.append((self.dataTreeView, node,
                               {'QTreeWidgetItem': node,
                                'uri': quantity.uri or
                                       self.dataTreeView.dataSource.uri},
                               self.placeOf(quantity)))
        return quantities

    @staticmethod
    def placeOf(quantity):
        """(row, column) the file said this panel sat at, or None."""
        if quantity.row is None or quantity.column is None:
            return None
        return quantity.row, quantity.column

    def findNode(self, path, occurrence):
        for node in self.dataTreeView.signalsList:
            if node.getPath() == path and node.getOccurrence() == occurrence:
                return node
        return None

    def refuseConfigurationStyling(self):
        """Say what an old configuration file carries that is not applied.

        Not a silent omission: the user saved a window that looked a certain way
        and is about to be shown one that looks different. What is carried over
        is which quantities, where they sit in the table, and the abscissa they
        were read along.
        """
        if not self.configuration.styledPanels:
            return
        logging.getLogger(self.dataTreeView.uri).warning(
            '"%s" holds styling for %d panel(s) (pen, symbols, axis '
            'ranges): it is not applied. The quantities, their place in '
            'the table and the abscissa are taken from the file; the panels '
            'are drawn from the data.'
            % (self.configFile, self.configuration.styledPanels))

    def plotNode(self, dtv, treeNode, entry, place=None):
        """Give one quantity its panel. Returns how many curves it holds."""
        try:
            drawn = self.figure.plot(treeNode,
                                     as_function_of_time=self.alongTime(),
                                     place=place, rows=self.rows)
        except Exception as e:
            # The refusal of the read is held in the panel by the frame itself,
            # where the user is looking. This net is for a failure outside the
            # read -- a panel that could not be built -- and the page keeps
            # going with the rest of the selection either way.
            logging.getLogger(dtv.uri).error(str(e))
            return 0
        self.api.AddNodeToFigure(self.figure.figureKey,
                                 dtv.dataSource.dataKey(treeNode),
                                 (dtv.dataSource.uri, treeNode))
        self.figure.setSignalData(treeNode, entry)
        return drawn

    def alongTime(self):
        """None leaves the choice to the read, which asks the quantity."""
        return True if self.plotAxis == 'TIME' else None

    def newFigure(self):
        if self.intoFigureKey is not None:
            return self.intoFigure()
        figureKey = self.api.FigureKeyFor(self.FIGURE_TYPE, self.figureKey)
        frame = QVizTablePlot(title=figureKey)
        frame.figureKey = figureKey
        frame.dataTreeView = self.dataTreeView
        frame.setPlotAxis(self.plotAxis if self.plotAxis == 'TIME' else 'DEFAULT')
        # Told a width keeps it; told none stays on the width the page size
        # answers, which is what a window drawn without the choice always had.
        if self.columns is not None:
            frame.setColumns(self.columns)
        self.api.figureframes[figureKey] = frame
        return frame

    def intoFigure(self):
        """The open window this call adds its panels to.

        The window is the user's, drawn by an earlier call or by hand: it is
        answered as it stands -- its view, its abscissa and its width are not
        overwritten by this call's arguments -- and a refusal of this call
        takes its panels back out instead of deleting the window
        (`QVizTablePlot.takeBack`).

        A key no window answers, and a key that answers a window of another
        kind, are both refused by name: the first names what the *Windows*
        menu lists, the second says which gesture the window it named takes
        (a curve figure is added to with `plot(mode="single",
        into_figure_key=...)`, a table with this one).
        """
        frame = self.api.figureframes.get(self.intoFigureKey)
        if frame is None:
            raise ValueError(
                'No open figure "%s" to add these panels to: name a window '
                'the *Windows* menu lists (list_windows answers them), e.g. '
                'TablePlotView:1.' % self.intoFigureKey)
        if not isinstance(frame, QVizTablePlot):
            raise ValueError(
                '"%s" is not a table window: it is a %s. Table panels are '
                'added to a TablePlotView (list_windows answers which are '
                'open), and the curves of a %s are added with '
                'plot(mode="single", into_figure_key=...).'
                % (self.intoFigureKey, type(frame).__name__,
                   type(frame).__name__))
        return frame
