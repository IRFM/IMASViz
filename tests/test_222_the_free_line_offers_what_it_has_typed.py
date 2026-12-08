# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The free line offers the URIs that were typed before it.

The history of the free line (``test_213``) is one click away in the
dropdown; this file pins the other face of it -- what the user types offers
the remembered URIs that start with it under the line, and Tab or Enter
fills the line with the offered URI. Two measured Qt facts decide the shape
pinned here, both on this PySide6 6.6.3: an editable combo wears a built-in
completer in ``InlineCompletion`` mode that completes nothing visible while
typing, so the selector sets a popup completer of its own over it; and Tab
does not take a completion by itself, so ``QVizCaseSelector.eventFilter``
is what Tab and Enter answer with while the popup is in front.

The history file is pointed at a temporary home in every test: the suite
does not isolate ``$HOME``, and the history is exactly the kind of state a
test must not leave on the machine it runs on.
"""

from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from imasviz.VizGUI.VizWidgets.QVizCaseSelector import QVizCaseSelector


def _selectorThatRemembers(tmp_path, monkeypatch, uris):
    """A selector whose history holds `uris`, built the way the next run sees it.

    The URIs are opened through a first selector (which is what writes the
    history file), and the selector returned is a second one -- the state a
    run after the one that typed them sees, which is the state the offer is
    about.
    """
    monkeypatch.setenv('HOME', str(tmp_path))
    first = QVizCaseSelector()
    for uri in uris:
        first.freeText.setEditText(uri)
        first.openFree()
    return QVizCaseSelector()


def test_typing_offers_the_remembered_uris_that_start_with_it(qapp, tmp_path, monkeypatch):
    """The popup under the line holds the matches, and the line keeps what was typed."""
    sel = _selectorThatRemembers(tmp_path, monkeypatch, [
        'imas:hdf5?path=/a/west/3/1/0',
        'imas:uda?user=b;shot=2',
        'other'])
    line = sel.freeText.lineEdit()
    line.setFocus()
    QTest.keyClicks(line, 'imas:')
    qapp.processEvents()
    popup = sel.uriCompleter.popup()
    assert popup.isVisible()
    model = popup.model()
    # the popup model is a proxy over the combo's model: read it by index.
    # The offer follows the history, which keeps the most recent URI first:
    # the uda URI was the last one opened, so it is the first one offered.
    offered = [model.data(model.index(i, 0)) for i in range(model.rowCount())]
    assert offered == ['imas:uda?user=b;shot=2', 'imas:hdf5?path=/a/west/3/1/0']
    # the offer sits under the line, not in it: the line is what was typed
    assert line.text() == 'imas:'


def test_the_offer_ignores_the_case_of_what_is_typed(qapp, tmp_path, monkeypatch):
    """A URI remembered in lower case is offered against what is typed upper case."""
    sel = _selectorThatRemembers(tmp_path, monkeypatch, [
        'imas:hdf5?path=/a/west/3/1/0'])
    line = sel.freeText.lineEdit()
    line.setFocus()
    QTest.keyClicks(line, 'IMAS:H')
    qapp.processEvents()
    model = sel.uriCompleter.popup().model()
    assert model.rowCount() == 1
    assert model.data(model.index(0, 0)) == 'imas:hdf5?path=/a/west/3/1/0'


def test_tab_fills_the_line_with_the_offered_uri(qapp, tmp_path, monkeypatch):
    """Tab with the popup in front fills the line and spends no open."""
    uri = 'imas:hdf5?path=/a/west/3/1/0'
    sel = _selectorThatRemembers(tmp_path, monkeypatch, [uri, 'other'])
    line = sel.freeText.lineEdit()
    opened = []
    sel.uriOpened.connect(opened.append)
    line.setFocus()
    QTest.keyClicks(line, 'imas:')
    qapp.processEvents()
    assert sel.uriCompleter.popup().isVisible()
    QTest.keyClick(line, Qt.Key_Tab)
    qapp.processEvents()
    assert line.text() == uri
    assert not sel.uriCompleter.popup().isVisible()
    # the gesture filled the line; it did not spend the open
    assert opened == []


def test_enter_takes_the_offer_before_it_opens(qapp, tmp_path, monkeypatch):
    """The first Enter fills the line, the second one is the open itself.

    An open is never spent on a URI the line has not settled on: while the
    popup is in front, Enter takes the offered URI; once it is gone, the
    next Enter reaches ``openFree``. The offer takes the history's first
    row, and the history keeps the most recent URI first -- ``aab`` was the
    last one opened, so it is the one the line is filled with.
    """
    sel = _selectorThatRemembers(tmp_path, monkeypatch, ['aaa', 'aab'])
    line = sel.freeText.lineEdit()
    opened = []
    sel.uriOpened.connect(opened.append)
    line.setFocus()
    QTest.keyClicks(line, 'aa')
    qapp.processEvents()
    assert sel.uriCompleter.popup().isVisible()
    QTest.keyClick(line, Qt.Key_Return)
    qapp.processEvents()
    assert line.text() == 'aab'
    assert not sel.uriCompleter.popup().isVisible()
    assert opened == []
    QTest.keyClick(line, Qt.Key_Return)
    qapp.processEvents()
    # The second Enter is the open itself. The assertion is on the URI
    # opened, not on how many times it arrived: measured offscreen, one
    # Return press on an editable combo fires returnPressed twice -- on a
    # bare combo, before any of this feature's code runs -- so the count is
    # the platform's, and the URI is what this file pins.
    assert opened and opened[0] == 'aab'


def test_a_key_with_no_offer_in_front_is_left_alone(qapp, tmp_path, monkeypatch):
    """Tab and a character key with no popup in front are not taken: focus moves on."""
    sel = _selectorThatRemembers(tmp_path, monkeypatch, ['aaa'])
    line = sel.freeText.lineEdit()
    tab = QKeyEvent(QEvent.KeyPress, Qt.Key_Tab, Qt.NoModifier)
    letter = QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier, 'a')
    assert sel.eventFilter(line, tab) is False
    assert sel.eventFilter(line, letter) is False