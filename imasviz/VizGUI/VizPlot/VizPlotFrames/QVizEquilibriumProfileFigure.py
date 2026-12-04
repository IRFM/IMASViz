# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The equilibrium overlaid with a quantity, and that quantity over flux and time.

One window, two panels, one colour scale -- the rule every picture window here
keeps:

* **the overlay** -- the equilibrium's flux surfaces of the reference slice,
  each level drawn in the colour the quantity has at that level's normalised
  flux, over the boundary, the magnetic axis, the O-point and the limiter it
  drew. This is the quantity *on* the geometry: a level is a value of the psi,
  and the colour the level wears is the quantity at that level, read on the
  normalised radius the read settled;
* **the field** -- the same quantity as a ``[time, flux]`` picture: normalised
  flux across, the case's clock up, the colour the quantity. A ``pcolormesh``
  of the ``(flux, time)`` field, which is what "depends on the normalised flux
  and on time" is once the two of them are laid on one picture.

The two halves read the quantity off the **same** normalised flux and the
**same** colour scale, so a level of the overlay and a row of the field that
stand for one value wear one colour. The window keeps its own figure namespace
(``FigureTypes.EQUIPROFILE``), registered in ``figureframes`` like the flux
surfaces beside it, so the *Windows* menu, its *Delete* sub-menu, the sessions
and the screenshots reach it the same way they reach them.

The window is not drawn through the axes model: the surface is the
``QVizEquilibriumRead`` of the IDS object (a discrete structure the tree does
not hold), and the field is a read of one quantity per slice, not a tensor the
tree stands on.
"""

import numpy as np
import pyqtgraph as pg

from PySide6.QtWidgets import QVBoxLayout, QWidget

from imasviz.VizGUI.VizPlot.QVizColourScales import (QVizImageColourScale,
                                                     mapNamed, roundingFor)
from imasviz.VizGUI.VizPlot.QVizCurveColors import colourFor, nameFor
# The raster the overlay cuts its levels on: the same read the flux-surface
# window beside this one cuts with, so the levels of an overlaid equilibrium are
# the levels of its row. Cut once here and level after level, rather than a
# fresh raster per level, because the read is the expensive half.
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizEquilibriumFigure import _RasterField


class QVizEquilibriumProfileFigure(QWidget):
    """The quantity over the equilibrium, and over flux and time.

    Two panels, one scale. A window that holds neither a surface nor a field
    answers no picture at all, and ``QVizPlotOneNode.discardIfEmpty`` takes it
    back for that, the way the flux-surface window does.
    """

    def __init__(self, parent=None, title=''):
        super().__init__(parent)
        self.figureKey = None
        self._drawn = False
        self._levels = None
        self.surfacePlot = None
        self.heatPlot = None
        self.imageItem = None
        self.colorBar = None
        # The map the window is drawn with and what a hand moved on it, held
        # apart from the window because a helper kept on a widget may not hold a
        # bound method of it back -- the shape the image window is written in.
        self.colourScale = QVizImageColourScale(self)

        self.pgPlotWidget = pg.GraphicsLayoutWidget(self)
        self.pgPlotWidget.setObjectName('equilibriumProfile')

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pgPlotWidget)

        if title:
            self.setWindowTitle(title)

    # ------------------------------------------------------------------ state

    def clearDrawings(self):
        """The two panels off the window and the state they carried.

        The layout holds the panels; clearing it takes them down and a fresh
        draw lays one back. The colour-scale lines the menu posed on the field
        are parented on a view box that the clear deletes, so they are dropped
        too -- keeping them would hold a dead panel's menu for the session.
        """
        self.colourScale.dropEntries()
        self.pgPlotWidget.clear()
        self.surfacePlot = None
        self.heatPlot = None
        self.imageItem = None
        self.colorBar = None
        self._levels = None
        self._drawn = False

    # ------------------------------------------------------------------- draw

    def draw(self, surface, field):
        """Lay the two panels down from one read. Returns the number drawn.

        ``surface`` is the reference slice of ``QVizEquilibriumProfileRead
        .referenceSurface`` (the geometry, the marks, and the quantity at each
        cut level); ``field`` is its ``matrix`` (the ``[time, flux]`` picture
        and its abscissa). A read that answers nothing raises before either
        panel is laid, so the caller takes the frame back and the refusal is the
        named one, not a window that holds two empties.
        """
        if self._drawn:
            raise ValueError('This figure already holds a profile: a second '
                             'quantity needs a window of its own, or '
                             'clearDrawings() first to replace what is there.')
        levels = self._levelsOf(field)
        if levels is None:
            raise ValueError('the field holds no finite value: a heatmap of it '
                             'is a picture of nothing, and a level the overlay '
                             'would colour has nothing to colour it with.')
        # The name the window draws with, resolved to the map it stands for: the
        # levels of the overlay are sampled off this same map, which is what
        # keeps them wearing the colour the field beside them wears.
        cmap = mapNamed(self.colourScale.colourMap())

        surfacePlot = self.pgPlotWidget.addPlot(row=0, col=0)
        surfacePlot.setAspectLocked(True)
        self._drawSurface(surfacePlot, surface, cmap, levels)
        surfacePlot.setTitle('%s over the equilibrium   %s'
                             % (surface['label'], self._titleOf(surface)))
        surfacePlot.setLabel('bottom', 'R', units='m')
        surfacePlot.setLabel('left', 'Z', units='m')

        heatPlot = self.pgPlotWidget.addPlot(row=0, col=1)
        imageItem = pg.ImageItem()
        heatPlot.addItem(imageItem)
        # The levels go in with the values: `setImage` on its own would re-fit
        # the picture to its own min and max, and a range the two panels settle
        # on is the one thing that keeps them comparable.
        imageItem.setImage(field['field'], levels=levels)
        imageItem.setRect(float(field['rho'][0]), float(field['times'][0]),
                          float(field['rho'][-1] - field['rho'][0]),
                          float(field['times'][-1] - field['times'][0]))
        heatPlot.setLabel('bottom', 'normalised flux',
                          units=field['x_label'] or 'rho_tor_norm')
        heatPlot.setLabel('left', 'time', units='s')
        heatPlot.setTitle('%s (normalised flux, time)' % surface['label'])

        self._levels = levels
        self.colorBar = pg.ColorBarItem(
            values=levels, label='%s (%s)' % (surface['label'], surface['units']),
            interactive=True, rounding=roundingFor(levels))
        self.pgPlotWidget.addItem(self.colorBar, row=0, col=2)
        self.colourScale.bind(self.colorBar, [imageItem], [heatPlot])

        self.surfacePlot = surfacePlot
        self.heatPlot = heatPlot
        self.imageItem = imageItem
        self._drawn = True
        return 1

    def _levelsOf(self, field):
        """The one range over the whole field, or None when it holds nothing.

        Settled over every finite value of the picture, the way the image window
        settles its scale: a span over the missing cells would be a span over
        nothing, and a field of no finite value at all is a named refusal.
        """
        values = np.asarray(field['field'], dtype=float)
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            return None
        low, high = float(finite.min()), float(finite.max())
        return (low, high)

    def _levelColor(self, cmap, value, levels):
        """The colour one value wears, out of the window's map and range.

        The map's own lookup table, sampled at the value's position in the range
        -- so a level of the overlay and a row of the field that stand for one
        value answer the same colour, which is the promise the shared scale is
        there to keep. A value the case holds as missing answers transparent
        rather than a colour, so an absent slice reads as a gap.
        """
        lookup = cmap.getLookupTable(256)
        if value is None or not np.isfinite(value):
            return (255, 255, 255, 0)
        low, high = levels
        if high != low:
            position = (float(value) - low) / (high - low)
        else:
            position = 0.5
        position = max(0.0, min(1.0, position))
        row = lookup[int(position * 255)]
        alpha = int(row[3]) if len(row) > 3 else 255
        return (int(row[0]), int(row[1]), int(row[2]), alpha)

    def _drawSurface(self, plotItem, surface, cmap, levels):
        """The flux surfaces of the slice, each level wearing its quantity.

        The levels are cut once, on the slice's raster (the read the flux
        surface window cuts with), and level ``k`` is drawn in the colour the
        quantity has at that level's normalised flux. A surface whose levels the
        quantity has no value for is still drawn -- in a colour the range cannot
        reach is not one of them, so a level without a value wears the map's end
        rather than nothing, and the picture keeps its boundary.
        """
        raster = _RasterField(surface['R'], surface['Z'], surface['triangles'],
                              surface['psi'])
        levelValues = np.asarray(surface.get('level_values', []), dtype=float)
        for position, level in enumerate(surface['levels']):
            color = self._levelColor(
                cmap, None if position >= levelValues.size else levelValues[position],
                levels)
            for polyline in raster.segments(float(level)):
                plotItem.plot(polyline[:, 0], polyline[:, 1],
                              pen=pg.mkPen(color=color, width=1))
        # The marks the plugin drew over the levels, in the window's own palette
        # -- distinct from the quantity's map, so the boundary is the boundary
        # and not a level the eye reads as a value.
        if surface['boundary'] is not None:
            r, z = surface['boundary']
            plotItem.plot(np.asarray(r, dtype=float), np.asarray(z, dtype=float),
                          pen=pg.mkPen(colourFor(1), width=2),
                          name='plasma boundary (' + nameFor(1) + ')')
        if surface['axis'] is not None:
            r, z = surface['axis']
            plotItem.plot([r], [z], pen=pg.mkPen(width=0, color=colourFor(2)),
                          symbol='+', symbolBrush=colourFor(2), symbolSize=12,
                          name='magnetic axis (' + nameFor(2) + ')')
        if surface['x_point'] is not None:
            r, z = surface['x_point']
            plotItem.plot([r], [z], pen=pg.mkPen(width=0, color=colourFor(3)),
                          symbol='x', symbolBrush=colourFor(3), symbolSize=12,
                          name='x-point (' + nameFor(3) + ')')
        if surface.get('wall') is not None:
            r, z = surface['wall']
            plotItem.plot(np.asarray(r, dtype=float), np.asarray(z, dtype=float),
                          pen=pg.mkPen(colourFor(0), width=2),
                          name='limiter (' + nameFor(0) + ')')

    def _titleOf(self, surface):
        """What the surface panel stands for, in the words the plugin's title said."""
        words = []
        if surface.get('time') is not None:
            words.append('t = %g s' % surface['time'])
        words.append('slice %d' % surface['index'])
        if surface.get('b0') is not None:
            words.append('B0 = %g T' % surface['b0'])
        if surface.get('r0') is not None:
            words.append('R0 = %g m' % surface['r0'])
        return '   '.join(words)

    # ---------------------------------------------------------- accessors

    def isDrawing(self):
        return bool(self._drawn and self.imageItem is not None)

    def surfaceFrames(self):
        return 1 if self.surfacePlot is not None else 0

    def heatPanel(self):
        return self.imageItem

    def imageCount(self):
        return 1 if self.imageItem is not None else 0

    def curveCount(self):
        """What an empty-check and a style ask reach for, in this window's terms.

        The picture is one (the field), and the surface's levels count as the
        curves a *Configure Plot* line could dress -- which keeps a window that
        drew nothing answering no count, the way ``discardIfEmpty`` asks.
        """
        if not self._drawn:
            return 0
        count = 0
        if self.surfacePlot is not None:
            count += len(self.surfacePlot.listDataItems())
        count += self.imageCount()
        return count

    def colourLevels(self):
        return self._levels

    def setColourLevels(self, levels):
        self._levels = tuple(float(value) for value in levels)

    def plotItem(self):
        """The first panel's plot, for whoever asks one plot item of the window."""
        return self.surfacePlot if self.surfacePlot is not None else self.heatPlot

    def plotItems(self):
        items = [self.surfacePlot] if self.surfacePlot is not None else []
        if self.heatPlot is not None:
            items.append(self.heatPlot)
        return items

    def windowsForStyle(self):
        """The plots this window's *Configure Plot* entries dress: the surface."""
        return [self.surfacePlot] if self.surfacePlot is not None else []
