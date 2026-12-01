# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The *Notes* menu of the application window.

The two journals (the notes, personal and shared) are reached on their own bar,
the way the *Agent* entry of *File* reaches the loop -- one window for the
session, opened whether or not a case is on screen. The journals are not a
gesture on one node: they are the writer's own lines, under :file:`~/.imasviz/
journals` and under the folder :file:`SharedJournalDir` names, and they are
reached whether or not a case is open.

The core the gestures live on is built once for the session -- the same
``McpGuiCore`` :meth:`QVizFileMenu.openAgent` builds for the panel, on the same
session's api -- so the notebooks this window reads and writes are the two
journals the panel, the page and the client read, and not a second pair. The
notebook is **reused, not rebuilt**: a second window would be a second line on
the *Windows* menu and a second bookkeeping of the same two journals. The
window is held weakly here (the *Windows* menu holds it, the way it holds every
other window), and a refusal is named in the log of the session the same way
the loop names one -- never a crash out of a menu line.
"""

import weakref

from PySide6.QtGui import QAction

from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMenuRefill import refill


class QVizNotesMenu:
    """The *Notes* menu: the two journals, and the one that sets them in step."""

    TITLE = 'Notes'
    NOTEBOOK = 'Notebook…'
    NEW_NOTE = 'New note…'
    REINDEX = 'Reindex journals'

    def __init__(self, menu, window):
        """
        Arguments:
            menu (QMenu) : the menu this object builds. It stays owned by
                whoever added it to its bar; this object only fills it.

            window (QMainWindow) : the application window. Held weakly, and
                asked for one thing -- the session's api, and the *Windows*
                menu to land the notebook on.
        """
        self.menu = menu
        self._window = weakref.ref(window)
        self._coreBuilt = None   # the one core for the session, built on first ask
        self._notebook = None    # the one notebook for the session

    def show(self):
        """Hang the menu on the bar and keep it filled."""
        self.menu.aboutToShow.connect(self.refresh)
        self.refresh()
        return self

    def refresh(self):
        """Refill the menu: the notebook, the shortcut to a fresh note, and
        the maintenance ask. A window the session already holds is reached by
        its *Windows* menu line the same way, so these are the asks, not a
        list of what is open."""
        refill(self.menu)
        if self._window() is None:
            return
        for title, slot in ((self.NOTEBOOK, self._openNotebook),
                            (self.NEW_NOTE, self._openNewNote),
                            (self.REINDEX, self._reindex)):
            action = QAction(title, self.menu)
            action.triggered.connect(slot)
            self.menu.addAction(action)

    def entries(self):
        """The titles on the menu, in the order they are drawn."""
        return [action.text() for action in self.menu.actions()]

    # ------------------------------------------------------------------ core

    def _core(self):
        """The core the gestures live on, built once for the session.

        The one ``openAgent`` builds for the panel, on the same session's api
        -- so the notebooks this window reads and writes are the two journals
        the panel, the page and the client read, and not a second pair. A core
        the session does not hold answers ``None`` rather than building a
        bookkeeping nobody displays.
        """
        if self._coreBuilt is None:
            window = self._window()
            if window is None:
                return None
            apiOf = getattr(window, 'sessionApi', None)
            api = apiOf() if callable(apiOf) else None
            from imasviz.VizAgent.core import McpGuiCore
            self._coreBuilt = McpGuiCore(main_window=window, api=api)
        return self._coreBuilt

    # --------------------------------------------------------------- notebook

    def _notebooks(self, api):
        """The notebooks the session holds, from its ``figureframes``."""
        from imasviz.VizUtils import FigureTypes
        from imasviz.VizAgent.QVizNotesWindow import QVizNotesWindow
        frames = getattr(api, 'figureframes', {}) or {}
        prefix = FigureTypes.NOTESTYPE
        return [frame for key, frame in frames.items()
                if key.startswith(prefix) and isinstance(frame, QVizNotesWindow)]

    def openNotebook(self, new=False):
        """The notebooks window, for the session: reused, not rebuilt.

        Reached with the session's api, the way ``openAgent`` reaches the
        panel -- so it lands on the *Windows* menu like every other window.
        The first click builds it; the next brings the one that is there back
        to the front. ``new`` puts the hand on the add form, so a note can be
        typed at once.
        """
        window = self._window()
        if window is None:
            return None
        apiOf = getattr(window, 'sessionApi', None)
        api = apiOf() if callable(apiOf) else None
        if api is not None:
            for notebook in self._notebooks(api):
                notebook.show()
                notebook.raise_()
                if new:
                    notebook.focusNewNote()
                return notebook
        from imasviz.VizAgent.QVizNotesWindow import QVizNotesWindow
        core = self._core()
        notebook = QVizNotesWindow(main_window=window, api=api, core=core)
        if new:
            notebook.focusNewNote()
        notebook.show()
        self._notebook = notebook
        return notebook

    def _openNotebook(self):
        self.openNotebook()

    def _openNewNote(self):
        self.openNotebook(new=True)

    # ---------------------------------------------------------------- reindex

    def _reindex(self):
        """The two journals, in step with their index -- the maintenance ask.

        Asked of the core the way the loop asks it, and the answer named in
        the log of the session: a journal the run cannot open (the shared
        folder not named) is a refusal the log carries, not a crash out of a
        menu line.
        """
        import logging
        core = self._core()
        if core is None:
            logging.getLogger('logPanel').error(
                'reindex: no session to ask the journals of.')
            return
        try:
            answer = core.reindex_journals()
        except ValueError as e:
            logging.getLogger('logPanel').error('reindex: %s' % e)
            return
        logging.getLogger('logPanel').info(
            'reindex: the journals are in step with their index (%s).'
            % ('vectors under the named endpoint'
               if answer.get('embedder_named') else 'keyword only'))
