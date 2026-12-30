# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""One panel: a quantity, its curve, and the controls for the axes it leaves out.

Held apart from the windows that lay panels out, because two of them need the
same thing: a Table Plot View puts panels side by side and lets each run along
whatever axis it sits on, a Stacked Plot View stacks them in one column and
makes them share one abscissa. What a panel is -- one quantity, one curve, the
controls for the axes the read pins rather than draws -- does not depend on
which of the two windows holds it.

The panel answers what the data access asks of a plot frame, so the read pins
the axes this panel does not draw at the indices these controls hold; that is
what keeps the element a curve answers for both visible and movable, which the
old windows did by hiding a slider behind the whole selection.

Written against the axes model and the tensor read rather than the legacy curve
window, which drew one curve per signal against one abscissa taken from the node
the menu had been built on: a quantity with two axes to draw died on the read,
and a quantity read along another quantity's abscissa came out labelled with the
wrong axis.
"""

import logging

import numpy as np
import pyqtgraph as pg

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QMenu, QScrollArea, QVBoxLayout, QWidget

from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis
from imasviz.VizDataAccess.QVizCurveAbscissa import TIME, describe, identityOf
from imasviz.VizDataAccess.QVizTensorDataAccess import QVizTensorDataAccess
from imasviz.VizDataAccess.QVizTensorExtractor import QVizTensorExtractor
from imasviz.VizDataAccess.QVizSlices import elementLabel, rowAxisLabel
from imasviz.VizGUI.VizGuiCustomization import QVizStyle
from imasviz.VizGUI.VizPlot.QVizCurveColors import penFor
from imasviz.VizGUI.VizPlot.QVizCurveTransform import QVizCurveTransform
from imasviz.VizGUI.VizPlot.QVizPlotStyling import QVizPlotStyling
from imasviz.VizGUI.VizPlot.QVizZoomReload import (
    ZoomReload, viewportWidth, zoomDecision)
from imasviz.VizGUI.VizPlot.QVizLegendUI import askRename
from imasviz.VizGUI.VizPlot.QVizTransformUI import QVizTransformStrip, askTransform
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizSliceControls import QVizSliceControls


class QVizPanelScrollArea(QScrollArea):
    """The scroll area around the panels, which leaves the wheel to the plot.

    The manual says the wheel zooms a panel and that scrolling is done with the
    bar: a wheel that did both would zoom whatever happened to be under the
    pointer while the user was trying to reach the panel below it.
    """

    def wheelEvent(self, event):
        event.ignore()


class QVizPanel(QWidget):
    """One quantity: its plot, and the controls for the axes it leaves out."""

    def __init__(self, frame, parent=None):
        super().__init__(parent)
        self._frame = frame
        # (key, name) of the axis the curve runs along, filled by plot().
        self.abscissa = (None, None)
        # Short name of the axis a two-axis read's rows walk -- "energy_band"
        # in the field shape -- or None while nothing is drawn or the rows are
        # one. Filled by plot() beside the legend suffixes it names the curves
        # with, so whoever has to say what the panel holds can name the axis
        # without reading the plan back out of it.
        self.rowAxis = None
        # The row indices this panel drew when a `rows` restriction named its
        # axis, or None when every row was drawn (no restriction, or one this
        # panel's axis does not answer). Two readers: `refresh`, which re-reads
        # the band a curve stands for by its real index and not by its position
        # among the drawn curves, and the window, which refuses a `rows` no
        # panel walked. Filled by `plot`.
        self.rowsApplied = None
        self._drawnRows = None

        self.pgPlotWidget = pg.PlotWidget(self)
        self.pgPlotWidget.showGrid(x=True, y=True)
        self.sliceControls = QVizSliceControls(self)
        self.sliceControls.changed.connect(self.refresh)
        # Whether the values under the transforms came from a windowed
        # `get_sample` read on a zoom, and whether this panel was drawn
        # walking the dynamic array (the only road a window can take).
        # See `QVizZoomReload`.
        self._windowed = False
        self._cover = None
        # The view range at the last whole read, kept while windowed
        # reads replace `_cover`: a view grown back past the window
        # but not past this is a wider window, and only past this is
        # a whole read again. None until first drawn.
        self._historyCover = None
        self._alongTime = False
        self.zoomReload = ZoomReload(self, self._reloadZoomed)
        # The viewport width the last zoom decision was taken at:
        # a change of it is a refit (the panel shown or resized),
        # not a zoom, and the decision adopts the view instead.
        self._zoomViewportWidth = None
        # The viewport width the whole history was first drawn at:
        # the LTTB cap that whole read carried. A whole re-read
        # after a zoom takes this cap again, so returning to the
        # whole history restores the draw the panel opened with
        # instead of densifying to the width the viewport happens
        # to be at now. None until first drawn.
        self._wholeWidth = None
        # The *Configure Plot* entry on this panel's own right click, as the
        # Profiles plugin offers it on its panels: the menu pyqtgraph built is the
        # view box's own, so styling one panel cannot reach another.
        self.styling = QVizPlotStyling(self)
        self.styling.addMenuEntry(self.pgPlotWidget.getViewBox().menu)
        # *Transform curve ▸*: one sub-menu per curve this panel drew, plus
        # one for every curve at once, rebuilt on every opening. Hung after
        # *Configure Plot*: the styling of a pen and the dressing of values
        # are two questions, as they are on a figure of curves.
        self._transformMenu = QMenu('Transform curve',
                                    self.pgPlotWidget.getViewBox().menu)
        self._transformMenu.aboutToShow.connect(self._refillTransformMenu)
        self.pgPlotWidget.getViewBox().menu.addMenu(self._transformMenu)
        # *Rename curve ▸*: one sub-menu per curve this panel drew, with
        # the name a hand gives it and the way back to the derived label.
        # Rebuilt on every opening, like *Transform curve*.
        self._renameMenu = QMenu('Rename curve',
                                 self.pgPlotWidget.getViewBox().menu)
        self._renameMenu.aboutToShow.connect(self._refillRenameMenu)
        self.pgPlotWidget.getViewBox().menu.addMenu(self._renameMenu)
        # The words the panel holds instead of a curve, when the read refused
        # the quantity: read by whoever wants to say which panel refused what.
        self.refusalText = None
        # What the title and the curve names are spelled from, left by `plot`:
        # (the axes spec, the positions the read draws). None while nothing is
        # drawn, and for a panel built from raw values, which has no axes model
        # to spell and no control to follow.
        self._plan = None
        # [(the legend entry of that curve, its row suffix)] in draw order -- so
        # the words can be rewritten where pyqtgraph put them, under the curve
        # they name, instead of adding a second set.
        self._legendEntries = []
        # {curve: QVizCurveTransform} -- what each curve of this panel was read
        # with, and the (factor, offset) a hand laid on those values. A panel is
        # a source of traces like a curve figure is: its own controls re-read it
        # through `refresh`, and a transform asked on one of its curves has to
        # survive that read or it is a coat of paint, not a state. See
        # `QVizCurveTransform`.
        self._transforms = {}
        # {curve: name} -- the name a hand gave a curve of this panel, or
        # nothing when its legend is spelled from the quantity as the
        # drawing spells it. Kept on the panel for the same reason the
        # transforms are: `refresh` re-spells every legend, and the name
        # the hand chose has to survive it.
        self._legendNames = {}
        self._rawName = None

        # What a hand left on this panel's curves, under the plot and above
        # the slice band: hidden until a transform lands, then one row per
        # dressed curve with its way back off. Refreshed from
        # `setTransform` / `clearTransform`, the only two places an affine
        # changes.
        self.transformStrip = QVizTransformStrip(self)

        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.addWidget(self.pgPlotWidget)
        self.layout.addWidget(self.transformStrip)
        self.layout.addWidget(self.sliceControls)

    def getPlotAxis(self):
        """The abscissa strategy of the window this panel sits in.

        Asked by the read, through the node, to decide whether a quantity in a
        dynamic array is drawn along time or along its own first axis.
        """
        return self._frame.getPlotAxis()

    def plotItem(self):
        return self.pgPlotWidget.getPlotItem()

    def showRefusal(self, quantity, message):
        """Say, in this panel, why the quantity it was built for does not draw.

        The read of one quantity of a page raised -- and the window keeps its
        cell, with the reason under the name, rather than losing the panel to
        the read that refused it and the user to a window with a hole. The
        curve's widgets stand hidden under the words: the panel is still a
        panel the window lays out, it is just not drawn.
        """
        self.refusalText = message
        self.pgPlotWidget.hide()
        self.sliceControls.hide()
        words = QLabel('"%s": %s' % (quantity, message), self)
        words.setWordWrap(True)
        words.setStyleSheet('color: %s;' % QVizStyle.colour('log-error'))
        self.refusalLabel = words
        self.layout.insertWidget(0, words)

    def plot(self, treeNode, row, as_function_of_time=None, rows=None):
        """Draw one quantity here. Returns how many curves were drawn.

        `rows` restricts which rows a two-axis panel draws -- the axis its
        rows walk, named at the 0-based indices to keep (`{"energy_band":
        [0, 1, 2]}`). A panel that does not walk the named axis draws every
        row and says so through `rowsApplied` staying None: the restriction is
        a window-level ask, and a sibling panel may be the one it is for. The
        window refuses a `rows` no panel walked, so a name nothing answers is
        not a silent no-op.
        """
        self.treeNode = treeNode
        self.row = row
        self.asFunctionOfTime = as_function_of_time
        access = self.accessFor(treeNode)
        axesSpec, timeAxis, alongTime, plotted = access.plan(treeNode, self,
                                                             as_function_of_time)
        # What the words on this panel are spelled from, kept for `refresh`: the
        # axes the read pins are the axes whose index the label has to spell, and
        # once the user moves one of the panel's own controls, that is where the
        # read takes it -- not from the tree.
        self._plan = (axesSpec, plotted)
        self._alongTime = alongTime
        self._windowed = False
        self._cover = None
        self._historyCover = None

        from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis
        has_leaf_time_axis = any(
            axis.origin == QVizAxis.LEAF and axis.is_time
            for axis in axesSpec.axes)
        if len(plotted) > 1:
            if has_leaf_time_axis:
                # A two-axis leaf whose time axis is a leaf coordinate (not
                # the dynamic array) is drawn as a curve over time: the read
                # returns the full 2D array and the panel unpacks the time
                # axis as x.
                pass
            else:
                # No leaf time axis: this is a picture (e.g. spatial x-y, or
                # a dynamic AOS whose leaf is 2D spatial). A panel holds a
                # curve; a picture needs a window of its own.
                raise ValueError('"%s" has %d axes to draw: a panel holds a '
                                 'curve, and a picture needs a window of its '
                                 'own.'
                                 % (self.displayedPath(), len(plotted)))

        self.abscissa = self.abscissaOf(axesSpec, alongTime)

        result = access.GetSignal(treeNode=treeNode, plotWidget=self,
                                  as_function_of_time=as_function_of_time)
        from imasviz.VizEntities.QVizDataArrayHandle import QVizDataArrayHandle
        if isinstance(result, QVizDataArrayHandle):
            import numpy as np
            tdim = result.getTimeCoordinateDim()
            x = np.array([result.getCoordinateValues(tdim)])
            values = np.asarray(result.arrayValues, dtype=float)
            tidx = tdim - 1
            if tidx != values.ndim - 1:
                values = np.moveaxis(values, tidx, -1)
            y = values
        else:
            x, y = result
        if x.size == 0 or y.size == 0:
            raise ValueError('Nothing to plot for "' + self.displayedPath() +
                             '": no values along the plotted axis.')

        self.pgPlotWidget.clear()
        self._curves = []
        self._transforms = {}
        self._legendNames = {}
        self._legendEntries = []
        # The panel says which element of which array it holds, in its title and
        # in the name of each curve. The AOS index is spelled into the path
        # (`elementLabel`, the same reading the curve figure uses), and for a
        # time-based AOS the value at that element is appended to the curve name
        # too: two panels of one array drawn side by side carry the same array
        # name, and once there is no slider to say where, the index is the only
        # answer. The title carries the path alone, because the words after it
        # belong to the curves it names.
        self.pgPlotWidget.setTitle(self._titledPath())
        label = self._curveLabel()
        # The axis the rows walk, named: a two-axis leaf (a band over time)
        # draws one curve per element of the non-time axis, and the legend of
        # each has to say which element -- naming the axis rather than a bare
        # row number is what keeps it readable beside a channel index.
        rowAxis = rowAxisLabel(axesSpec)
        self.rowAxis = rowAxis or None
        # The rows this panel draws: every one, or the subset `rows` picked
        # for this panel's axis. `rowsApplied` is what the window refuses on
        # (a `rows` no panel walked) and `_drawnRows` what `refresh` re-reads
        # by -- the real band a curve stands for, not its position here.
        self.rowsApplied = None
        drawn_rows = range(y.shape[0])
        if rows:
            chosen = self._selectRows(rows, rowAxis, y.shape[0])
            if chosen is not None:
                drawn_rows = chosen
                self.rowsApplied = chosen
        self._drawnRows = list(drawn_rows)
        self.pgPlotWidget.addLegend()
        for index in drawn_rows:
            if y.shape[0] == 1:
                suffix = ''
            elif rowAxis:
                suffix = ' (%s=%d)' % (rowAxis, index)
            else:
                suffix = '[%d]' % index
            name = label + suffix
            curve = self.pgPlotWidget.plot(x[0], y[index],
                                           pen=penFor(index),
                                           name=name)
            self._curves.append(curve)
            self._legendEntries.append((self._legendEntryFor(name), suffix))
            self._transforms[curve] = QVizCurveTransform(x[0], y[index])

        # The view range the read was drawn into: the next zoom decision
        # is judged against it, not against the drawn span, which the
        # view is padded past. The width the read was capped at is
        # remembered on the first draw only: a whole re-read after a
        # zoom takes this cap again, so returning to the whole
        # history restores the draw this panel opened with.
        self._cover = tuple(self.pgPlotWidget.getViewBox()
                            .state['viewRange'][0])
        self._historyCover = self._cover
        self._zoomViewportWidth = viewportWidth(self.pgPlotWidget)
        if self._wholeWidth is None:
            self._wholeWidth = self._zoomViewportWidth
        self.setAxisLabels(treeNode, axesSpec, alongTime)
        self.sliceControls.setSlices(access.slicesFor(treeNode, plotWidget=self,
                                                      as_function_of_time=as_function_of_time))
        # A re-plot replaces the curves and their transforms: the strip
        # answers from the new set, not from the one it drew before.
        self._refreshTransformStrip()
        return len(self._drawnRows)

    def _selectRows(self, rows, rowAxis, n_rows):
        """The row indices `rows` picks for this panel, or None when it does
        not name this panel's row axis.

        None means "draw every row", and it is the answer for two shapes that
        are not this restriction's: a single curve (no row axis to walk) and a
        panel whose axis `rows` does not name -- a window-level ask a sibling
        panel may be the one it is for, so this panel is left whole rather
        than refused. The window refuses a `rows` no panel walked, which is
        what keeps a name nothing answers from being a silent no-op.

        An index past the rows the quantity holds is refused by name, before a
        curve is drawn -- a band 10 of an eight-band leaf is an ask the case
        cannot answer, not a curve off the end of the array.
        """
        if not rowAxis:
            return None
        want = None
        for key, value in (rows or {}).items():
            if str(key).strip().lower() == str(rowAxis).strip().lower():
                want = value
                break
        if want is None:
            return None
        chosen = []
        for index in want:
            index = int(index)
            if index < 0 or index >= n_rows:
                raise ValueError(
                    '"rows" asks for %s at index %d, but this quantity holds '
                    '%d row(s), 0..%d: name an index it holds, or leave '
                    '"rows" out to draw every row.'
                    % (rowAxis, index, n_rows, n_rows - 1))
            chosen.append(index)
        if not chosen:
            raise ValueError(
                '"rows" asks for no %s: name the indices to draw, or leave '
                '"rows" out to draw every row.' % rowAxis)
        return chosen

    def plotRaw(self, x, y, name, name_units='', x_label='', x_units=''):
        """Draw a raw (x, y) pair here.

        The value the Access Layer answered at a named instant (a profile of
        the equilibrium read, `QVizEquilibriumRead.profilesAt`), not a
        quantity the tree is standing on: the read there is an IDS-object
        read the axes model does not carry, and the panel is still the same
        panel -- one curve in the palette's order, a title and a label. It
        keeps no band, because there is no read for the band to fix.
        """
        values = (np.asarray(x, dtype=float), np.asarray(y, dtype=float))
        curve = self.pgPlotWidget.plot(values[0], values[1], pen=penFor(0),
                                       name=name)
        self._curves = [curve]
        self._transforms = {curve: QVizCurveTransform(*values)}
        self._legendNames = {}
        self._rawName = name
        # The abscissa the curve runs along: the window that stacks the
        # panels (`QVizStackedPlot`) settles it on this first panel and
        # checks the rest against it, on the same identity both sides spell.
        self.abscissa = (str(x_label), x_label)
        self.pgPlotWidget.setTitle(name)
        quantity = name if not name_units else name + '[' + name_units + ']'
        self.pgPlotWidget.setLabel('left', quantity)
        self.pgPlotWidget.setLabel('bottom', x_label, units=x_units or '')
        self.sliceControls.setVisible(False)
        self._refreshTransformStrip()
        return 1

    def refresh(self):
        """Re-read this panel through its own controls.

        The values a re-read answers go back *under* the affine the curve
        carries, as they do in a curve figure: a panel whose controls moved is
        another element of its quantity, not a reason to draw it at the raw
        scale a hand left.

        The words move with the numbers. The read takes its indices from these
        controls, so a title and a legend written once -- at the element the tree
        stood on -- name an element the panel no longer holds. Measured on the
        reference case: a panel of `magnetics.flux_loop[3].flux.data` moved to
        element 7 kept drawing element 7 under a title saying `[i]` and a legend
        saying `[3]`, and a panel of `time_slice[0]` moved to slice 42 kept the
        `(t = 32.1337 s)` of slice 0.
        """
        if not getattr(self, '_curves', None) or getattr(self, 'treeNode', None) is None:
            return
        drawn = getattr(self, '_drawnRows', None)
        for position, curve in enumerate(self._curves):
            # The band this curve stands for: the real row index when a
            # `rows` restriction drew a subset of the rows, the position when
            # every row was drawn (the two are then the same). Reading
            # y[position] under a restricted panel would re-read band 0 into
            # the curve that draws band 2 -- the restriction would come off on
            # the first re-read.
            row = (drawn[position] if drawn is not None
                   and position < len(drawn) else position)
            x, y = self.accessFor(self.treeNode).GetSignal(
                treeNode=self.treeNode, plotWidget=self,
                as_function_of_time=self.asFunctionOfTime,
                max_points=self._wholeWidth)
            record = self._transforms[curve]
            if y.shape[0] > row and x.shape[0] > 0:
                record.read(x[0], y[row])
            else:
                record.read([], [])
            record.drawInto(curve)
        # A slider re-read is a whole read again: the window a zoom
        # took is left behind, as in a curve figure.
        self._windowed = False
        self._cover = tuple(self.pgPlotWidget.getViewBox()
                            .state['viewRange'][0])
        self._historyCover = self._cover
        self.sayWhereItStands()

    def _reloadZoomed(self):
        """Re-read this panel's time curve on the window the view is showing.

        Asked by `ZoomReload` once a range change has stood still. Only
        a panel drawn along time can be windowed -- the read takes the
        window only on a time base, walked through a dynamic array or
        along the leaf's own time coordinate -- so anything else keeps
        what it drew. The decision is taken on
        the first curve's drawn samples against the pixels of the
        viewport, and one read feeds every curve
        by its real row, as `refresh` does; a refusal keeps the
        panel as drawn.
        """
        if not getattr(self, '_curves', None) \
                or getattr(self, 'treeNode', None) is None:
            return
        # The panel's abscissa is (identity, name); the read windows on
        # the identity alone, as a curve figure's trace carries.
        if not self.abscissa or self.abscissa[0] != TIME:
            return
        first = self._transforms.get(self._curves[0])
        if first is None:
            return
        view_range = self.pgPlotWidget.getViewBox().state['viewRange'][0]
        width = viewportWidth(self.pgPlotWidget)
        # A changed viewport width is a refit: the panel was
        # shown or resized, and the curve was capped at the
        # geometry it was drawn into, not at the viewport it
        # now fills. The decision is a noop and the cover
        # adopts the view, so opening never densifies the
        # curve before any zoom.
        refit = width is not None and width != self._zoomViewportWidth
        self._zoomViewportWidth = width
        kind, window = zoomDecision(first.x, view_range, self._windowed,
                                    cover=self._cover,
                                    viewport_width=width, refit=refit,
                                    historyCover=self._historyCover)
        if kind == 'noop':
            if refit:
                self._cover = tuple(view_range)
                if not self._windowed:
                    self._historyCover = tuple(view_range)
            return
        try:
            x, y = self.accessFor(self.treeNode).GetSignal(
                treeNode=self.treeNode, plotWidget=self,
                as_function_of_time=self.asFunctionOfTime,
                window=window if kind == 'window' else None,
                # A whole re-read takes the cap of the first draw,
                # so returning to the whole history restores the
                # draw the panel opened with; a window read is
                # uncapped, as the window is the budget.
                max_points=self._wholeWidth
                if kind in ('whole', 'whole_refit') else None)
        except ValueError as e:
            uri = getattr(getattr(self.treeNode, 'getDataSource', lambda: None)(),
                          'uri', None) or 'IMASViz'
            logging.getLogger(uri).error(str(e))
            return
        drawn = getattr(self, '_drawnRows', None)
        for position, curve in enumerate(self._curves):
            row = (drawn[position] if drawn is not None
                   and position < len(drawn) else position)
            record = self._transforms[curve]
            if y.shape[0] > row and x.shape[0] > 0:
                record.read(x[0], y[row])
            else:
                record.read([], [])
            record.drawInto(curve)
        self._windowed = (kind == 'window')
        self._cover = window if kind == 'window' else tuple(view_range)
        if kind in ('whole', 'whole_refit'):
            self._historyCover = tuple(view_range)
        self.sayWhereItStands()
        if kind == 'whole_refit':
            # The view fitted the windowed draw edge to edge: the
            # whole history is drawn now, and the view still holds
            # the window. Re-fit it onto the history, and take the
            # cover from the view that results.
            self.pgPlotWidget.getViewBox().autoRange()
            fitted = tuple(self.pgPlotWidget.getViewBox()
                           .state['viewRange'][0])
            self._cover = fitted
            self._historyCover = fitted

    def sayWhereItStands(self):
        """Spell the title and each curve name from where the controls stand now.

        One reading for both, and the same `elementLabel` the curve figure uses:
        the panel names the element it holds, and never the one it was opened on.
        A panel drawn from raw values (`plotRaw`) has no plan to spell and no
        control to follow, so it says nothing here.
        """
        if self._plan is None:
            return
        self.pgPlotWidget.setTitle(self._titledPath())
        label = self._curveLabel()
        for index, (text, suffix) in enumerate(self._legendEntries):
            if text is None:
                continue
            # A name a hand gave this curve replaces the spelled label,
            # suffix and all: the hand's name is the whole legend.
            name = self._legendNames.get(
                self._curves[index]) if index < len(self._curves) else None
            text.setText(name if name is not None else label + suffix)

    def curveCount(self):
        return len(getattr(self, '_curves', []))

    def curves(self):
        return list(getattr(self, '_curves', []))

    def _pinnedAxes(self):
        """The axes this panel fixes rather than draws -- the ones its words spell.

        Straight off the read's plan, so the label cannot name an axis the curve
        already runs along: substituting the array a curve sweeps would label a
        whole time base with one index.
        """
        axesSpec, plotted = self._plan
        return [axis for position, axis in enumerate(axesSpec.axes)
                if position not in plotted]

    def displayedPath(self):
        """How this panel names its quantity, index and all.

        The title's own words, for whoever has to name the panel without drawing
        it: the refusal a read left in its place, and the two refusals raised
        below. Before there is a plan there is nothing to tell an array the curve
        sweeps from one the panel pins, so the path goes as the tree spells it.
        """
        if self._plan is None:
            return self._frame.dataPathOf(self.treeNode)
        return self._pathLabel()

    def _pathLabel(self):
        """The path of this panel, with the index of every array it pins spelled in.

        The parametrized path names an array with its loop letter
        (`flux_loop[i]`), which says the curve came from *some* element and not
        which. `elementLabel` is the curve figure's reading of that, and the
        indices come from this panel's controls -- falling back on the tree when
        an array has no control, which is what the read itself does.
        """
        return elementLabel(self.treeNode, self._pinnedAxes(),
                            self.sliceControls.indices())

    def _casePrefix(self):
        """The case of this panel, leading its title and legend, when the window mixes cases.

        The distinct URIs of the window's panels decide, the same rule a
        curve figure's legends follow: one case (or none, for a panel drawn
        from raw values) spells nothing, two or more spell their short
        label -- `caseLabel`, the one the window title uses -- ahead of the
        path. The frame re-spells every panel when a panel joins or leaves,
        so the prefix answers for the window as it stands, not as it was
        when this panel was drawn.
        """
        uris = set()
        for panel in self._frame.panels():
            node = getattr(panel, 'treeNode', None)
            uri = getattr(node.getDataSource(), 'uri', None) \
                if node is not None else None
            if uri:
                uris.add(uri)
        if len(uris) < 2:
            return ''
        uri = getattr(self.treeNode.getDataSource(), 'uri', None)
        if not uri:
            return ''
        # Imported here, like `titleWithCases` does: the data source's
        # import chain feeds this module's neighbours, and the two must
        # not look at each other at import time.
        from imasviz.VizDataSource.QVizIMASDataSource import caseLabel
        return caseLabel(uri) + ' — '

    def _titledPath(self):
        """The path as the title and the legend carry it, case prefix included."""
        return self._casePrefix() + self._pathLabel()

    def _curveLabel(self):
        """The legend of one curve: that path, and the time at a time-based array.

        Two panels of one array three slices apart carry the same path once the
        index is spelled, and the panel's band says the slice number, not when it
        was taken; the value at that element is what makes them two comparisons
        rather than one drawn twice.
        """
        label = self._titledPath()
        for axis in self._pinnedAxes():
            if axis.origin == QVizAxis.AOS and axis.is_time:
                value = self._timeValue(axis)
                if value is not None:
                    label += ' (t = %g %s)' % (value, axis.units or 's')
                    break
        return label

    def _legendEntryFor(self, name):
        """The legend entry pyqtgraph just made for that curve, or None.

        Kept so the words can follow the controls later. `Legend.item(curve)`
        answers None for the item a `plot()` call hands back -- the entry is
        registered under the curve built inside it -- so the entry is taken where
        it is put: last in the legend, matched on the text asked for so that a
        curve which drew no label is not credited with the previous curve's.
        """
        legend = self.pgPlotWidget.getPlotItem().legend
        if legend is None or not legend.items:
            return None
        _, text = legend.items[-1]
        return text if text.text == name else None

    def _indexFor(self, axis):
        """Where this panel reads that array: its own control, else the tree."""
        chosen = self.sliceControls.indices().get(axis.key())
        return int(chosen) if chosen is not None else axis.index

    def _timeValue(self, axis):
        """The time (in seconds) at the element this panel holds, or None when it cannot be read."""
        index = self._indexFor(axis)
        if index is None:
            return None
        try:
            timeBase = QVizTensorExtractor(self.treeNode.getIDSRef()).timeBase(
                self._plan[0])
            if timeBase is not None and len(timeBase) > int(index):
                return float(timeBase[int(index)])
        except Exception:
            pass
        return None

    # ---------------------------------- what the Configure Plot window is asked

    def styleCurves(self):
        """The traces of this panel hand styling may change."""
        return list(self.pgPlotWidget.getPlotItem().listDataItems())

    def styleText(self):
        """The plot item holding this panel's title and its two labels."""
        return self.pgPlotWidget.getPlotItem()

    def styleMargins(self):
        """The room between panels, which belongs to the window laying them out.

        Asked of the frame, because a panel has no margins of its own: a Table
        Plot View and a Stacked Plot View answer the grid their panels live in,
        and a figure of curves answers None -- it holds one plot, and a margin
        there is a strip of nothing between it and its own sliders. Refusing here
        instead would leave that section with no caller at all, since the window
        that used to answer it was the Profiles plugin's own grid.
        """
        asked = getattr(self._frame, 'styleMargins', None)
        return asked() if asked is not None else None

    def tracesForStyling(self):
        """[(treeNode, index, curve)] -- one quantity per panel, so one rank each."""
        node = getattr(self, 'treeNode', None)
        return [(node, index, curve)
                for index, curve in enumerate(self.curves())]

    # ------------------------- what the curve transforms ask of the panel

    def _refillTransformMenu(self):
        """One sub-menu per curve this panel drew now, plus one for all of them.

        Rebuilt on every opening, so the lines answer for the curves on
        screen and not for the ones at the last right click. Each sub-menu
        binds the curve it names, not its draw-order index: a re-read that
        redraws the panel would move the index under it. The operations are
        the four of `QVizCurveTransform`'s head -- scale, shift, normalize,
        reset -- asked of one curve or of every curve at once; the value is
        asked in a dialogue, except for reset, which takes the affine off
        at once.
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
        operations(allMenu, list(self._curves))
        self._transformMenu.addMenu(allMenu)
        self._transformMenu.addSeparator()
        for label, curve in self.transformEntries():
            subMenu = QMenu(label, self._transformMenu)
            operations(subMenu, [curve])
            self._transformMenu.addMenu(subMenu)

    def _refillRenameMenu(self):
        """One sub-menu per curve this panel drew now, named by its legend.

        Rebuilt on every opening, so the lines answer for the curves on
        screen and not for the ones at the last right click. Each sub-menu
        binds the curve it names, not its draw-order index. The name is
        asked in a dialogue; the way back to the derived label is offered
        only for a curve a hand has renamed.
        """
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill \
            import refill as refillMenu
        refillMenu(self._renameMenu)
        self._renameMenu.setEnabled(bool(self._curves))
        for label, curve in self.transformEntries():
            subMenu = QMenu(label, self._renameMenu)
            action = QAction('Rename curve…', subMenu)
            action.triggered.connect(
                lambda checked=False, curve=curve:
                askRename(self, curve))
            subMenu.addAction(action)
            if self.legendNameOf(curve) is not None:
                action = QAction('Restore original name', subMenu)
                action.triggered.connect(
                    lambda checked=False, curve=curve:
                    self.clearLegendName(curve))
                subMenu.addAction(action)
            self._renameMenu.addMenu(subMenu)

    def legendNameOf(self, curve):
        """The name a hand gave that curve, or None when the legend is derived."""
        return self._legendNames.get(curve)

    def setLegendName(self, curve, name):
        """Name that curve `name`, replacing whatever its legend spelled.

        The whole label goes, suffix and all. A blank name is refused --
        the legend would say nothing at all. The name is kept on the
        panel, so the next `sayWhereItStands` spells it again rather
        than the derived path.
        """
        if not name or not str(name).strip():
            raise ValueError('A legend name must not be blank.')
        if curve not in self._curves:
            return False
        self._legendNames[curve] = str(name).strip()
        if self._plan is None:
            curve.opts['name'] = self._legendNames[curve]
        else:
            self.sayWhereItStands()
        return True

    def clearLegendName(self, curve):
        """Take a hand's name off that curve, and spell its legend again.

        Answers whether the curve was renamed, so a caller can tell a
        restore that landed from one that found nothing to take off.
        """
        if curve not in self._legendNames:
            return False
        del self._legendNames[curve]
        if self._plan is None:
            curve.opts['name'] = self._rawName
        else:
            self.sayWhereItStands()
        return True

    def transformEntries(self):
        """[(legend label, curve)] for every curve this panel drew, in draw order.

        The strip under the panel spells its rows from these, and the
        *Transform curve* sub-menu names its sub-menus from them: one
        spelling, shared by the two places that have to name the same curve.
        """
        entries = []
        for index, curve in enumerate(self.curves()):
            label = None
            if index < len(self._legendEntries):
                text = self._legendEntries[index][0]
                if text is not None:
                    label = text.text
            if not label:
                label = curve.opts.get('name') or ''
            if not label and getattr(self, 'treeNode', None) is not None:
                label = self.displayedPath()
            entries.append((label, curve))
        return entries

    def _refreshTransformStrip(self):
        strip = getattr(self, 'transformStrip', None)
        if strip is not None:
            strip.refresh()

    def transformOf(self, curve):
        """The (factor, offset) this panel has on that curve, (1, 0) when none."""
        record = self._transforms.get(curve)
        return record.affine() if record is not None else (1.0, 0.0)

    def setTransform(self, curve, factor, offset):
        """Lay (factor, offset) on the values this curve was read with, and redraw.

        False when the curve is not one this panel drew.
        """
        record = self._transforms.get(curve)
        if record is None:
            return False
        record.set(factor, offset)
        record.drawInto(curve)
        self._refreshTransformStrip()
        return True

    def clearTransform(self, curve):
        """Take the transform off that curve, leaving the values the read left."""
        record = self._transforms.get(curve)
        if record is None:
            return False
        was = record.isTouched()
        record.clear()
        record.drawInto(curve)
        self._refreshTransformStrip()
        return was

    def setAxisLabels(self, treeNode, axesSpec, alongTime):
        """Label both axes from the axes the read actually drew.

        The old windows took the abscissa label from whichever node the menu had
        been built on and drew it under every plot, so a selection of quantities
        on different coordinates came back with one label naming one of them.
        """
        if alongTime:
            self.pgPlotWidget.setLabel('bottom', 'time', units='s')
        else:
            plotted = [axis for axis in axesSpec.axes if axis.origin == QVizAxis.LEAF]
            if plotted:
                axis = plotted[0]
                self.pgPlotWidget.setLabel('bottom', self.axisName(axis),
                                           units=axis.units or '')

        quantity = treeNode.getName() or ''
        units = treeNode.getUnits()
        if units:
            quantity += '[' + units + ']'
        self.pgPlotWidget.setLabel('left', quantity)

    def accessFor(self, treeNode):
        return QVizTensorDataAccess(treeNode.getDataSource())

    @staticmethod
    def abscissaOf(axesSpec, alongTime):
        """(identity, name) of the abscissa the curve runs along.

        The identity is the one the curve figure uses -- `QVizCurveAbscissa` --
        rather than a key this panel spelled for itself, because the panel's
        window (a Stacked Plot View) stacks a quantity the read may carry
        **either** by walking the dynamic array **or** by slicing at a
        coordinate of its own, and both roads can run along the same clock:
        `alongTime` covers the walk, and `identityOf` covers the slice, since
        it answers `TIME` for a leaf axis that **is** a time base
        (`axis.is_time`, set by `QVizAxesSpec` from the coordinate's spelling)
        -- `flux_loop(i1).flux.time` and `bpol_probe(i1).field.time` on the
        reference case, both resolved by the read to `magnetics.time` (17 344
        samples): the curve figure of test_59 draws them as two traces, while
        the keying this method used to do refused the pair, "is read along
        time, not time" -- two raw coordinates, one clock, two keys, one name.

        Asked of the plan rather than of the node, because the strategy decides
        it: the same quantity is against its own coordinate in one window and
        against time in the next. The name comes with the identity
        (`describe`), and two different identities cannot agree on one --
        which is what keeps a refusal from spelling the same word twice.
        """
        if alongTime:
            # A scalar held by a dynamic array answers here: it has no axis of
            # its own, so nothing below may be asked of it.
            return TIME, describe(TIME)
        plotted = [axis for axis in axesSpec.axes if axis.origin == QVizAxis.LEAF]
        if not plotted:
            return (None, None)
        identity = identityOf(plotted[0])
        return identity, describe(identity)

    @staticmethod
    def axisName(axis):
        if axis.coordinate:
            return axis.coordinate.replace('/', '.').rsplit('.', 1)[-1]
        return 'dimension %d' % axis.level
