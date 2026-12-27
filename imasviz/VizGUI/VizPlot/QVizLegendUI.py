# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The hand that names a curve, asked at the window.

A legend's text is spelled from the path the curve was read from -- the
index, the case prefix, the time at a time-based array -- and re-spelled
every time a slider re-reads the curve. A name a hand gives it is therefore
not written into the legend item: it is kept on the trace (`QVizCurvePlot`)
or on the panel (`QVizPanel`), and `labelOf` / `sayWhereItStands` spell it
instead. This module is the asking: the *Rename curve* sub-menu of a
figure's right click opens the dialogue, prefilled with the legend as it
stands, and the name that comes back goes through the source's own
`setLegendName`, the one place a hand's name is laid down.
"""

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QLineEdit, QVBoxLayout, QWidget)


class QVizRenameDialog(QDialog):
    """One name for one curve, prefilled with the legend as it stands.

    A blank name is refused at the source (`setLegendName` raises), and
    the dialogue answers for it the way the transform dialogue answers for
    a refused value: it stays open, with the refusal said under the field,
    rather than closing over a name that was not taken.
    """

    def __init__(self, current, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Rename curve')
        # A legend is a path as often as it is a word -- prefilled, that
        # is the text the user is editing -- so the dialog opens wide
        # enough to show it, and stays resizable from there.
        self.setMinimumSize(480, 0)

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel('Legend text:', self))
        self.lineEdit = QLineEdit(self)
        self.lineEdit.setText(current or '')
        row.addWidget(self.lineEdit, 1)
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

    def name(self):
        return self.lineEdit.text().strip()

    def setStatus(self, text):
        """Say why the last ask did not take, and stay open for another one."""
        self.statusLabel.setText(text)
        self.statusLabel.setVisible(bool(text))


def askRename(source, curve):
    """The *Rename curve* gesture: one curve, one name.

    `source` is a `QVizCurvePlot` or a `QVizPanel`, and the curve is the
    one the sub-menu named. The dialogue opens on the legend as it stands
    -- the hand's name when there is one, the derived label otherwise --
    and a blank answer is said in the dialogue and asked again, not
    closed over.
    """
    dialog = QVizRenameDialog(source.legendNameOf(curve)
                              or _currentLabel(source, curve), source)
    while dialog.exec() == QDialog.Accepted:
        try:
            if source.setLegendName(curve, dialog.name()):
                return
        except ValueError as exc:
            dialog.setStatus(str(exc))
            continue
        return


def _currentLabel(source, curve):
    """The legend text as it stands, for pre-filling the dialogue."""
    for label, held in source.transformEntries():
        if held is curve:
            return label
    return ''
