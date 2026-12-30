# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A curve figure that says which element of which array each curve came from.

Written against the axes model and the tensor read rather than against the
legacy curve window, for the reasons that window and its command state: a curve
draws one axis, so every other axis of the quantity is fixed somewhere, and a
figure that does not say where it fixed them is showing numbers nobody can
attribute.

Two questions meet on this widget, and they differ in where the indices come
from:

    an element of a tensor    the tree is already standing on 'flux_loop[3]', so
                              that array is fixed for good and spelled out in the
                              legend; only the leaf's own coordinates get a slider
    the tensor itself         "Explore this tensor": every axis the curve leaves
                              out gets a slider, opened where the tree was
                              standing, and the curve on screen follows them.
                              Checking *Keep this curve* freezes that curve at
                              the indices it stands on and starts a new one, so a
                              family of elements piles up on one abscissa

What used to happen was neither. The figure held one index set per *axis*, shared
by every curve on it, and the read took it from there -- so two elements of one
array asked in the same figure were read at the same element. Measured on WEST
54924 with `magnetics.flux_loop[i].flux.data`, which holds 17 elements of 17 344
samples each: plotting element 0 then element 1 answered two curves with
identical samples, and the legend spelled both `flux_loop[i]`, so nothing on
screen said which element either came from, let alone that they were the same
element twice. A trace carries its own index set now.

The loop this closes:

    plot(node)   ask the read what it drew, plot it, then ask the same read which
                 axes it fixed -- a slider for each one the trace lets move
    controls     moving one emits changed
    refresh()    re-read the traces that follow those controls, in place

Nothing here decides which axes are plotted: the access does, and the controls
and the axis labels both come out of that one answer.
"""

import logging
import weakref

import numpy as np

import pyqtgraph as pg

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QCheckBox, QMenu, QVBoxLayout, QWidget

from imasviz.VizDataAccess.QVizAxesSpec import QVizAxesSpec, QVizAxis
from imasviz.VizDataAccess.QVizCurveAbscissa import TIME, abscissae
from imasviz.VizDataAccess.QVizCurveAbscissa import arraysLeftOut
from imasviz.VizDataAccess.QVizCurveAbscissa import choose as chooseAbscissa
from imasviz.VizDataAccess.QVizCurveAbscissa import describe as describeAbscissa
from imasviz.VizDataAccess.QVizCurveAbscissa import labelFor as abscissaLabel
from imasviz.VizDataAccess.QVizSlices import elementLabel, rowAxisLabel
from imasviz.VizDataAccess.QVizTensorDataAccess import QVizTensorDataAccess
from imasviz.VizGUI.VizPlot.QVizCurveColors import penFor
from imasviz.VizGUI.VizPlot.QVizCurveErrors import QVizCurveErrors
from imasviz.VizGUI.VizPlot.QVizCurveTransform import QVizCurveTransform
from imasviz.VizGUI.VizPlot.QVizLegendUI import askRename
from imasviz.VizGUI.VizPlot.QVizEventMarks import QVizEventMarks
from imasviz.VizGUI.VizPlot.QVizSpectrumMenu import QVizSpectrumMenu
from imasviz.VizGUI.VizPlot.QVizPlotStyling import QVizPlotStyling
from imasviz.VizGUI.VizPlot.QVizZoomReload import (
    ZoomReload, viewportWidth, zoomDecision)
from imasviz.VizGUI.VizPlot.QVizTransformUI import QVizTransformStrip, askTransform
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizSliceControls import QVizSliceControls


class QVizTrace:
    """One drawn row, and how it is pinned.

    `fixed` is {axis key: index} for the axes this row pins by itself: the arrays
    of structures the tree was standing on, and for a curve frozen by *Keep this
    curve* every axis it was frozen at. `movable` is the axes whose index is taken
    afresh from the figure's controls at every re-read -- a coordinate two
    quantities share, or, under a tensor exploration, every axis left out.

    A row with no movable axis is frozen: keeping it is what makes it comparable
    with the one still moving, so it is not read again at all.

    `transform` is the record of what the row was read with and of the
    (factor, offset) a hand laid on those values -- so a re-read through a slider
    redraws the row as the hand left it. See `QVizCurveTransform`.

    `legendName` is the name a hand gave this row, or None when the legend is
    spelled from the path as the drawing spells it. It is kept on the row for
    the same reason the transform is: a slider re-reads the row, and the name
    the hand chose has to survive it.
    """

    def __init__(self, treeNode, row, curve, asFunctionOfTime, fixed, movable,
                 pinned, suffix, legend=None, abscissa=None, transform=None,
                 legendName=None):
        self.treeNode = treeNode
        self.row = row
        self.curve = curve
        self.legendName = legendName
        self.asFunctionOfTime = asFunctionOfTime
        # The abscissa this row was read along. A slider re-reads a row, and it
        # has to re-read it along the axis the figure draws -- not along whatever
        # the quantity's own default would have picked, which is a different
        # answer for a quantity in a dynamic array.
        self.abscissa = abscissa
        self.fixed = fixed
        self.movable = movable
        # Every axis this row leaves out, movable or not: what the legend spells
        # the path with.
        self.pinned = pinned
        self.suffix = suffix
        self.legend = legend
        self._transform = transform
        # Whether the values under the transform came from a windowed
        # `get_sample` read (a zoom) rather than the whole history: a
        # zoom back out past the window has to read the whole again.
        self.windowed = False
        # The (x0, x1) the read now on screen was taken on: the window
        # for a windowed read, the view range at the last whole read.
        # The drawn span stops short of it on both roads, and the next
        # zoom decision is judged against it. None until first drawn.
        self.cover = None
        # The view range at the last whole read, kept while windowed
        # reads replace `cover`: a view grown back past the window
        # but not past this is a wider window, and only past this is
        # a whole read again. None until first drawn.
        self.historyCover = None
        # The viewport width the whole history was first drawn at:
        # the LTTB cap that whole read carried. A whole re-read
        # after a zoom (or an auto-range) takes this cap again, so
        # returning to the whole history restores the draw the
        # figure opened with instead of densifying to whatever
        # width the viewport happens to be at now. None until
        # first drawn.
        self.wholeWidth = None

    @property
    def transform(self):
        """What this row was read with, and the affine a hand has on it.

        The figure hands the record over when it reads the row itself, so the
        values under the affine are the ones that read answered. A row that
        arrives without one -- a figure assembled around a curve somebody else
        drew -- is drawn with the values its item holds, and those are what a
        transform composes against: a factor of what is on screen, never of a
        number the figure never read.
        """
        if self._transform is None:
            self._transform = QVizCurveTransform(self.curve.xData,
                                                 self.curve.yData)
        return self._transform

    @transform.setter
    def transform(self, record):
        self._transform = record

    def isFrozen(self):
        return not self.movable

    def __repr__(self):
        return '<QVizTrace %s row=%d fixed=%s movable=%d>' % (
            self.treeNode.getName(), self.row, sorted(self.fixed),
            len(self.movable))


class QVizCurvePlot(QWidget):
    """Curves of one shot view, each drawn at the index set it was asked at."""

    def __init__(self, parent=None, title=''):
        super().__init__(parent)

        # The axis this figure draws along, as `QVizCurveAbscissa` spells its
        # identity -- None until the first curve answers. A curve figure has one
        # abscissa, so the first curve settles it and every later one is read
        # along it: the label under the figure and the numbers under that label
        # then come from one answer. The frame used to carry a `plotAxis` string
        # ('DEFAULT' on every curve frame) that a node read as a question about
        # itself, which is how a figure ended up labelled by whichever curve was
        # added last.
        self.abscissa = None
        # One QVizTrace per drawn row: the node it came from, which row of that
        # node's answer it is, how it was asked for, and the indices it pins. A
        # quantity held by a static array read at several indexes gives several
        # rows, and each has to be updated with its own row on a slice change.
        self._curves = []
        # Curves drawn from explicit arrays with no tree node behind them --
        # the values of a cached analysis read, laid down by plot(mode="values").
        # They are kept apart from `_curves` on purpose: `refresh` re-reads a
        # node trace through its node, and a free curve has no node to re-read,
        # so it must never enter the list `refresh`, `accepts`, the slice
        # controls or the tensor sliders walk. They are drawn, listed in the
        # legend, and counted by `isDrawing` -- nothing else claims them.
        self._freeCurves = []
        # {axis key: QVizSlice} across every quantity on the figure, in the order
        # the axes first appeared. Merged rather than replaced, because an axis
        # two quantities share is one control: the index that pins one pins the
        # other. That is what an exploration wants and what an element does not,
        # which is why an element pins its arrays by itself instead -- QVizTrace.
        self._slices = {}
        # Whether this figure was asked to explore a tensor: the sliders over the
        # arrays and the *Keep this curve* box belong to that question only.
        self.exploresTensor = False
        # Beside its abscissa, the other half of what a figure of curves *is*:
        # the arrays of structures it puts under a slider. Only a tensor puts an
        # array there, so this is empty until the figure is asked to explore one
        # -- and it grows with every tensor that joins: one array per slider,
        # and a slider moves only the curves of the array it names, so a tensor
        # of another array adds its own band beside the ones already there
        # instead of being refused (`_settleArrays`, `_pinning`).
        self.walkingArrays = frozenset()
        # Curves frozen by *Keep this curve*, in the order they were frozen.
        self._kept = []

        self.pgPlotWidget = pg.PlotWidget(self)
        self.pgPlotWidget.setObjectName('curvePlot')
        self.pgPlotWidget.addLegend()

        # The error bars and the confidence band of the curves this figure drew.
        # pyqtgraph builds the view box's menu at construction -- measured: `View
        # All`, `X axis`, `Y axis`, `Mouse Mode`, and the scene adds `Export...`
        # -- and the three lines the manual names go after those. They are added
        # here rather than in a subclass because the menu is an instance's own:
        # unlike a class attribute, nothing here reaches another figure.
        # `self` is handed over, not `self.errorQuantities`: a bound method would
        # be a reference back to this frame, and the cycle it makes is what makes
        # the frame die inside the cyclic collector rather than at its refcount
        # -- which on this Qt stack is a segfault, not a leak. See QVizCurveErrors.
        self.errors = QVizCurveErrors(self.pgPlotWidget.getViewBox(), self)
        self.errors.addMenuEntries(self.pgPlotWidget.getViewBox().menu)
        # The api this figure is registered in, held weakly -- the same shape
        # `QVizClosableWindow` asks for, because a strong reference back would
        # make the frame die in the cyclic collector. Only the bookkeeping
        # of a removal asks it: `figToNodes` is what a session is saved
        # from, so a curve the user took off must leave that record too.
        self._api = None
        # *Remove curve ▸*: one line per curve the figure holds, named by
        # its legend. The list is rebuilt on every opening -- a curve added
        # since the last right click has to be there, and one removed has
        # to be gone -- and `refillMenu` takes the sub-menus out with the
        # actions, which `QMenu.clear()` does not.
        self._removeMenu = QMenu('Remove curve',
                                 self.pgPlotWidget.getViewBox().menu)
        self._removeMenu.aboutToShow.connect(self._refillRemoveMenu)
        self.pgPlotWidget.getViewBox().menu.addMenu(self._removeMenu)
        # *Transform curve ▸*: one sub-menu per curve, named by its legend,
        # plus one for every curve at once. Rebuilt on every opening, like
        # *Remove curve*, and hung after it, before *Configure Plot* -- the
        # styling of a pen and the dressing of values are two questions.
        self._transformMenu = QMenu('Transform curve',
                                    self.pgPlotWidget.getViewBox().menu)
        self._transformMenu.aboutToShow.connect(self._refillTransformMenu)
        self.pgPlotWidget.getViewBox().menu.addMenu(self._transformMenu)
        # *Rename curve ▸*: one sub-menu per curve, named by its legend,
        # with the name a hand gives it and the way back to the derived
        # label. Rebuilt on every opening, like the two above, and hung
        # after *Transform curve* -- naming a curve and dressing its
        # values are two questions, as they are for *Configure Plot*.
        self._renameMenu = QMenu('Rename curve',
                                 self.pgPlotWidget.getViewBox().menu)
        self._renameMenu.aboutToShow.connect(self._refillRenameMenu)
        self.pgPlotWidget.getViewBox().menu.addMenu(self._renameMenu)
        # The other line the manual documents on a plot display, *Configure Plot*.
        # The dialogue has been in the package since T32 and only the plots of the
        # Profiles plugin offered it, because its three questions were answered in
        # one place; this frame answers them on itself now, so the entry the manual
        # describes is on the menu of the window the manual describes it on.
        self.styling = QVizPlotStyling(self)
        self.styling.addMenuEntry(self.pgPlotWidget.getViewBox().menu)
        # The third line the application owes this window itself: *Report this
        # window...*, which writes the page of its traces. It belongs here and
        # not on the *File* menu because the question is this window -- the one
        # under the cursor -- and its key, its traces and its picture are all
        # answerable from the frame. The gesture is the one a prompt already
        # runs (`plot_report`), so the page a click writes is the page a prompt
        # writes; only the asking differs.
        from imasviz.VizGUI.VizReport.QVizReportGestures import addReportEntry
        addReportEntry(self, self.pgPlotWidget.getViewBox().menu)
        # The events a hand wants marked on this figure (ELM, sawtooth, L-H)
        # and the spectral readout of its live curve. Both are FIGURE-scope
        # plugins, offered through `figureMenuFor` -- the same mechanism that
        # keeps a disabled plugin out of the menu. The domain objects
        # (`eventMarks`, `spectrumMenu`) stay on the frame: the plugin actions
        # delegate to them through `context.figure`, and the tests that pin
        # the domain logic (`test_154`, `test_160`) still call them directly.
        from imasviz.VizPlugins.QVizPluginCatalog import figureMenuFor
        self.eventMarks = QVizEventMarks(self)
        self.spectrumMenu = QVizSpectrumMenu(self)
        figureMenuFor(self, self.pgPlotWidget.getViewBox().menu)

        self.sliceControls = QVizSliceControls(self, foldable=True)
        # The read asks this widget for the indices of the axes a trace lets
        # move, so the controls and the numbers cannot be out of date with
        # respect to each other.
        self.sliceControls.changed.connect(self.refresh)
        # A zoom on a time curve re-reads the window it shows, through
        # `get_sample`, once the range has stood still: the LTTB cap
        # left one sample per pixel over the whole history, and a
        # zoomed view would otherwise spread those thinning samples.
        # See QVizZoomReload.
        self.zoomReload = ZoomReload(self, self._reloadZoomed)
        # The viewport width the last zoom decision was taken at:
        # a change of it is a refit (the figure shown or resized),
        # not a zoom, and the decision adopts the view instead.
        self._zoomViewportWidth = None

        self.keepCurveBox = QCheckBox('Keep this curve', self)
        self.keepCurveBox.toggled.connect(self._onKeepCurve)
        # Where the box is shown, whether it is enabled, and what its tooltip
        # says all follow from how many live curves the figure holds, answered
        # together so the three cannot drift apart.
        self._updateKeepBox()

        # What a hand left on the curves, under the plot and above the
        # slice band: hidden until a transform lands, then one row per
        # dressed curve with its way back off. Refreshed from
        # `setTransform` / `clearTransform`, the only two places an affine
        # changes.
        self.transformStrip = QVizTransformStrip(self)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pgPlotWidget)
        layout.addWidget(self.transformStrip)
        layout.addWidget(self.sliceControls)
        layout.addWidget(self.keepCurveBox)

        if title:
            self.setWindowTitle(title)

    def liveCount(self):
        """How many curves still follow the sliders (the ones not frozen).

        *Keep this curve* is a question about that one, so the box answers from
        it rather than from the total, which also counts what was frozen.
        """
        return len([trace for trace in self._curves if not trace.isFrozen()])

    def _keepTooltip(self):
        """Why the box is the way it is, in the words the user reads on hover.

        Enabled: what the click does. Otherwise the reason it is off, said by
        name rather than left a greyed box nobody could ask.
        """
        live = self.liveCount()
        if live == 1:
            return ('Freeze the curve the sliders are moving at the indices it '
                    'stands on and start a new one there; uncheck to take the '
                    'frozen curve back out.')
        if live == 0:
            return ('No curve on this figure follows the sliders, so there is '
                    'nothing to keep.')
        return ('This figure holds ' + str(live) + ' curves following the '
                'sliders; keeping one would be ambiguous about which to freeze, '
                'so *Keep this curve* is off here.')

    def _updateKeepBox(self):
        """Show, enable, and explain the *Keep this curve* box, together.

        The box is shown on a tensor figure and enabled only while it holds
        exactly one live curve: that is the one case the box exists for, and
        the only one a keep is unambiguous in. One live curve survives a whole
        family of snapshots -- each keep freezes that one and hands back a live
        one -- so stacking keeps the box enabled; two curves added by the user
        are two live ones, and the box is refused in advance, with the tooltip
        saying why, rather than freezing the wrong one.
        """
        self.keepCurveBox.setVisible(self.exploresTensor)
        self.keepCurveBox.setEnabled(self.exploresTensor and self.liveCount() == 1)
        self.keepCurveBox.setToolTip(self._keepTooltip())

    def plot(self, treeNode, as_function_of_time=None, tensor=False,
             time_index=None, named_indices=None):
        """Add one quantity to the figure, along the abscissa the figure draws.

        `tensor` is the other representation of the same quantity: the arrays the
        tree already picked become sliders the user moves, instead of staying at
        the element the tree is standing on. The default -- an element -- puts a
        slider on the leaf's own coordinates only while nobody has named them
        (see `named_indices`), and writes the arrays in the legend.

        `time_index` pins the element of the dynamic time array a profile is
        read at: a caller that asks "the profile at the 42nd slice" resolves
        the time value to an index elsewhere and passes it down; the read takes
        it verbatim, so a slice the tree is not standing on is still drawn.
        Ignored when the curve draws the time axis itself, because a pin and a
        time history contradict -- and the caller that would ask for both
        refuses before reaching here.

        The first curve settles the figure's abscissa; after that the figure
        decides it, and a quantity that cannot be read along it is refused by
        name -- both the abscissa and what the quantity could be read along.
        Before that, each trace asked for itself: measured on a figure opened on
        `equilibrium.time_slice[i].profiles_1d.f`, the first curve ran against
        `psi` (101 points) and the second, `.psi`, ran against its index (101
        points) and rewrote the figure's single bottom label.

        `named_indices` is the axes the caller fixed to specific indices, by key.
        A named axis is pinned for that trace and earns no control: the index is
        the ask, so nothing on the figure may move it afterwards. Measured
        before, the FIRST element of a leaf kept the shared control and the later
        ones were frozen, so a figure asked for psi at 0, 30, 60 and 100 carried
        one psi slider -- and that slider moved exactly the one curve the ask had
        fixed first.

        Returns the number of rows drawn.
        """
        access = self.accessFor(treeNode)
        axesSpec = QVizAxesSpec.fromTreeNode(treeNode)
        abscissa = chooseAbscissa(axesSpec, self.abscissa, as_function_of_time)
        if abscissa is None:
            options = abscissae(axesSpec)
            raise ValueError('"' + self.dataPathOf(treeNode) + '" cannot be read '
                             'along ' + describeAbscissa(self.abscissa) +
                             ', which this figure draws; it runs along ' +
                             (' or '.join(describeAbscissa(option)
                                          for option in options)
                              if options else 'nothing of its own') + '.')
        if self.abscissa is None:
            self.abscissa = abscissa
        self._settleArrays(axesSpec, abscissa, tensor)

        axesSpec, timeAxis, alongTime, plotted = access.plan(treeNode, self,
                                                             as_function_of_time,
                                                             abscissa)
        named = dict(named_indices or {})
        # An axis the caller fixed to an index is pinned by the ask, whatever
        # the figure's plotted set says. The plotted set of a two-axis leaf
        # drawn along its clock names the row axis as plotted -- it is the axis
        # a curve-per-element would draw across -- but a row the caller named
        # is drawn at the one element the ask fixed, so it is a pinned axis the
        # legend must name. Measured before: two named slices of one profile
        # (dimension 1=10 and =15 on a reflectometer radial leaf) came back as
        # two identical labels, because the named axis sat in the plotted set
        # and out of the one that spells the index into the legend.
        plottedKeys = {axesSpec.axes[position].key()
                       for position in plotted
                       if position < len(axesSpec.axes)}
        pinned = [axis for axis in axesSpec.axes
                  if axis.key() in named or axis.key() not in plottedKeys]
        # An axis the caller named by index is fixed by the ask, whoever made
        # it: the row is read at that index and gets no control of its own,
        # because a slider under a value the user pinned invites moving a value
        # that was just fixed (the four psi slices of one pressure, whose first
        # curve rode the psi slider the ask had just pinned).
        fixed, movable = self._pinning(pinned, tensor, self.walkingArrays,
                                       named=named)
        slices = self._readSlices(fixed, movable)
        # A named axis the figure draws as a row (a two-axis leaf's band) is
        # pinned by the ask: the read takes it from the mapping, so the figure
        # draws the one element the caller named, not every row of the leaf.
        if named:
            slices = dict(slices or {})
            for key, index in named.items():
                slices[key] = int(index)
        # A pinned time slice is the caller's explicit choice, and it must
        # actually move the read: the read's own rule is that a slice for the
        # dynamic axis (built from this figure's controls, or from the element
        # the tree stands on) wins over a bare index. So the pin is put into
        # the mapping itself, for the axis the read takes it from. A curve
        # that draws the time axis does not reach here with a pin, so the
        # guard is defensive.
        if time_index is not None and timeAxis is not None and not alongTime:
            slices = dict(slices or {})
            slices[timeAxis.key()] = int(time_index)

        result = access.GetSignal(treeNode=treeNode, plotWidget=self,
                                  as_function_of_time=as_function_of_time,
                                  slices=slices, abscissa=abscissa)
        # A two-axis leaf read along the time leaf-axis comes back as a
        # data-array handle (the read's image shape), not a (x, y) pair.
        # Unpack it here: the time axis is the abscissa, and the other axis
        # is the value -- one curve per element of the non-time axis.
        from imasviz.VizEntities.QVizDataArrayHandle import QVizDataArrayHandle
        if isinstance(result, QVizDataArrayHandle):
            tdim = result.getTimeCoordinateDim()
            if tdim is None:
                raise ValueError(
                    'Nothing to plot for "' + self.dataPathOf(treeNode) +
                    '": the read has no time axis to draw along.')
            x = np.array([result.getCoordinateValues(tdim)])
            values = np.asarray(result.arrayValues, dtype=float)
            # values shape is (non_time, time) or (time, non_time); the
            # time axis is tdim (1-indexed). Move it to the last position.
            tidx = tdim - 1
            if tidx != values.ndim - 1:
                values = np.moveaxis(values, tidx, -1)
            y = values
        else:
            x, y = result
        if x.size == 0 or y.size == 0:
            # Drawing an empty curve silently is the failure this path exists to
            # remove: the axes were pinned somewhere and nothing said where, so
            # an empty result reads as an empty quantity.
            raise ValueError('Nothing to plot for "' + self.dataPathOf(treeNode) +
                             '": no values along the plotted axis.')

        # One colour per trace, in the order the traces were laid down. Asked of
        # the module rather than kept here because the cycle is what makes the
        # palette survive a selection longer than it is long, and because
        # pyqtgraph has no cycle of its own to fall back on: a curve drawn without
        # a pen is `(200, 200, 200)`, measured, twice over on one figure.
        self.exploresTensor = self.exploresTensor or tensor
        label = elementLabel(treeNode, pinned, slices, fixed)
        # The axis the rows walk, named: a two-axis leaf (a band over time)
        # draws one curve per element of the non-time axis, and the legend of
        # each has to say which element -- naming the axis rather than a bare
        # row number is what keeps it readable beside a channel index.
        rowAxis = rowAxisLabel(axesSpec)
        for row in range(y.shape[0]):
            # Several rows of one quantity are several traces, and the path alone
            # would name them identically in the legend the figure draws.
            if y.shape[0] == 1:
                suffix = ''
            elif rowAxis:
                suffix = ' (%s=%d)' % (rowAxis, row)
            else:
                suffix = '[%d]' % row
            curve = self.pgPlotWidget.plot(x[0], y[row], name=label + suffix,
                                           pen=penFor(len(self._curves)))
            self._curves.append(QVizTrace(treeNode, row, curve,
                                          as_function_of_time, fixed, movable,
                                          pinned, suffix,
                                          self.legendLabelFor(label + suffix),
                                          abscissa,
                                          QVizCurveTransform(x[0], y[row])))

        # The view range the read was drawn into: the next zoom decision
        # is judged against it, not against the drawn span, which the
        # view is padded past. The width the read was capped at is
        # remembered too: a whole re-read after a zoom takes this
        # cap again, so returning to the whole history restores
        # the draw this call made instead of densifying to the
        # viewport width the figure is shown at.
        cover = tuple(self.pgPlotWidget.getViewBox().state['viewRange'][0])
        width = viewportWidth(self.pgPlotWidget)
        for trace in self._curves[-y.shape[0]:]:
            trace.cover = cover
            trace.historyCover = cover
            trace.wholeWidth = width
        self._zoomViewportWidth = width
        self.setAbscissaLabel(axesSpec)
        self.setQuantityLabel(treeNode)
        self.addSlices(self._controlsFor(access, treeNode, movable, tensor,
                                         as_function_of_time, abscissa))
        # A quantity added to a figure already showing bars or a band joins them:
        # the entries answer for every curve on the figure, not for the ones that
        # happened to be there when they were clicked. `refresh` draws only if
        # something is drawn, so on the ordinary case this changes nothing.
        self.errors.refresh()
        # The legends were spelled before these rows joined the figure,
        # when the case mix did not include them: re-spell them now, so a
        # curve from a second case prefixes every legend at once.
        self._relabelLegends()
        # The box answers from how many live curves are on screen, so it must be
        # re-asked after this call's own curves are laid down -- a second curve
        # added here is exactly the case that must grey it out.
        self._updateKeepBox()
        return y.shape[0]

    def refresh(self):
        """Re-read every curve that follows a slider, updating each in place.

        Not a re-plot: rebuilding the curves would rebuild the controls the user
        is still holding, and move the colours and legend entries under their
        hand. A frozen curve is skipped: it was kept precisely so that it stops
        moving while another one is looked at.
        """
        for trace in self._curves:
            if trace.isFrozen():
                continue
            slices = self._readSlices(trace.fixed, trace.movable)
            try:
                x, y = self.accessFor(trace.treeNode).GetSignal(
                    treeNode=trace.treeNode, plotWidget=self,
                    as_function_of_time=trace.asFunctionOfTime, slices=slices,
                    abscissa=trace.abscissa, max_points=trace.wholeWidth)
            except ValueError as e:
                # A slider moved an index past the end of this trace's array:
                # the read refuses it by name. Naming it here, instead of letting
                # the Qt slot dispatcher print the whole traceback, is what the
                # failure of a slider move costs; the other traces still refresh.
                logging.getLogger(self.logChannel()).error(str(e))
                continue
            if y.shape[0] > trace.row and x.shape[0] > 0:
                # The values just read go *under* the affine the row already
                # carries: a row moved is another element of the array, not a
                # reason to forget that a hand divided this curve by its peak.
                trace.transform.read(x[0], y[trace.row])
                trace.windowed = False
                trace.cover = tuple(self.pgPlotWidget.getViewBox()
                                    .state['viewRange'][0])
                trace.historyCover = trace.cover
            else:
                trace.transform.read([], [])
            trace.transform.drawInto(trace.curve)
            # A curve whose sliders moved is not the element the figure opened
            # on: the legend has to say the element it is now.
            if trace.legend is not None:
                trace.legend.setText(self.labelOf(trace, slices))
        # Bars and bands are read off the samples, so they move with them: a bar
        # left over the slice the curve no longer draws is not stale, it is wrong.
        self.errors.refresh()
        return self.sliceControls.indices()

    def _reloadZoomed(self):
        """Re-read the time curves on the window the view is showing.

        Asked by `ZoomReload` once a range change has stood still.
        Each trace along time is decided on its own drawn samples:
        nothing when they still fill the pixels of the viewport,
        a windowed `get_sample` read when they do not, the whole
        history again when a windowed read is zoomed back out, and
        the whole history re-fitted onto the view when the view
        fits the windowed draw edge to edge, as an auto-range does.
        A
        changed viewport width is a refit -- the figure was shown
        or resized, and the curve was capped at the geometry it
        was drawn into -- and is a noop: the curve keeps its
        draw, and the cover adopts the view, so the next range
        change is judged against the view the curve is actually
        shown in. A
        frozen curve is re-read too -- freezing stops it following
        the sliders, not the zoom. A refusal keeps the curve as
        drawn, as a slider refusal does.
        """
        if not self._curves:
            return
        view_range = self.pgPlotWidget.getViewBox().state['viewRange'][0]
        width = viewportWidth(self.pgPlotWidget)
        # A changed viewport width is a refit: the figure was
        # shown or resized, and the curve was capped at the
        # geometry it was drawn into, not at the viewport it
        # now fills. The decision is a noop and the cover
        # adopts the view, so opening never densifies the
        # curve before any zoom.
        refit = width is not None and width != self._zoomViewportWidth
        self._zoomViewportWidth = width
        changed = False
        refitted = []
        for trace in self._curves:
            if trace.abscissa != TIME:
                continue
            kind, window = zoomDecision(trace.transform.x, view_range,
                                        trace.windowed, cover=trace.cover,
                                        viewport_width=width, refit=refit,
                                        historyCover=trace.historyCover)
            if kind == 'noop':
                if refit:
                    trace.cover = tuple(view_range)
                    if not trace.windowed:
                        trace.historyCover = tuple(view_range)
                continue
            slices = self._readSlices(trace.fixed, trace.movable)
            try:
                x, y = self.accessFor(trace.treeNode).GetSignal(
                    treeNode=trace.treeNode, plotWidget=self,
                    as_function_of_time=trace.asFunctionOfTime, slices=slices,
                    abscissa=trace.abscissa,
                    window=window if kind == 'window' else None,
                    # A whole re-read takes the cap of the first draw,
                    # so returning to the whole history restores the
                    # draw the figure opened with; a window read is
                    # uncapped, as the window is the budget.
                    max_points=trace.wholeWidth
                    if kind in ('whole', 'whole_refit') else None)
            except ValueError as e:
                logging.getLogger(self.logChannel()).error(str(e))
                continue
            if y.shape[0] > trace.row and x.shape[0] > 0:
                trace.transform.read(x[0], y[trace.row])
                trace.windowed = (kind == 'window')
                trace.cover = window if kind == 'window' else tuple(view_range)
                if kind in ('whole', 'whole_refit'):
                    trace.historyCover = tuple(view_range)
                trace.transform.drawInto(trace.curve)
                changed = True
                if kind == 'whole_refit':
                    refitted.append(trace)
            else:
                trace.transform.read([], [])
        if refitted:
            # The view fitted the windowed draw edge to edge: the
            # whole history is drawn now, and the view still holds
            # the window. Re-fit it onto the history, and take the
            # cover from the view that results.
            self.pgPlotWidget.getViewBox().autoRange()
            fitted = tuple(self.pgPlotWidget.getViewBox()
                           .state['viewRange'][0])
            for trace in refitted:
                trace.cover = fitted
                trace.historyCover = fitted
        if changed:
            self.errors.refresh()

    def keepCurve(self):
        """Freeze the curve the sliders drive, at the indices it stands on.

        The frozen curve keeps those indices and stops answering the sliders; a
        new curve starts at the same place so the figure still shows one that
        moves. That is how a family of elements piles up on one abscissa: check,
        move, check, move. The figure must hold exactly one live curve: with
        more than one, "keep" would be ambiguous about which to freeze, so it is
        refused by name and the box is greyed rather than freezing the last.
        Returns how many curves are kept.
        """
        live = [trace for trace in self._curves if not trace.isFrozen()]
        if not live:
            raise ValueError('Nothing to keep on this figure: no curve follows a '
                             'slider.')
        if len(live) > 1:
            raise ValueError('This figure holds ' + str(len(live)) +
                             ' curves following the sliders, so keeping one would '
                             'be ambiguous about which curve to freeze.')
        trace = live[-1]
        trace.fixed = self._readSlices(trace.fixed, trace.movable)
        trace.movable = []
        if trace.legend is not None:
            trace.legend.setText(self.labelOf(trace, trace.fixed))
        self._kept.append(trace)
        self.plot(trace.treeNode, as_function_of_time=trace.asFunctionOfTime,
                  tensor=True)
        return len(self._kept)

    def dropKeptCurve(self):
        """Take back out the curve that was kept last. Returns how many are left."""
        if not self._kept:
            raise ValueError('Nothing to take back: no curve is kept on this figure.')
        trace = self._kept.pop()
        self._curves.remove(trace)
        # Removing the item takes its legend entry with it; a curve left in the
        # plot item while the figure forgets it keeps drawing a trace nobody can
        # move or name any more.
        self.pgPlotWidget.removeItem(trace.curve)
        # Taking the kept curve back may leave the figure with one case
        # left: the prefixes the mix spelled have to come off with it.
        self._relabelLegends()
        self._updateKeepBox()
        return len(self._kept)

    def keptCount(self):
        return len(self._kept)

    def _onKeepCurve(self, checked):
        """The box the user checks to keep a curve and unchecks to drop one.

        The one refusal here is unchecking with nothing kept: the box goes back to
        where it was, because the failure of the click is not something the user
        can read out of a traceback printed by a Qt slot.
        """
        try:
            if checked:
                self.keepCurve()
            else:
                self.dropKeptCurve()
        except ValueError as e:
            logging.getLogger(self.logChannel()).error(str(e))
            self.keepCurveBox.blockSignals(True)
            self.keepCurveBox.setChecked(not checked)
            self.keepCurveBox.blockSignals(False)

    def curveCount(self):
        return len(self._curves)

    def isDrawing(self):
        # A free curve is a drawn curve: a window holding only those is not
        # empty, and `discardIfEmpty` -- which asks this -- must keep it.
        return bool(self._curves) or bool(self._freeCurves)

    def curves(self):
        return [trace.curve for trace in self._curves]

    def addFreeCurve(self, x, y, label, kind='line'):
        """Lay a curve down from explicit arrays, with no tree node behind it.

        This is the drawing side of plot(mode="values"): the numbers come from
        a cached analysis read (or from the caller), not from a leaf of the
        case, so there is no node to read, no slice control to pin and no
        abscissa to settle. The curve is drawn on the figure's own plot widget
        -- palette pen in the order the curves were laid, a legend entry under
        `label` -- and kept in `_freeCurves`, the list nothing node-driven
        walks. `kind` is 'line' (the default) or 'scatter'.

        Refused by name when a series holds no point: an empty curve drawn
        silently is the failure the node path's own emptiness refusal exists to
        remove, and the same rule stands here.
        """
        from imasviz.VizGUI.VizPlot.QVizCurveColors import colourFor
        xs = np.asarray(x, dtype=float)
        ys = np.asarray(y, dtype=float)
        if xs.size == 0 or ys.size == 0:
            raise ValueError('"%s" holds no point to draw: a free curve is '
                             'one or more (x, y) pairs.' % label)
        index = len(self._curves) + len(self._freeCurves)
        if kind == 'scatter':
            curve = self.pgPlotWidget.plot(xs, ys, pen=None, symbol='o',
                                           symbolBrush=colourFor(index),
                                           symbolSize=7, name=label)
        else:
            curve = self.pgPlotWidget.plot(xs, ys, pen=penFor(index),
                                           name=label)
        self._freeCurves.append(curve)
        return curve

    def removeCurve(self, index=None):
        """Take one trace off the figure, or all of them.

        `index` is the draw-order position of the curve to drop (0 through
        `curveCount() - 1`), or `None` to drop the figure's whole set. The
        trace's curve leaves the plot item (with its legend entry, which
        `removeItem` takes with its owner) and the figure forgets it --
        the one answer the inverse of `plot` / `keepCurve` is. Refused by
        name when there is no curve to drop or the index does not name one
        the figure holds, so the caller reads the refusal rather than a
        picture the count of curves and the picture disagree on.

        The answer is how many curves are still held, so the caller
        knows, at the same time, the number of curves and the ones that
        are left. `curveCount()` answers the same, and `traces()` the
        objects still there.
        """
        if index is None:
            targets = list(self._curves)
        else:
            if (isinstance(index, bool) or not isinstance(index, int)
                    or not (0 <= index < len(self._curves))):
                held = len(self._curves)
                names = ', '.join(self.labelOf(t, t.fixed)
                                  for t in self._curves)
                raise ValueError(
                    'The curve at index %s is not on this figure: it '
                    'holds %d curve(s), index 0 to %d (%s).'
                    % (index, held, held - 1 if held else -1, names
                       or 'none'))
            targets = [self._curves[index]]
        for trace in targets:
            self._curves.remove(trace)
            # Removing the item takes its legend entry with it: the
            # legend is the one that named the curve, and a curve whose
            # legend is gone keeps its name in the picture with no way
            # to move or name it any more.
            self.pgPlotWidget.removeItem(trace.curve)
            if trace in self._kept:
                self._kept.remove(trace)
        # Bars and bands hang from the curves they were drawn over; a
        # removed curve's decorations must not outlive it, and `refresh`
        # redraws only what the curves still held answer for.
        self.errors.refresh()
        self._forgetFromBookkeeping(targets)
        # The figure may be one case again: strip the prefixes the mix
        # spelled from the legends that are left.
        self._relabelLegends()
        self._updateKeepBox()
        # A dressed curve that is taken off must leave the strip with it:
        # the strip answers from the traces still held, and a row for a
        # curve that is gone would offer a Reset for nothing.
        self._refreshTransformStrip()
        return len(self._curves)

    def setApi(self, api):
        """The api this figure is registered in, for the removal bookkeeping.

        Held weakly, set by the command that registers the figure, beside
        the `figureKey` it sets there. A figure built by hand answers
        nothing and its removals simply leave no bookkeeping to update.
        """
        self._api = weakref.ref(api) if api is not None else None

    def _refillRemoveMenu(self):
        """One line per curve the figure holds now, named by its legend.

        Rebuilt on every opening, so the lines answer for the curves on
        screen and not for the ones at the last right click. The line is
        bound to the trace, not to its draw-order index: a curve added
        between the opening and the click would move the index under it.
        """
        # Imported here, like `figureMenuFor` above: the menus package
        # pulls the plotting commands in, and those pull this frame in.
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill \
            import refill as refillMenu
        refillMenu(self._removeMenu)
        self._removeMenu.setEnabled(bool(self._curves))
        for trace in self._curves:
            label = getattr(trace.legend, 'text', None) \
                or self.labelOf(trace, trace.fixed)
            action = QAction(label, self._removeMenu)
            action.triggered.connect(
                lambda checked=False, trace=trace: self._removeTrace(trace))
            self._removeMenu.addAction(action)
        if self._curves:
            self._removeMenu.addSeparator()
            action = QAction('Remove all curves', self._removeMenu)
            action.triggered.connect(self._removeAllCurves)
            self._removeMenu.addAction(action)

    def _refillTransformMenu(self):
        """One sub-menu per curve the figure holds now, plus one for all of them.

        Rebuilt on every opening, so the lines answer for the curves on
        screen and not for the ones at the last right click. Each sub-menu
        binds the curve it names, not its draw-order index: a curve added
        between the opening and the click would move the index under it.
        The operations are the four of `QVizCurveTransform`'s head -- scale,
        shift, normalize, reset -- asked of one curve or of every curve at
        once; the value is asked in a dialogue, except for reset, which
        takes the affine off at once.
        """
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill \
            import refill as refillMenu
        refillMenu(self._transformMenu)
        self._transformMenu.setEnabled(bool(self._curves))
        if not self._curves:
            return

        def operations(parent, curves):
            for operation, label in (('scale', 'Scale…'),
                                     ('shift', 'Shift…'),
                                     ('normalize', 'Normalize…')):
                action = QAction(label, parent)
                action.triggered.connect(
                    lambda checked=False, curves=curves, op=operation:
                    askTransform(self, curves, op))
                parent.addAction(action)
            action = QAction('Reset', parent)
            action.triggered.connect(
                lambda checked=False, curves=curves:
                askTransform(self, curves, 'reset'))
            parent.addAction(action)

        allMenu = QMenu('All curves', self._transformMenu)
        operations(allMenu, [trace.curve for trace in self._curves])
        self._transformMenu.addMenu(allMenu)
        self._transformMenu.addSeparator()
        for trace in self._curves:
            label = getattr(trace.legend, 'text', None) \
                or self.labelOf(trace, trace.fixed)
            subMenu = QMenu(label, self._transformMenu)
            operations(subMenu, [trace.curve])
            self._transformMenu.addMenu(subMenu)

    def _refillRenameMenu(self):
        """One sub-menu per curve the figure holds now, named by its legend.

        Rebuilt on every opening, so the lines answer for the curves on
        screen and not for the ones at the last right click. Each sub-menu
        binds the curve it names, not its draw-order index. The name is
        asked in a dialogue; the way back to the derived label is offered
        only for a curve a hand has renamed, so the menu never offers to
        restore a label that was never taken off.
        """
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill \
            import refill as refillMenu
        refillMenu(self._renameMenu)
        self._renameMenu.setEnabled(bool(self._curves))
        for trace in self._curves:
            label = getattr(trace.legend, 'text', None) \
                or self.labelOf(trace, trace.fixed)
            subMenu = QMenu(label, self._renameMenu)
            action = QAction('Rename curve…', subMenu)
            action.triggered.connect(
                lambda checked=False, curve=trace.curve:
                askRename(self, curve))
            subMenu.addAction(action)
            if trace.legendName is not None:
                action = QAction('Restore original name', subMenu)
                action.triggered.connect(
                    lambda checked=False, curve=trace.curve:
                    self.clearLegendName(curve))
                subMenu.addAction(action)
            self._renameMenu.addMenu(subMenu)

    def _removeTrace(self, trace):
        """Take one trace off, resolved by identity, as the menu bound it."""
        for index, held in enumerate(self._curves):
            if held is trace:
                self.removeCurve(index)
                return

    def _removeAllCurves(self):
        if self._curves:
            self.removeCurve()

    def _forgetFromBookkeeping(self, removed):
        """Take a removed quantity out of `figToNodes`, when it is the last.

        A session is saved from `figToNodes`, not from the traces, so a
        curve the user removed would come back on a restore if the record
        kept it. The record is keyed by node, and one node can draw
        several traces, so the entry goes only when no held trace comes
        from that node any more.
        """
        api = self._api() if self._api is not None else None
        figureKey = getattr(self, 'figureKey', None)
        if api is None or not figureKey:
            return
        dic = api.figToNodes.get(figureKey)
        if not dic:
            return
        still = {key for trace in self._curves
                 for key in [self._bookkeepingKey(trace)] if key is not None}
        for trace in removed:
            key = self._bookkeepingKey(trace)
            if key is not None and key not in still:
                dic.pop(key, None)
        if not dic:
            api.figToNodes.pop(figureKey, None)

    @staticmethod
    def _bookkeepingKey(trace):
        """The `figToNodes` key of one trace, or None when it has no source."""
        source = trace.treeNode.getDataSource()
        return source.dataKey(trace.treeNode) if source is not None else None

    def traces(self):
        return list(self._curves)

    def errorQuantities(self):
        """Which drawn curve came from which node, as [(node, curve)].

        The error bars and the confidence band are drawn per curve and read from
        that curve's node, and on a figure holding several quantities this is the
        only place holding the pairing.
        """
        return [(trace.treeNode, trace.curve) for trace in self._curves]

    # ---------------------------------- what the Configure Plot window is asked

    def styleCurves(self):
        """The traces hand styling may change, in the order they were drawn.

        `listDataItems()` answers the `PlotDataItem`s of the plot and none of what
        this frame adds to it -- error bars, confidence band, legend -- so no list
        of item types to skip is needed to keep the decorations out of the rows.
        """
        return list(self.pgPlotWidget.getPlotItem().listDataItems())

    def styleText(self):
        """The plot item holding this figure's title and its two labels."""
        return self.pgPlotWidget.getPlotItem()

    def styleMargins(self):
        """None: the margins section belongs to a window that lays panels out.

        A figure of curves has one plot over its own controls; a margin there is a
        strip of nothing between the plot and its sliders, not room between panels.
        """
        return None

    def tracesForStyling(self):
        """[(treeNode, index, curve)]; the index ranks a trace among *its* quantity's.

        A session names a trace by the quantity it came from and its rank among the
        traces that quantity drew, because a figure gains and loses quantities
        while a file sits in a folder: a rank over the whole figure would move when
        somebody adds a curve, and style the wrong trace.
        """
        ranks = {}
        entries = []
        for trace in self._curves:
            index = ranks.get(trace.treeNode, 0)
            ranks[trace.treeNode] = index + 1
            entries.append((trace.treeNode, index, trace.curve))
        return entries

    # ------------------------- what the curve transforms ask of the window

    def transformEntries(self):
        """[(legend label, curve)] for every curve the figure holds, in draw order.

        The strip under the figure spells its rows from these, and the
        *Transform curve* sub-menu names its sub-menus from them: one
        spelling, shared by the two places that have to name the same curve.
        """
        return [(getattr(trace.legend, 'text', None)
                 or self.labelOf(trace, trace.fixed), trace.curve)
                for trace in self._curves]

    def _refreshTransformStrip(self):
        strip = getattr(self, 'transformStrip', None)
        if strip is not None:
            strip.refresh()

    # ---------------------------------------------------------- what a hand names

    def legendNameOf(self, curve):
        """The name a hand gave that curve, or None when the legend is derived.

        The name is the trace's own state, kept beside its transform, so a
        slider re-read -- which re-spells every legend from `labelOf` --
        keeps it. `setLegendName` is the only place it is laid down.
        """
        for trace in self._curves:
            if trace.curve is curve:
                return trace.legendName
        return None

    def setLegendName(self, curve, name):
        """Name that curve `name`, replacing whatever the legend spelled.

        The whole label goes: the path, the indices, the case prefix. A
        blank name is refused -- the legend would say nothing at all -- and
        the name is kept on the trace, so the next `_relabelLegends` spells
        it again rather than the derived path.
        """
        if not name or not str(name).strip():
            raise ValueError('A legend name must not be blank.')
        for trace in self._curves:
            if trace.curve is curve:
                trace.legendName = str(name).strip()
                if trace.legend is not None:
                    trace.legend.setText(trace.legendName)
                return True
        return False

    def clearLegendName(self, curve):
        """Take a hand's name off that curve, and spell the legend again.

        Answers whether the curve was renamed, so a caller can tell a
        restore that landed from one that found nothing to take off.
        """
        for trace in self._curves:
            if trace.curve is curve:
                was = trace.legendName is not None
                trace.legendName = None
                if trace.legend is not None:
                    trace.legend.setText(self.labelOf(
                        trace, self._labelSlices(trace)))
                return was
        return False

    def transformOf(self, curve):
        """The (factor, offset) this figure has on that curve, (1, 0) when none.

        The transform family asks it before composing the next one, because the
        affine is the figure's state, not something to be read back off painted
        values: scale what a shift already moved, divide what a scale already
        stretched.
        """
        for trace in self._curves:
            if trace.curve is curve:
                return trace.transform.affine()
        return (1.0, 0.0)

    def setTransform(self, curve, factor, offset):
        """Lay (factor, offset) on the values this row was read with, and redraw.

        The one place the figure writes a hand's affine, so a row moved under a
        slider and a curve dressed by a session meet the same record. False when
        the curve is not one this figure draws.
        """
        for trace in self._curves:
            if trace.curve is curve:
                trace.transform.set(factor, offset)
                trace.transform.drawInto(trace.curve)
                # The bars and the band hang from those values: a hand changing the
                # affine changes what they are an extent over, so they are drawn
                # again -- the same redraw `refresh` already asks when a slider
                # re-reads the curve under them.
                self.errors.refresh()
                self._refreshTransformStrip()
                return True
        return False

    def clearTransform(self, curve):
        """Take the transform off that curve, leaving the values the read left.

        False when the curve is not one this figure draws, True when there was
        something on it to take off -- which asks whether a hand was on the
        curve, not whether its affine happens to be the identity one: a hand
        that asked to be multiplied by 1 asked for a transform, and `reset_curve`
        owes it an answer rather than a "nothing to take off".
        """
        for trace in self._curves:
            if trace.curve is curve:
                was = trace.transform.isTouched()
                trace.transform.clear()
                trace.transform.drawInto(trace.curve)
                self.errors.refresh()
                self._refreshTransformStrip()
                return was
        return False

    def sliceKeys(self):
        return list(self._slices)

    def addSlices(self, slices):
        for sl in slices:
            if sl.key not in self._slices:
                self._slices[sl.key] = sl
        self.sliceControls.setSlices(list(self._slices.values()))

    def accepts(self, treeNode, tensor=False):
        """Whether this quantity may be drawn here -- the gate the menus ask.

        The abscissa: a curve figure has one bottom label, and
        `QVizCurveAbscissa.choose` answers whether the quantity can be read along
        it. The arrays are not asked here any more, for either representation:
        the sliders are per array, so a tensor carries the slider of the arrays
        it leaves out beside whatever the figure already holds, and an element
        is frozen on the arrays it stands on -- the rule `plot` applies, and the
        only refusal left is an abscissa this quantity cannot run along.

        This answers without reading anything, so a right click can ask it of
        every open figure.
        """
        axesSpec = QVizAxesSpec.fromTreeNode(treeNode)
        return chooseAbscissa(axesSpec, self.abscissa) is not None

    def _settleArrays(self, axesSpec, abscissa, tensor):
        """Which arrays this figure walks, with this trace added to it.

        A tensor puts every array it leaves out under a slider, and the figure
        holds the union of the arrays its tensors walk: a second tensor of
        another array adds that array's slider beside the first, and a slider
        walks only the curves of the array it names -- which is what `_pinning`
        decides per trace, and what `refresh` re-reads per curve. The one that
        settles it first is only the one whose arrays the figure holds before
        any other: a figure that holds none takes the arrays the first tensor
        asks, exactly as it did when the band was one for the whole figure.
        An element adds no array: it is asked as one element, and it stays
        where the tree stands on it -- `_pinning` freezes it on the figure's
        band when there is one, and leaves it pinned on its own when there is
        not yet.
        """
        if tensor:
            self.walkingArrays = self.walkingArrays \
                | arraysLeftOut(axesSpec, abscissa)

    @staticmethod
    def _pinning(pinned, tensor, walkingArrays, named=None):
        """Split the axes a trace leaves out into its own and the figure's.

        An array of structures the tree is standing on belongs to the identity of
        the element the user asked for: another curve of the same array in the
        same figure is a different element, so the two cannot share a control --
        measured, sharing one read the second element at the first one's index. A
        coordinate of the leaf is not: two quantities of one array are sampled on
        the same grid, and one control moving both is what makes them comparable.
        Under `tensor` the array itself is the question, so it goes under a
        slider too.

        An element asked into a figure that *is* walking arrays is the exception:
        there the sliders answer the tensor, and the curve the user asked for as
        one element must not move under them -- it is frozen on every axis it
        leaves out, and its legend spells the index set.

        `named` is the axes the caller fixed to specific indices, and a NAMED
        axis is pinned on the trace whatever else the figure holds: the index is
        the ask. It used to take the control when the figure held no other curve
        of that leaf -- so one psi slider sat under a figure whose psi was fixed
        by the ask, and moving it rewrote one of four curves the user had just
        pinned. A sweep over a coordinate is a different ask: the tree's element
        with no index named, which keeps its slider, or *Explore this tensor*.
        """
        named = dict(named or {})
        fixed = {}
        movable = []
        frozen = bool(walkingArrays) and not tensor
        for axis in pinned:
            if tensor:
                movable.append(axis)
            elif axis.origin == QVizAxis.LEAF:
                # A coordinate of the leaf: named by the caller, it is pinned;
                # left unnamed, it is a control of the figure, which the tree's
                # element sweeps from the element it stands on.
                if axis.key() in named:
                    fixed[axis.key()] = named[axis.key()]
                elif frozen:
                    fixed[axis.key()] = axis.index
                else:
                    movable.append(axis)
            else:
                # A non-leaf axis (an array of structures) is not a slider to
                # sit on: it names a family member, the one the path fixed.
                # Asking the caller's index for a DIFFERENT member is a
                # different element, not a position on this one -- it is left
                # fixed at the path's index, and the caller's `setIndex` for it
                # fails, which is the genuine refusal (a different member of the
                # family, by index) rather than a silent move to that member.
                fixed[axis.key()] = axis.index
        return fixed, movable

    def _readSlices(self, fixed, movable):
        """{axis key: index} for one read: what the trace fixes, plus the sliders.

        Handed to the read explicitly rather than left to it. `GetSignal` falls
        back on this figure's controls, whose index set belongs to whatever moved
        them last, and that is how the second element of an array ended up read at
        the first element's index.
        """
        chosen = self.sliceControls.indices()
        slices = dict(fixed)
        for axis in movable:
            index = chosen.get(axis.key())
            if index is None:
                index = axis.index
            slices[axis.key()] = 0 if index is None else int(index)
        return slices

    def _controlsFor(self, access, treeNode, movable, tensor,
                     as_function_of_time, abscissa):
        """The sliders this quantity earns, with the lengths the values answer.

        `slicesFor` answers every axis the read leaves out, because a leaf axis
        length exists only in the values; a control is then kept for the axes this
        trace actually follows, which is what makes an element different from a
        tensor: the element fixes the arrays the tree stands on and keeps only its
        own coordinate, while an element frozen by a tensor figure follows nothing
        and gets no control at all -- its index set is in the legend, and no
        slider may move a curve the user asked for as one element.

        The abscissa goes to `slicesFor` with the rest, because which axes are
        left out depends on it: the same quantity offers a coordinate slider on a
        figure drawn against time and a time-slice slider on one drawn against
        that coordinate.
        """
        slices = access.slicesFor(treeNode, plotWidget=self,
                                  as_function_of_time=as_function_of_time,
                                  abscissa=abscissa)
        if tensor:
            return slices
        movableKeys = {axis.key() for axis in movable}
        return [sl for sl in slices if sl.key in movableKeys]

    def labelOf(self, trace, slices):
        """The legend text of one trace: the path, its array indices, and the
        coordinates it pins by itself.

        `slices` is where the read took its indices, so an array a tensor walks
        is spelled where its slider stands now -- the label of a curve whose
        slider moved has to name the element it is now, not the one the figure
        opened on. What comes from `trace.fixed` instead is a coordinate this
        trace pins on its own: the row the caller named, or a curve frozen under
        another's sliders. An index the figure itself carries on a control is
        not spelled here, because the control's row says it.

        When the figure mixes curves from two or more cases, the case of
        this trace leads the label -- `west 54924.0 — magnetics...` -- so
        two curves of the same path from different shots are two legends
        and not one name twice. A figure of one case spells no case at
        all: the prefix answers for a mix, not for every curve.

        A name a hand gave this trace replaces all of it -- the path, the
        indices, the case -- and survives a slider re-read, because the
        name is kept on the trace and not spelled from where it stands.
        """
        if trace.legendName is not None:
            return trace.legendName
        return self._casePrefixFor(trace.treeNode) + \
            elementLabel(trace.treeNode, trace.pinned, slices,
                         trace.fixed) + trace.suffix

    def _casePrefixFor(self, treeNode):
        """The case of one trace, leading its legend, when the figure mixes cases.

        The distinct URIs of the figure's node traces decide: one case
        (or none, for a figure of free curves) spells nothing, two or
        more spell their short label -- `caseLabel`, the one the window
        title uses -- ahead of the path. A trace whose source carries no
        URI gets no prefix even in a mixed figure: nothing names its case.
        """
        uris = set()
        for trace in self._curves:
            uri = getattr(trace.treeNode.getDataSource(), 'uri', None)
            if uri:
                uris.add(uri)
        if len(uris) < 2:
            return ''
        uri = getattr(treeNode.getDataSource(), 'uri', None)
        if not uri:
            return ''
        # Imported here, like `titleWithCases` does: the data source's
        # import chain feeds this module's neighbours, and the two must
        # not look at each other at import time.
        from imasviz.VizDataSource.QVizIMASDataSource import caseLabel
        return caseLabel(uri) + ' — '

    def _labelSlices(self, trace):
        """Where this trace stands, for spelling its legend.

        A frozen trace stands where it was frozen (`fixed`); a live one
        stands where the figure's controls stand now -- the same split
        `refresh` and `keepCurve` spell their legends with.
        """
        return trace.fixed if trace.isFrozen() \
            else self._readSlices(trace.fixed, trace.movable)

    def _relabelLegends(self):
        """Re-spell every legend from where its trace stands now.

        The case mix is a property of the figure, not of the trace that
        just arrived: adding a curve from a second case prefixes every
        legend, and taking the last curve of a case back leaves the rest
        unprefixed again. `plot` sets its own legend text from the label
        it read before the trace joined, so it calls this once the rows
        are down, as `removeCurve` and `dropKeptCurve` do on the way out.
        """
        for trace in self._curves:
            if trace.legend is not None:
                trace.legend.setText(self.labelOf(trace,
                                                  self._labelSlices(trace)))

    def legendLabelFor(self, name):
        """The legend label pyqtgraph just made for one curve, or None.

        Kept so the label of a curve whose sliders move can follow them: a legend
        naming the element the figure opened on is wrong once the user moved one.
        Measured on pyqtgraph 0.13.7, `Legend.item(curve)` answers None for the
        `PlotDataItem` a `plot()` call hands back -- the entry is registered under
        the curve item built inside it -- so the entry is taken where it is put:
        last in the legend, matched on the text asked for so that a curve which
        drew no label is not credited with the previous curve's.
        """
        legend = self.pgPlotWidget.getPlotItem().legend
        if legend is None or not legend.items:
            return None
        _, text = legend.items[-1]
        return text if text.text == name else None

    def logChannel(self):
        """The log panel of the shot view the figure's curves came from."""
        for trace in reversed(self._curves):
            uri = getattr(trace.treeNode.getDataSource(), 'uri', None)
            if uri:
                return uri
        return 'IMASViz'

    def accessFor(self, treeNode):
        return QVizTensorDataAccess(treeNode.getDataSource())

    def dataPathOf(self, treeNode):
        path = treeNode.getParametrizedDataPath()
        return path if path else treeNode.getName()

    def setAbscissaLabel(self, axesSpec):
        """Label the abscissa from the abscissa the figure settled on.

        Asked with the abscissa rather than with the answer to "did the read walk
        the dynamic array", because those are not the same question: a quantity
        whose own coordinate *is* a time base is sliced at one element of a static
        array and still runs along the clock, and labelling it `time[s]` is what
        the numbers say.

        Set from the figure, not from the last trace: measured before, a figure
        opened on `profiles_1d.f` was labelled `psi`, and adding `.psi` to it
        relabelled the same axis `dimension 1` -- under a curve nobody had asked
        for, against numbers that had never been taken on that axis.
        """
        name, units = abscissaLabel(axesSpec, self.abscissa)
        if name:
            self.pgPlotWidget.setLabel('bottom', name, units=units)

    def setQuantityLabel(self, treeNode):
        """Label the ordinate with the quantity of this trace, unit and all."""
        quantity = treeNode.getName() or ''
        units = treeNode.getUnits()
        if units:
            quantity += '[' + units + ']'
        self.pgPlotWidget.setLabel('left', quantity)

    def getPlotAxis(self):
        """The legacy spelling of the abscissa this figure draws.

        `isPlotToPerformAlongTimeAxis` (a legacy method still called by the
        read when `abscissa` is not passed) asks for this. The answer is the
        one the figure settled on, spelled the way that method reads it:
        "TIME" for the clock, "COORDINATE1" for a coordinate.
        """
        from imasviz.VizDataAccess.QVizCurveAbscissa import TIME
        if self.abscissa == TIME:
            return 'TIME'
        if self.abscissa is not None:
            return 'COORDINATE1'
        return 'DEFAULT'
