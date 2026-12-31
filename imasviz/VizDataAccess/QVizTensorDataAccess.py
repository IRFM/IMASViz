# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

import logging

import numpy as np

from imasviz.VizAnalysis.lttb import downsample_lttb
from imasviz.VizDataAccess.QVizAxesSpec import QVizAxesSpec, QVizAxis
from imasviz.VizDataAccess.QVizCurveAbscissa import (TIME, dynamicArrayAxis,
                                                     plottedPositions)
from imasviz.VizDataAccess.QVizSlices import (QVizSlice, frameLabel, sliceLabel,
                                              slicesFor)
from imasviz.VizDataAccess.QVizTensorExtractor import QVizTensorExtractor
from imasviz.VizEntities.QVizDataArrayHandle import QVizDataArrayHandle, ArrayCoordinates
from imasviz.VizUtils import QVizPreferences


# How many pictures one image figure holds. Three is what stays readable next to
# a colour bar on one screen; the axis they are taken from is often longer, which
# is why the window moves rather than the count growing.
FRAMES = 3

# How many samples one drawn curve holds at most, per pixel of the viewport
# it is drawn into: the 1D answers are downsampled by LTTB (VizAnalysis/lttb.py)
# to that many, first and last included, so a history of 17 344 samples
# costs one polyline per pixel instead of one per sample, and the values a
# frame stores follow the read. A frame not laid out yet has no viewport to
# ask, so the fallback width stands in until the first re-read -- a refresh
# re-asks with the real width. The bounds keep a tiny viewport from
# collapsing a curve to nothing and a very wide one from keeping
# everything.
POINTS_PER_PIXEL = 1.0
MIN_DISPLAY_POINTS = 10
MAX_DISPLAY_POINTS = 10000
FALLBACK_DISPLAY_WIDTH = 1024


class QVizTensorDataAccess:
    """The widgets' data access, reading a quantity whole instead of slice by slice.

    GetSignal answers either a (t, r) pair -- one row each, the way the plot code
    indexes them -- or a QVizDataArrayHandle for a two-dimension leaf. The curve,
    table and stacked frames consume the pair, the image frames the handle; which
    of the two a node gets follows from its axes, and a frame handed a shape it
    cannot read is a wrong routing, not a question for this access.

    What changes against the reader this one replaces is the number of reads. The
    other built one Python expression per time slice and evaluated it
    (getDataTimeSlices, then evalPath in the loop), and it decided what to build
    from the leaf's nominal dimension -- is0DAndDynamic, is1DAndDynamic,
    is2DAndDynamic -- which is why a quantity in three arrays of structures had
    no branch at all. Here the quantity is read once along all of its axes, and
    the slice a plot needs is one index into it: the rank stops being a case
    distinction.
    """

    def __init__(self, dataSource):
        self.dataSource = dataSource

    def GetSignal(self, treeNode, plotWidget=None, as_function_of_time=None,
                  coordinate_index=0, time_index=None, slices=None,
                  abscissa=None, max_points=None, window=None):
        """The quantity, read whole and reduced to what this plot draws.

        slices is {axis key: index}: the index to read each axis the plot does
        not draw at. It overrides the index the tree carries for an array of
        structures and the coordinate_index for a leaf axis, which is what a
        slice control is for. Left alone, the answer is the one the tree's own
        indices give.

        max_points caps the samples of a one-dimensional answer. Left alone
        the cap follows the viewport of `plotWidget` -- one sample per
        pixel, see `_displayThreshold` -- and a caller that asks for the
        values themselves (`get_signal`, a preview) passes an explicit
        number, or 0 for no cap: the reduction is a drawing budget, and a
        value read is not a drawing. The cap is applied by LTTB
        (VizAnalysis/lttb.py), which keeps the first and the last sample
        and the samples farthest from the line between them, so the
        picture keeps its peaks and kinks where a stride would drop
        them; a two-dimensional answer (a picture) is never reduced, and
        a sample that is not finite leaves the answer whole.

        window is (x0, x1) on the abscissa, for a curve along a time
        base only -- whether the curve walks a dynamic array or draws
        along the leaf's own time coordinate: the read then takes only
        the native samples inside the window, instead of walking the
        whole history and reducing it. The dynamic-array road takes
        the window through `DBEntry.get_sample` on the native time
        base (see `_windowedExtractor`); the leaf road selects the
        samples off the read just taken, because `get_sample` on
        that road answers values that do not match the history.
        That is the zoom re-read: the LTTB cap above leaves as many
        samples as the viewport is wide over the whole history, so
        zooming in shows a thinning curve. The window is the budget,
        so a windowed read is not reduced again: every native sample
        inside it is returned, and the point count grows with the
        zoom instead of staying at the viewport width. A window on
        any other read is ignored -- a profile at one instant has
        no window to take.
        """
        axesSpec, timeAxis, alongTime, _ = \
            self.plan(treeNode, plotWidget, as_function_of_time, abscissa)
        extractor = QVizTensorExtractor(treeNode.getIDSRef())
        if time_index is None:
            time_index = int(treeNode.timeValue())
        if slices is None:
            # A plot frame that carries slice controls decides them; the axes
            # those controls offer are the ones this read fixes, because both
            # come out of plan(). A curve frame passes an explicit mapping
            # instead, because on a figure holding two elements of one array the
            # controls answer for whichever moved them last -- see
            # QVizCurvePlot._readSlices.
            controls = getattr(plotWidget, 'sliceControls', None)
            if controls is not None:
                slices = controls.indices()

        if alongTime:
            return self._curveAlongTime(treeNode, axesSpec, extractor, timeAxis,
                                        coordinate_index, slices, plotWidget,
                                        max_points, window=window)
        return self._sliceAtTime(treeNode, axesSpec, extractor, plotWidget,
                                 coordinate_index, time_index, slices,
                                 max_points, window=window)

    def plan(self, treeNode, plotWidget=None, as_function_of_time=None,
             abscissa=None):
        """What this plot draws, and therefore which axes must be fixed.

        One place decides it, because the read, the slice controls and the axis
        labels all have to agree: a control for an axis the plot already draws,
        no control for an axis the read silently fixes, or a label naming a
        different axis than the one the numbers came off, all look right until
        the numbers move under the user.

        `abscissa` is the axis a **curve figure** has already settled on, as
        `QVizCurveAbscissa` spells its identity. When a figure has one, the read
        follows it: a curve added to a figure that runs along time is read along
        time, whatever the quantity's own default would have been. Measured
        before that: a figure opened on `equilibrium.time_slice[i].profiles_1d.f`
        drew 101 points against `psi`, and adding `.psi` to it drew 101 points
        against the index and rewrote the figure's one bottom label from `psi` to
        `dimension 1`.

        Left out, the question falls back on the node -- which is what the table
        and stacked windows still ask, through the `plotAxis` spelling their
        menus document (`New (default axis)` / `New ('TIME' axis)`).
        """
        axesSpec = QVizAxesSpec.fromTreeNode(treeNode)
        timeAxis = self._timeAxis(axesSpec)
        if abscissa is not None:
            # The clock, walked by walking the dynamic array. A quantity whose
            # own coordinate *is* a time base has no dynamic array to walk --
            # `magnetics.flux_loop[i].flux.data` on the reference case -- and it
            # is sliced at one element while still running along the clock.
            alongTime = abscissa == TIME and timeAxis is not None
        else:
            if as_function_of_time is None:
                as_function_of_time = \
                    treeNode.isPlotToPerformAlongTimeAxis(plotWidget=plotWidget)
            alongTime = bool(as_function_of_time) and timeAxis is not None
        return axesSpec, timeAxis, alongTime, self._plottedPositions(axesSpec,
                                                                     timeAxis,
                                                                     alongTime)

    def _plottedPositions(self, axesSpec, timeAxis, alongTime):
        return plottedPositions(axesSpec, alongTime)

    def slicesFor(self, treeNode, plotWidget=None, as_function_of_time=None,
                  coordinate_index=0, frames=None, abscissa=None):
        """The axes this plot does not draw, ready for a control.

        A leaf axis length comes from the values themselves: the dictionary
        often names no node for it (the 1..N spelling), so the only length that
        means anything is the length of what was read.

        frames is the position of the axis the figure reads across its images;
        it is on screen, so it gets no control. See framesFor.
        """
        axesSpec, timeAxis, alongTime, plotted = \
            self.plan(treeNode, plotWidget, as_function_of_time, abscissa)
        lengths = self._readLengths(treeNode, axesSpec, timeAxis)
        return slicesFor(axesSpec, plotted, lengths, frames=frames)

    def _readLengths(self, treeNode, axesSpec, timeAxis):
        """How long each axis of the quantity is, as far as anything knows.

        From the values when they were read, from the tree when the axis is an
        array of structures: the dictionary states those lengths and the shot
        need not be opened to ask.
        """
        aosIndices = self._fixedIndices(axesSpec, timeAxis=timeAxis,
                                        timeIndex=None, slices=None)
        tensor = QVizTensorExtractor(treeNode.getIDSRef()).extract(axesSpec,
                                                                   aosIndices)
        lengths = {}
        for valueAxis, position in enumerate(self._keptAxes(axesSpec, aosIndices)):
            if valueAxis < tensor.values.ndim:
                lengths[axesSpec.axes[position].key()] = tensor.values.shape[valueAxis]
        for axis in axesSpec.axes:
            if axis.origin == QVizAxis.AOS and axis.length is not None:
                lengths.setdefault(axis.key(), axis.length)
        return lengths

    def framesFor(self, treeNode, plotWidget=None, as_function_of_time=False):
        """The axis a figure reads across its images, or None when nothing to spread.

        An image draws two axes and pins the rest with a control each. One pinned
        axis is better read between the pictures than under a slider: three
        elements of the dynamic array side by side are the only way to compare
        time slices, and a leaf with more axes than a picture draws has to put
        one of them somewhere the user can see it.

        The dynamic array wins when the quantity has one -- a picture never runs
        along time, so that axis is already outside the picture. Otherwise it is
        an axis the figure would otherwise pin: one of the leaf's own when there
        are more than two to draw, else the outermost of the pinned ones.
        """
        axesSpec, timeAxis, _, plotted = \
            self.plan(treeNode, plotWidget, as_function_of_time)
        position = self._framesPosition(axesSpec, timeAxis, plotted)
        if position is None:
            return None
        axis = axesSpec.axes[position]
        # An array of structures carries its length on the tree, and that is the
        # length the read validates a slice index against -- so answering it needs
        # no shot open. Only an axis the dictionary leaves unbounded has to be
        # measured on the values, and measuring it means leaving it open: reading
        # a whole axis to answer a question the tree already answers would be paid
        # once per selected node, on the way to deciding where to draw it.
        length = axis.length
        if length is None:
            length = self._readLengths(treeNode, axesSpec,
                                       timeAxis).get(axis.key())
        return QVizSlice(axis, length=length,
                         index=axis.index if axis.index is not None else 0,
                         position=position)

    def GetFrames(self, treeNode, plotWidget=None, start=0, count=FRAMES,
                  as_function_of_time=False):
        """The pictures of one figure: the same quantity at successive elements.

        Answers [(handle, index, label), ...], one per image. Each element is
        read on its own, which is cheaper than it looks: the extractor indexes
        the array of structures before descending into it, so a window of three
        reads three elements and not the whole axis.

        The indices of the axes the figure pins come from its controls, so the
        pictures differ only by the axis they are spread over.
        """
        axesSpec, timeAxis, _, plotted = \
            self.plan(treeNode, plotWidget, as_function_of_time)
        position = self._framesPosition(axesSpec, timeAxis, plotted)
        if position is None:
            raise ValueError('Nothing to spread over images: nothing around "' +
                             self._pathOf(treeNode) + '" is pinned.')
        axis = axesSpec.axes[position]

        slices = {}
        controls = getattr(plotWidget, 'sliceControls', None)
        if controls is not None:
            slices.update(controls.indices())

        values = None
        if timeAxis is not None and axis is timeAxis:
            values = QVizTensorExtractor(treeNode.getIDSRef()).timeBase(axesSpec)

        frames = []
        for index in range(int(start), int(start) + int(count)):
            slices[axis.key()] = index
            frames.append((self.GetSignal(treeNode=treeNode, plotWidget=None,
                                          as_function_of_time=False, slices=slices),
                           index, frameLabel(axis, index, values)))
        return frames

    def _framesPosition(self, axesSpec, timeAxis, plotted):
        if timeAxis is not None:
            return axesSpec.axes.index(timeAxis)
        if len(plotted) > 2:
            return plotted[0]
        pinned = [position for position in range(len(axesSpec.axes))
                  if position not in plotted]
        return pinned[0] if pinned else None

    def _pathOf(self, treeNode):
        path = treeNode.getParametrizedDataPath()
        return path if path else treeNode.getName()

    def _timeAxis(self, axesSpec):
        """The array of structures carrying the time index, if there is one."""
        return dynamicArrayAxis(axesSpec)

    def _fixedIndices(self, axesSpec, timeIndex=None, timeAxis=None, slices=None):
        """The index every array of structures is read at.

        An array of structures is not an axis of the plot: the tree already
        carries the index the user picked for it, and the current path
        substitutes the same values when it builds its time slices. Only the
        dynamic array can stay open, and only when the curve runs along time.
        """
        indices = {}
        for axis in axesSpec.axes:
            if axis.origin != QVizAxis.AOS:
                continue
            if timeAxis is not None and axis.level == timeAxis.level:
                index = self._effectiveTimeIndex(axesSpec, timeAxis, timeIndex,
                                                 slices)
                if index is not None:
                    indices[axis.level] = index
                continue
            indices[axis.level] = self._sliceIndex(axis, slices, axis.index)
        return indices

    def _effectiveTimeIndex(self, axesSpec, timeAxis, timeIndex, slices):
        """Which element of the dynamic array this read takes.

        A slice control wins over the index the caller passes. A curve along time
        draws that array, so it offers no control for it and the caller's index
        stands; an image does not draw it, so its control is where the user picks
        the time slice, and a read that ignored the control would leave the
        picture alone while its control moved.

        None means nothing decides it, which is the curve-along-time case: the
        array stays an axis of the tensor.
        """
        if timeAxis is None:
            return timeIndex
        # Read the control off the mapping rather than through _sliceIndex: that
        # one turns a missing index into 0, which would fix the dynamic array at
        # its first element on a curve that draws it -- collapsing the curve to a
        # point, silently.
        chosen = None if slices is None else slices.get(timeAxis.key())
        if chosen is None:
            return timeIndex
        return self._sliceIndex(timeAxis, slices, chosen)

    def _sliceIndex(self, axis, slices, default):
        """Where to read one axis: the slice control wins over the tree.

        Validated against the length the tree carries, because a slice index
        comes from a control the user moves: out of range it must say which
        axis is out, not raise an IndexError about a numpy axis.
        """
        index = default
        if slices is not None:
            chosen = slices.get(axis.key())
            if chosen is not None:
                index = chosen
        if index is None:
            index = 0
        index = int(index)
        if axis.length is not None and not 0 <= index < int(axis.length):
            raise ValueError("Slice index " + str(index) + " for '" +
                             sliceLabel(axis) + "' is out of the " +
                             str(axis.length) + " elements of that axis.")
        return index

    def _curveAlongTime(self, treeNode, axesSpec, extractor, timeAxis,
                        coordinate_index, slices=None, plotWidget=None,
                        max_points=None, window=None):
        """The quantity read along the dynamic array, one point per time slice.

        The leaf's own axes are read at coordinate_index, which is what the
        current path does by appending [coordinate_index] to each slice path.
        """
        if window is not None:
            extractor = self._windowedExtractor(treeNode, axesSpec, window)
        aosIndices = self._fixedIndices(axesSpec, timeIndex=None, timeAxis=timeAxis,
                                        slices=slices)
        tensor = extractor.extract(axesSpec, aosIndices)
        values = self._fixLeafAxes(axesSpec, self._keptAxes(axesSpec, aosIndices),
                                   tensor.values, coordinate_index, slices)
        if values.size == 0:
            # The leaf's own axis holds no value in this case, so there is no
            # point per time slice either. Dropping the time axis with it is
            # what the current path does by discarding every slice that failed
            # to evaluate, and it keeps the two rows the plot code zips equal.
            return np.array([np.asarray([])]), np.array([np.asarray([])])
        # A windowed read is not reduced: the window is the budget, and
        # every native sample inside it is returned. Capping it again
        # at the viewport width would keep the point count of the
        # whole-history draw, whatever the zoom.
        return self._downsampleCurve(tensor.timeAxisValues(), values,
                                     plotWidget,
                                     0 if window is not None else max_points)

    def _windowedExtractor(self, treeNode, axesSpec, window):
        """An extractor over only the native samples inside `window`.

        The dynamic-array road only: a curve that walks a time array
        of structures. A curve running along the leaf's own time
        coordinate is windowed locally instead, in `_sliceAtTime` --
        the leaf is one array of the cached IDS, and `get_sample`
        on that road answers values that do not match the history
        (measured on `bolometer/power_radiated_total`, homogeneous
        time 0: attenuated, shifted values, lazy or not).

        `DBEntry.get_sample` is asked with an explicit time base --
        the native times the cached IDS holds inside the window --
        and `LINEAR_INTERP`: interpolating at the knots returns the
        native values, so the read is windowed, not resampled. That
        is the only mode this stack answers: without `dtime` the
        Access Layer refuses with "Missing interpmode", and a uniform
        `dtime` (mode 2) interpolates the whole IDS -- 31 s measured
        on `equilibrium` occurrence 0, where the explicit base
        answers in 0,0 s. The sample is asked lazy, so only the path
        the extractor walks is read, and it is never cached: it is a
        window of one figure, not an occurrence.

        The sample reports `homogeneous_time = 1` whatever the case
        holds, so the extractor reads its time base from `IDS.time`
        -- the base just asked for -- and never from the per-element
        times, which the backend leaves at -9e40 on a sampled IDS.

        A refusal is raised by name: a window with fewer than two
        native samples, a case nobody holds open, or a `get_sample`
        the entry refuses. The frame keeps the curve it drew.
        """
        from imas import ids_defs
        x0, x1 = float(window[0]), float(window[1])
        if not x0 < x1:
            raise ValueError('The zoom window [%g, %g] is empty or inverted.'
                             % (x0, x1))
        base = QVizTensorExtractor(treeNode.getIDSRef()).timeBase(axesSpec)
        if base is None or len(base) == 0:
            raise ValueError('No native time base to window %r on.'
                             % (self._pathOf(treeNode),))
        native = np.asarray([value for value in base
                             if x0 <= float(value) <= x1], dtype=float)
        if native.size < 2:
            raise ValueError('The zoom window [%g, %g] holds %d native '
                             'sample(s) of %r: nothing to draw denser.'
                             % (x0, x1, native.size, self._pathOf(treeNode)))
        idsName = treeNode.getIDSName()
        occurrence = int(treeNode.getOccurrence() or 0)
        entry_for = getattr(self.dataSource, 'entryFor', None)
        if entry_for is not None:
            # A filtered IDS is windowed through the fast backend's
            # entry when it is switched on; entryFor falls back to
            # imas-core and names it in the log when it cannot.
            entry = entry_for(idsName, occurrence)[0]
        else:
            entry = getattr(self.dataSource, 'db_entry', None)
        if entry is None:
            raise ValueError('The case %s is not open: cannot window %r.'
                             % (getattr(self.dataSource, 'uri', None),
                                self._pathOf(treeNode)))
        try:
            sample = entry.get_sample(idsName, 0.0, 0.0, dtime=native,
                                      interpolation_method=ids_defs.LINEAR_INTERP,
                                      occurrence=occurrence, lazy=True)
        except Exception as error:
            raise ValueError('Cannot window %s occurrence %d of %s on '
                             '[%g, %g]: %s: %s'
                             % (idsName, occurrence,
                                getattr(self.dataSource, 'uri', None),
                                x0, x1, type(error).__name__, error)) from error
        return QVizTensorExtractor(sample)

    def _downsampleCurve(self, x, y, plotWidget, max_points):
        """The (x, y) pair of a one-dimensional answer, capped by LTTB.

        Only a single row on a single abscissa is reduced: a
        two-dimensional answer goes out as a `QVizDataArrayHandle`, whose
        coordinates are shared by every row, and reducing row by row
        would give the rows different abscissae -- the frames plot one
        `x[0]` for all of them. A pair that is not one row, or that fits
        under the cap, is returned as it was read.
        """
        x = np.asarray(x)
        y = np.asarray(y)
        if x.ndim != 1 or y.ndim != 1 or x.size != y.size:
            return np.array([x]), np.array([y])
        threshold = self._displayThreshold(plotWidget, max_points)
        if threshold is None or x.size <= threshold:
            return np.array([x]), np.array([y])
        reduced_x, reduced_y = downsample_lttb(x, y, threshold)
        return np.array([reduced_x]), np.array([reduced_y])

    def _displayThreshold(self, plotWidget, max_points):
        """How many samples a one-dimensional answer may hold, or None.

        An explicit `max_points` wins over the viewport: 0 (or less)
        means no cap, which is the value read a caller asks for. Left
        alone the cap is one sample per pixel of the frame's viewport,
        bounded by MIN_DISPLAY_POINTS and MAX_DISPLAY_POINTS -- a
        frame not laid out yet has no viewport, so the fallback width
        stands in and the first re-read re-asks with the real one.
        With `Downsample_curves` off, a drawing read (no explicit
        `max_points`) has no cap either: the preference is a drawing
        budget, and an explicit ask still wins over it.
        """
        if max_points is not None:
            value = int(max_points)
            if value <= 0:
                return None
            return max(MIN_DISPLAY_POINTS,
                       min(MAX_DISPLAY_POINTS, value))
        if not QVizPreferences.Downsample_curves:
            return None
        width = self._viewportWidth(plotWidget)
        if width is None or width <= 0:
            width = FALLBACK_DISPLAY_WIDTH
        return max(MIN_DISPLAY_POINTS,
                   min(MAX_DISPLAY_POINTS, int(width * POINTS_PER_PIXEL)))

    def _viewportWidth(self, plotWidget):
        """The pixel width of the plot's viewport, or None when there is none.

        A curve figure and a panel both hold their `pg.PlotWidget` as
        `pgPlotWidget`; a caller with no frame to draw into (a preview,
        a value read) has none to ask, and the fallback stands in.
        """
        if plotWidget is None:
            return None
        graphics = getattr(plotWidget, 'pgPlotWidget', None)
        if graphics is None:
            return None
        return int(graphics.viewport().width())

    def _keptAxes(self, axesSpec, aosIndices):
        """Which axes of the spec survive into the tensor values, in order.

        An array of structures read at a fixed index leaves no axis in values,
        while its coordinate still occupies a slot in axesValues. The two lists
        are therefore not indexed the same way: using a spec position as a numpy
        axis silently indexes the wrong dimension, which on a rank 3 quantity
        turns a curve into a third axis of its own.
        """
        return [position for position, axis in enumerate(axesSpec.axes)
                if axis.origin == QVizAxis.LEAF or axis.level not in aosIndices]

    def _sliceAtTime(self, treeNode, axesSpec, extractor, plotWidget,
                     coordinate_index, time_index, slices=None,
                     max_points=None, window=None):
        """One slice of the quantity, taken at the index the plot is on.

        Every array of structures is read at the index the tree carries (the
        dynamic one at time_index), so what is left is the leaf's own dimension
        or dimensions -- which is also why the leaf axes below are the value
        axes in order. A window, when the caller asks one, is taken on the
        leaf's own time coordinate, off the read just taken: the native
        samples inside it are selected from the coordinate and values, as
        `_curveAlongTime` takes its window through `get_sample` on the
        dynamic array.
        """
        timeAxis = self._timeAxis(axesSpec)
        # The labels are built below from the time index, so they have to be
        # told the index the read used: a picture taken at slice 1 and labelled
        # '[0]' is the drift this path exists to remove.
        time_index = self._effectiveTimeIndex(axesSpec, timeAxis, time_index,
                                              slices)
        aosIndices = self._fixedIndices(axesSpec, timeIndex=time_index,
                                        timeAxis=timeAxis, slices=slices)
        tensor = extractor.extract(axesSpec, aosIndices)
        leafAxes = [position for position, axis in enumerate(axesSpec.axes)
                    if axis.origin == QVizAxis.LEAF]

        if not leafAxes:
            return self._scalarVsPlottedAxis(treeNode, plotWidget,
                                             tensor.values)

        # A leaf axis can be the axis a figure reads across its images: the
        # pictures then differ by one element of that coordinate, which has to
        # come out of the values before anything is labelled.
        leafAxes, values = self._reducePinnedLeafAxes(axesSpec, leafAxes,
                                                      tensor.values, slices)

        if len(leafAxes) == 1:
            axis = axesSpec.axes[leafAxes[0]]
            coordinate = tensor.axesValues[leafAxes[0]]
            # A window, when it is one, is taken on the leaf's own
            # time coordinate, off the read just taken: the leaf is
            # one array of the cached IDS, so selecting its native
            # samples inside the window is exact and cheap, where
            # `get_sample` on this road answers values that do not
            # match the history (see `_windowedExtractor`). A window
            # on any other single axis -- a profile against psi, an
            # index -- is ignored, as a window on a picture is.
            windowed = window is not None and axis.is_time \
                and coordinate is not None
            if coordinate is None:
                coordinate = np.arange(values.shape[0])
            if windowed:
                x0, x1 = float(window[0]), float(window[1])
                if not x0 < x1:
                    raise ValueError('The zoom window [%g, %g] is empty '
                                     'or inverted.' % (x0, x1))
                inside = (coordinate >= x0) & (coordinate <= x1)
                if int(np.count_nonzero(inside)) < 2:
                    raise ValueError('The zoom window [%g, %g] holds %d '
                                     'native sample(s) of %r: nothing to '
                                     'draw denser.'
                                     % (x0, x1,
                                        int(np.count_nonzero(inside)),
                                        self._pathOf(treeNode)))
                coordinate = np.asarray(coordinate)[inside]
                values = np.asarray(values)[inside]
            # A windowed read is not reduced: the window is the budget,
            # and every native sample inside it is returned.
            return self._downsampleCurve(coordinate, values, plotWidget,
                                         0 if windowed else max_points)

        return self._dataArrayHandle(treeNode, axesSpec, tensor, leafAxes, values,
                                     plotWidget, coordinate_index, time_index)

    def _reducePinnedLeafAxes(self, axesSpec, leafAxes, values, slices):
        """Take out the leaf axes the plot fixes, and the axes they leave.

        Highest position first, so the axes below it keep the place they had. The
        axes left over are the value axes of the answer in order, which is what
        the image labels walk -- keeping the removed one in that list would put
        the second coordinate's name under the first axis of the picture.
        """
        kept = list(leafAxes)
        for position in reversed(leafAxes):
            axis = axesSpec.axes[position]
            if slices is None or axis.key() not in slices:
                continue
            valueAxis = kept.index(position)
            if valueAxis >= values.ndim:
                continue
            values = np.take(values,
                             self._sliceIndex(axis, slices, axis.index),
                             axis=valueAxis)
            kept.remove(position)
        return kept, values

    def _scalarVsPlottedAxis(self, treeNode, plotWidget, values):
        """One scalar, drawn at every point of the axis another quantity opened.

        A scalar held by a static array has no axis of its own, so a figure that
        shows it borrows the abscissa of whatever is already drawn -- which is
        what the table and the stacked figure have always done, and what this read
        refused until now. A flat line reads as a quantity that does not vary, so
        the shot's log panel is told the line is one value.
        """
        axisValues = plottedXValues(plotWidget)
        if axisValues is None or len(axisValues) == 0:
            raise ValueError("Data node '" + treeNode.getName() +
                             "' has no explicit dependency on current X axis.")

        scalar = np.asarray(values).reshape(-1)
        if scalar.size != 1:
            raise ValueError('Nothing to plot for "' + treeNode.getName() +
                             '": the quantity holds ' + str(scalar.size) +
                             ' values where one was expected.')

        self._uriLogger().warning(
            "Data node '" + treeNode.getName() + "' has no explicit dependency "
            "on coordinate1 dimension: its value is repeated along the plotted "
            "axis")
        return np.array([np.asarray(axisValues, dtype=float)]), \
               np.full((1, len(axisValues)), float(scalar[0]))

    def _uriLogger(self):
        """The log panel of the shot view this read came from."""
        return logging.getLogger(getattr(self.dataSource, 'uri', None) or 'IMASViz')

    def _dataArrayHandle(self, treeNode, axesSpec, tensor, leafAxes, values,
                         plotWidget, coordinate_index, time_index):
        """A two-dimension leaf, shaped for the image widgets.

        Numbers come from the tensor, words from the node: paths and labels are
        the node's own, so a plot configured before the switch keeps the legend
        and the axis label it had.
        """
        coordinatesPaths = []
        coordinatesValues = []
        coordinatesLabels = []
        coordinateOfTime = None
        quantityName = ''
        label = ''

        for dim, position in enumerate(leafAxes, start=1):
            coordinatesPaths.append(treeNode.evaluateCoordinateAt(
                coordinateNumber=dim, itimeValue=time_index))
            coordinateValues = tensor.axesValues[position]
            axis = axesSpec.axes[position]
            if coordinateValues is None:
                # The dictionary names no node for this axis (1..N): the axis is
                # the element rank, as the current path makes it. A quantity that
                # holds nothing has no rank to take either, so the axis is empty
                # and the caller reports that on the path it asked for rather than
                # through an IndexError about a numpy shape.
                rank = values.shape[dim - 1] if dim - 1 < values.ndim else 0
                coordinateValues = np.arange(rank)
                self._sayIndexAxis(axesSpec, axis, rank,
                                   tensor.indexAxes.get(position))
            elif len(coordinateValues) == 0:
                raise ValueError("Coordinate array for dimension " + str(dim) +
                                 " has no values.")
            if axis.is_time:
                coordinateOfTime = dim
            coordinatesValues.append(coordinateValues)
            quantityName, label, coordinateLabel = treeNode.labels(
                plotWidget, dim, coordinate_index=coordinate_index,
                time_index=time_index)
            coordinatesLabels.append(coordinateLabel)

        arrayCoordinates = ArrayCoordinates(coordinatesPaths, coordinatesValues,
                                            coordinateOfTime, coordinatesLabels)
        return QVizDataArrayHandle(arrayCoordinates, np.asarray(values),
                                   label=label, name=quantityName,
                                   itimeValue=time_index)

    def _sayIndexAxis(self, axesSpec, axis, rank, elements):
        """Say out loud when the array a coordinate names is not the axis.

        An axis named by an array of structures is drawn as element ranks,
        because its values are those ranks. WEST 55799 declares one energy band
        and holds eight rows of radiance: the picture is right and the base it
        was written on is not, and a label cannot show both numbers -- so the
        shot's log panel is told the two counts to reconcile.
        """
        if elements is None or elements == rank:
            return
        self._uriLogger().warning(
            "Coordinate '" + str(axis.coordinate) + "' names an array of "
            "structures of " + str(elements) + " element(s), where '" +
            axesSpec.dataPath + "' holds " + str(rank) + " along that axis: "
            "the axis is drawn as element ranks")

    def _fixLeafAxes(self, axesSpec, keptAxes, values, coordinate_index,
                     slices=None):
        """Take one element of the leaf's own axes, highest axis first.

        Taking from the last axis down keeps the earlier axes valid. The numpy
        axis is the position inside keptAxes, not the position inside the spec:
        an array of structures read at a fixed index occupies a slot in the
        spec and none in the values.
        """
        for valueAxis, position in reversed(list(enumerate(keptAxes))):
            axis = axesSpec.axes[position]
            if axis.origin != QVizAxis.LEAF:
                continue
            if valueAxis >= values.ndim:
                continue
            if values.shape[valueAxis] == 0:
                return np.asarray([])
            values = np.take(values, self._sliceIndex(axis, slices,
                                                      coordinate_index),
                             axis=valueAxis)
        return values


def plottedXValues(plotWidget):
    """The abscissa a figure already holds, taken from the plot showing it.

    A single-plot frame keeps one plot item; a table or a stacked figure keeps
    several and says which one is current. Both are asked through their own
    accessor instead of by widget type, which is how the current path decided it:
    a frame gains the scalar without having to be named here, and a frame that
    carries no plot at all answers None instead of raising.
    """
    if plotWidget is None:
        return None

    current = getattr(plotWidget, 'getCurrentPlotItem', None)
    if current is not None:
        plotItem = current()
    else:
        plotItem = getattr(getattr(plotWidget, 'pgPlotWidget', None), 'plotItem',
                           None)
    if plotItem is None:
        return None

    dataItems = getattr(plotItem, 'dataItems', None)
    if not dataItems:
        return None
    return dataItems[0].xData
