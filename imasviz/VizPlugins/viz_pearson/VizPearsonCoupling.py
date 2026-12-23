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

"""The Pearson coupling plugin: one line on the `magnetics` root, one on the case's own *Plugins* menu, one matplotlib map.

The study this plugin adapts (`pearson.md`) read a 130-probe poloidal matrix
and a passive-coil current out of a script and drew its heatmaps with bare
matplotlib. Here the whole solution is the plugin: the analysis is
`pearson_analysis.py` beside it (pure numpy/scipy, no Qt), and the window is
the matplotlib pattern the Equilibrium chart already wears -- a
`QMainWindow` holding a `FigureCanvasQTAgg` and its navigation toolbar,
registered in `figureframes` under its own `FigureTypes` prefix so the
*Windows* menu, its *Delete* sub-menu, the sessions and the screenshots reach
it like any other window.

What the window answers, and what it deliberately does not:

* **the probes and the reference are chosen, not hardcoded.** The study's
  paths were literals. The combos walk the view's own tree -- one entry per
  array of structures and quantity the `magnetics` occurrence holds
  (`bpol_probe / field/data — 130 elements` on the reference case), and one
  entry per quantity for the reference (`magnetics.method[i].ip.data` by
  default: the plasma current is what `VizAnalysis.phases` labels a flat-top
  on). A case with no `i_passive` -- which is every case this node holds --
  reads its reference from whatever it does hold.
* **the reference spans every IDS the tree holds.** The reference combo
  walks every loaded IDS and occurrence, not only the probes' one: the
  plasma current of another occurrence of `magnetics`, a quantity of a
  diagnostic loaded beside the probes. The probes' own occurrence keeps its
  bare path as the label; any other stands behind its origin --
  `bolometer/0: channel[i].power.data` -- and another IDS keeps its own
  clock, which `analyze_coupling` interpolates on the probes'. An IDS whose
  time varies along a dynamic array of structures (`homogeneous_time = 0` —
  the equilibrium, the bolometer, the antennas on the reference case) holds
  no single clock to read, and its quantities are refused by name. The
  *Reference IDS* combo and its *Load* button ask the case for an IDS the
  tree has not built yet, and its quantities join the reference list behind
  their origin.
* **the phases are read, and a hand moves them.** The four markers are
  detected from the reference signal when the window opens (`phase_markers`,
  over `VizAnalysis.phases.segment_phases`) and the four spin boxes stay
  editable; *Auto phases* reads them again.
* **the window opens with the map already drawn.** The entry asks nothing --
  no dialog, no occurrence question -- so a session replay rebuilds it with
  its defaults, the way the Equilibrium chart does. The choices a hand made
  in the combos are not part of the stamp and are not put back; the window
  comes back as its entry draws it.
* **a refusal is a sentence**, never a dialog: the catalog logs what `run`
  raises, and a redraw that cannot read the case says so over its canvas --
  and in the log of the case -- not as a white window.
* **the isolation options are asked for, and off by default.** The mode combo
  (Raw probes / Poloidal modes m=1..4 / Mode amplitudes |B_m|), the high-pass
  spin box and the Hilbert envelope check box open on the study's defaults --
  raw, 0.0 Hz, unchecked -- so the window draws the map it always drew;
  selecting the poloidal modes pre-fills the high-pass at 10.0 Hz -- enough to
  take the global ramp out while keeping the slow modes and the locking
  precursors -- and leaves the envelope unchecked: correlating two strictly
  positive envelopes leaves a pink floor over the whole plateau. Going back to
  the raw probes resets the high-pass. The modes are drawn as one curve per
  mode on a correlation axis -- four integers are not a continuum a heatmap
  was made for -- and the y axis says what the columns are, off the analysis's
  `y_label`.
* **the amplitudes reading finds the modes the correlation misses.** A mode
  rotating at a steady frequency carries a near-zero Pearson r with the
  current and a strong |B_m|; the third combo entry draws the modes
  themselves instead -- one row of amplitude (in the units the probes carry,
  read off the dictionary) and one row of the unwrapped phase, whose slope is
  the rotation rate dphi/dt.

Measured on the reference case (WEST 54924 run 0, DD 3.35.0): `magnetics`
occurrence 0 holds `bpol_probe` 130 elements of 17 344 samples (all finite),
`poloidal_angle` per element, and a clock of 1.84 to 74.69 s with
`homogeneous_time = 1` whose **median** step is 2.05 ms (its mean is 4.2 ms
-- the clock is not uniform, and `analyze_coupling` reads the median). The
study's default window durations (0.02 / 0.20 / 0.01 s) answer 10 / 98 / 5
samples on that clock: all three phases are cut, the ramp-down window
standing right on the `MIN_WINDOW` floor, and a duration a hand shortens
below it is named as skipped rather than drawn empty.

The probe combo opens on the array with the most elements -- `bpol_probe`
(130) on this case, not the `flux_loop` (17) the tree holds first: the map
is a study of a probe matrix, and the widest array is the one it means.
"""

import logging
import textwrap
import weakref

import numpy as np

from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT \
    as NavigationToolbar

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QGridLayout,
                               QGroupBox, QComboBox, QDoubleSpinBox,
                               QPushButton, QLabel, QCheckBox)

from imasviz.VizPlugins.VizPlugin import (CASE, IDS, QVizPluginAction,
                                          QVizPluginScope, QVizPluginWindow,
                                          VizPlugin)
from imasviz.VizUtils import FigureTypes
from imasviz.Viz_API import (QVizClosableWindow, caseTooltip,
                             titleWithCases)
from imasviz.VizDataAccess.QVizAxesSpec import (QVizAxis, QVizAxesSpec,
                                                leafDataDimension)
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizTreeView.QVizTreeNode import resolveIDSPath

from imasviz.VizPlugins.viz_pearson.pearson_analysis import (
    DEFAULT_DURATIONS, MODE_NUMBERS, PHASES, analyze_coupling,
    phase_markers)


# The marker the dictionary puts on an error field, spelled as everywhere
# else in the application (QVizProfileOffer holds the same one): an error
# field is a bar on the curve it belongs to, not a quantity of a map.
ERROR_FIELD = '_error_'


class ProbeFamily:
    """One array of structures of the IDS, and one quantity its elements hold.

    `nodes` are the view's own tree nodes, one per element of a **static**
    array, in element order -- the tree keeps one node per element, which is
    what makes the element count a count of nodes and never a second walk of
    the dictionary.
    """

    def __init__(self, name, subpath, members):
        self.name = name
        self.subpath = subpath
        self.members = members  # [(element index, node)], in element order

    @property
    def count(self):
        return len(self.members)

    def label(self):
        return '%s / %s — %d elements' % (self.name, self.subpath, self.count)

    def __repr__(self):
        return '<ProbeFamily %s>' % self.label()


def _subpathAfter(path, familyName):
    """The quantity path held by one element of `familyName`, or None.

    `magnetics.bpol_probe[i].field.data` answers `field.data`: everything the
    leaf holds under the array of structures it stands in.
    """
    segments = path.split('.')
    for position, segment in enumerate(segments):
        if '[' in segment and segment.split('[')[0] == familyName:
            rest = segments[position + 1:]
            return '.'.join(rest) if rest else None
    return None


def probeFamilies(view, idsName, occurrence):
    """The probe families one IDS occurrence offers: arrays with more than one element.

    Walked off the view's own nodes -- the tree is the truth of what is
    loaded and of what the user set on a node -- and read through
    `QVizAxesSpec`, the same axes reader the plots ask. Three filters, each
    measured on the reference case to be one the map needs:

    * only arrays of exactly one nesting level with more than one element:
      a matrix of probes is (N, K) with K > 1, and a rank-3 quantity is a
      picture, not a column of a map;
    * only leaves the dictionary spells one-dimensional: the map reads one
      **time series** per element, and `bpol_probe` holds coordinates
      (`position.r`, `poloidal_angle`, `area`, ...) as 0D leaves whose
      element is a number, not a curve -- measured, offering them handed the
      window a "matrix" of 130 scalars and a refusal at the first read;
    * no error field: `ERROR_FIELD` is the marker the application filters on
      everywhere it walks a tree for quantities.
    """
    byKey = {}
    order = []
    for node in view.signalsList:
        if node.getIDSName() != idsName:
            continue
        if node.getOccurrence() != occurrence:
            continue
        path = node.getParametrizedDataPath()
        if path is None or ERROR_FIELD in path:
            continue
        if leafDataDimension(node.getDataType()) != 1:
            continue
        axes = [axis for axis in QVizAxesSpec.fromTreeNode(node).axes
                if axis.origin == QVizAxis.AOS]
        if len(axes) != 1 or axes[0].index is None:
            continue
        subpath = _subpathAfter(path, axes[0].name)
        if subpath is None:
            continue
        key = (axes[0].name, subpath)
        if key not in byKey:
            byKey[key] = []
            order.append(key)
        byKey[key].append((int(axes[0].index), node))
    families = []
    for key in order:
        members = sorted(byKey[key], key=lambda pair: pair[0])
        if len(members) < 2:
            continue
        families.append(ProbeFamily(key[0], key[1], members))
    return families


def referenceQuantities(view, idsName, occurrence):
    """The reference candidates: every quantity the tree holds, any IDS.

    A reference is a single signal on one clock, so the entries are the
    one-dimensional, non-error quantity paths the tree holds -- not one per
    element -- and each stands on the first node the tree holds for it. A
    0D leaf (a coordinate, an angle) is not a signal: it holds one number,
    and the map would refuse it at the first read for a reason the combo
    could have kept out of the list.

    The walk spans every loaded IDS and occurrence, not only the probes'
    one: the reference may be the plasma current of another occurrence of
    the same IDS -- two occurrences of `magnetics` on this case hold 17 344
    samples on one and 1 000 000 on the other -- or a quantity of a
    diagnostic the tree has loaded beside the probes. Each entry is
    `(label, ids, occurrence, path, node)`: the probes' own IDS and
    occurrence keep their bare path as the label, and any other stands
    behind its origin -- `bolometer/0: channel[i].power.data` -- because a
    label that does not say which IDS and which occurrence answers a
    question the combo cannot.
    """
    byKey = {}
    order = []
    for node in view.signalsList:
        refIds = node.getIDSName()
        refOcc = node.getOccurrence()
        path = node.getParametrizedDataPath()
        if path is None:
            continue
        key = (refIds, refOcc, path)
        if key in byKey:
            continue
        if ERROR_FIELD in path:
            continue
        if leafDataDimension(node.getDataType()) != 1:
            continue
        byKey[key] = node
        order.append(key)
    references = []
    for key in order:
        refIds, refOcc, path = key
        if (refIds, refOcc) == (idsName, occurrence):
            label = path
        else:
            label = '%s/%d: %s' % (refIds, refOcc, path)
        references.append((label, refIds, refOcc, path, byKey[key]))
    return references


def defaultReferenceIndex(references, idsName, occurrence):
    """Where the reference combo opens: the plasma current when the case holds one.

    `VizAnalysis.phases` labels a flat-top on a signal whose name says it is
    the current, and `method[i].ip.data` is the leaf this stack spells it by
    -- so a window that opens on the current detects its phases. The current
    of the probes' own IDS and occurrence is preferred over any other: the
    map phases on the current of the case it studies. Then `.ip.data`
    anywhere in the tree -- a case whose current stands on another IDS opens
    on it rather than on nothing --, and the first entry when nothing holds a
    current.
    """
    for index, (_label, refIds, refOcc, path, _node) in enumerate(references):
        if (refIds, refOcc) == (idsName, occurrence) \
                and path.endswith('.ip.data'):
            return index
    for index, (_label, _refIds, _refOcc, path, _node) in enumerate(references):
        if path.endswith('.ip.data'):
            return index
    return 0


def unloadedReferenceIds(view):
    """[(ids, occurrence), ...] the case holds data for and the tree has not built.

    Asked of the case itself -- `QVizCaseOccurrences.occurrencesOf`, 0.10 s
    for the whole inventory of a case -- over every IDS root the dictionary
    declares (the view holds one root per IDS whether or not the case has
    data for it), and minus the occurrences `ids_roots_occurrence` already
    holds: the load combo offers what loading would add, never a pair the
    tree has. An IDS the case does not know at all answers no occurrence and
    drops out.
    """
    pairs = []
    for name in sorted(view.IDSRoots):
        try:
            occurrences = view.occurrences.occurrencesOf(name)
        except ValueError:
            continue
        for occurrence in occurrences:
            if '%s/%d' % (name, occurrence) not in view.ids_roots_occurrence:
                pairs.append((name, occurrence))
    return pairs


class PearsonWindow(QVizClosableWindow, QMainWindow):
    """The controls and the matplotlib map of one case's Pearson coupling.

    A window the plugin shows itself: it is not an MDI subwindow, so nothing
    routes its close box -- mixing in :class:`QVizClosableWindow` and
    answering `windowApi()` with the api it is registered in is what makes
    that box hide the window and keep its key, like every other window's.
    """

    def __init__(self, vizAPI, view, idsName, occurrence, families,
                 references, title):
        super(PearsonWindow, self).__init__(view)
        # Held weakly, per the rule a plain helper owned by a Qt widget lives
        # by: this window is the Qt owner of nothing that may keep the api's
        # lifetime back.
        self._api = weakref.ref(vizAPI)
        self.view = view
        self.idsName = idsName
        self.occurrence = occurrence
        self.uri = view.dataSource.uri
        self.families = families
        self.references = references
        # The last analysis this window drew, and what the tests and a hand
        # read back off it.
        self.lastResult = None
        self.lastAngles = None
        # The units the drawn amplitudes carry, read at draw time -- the
        # axis must describe what was drawn, not what the family combo
        # shows after the draw.
        self.lastAmplitudeUnit = None

        self.setWindowTitle(titleWithCases(title, [self.uri],
                                           fromIds=idsName))
        self.setToolTip(caseTooltip([self.uri]))
        self.resize(1180, 560)

        self.mainWidget = QWidget(self)
        self.setCentralWidget(self.mainWidget)
        outer = QVBoxLayout(self.mainWidget)

        controls = QGroupBox('Inputs', self.mainWidget)
        grid = QGridLayout(controls)
        self.probeCombo = QComboBox(controls)
        for family in families:
            self.probeCombo.addItem(family.label(), family)
        # The combo opens on the widest array -- `bpol_probe` (130 elements)
        # on the reference case, not the `flux_loop` (17) the tree holds
        # first: the map is a study of a probe matrix.
        self.probeCombo.setCurrentIndex(
            max(range(len(families)), key=lambda i: families[i].count))
        self.refCombo = QComboBox(controls)
        for label, refIds, refOcc, path, node in references:
            self.refCombo.addItem(label, (refIds, refOcc, path, node))
        self.refCombo.setCurrentIndex(
            defaultReferenceIndex(references, idsName, occurrence))

        grid.addWidget(QLabel('Probes', controls), 0, 0)
        grid.addWidget(self.probeCombo, 0, 1)
        grid.addWidget(QLabel('Reference', controls), 0, 2)
        grid.addWidget(self.refCombo, 0, 3)

        self.markerBoxes = {}
        markerLabels = (('t_start', 't start [s]'),
                        ('t_flat_start', 'flat top start [s]'),
                        ('t_flat_end', 'flat top end [s]'),
                        ('t_end', 't end [s]'))
        for column, (name, label) in enumerate(markerLabels):
            box = QDoubleSpinBox(controls)
            box.setDecimals(4)
            box.setRange(0.0, 1.0e7)
            box.setSingleStep(0.01)
            self.markerBoxes[name] = box
            grid.addWidget(QLabel(label, controls), 1, 2 * column)
            grid.addWidget(box, 1, 2 * column + 1)

        self.durationBoxes = []
        for position, name in enumerate(PHASES):
            box = QDoubleSpinBox(controls)
            box.setDecimals(4)
            box.setRange(0.0001, 1000.0)
            box.setSingleStep(0.001)
            box.setValue(DEFAULT_DURATIONS[position])
            self.durationBoxes.append(box)
            grid.addWidget(QLabel('Window %s [s]' % name, controls), 2,
                           2 * position)
            grid.addWidget(box, 2, 2 * position + 1)

        self.autoButton = QPushButton('Auto phases', controls)
        self.autoButton.clicked.connect(self.autoPhases)
        self.drawButton = QPushButton('Draw', controls)
        self.drawButton.clicked.connect(self.redraw)
        grid.addWidget(self.autoButton, 3, 0)
        grid.addWidget(self.drawButton, 3, 1)

        # The isolation options: the mode the map's columns are (the raw
        # probes, or the poloidal modes m = 1..4), the high-pass cutoff and
        # the Hilbert envelope. All three open on the study's defaults --
        # raw, 0.0 Hz, unchecked -- so the window draws the map it always
        # drew until a hand asks for something else.
        self.modeCombo = QComboBox(controls)
        self.modeCombo.addItem('Raw probes', 'raw')
        self.modeCombo.addItem('Poloidal modes (m=1..4)', 'modes')
        self.modeCombo.addItem('Mode amplitudes |B_m|', 'amplitudes')
        # The time-lag readings answer which signal moves first -- the
        # precursor question. The probe count in the label is the family the
        # combo opened on: the families are fixed at construction, one per
        # array the tree holds.
        opened_family = self.probeCombo.currentData()
        self.modeCombo.addItem(
            'Time-lag causality (%d probes)' % opened_family.count,
            'time_lag')
        self.modeCombo.addItem('Time-lag causality (modes m=1..4)',
                               'time_lag_modes')

        self.hpSpin = QDoubleSpinBox(controls)
        self.hpSpin.setDecimals(1)
        self.hpSpin.setRange(0.0, 5000.0)
        self.hpSpin.setSingleStep(10.0)
        self.hpSpin.setValue(0.0)
        self.hpSpin.setSuffix(' Hz')

        self.envCheck = QCheckBox('Hilbert envelope', controls)
        self.envCheck.setChecked(False)

        # The largest lag the time-lag readings search, in milliseconds. It
        # means nothing for the other readings, so it stands disabled until
        # a time-lag mode is selected.
        self.maxLagSpin = QDoubleSpinBox(controls)
        self.maxLagSpin.setDecimals(1)
        self.maxLagSpin.setRange(1.0, 500.0)
        self.maxLagSpin.setSingleStep(5.0)
        self.maxLagSpin.setValue(20.0)
        self.maxLagSpin.setSuffix(' ms')
        self.maxLagSpin.setEnabled(False)

        self.modeCombo.currentIndexChanged.connect(self._onModeChanged)

        grid.addWidget(QLabel('Mode', controls), 3, 2)
        grid.addWidget(self.modeCombo, 3, 3)
        grid.addWidget(QLabel('High-pass', controls), 3, 4)
        grid.addWidget(self.hpSpin, 3, 5)
        grid.addWidget(self.envCheck, 3, 6, 1, 2)
        grid.addWidget(QLabel('Max lag', controls), 4, 2)
        grid.addWidget(self.maxLagSpin, 4, 3)

        # The reference may stand on an IDS the tree has not loaded: the
        # case answers which occurrences it holds (`QVizCaseOccurrences`,
        # 0.10 s for the whole inventory), this combo names them, and the
        # button asks the load command for one -- the synchronous ask the
        # plugin entry itself uses. The quantities the load adds join the
        # reference combo behind their origin.
        self.loadCombo = QComboBox(controls)
        self.loadButton = QPushButton('Load', controls)
        self.loadButton.clicked.connect(self.loadReferenceIds)
        self._refreshLoadCombo()
        grid.addWidget(QLabel('Reference IDS', controls), 5, 2)
        grid.addWidget(self.loadCombo, 5, 3)
        grid.addWidget(self.loadButton, 5, 4, 1, 2)
        outer.addWidget(controls)

        # constrained_layout, not `tight_layout` at draw time: the colorbar
        # axis is not compatible with it, and asking for it measured one
        # UserWarning per draw ("This figure includes Axes that are not
        # compatible with tight_layout").
        self.fig = Figure(dpi=110, constrained_layout=True)
        self.canvas = FigCanvas(self.fig)
        outer.addWidget(NavigationToolbar(self.canvas, self.mainWidget))
        outer.addWidget(self.canvas)

        self.descriptorsLabel = QLabel('', self.mainWidget)
        self.descriptorsLabel.setWordWrap(True)
        self.descriptorsLabel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(self.descriptorsLabel)

        # The window opens with the map already drawn: the entry asks
        # nothing, and a refusal of the first read is a sentence over the
        # canvas -- and in the log of the case -- not a white window and
        # not a window that never appears.
        self.autoPhases()
        self.redraw()

    def windowApi(self):
        """The api this window is registered in -- the one that holds the rule."""
        return self._api()

    # -- the reads ------------------------------------------------------------

    def _ids(self):
        return self.view.dataSource.get(self.idsName, self.occurrence)

    def _clock(self):
        ids = self._ids()
        homogeneous = ids.ids_properties.homogeneous_time
        if int(homogeneous) != 1:
            raise ValueError(
                'the %s IDS of this case does not hold a single clock '
                '(homogeneous_time = %s): the map reads one clock.'
                % (self.idsName, homogeneous))
        return np.asarray(ids.time, dtype=float)

    def readReference(self):
        """The reference signal as (t, v) on the reference's own clock.

        The reference may stand on another IDS or another occurrence than
        the probes -- the combo walks every loaded IDS --, and another IDS
        keeps its own clock: two occurrences of `magnetics` on this case
        hold 17 344 samples on one and 1 000 000 on the other.
        `analyze_coupling` interpolates the reference on the probes' clock
        (its ends clamped), so the two clocks never have to agree -- but the
        reference has to be a signal on **one** clock, and an IDS whose time
        varies along a dynamic array of structures (`homogeneous_time = 0` —
        the equilibrium, the bolometer, the antennas on this case) holds no
        single clock to read. Both refusals name what they read.
        """
        refIds, refOcc, path, node = self.refCombo.currentData()
        if (refIds, refOcc) == (self.idsName, self.occurrence):
            t = self._clock()
        else:
            ids = self.view.dataSource.get(refIds, refOcc)
            homogeneous = ids.ids_properties.homogeneous_time
            if int(homogeneous) != 1:
                raise ValueError(
                    'the reference %s/%d (%s) lives on an IDS that does not '
                    'hold a single clock (homogeneous_time = %s): its '
                    'quantities vary along a dynamic array of structures, '
                    'and the map reads one signal on one clock.'
                    % (refIds, refOcc, path, homogeneous))
            t = np.asarray(ids.time, dtype=float)
        v = np.asarray(node.resolvePath(node.evaluateDataPath()),
                       dtype=float).ravel()
        if v.size != t.size:
            raise ValueError(
                'the reference %s (%s/%d) holds %d samples and its clock %d: '
                'it is not read on one clock.' % (path, refIds, refOcc,
                                                 v.size, t.size))
        return t, v

    def readMatrix(self):
        """The probe matrix as (t, matrix, angles), angles None when unread.

        The columns come back in poloidal angle order when the family carries
        one. Measured on the reference case, `bpol_probe`'s element order is
        not its angle order -- 72 of its 129 steps go backwards and 51 pairs
        are equal -- so a map drawn in element order answers a y axis that
        jumps, which is also what matplotlib refuses to build cell edges on
        (it warns and draws them anyway). A stable sort keeps equal angles in
        element order. The descriptors are order-invariant, so nothing
        downstream of this read changes.
        """
        family = self.probeCombo.currentData()
        t = self._clock()
        columns = [np.asarray(node.resolvePath(node.evaluateDataPath()),
                              dtype=float).ravel()
                   for _index, node in family.members]
        lengths = set(column.size for column in columns)
        if len(lengths) != 1:
            raise ValueError(
                'the %d elements of %s hold %d different lengths: a matrix '
                'reads one clock.' % (len(columns), family.name,
                                      len(lengths)))
        held = lengths.pop()
        if held != t.size:
            # The refusal names what it read and where: the occurrence and
            # the case the window was opened on, and the first element's
            # evaluated path. A field report of this refusal named neither
            # the case nor the occurrence, and the state it described was
            # then unfindable -- no occurrence of the reference case, on
            # any of its runs, answers this.
            _index, first = family.members[0]
            raise ValueError(
                'the %d elements of %s (%s) hold %d samples and the %s '
                'clock %d: the matrix does not read on the clock it is '
                'drawn against (occurrence %d of the case %s; first element '
                'read: %s).'
                % (len(columns), family.name, family.subpath, held,
                   self.idsName, t.size, self.occurrence, self.uri,
                   first.evaluateDataPath()))
        angles = self.readAngles(family)
        matrix = np.column_stack(columns)
        if angles is not None:
            order = np.argsort(angles, kind='stable')
            matrix = matrix[:, order]
            angles = angles[order]
        return t, matrix, angles

    def readAngles(self, family):
        """The poloidal angle of every element, or None when the case holds none.

        The y axis of the map is the angle when the array carries one --
        `bpol_probe` does -- and the element index when it does not: the
        order of the columns is the order of the elements either way.
        """
        ids = self._ids()
        angles = []
        try:
            for index, _node in family.members:
                value = resolveIDSPath(
                    '%s.%s[%d].poloidal_angle' % (self.idsName, family.name,
                                                  index),
                    self.idsName, ids)
                angles.append(float(value))
        except Exception:
            return None
        return np.asarray(angles, dtype=float)

    def amplitudeUnit(self):
        """The unit the drawn amplitudes carry, read off the dictionary.

        `bpol_probe.field` is in tesla, but the family combo can name
        another probe family and the dictionary is the only honest source
        of its unit: the first element's node answers it, or none -- a
        node that answers no unit, or the `as_parent` shape the tree
        renders as an empty bracket elsewhere, leaves the axis without a
        suffix rather than guessing one.
        """
        family = self.probeCombo.currentData()
        if family is None:
            return None
        _index, node = family.members[0]
        units = node.getUnits()
        if units is None or 'as_parent' in units:
            return None
        return units

    # -- the controls -----------------------------------------------------------

    def markersFromBoxes(self):
        return {name: float(box.value())
                for name, box in self.markerBoxes.items()}

    def durationsFromBoxes(self):
        return tuple(float(box.value()) for box in self.durationBoxes)

    def autoPhases(self):
        """Read the four markers off the reference; keep what a hand set on refusal."""
        try:
            t, v = self.readReference()
            markers = phase_markers(t, v, self.refCombo.currentData()[2])
        except ValueError as error:
            logging.getLogger(self.uri).error(
                'Pearson coupling: the phases were not read: %s' % error)
            return False
        for name, box in self.markerBoxes.items():
            box.setValue(markers[name])
        return True

    def referenceSuffix(self):
        """' vs bolometer/0' when the reference stands on another IDS or occurrence.

        The map is titled by what it correlates, and a reference from
        elsewhere is part of that answer -- '' when it stands where the
        probes do, because then the title says nothing the combo does not
        already show.
        """
        data = self.refCombo.currentData()
        if data is None or (data[0], data[1]) == (self.idsName, self.occurrence):
            return ''
        return ' vs %s/%d' % (data[0], data[1])

    def loadReferenceIds(self):
        """Load the IDS the load combo names, then offer its quantities.

        The synchronous ask, the way the plugin entry asks it -- an
        asynchronous load answers "no tree" and leaves the reference combo
        offering nothing new. A load that raises, or that leaves the tree
        without the occurrence it asked for, is named in the log of the case
        and answered False: the window keeps the references it had. The map
        is not redrawn -- the window redraws on its *Draw* button, like
        every other change of the controls.
        """
        pair = self.loadCombo.currentData()
        if pair is None:
            return False
        refIds, refOcc = pair
        log = logging.getLogger(self.uri)
        try:
            QVizLoadOccurrence(self.view, refIds, refOcc, asynch=False).execute()
        except Exception as error:
            log.error('Pearson coupling: the %s occurrence %d was not '
                      'loaded: %s' % (refIds, refOcc, error))
            return False
        if '%s/%d' % (refIds, refOcc) not in self.view.ids_roots_occurrence:
            # The walk catches its own failures and logs them: the
            # occurrence is not in the tree, and the reference combo has
            # nothing new to offer.
            log.error('Pearson coupling: the %s occurrence %d was asked for '
                      'but the tree holds no view of it: it was not loaded.'
                      % (refIds, refOcc))
            return False
        self._refreshReferences(select=pair)
        log.info('Pearson coupling: %s occurrence %d was loaded; its '
                 'quantities join the reference list.' % (refIds, refOcc))
        return True

    def _refreshReferences(self, select=None):
        """Re-walk the reference list after a load, and refill both combos.

        `select` is the (ids, occurrence) whose first quantity the combo
        opens on -- the one the hand just asked to load --, taking
        precedence over the standing selection, which is kept when the
        loaded occurrence answers no quantity of its own.
        """
        keep = self.refCombo.currentData()
        keepKey = None if keep is None else (keep[0], keep[1], keep[2])
        references = referenceQuantities(self.view, self.idsName,
                                         self.occurrence)
        self.references = references
        self.refCombo.clear()
        for label, refIds, refOcc, path, node in references:
            self.refCombo.addItem(label, (refIds, refOcc, path, node))
        index = None
        if select is not None:
            for position, (_label, refIds, refOcc, _path, _node) in \
                    enumerate(references):
                if (refIds, refOcc) == select:
                    index = position
                    break
        if index is None and keepKey is not None:
            for position, (_label, refIds, refOcc, path, _node) in \
                    enumerate(references):
                if (refIds, refOcc, path) == keepKey:
                    index = position
                    break
        if index is None:
            index = defaultReferenceIndex(references, self.idsName,
                                          self.occurrence)
        self.refCombo.setCurrentIndex(index)
        self._refreshLoadCombo()

    def _refreshLoadCombo(self):
        """The load combo offers what the case holds and the tree has not built.

        Refilled after every load, so a pair leaves the list the moment the
        tree holds it; the standing choice is kept when it is still offered.
        """
        standing = self.loadCombo.currentData()
        self.loadCombo.clear()
        for pair in unloadedReferenceIds(self.view):
            self.loadCombo.addItem('%s/%d' % pair, pair)
        if standing is not None:
            for index in range(self.loadCombo.count()):
                if self.loadCombo.itemData(index) == standing:
                    self.loadCombo.setCurrentIndex(index)
                    break

    # -- the map ------------------------------------------------------------------

    def _onModeChanged(self):
        """The mode combo pre-fills the option the mode decomposition reads with.

        Selecting the poloidal modes -- or their amplitudes -- puts the
        high-pass at 10.0 Hz (when it stood at 0.0): enough to take the
        global ramp out while keeping the slow modes and the locking
        precursors -- a 50.0 Hz cutoff erases the slow events the
        decomposition is read for (the 46.3 s break of the reference case
        among them), and the raw probe signals carry the equilibrium field
        on top of it, which the decomposition has no constant column to
        absorb. The Hilbert envelope stays unchecked: correlating two
        strictly positive envelopes leaves a uniform pink floor (r ~ +0.2)
        over the whole plateau, and in the amplitudes reading there is no
        correlation at all for the envelope to act on. Going back to the
        raw probes resets the high-pass, so the window returns to the map
        it opened with.

        The time-lag readings take the same pre-fill: the precursor
        question is asked of the fluctuations, and the raw probe signals
        carry the equilibrium field on top of them -- the same reason the
        decomposition gets it. The Max lag spin box means nothing outside
        the time-lag readings, so it stands enabled for them alone.
        """
        mode = self.modeCombo.currentData()
        self.maxLagSpin.setEnabled(mode in ('time_lag', 'time_lag_modes'))
        if mode in ('modes', 'amplitudes', 'time_lag', 'time_lag_modes'):
            if self.hpSpin.value() == 0.0:
                self.hpSpin.setValue(10.0)
        else:
            self.hpSpin.setValue(0.0)

    def redraw(self):
        """Read the case, analyse it, draw it. A refusal is a sentence, not a dialog."""
        log = logging.getLogger(self.uri)
        try:
            t_probes, matrix, angles = self.readMatrix()
            t_ref, v_ref = self.readReference()
            mode = self.modeCombo.currentData()
            result = analyze_coupling(
                t_ref, v_ref, t_probes, matrix,
                markers=self.markersFromBoxes(),
                durations=self.durationsFromBoxes(),
                analysis_mode=mode,
                highpass_hz=float(self.hpSpin.value()),
                use_envelope=self.envCheck.isChecked(),
                angles=angles,
                max_lag_s=(self.maxLagSpin.value() / 1000.0
                           if mode in ('time_lag', 'time_lag_modes')
                           else 0.0))
        except ValueError as error:
            log.error('Pearson coupling: %s' % error)
            self.sayRefusal(error)
            return None
        self.lastResult = result
        self.lastAngles = result['y_axis']
        self.lastAmplitudeUnit = self.amplitudeUnit()
        self.drawResult(result, result['y_axis'])
        self.sayDescriptors(result)
        for _name, reason in result['skipped']:
            log.warning('Pearson coupling: %s' % reason)
        return result

    def sayRefusal(self, error):
        """Put the refusal where the map would be, not only in the log.

        A window whose first read was refused opened white: the sentence
        went to the log of the case, where nobody watching a map fail to
        appear is looking. The no-phase branch of `drawResult` already
        wears this shape -- the reason belongs on the canvas. The sentence
        is wrapped: matplotlib does not wrap a `text`, and a long one runs
        off the figure and is cut where the canvas ends.
        """
        self.fig.clf()
        axis = self.fig.add_subplot(111)
        body = textwrap.fill(str(error), 72)
        axis.text(0.5, 0.5, 'The map was not drawn:\n\n%s' % body,
                  ha='center', va='center', transform=axis.transAxes)
        axis.set_axis_off()
        self.canvas.draw_idle()

    def drawResult(self, result, angles):
        self.fig.clf()
        names = [name for name in PHASES if name in result['phases']]
        if not names:
            axis = self.fig.add_subplot(111)
            axis.text(0.5, 0.5,
                      'No phase could be cut on this clock:\n'
                      + '\n'.join(reason for _name, reason
                                  in result['skipped']),
                      ha='center', va='center', transform=axis.transAxes)
            axis.set_axis_off()
            self.canvas.draw_idle()
            return
        if self.modeCombo.currentData() == 'amplitudes':
            self.drawAmplitudes(result, names)
            return
        if self.modeCombo.currentData() in ('time_lag', 'time_lag_modes'):
            self.drawTimeLag(result, names, angles)
            return
        self.fig.set_size_inches(4.2 * len(names), 3.2)
        axes = self.fig.subplots(1, len(names), sharey=True)
        # The modes are four integers, not a continuum: pcolormesh paints
        # them as four striped bands, so they are drawn as curves instead,
        # one per mode, on a correlation axis. The probes are the continuum
        # the heatmap was made for, and keep it.
        is_modes = result.get('y_label') == 'Poloidal mode m'
        mesh = None
        for axis, name in zip(axes, names):
            phase = result['phases'][name]
            y = angles if angles is not None \
                else np.arange(result['n_probes'])
            if is_modes:
                axis.plot(phase['t'], phase['corr'], lw=1.0)
            else:
                mesh = axis.pcolormesh(phase['t'], y, phase['corr'].T,
                                       cmap='RdBu_r', vmin=-1.0, vmax=1.0,
                                       shading='auto')
            axis.set_title('%s (%g s window)' % (name, phase['duration_s']))
            axis.set_xlabel('Time [s]')
            # What the columns are is the analysis's answer, not the window's:
            # the poloidal angle in radians when the family carries one (the
            # dictionary spells `poloidal_angle` in radians -- measured on the
            # reference case, `bpol_probe` spans 0.023 to 6.283 rad, i.e.
            # 2 pi), the element index when it does not. The modes answer
            # their own axis -- the correlation, not the mode number, which
            # the legend names -- and the phases share the y axis, so every
            # picture wears it.
            if is_modes:
                axis.set_ylabel('Pearson r')
            else:
                axis.set_ylabel(result.get('y_label', 'Probe index'))
        if is_modes:
            axes[0].set_ylim(-1.05, 1.05)
            axes[0].axhline(0.0, color='0.6', lw=0.8, ls='--')
            axes[0].legend(['m = %d' % m for m in MODE_NUMBERS],
                           loc='upper right', fontsize=8)
        elif mesh is not None:
            self.fig.colorbar(mesh, ax=list(axes), label='Pearson r')
        self.fig.suptitle('Pearson coupling — %s occurrence %d, %d %s%s'
                          % (self.idsName, self.occurrence,
                             result['n_probes'],
                             'poloidal modes' if is_modes else 'probes',
                             self.referenceSuffix()))
        self.canvas.draw_idle()

    def drawAmplitudes(self, result, names):
        """The modes read directly: one row of |B_m|, one row of the phase.

        A mode rotating at a steady frequency carries a near-zero Pearson r
        with the current and a strong amplitude -- the correlation map can
        miss it entirely, and this reading finds it. The phase row draws the
        unwrapped phase, so the rotation rate dphi/dt reads as a slope, and
        the steps between windows stay continuous because the analysis
        unwrapped along the whole clock before cutting them. The phase
        titles name the phase alone: the amplitude and the phase are read at
        every sample of the phase, and there is no sliding window here for a
        duration to belong to -- the "(0.2 s window)" the correlation maps
        wear is the sliding window's, not this reading's.
        """
        self.fig.set_size_inches(4.2 * len(names), 6.4)
        rows = self.fig.subplots(2, len(names), sharex='col', sharey='row')
        unit = self.lastAmplitudeUnit
        amp_label = 'Mode amplitude |B_m|' + (' [%s]' % unit if unit else '')
        for column, name in enumerate(names):
            phase = result['phases'][name]
            rows[0, column].plot(phase['t'], phase['amplitude'], lw=1.0)
            rows[1, column].plot(phase['t'], phase['phase'], lw=1.0)
            rows[0, column].set_title(name)
            rows[1, column].set_xlabel('Time [s]')
        rows[0, 0].set_ylabel(amp_label)
        rows[1, 0].set_ylabel(r'Phase $\phi_m$ (rad)')
        rows[0, 0].set_ylim(bottom=0.0)
        rows[1, 0].axhline(0.0, color='0.6', lw=0.8, ls='--')
        rows[0, 0].legend(['m = %d' % m for m in MODE_NUMBERS],
                          loc='upper right', fontsize=8)
        self.fig.suptitle('Poloidal modes — %s occurrence %d, |B_m| and '
                          'phase φ_m' % (self.idsName, self.occurrence))
        self.canvas.draw_idle()

    def drawTimeLag(self, result, names, angles):
        """The causality reading: one row of peak correlation, one of lag.

        Which signal moves first is the question -- whether the magnetic
        fluctuation precedes the current variation (a precursor, tau < 0)
        or follows it (tau > 0) -- so the top row draws the signed peak
        correlation and the bottom row the lag it was read at. The lag is
        only readable where the peak is strong: below |r| = 0.3 the argmax
        of noise is noise with a sign, and those windows answer NaN, which
        the heatmap leaves empty and the curves break over -- a lag painted
        over uncorrelated noise would be the map's own invention.

        The probes are the continuum the heatmaps were made for and keep
        them; the modes are four integers and are drawn as curves, one per
        mode, as in the correlation and amplitudes readings.
        """
        is_modes = result.get('y_label') == 'Poloidal mode m'
        max_lag = result.get('max_lag_ms', 20.0)
        y = angles if angles is not None else np.arange(result['n_probes'])
        self.fig.set_size_inches(4.2 * len(names), 6.4)
        rows = self.fig.subplots(2, len(names), sharex='col', sharey='row')
        mesh_corr = None
        mesh_lag = None
        for column, name in enumerate(names):
            phase = result['phases'][name]
            peak = phase['peak_corr']
            lag = np.where(np.abs(peak) < 0.3, np.nan, phase['lag_ms'])
            if is_modes:
                rows[0, column].plot(phase['t'], peak, lw=1.0)
                rows[1, column].plot(phase['t'], lag, lw=1.0)
            else:
                mesh_corr = rows[0, column].pcolormesh(
                    phase['t'], y, peak.T, cmap='RdBu_r', vmin=-1.0,
                    vmax=1.0, shading='auto')
                mesh_lag = rows[1, column].pcolormesh(
                    phase['t'], y, lag.T, cmap='PuOr', vmin=-max_lag,
                    vmax=max_lag, shading='auto')
            rows[0, column].set_title('%s (%g s window)'
                                      % (name, phase['duration_s']))
            rows[1, column].set_xlabel('Time [s]')
        rows[0, 0].set_ylabel(result.get('y_label', 'Probe index')
                              if not is_modes else 'Pearson r')
        rows[1, 0].set_ylabel('Optimal lag [ms]')
        if is_modes:
            rows[0, 0].set_ylim(-1.05, 1.05)
            rows[0, 0].axhline(0.0, color='0.6', lw=0.8, ls='--')
            rows[1, 0].set_ylim(-max_lag, max_lag)
            rows[1, 0].axhline(0.0, color='0.6', lw=0.8, ls='--')
            rows[0, 0].legend(['m = %d' % m for m in MODE_NUMBERS],
                              loc='upper right', fontsize=8)
        else:
            if mesh_corr is not None:
                self.fig.colorbar(mesh_corr, ax=list(rows[0, :]),
                                  label='Pearson r')
            if mesh_lag is not None:
                self.fig.colorbar(mesh_lag, ax=list(rows[1, :]),
                                  label='Optimal lag [ms] (<0: probe leads)')
        self.fig.suptitle('Time-lag causality — %s occurrence %d, %d %s%s'
                          % (self.idsName, self.occurrence,
                             result['n_probes'],
                             'poloidal modes' if is_modes else 'probes',
                             self.referenceSuffix()))
        self.canvas.draw_idle()

    def sayDescriptors(self, result):
        lines = []
        for name in PHASES:
            if name not in result['phases']:
                continue
            # The amplitudes reading carries no correlation and no
            # descriptors -- there is nothing there to describe.
            values = result['phases'][name].get('descriptors')
            if values is None:
                continue
            lines.append('%s: |r| mean %.3f, spatial spread %.3f, '
                         'max rate %.3g /s'
                         % (name, values['mean_abs_corr'],
                            values['std_spatial'],
                            values['max_rate_change']))
            if 'mean_abs_lag_ms' in values:
                # The time-lag reading adds the two lag numbers: where the
                # probes sit from the reference in time, over the windows
                # whose |r| is strong enough to read a lag off (NaN answers
                # when none does -- a phase over noise has no lag to read).
                lines.append('%s: mean |lag| %.2f ms, dominant lag '
                             '%.2f ms (<0: probe leads)'
                             % (name, values['mean_abs_lag_ms'],
                                values['dominant_lag_ms']))
        for name, reason in result['skipped']:
            lines.append('%s: skipped — %s' % (name, reason))
        self.descriptorsLabel.setText('\n'.join(lines))


class VizPearsonCoupling(VizPlugin):
    """The Pearson coupling plugin, offered on the `magnetics` root and on the case's own menu bar."""

    def __init__(self):
        self.frame = None
        # Offered on the `magnetics` root and on the case's own *Plugins*
        # menu: the map reads the probes of that IDS and the current that
        # phases it, so the case line means the same `magnetics` as the
        # root line. Both lines are declared once, not tested under every
        # node the gesture reaches.
        self.SCOPE = (QVizPluginScope(IDS, ids=('magnetics',)),
                      QVizPluginScope(CASE))
        self.ACTIONS = (
            QVizPluginAction(
                0,
                'Pearson coupling map...',
                run=self.draw,
                description=('Sliding Pearson correlation of every probe of '
                             'an array of structures against one reference '
                             'signal, cut into the ramp-up, flat-top and '
                             'ramp-down phases of the shot and drawn as one '
                             'matplotlib picture per phase, with the mean '
                             'correlation, the spatial spread and the rate '
                             'of change of each phase.')),
        )

    def draw(self, context):
        """Draw the map, from the IDS it was offered on.

        `context` carries the api and the case it was offered from, and --
        from the `magnetics` root -- the node it was offered on. From the
        case's own menu there is no node: the line means the same
        `magnetics` of this case, and the occurrence is the first the case
        holds of it, the same default the root line takes. `answers` is in
        `context.answers`, and from the menu it is None -- nothing has been
        asked, and an entry that asks nothing re-asks nothing, whatever the
        user was about to do.
        """
        api = context.api
        view = context.view
        if context.node is not None:
            idsName = context.node.getIDSName()
            occurrence = context.occurrence
        else:
            idsName = 'magnetics'
            occurrence = context.occurrence
            if context.answers is None:
                occurrences = view.occurrences.occurrencesOf(idsName)
                if occurrences:
                    occurrence = occurrences[0]

        # A second call of this entry on a window that already stands gets
        # that window back on the screen, not a second map of the same case:
        # the caller found the window by the stamp this entry leaves on the
        # frame and handed its key with `reuse`. A session replay is not a
        # reuse -- it names the key its file gave the window and means to
        # build it.
        if context.answers is not None and context.answers.reuse:
            standing = api.figureframes.get(context.answers.figureKey)
            if standing is not None:
                self.frame = standing
                api.setWindowVisible(standing, True)
                standing.raise_()
                standing.activateWindow()
                logging.getLogger(view.uri).info(
                    'The Pearson coupling map of this case is already open: '
                    '%s is put back on the screen instead of drawing a second '
                    'one.' % context.answers.figureKey)
                return

        # The key is taken before the window is built and handed to the
        # registry only once it exists: a refused run costs no key.
        figureKey = api.FigureKeyFor(FigureTypes.PEARSONPLOTTYPE,
                                     None if context.answers is None
                                     else context.answers.figureKey)

        occurrences = view.occurrences.occurrencesOf(idsName)
        if occurrence not in occurrences:
            raise ValueError(
                'the opened case holds no occurrence %d of the %s IDS: it '
                'answers %s.'
                % (occurrence, idsName,
                   ' and '.join(str(one) for one in occurrences)))

        # The menu stands on the IDS root, which is there before any
        # occurrence is loaded: the tree the combos walk is the one the load
        # command builds, asked synchronously the way the Profiles plugin
        # asks it -- an asynchronous load answers "no tree" and refuses an
        # IDS that has everything.
        root = getattr(view, 'ids_roots_occurrence', {}).get(
            '%s/%d' % (idsName, occurrence))
        if root is None:
            QVizLoadOccurrence(view, idsName, occurrence,
                               asynch=False).execute()

        families = probeFamilies(view, idsName, occurrence)
        if not families:
            raise ValueError(
                'the %s IDS occurrence %d holds no array of structures with '
                'more than one element: the map needs a matrix of probes.'
                % (idsName, occurrence))
        references = referenceQuantities(view, idsName, occurrence)
        if not references:
            raise ValueError(
                'the %s IDS occurrence %d holds no quantity: the map needs a '
                'reference signal.' % (idsName, occurrence))

        self.frame = PearsonWindow(api, view, idsName, occurrence, families,
                                   references, figureKey)
        uri = view.dataSource.uri
        # The case this window serves is registered before the frame is, the
        # way the Equilibrium chart does it, so the *Windows* menu lists the
        # window in the case's group and the case's gestures reach it.
        api.AddNodeToFigure(figureKey,
                            view.dataSource.dataKey2(figureKey),
                            (uri, None))
        api.figureframes[figureKey] = self.frame
        # What a session needs to put this window back: the frame answers
        # neither its key nor its entry, and `mdiWindowOf` answers None -- it
        # is a top-level window parented to the shot view.
        self.frame.pluginWindow = QVizPluginWindow(
            uri=uri, plugin='VizPearsonCoupling', entry=0,
            ids=idsName, occurrence=occurrence)
        self.frame.show()