# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Baskets of nodes: a searchable shortlist attached to one shot view.

A basket is a named list of nodes the user picked by searching the tree, kept
in a dock on the left of the shot view. It is a *shortlist*, not a second
tree: an entry stores only the identity of a node -- its path and its
occurrence -- and resolves to the live `QVizTreeNode` of the view whenever a
gesture is made on it. So an entry has the same properties as the same node
in the tree: its right-click menu is the tree's own `buildContextMenu`,
built from the live node, with one line added -- *Remove from basket*. A
click selects the node in the tree. An entry whose occurrence is not loaded
stays in the list and says so when a gesture is made on it, rather than
vanishing: the list is the user's record, the tree is the case's.

The search answers from `view.signalsList` -- the leaves of the occurrences
loaded in this view, and nothing else: no load is triggered to find a node,
and a folder or an array of structures is not a leaf to put in a basket.
Matching is a case-insensitive substring over the path and the parametrized
data path, refreshed on every keystroke, and the matches already in the
basket are taken out of the results so a node is not added twice.

A basket is created and named from the shot view's *Actions* menu, renamed by
double-clicking its name or from its *Rename* button, and removed with its
*Remove basket* button. The dock is hidden until the first basket exists and
hides again when the last one goes. Baskets are part of the session: the
save asks `basketData()` of the frame's panel, and the restore replays
`restoreBaskets()` once the case's occurrences are loaded.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QToolButton,
                               QVBoxLayout, QWidget)

from imasviz.VizGUI.VizGuiCustomization import QVizStyle
from imasviz.VizUtils import QVizPreferences


class QVizBasketEntry:
    """The identity of one node in a basket: a path and an occurrence.

    Equality and hashing are by that identity alone, which is what makes
    the duplicate check in `QVizBasket.add` answer for the node, not for
    the spelling of the row that named it.
    """

    __slots__ = ('path', 'occurrence')

    def __init__(self, path, occurrence):
        self.path = path
        self.occurrence = occurrence

    @property
    def key(self):
        return (self.path, self.occurrence)

    def __eq__(self, other):
        return isinstance(other, QVizBasketEntry) and self.key == other.key

    def __hash__(self):
        return hash(self.key)

    def __repr__(self):
        return '<QVizBasketEntry %s occurrence %s>' % (self.path,
                                                      self.occurrence)


class QVizBasket:
    """The record of one basket: a name and the entries it holds, in order."""

    def __init__(self, name):
        self.name = name
        self.entries = []

    def add(self, entry):
        """Take `entry` in, unless the basket already holds that node."""
        if entry in self.entries:
            return False
        self.entries.append(entry)
        return True

    def remove(self, entry):
        """Take `entry` out, answering whether it was there."""
        try:
            self.entries.remove(entry)
            return True
        except ValueError:
            return False


class QVizBasketNameDialog(QDialog):
    """One name for a basket, prefilled with the name it stands under.

    A blank name is refused at the caller, the way the rename dialog
    answers for a blank legend: the dialog stays open, with the refusal
    said under the field, rather than closing over a name that was not
    taken.
    """

    def __init__(self, current, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Basket name')

        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel('Name:', self))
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


class QVizBasketWidget(QWidget):
    """One basket: its header, its search, its matches, its entries.

    The header folds the body away, the way the slice band folds -- the
    name stays, the list goes. The body is a search field, the matches it
    found while typing, and the entries the user took in.
    """

    def __init__(self, panel, basket, parent=None):
        super().__init__(parent)
        self.panel = panel
        self.basket = basket
        self._folded = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        header = QHBoxLayout()
        self.foldButton = QToolButton(self)
        self.foldButton.setText('More')
        self.foldButton.clicked.connect(self.toggleFold)
        header.addWidget(self.foldButton)
        self.nameLabel = QLabel(basket.name, self)
        self.nameLabel.setToolTip('Double-click to rename this basket')
        self.nameLabel.mouseDoubleClickEvent = \
            lambda event: self.panel.renameBasket(self)
        header.addWidget(self.nameLabel, 1)
        self.countLabel = QLabel(self)
        header.addWidget(self.countLabel)
        rename = QPushButton('Rename', self)
        rename.clicked.connect(lambda: self.panel.renameBasket(self))
        header.addWidget(rename)
        remove = QPushButton('Remove basket', self)
        remove.clicked.connect(lambda: self.panel.removeBasket(self))
        header.addWidget(remove)
        layout.addLayout(header)

        self._body = QWidget(self)
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        self.searchEdit = QLineEdit(self._body)
        self.searchEdit.setPlaceholderText('Search nodes…')
        self.searchEdit.textChanged.connect(self._refreshResults)
        body.addWidget(self.searchEdit)
        self.results = QListWidget(self._body)
        self.results.setMaximumHeight(120)
        self.results.itemActivated.connect(self._addFromResults)
        body.addWidget(self.results)
        self.entriesList = QListWidget(self._body)
        self.entriesList.itemClicked.connect(self._selectInTree)
        self.entriesList.customContextMenuRequested.connect(
            self._entryContextMenu)
        body.addWidget(self.entriesList)
        layout.addWidget(self._body)

        self.refreshEntries()

    def toggleFold(self):
        """Fold or unfold the body; the header stays either way."""
        self._folded = not self._folded
        self._applyFold()

    def isFolded(self):
        return self._folded

    def _applyFold(self):
        self._body.setVisible(not self._folded)
        self.foldButton.setText('More' if self._folded else 'Fewer')

    def refreshEntries(self):
        """Rebuild the entry rows from the basket, and their colours."""
        self.entriesList.clear()
        for entry in self.basket.entries:
            item = QListWidgetItem(self.panel.displayOf(entry), self.entriesList)
            item.setData(Qt.UserRole, entry)
            self._colour(item, entry)
        self.countLabel.setText('(%d)' % len(self.basket.entries))

    def _colour(self, item, entry):
        """The row wears the selection colour when its node is selected.

        The selection is the only record (`selectedSignalsDict`), the same
        answer the tree's own styling asks, so a basket entry and its node
        never disagree about whether the quantity is selected.
        """
        view = self.panel.view
        node = self.panel.resolveNode(entry)
        if node is not None and view.dataSource.dataKey(node) \
                in view.selectedSignalsDict:
            item.setForeground(QColor(QVizPreferences.SelectionColor))
        else:
            item.setForeground(QColor(QVizStyle.TOKENS[QVizStyle.name()]['ink']))

    def _refreshResults(self, text):
        """The matches for `text`, refreshed on every keystroke.

        Nodes already in this basket are taken out: adding one again is
        refused by `QVizBasket.add`, so offering it is a promise that
        breaks.
        """
        self.results.clear()
        text = text.strip().lower()
        if not text:
            return
        for node in self.panel.view.signalsList:
            entry = QVizBasketEntry(node.getPath(), node.getOccurrence())
            if entry in self.basket.entries:
                continue
            path = node.getPath() or ''
            parametrized = node.getParametrizedDataPath() or ''
            if text in path.lower() or text in parametrized.lower():
                item = QListWidgetItem(
                    parametrized or path, self.results)
                item.setData(Qt.UserRole, entry)

    def _addFromResults(self, item):
        entry = item.data(Qt.UserRole)
        if entry is not None:
            self.panel.addEntry(self, entry)

    def _selectInTree(self, item):
        """Clicking an entry selects its node in the tree."""
        entry = item.data(Qt.UserRole)
        node = self.panel.resolveNode(entry) if entry is not None else None
        if node is not None:
            self.panel.view.setCurrentItem(node)
            self.panel.view.scrollToItem(node)

    def _entryContextMenu(self, position):
        item = self.entriesList.itemAt(position)
        if item is None:
            return
        entry = item.data(Qt.UserRole)
        node = self.panel.resolveNode(entry) if entry is not None else None
        if node is None:
            logging.getLogger(self.panel.view.uri).warning(
                'The basket entry "%s" (occurrence %s) is not in the tree: '
                'that occurrence is not loaded.'
                % (entry.path, entry.occurrence))
            return
        from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizSignalHandling \
            import QVizSignalHandling
        menu = QVizSignalHandling(self.panel.view).buildContextMenu(node)
        menu.addSeparator()
        action = QAction('Remove from basket', menu)
        action.triggered.connect(
            lambda checked=False: self.panel.removeEntry(self, entry))
        menu.addAction(action)
        menu.exec(self.entriesList.viewport().mapToGlobal(position))


class QVizBasketPanel(QWidget):
    """The baskets of one shot view, in a dock on the left of the frame.

    The panel holds the view, and the view is the one source of truth for
    what a basket entry means: entries are resolved against it, searches
    read its `signalsList`, and gestures act on its live nodes. A basket
    widget is built per basket; the dock is shown on the first basket and
    hidden when the last one is removed.
    """

    def __init__(self, view, parent=None):
        super().__init__(parent)
        self.view = view
        self._baskets = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._layout = layout

    # --------------------------------------------------------------- lifecycle

    def createBasket(self, name):
        """One basket named `name`, shown in the dock."""
        widget = QVizBasketWidget(self, QVizBasket(name), self)
        self._layout.addWidget(widget)
        self._baskets.append(widget)
        self.show()
        return widget

    def removeBasket(self, widget):
        """Take a basket down, and hide the dock when none is left."""
        if widget in self._baskets:
            self._baskets.remove(widget)
        self._layout.removeWidget(widget)
        widget.deleteLater()
        if not self._baskets:
            self.hide()

    def renameBasket(self, widget):
        """Ask for a new name, and keep the old one when the ask fails."""
        dialog = QVizBasketNameDialog(widget.basket.name, self)
        while dialog.exec() == QDialog.Accepted:
            name = dialog.name()
            if not name:
                dialog.setStatus('A basket name must not be blank.')
                continue
            widget.basket.name = name
            widget.nameLabel.setText(name)
            return widget
        return None

    def showEvent(self, event):
        """Colours follow the selection, so they are read when shown."""
        super().showEvent(event)
        for widget in self._baskets:
            widget.refreshEntries()

    # --------------------------------------------------------------- entries

    def addEntry(self, widget, entry):
        """Take `entry` into `widget`'s basket, unless it is already there."""
        if widget.basket.add(entry):
            widget.refreshEntries()
            widget._refreshResults(widget.searchEdit.text())
            return True
        logging.getLogger(self.view.uri).warning(
            'The node "%s" (occurrence %s) is already in the basket "%s".'
            % (entry.path, entry.occurrence, widget.basket.name))
        return False

    def removeEntry(self, widget, entry):
        """Take `entry` out of `widget`'s basket."""
        if widget.basket.remove(entry):
            widget.refreshEntries()
            widget._refreshResults(widget.searchEdit.text())
            return True
        return False

    def resolveNode(self, entry):
        """The live node of `entry` in this view, or None when it is not shown.

        Scanned from `signalsList`, the same list the search answers from:
        a node that is not there -- its occurrence unloaded, or the tree
        rebuilt -- is not a node a gesture can act on.
        """
        for node in self.view.signalsList:
            if node.getPath() == entry.path \
                    and node.getOccurrence() == entry.occurrence:
                return node
        return None

    def displayOf(self, entry):
        """The row text of `entry`: its parametrized path, or its path."""
        node = self.resolveNode(entry)
        if node is not None:
            parametrized = node.getParametrizedDataPath()
            if parametrized:
                return parametrized
        return '%s (occurrence %s)' % (entry.path, entry.occurrence)

    # --------------------------------------------------------------- session

    def basketData(self):
        """[(name, [QVizBasketEntry])] for every basket, in the order held."""
        return [(widget.basket.name, list(widget.basket.entries))
                for widget in self._baskets]

    def restoreBaskets(self, data):
        """Put the baskets of a session file back, after the loads.

        Each entry is resolved against the view as it stands: a node the
        file names but the case does not hold -- a quantity missing under
        another data dictionary -- is said by name and skipped, while the
        basket itself is kept, so a session with one missing node does not
        lose the rest of the list. Answers how many baskets came back.
        """
        restored = 0
        for name, entries in data:
            widget = self.createBasket(name)
            for entry in entries:
                if self.resolveNode(entry) is None:
                    logging.getLogger(self.view.uri).warning(
                        'The basket "%s" names "%s" (occurrence %s), which is '
                        'not in the tree of this case: the entry is left out.'
                        % (name, entry.path, entry.occurrence))
                    continue
                widget.basket.add(entry)
            widget.refreshEntries()
            restored += 1
        return restored
