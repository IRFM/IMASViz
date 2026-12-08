# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""An image figure that says which slice of a quantity it drew.

A curve draws one axis, an image two -- so an image pins more, and a picture that
does not say where it pinned them shows one unnamed slice of a quantity. The loop
is the curve figure's, unchanged: the read answers what it draws and what it
fixes, the controls come out of that same answer, and moving one reads again
through it.

One of the axes the image leaves out is read across the pictures instead of under
a slider. Three elements of the dynamic array side by side is the only way to
compare them, and a leaf with more axes than a picture draws had no frame at all
until one of those axes moved from inside the picture to between pictures. That
axis is on screen, so it gets no slider: it gets a window, saying which of its
elements are up and letting the user move on.

The pictures all answer to one colour scale: one map and one level range, for the
window. Comparing two of them means comparing colours, and a scale that re-fit
itself to each picture would make every picture look the same whatever it held.
The range is settled over all the pictures when the quantity is plotted and holds
after that: moving the window of pictures does not move it, the handles on the
colour bar do -- a hand that set a range is answering a question about this
quantity, and nothing is entitled to overrule it mid-question. The map is chosen
on the window too, so that the colour means one thing on one screen.

A cell the quantity holds as missing (NaN) is drawn transparently and left out
of the range: pyqtgraph handles it, but a span that included the missing cells
would be a span over nothing. A window whose pictures hold no finite value at
all is refused by name, the same refusal the empty picture gives.

The cells of the image are element ranks, laid over the coordinate extents: a
dictionary grid need not be regular, and pyqtgraph draws an image as a regular
grid. What is exact is the extent, the labels and the slice the colours stand for.
"""

import numpy as np
import pyqtgraph as pg

from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                               QVBoxLayout, QWidget)

from imasviz.VizDataAccess.QVizTensorDataAccess import FRAMES, QVizTensorDataAccess
from imasviz.VizEntities.QVizDataArrayHandle import QVizDataArrayHandle
from imasviz.VizGUI.VizPlot.QVizColourScales import (QVizImageColourScale,
                                                     roundingFor)
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizSliceControls import (
    QVizFramesWindow, QVizSliceControls)
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizSliceLines import (
    QVizDrawnAxis, QVizSliceLines)


class QVizImagePlot(QWidget):
    """The pictures of one quantity, with a control per axis outside them."""

    def __init__(self, parent=None, title=''):
        super().__init__(parent)

        self.plotAxis = 'DEFAULT'
        self._treeNode = None
        # The axis read between the pictures, and where the window sits on it.
        self._frames = None
        self._count = 0
        self._levels = None
        # Which axis of the read lies horizontal, decided when the pictures are
        # drawn and reused by every slice after them.
        self._xAxis, self._yAxis = 1, 2
        # One entry per picture, in screen order: the plot it lives in and the
        # image drawn in it.
        self._pictures = []
        # The same pictures as they sit on screen -- first index horizontal --
        # which is what a slice is cut out of. The images hold them too, but
        # pyqtgraph keeps them as it drew them and the slice needs the frame's
        # own orientation.
        self._screen = []

        self.pgPlotWidget = pg.GraphicsLayoutWidget(self)
        self.pgPlotWidget.setObjectName('imagePlot')
        # The first picture's plot: the node's label code and the context menus
        # ask a frame for one plot item, and which picture they mean is the
        # first one.
        self.plotItem = None
        self.colorBar = None
        # The map the pictures are drawn with and whether a hand was on either
        # half of the scale. Held apart from the window because the chooser it
        # opens must not hold a bound method of it back.
        self.colourScale = QVizImageColourScale(self)

        self.sliceControls = QVizSliceControls(self)
        self.framesControls = QVizFramesWindow(self)
        # Where the user points on a picture, and the slice that question asks
        # for. The plots it draws live in the figure's layout, under the
        # pictures; the buttons below say what to do with them.
        self.sliceLines = QVizSliceLines(self.pgPlotWidget)
        self.sliceButtons = self._makeSliceButtons()
        # The read calls these attributes by name, so the controls and the
        # pictures cannot be out of date with respect to each other.
        self.sliceControls.changed.connect(self.refresh)
        self.framesControls.moved.connect(self.refresh)
        # A start is a read of the pictures that are up; a count is a rebuild
        # of them. The two go to two different destinations on purpose.
        self.framesControls.countChanged.connect(self._onFramesCount)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pgPlotWidget)
        layout.addWidget(self.sliceButtons)
        layout.addWidget(self.framesControls)
        layout.addWidget(self.sliceControls)

        if title:
            self.setWindowTitle(title)

    def _makeSliceButtons(self):
        """The commands on the slices, on the figure rather than in a menu.

        The legacy image window hid these in the context menu of its viewBox --
        'Keep this slice', 'Delete all slices', 'Add a new marker' -- which is
        code these frames do not use. Each command is named after the line it
        answers once the quantity is known: a picture carries two lines, and
        'this slice' says nothing without that.
        """
        row = QWidget(self)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)

        self._keepButtons = {}
        self._markerButtons = {}
        self._sliceLabels = {}
        for side in QVizSliceLines.SIDES:
            label = QLabel(row)
            label.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
            keep = QPushButton('Keep this slice', row)
            keep.clicked.connect(lambda checked=False, side=side:
                                 self.keepSlice(side))
            marker = QPushButton('Add a new marker', row)
            marker.clicked.connect(lambda checked=False, side=side:
                                   self.addSliceMarker(side))
            layout.addWidget(label)
            layout.addWidget(keep)
            layout.addWidget(marker)
            self._keepButtons[side] = keep
            self._markerButtons[side] = marker
            self._sliceLabels[side] = label

        self.deleteKeptButton = QPushButton('Delete the kept slices', row)
        self.deleteKeptButton.clicked.connect(self.clearKeptSlices)
        self.deleteMarkersButton = QPushButton('Delete the markers', row)
        self.deleteMarkersButton.clicked.connect(self.clearSliceMarkers)
        layout.addWidget(self.deleteKeptButton)
        layout.addWidget(self.deleteMarkersButton)
        layout.addStretch(1)

        row.setVisible(False)
        return row

    def getPlotAxis(self):
        return self.plotAxis

    def setPlotAxis(self, plotAxis):
        self.plotAxis = plotAxis

    def plot(self, treeNode):
        """Draw one quantity: pictures along one axis, a control per axis left.

        Returns the number of images on the figure.
        """
        if self._pictures:
            raise ValueError('This figure already holds the images of "' +
                             self.dataPathOf(self._treeNode) + '": one quantity '
                             'per figure, because a second one would need its own '
                             'colour scale and its own controls.')

        access = self.accessFor(treeNode)
        self._treeNode = treeNode
        # An image never runs along time: it draws two axes of the quantity, and
        # the dynamic array joins the axes it leaves out.
        axesSpec, _, _, plotted = access.plan(treeNode, self,
                                              as_function_of_time=False)
        self._frames = access.framesFor(treeNode, self, as_function_of_time=False)
        drawn = [position for position in plotted
                 if self._frames is None or position != self._frames.position]
        path = self.dataPathOf(treeNode)

        if len(drawn) < 2:
            raise ValueError('"' + path + '" has one axis to draw: it belongs on a '
                             'curve figure, where its fixed axes get controls too.')
        if len(drawn) > 2:
            raise ValueError('"' + path + '" has ' + str(len(drawn)) +
                             ' axes to draw: no picture shows more than two, and '
                             'the axis read between pictures is taken.')

        # Nothing spread means one picture, not a window of them: the count is
        # the number of images the figure holds, and a figure with no axis between
        # its pictures holds one.
        if self._frames is None:
            self._count = 1
        elif self._frames.length is None:
            self._count = FRAMES
        else:
            self._count = max(min(FRAMES, int(self._frames.length)), 1)
        self._setScreenAxes(axesSpec, drawn)
        # The window is posed before anything is read: the first pictures are
        # taken at the element the tree carries, clamped to where a window of
        # this many can sit, and the control has to show that same number.
        self.framesControls.setWindow(self._frames, self._count)
        self._paint()
        return self._count

    def _paint(self):
        """The window the controls hold, drawn picture by picture.

        `plot` and `frameCount` both end here: the quantity is the one, and
        the pictures are the start the window sits on and the count it holds,
        in whatever way the controls hold them when this runs -- so a
        rescale reads the window the rescale holds, and a first draw reads
        it at the element the tree carries. The pictures, the bar, the
        titles and the slice lines are all posed on that same read.

        The colour scale settles over the pictures this call holds; the one
        a hand put there is the caller's to put back after -- a rescale is
        not a hand, and a span set for the question being asked is not
        overruled by the pictures moving underneath it (see `frameCount`).
        """
        treeNode = self._treeNode
        access = self.accessFor(treeNode)
        axesSpec, _, _, plotted = access.plan(treeNode, self,
                                              as_function_of_time=False)
        drawn = [position for position in plotted
                 if self._frames is None or position != self._frames.position]

        frames = self._read()
        if not any(np.asarray(handle.arrayValues).size for handle, _, _ in frames):
            raise ValueError('Nothing to plot for "' +
                             self.dataPathOf(treeNode) +
                             '": no values in the image.')

        quantity = self.quantityLabel(treeNode)
        # Where the colour scale settles: over every picture on the figure, and
        # before any of them is drawn. Handed to the read with the values, a
        # picture is never painted against a span it is moved off afterwards --
        # and `setImage` without levels would re-fit each picture to its own
        # min and max, which is the one thing this window may not do.
        self._levels = self._scaleOf([np.asarray(handle.arrayValues)
                                      for handle, _, _ in frames])
        if self._levels is None:
            raise ValueError('Nothing to plot for "' +
                             self.dataPathOf(treeNode) +
                             '": no finite values in the image.')
        # The bar is interactive: its handles are how a level range is set, and
        # `rounding` comes from the span, because the library's default of 1
        # flattens a quantity of order 0,01 to a scale of one unit.
        self.colorBar = pg.ColorBarItem(values=self._levels, label=quantity,
                                        interactive=True,
                                        rounding=roundingFor(self._levels))
        self.pgPlotWidget.addItem(self.colorBar, row=0, col=self._count)

        for position, (handle, _, frameLabel) in enumerate(frames):
            self._addPicture(position)
            self._drawPicture(position, handle, axesSpec, drawn)
            title = quantity + (' — ' + frameLabel if frameLabel else '')
            self._pictures[position][0].setTitle(title)

        self.plotItem = self._pictures[0][0]
        self.colourScale.bind(self.colorBar, self.images(), self.plotItems())

        self.addSlices(access.slicesFor(treeNode, plotWidget=self,
                                        as_function_of_time=False,
                                        frames=None if self._frames is None
                                        else self._frames.position))
        self._poseSliceLines(quantity, axesSpec, drawn, frames[0][0])

    def frameCount(self, count):
        """How many pictures the window of this quantity sits on.

        Not a re-plot: the quantity it is, the fixed axes it pins, the start
        the user moved the window to and the scale a hand settled all stay
        put -- what changes is the number of pictures the window holds and
        the reach of the slider that moves it. The pictures are rebuilt on
        the window the controls hold after the change (the same start, the
        new count), so a scale nobody touched settles itself over the
        pictures the window holds now, and the one a hand did put there is
        moved back after the rebuild -- the span was set for the question
        being asked, and the rebuild under it is not an answer to it.

        Refused by name: a figure not read across an axis holds one picture,
        not a window of them (the span of that picture is on the axis it
        drew), and a count the window already holds is not a change and
        costs no rebuild.
        """
        if self._frames is None:
            raise ValueError(
                'This figure holds one picture, not a window of them: it was '
                'not read across an axis, so there is no count of pictures '
                'to change, and the span of the one it holds sits on the '
                'axis it drew.')
        try:
            count = int(count)
        except (TypeError, ValueError):
            raise ValueError(
                'The window holds a whole number of pictures, not %r.'
                % (count,))
        if count < 1:
            raise ValueError(
                'The window holds at least one picture, not %d.' % count)
        if self._frames.length is not None:
            length = int(self._frames.length)
            if count > length:
                raise ValueError(
                    'This axis holds %d elements: a window of %d pictures '
                    'has none to draw past the last one.'
                    % (length, count))
        if count == self._count:
            return self._count
        # The scale a hand settled is not moved by the rebuild underneath it:
        # it is put back after, and the one the window settles for itself is
        # not (the pictures it was settled over are no longer the ones up).
        keep = self._levels if self.colourScale.levelsTouched else None
        oldCount = self._count
        savedStart = self.framesControls.start()
        self._count = count
        self.framesControls.setWindow(self._frames, count)
        # A window of no finite values is refused before anything is dropped:
        # a resize onto a stretch that is all missing cells takes the window
        # down with it, and the window it refused is the one the user moved
        # away from, not the one they are looking at. The state is put back
        # before the refusal leaves, so the picture and the controls are the
        # ones that were on screen. The read is the one _paint will do again;
        # the refusal is the honest half of that.
        newFrames = self._read()
        if self._scaleOf([np.asarray(handle.arrayValues)
                          for handle, _, _ in newFrames]) is None:
            self._count = oldCount
            self.framesControls.setWindow(self._frames, oldCount)
            self.framesControls.setStart(savedStart)
            raise ValueError('Nothing to plot for "' +
                             self.dataPathOf(self._treeNode) +
                             '": no finite values in the image.')
        # The lines and the panels below the pictures belong to the first of
        # them: the rebuild takes them with the layout and poses them again,
        # and a slice kept under one the window no longer holds is a record
        # of a picture that is gone, not one the rebuild would carry over.
        self.sliceLines.clear()
        self.colourScale.dropEntries()
        self._clearPictures()
        self._paint()
        if keep is not None:
            self.setColourLevels(keep)
        return self._count

    def _onFramesCount(self):
        # The count is already the window's -- the box said it -- and the
        # pictures follow it rather than the other way round.
        self.frameCount(self.framesControls.count())

    def _clearPictures(self):
        """The pictures off the window, and the state they carried.

        The controls stay, and so does a hand on them: a rebuild is what
        follows, and it poses the pictures, the bar and the lines on the
        same window it finds.
        """
        self.pgPlotWidget.clear()
        self._pictures.clear()
        self._screen.clear()
        self.colorBar = None
        self.plotItem = None

    def refresh(self):
        """Re-read the window the controls picked, updating the pictures in place.

        Not a re-plot: rebuilding the controls would rebuild the handle the user
        is still holding and reset the colour scale under their hand.
        """
        if not self._pictures:
            return None

        axesSpec, _, _, plotted = self.accessFor(self._treeNode).plan(
            self._treeNode, self, as_function_of_time=False)
        drawn = [position for position in plotted
                 if self._frames is None or position != self._frames.position]

        quantity = self.quantityLabel(self._treeNode)
        first = None
        for position, (handle, _, frameLabel) in enumerate(self._read()):
            if position >= len(self._pictures):
                break
            self._drawPicture(position, handle, axesSpec, drawn)
            # The title is the one place naming which element of the array the
            # picture's colours stand for -- and the window has just moved.
            self._pictures[position][0].setTitle(
                quantity + (' — ' + frameLabel if frameLabel else ''))
            if first is None:
                first = handle
        # The lines stay where the user put them and answer the picture that is
        # up now: the slice is an answer about this picture, not about the one
        # that was up when the line was dragged. Another element can carry a
        # grid of its own, so the lines are bounded on the axes just read.
        if self.sliceLines.isPosed() and self._screen:
            if first is None:
                self.sliceLines.updateValues(self._screen[0])
            else:
                axes = self._sliceAxes(axesSpec, drawn, first)
                self.sliceLines.retarget(axes, self._screen[0])
                self._relabelSlices(axes)
        return self.sliceControls.indices()

    def imageCount(self):
        return len(self._pictures)

    def isDrawing(self):
        return bool(self._pictures)

    def images(self):
        return [image for _, image in self._pictures]

    def plotItems(self):
        return [plot for plot, _ in self._pictures]

    def colourLevels(self):
        return self._levels

    def sliceKeys(self):
        return self.sliceControls.keys()

    def framesKey(self):
        return None if self._frames is None else self._frames.key

    def frameAxis(self):
        """The axis the window reads across, with its length -- the one the
        window's pictures are elements of, or None for the single picture."""
        return self._frames

    def treeNode(self):
        """The quantity the window draws, the node it was planted on."""
        return self._treeNode

    def addSlices(self, slices):
        self.sliceControls.setSlices(slices)

    def _read(self):
        """The window of pictures, as the controls have them now."""
        access = self.accessFor(self._treeNode)
        if self._frames is None:
            return [(access.GetSignal(treeNode=self._treeNode, plotWidget=self,
                                      as_function_of_time=False), 0, '')]
        return access.GetFrames(self._treeNode, plotWidget=self,
                                start=self.framesControls.start(),
                                count=self._count)

    def _addPicture(self, position):
        plotItem = self.pgPlotWidget.addPlot(row=0, col=position)
        imageItem = pg.ImageItem()
        plotItem.addItem(imageItem)
        self._pictures.append((plotItem, imageItem))
        self._screen.append(np.asarray([]))

    def _drawPicture(self, position, handle, axesSpec, drawn):
        """Lay one read into one picture: values, extent, axis labels."""
        plotItem, imageItem = self._pictures[position]
        values = np.asarray(handle.arrayValues) \
            if isinstance(handle, QVizDataArrayHandle) else np.asarray([])

        if values.size == 0:
            # A slice holding nothing shows nothing. Leaving the previous picture
            # up answers a question the user never asked.
            imageItem.clear()
            self._screen[position] = np.asarray([])
            return

        screen = self._forScreen(values)
        # The levels go in with the values. `setImage` on its own re-fits the
        # picture to its own min and max -- measured: a re-read of a 20x20 slice
        # answers levels (0, 399) over a window scaled to (0, 215) -- which would
        # answer a different question on every picture and move the range under a
        # hand that has just set it.
        imageItem.setImage(screen, levels=self._levels)
        # Kept aside for the slices: a slice is cut out of the picture as it sits
        # on screen, and pyqtgraph stores the image as it drew it.
        self._screen[position] = screen
        # A different element of a static array can carry a grid of its own, so
        # the extent belongs to the slice just read, not to the first one.
        self._setExtent(imageItem, handle)
        self._setAxisLabels(plotItem, axesSpec, drawn)

    def _coordinateValues(self, handle, dim):
        """The values one drawn axis takes on this read, ranks if it has none.

        The same numbers the extent is taken from: the lines, the slice abscissa
        and the picture have to agree on where an element sits, or the line the
        user drags answers for a place they are not pointing at. A coordinate
        holding one value everywhere says nothing about where an element sits
        either, and a line bounded by it collapses onto that value: the ranks of
        the axis are what the numbers mean then.

        A coordinate holding something that is not a number is answered the same
        way, and this is the one place that decides it: the extent and the slice
        lines both come through here, so a `nan` or an `inf` written into the
        case costs its metres and keeps its ranks rather than reaching
        `setRect` -- a rect with a non-finite end makes the item's bounding box
        non-finite, which the scene then walks on every hover.
        """
        try:
            values = np.asarray(handle.getCoordinateValues(dim), dtype=float)
        except (TypeError, ValueError):
            values = np.asarray([])
        if (values.size > 1 and np.all(np.isfinite(values))
                and float(values.max()) > float(values.min())):
            return values
        # The screen shape, not the read's: the frame may have laid the read out
        # the other way round, and the ranks are of the axis the line stands on.
        shape = self._screen[0].shape if self._screen else ()
        rank = 0
        if len(shape) >= 2:
            rank = shape[0] if dim == self._xAxis else shape[1]
        return np.arange(max(rank, values.size))

    def _sliceAxes(self, axesSpec, drawn, handle):
        """The two axes a picture draws, named and valued, for the slice lines."""
        axes = {}
        for side, dim in zip(QVizSliceLines.SIDES, (self._xAxis, self._yAxis)):
            axis = axesSpec.axes[drawn[dim - 1]]
            axes[side] = QVizDrawnAxis(self.axisName(axis), axis.units,
                                       self._coordinateValues(handle, dim))
        return axes

    def _poseSliceLines(self, quantity, axesSpec, drawn, handle):
        """Put the lines on the first picture and name the commands for them.

        The lines answer that picture, and the window control says which picture
        that is. Each command is named after the axis the line stands on: a
        picture carries two lines, and 'this slice' says nothing without that --
        and it carries two only when each of them has a cut to draw, so a picture
        one element wide keeps the one line whose cut is a curve.
        """
        axes = self._sliceAxes(axesSpec, drawn, handle)
        self.sliceLines.forQuantity(self._pictures[0][0], quantity, axes,
                                    self._count)
        self._relabelSlices(axes)
        self.sliceLines.updateValues(self._screen[0])

    def _relabelSlices(self, axes):
        """Name each command row after the axis its line stands on.

        A row naming an axis the figure posed no line on is a button with nothing
        behind it: the commands are per line, and a line the user cannot see has
        no business offering to be kept. With no line at all the bar goes away,
        rather than leaving a strip of grey nothing can press.
        """
        sides = self.sliceLines.sides()
        for side, label in self._sliceLabels.items():
            visible = side in sides
            label.setVisible(visible)
            self._keepButtons[side].setVisible(visible)
            self._markerButtons[side].setVisible(visible)
            if visible:
                label.setText(axes[side].spelling() + ':')
        self.deleteKeptButton.setVisible(bool(sides))
        self.deleteMarkersButton.setVisible(bool(sides))
        self.sliceButtons.setVisible(bool(sides))

    def sliceLine(self, side):
        return self.sliceLines.line(side)

    def sliceCurve(self, side):
        return self.sliceLines.curve(side)

    def sliceNumbers(self, side):
        return self.sliceLines.numbers(side)

    def slicePlot(self, side):
        """The panel under one line, holding the slices kept from it."""
        return self.sliceLines.panel(side)

    def sliceColour(self, side):
        """The rgb the line on one side, its markers and its curve all wear."""
        return self.sliceLines.liveColour(side)

    def keptColours(self, side):
        """The rgb of each slice kept under one line, in the order they were kept."""
        return self.sliceLines.keptColours(side)

    def sliceLabelText(self, side):
        return self.sliceLines.labelText(side)

    def sliceAxisLabel(self, side):
        return self.sliceLines.axisLabel(side)

    def keepSlice(self, side):
        return self.sliceLines.keep(side)

    def keptSlices(self, side):
        return self.sliceLines.kept(side)

    def clearKeptSlices(self):
        self.sliceLines.clearKept()

    def addSliceMarker(self, side):
        return self.sliceLines.addMarker(side)

    def sliceMarkers(self, side):
        return self.sliceLines.markers(side)

    def sliceMarkerText(self, side, index=0):
        return self.sliceLines.markerText(side, index)

    def clearSliceMarkers(self):
        self.sliceLines.clearMarkers()

    def _scaleOf(self, valuesList):
        """The span every picture on the figure is drawn against.

        NaN cells are left out: pyqtgraph draws them transparent, which is
        what a missing value means on this figure, and a span that included
        them would be a span over nothing. An empty picture, or one holding
        no finite value at all, contributes nothing -- a figure whose
        pictures all answer that has no scale to settle, and the caller
        refuses it by name.
        """
        spans = []
        for values in valuesList:
            finite = np.asarray(values, dtype=float)
            if not finite.size:
                continue
            finite = finite[np.isfinite(finite)]
            if finite.size:
                spans.append((float(finite.min()), float(finite.max())))
        if not spans:
            return None
        return (min(low for low, _ in spans), max(high for _, high in spans))

    def setColourLevels(self, levels):
        """Move the range every picture is drawn against, and nothing else.

        Through the colour bar, because the bar is what holds the pictures:
        `setLevels` on it pushes the range onto each bound image and re-scales the
        bar's own axis in one step, and it does *not* emit `sigLevelsChanged` --
        so a range put back by a session does not count as a drag on the way in,
        which is what `QVizImageColourScale.restore` is there to say.
        """
        self._levels = None if levels is None else tuple(levels)
        if self._levels is None:
            return
        if self.colorBar is not None:
            self.colorBar.setLevels(values=self._levels)
            return
        for image in self.images():
            image.setLevels(self._levels)

    def _setExtent(self, imageItem, handle):
        """Span the picture over the coordinates it was taken on.

        Without this an axis labelled in metres carries element ranks under it.
        Each drawn axis is spanned on its own: one coordinate the case leaves
        flat says nothing about where the *other* axis's elements sit, and
        giving up on both would drop the metres the case does spell. The bounds
        are the min and the max, not the first and the last: a coordinate may
        descend, and a rect of negative height draws nothing.
        """
        extents = []
        for dim in (self._xAxis, self._yAxis):
            values = self._coordinateValues(handle, dim)
            if values.size == 0:
                return
            low, high = float(values.min()), float(values.max())
            if high == low:
                high = low + max(values.size, 1)
            extents.append((low, high))

        (x0, x1), (y0, y1) = extents
        imageItem.setRect(x0, y0, x1 - x0, y1 - y0)

    def _setAxisLabels(self, plotItem, axesSpec, drawn):
        """Label both image axes from the axes the read actually drew.

        The read shapes its values in dictionary order and the frame may lay that
        order out the other way round; both the labels and the picture go through
        the same mapping, so a label cannot end up naming the other axis.
        """
        for side, dim in zip(('bottom', 'left'), (self._xAxis, self._yAxis)):
            axis = axesSpec.axes[drawn[dim - 1]]
            plotItem.setLabel(side, self.axisName(axis), units=axis.units or '')

    def _setScreenAxes(self, axesSpec, drawn):
        """Which axis of the read lies horizontal.

        The dictionary order stands, unless one of the two axes drawn is a time
        axis: a picture of a signal against time is read along time, so the
        samples go horizontal wherever the dictionary places that axis. A radiance
        is stored (bands, samples) and read as time on the abscissa.
        """
        self._xAxis, self._yAxis = 1, 2
        if len(drawn) == 2 and axesSpec.axes[drawn[1]].is_time:
            self._xAxis, self._yAxis = 2, 1

    def _forScreen(self, values):
        """The array as pyqtgraph wants it: its first index lies horizontal.

        Contiguous on purpose: an ImageItem handed the transposed view of a
        re-read array pays for the strides on every repaint.
        """
        return values if self._xAxis == 1 else np.ascontiguousarray(values.T)

    def accessFor(self, treeNode):
        return QVizTensorDataAccess(treeNode.getDataSource())

    def dataPathOf(self, treeNode):
        path = treeNode.getParametrizedDataPath()
        return path if path else treeNode.getName()

    def quantityLabel(self, treeNode):
        quantity = treeNode.getName() or ''
        units = treeNode.getUnits()
        return quantity + '[' + units + ']' if units else quantity

    @staticmethod
    def axisName(axis):
        if axis.coordinate:
            return axis.coordinate.replace('/', '.').rsplit('.', 1)[-1]
        return 'dimension %d' % axis.level
