# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The hand on a curve's values, asked at the window: the value dialogue and the strip.

`QVizCurveTransform` holds the state -- the values as last read and the
(factor, offset) laid on them -- and the agent's tools ask a hand through it.
This module is the same hand at the window: the *Transform curve* sub-menu of a
figure's right click asks one of the four operations of `QVizCurveTransform`'s
head for a curve or for every curve, and the strip under the figure says what
the hand has left there, with the way back off it.

The strip is the second half of the same question. A scale a session replays
is invisible if nothing on screen says a hand was on the curve, and a figure
of five curves with two of them dressed is read as five raw ones without it.
It answers from `transformEntries()` -- the source's own spelling of its
curves -- and from `transformOf`, the one place the affine lives, and it
refreshes from `setTransform` / `clearTransform`, the only two places a hand
changes it: no polling, and a session replay refreshes it like a hand's ask.
"""

import weakref

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QHBoxLayout, QLabel,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from imasviz.VizGUI.VizPlot.QVizCurveTransform import (NORMALIZE_MODES,
                                                       OPERATIONS, composeAffine,
                                                       normalizeReference)


class QVizTransformDialog(QDialog):
    """One value for one operation: a factor, an offset, or a reference.

    The operation is fixed by the menu entry that opened the dialogue; the
    dialogue asks only for its number. A refusal of the value -- a normalize
    over a reference that is zero or not a number -- comes back through
    `setStatus`, and the dialogue stays open for another ask rather than
    closing over a hand that was not taken.
    """

    def __init__(self, operation, parent=None):
        super().__init__(parent)
        if operation not in OPERATIONS:
            raise ValueError('The operation is %r: scale, shift or normalize.'
                             % (operation,))
        self.operation = operation
        self.setWindowTitle({'scale': 'Scale curve',
                             'shift': 'Shift curve',
                             'normalize': 'Normalize curve'}[operation])

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        if operation == 'normalize':
            self.modeBox = QComboBox(self)
            self.modeBox.addItems(NORMALIZE_MODES)
            self.modeBox.setCurrentIndex(0)
            row.addWidget(QLabel('Divide by:', self))
            row.addWidget(self.modeBox)
            self.valueBox = None
        else:
            self.valueBox = QDoubleSpinBox(self)
            self.valueBox.setDecimals(6)
            self.valueBox.setRange(-1e12, 1e12)
            self.valueBox.setSingleStep(0.1 if operation == 'scale' else 1.0)
            self.valueBox.setValue(1.0 if operation == 'scale' else 0.0)
            row.addWidget(QLabel('Factor:' if operation == 'scale'
                                 else 'Offset:', self))
            row.addWidget(self.valueBox)
            self.modeBox = None
        layout.addLayout(row)

        self.statusLabel = QLabel(self)
        self.statusLabel.setWordWrap(True)
        self.statusLabel.setVisible(False)
        layout.addWidget(self.statusLabel)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel,
                                   self)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self):
        """What the hand asked for: a number, or the normalize mode's name."""
        if self.operation == 'normalize':
            return self.modeBox.currentText()
        return float(self.valueBox.value())

    def setStatus(self, text):
        """Say why the last ask did not take, and stay open for another one."""
        self.statusLabel.setText(text)
        self.statusLabel.setVisible(bool(text))


def applyTransform(source, curves, operation, value):
    """Lay one operation on `curves` of `source`, composed on what each carries.

    The reference of a normalize is read off each curve as it stands -- its
    drawn values, the same reading the agent's `normalize_curve` makes -- so
    a scale or a shift already on the curve is what the reference is taken
    from, and the composed affine goes through `setTransform`, the one place
    a source writes a hand's affine. Answers how many curves took the ask.
    """
    applied = 0
    for curve in curves:
        if operation == 'normalize':
            reference = normalizeReference(curve.yData, value)
            factor, offset = composeAffine(source.transformOf(curve),
                                           'normalize', reference)
        else:
            factor, offset = composeAffine(source.transformOf(curve),
                                           operation, value)
        if source.setTransform(curve, factor, offset):
            applied += 1
    return applied


def askTransform(source, curves, operation):
    """The *Transform curve* gesture: one operation, one or every curve.

    `reset` takes the affine off at once -- no dialogue, no confirmation,
    the same shape as taking a curve off. The other three ask for their
    value in `QVizTransformDialog`; a refusal of the value (a normalize over
    a reference that is zero or not a number) is said in the dialogue and
    asked again, not closed over.
    """
    curves = list(curves)
    if not curves:
        return
    if operation == 'reset':
        for curve in curves:
            source.clearTransform(curve)
        return
    dialog = QVizTransformDialog(operation, source)
    while dialog.exec() == QDialog.Accepted:
        try:
            applyTransform(source, curves, operation, dialog.value())
            return
        except ValueError as exc:
            dialog.setStatus(str(exc))


class QVizTransformStrip(QWidget):
    """What a hand left on the curves under this figure, and the way back off it.

    One row per curve whose affine is not the one a freshly drawn curve
    answers, naming the curve the way its legend does and carrying the two
    numbers of its affine as fields of their own -- a factor prefixed
    `×`, then an offset -- with a *Reset* of its own. Either number can be
    edited where it stands: the edit takes effect on Enter or on leaving the
    field, and the other number is kept as it stands. The header counts the
    dressed curves and offers *Reset all*. Folded, the header stays and the
    rows go -- the same shape as the slice band, so a figure whose values
    were dressed once does not spend a third of its height saying so.

    Hidden when nothing is dressed: a clean figure spends no chrome on a
    question nobody asked. `refresh` is called from `setTransform` /
    `clearTransform`, the only two places a hand changes an affine.
    """

    def __init__(self, source, parent=None):
        super().__init__(parent)
        # The source is the frame that parents this strip; held weakly, as
        # `QVizCurveErrors` holds its frame, so the strip never keeps the
        # figure alive past the refcount that owns it.
        self._source = weakref.ref(source)
        self._folded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        self.summaryLabel = QLabel(self)
        header.addWidget(self.summaryLabel)
        header.addStretch(1)
        self.resetAllButton = QPushButton('Reset all', self)
        self.resetAllButton.clicked.connect(self._resetAll)
        header.addWidget(self.resetAllButton)
        self.foldButton = QToolButton(self)
        self.foldButton.setText('More')
        self.foldButton.clicked.connect(self.toggleFold)
        header.addWidget(self.foldButton)
        layout.addLayout(header)

        self._rowsWidget = QWidget(self)
        self._rowsLayout = QVBoxLayout(self._rowsWidget)
        self._rowsLayout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._rowsWidget)

        self.refresh()

    def refresh(self):
        """Rebuild the rows from what the source holds, now."""
        source = self._source() if self._source is not None else None
        transformed = []
        if source is not None:
            for label, curve in source.transformEntries():
                affine = source.transformOf(curve)
                if affine != (1.0, 0.0):
                    transformed.append((label, curve, affine))
        while self._rowsLayout.count():
            item = self._rowsLayout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                # Detach at once, not only `deleteLater`: a row left
                # parented until the next event-loop pass is still what
                # `findChildren` answers, so a rebuild would read as two
                # rows where one stands. The widget is captured first:
                # reparenting clears what the layout item answers.
                widget.setParent(None)
                widget.deleteLater()
        for label, curve, affine in transformed:
            self._rowsLayout.addWidget(self._row(label, curve, affine))
        count = len(transformed)
        self.summaryLabel.setText(
            '%d curve%s transformed' % (count, '' if count == 1 else 's'))
        self.resetAllButton.setEnabled(bool(transformed))
        self.setVisible(bool(transformed))
        self._applyFold()

    def toggleFold(self):
        """Fold or unfold the rows; the header stays either way."""
        self._folded = not self._folded
        self._applyFold()

    def isFolded(self):
        return self._folded

    def _applyFold(self):
        self._rowsWidget.setVisible(not self._folded)
        self.foldButton.setText('More' if self._folded else 'Fewer')

    def _row(self, label, curve, affine):
        row = QWidget(self._rowsWidget)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        name = QLabel(label, row)
        layout.addWidget(name, 1)

        factorBox = QDoubleSpinBox(row)
        factorBox.setPrefix('× ')
        factorBox.setDecimals(6)
        factorBox.setRange(-1e12, 1e12)
        factorBox.setSingleStep(0.1)
        factorBox.setValue(affine[0])
        factorBox.editingFinished.connect(
            lambda curve=curve, box=factorBox:
            self._commitField(curve, box, 0))
        layout.addWidget(factorBox)

        layout.addWidget(QLabel('offset', row))
        offsetBox = QDoubleSpinBox(row)
        offsetBox.setDecimals(6)
        offsetBox.setRange(-1e12, 1e12)
        offsetBox.setSingleStep(1.0)
        offsetBox.setValue(affine[1])
        offsetBox.editingFinished.connect(
            lambda curve=curve, box=offsetBox:
            self._commitField(curve, box, 1))
        layout.addWidget(offsetBox)

        reset = QPushButton('Reset', row)
        reset.clicked.connect(
            lambda checked=False, curve=curve: self._reset(curve))
        layout.addWidget(reset)
        return row

    def _commitField(self, curve, box, field):
        """Lay one edited field on the curve, the other kept as it stands.

        `field` is 0 for the factor, 1 for the offset. The affine is read
        fresh, not from the row that built the box, so an edit lands on the
        curve's state as it stands. A factor of zero is refused -- the
        curve would collapse onto a line -- and the box is put back to the
        value it was edited from. Anything else goes through
        `setTransform`, the one place an affine is written, which rebuilds
        this strip: the box is never touched again after the call.
        """
        source = self._source() if self._source is not None else None
        if source is None:
            self.refresh()
            return
        current = source.transformOf(curve)
        new = list(current)
        new[field] = float(box.value())
        if field == 0 and new[0] == 0.0:
            box.setValue(current[0])
            return
        if tuple(new) == current:
            return
        if not source.setTransform(curve, new[0], new[1]):
            self.refresh()

    def _reset(self, curve):
        source = self._source() if self._source is not None else None
        if source is not None:
            source.clearTransform(curve)
        # `clearTransform` refreshes the strip when it took something off,
        # but a curve that has since left the figure answers False and
        # leaves the row standing: rebuild either way, so the strip always
        # answers from the curves still held.
        self.refresh()

    def _resetAll(self):
        source = self._source() if self._source is not None else None
        if source is None:
            return
        for _label, curve in source.transformEntries():
            source.clearTransform(curve)
