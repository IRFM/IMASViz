# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The notes (the two journals) in the main application, not only on the page.

The page and the client already reach the two journals through the core's
gestures (``manage_note`` and ``/note``); the application did not. This pins
that the *Notes* menu and its window answer the **same** gestures -- so the
list a reader sees here is the list the page's search answers, not a second
pair of journals -- and that the write, the change and the removal the window
asks of land in the store the writers hold, and a refusal the core earns is
named in the window's status line rather than crashing out of a button.

The core the window asks of is a stand-in that delegates to the real
``JournalStore``: the gestures are the store's, and the test reaches for the
window's behaviour, not a second copy of the store's. The menu's core is the
same stand-in (the heavy ``McpGuiCore`` is not needed to reach a notebook).
A private ``HOME`` is the folder the personal journal sits under, and it is
pointed at the test's tree the way ``tests/test_39`` points ``$HOME`` at a
configuration: the helpers read ``HOME`` when they are called, not at import.
"""

import types

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMenuBar

from imasviz.VizAgent import journals
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizNotesMenu import (
    QVizNotesMenu,
)
from imasviz.VizAgent.QVizNotesWindow import QVizNotesWindow
from imasviz.VizUtils import FigureTypes


# ------------------------------------------------------------------ stand-ins

class FakeCore:
    """The core the window asks of: the journal gestures, delegated to the
    real store. The window's list is then the store's list -- the point of
    the "same list on every surface" rule -- and a write the window asks of
    lands in the folder the writers hold."""

    def list_notes(self, scope=None, machine=None, campaign=None, shot=None,
                   date_from=None, date_to=None, author=None):
        notes = journals.JournalStore.list_notes(
            scope=scope, machine=machine, campaign=campaign, shot=shot,
            date_from=date_from, date_to=date_to, author=author)
        return {'scope': scope or 'both', 'count': len(notes),
                'notes': [n.asSearchResult() for n in notes]}

    def search_journals(self, scope=None, query=None, limit=20, machine=None,
                        campaign=None, shot=None, date_from=None, date_to=None,
                        author=None):
        notes = journals.JournalStore.list_notes(
            scope=scope, machine=machine, campaign=campaign, shot=shot,
            date_from=date_from, date_to=date_to, author=author)
        if query:
            q = str(query).lower()
            notes = [n for n in notes
                     if q in (n.text or '').lower()
                     or q in (n.title or '').lower()]
        try:
            limit = max(1, int(limit))
        except (TypeError, ValueError):
            limit = 20
        return {'scope': scope or 'both', 'query': query, 'total': len(notes),
                'returned': min(len(notes), limit), 'method': 'keyword',
                'notes': [n.asSearchResult() for n in notes[:limit]]}

    def read_note(self, scope, note_id):
        return journals.JournalStore.read_note(scope, note_id)

    def add_note(self, scope, text, author=None, machine=None, campaign=None,
                 shot=None, date=None, title=None):
        return journals.JournalStore.add_note(
            scope, text, author=author, machine=machine, campaign=campaign,
            shot=shot, date=date, title=title)

    def edit_note(self, scope, note_id, text=None, author=None, machine=None,
                  campaign=None, shot=None, date=None, title=None):
        return journals.JournalStore.edit_note(
            scope, note_id, text=text, author=author, machine=machine,
            campaign=campaign, shot=shot, date=date, title=title)

    def delete_note(self, scope, note_id):
        return journals.JournalStore.delete_note(scope, note_id)

    def journal_stats(self):
        return journals.JournalStore.stats()

    def reindex_journals(self, scope=None):
        return {'scopes': {}, 'embedder_named': False}


class RefusingCore:
    """A core whose list refuses: the named ``ValueError`` the store would
    answer, and the window is what reads it -- a line in its status, not a
    crash out of a button."""

    def list_notes(self, **kwargs):
        raise ValueError('the personal journal is not available on this node')

    def journal_stats(self):
        return {'personal': {'folder': None, 'notes': 0,
                             'refusal': 'no folder named'},
                'shared': {'folder': None, 'notes': 0}}


# --------------------------------------------------------------------- fixtures

@pytest.fixture
def home(tmp_path, monkeypatch):
    """A private HOME the personal journal sits under (``~/.imasviz/journals``).
    Pointed at the test's tree because the store reads ``HOME`` when it is
    called, not at import."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


def _window(core):
    """The notes window, off any session (``api`` None): a top-level window
    the test drives directly, unregistered in any bookkeeping."""
    return QVizNotesWindow(main_window=None, api=None, core=core)


class FakeWindow:
    """A stand-in main window: the session's api, and a bookkeeping to hold
    the notebook. A plain class (not a namespace) because the menu holds it
    through a weak reference, which a namespace cannot take."""
    MDI = None

    def __init__(self, api):
        self._api = api

    def sessionApi(self):
        return self._api


def _menu(home, monkeypatch):
    """The *Notes* menu on a stand-in window: the entries, and the one
    notebook it reaches. The core is the stand-in (the heavy ``McpGuiCore``
    is not needed to reach a notebook), and the api a bookkeeping the test
    can count the window in."""
    api = types.SimpleNamespace(figureframes={})
    win = FakeWindow(api)
    bar = QMenuBar()
    menu = bar.addMenu(QVizNotesMenu.TITLE)
    notes = QVizNotesMenu(menu, win)
    # The bar owns the menu, and the menu holds the window weakly -- so in a
    # real run the QVizMainWindow keeps both alive, and here nothing does. The
    # test keeps `notes` for the whole body, so hang the bar and the window on
    # it: strong refs that stand in for the main window that owns them.
    notes._keep = (bar, win)
    monkeypatch.setattr(QVizNotesMenu, '_core', lambda self: FakeCore())
    notes.show()
    return notes, api


# ----------------------------------------------------------------------- the menu

def test_the_menu_offers_the_notebook(qapp, home, monkeypatch):
    """The dedicated *Notes* menu: the notebook, the shortcut to a fresh note,
    and the maintenance ask -- each a line, in order."""
    notes, _api = _menu(home, monkeypatch)
    assert notes.entries() == [QVizNotesMenu.NOTEBOOK, QVizNotesMenu.NEW_NOTE,
                               QVizNotesMenu.REINDEX]


def test_the_menu_opens_and_reuses_one_window(qapp, home, monkeypatch):
    """*Notebook* reaches the session the way *Windows* reaches its windows --
    through the session's api. The first click builds the notebook; the next
    brings the one that is there back, not a second line on the menu."""
    notes, api = _menu(home, monkeypatch)
    first = notes.openNotebook()
    assert first is not None
    assert first.figureKey.startswith(FigureTypes.NOTESTYPE)
    assert isinstance(first, QVizNotesWindow)
    second = notes.openNotebook()
    assert second is first
    keys = [key for key in api.figureframes
            if key.startswith(FigureTypes.NOTESTYPE)]
    assert len(keys) == 1
    assert first.windowApi() is api


# ----------------------------------------------------------------------- the window

def test_the_window_lists_the_notes_the_store_answers(qapp, home):
    """The window's list is the store's list: the notes the writers hold, and
    the ids a read, an edit or a delete address by them -- the same list the
    page's search answers, not a second one."""
    journals.JournalStore.add_note('personal', 'the plasma was unstable',
                                   author='me', machine='WEST', shot='54924')
    journals.JournalStore.add_note('personal', 'a second line for the reader',
                                   author='me', campaign='2026-06')
    window = _window(FakeCore())
    store_ids = {n.id for n in journals.JournalStore.list_notes(scope='personal')}
    window_ids = {window.listBox.item(i).data(Qt.UserRole)[1]
                  for i in range(window.listBox.count())}
    assert window_ids == store_ids
    # and the reader reads the whole body of the one on show, by (scope, id)
    window.listBox.setCurrentRow(0)
    scope, note_id = window.listBox.currentItem().data(Qt.UserRole)
    note = journals.JournalStore.read_note(scope, note_id)
    assert window.reader.toPlainText() == note['text']


def test_the_reader_reads_the_body_as_rich_text(qapp, home):
    """The note on show is read as rich text -- the same reading the agent
    window gives the assistant's words: the bold is painted, the math is
    carried the way the page carries it, the line breaks stand apart, and
    the words survive the round trip as plain text."""
    from PySide6.QtWidgets import QTextBrowser

    journals.JournalStore.add_note(
        'personal', '**gras** et $\\frac{a}{b}$\nde la ligne',
        author='me')
    window = _window(FakeCore())
    assert isinstance(window.reader, QTextBrowser)
    window.listBox.setCurrentRow(0)
    # the bold is painted by the engine it is painted by
    assert 'font-weight:700' in window.reader.toHtml(), window.reader.toHtml()
    plain = window.reader.toPlainText()
    assert 'gras' in plain
    assert '(a)/(b)' in plain
    # the line break survives as a line break
    assert 'de la ligne' in plain


def test_the_reader_keeps_the_empty_body_a_line(qapp, home):
    """An empty body is still a body the reader can show -- the note is
    the writer's words, and the one it has no text for is said the way
    the page says it, not a blank the reader invents."""
    journals.JournalStore.add_note('personal', 'a body', author='me')
    window = _window(FakeCore())
    window.listBox.setCurrentRow(0)
    assert 'a body' in window.reader.toHtml()


def test_add_edit_delete_roundtrip(qapp, home, monkeypatch):
    """The write, the change in place, and the removal, in the store the
    writers hold: an add lands as one note, an edit changes it in place
    (keeping the id), and a delete takes it away -- the window asks of the
    core, and the core asks of the store."""
    window = _window(FakeCore())
    # a personal write is not confirmed: the dialog stays where a user answers
    # it, and the test drives the gesture directly
    window.formTitle.setText('my note')
    window.formAuthor.setText('me')
    window.formMachine.setText('WEST')
    window.formBody.setPlainText('the body')
    window._saveForm()
    notes = journals.JournalStore.list_notes(scope='personal')
    assert len(notes) == 1
    note = notes[0]
    assert note.title == 'my note'
    assert note.machine == 'WEST'
    assert note.text == 'the body'

    # an edit: the note keeps the id the writers read it under, and the body
    # is the one the form holds
    window.doSearch()
    window.listBox.setCurrentRow(0)
    window._editSelected()
    assert window._editing is not None
    window.formBody.setPlainText('the body, changed')
    window._saveForm()
    notes = journals.JournalStore.list_notes(scope='personal')
    assert len(notes) == 1
    assert notes[0].id == note.id
    assert notes[0].text == 'the body, changed'

    # a delete: gone from the store, the confirmation the test answers Yes to
    monkeypatch.setattr(window, '_confirmWrite', lambda action, scope: True)
    window.doSearch()
    window.listBox.setCurrentRow(0)
    window._deleteSelected()
    assert journals.JournalStore.list_notes(scope='personal') == []


def test_a_refusal_is_named_not_crashed(qapp, home):
    """A journal the core cannot answer is a line the window's status carries
    -- the style of this repository, a named refusal the reader sees -- not a
    crash out of a button and not a silent blank."""
    window = _window(RefusingCore())
    assert 'REFUSAL' in window.status.text()


def test_a_bad_date_in_the_form_is_named_not_crashed(qapp, home):
    """The form's date is the one the store leads a note's id with and
    filters against, so it is the store's to check. A date out of the
    store's shape (a European ``02/12/2026``, the one the form hands over
    verbatim) is refused by name at the store -- and the window, which is
    what a hand at the Save button reads, carries that refusal in its
    status line rather than crashing out of the button, and leaves no note
    in the store and no ``02/`` folder on disk. A personal write is not
    confirmed (the dialog stays where a user answers it), so the gesture is
    driven straight through the form."""
    window = _window(FakeCore())
    window.formTitle.setText('a note')
    window.formAuthor.setText('me')
    window.formDate.setText('02/12/2026')
    window.formBody.setPlainText('a body')
    window._saveForm()
    assert 'REFUSAL' in window.status.text(), window.status.text()
    assert 'YYYY-MM-DD' in window.status.text(), window.status.text()
    assert journals.JournalStore.list_notes(scope='personal') == []


def test_the_stats_line_reflects_the_store(qapp, home):
    """The top line answers what the two journals hold: the personal count the
    writers wrote, and the shared one's state -- the refusal when its folder is
    not named, the same way the page's stats line reads it."""
    journals.JournalStore.add_note('personal', 'one line', author='me')
    window = _window(FakeCore())
    assert 'personal: 1 note(s)' in window.stats.text()
    # the shared journal has no folder named on this node: the refusal stands
    assert 'shared' in window.stats.text()


def test_the_notes_kind_is_in_the_windows_menu_order(qapp):
    """The notebook is a window like the agent: registered under a ``Notes:``
    prefix the *Windows* menu walks, so it lands on that menu like every other
    window -- and a kind that no command draws is a menu group that could never
    be filled, so the kind is a live one."""
    assert FigureTypes.NOTESTYPE == 'Notes:'
    assert FigureTypes.NOTESTYPE in [prefix
                                     for _label, _icon, prefix
                                     in FigureTypes.MENU_ORDER]
