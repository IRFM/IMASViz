# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Baskets of nodes: a shortlist that lives in the tree of one shot view.

A basket is a named list of nodes the user picked by searching the tree. Its
root is a top-level item of the same `QTreeWidget` as the IDS roots, anchored
just below the `DTVRoot` -- comparable to the root of the IDS tree, but not a
child of it: the basket is a list, not a branch of the case. Each entry is a
`QVizTreeNode` child of that root, built on a copy of the real node's
`infoDict`, so it carries the same identity as the node it stands for. A
gesture on an entry resolves it against `view.signalsList` at the moment it
is made, so a redraw of the tree does not strand it.

The search answers from `view.signalsList` -- the leaves of the occurrences
loaded in this view, and nothing else: no load is triggered to find a node,
and a folder or an array of structures is not a leaf to put in a basket.
Matching is a case-insensitive substring over the path and the parametrized
data path, and the matches already in the basket are taken out of the
results so a node is not added twice.

A basket is created and named from the shot view's *Actions* menu, and
renamed or removed from the right-click menu of its root. A left click on an
entry selects the entry and shows the documentation and the preview of the
node it stands for; a right click offers the same menu the node itself
offers, plus *Remove from basket*. Baskets are part of the session: the save
asks `basketData(view)` and the restore replays `restoreBaskets(view, ...)`
once the case's occurrences are loaded.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout,
                               QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMenu, QVBoxLayout)

from imasviz.VizGUI.VizTreeView.QVizTreeNode import QVizTreeNode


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
    """The record of one basket: a name, its entries, and its root item.

    `root` is the top-level `QVizTreeNode` of the view the basket belongs
    to. The entries are held in the order the user took them in, and each
    one has a clone item under `root`.
    """

    def __init__(self, name):
        self.name = name
        self.entries = []
        self.root = None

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


# ------------------------------------------------------------------- resolving

def resolveNode(view, entry):
    """The live node of `entry` in this view, or None when it is not shown.

    Scanned from `signalsList`, the same list the search answers from: a
    node that is not there -- its occurrence unloaded, or the tree
    rebuilt -- is not a node a gesture can act on.
    """
    for node in view.signalsList:
        if node.getPath() == entry.path \
                and node.getOccurrence() == entry.occurrence:
            return node
    return None


def basketForRoot(view, root):
    """The basket whose root is `root`, or None."""
    for basket in getattr(view, 'baskets', ()):
        if basket.root is root:
            return basket
    return None


def matchNodes(nodes, text, exclude=()):
    """The nodes of `nodes` whose path or parametrized path contains `text`.

    Case-insensitive, over the path and the parametrized data path -- the
    two spellings a user types. Nodes whose entry is in `exclude` are
    taken out: adding one again is refused, so offering it is a promise
    that breaks. A blank text matches nothing.
    """
    text = text.strip().lower()
    if not text:
        return []
    matched = []
    for node in nodes:
        entry = QVizBasketEntry(node.getPath(), node.getOccurrence())
        if entry in exclude:
            continue
        path = node.getPath() or ''
        parametrized = node.getParametrizedDataPath() or ''
        if text in path.lower() or text in parametrized.lower():
            matched.append(node)
    return matched


# ------------------------------------------------------------------- lifecycle

def createBasket(view, name):
    """One basket named `name`, anchored just below the `DTVRoot`.

    The root is a top-level item of the view's own tree, inserted after
    the `DTVRoot` and after the roots of the baskets already made, in
    creation order. Its `dataTreeView` is set explicitly, as the
    `DTVRoot`'s is: a top-level item has no parent to walk up to.
    """
    if not hasattr(view, 'baskets'):
        view.baskets = []
    root = QVizTreeNode(view, [name])
    root.dataTreeView = view
    root.setExpanded(True)
    basket = QVizBasket(name)
    basket.root = root
    root.basketRecord = basket
    # The constructor already hung the root at the end of the top level;
    # take it back and put it where it belongs: just below the DTVRoot
    # and after the roots of the baskets already made.
    index = view.indexOfTopLevelItem(root)
    if index >= 0:
        view.takeTopLevelItem(index)
    view.insertTopLevelItem(1 + len(view.baskets), root)
    view.baskets.append(basket)
    return basket


def removeBasket(view, basket):
    """Take a basket down: its record, and its root with its entries."""
    if basket in view.baskets:
        view.baskets.remove(basket)
    index = view.indexOfTopLevelItem(basket.root)
    if index >= 0:
        view.takeTopLevelItem(index)


def renameBasket(view, basket):
    """Ask for a new name, and keep the old one when the ask fails."""
    dialog = QVizBasketNameDialog(basket.name, view)
    while dialog.exec() == QDialog.Accepted:
        name = dialog.name()
        if not name:
            dialog.setStatus('A basket name must not be blank.')
            continue
        basket.name = name
        basket.root.setText(0, name)
        return basket
    return None


# ------------------------------------------------------------------- entries

def addEntry(view, basket, entry):
    """Take `entry` into `basket`, drawing its clone under the root.

    The clone is a `QVizTreeNode` built on a copy of the real node's
    `infoDict`, so it answers for the same identity -- path, occurrence,
    name -- and carries `basketEntry`, the identity to resolve back to the
    live node at gesture time. A node the view does not show, or one the
    basket already holds, is refused by name in the log of the case.
    """
    if entry in basket.entries:
        logging.getLogger(view.uri).warning(
            'The node "%s" (occurrence %s) is already in the basket "%s".'
            % (entry.path, entry.occurrence, basket.name))
        return False
    node = resolveNode(view, entry)
    if node is None:
        logging.getLogger(view.uri).warning(
            'The node "%s" (occurrence %s) is not in the tree: that '
            'occurrence is not loaded.'
            % (entry.path, entry.occurrence))
        return False
    display = node.getParametrizedDataPath() or node.getPath()
    clone = QVizTreeNode(basket.root, [display], node.getInfoDict().copy())
    # The three-argument form carries the infoDict only; the walk's
    # attributes (the parametrized path, the coordinates, the AOS
    # parameters) are what make the clone answer like the node it
    # stands for, so they are copied over -- copied, not shared, so
    # a gesture on one never moves the other.
    clone.parametrizedPath = node.parametrizedPath
    clone.itime_index = node.itime_index
    clone.aos_parents_count = node.aos_parents_count
    clone.parameters_values = dict(node.parameters_values)
    clone.parameters_max_values = dict(node.parameters_max_values)
    clone.coordinates = list(node.coordinates)
    clone.coordinates_explicitly_time_dependent = \
        dict(node.coordinates_explicitly_time_dependent)
    clone.default_coordinates = dict(node.default_coordinates)
    clone.coordinate_alternatives = dict(node.coordinate_alternatives)
    clone.dataTreeView = view
    clone.idsRef = node.idsRef
    clone.basketEntry = entry
    clone.basketRoot = basket.root
    basket.entries.append(entry)
    refreshBasketStyles(view)
    return True


def removeEntry(view, basket, entry):
    """Take `entry` out of `basket`, and its clone out of the tree."""
    if not basket.remove(entry):
        return False
    for index in range(basket.root.childCount()):
        child = basket.root.child(index)
        if getattr(child, 'basketEntry', None) == entry:
            basket.root.takeChild(index)
            break
    refreshBasketStyles(view)
    return True


def refreshBasketStyles(view):
    """Colour every clone the way the node it stands for is coloured.

    The selection is the only record (`selectedSignalsDict`), the same
    answer the tree's own styling asks, so a clone and its node never
    disagree about whether the quantity is selected. A clone whose node
    is not shown wears the no-data colour: the entry stays, it is just
    not a node a gesture can act on.
    """
    for basket in getattr(view, 'baskets', ()):
        for child in [basket.root.child(i)
                      for i in range(basket.root.childCount())]:
            entry = getattr(child, 'basketEntry', None)
            if entry is None:
                continue
            node = resolveNode(view, entry)
            if node is None:
                child.setStyleForWhenNotContainingData()
            elif view.dataSource.dataKey(node) in view.selectedSignalsDict:
                child.setStyleWhenSelected()
            else:
                child.setStyleWhenContainingData()


# ------------------------------------------------------------------- session

def basketData(view):
    """[(name, [QVizBasketEntry])] for every basket, in the order held."""
    return [(basket.name, list(basket.entries))
            for basket in getattr(view, 'baskets', ())]


def restoreBaskets(view, data):
    """Put the baskets of a session file back, after the loads.

    Each entry is resolved against the view as it stands: a node the file
    names but the case does not hold -- a quantity missing under another
    data dictionary -- is said by name and skipped, while the basket
    itself is kept, so a session with one missing node does not lose the
    rest of the list. Answers how many baskets came back.
    """
    restored = 0
    for name, entries in data:
        basket = createBasket(view, name)
        for entry in entries:
            if resolveNode(view, entry) is None:
                logging.getLogger(view.uri).warning(
                    'The basket "%s" names "%s" (occurrence %s), which is '
                    'not in the tree of this case: the entry is left out.'
                    % (name, entry.path, entry.occurrence))
                continue
            addEntry(view, basket, entry)
        refreshBasketStyles(view)
        restored += 1
    return restored


# ------------------------------------------------------------------- gestures

def entryContextMenu(view, item, pos):
    """The right-click menu of a basket entry: the node's own, plus a way out.

    The real node is resolved first, and the menu is built from it by
    `QVizHandleRightClick` itself -- the same gate, the same
    `buildContextMenu`, the same plot commands a right click on the node
    in the tree offers. The only line added is *Remove from basket*,
    appended by the `onMenuBuilt` callback before the menu is shown. A
    node the view does not show is said by name in the log of the case.
    """
    entry = item.basketEntry
    node = resolveNode(view, entry)
    if node is None:
        logging.getLogger(view.uri).warning(
            'The basket entry "%s" (occurrence %s) is not in the tree: '
            'that occurrence is not loaded.'
            % (entry.path, entry.occurrence))
        return
    basket = basketForRoot(view, item.basketRoot)
    if basket is None:
        return

    def appendRemove(menu):
        menu.addSeparator()
        action = QAction('Remove from basket', menu)
        action.triggered.connect(
            lambda checked=False: removeEntry(view, basket, entry))
        menu.addAction(action)

    from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizHandleRightClick \
        import QVizHandleRightClick
    QVizHandleRightClick().execute(node, view, onMenuBuilt=appendRemove)


def rootContextMenu(view, root, pos):
    """The right-click menu of a basket root: add, rename, remove."""
    basket = basketForRoot(view, root)
    if basket is None:
        return
    menu = QMenu(view)
    action = QAction('Add node…', menu)
    action.triggered.connect(
        lambda checked=False: QVizBasketSearchDialog(view, basket, view).exec())
    menu.addAction(action)
    action = QAction('Rename…', menu)
    action.triggered.connect(
        lambda checked=False: renameBasket(view, basket))
    menu.addAction(action)
    action = QAction('Remove basket', menu)
    action.triggered.connect(
        lambda checked=False: removeBasket(view, basket))
    menu.addAction(action)
    menu.exec(view.viewport().mapToGlobal(pos))


# ------------------------------------------------------------------- dialogs

class QVizBasketNameDialog(QDialog):
    """One name for a basket, prefilled with the name it stands under.

    A blank name is refused at the caller: the dialog stays open, with
    the refusal said under the field, rather than closing over a name
    that was not taken.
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


class QVizBasketSearchDialog(QDialog):
    """Search the loaded occurrences by name, and take matches into a basket.

    The results answer on every keystroke from `view.signalsList` -- the
    leaves of the occurrences loaded in this view, and nothing else -- and
    nodes already in the basket are taken out of them. Double-clicking a
    match, or pressing Enter, takes it in and keeps the dialog open for
    the next one.
    """

    def __init__(self, view, basket, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Add node to basket "%s"' % basket.name)
        # A path is the text being searched, so the dialog opens wide
        # enough to show it, and stays resizable from there.
        self.setMinimumSize(480, 0)
        self.view = view
        self.basket = basket

        layout = QVBoxLayout(self)
        self.searchEdit = QLineEdit(self)
        self.searchEdit.setPlaceholderText('Search nodes…')
        self.searchEdit.textChanged.connect(self.refreshResults)
        layout.addWidget(self.searchEdit)
        self.results = QListWidget(self)
        self.results.itemActivated.connect(self.addFromResults)
        layout.addWidget(self.results, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.refreshResults('')

    def refreshResults(self, text):
        """The matches for `text`, refreshed on every keystroke."""
        self.results.clear()
        for node in matchNodes(self.view.signalsList, text,
                               exclude=self.basket.entries):
            item = QListWidgetItem(
                node.getParametrizedDataPath() or node.getPath(),
                self.results)
            item.setData(Qt.UserRole, QVizBasketEntry(
                node.getPath(), node.getOccurrence()))

    def addFromResults(self, item):
        entry = item.data(Qt.UserRole)
        if entry is not None and addEntry(self.view, self.basket, entry):
            self.refreshResults(self.searchEdit.text())
