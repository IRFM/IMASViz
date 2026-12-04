# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The two journals (the notes, personal and shared) as a window.

The journals themselves are disk and the gestures of the core
(``VizAgent/journals.py`` and the ``*_note`` methods of ``McpGuiCore``); this
module is only the shape they wear in the application, exactly as
``QVizPromptManager`` is the shape the prompt folders wear. Everything it
shows and writes goes through the core, so the panel, the page and the client
read and write the same two journals -- a journal that only the Qt surface
could edit is a second journal, and the same list is the one a search of the
page answers.

The gestures it asks, in the order the window wears them:

* ``journal_stats``   -- what the two journals hold on this node (the top
  line, the state of the shared folder, a refusal when it is not named);
* ``list_notes``      -- the notes that name the filters, newest first;
* ``search_journals`` -- the same filters, ranked by the query (the one the
  search box holds a word in, the way the page's ``manage_note`` dispatches);
* ``read_note``       -- the whole body of one, by the id a list or a search
  names;
* ``add_note`` / ``edit_note`` / ``delete_note`` -- the write, the change in
  place, the removal;
* ``reindex_journals`` -- the journals in step with their index.

A refusal is the named ``ValueError`` the core answers, shown in the status
line and the log of the session, never a crash and never a silent blank. A
removal is gone, and a write to the shared journal is a line every writer on
the node reads back: both are confirmed before they run, the same caution the
shared-write guard applies to the loop, and a personal write is not one.

The window is non-modal (``show()``) and is its own top level: it is
registered in ``figureframes`` under a ``Notes:`` key the same way the agent
panel is, so the *Windows* menu and its *Delete* sub-menu reach it like any
other window, and the close box is routed through the session's api
(``windowApi``).

The body of the note on show is read as rich text -- bold, italic, code,
links and math, through the same renderer the agent's transcript uses
(``rich.noteToHtml``) -- so a note written in the same shape as an
assistant's answer reads the same on both. The list's snippet stays in the
line's tooltip, which this Qt cannot render rich; the preview the list
holds is the plain words, the note is the rich body.
"""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from imasviz.Viz_API import QVizClosableWindow
from imasviz.VizUtils import FigureTypes, QVizGlobalValues
from imasviz.VizAgent.rich import noteToHtml


class QVizNotesWindow(QVizClosableWindow, QWidget):
    """The two journals in one window: the list, the reader, the write.

    ``api`` is the ``Viz_API`` the session owns -- the one the *Windows* menu
    reads, so this window lands on that menu alongside the agent and the
    figures. ``core`` is the ``McpGuiCore`` the gestures live on -- the one
    that answers a named refusal the page and the client read the same way.
    ``main_window`` is the ``QVizMainWindow``, or ``None`` in the test suite.
    """

    def __init__(self, main_window=None, api=None, core=None):
        QVizClosableWindow.__init__(self)
        # Top-level, like the agent panel (a `QWidget` with no parent): it is a
        # window of the session -- in the *Windows* menu -- and not a child
        # widget of the main window, so `main_window` is a reference for
        # context, not a Qt parent.
        super(QVizClosableWindow, self).__init__()

        self.main_window = main_window
        self.api = api
        self.core = core
        self.scope = 'personal'
        self._selected = None    # (scope, note_id) of the note on show
        self._editing = None     # {'scope', 'id'} while the form edits one

        # The key: the next available Notes: number in the session.
        self.figureKey = self._nextKey(api)

        layout = QVBoxLayout(self)

        # --- the stats line: what the two journals hold on this node ----
        self.stats = QLabel('')
        self.stats.setWordWrap(True)
        self.stats.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.stats)

        # --- the two journals: personal, and shared ----------------------
        scopeRow = QHBoxLayout()
        self._scopeButtons = {}
        for scope in ('personal', 'shared'):
            button = QPushButton(scope)
            button.setCheckable(True)
            button.clicked.connect(lambda checked, s=scope: self._onScope(s))
            self._scopeButtons[scope] = button
            scopeRow.addWidget(button)
        self._scopeButtons['personal'].setChecked(True)
        scopeRow.addStretch(1)
        layout.addLayout(scopeRow)

        # --- the filters, and the search that asks with them -------------
        # Two rows, compact: the query takes the width, the filters are the
        # short named fields, and the search button is the ask. A filter left
        # empty is no filter at all, the rule the core's `list_notes` answers.
        rowA = QHBoxLayout()
        self.queryEdit = QLineEdit()
        self.queryEdit.setPlaceholderText('query (optional)')
        rowA.addWidget(self.queryEdit, 1)
        self.filterMachine = QLineEdit()
        self.filterMachine.setPlaceholderText('machine')
        self.filterMachine.setFixedWidth(90)
        rowA.addWidget(self.filterMachine)
        self.filterCampaign = QLineEdit()
        self.filterCampaign.setPlaceholderText('campaign')
        self.filterCampaign.setFixedWidth(90)
        rowA.addWidget(self.filterCampaign)
        layout.addLayout(rowA)

        rowB = QHBoxLayout()
        self.filterShot = QLineEdit()
        self.filterShot.setPlaceholderText('shot')
        self.filterShot.setFixedWidth(70)
        rowB.addWidget(self.filterShot)
        self.filterDateFrom = QLineEdit()
        self.filterDateFrom.setPlaceholderText('from YYYY-MM-DD')
        self.filterDateFrom.setFixedWidth(120)
        rowB.addWidget(self.filterDateFrom)
        self.filterDateTo = QLineEdit()
        self.filterDateTo.setPlaceholderText('to YYYY-MM-DD')
        self.filterDateTo.setFixedWidth(120)
        rowB.addWidget(self.filterDateTo)
        self.filterAuthor = QLineEdit()
        self.filterAuthor.setPlaceholderText('author')
        self.filterAuthor.setFixedWidth(90)
        rowB.addWidget(self.filterAuthor)
        self.searchButton = QPushButton('Search')
        self.searchButton.clicked.connect(self.doSearch)
        rowB.addWidget(self.searchButton)
        layout.addLayout(rowB)

        # --- the notes: what the filters (and the query) hold ------------
        self.listBox = QListWidget()
        self.listBox.currentItemChanged.connect(self._onPick)
        layout.addWidget(self.listBox, 1)

        # --- the reader: the whole body of the one on show, read as rich ---
        self.reader = QTextBrowser()
        self.reader.setReadOnly(True)
        self.reader.setPlaceholderText('Pick a note in the list to read it.')
        self.reader.setMaximumHeight(120)
        layout.addWidget(self.reader)

        # --- the per-note actions: edit the one on show, take one away ----
        actions = QHBoxLayout()
        self.editButton = QPushButton('Edit selected')
        self.editButton.clicked.connect(self._editSelected)
        actions.addWidget(self.editButton)
        self.deleteButton = QPushButton('Delete selected')
        self.deleteButton.clicked.connect(self._deleteSelected)
        actions.addWidget(self.deleteButton)
        actions.addStretch(1)
        layout.addLayout(actions)

        # --- the write: a new note in the journal on show, or the one -----
        # being edited in place. One form, two modes: the mode is said in the
        # label above it and on the button below it, and is never guessed.
        self.formFrame = QGroupBox('Note')
        formLayout = QVBoxLayout(self.formFrame)
        self.formMode = QLabel('New note')
        formLayout.addWidget(self.formMode)

        fr1 = QHBoxLayout()
        self.formTitle = QLineEdit()
        self.formTitle.setPlaceholderText('title (optional)')
        self.formAuthor = QLineEdit()
        self.formAuthor.setPlaceholderText('author (falls back to your $USER)')
        fr1.addWidget(self.formTitle, 1)
        fr1.addWidget(self.formAuthor, 1)
        formLayout.addLayout(fr1)

        fr2 = QHBoxLayout()
        self.formMachine = QLineEdit()
        self.formMachine.setPlaceholderText('machine / tokamak')
        self.formCampaign = QLineEdit()
        self.formCampaign.setPlaceholderText('campaign')
        self.formShot = QLineEdit()
        self.formShot.setPlaceholderText('shot')
        self.formShot.setFixedWidth(80)
        fr2.addWidget(self.formMachine, 1)
        fr2.addWidget(self.formCampaign, 1)
        fr2.addWidget(self.formShot)
        formLayout.addLayout(fr2)

        self.formDate = QLineEdit()
        self.formDate.setPlaceholderText('date (YYYY-MM-DD)')
        self.formDate.setFixedWidth(160)
        formLayout.addWidget(self.formDate)

        self.formBody = QPlainTextEdit()
        self.formBody.setPlaceholderText('the note (required)')
        self.formBody.setMaximumHeight(120)
        formLayout.addWidget(self.formBody)

        fr3 = QHBoxLayout()
        self.saveButton = QPushButton('Add note')
        self.saveButton.clicked.connect(self._saveForm)
        fr3.addWidget(self.saveButton)
        self.newButton = QPushButton('New note')
        self.newButton.clicked.connect(self._newNote)
        fr3.addWidget(self.newButton)
        fr3.addStretch(1)
        formLayout.addLayout(fr3)
        layout.addWidget(self.formFrame)

        # --- the one that sets the two in step with their index ----------
        reindexRow = QHBoxLayout()
        self.reindexButton = QPushButton('Reindex journals')
        self.reindexButton.clicked.connect(self._reindex)
        reindexRow.addWidget(self.reindexButton)
        reindexRow.addStretch(1)
        layout.addLayout(reindexRow)

        # --- the status line: the answer, or the refusal named ------------
        self.status = QLabel('')
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)

        self.setWindowTitle(
            'Notes — %s' % QVizGlobalValues.IMAS_VIZ_VERSION)
        self.resize(680, 620)

        # Register in the session's figureframes (if the api provides it).
        if self.api is not None:
            self._register(api)
        # The window opens on what the two journals hold: the stats, then the
        # notes the active journal (personal, by default) holds.
        self.refreshStats()
        self.doSearch()

    # ------------------------------------------------------------------ keys

    @staticmethod
    def _nextKey(api):
        """The next available Notes: key in the session."""
        if api is None:
            return 'Notes:1'
        prefix = FigureTypes.NOTESTYPE
        frames = getattr(api, 'figureframes', {}) or {}
        numbers = [int(key[len(prefix):])
                   for key in frames
                   if key.startswith(prefix) and key[len(prefix):].isdigit()]
        next_n = (max(numbers) + 1) if numbers else 1
        return '%s%d' % (prefix, next_n)

    def _register(self, api):
        """Register the window in the session's figureframes."""
        try:
            api.figureframes[self.figureKey] = self
        except AttributeError:
            # The api does not have figureframes (test stand-in); skip.
            pass

    def windowApi(self):
        """The api this window is registered in -- the one that holds the
        close rule."""
        return self.api

    # ------------------------------------------------------------------ ask

    def _ask(self, gesture, **args):
        """One gesture of the core, with its refusal said here rather than
        raising out of a button. A window with no core has no one to ask, and
        says so rather than reading the folders itself: two readers of the
        journals, one of them blind to the session, is how a note would start
        answering a shared folder that is not the one the writers name."""
        if self.core is None:
            raise ValueError(
                'no core carries the journals: this window has no one to '
                'ask for its notes.')
        return getattr(self.core, gesture)(**args)

    def _refused(self, e):
        """The refusal, in the status line and the log of the session -- the
        line the user reads, not a silent blank, and not a crash out of a
        button."""
        self.status.setText('REFUSAL — %s' % e)
        logging.getLogger('logPanel').info('notes: %s' % e)

    # ------------------------------------------------------------------ read

    def _onScope(self, scope):
        """The journal the window shows: personal or shared. Switching it
        re-asks the list (the notes of one journal are not the notes of the
        other) and re-reads the stats."""
        self.scope = scope
        for name, button in self._scopeButtons.items():
            button.setChecked(name == scope)
        self.doSearch()

    def _filters(self):
        """The filters the window holds, as the core takes them: a field
        left empty is absent from the answer, the rule the core's
        ``list_notes`` and ``search_journals`` both answer."""
        out = {}
        for key, edit in (('machine', self.filterMachine),
                          ('campaign', self.filterCampaign),
                          ('shot', self.filterShot),
                          ('date_from', self.filterDateFrom),
                          ('date_to', self.filterDateTo),
                          ('author', self.filterAuthor)):
            value = edit.text().strip()
            if value:
                out[key] = value
        return out

    def doSearch(self):
        """The list, from the journal on show: the filters narrow it, and a
        word in the search box is what ranks it. The page dispatches the same
        way -- a query asks ``search_journals``, no query asks
        ``list_notes`` -- so the list a reader sees here is the list the
        page's search answers, not a second one."""
        query = self.queryEdit.text().strip()
        filters = self._filters()
        try:
            if query:
                answer = self._ask('search_journals', scope=self.scope,
                                   query=query, **filters)
                notes = answer.get('notes') or []
                method = answer.get('method')
            else:
                answer = self._ask('list_notes', scope=self.scope, **filters)
                notes = answer.get('notes') or []
                method = None
        except ValueError as e:
            self._refused(e)
            return
        self._renderList(notes)
        line = '%d note(s) in %s' % (len(notes), self.scope)
        if method:
            line += '  ·  ranked by %s' % method
        self.status.setText(line)
        self.refreshStats()

    def refreshStats(self):
        """The top line, from the core's ``journal_stats``: how many notes the
        two journals hold, and -- the refusal of the shared one, naming the
        folder it is not named at -- the state a write to it would meet."""
        if self.core is None:
            return
        try:
            stats = self._ask('journal_stats')
        except ValueError as e:
            self.stats.setText('REFUSAL — %s' % e)
            return
        parts = []
        for scope in ('personal', 'shared'):
            entry = stats.get(scope) or {}
            if entry.get('refusal'):
                parts.append('%s: %s' % (scope, entry['refusal']))
            else:
                parts.append('%s: %d note(s)' % (scope,
                                                 entry.get('notes', 0)))
        self.stats.setText('   '.join(parts))

    def _renderList(self, notes):
        """The list, in the order the core answers: the fields that name the
        note (the title first, then the machine, the campaign, the shot, the
        date, the author), and the snippet in the line's tooltip. The one a
        list or a search holds is addressed by (scope, id) -- the words a
        read, an edit or a delete take."""
        self.listBox.clear()
        if not notes:
            item = QListWidgetItem(
                'No note matches the filters and the query.')
            item.setFlags(Qt.NoItemFlags)
            self.listBox.addItem(item)
            return
        for note in notes:
            fields = '  ·  '.join(
                str(note[field]) for field in
                ('machine', 'campaign', 'shot', 'date', 'author')
                if note.get(field))
            title = note.get('title') or ''
            if fields and title:
                main = title + '  —  ' + fields
            elif fields:
                main = fields
            else:
                main = title or note.get('scope') or note.get('id') or ''
            item = QListWidgetItem(main)
            item.setToolTip(note.get('snippet') or note.get('text') or '')
            item.setData(Qt.UserRole,
                         (note.get('scope') or self.scope, note.get('id')))
            self.listBox.addItem(item)

    def _onPick(self, item, previous=None):
        """One line chosen: the whole body, read by its (scope, id). The read
        is the core's ``read_note`` -- a note the journal does not hold is a
        named refusal, naming the ids it does, not a blank reader."""
        if item is None or item.data(Qt.UserRole) is None:
            self.reader.setHtml('')
            self._selected = None
            return
        scope, note_id = item.data(Qt.UserRole)
        try:
            note = self._ask('read_note', scope=scope, note_id=note_id)
        except ValueError as e:
            self._refused(e)
            return
        self._selected = (scope, note_id)
        self.reader.setHtml(
            noteToHtml(note.get('text') or '(empty body)'))

    # ------------------------------------------------------------------ write

    def _confirmWrite(self, action, scope):
        """The caution before a write that is not a personal one: a removal
        is gone, and a write to the shared journal is a line every writer on
        the node reads back. A personal add or edit is not confirmed -- that
        is the writer's own journal."""
        if action in ('add', 'edit'):
            if scope != 'shared':
                return True
            text = ('This writes to the SHARED journal — a line every writer '
                    'on this node reads back. Continue?')
        else:
            text = ('Delete this note from the %s journal? This is gone for '
                    'everyone.' % scope)
        answer = QMessageBox.question(
            self, 'Confirm', text,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        return answer == QMessageBox.Yes

    def _editSelected(self):
        """One note, into the form to be changed in place: the fields hold
        what the note holds (read back through ``read_note``, so the form is
        the note and not the list's snippet), and the form says it is an edit."""
        if not self._selected:
            self.status.setText(
                'Pick a note in the list first: Edit works on one of them.')
            return
        scope, note_id = self._selected
        try:
            note = self._ask('read_note', scope=scope, note_id=note_id)
        except ValueError as e:
            self._refused(e)
            return
        self._fillForm(note)
        self._editing = {'scope': scope, 'id': note_id}
        self.formMode.setText('Edit note %s' % note_id)
        self.saveButton.setText('Save edit')

    def _fillForm(self, note):
        """The form, filled with the note it edits: the fields the note names
        arrive in their inputs, and the ones it does not arrive empty."""
        self.formTitle.setText(note.get('title') or '')
        self.formAuthor.setText(note.get('author') or '')
        self.formMachine.setText(note.get('machine') or '')
        self.formCampaign.setText(note.get('campaign') or '')
        self.formShot.setText('' if note.get('shot') is None
                              else str(note.get('shot')))
        self.formDate.setText(note.get('date') or '')
        self.formBody.setPlainText(note.get('text') or '')

    def focusNewNote(self):
        """The hand on the add form: the fields cleared, the mode said, and
        the cursor in the body -- the "I want to jot a note down" path,
        reached straight from the menu's *New note…* line."""
        self._newNote()

    def _newNote(self):
        """The form, empty and in its add mode: a new note in the journal on
        show, the fields cleared and the mode said again."""
        for edit in (self.formTitle, self.formAuthor, self.formMachine,
                     self.formCampaign, self.formShot, self.formDate):
            edit.setText('')
        self.formBody.clear()
        self._editing = None
        self.formMode.setText('New note')
        self.saveButton.setText('Add note')
        self.formBody.setFocus()

    def _saveForm(self):
        """The write: the note the form holds, added to the journal on show or
        saved back over the one it edits. A note keeps its body -- an empty
        one is a named refusal, not a write -- and an edit sends every field
        (the way the page's edit does, so a field left empty clears it),
        while an add sends only the ones the writer named."""
        body = self.formBody.toPlainText().strip()
        if not body:
            self.status.setText('A note keeps its body: this one is empty.')
            return
        editing = self._editing
        scope = editing['scope'] if editing else self.scope
        if not self._confirmWrite('edit' if editing else 'add', scope):
            return
        try:
            if editing:
                self._ask(
                    'edit_note', scope=scope, note_id=editing['id'], text=body,
                    author=self.formAuthor.text().strip(),
                    title=self.formTitle.text().strip(),
                    machine=self.formMachine.text().strip(),
                    campaign=self.formCampaign.text().strip(),
                    shot=self.formShot.text().strip(),
                    date=self.formDate.text().strip())
            else:
                args = {'text': body}
                for widget, key in ((self.formTitle, 'title'),
                                    (self.formAuthor, 'author'),
                                    (self.formMachine, 'machine'),
                                    (self.formCampaign, 'campaign'),
                                    (self.formShot, 'shot'),
                                    (self.formDate, 'date')):
                    value = widget.text().strip()
                    if value:
                        args[key] = value
                self._ask('add_note', scope=scope, **args)
        except ValueError as e:
            self._refused(e)
            return
        self.status.setText('Saved in the %s journal.' % scope)
        self._newNote()
        self.doSearch()

    def _deleteSelected(self):
        """One note, gone: the file and the index row the core drops with it.
        Confirmed first (a removal is gone), and a note the journal does not
        hold is a named refusal, naming the ids it does."""
        if not self._selected:
            self.status.setText(
                'Pick a note in the list first: Delete works on one of them.')
            return
        scope, note_id = self._selected
        if not self._confirmWrite('delete', scope):
            return
        try:
            self._ask('delete_note', scope=scope, note_id=note_id)
        except ValueError as e:
            self._refused(e)
            return
        self.status.setText('Deleted note %s from the %s journal.'
                            % (note_id, scope))
        self._selected = None
        self.reader.setHtml('')
        self._newNote()
        self.doSearch()

    # ---------------------------------------------------------------- reindex

    def _reindex(self):
        """The journal on show, in step with its index: the one the user asks
        of when a write landed outside the run, or the endpoint it ranks with
        moved. The answer says whether it vectorized this pass or kept the
        text alone for the keyword."""
        try:
            answer = self._ask('reindex_journals', scope=self.scope)
        except ValueError as e:
            self._refused(e)
            return
        line = ('Reindex of the %s journal is in step with its index.'
                % self.scope)
        line += ('  ·  %s' % ('vectors under the named endpoint'
                              if answer.get('embedder_named')
                              else 'keyword only'))
        self.status.setText(line)
        self.refreshStats()
