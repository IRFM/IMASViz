# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""One computed two-dimensional array, drawn as a picture.

The sibling of the image the case draws (`QVizImagePlot`) for the one shape
that has no leaf: a quantity this application made, the coherence of two
signals read over the shot. The picture is the array as it stands -- its first
index the rows (the frequency), its second the columns (the time) -- with its
own colour bar and the two axes it is read on, and nothing of the case beside
it: no node it was planted on, and no slice to move between, because there is
one array, made once, and not the pictures of a quantity the case holds.

One window holds one array and one colour scale for it: the scale settles over
the array's own span when it is drawn and holds after, the way a picture is
read -- a scale that re-fits to nothing would flatten the one thing the window
is for. A picture that holds no finite value is refused by name, the way an
empty image is, never a window of nothing.
"""

import numpy as np
import pyqtgraph as pg

from PySide6.QtWidgets import QVBoxLayout, QWidget


class QVizArrayImagePlot(QWidget):
    """The picture of one array, its colour bar, and the two axes it is read on."""

    def __init__(self, parent=None, title=''):
        super().__init__(parent)
        self.figureKey = None
        self._title = title
        self._drawn = False

        self.pgPlotWidget = pg.GraphicsLayoutWidget(self)
        self.pgPlotWidget.setObjectName('arrayImagePlot')
        # The plot the picture lives in: the label code and a report's picture
        # ask a frame for one plot item, and this is the one.
        self.plotItem = self.pgPlotWidget.addPlot(row=0, col=0)
        self.plotItem.setLabel('bottom', 'time (s)')
        self.plotItem.setLabel('left', 'frequency (Hz)')
        self.imageItem = None
        self.colorBar = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.pgPlotWidget)

        if title:
            self.setWindowTitle(title)

    def isDrawing(self):
        return self._drawn

    def plot(self, data, x=None, y=None, title=''):
        """Draw `data` as the picture: its first index the rows, its second the
        columns.

        `x` labels the columns (the time, in the case's seconds) and `y` the
        rows (the frequency, in Hz); left out, they are the element ranks, so
        a picture still draws on its own grid. The colour scale is the array's
        own span, held for the window once it is set, so the picture reads
        against one range and not one that re-fits to nothing. One array per
        window: a second, needing its own scale, is another window, not a
        picture laid over this one.
        """
        data = np.asarray(data, dtype=float)
        if data.ndim != 2:
            raise ValueError('the array a picture draws is two-dimensional, '
                             'got %d dimension(s).' % data.ndim)
        finite = data[np.isfinite(data)]
        if finite.size == 0:
            raise ValueError('the array holds no finite value: a picture of '
                             'nothing is a refusal, not a window.')
        if self._drawn:
            raise ValueError('this window already holds a picture: one array '
                             'per window, so the second is another window, not '
                             'a picture laid over this one.')
        levels = (float(np.nanmin(data)), float(np.nanmax(data)))
        self.imageItem = pg.ImageItem()
        self.plotItem.addItem(self.imageItem)
        self.imageItem.setImage(data, levels=levels)
        x = (np.asarray(x, dtype=float) if x is not None
             else np.arange(data.shape[1]))
        y = (np.asarray(y, dtype=float) if y is not None
             else np.arange(data.shape[0]))
        self.imageItem.setRect(float(x[0]), float(y[0]),
                               float(x[-1] - x[0]), float(y[-1] - y[0]))
        self.colorBar = pg.ColorBarItem(values=levels, label='',
                                        interactive=True)
        self.colorBar.setImageItem(self.imageItem, insert_in=self.plotItem)
        if title:
            self._title = title
            self.setWindowTitle(title)
            self.plotItem.setTitle(title)
        self._drawn = True
        return data.shape

    def levels(self):
        """The span the picture is read against, or None before it is drawn."""
        return None if self.imageItem is None else self.imageItem.getLevels()
