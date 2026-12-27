# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Draw one node from the tree, into the frame its axes call for.

The three entries that do this -- "Plot X to -> Figure -> New", the same with an
open figure picked from the submenu, and "Plot as function of time" -- all ended
in one command that asked a legacy plot widget for a window, read through it, and
drew two rows. Measured on this checkout with a quantity of two axes: the window
was created and registered first, then the read handed back a data-array handle
and `len()` on it raised TypeError, so the user got an empty figure named
Figure:1, no entry in the figure bookkeeping saying what was in it, and no word
in the log panel. A quantity of three axes was refused the same way. The time
entry read `dataTreeView.selectedItem` instead of the node the menu was built on,
and took the index to pin from `infoDict['i']` -- the loop letter of the first
enclosing array of structures -- so a quantity held by two of them was read at
the outer element, and a node the dictionary does not tag died on KeyError.

Here the read is asked how many axes it would draw, and the frame is opened only
once that answer exists: a refusal costs no window and says why in the log panel
of the shot view it came from. Two axes go to an image, one to a curve, and a
number with nothing around it but a time base is read along time -- which is what
the separate 0D entry used to mean. The node drawn is the node the menu was built
on, and the index pinned is the one the tree carries, because both come from the
node itself rather than from whatever happened to be selected.

The figure keys live in the namespaces the selection command uses (FigureTypes):
one bookkeeping for the frames the new path knows how to fill, so the
and Delete menus, the submenu here and the frames themselves cannot disagree.
"""

import logging

from imasviz.VizUtils import FigureTypes
from imasviz.VizGUI.VizGUICommands.QVizAbstractCommand import QVizAbstractCommand
from imasviz.VizDataAccess.QVizNodePlotting import QVizNodePlotting
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizImagePlot import QVizImagePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizStackedPlot import QVizStackedPlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizTablePlot import QVizTablePlot


class QVizPlotOneNode(QVizAbstractCommand):
    """One quantity, drawn in a curve figure or an image figure.

    This command owns no plot widget and reads through no plot widget: it asks
    the read what it drew, and the frame it builds carries the axes the read
    leaves out.
    """

    CURVE_FIGURE_TYPE = FigureTypes.CURVEPLOTTYPE
    IMAGE_FIGURE_TYPE = FigureTypes.IMAGEPLOTTYPE

    def __init__(self, dataTreeView, treeNode, intoFigureKey=None,
                 alongTime=None, tensor=False, figureKey=None, timeIndex=None,
                 namedIndices=None):
        """
        Arguments:
            treeNode       (QVizTreeNode) : the node to draw, never the selection.
            intoFigureKey      (str)      : an open figure to add to, or None for
                                            a figure of this quantity's own.
            alongTime        (bool)       : None for no opinion, which leaves the
                                            figure's own rule standing; True to
                                            read it as a history along time;
                                            False to read it along its own
                                            coordinate -- the other entry the
                                            Profiles plugin offers, and the
                                            manual keeps the two apart ("the time
                                            slider appears only for plots along
                                            the 'coordinate1' axis"). It asks a
                                            question of a figure that has no
                                            abscissa yet: an open figure has one,
                                            and it decides.
            tensor           (bool)       : draw the tensor that holds it, under a
                                            slider per pinned axis, instead of the
                                            one element the tree is standing on.
            figureKey          (str)      : the key the new figure is to carry,
                                            for a session being put back the way
                                            its file named its windows. Left None,
                                            the api hands out the next key.
        """
        self.api = dataTreeView.imas_viz_api
        self.intoFigureKey = intoFigureKey
        self.alongTime = alongTime
        self.tensor = tensor
        self.figureKey = figureKey
        # The slice of the dynamic time array a profile is drawn at (a time
        # value resolved by the caller to the nearest slice); None for no
        # opinion, which keeps the read at the slice the tree stands on.
        self.timeIndex = timeIndex
        # The axes the caller fixed to specific indices ({axis key: index});
        # None for no opinion. A named element drawn on top of a curve the figure
        # already holds of its leaf is a different element of that array: it is
        # frozen at its index instead of riding the leaf's shared control, which
        # is what keeps several named psi slices of one profile distinct instead
        # of all reading wherever the shared control sits (the last one named).
        self.namedIndices = namedIndices
        # Set when this command opened the figure itself: a frame that is already
        # on screen must not be embedded in a second subwindow.
        self.builtFigure = False
        QVizAbstractCommand.__init__(self, dataTreeView, treeNode)

    def execute(self):
        """Read the node and draw it. Returns the frame, or None when refused.

        The frame is returned and not shown, so the caller embeds it in the MDI
        area once it holds something: a node that cannot be read costs no window.
        """
        frame = None
        try:
            frame = self.frameFor()
            self.draw(frame)
        except Exception as e:
            # A quantity can carry more axes than any frame draws, a coordinate
            # the dictionary names can be missing from the shot, and neither is
            # a reason to leave an empty window on the screen.
            logging.getLogger(self.dataTreeView.uri).error(str(e))
            self.discardIfEmpty(frame)
            return None

        self.api.AddNodeToFigure(frame.figureKey,
                                 self.dataTreeView.dataSource.dataKey(self.treeNode),
                                 (self.dataTreeView.dataSource.uri, self.treeNode))
        return frame

    def frameFor(self):
        """The frame this quantity needs -- opened only once the read can answer.

        A two-axis quantity is a picture by default, but `alongTime=True`
        asks for the history: one curve per element of the non-time axis,
        all on the time abscissa. That is the reading the user asked for
        ("trace brightness en fonction du temps"), and it is a curve figure,
        not an image.
        """
        if self.intoFigureKey is not None:
            frame = self.api.figureframes.get(self.intoFigureKey)
            if frame is None:
                raise ValueError('No open figure "' + self.intoFigureKey +
                                 '" to add "' + self.path() + '" to.')
            if isinstance(frame, (QVizTablePlot, QVizStackedPlot)):
                # A curve asked of a window of panels used to reach `draw`,
                # which calls `frame.plot(...)` with the curve kwargs a panel
                # window does not take -- a TypeError out of a Qt call, not a
                # refusal with a way out in it. The window says what it is
                # and which gesture fills it: its panels are added with
                # plot(mode="table"/"stacked", into_figure_key=...), the
                # merge of its own kind.
                kind = ('table' if isinstance(frame, QVizTablePlot)
                        else 'stacked')
                raise ValueError(
                    '"%s" is a %s window, not a window of curves: its panels '
                    'are added with plot(mode="%s", into_figure_key=...). A '
                    'curve is added to a curve window (see list_windows), '
                    'e.g. Plot1.'
                    % (self.intoFigureKey, kind, kind))
            return frame

        plotting = QVizNodePlotting(self.treeNode)
        plotted = plotting.plottedAxes()
        if plotted == 0 and plotting.hasTimeAxis():
            # Nothing left to show in a picture: the only axis worth running
            # along is the time base, which is what the separate 0D entry did.
            plotted = 1
            self.alongTime = True
        if plotted == 0:
            raise ValueError('"' + self.path() + '" has no axis to draw along.')
        if plotted == 2:
            if self.alongTime:
                # A 2D leaf asked for its history is a curve figure: one
                # curve per element of the non-time axis, all on the time
                # abscissa. The bare plot (alongTime None/False) stays an
                # image -- that is the reading the user gets for "montre
                # l'image".
                return self.newFigure(self.CURVE_FIGURE_TYPE, QVizCurvePlot)
            return self.newFigure(self.IMAGE_FIGURE_TYPE, QVizImagePlot)
        return self.newFigure(self.CURVE_FIGURE_TYPE, QVizCurvePlot)

    def draw(self, frame):
        if isinstance(frame, QVizImagePlot):
            # An image reads across its pictures along one axis of the quantity;
            # asking it for a history would be asking for a curve. And asking it
            # to explore a tensor would be asking the pictures to move under a
            # slider they are already spread over.
            if self.tensor:
                raise ValueError('"' + self.path() + '" is drawn as pictures: '
                                 'exploring its tensor belongs on a figure of '
                                 'curves, where a pinned axis can move.')
            frame.plot(self.treeNode)
            return
        frame.plot(self.treeNode, as_function_of_time=self.alongTime,
                   tensor=self.tensor, time_index=self.timeIndex,
                   named_indices=self.namedIndices)

    def newFigure(self, figureType, frameClass):
        figureKey = self.api.FigureKeyFor(figureType, self.figureKey)
        frame = frameClass(title=figureKey)
        frame.figureKey = figureKey
        if isinstance(frame, QVizCurvePlot):
            frame.setApi(self.api)
        self.api.figureframes[figureKey] = frame
        self.builtFigure = True
        return frame

    def discardIfEmpty(self, frame):
        """Drop a frame that ended up showing nothing.

        A window holding neither a curve nor a picture says nothing, and the
        reason the node was refused is already in the log panel.
        """
        if frame is None or frame.isDrawing():
            return
        self.api.DeleteFigure(figureKey=frame.figureKey)
        self.builtFigure = False

    def path(self):
        return QVizNodePlotting(self.treeNode).path()
