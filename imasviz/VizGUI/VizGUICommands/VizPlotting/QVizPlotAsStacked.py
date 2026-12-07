# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The command that fills a Stacked Plot View.

One panel per selected quantity, stacked in a column and read against the same
abscissa -- which is the whole difference with a Table Plot View, and the reason
this command refuses quantities by name instead of drawing them. The old path
built the window first and read whatever came back through
``Viz_API.GetSignal``, so a quantity the window could not share came out as a
curve measured along another quantity's axis, and a quantity with two axes to
draw died on the read leaving a registered window with nothing in it.

The abscissa is a strategy the menu offers ('TIME', or the default the read
answers per quantity), but it is applied once: the first quantity that gives a
curve fixes the axis, and everything after it has to run along that one. The
refusal names both axes and points at TablePlotView, because a user who selected
two quantities on different coordinates is not doing anything wrong -- they are
in the wrong window.
"""

import logging

from imasviz.VizUtils import FigureTypes
from imasviz.VizGUI.VizGUICommands.QVizAbstractCommand import QVizAbstractCommand
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizStackedPlot import QVizStackedPlot


class QVizPlotAsStacked(QVizAbstractCommand):
    """One panel per quantity, in a column that shares one abscissa."""

    FIGURE_TYPE = FigureTypes.STACKEDPLOTTYPE

    def __init__(self, dataTreeView, all_DTV=False, plotAxis='TIME',
                 figureKey=None, rows=None, intoFigureKey=None):
        """
        Arguments:
            all_DTV   (bool) : draw the selection of this view, or of every
                               opened view.
            plotAxis  (str)  : 'TIME' to read every quantity along time --
                               which is what the scripting entry has always
                               asked for -- anything else for the default
                               strategy, answered per quantity by the read.
            figureKey (str)  : the key the window is to carry, for a session put
                               back under the names its file gave its windows.
            rows       (dict) : restricts which rows a two-axis panel draws --
                               the axis its rows walk, named at the 0-based
                               indices to keep (`{"energy_band": [0, 1, 2]}`).
                               A panel that does not walk the named axis draws
                               every row; a `rows` no panel walked is refused
                               by name rather than drawn as every row beside a
                               restriction that did nothing.
            intoFigureKey (str) : an open Stacked Plot View to add the panels
                               to, instead of opening one. The quantities are
                               read from this command's view -- the case the
                               paths belong to -- and stacked under the ones
                               the window already holds, which may be panels
                               of another case: a panel holds its own node.
                               A refused call takes its panels back out of the
                               window and leaves it as it was; a window this
                               command did not draw is never deleted. The
                               abscissa discipline stands: a quantity read
                               along another axis is refused by the window,
                               by name, and costs the rest of the call
                               nothing.
        """
        self.api = dataTreeView.imas_viz_api
        self.all_DTV = all_DTV
        self.plotAxis = plotAxis
        self.figureKey = figureKey
        self.rows = rows
        self.intoFigureKey = intoFigureKey
        self.figure = None
        QVizAbstractCommand.__init__(self, dataTreeView, None)

    def execute(self):
        """Fill one window with a panel per quantity, and show it.

        Returns the frame, or None when none of the quantities could be drawn:
        the caller then has nothing to embed, and the reason is in the log.
        """
        quantities = self.quantities()
        if not quantities:
            raise ValueError('Nothing to plot: no selected node to draw.')

        self.figure = self.newFigure()
        # The panels this call adds: what a merge is judged by, and what a
        # refused merge takes back out. Zero for a new window, which is why
        # the two readings below differ only in what a refusal costs.
        addedFrom = self.figure.panelCount()
        addedCurves = 0
        for dtv, node, entry in quantities:
            addedCurves += self.plotNode(dtv, node, entry)
        added = self.figure.panels()[addedFrom:]

        # The window is the user's: a call that added no curve to it is
        # refused and takes its panels back out, leaving the window the state
        # it had. This is judged before `rows` -- a call whose quantities all
        # raised was refused for those reasons, named in the log (a stacked
        # window refuses a quantity read along another abscissa that way), and
        # a `rows` verdict on panels that never drew would name the wrong
        # fault. `isDrawing` cannot judge the merge -- the window was already
        # drawing before it -- so the count of what this call drew is the
        # answer.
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
        call. A refused merge takes them back out (`QVizStackedPlot.takeBack`):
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

    def quantities(self):
        """[(view, node, selection entry)] for the quantities to draw."""
        return [(dtv, node, self.selectionEntryOf(dtv, node))
                for dtv in self.views() for node in self.selectedNodes(dtv)]

    def views(self):
        return self.api.DTVlist if self.all_DTV else [self.dataTreeView]

    @staticmethod
    def selectedNodes(dtv):
        return [entry['QTreeWidgetItem'] for entry in dtv.selectedSignalsDict.values()]

    @staticmethod
    def selectionEntryOf(dtv, treeNode):
        return dtv.selectedSignalsDict.get(dtv.dataSource.dataKey(treeNode))

    def plotNode(self, dtv, treeNode, entry):
        """Add one quantity to the column. Returns how many curves it holds."""
        try:
            drawn = self.figure.plot(treeNode,
                                     as_function_of_time=self.alongTime(),
                                     rows=self.rows)
        except Exception as e:
            # A quantity this window cannot share must not cost the user the
            # rest of the selection, and must not be drawn wrong either: the
            # frame says which axis it would have run along and why that is not
            # the abscissa of this window.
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
        # The key is the name the *Windows* menu and its *Delete* sub-menu address
        # by, so a session that names one gets it: handing out the next key would
        # put the window of a restored session somewhere else than where its file
        # says it is.
        figureKey = self.api.FigureKeyFor(self.FIGURE_TYPE, self.figureKey)
        frame = QVizStackedPlot(title=figureKey)
        frame.figureKey = figureKey
        frame.dataTreeView = self.dataTreeView
        frame.setPlotAxis(self.plotAxis if self.plotAxis == 'TIME' else 'DEFAULT')
        self.api.figureframes[figureKey] = frame
        return frame

    def intoFigure(self):
        """The open window this call adds its panels to.

        The window is the user's, drawn by an earlier call or by hand: it is
        answered as it stands -- its view and its abscissa are not overwritten
        by this call's arguments -- and a refusal of this call takes its
        panels back out instead of deleting the window
        (`QVizStackedPlot.takeBack`).

        A key no window answers, and a key that answers a window of another
        kind, are both refused by name: the first names what the *Windows*
        menu lists, the second says which gesture the window it named takes.
        """
        frame = self.api.figureframes.get(self.intoFigureKey)
        if frame is None:
            raise ValueError(
                'No open figure "%s" to add these panels to: name a window '
                'the *Windows* menu lists (list_windows answers them), e.g. '
                'StackedPlotView:1.' % self.intoFigureKey)
        if not isinstance(frame, QVizStackedPlot):
            raise ValueError(
                '"%s" is not a stacked window: it is a %s. Stacked panels are '
                'added to a StackedPlotView (list_windows answers which are '
                'open), and the curves of a %s are added with '
                'plot(mode="single", into_figure_key=...).'
                % (self.intoFigureKey, type(frame).__name__,
                   type(frame).__name__))
        return frame
