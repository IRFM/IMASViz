# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The start window opens on the free entry, and the free line remembers.

The mode switch used to open on *Local shots (list)*; it now opens on *Free
entry (URI)* -- the URI is the thing the selection is, and a run starts on the
presentation that names it. And the free line is an editable combo: the ten
most recent URIs opened through it are kept under
:file:`~/.imasviz/free_uri_history` (runtime state, beside the preferences,
never in the repository), most recent first, offered in the dropdown, and a
URI already remembered moves to the front instead of being written twice.

The history file is pointed at a temporary home in every test that opens
through the free line: the suite does not isolate ``$HOME``, and the history
is exactly the kind of state a test must not leave on the machine it runs on.
"""

import logging

from PySide6.QtWidgets import QWidget

from imasviz.VizGUI.QtVIZ_GUI import GUIFrame
from imasviz.VizGUI.VizWidgets.QVizCaseSelector import QVizCaseSelector


class PanelStandIn(QWidget):
    """The three things `_buildCasePanel` asks of its owner, and nothing else.

    Building the real `GUIFrame` would build the whole start window -- the
    menu controller, the database browser, the refresh of the local list --
    to reach one method that lays the mode switch and the two presentations
    out. The mode switch is what this file pins, and the switch is three
    widgets and one index.
    """

    # `onModeChanged` is a method of the frame; the stand-in wears it so the
    # panel can hand the switch back to the frame's own answer.
    onModeChanged = GUIFrame.onModeChanged

    def __init__(self):
        super(PanelStandIn, self).__init__()
        self.uriPanel = QVizCaseSelector()
        self.legacyPanel = QWidget()
        self.tabs = []

    def addTab(self, widget, label):
        self.tabs.append((widget, label))


def _historyFile(tmp_path):
    return tmp_path / '.imasviz' / 'free_uri_history'


def test_the_panel_opens_in_the_free_entry_mode(qapp):
    """The mode the start window shows is the free entry, at its own index.

    Not merely the combo's current text: the presentation the mode answers
    must be the free one -- the free line in front, the list and its controls
    gone -- or the default would be a word on a box over a panel still showing
    the list.
    """
    frame = PanelStandIn()
    GUIFrame._buildCasePanel(frame)
    assert frame.modeCombo.currentIndex() == 1
    assert frame.modeCombo.currentText() == 'Free entry (URI)'
    assert frame.uriPanel.freeText.isHidden() is False
    assert frame.uriPanel.listView.isHidden() is True
    assert frame.uriPanel.viewBox.isHidden() is True


def test_an_opened_uri_is_remembered(qapp, tmp_path, monkeypatch):
    """Opening through the free line writes the URI to the history file."""
    monkeypatch.setenv('HOME', str(tmp_path))
    sel = QVizCaseSelector()
    emitted = []
    sel.uriOpened.connect(lambda u: emitted.append(u))
    uri = 'imas:uda?user=g2lfleur;database=JT60SA;shot=957;run=0'
    sel.freeText.setEditText(uri)
    sel.openFree()
    assert emitted == [uri]
    assert _historyFile(tmp_path).read_text().splitlines() == [uri]


def test_the_history_holds_ten_uris_most_recent_first(qapp, tmp_path, monkeypatch):
    """The twelfth open does not grow the file: the list caps at ten, newest first."""
    monkeypatch.setenv('HOME', str(tmp_path))
    sel = QVizCaseSelector()
    for i in range(12):
        sel.freeText.setEditText('imas:hdf5?path=/x/west/3/%d/0' % i)
        sel.openFree()
    lines = _historyFile(tmp_path).read_text().splitlines()
    assert len(lines) == QVizCaseSelector.FREE_URI_HISTORY == 10
    assert lines[0] == 'imas:hdf5?path=/x/west/3/11/0'
    assert lines[-1] == 'imas:hdf5?path=/x/west/3/2/0'


def test_a_uri_already_remembered_moves_to_the_front(qapp, tmp_path, monkeypatch):
    """A re-opened URI is moved, not written twice."""
    monkeypatch.setenv('HOME', str(tmp_path))
    sel = QVizCaseSelector()
    for uri in ('aaa', 'bbb', 'ccc'):
        sel.freeText.setEditText(uri)
        sel.openFree()
    sel.freeText.setEditText('aaa')
    sel.openFree()
    # The re-opened URI is at the front, the others keep their order behind it.
    assert _historyFile(tmp_path).read_text().splitlines() == \
        ['aaa', 'ccc', 'bbb']


def test_a_new_selector_offers_the_history_in_its_dropdown(qapp, tmp_path, monkeypatch):
    """The next run sees the URIs of this one, and the line itself starts empty."""
    monkeypatch.setenv('HOME', str(tmp_path))
    first = QVizCaseSelector()
    for uri in ('one', 'two'):
        first.freeText.setEditText(uri)
        first.openFree()
    second = QVizCaseSelector()
    items = [second.freeText.itemText(i)
             for i in range(second.freeText.count())]
    assert items == ['two', 'one']
    # The dropdown holds the history; the line is not pre-filled with a URI
    # the user did not type in this run.
    assert second.freeText.lineEdit().text() == ''


def test_an_empty_free_line_is_refused_and_remembered(qapp, tmp_path, monkeypatch, caplog):
    """A refusal is not a use: nothing is remembered from a line that named no URI."""
    monkeypatch.setenv('HOME', str(tmp_path))
    sel = QVizCaseSelector()
    emitted = []
    sel.uriOpened.connect(lambda u: emitted.append(u))
    with caplog.at_level(logging.ERROR, logger='logPanel'):
        sel.openFree()
    assert emitted == []
    assert 'No URI' in caplog.text
    assert not _historyFile(tmp_path).exists()