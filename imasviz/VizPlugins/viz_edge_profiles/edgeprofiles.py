# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The `edge_profiles` grid fields, drawn in a matplotlib window.

The fields of an ``edge_profiles`` occurrence -- ``ggd[i].zeff`` and its
siblings -- live on a GGD grid: one ``grid_ggd`` per instant, one
``grid_subset`` per region of it, and a field is an array of structures, one
per subset, carrying the field's values on that subset's objects. The grid
is not the triangular mesh of ``equilibrium``: ``space[0]`` (the poloidal
plane) holds points, lines and quadrangles, and a subset names its objects
by dimension -- 1 point, 2 line, 3 quad -- so the drawing follows the
dimension: quads are filled by their value, lines coloured by theirs, points
scattered. The read that resolves a field to its objects is
``QVizEdgeProfilesRead``; this file is only the window and the menu lines.

The window is a matplotlib window, like ``equilibriumcharts``: a top-level
window parented on the shot view, registered in ``figureframes`` under its
own ``EdgeProfilesView:`` prefix (a namespace no "add this quantity to that
figure" entry fills, which is what keeps the *Windows* menu and the sessions
working), with a time slider, a time text box, and the field's dimension
named in the heading. The cache is the window's: one slice's grid, points
and drawings, kept until the slider moves -- the whole occurrence is 38.5 s
to read whole, so a window that re-read it on every click would not be
usable.

One action per field, the way ``equilibriumprofile`` has one per quantity:
the field is in the name of the line, so the stamp a session writes names
the field and a replay draws the same field -- a line that asked which
field would be a question a restore has no one to answer. A field a slice
holds no value for is the named refusal of the read, not a window that
holds an empty picture.
"""

import logging
import weakref

import matplotlib
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.figure import Figure
import numpy as np
from PySide6 import QtCore
from PySide6.QtWidgets import (QCheckBox, QHBoxLayout, QLabel, QLineEdit,
                               QMainWindow, QPushButton, QSlider, QVBoxLayout,
                               QWidget)

from imasviz.Viz_API import QVizClosableWindow, caseTooltip, titleWithCases
from imasviz.VizPlugins.VizPlugin import (IDS, QVizPluginAction,
                                          QVizPluginScope, QVizPluginWindow,
                                          VizPlugin, occurrenceToDraw)
from imasviz.VizPlugins.viz_edge_profiles.QVizEdgeProfilesRead import (
    QVizEdgeProfilesRead)
from imasviz.VizUtils import FigureTypes

# (field, label, units, component) -- the label is what the window's
# heading says, the units are spelled here because the dictionary metadata
# of a `values` array carries none (measured, coordinate1 is `1...N`).
# `component` is None for a scalar field (read through `values`) and names
# the component a vector field is drawn through: the vector currents carry
# no `values`, only one flat array per component, and the poloidal one is
# the one that stands on the poloidal grid. The fields are the ones every
# slice of the reference case holds (measured, 10/10 slices); a field a
# case holds no value for is refused by the read, not offered a line that
# would do nothing.
FIELDS = (
    ('zeff', 'Z_eff', '', None),
    ('electrons.density', 'n_e', 'm^-3', None),
    ('electrons.temperature', 'T_e', 'eV', None),
    ('electrons.pressure', 'p_e', 'Pa', None),
    ('phi_potential', 'phi', 'V', None),
    ('pressure_thermal', 'p_thermal', 'Pa', None),
    ('t_i_average', 'T_i', 'eV', None),
    ('n_i_total_over_n_e', 'n_i / n_e', '', None),
    ('j_total', 'j_total (poloidal)', 'A/m^2', 'poloidal'),
    # `j_parallel` is not a vector: its elements carry a plain `values`
    # array (measured, 7044 on the first subset). Only the `j_*` fields
    # that decompose into components are read through `poloidal`.
    ('j_parallel', 'j_parallel', 'A/m^2', None),
    ('j_diamagnetic', 'j_diamagnetic (poloidal)', 'A/m^2', 'poloidal'),
    ('j_heat_viscosity', 'j_heat_viscosity (poloidal)', 'A/m^2', 'poloidal'),
    ('j_parallel_viscosity', 'j_parallel_viscosity (poloidal)', 'A/m^2',
     'poloidal'),
)

# The dimension words the heading and the log use, in the order the subsets
# are drawn in.
_DIMENSION_WORDS = {1: 'points', 2: 'lines', 3: 'quads'}


class EdgeProfilesFrame(QVizClosableWindow, QMainWindow):
    """One field of an `edge_profiles` occurrence, over the poloidal grid.

    Built with the data source, the occurrence and the field to draw, and the
    first slice it draws is the case's first: a window that asks no question
    still opens on something, and the slider walks from there. The read is
    lazy and per slice; the window keeps the slice it drew, so moving the
    slider re-reads one slice, never the occurrence.
    """

    def __init__(self, api, dataSource, occurrence, field, parent=None,
                 title=None):
        super().__init__(parent)
        # The api is what knows what the close box of a window means here.
        # It is held weakly: this window is the Qt owner of nothing that may
        # keep the api's lifetime back, so the answer is simply None once the
        # api is gone.
        self._api = weakref.ref(api)
        self.dataSource = dataSource
        self.occurrence = occurrence
        self.field, self.label, self.units, self.component = next(
            item for item in FIELDS if item[0] == field)
        self.setWindowTitle(title or 'Edge profiles')
        self.read = QVizEdgeProfilesRead(dataSource, occurrence)
        self._slice = None
        self._drawings = None
        self._points = None
        # The colourbar of the slice drawn, kept so the next `_paint` can
        # take it down: `fig.colorbar` makes a new Axes on every call and
        # `axes.clear()` does not touch it, so one left standing is a
        # second palette beside the first and a main axes that shrinks by
        # one palette on every repaint.
        self._colorbar = None

        try:
            times = self.read.times()
        except Exception as e:
            raise ValueError(str(e))
        if len(times) == 0:
            raise ValueError('edge_profiles: occurrence %d holds no time '
                             'value, so there is no instant to draw.'
                             % occurrence)
        self.times = times
        # The read of the first slice happens before the controls exist, so
        # a slice the field does not stand on refuses here, in the
        # constructor, and no empty window is shown. The painting waits for
        # the canvas below.
        self._readSlice(0)

        self.setWindowTitle(titleWithCases(
            title or 'Edge profiles', [dataSource.uri], fromIds='edge_profiles'))
        self.setToolTip(caseTooltip([dataSource.uri]))

        self.mainWidget = QWidget(self)
        self.create_main_panel()
        self.setCentralWidget(self.mainWidget)
        self.textbox.setText('%s' % self.times[0])
        self._paint()
        self.canvas.draw()

    def windowApi(self):
        """The api this window is registered in -- the one that holds the rule.

        This window stands on its own: the entry parents it on the shot view
        and shows it itself, so it is not an MDI subwindow and
        :class:`QVizClosableWindow` routes its close box through here.
        """
        return self._api() if self._api is not None else None

    def create_main_panel(self):
        self.panel = self.mainWidget
        self.dpi = 110
        self.fig = Figure(dpi=self.dpi)
        self.canvas = FigCanvas(self.fig)
        self.fig.subplots_adjust(left=0.08, right=0.97, bottom=0.14, top=0.9)
        self.axes = self.fig.add_subplot(111)
        self.axes.set_xlabel('R [m]')
        self.axes.set_ylabel('Z [m]')
        self.axes.set_aspect('equal', adjustable='datalim')

        self.cb_grid = QCheckBox('Grid', self.panel)
        self.cb_grid.setChecked(False)
        self.cb_grid.stateChanged.connect(self._on_grid)

        self.textbox = QLineEdit(self.panel)
        self.textbox.returnPressed.connect(self._on_text_enter)
        self.textbox_label = QLabel('Time value to draw (press enter)',
                                    self.panel)

        self.slider_time = QSlider(QtCore.Qt.Horizontal, self.panel)
        self.slider_time.setMinimum(0)
        self.slider_time.setMaximum(len(self.times) - 1)
        self.slider_time.setValue(0)
        self.slider_time.setMinimumWidth(400)
        self.slider_time.valueChanged.connect(self._on_slider)

        self.toolbar = NavigationToolbar(self.canvas, self.panel)

        self.vboxLayout = QVBoxLayout(self.mainWidget)
        self.vboxLayout.addWidget(self.canvas)
        self.vboxLayout.addWidget(self.toolbar)
        self.vboxLayout.addSpacing(20)
        self.interface_widget = QWidget(self.panel)
        self.hboxLayout = QHBoxLayout(self.interface_widget)
        self.hboxLayout.addWidget(self.slider_time)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.cb_grid)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.textbox_label)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.textbox)
        self.vboxLayout.addWidget(self.interface_widget)

    # -------------------------------------------------------------- drawing

    def _readSlice(self, index):
        """Read one slice, keeping it as the window's cache."""
        result = self.read.fieldSlice(index, self.field,
                                      component=self.component)
        self._slice = index
        self._drawings = result['drawings']
        self._points = result['points']

    def _drawSlice(self, index):
        """Read and draw one slice, keeping it as the window's cache."""
        self._readSlice(index)
        self._paint()

    def _paint(self):
        """Draw the cached slice: quads filled, lines coloured, points scattered."""
        if self._colorbar is not None:
            self._colorbar.remove()
            self._colorbar = None
        self.axes.clear()
        self.axes.set_xlabel('R [m]')
        self.axes.set_ylabel('Z [m]')
        self.axes.set_aspect('equal', adjustable='datalim')
        points = self._points
        if points is not None and len(points):
            self.axes.plot(points[:, 0], points[:, 1], 'k.', markersize=1,
                           alpha=0.25)
        dimensions = []
        segments = []
        segments_values = []
        polygons = []
        polygons_values = []
        scatter_x = []
        scatter_y = []
        scatter_values = []
        for drawing in self._drawings:
            dimension = drawing['dimension']
            dimensions.append(dimension)
            values = np.asarray(drawing['values'], dtype=float)
            for value, nodes in zip(values, drawing['geometry']):
                if dimension == 1:
                    # The node index is the row of `points`; a node the grid
                    # holds but the read skipped (non-finite coordinates) is
                    # a hole, and a field standing on it is not drawn there.
                    if 0 <= nodes[0] - 1 < len(points):
                        scatter_x.append(points[nodes[0] - 1][0])
                        scatter_y.append(points[nodes[0] - 1][1])
                        scatter_values.append(value)
                elif dimension == 2 and len(nodes) >= 2:
                    if all(0 <= node - 1 < len(points) for node in nodes[:2]):
                        segments.append([points[nodes[0] - 1], points[nodes[1] - 1]])
                        segments_values.append(value)
                elif dimension == 3 and len(nodes) >= 3:
                    if all(0 <= node - 1 < len(points) for node in nodes):
                        polygons.append([points[node - 1] for node in nodes])
                        polygons_values.append(value)
        if scatter_values:
            self.axes.scatter(scatter_x, scatter_y, c=scatter_values,
                              s=10, cmap='viridis')
        if segments:
            self.axes.add_collection(LineCollection(segments,
                                                    cmap='viridis',
                                                    array=np.array(
                                                        segments_values,
                                                        dtype=float)))
        if polygons:
            self.axes.add_collection(PolyCollection(polygons,
                                                    cmap='viridis',
                                                    array=np.array(
                                                        polygons_values,
                                                        dtype=float),
                                                    alpha=0.6))
        kinds = ', '.join(sorted({_DIMENSION_WORDS[d] for d in dimensions}))
        unit = ' [%s]' % self.units if self.units else ''
        heading = '%s%s at t = %s s (%s, %d %s)' % (
            self.label, unit, self.times[self._slice], self.field,
            sum(len(d['values']) for d in self._drawings), kinds)
        self.axes.set_title(heading)
        # One scale for every drawing of the slice: the colourbar answers
        # the field's range over the whole window, not the last collection.
        all_values = np.concatenate(
            [np.asarray(d['values'], dtype=float) for d in self._drawings]
            + [[0.0]]) if self._drawings else np.array([0.0])
        finite = all_values[np.isfinite(all_values)]
        if len(finite):
            for collection in self.axes.collections:
                collection.set_clim(finite.min(), finite.max())
            if self.axes.collections:
                self._colorbar = self.fig.colorbar(self.axes.collections[-1],
                                                   ax=self.axes)
        self.canvas.draw()

    # --------------------------------------------------------------- controls

    def _on_slider(self, _value=None):
        index = int(self.slider_time.value())
        if index == self._slice:
            return
        try:
            self._drawSlice(index)
        except Exception as e:
            logging.getLogger(self.dataSource.uri).error(str(e))
        # The heading and the text box stay on the slice actually drawn.
        self.textbox.setText('%s' % self.times[self._slice])

    def _on_text_enter(self, _event=None):
        try:
            asked = float(self.textbox.text().strip())
        except ValueError:
            return
        index, instant, clamped = self.read.resolve(asked)
        self.slider_time.setValue(index)
        if self._slice != index:
            try:
                self._drawSlice(index)
            except Exception as e:
                logging.getLogger(self.dataSource.uri).error(str(e))
        if clamped:
            logging.getLogger(self.dataSource.uri).warning(
                'The asked time %s s is outside the case range [%s, %s]; '
                'the nearest slice, %s s, is drawn.'
                % (asked, self.times[0], self.times[-1], instant))

    def _on_grid(self, _state=None):
        self.axes.grid(self.cb_grid.isChecked())


def _fieldAction(entry, field, label):
    """One line per field: the field is in the name, so the stamp names it."""
    return QVizPluginAction(
        entry,
        'Edge profiles: %s on the GGD grid...' % label,
        run=lambda context: edgeprofiles._draw(context, field,
                                                     entry=entry),
        description=('The %s field of an edge_profiles occurrence, drawn on '
                     'the poloidal GGD grid of the slice the time slider '
                     'stands on: quads filled, lines coloured, points '
                     'scattered by value. The whole occurrence is not '
                     'loaded -- one slice is read at a time, lazily.'
                     % label))


class edgeprofiles(VizPlugin):
    """One field of `edge_profiles`, drawn on its GGD grid.

    Offered on the `edge_profiles` IDS root only. Each action names one field
    and draws it in its own window; a second click on the same line earns its
    own key, while a tool call for a window that already stands gets that
    window back, as ``equilibriumcharts`` does.
    """

    IDS = 'edge_profiles'
    PLUGIN_NAME = 'edgeprofiles'

    def __init__(self):
        self.SCOPE = QVizPluginScope(IDS, ids=(self.IDS,))
        self.ACTIONS = tuple(
            _fieldAction(index, field, label)
            for index, (field, label, _units, _component) in enumerate(FIELDS))

    @staticmethod
    def _draw(context, field, entry):
        # The key is taken before the window is built and handed to the
        # registry only once it exists: `FigureKeyFor` reads the registry,
        # so a refused run (a slice the field does not stand on) costs no
        # key and the next run is handed the same number. Registered, the
        # window is reachable from the *Windows* menu and its *Delete*
        # sub-menu like the Equilibrium chart.
        if context.answers is not None and context.answers.reuse:
            standing = context.api.figureframes.get(
                context.answers.figureKey)
            if standing is not None:
                context.api.setWindowVisible(standing, True)
                standing.raise_()
                standing.activateWindow()
                logging.getLogger(context.view.dataSource.uri).info(
                    'The Edge profiles window of this case is already open: '
                    '%s is put back on the screen instead of drawing a '
                    'second window.' % context.answers.figureKey)
                return
        figureKey = context.api.FigureKeyFor(
            FigureTypes.EDGEPROFILESPLOTTYPE,
            None if context.answers is None else context.answers.figureKey)
        occurrence = occurrenceToDraw(context, edgeprofiles.IDS)
        view = context.view
        dataSource = context.api.GetDataSource(view)
        frame = EdgeProfilesFrame(
            context.api, dataSource, occurrence, field,
            parent=view, title=figureKey)
        uri = view.dataSource.uri
        context.api.AddNodeToFigure(
            figureKey, context.view.dataSource.dataKey2(figureKey),
            (uri, None))
        context.api.figureframes[figureKey] = frame
        frame.pluginWindow = QVizPluginWindow(
            uri=uri, plugin=edgeprofiles.PLUGIN_NAME, entry=entry,
            ids=edgeprofiles.IDS, occurrence=occurrence)
        frame.show()
