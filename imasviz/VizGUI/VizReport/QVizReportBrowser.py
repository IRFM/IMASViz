# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The reports of the session: the list on disk, and the page inside the window.

A report is a file, and until now it was only ever a file: written by an
agentic gesture, never named back to the person who asked for one. This window
answers the two questions that file leaves open on a screen -- *what have I
already got*, and *what does that page actually say*.

It is one window for the session, registered in ``figureframes`` like the agent
panel and the notes window, so the *Windows* menu reaches it and a second click
brings back the one that is open rather than opening a second list of the same
folder.

**Why there is a button for the outside world.** The reader is a
``QTextBrowser``, and Qt's rich-text engine was measured on a real page before
this was wired. What it keeps: the headings, the paragraphs, the table as a
real table (one table frame in the document), the colours the sheet carries on
a simple class (``.sub`` answers ``#5a6672``, ``.doc`` ``#4a5560``), the
monospace of a path cell (``DejaVu Sans Mono``), the bold of the words in the
comment block, and the picture of a window -- a ``data:`` URI is loaded, so the
screenshot is there. What it loses: every rule with a descendant selector
(``.say code`` comes back in the body font), ``font-style`` on a span (an
``obsolescent`` status is no longer italic), the ``rem`` sizes (answered as the
default size), the comment block's tint and left border (no frame background),
and the grid of the table -- ``border: 1px solid`` on ``th, td`` answers a
border of **0**. So the numbers, the paths and the picture are readable inside
the application and the page as written, with its rules, is not. *Open
outside* is the answer to that difference, not a convenience.

The alternative -- ``QtWebEngineWidgets``, which imports on this stack -- would
render the page exactly and cost a GPU process in an application that runs
headless on a cluster node; and a second HTML writer, rendering the same tables
twice, is the failure chantier B was closed to remove.
"""

import logging
import os

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QTextBrowser, QVBoxLayout, QWidget)

from imasviz.Viz_API import QVizClosableWindow
from imasviz.VizUtils import FigureTypes, QVizGlobalValues


class QVizReportBrowser(QVizClosableWindow, QWidget):
    """The pages under ``~/.imasviz/reports``, listed and read."""

    TITLE = 'Reports'
    OPEN_OUTSIDE = 'Open outside'
    RELOAD = 'Show the folder again'

    def __init__(self, main_window=None, api=None):
        """
        Arguments:
            main_window (QMainWindow) : the application window, for the parent
                of a dialogue and the title. Reached, never kept past the
                window's own life.

            api (Viz_API) : the session's bookkeeping. The window registers
                itself there so the *Windows* menu and its *Delete* sub-menu
                reach it, the way they reach every other window of the run.
        """
        QVizClosableWindow.__init__(self)
        # Top-level, like the agent panel and the notes window, and not
        # ``QWidget.__init__(main_window)``. It is a window of the session -- on
        # the *Windows* menu, addressed by its ``ReportView:`` key -- not a child
        # widget of the main window, so ``main_window`` is context for a dialogue
        # and never a Qt parent. And the window that answers it is not always a
        # widget at all: the report lines reach it through a frame's ``window()``,
        # which any stand-in of a session can answer, and handing that to
        # ``QWidget.__init__`` costs a ``TypeError`` out of the click.
        super(QVizClosableWindow, self).__init__()
        self.main_window = main_window
        self.api = api
        self.figureKey = self._nextKey(api)
        self._pages = []
        self._selected = None

        layout = QVBoxLayout(self)

        row = QHBoxLayout()
        self.whereLabel = QLabel('', self)
        self.whereLabel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.whereLabel, 1)
        self.reloadButton = QPushButton(self.RELOAD, self)
        self.reloadButton.clicked.connect(self.refresh)
        row.addWidget(self.reloadButton)
        self.outsideButton = QPushButton(self.OPEN_OUTSIDE, self)
        self.outsideButton.clicked.connect(self.openOutside)
        self.outsideButton.setEnabled(False)
        row.addWidget(self.outsideButton)
        layout.addLayout(row)

        self.pages = QListWidget(self)
        self.pages.setUniformItemSizes(True)
        self.pages.currentItemChanged.connect(self._onSelect)
        layout.addWidget(self.pages)

        self.reader = QTextBrowser(self)
        # A page's links are the ones ``rich`` kept -- http, https, mailto --
        # and they are for the reader's browser, not for this widget, which has
        # no place to show them.
        self.reader.setOpenExternalLinks(True)
        layout.addWidget(self.reader, 1)

        self.status = QLabel('', self)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)

        self.setWindowTitle('%s — %s'
                            % (self.TITLE, QVizGlobalValues.IMAS_VIZ_VERSION))
        self.resize(760, 620)

        if self.api is not None:
            self._register(api)
        self.refresh()

    # ------------------------------------------------------------------ keys

    @staticmethod
    def _nextKey(api):
        """The next available ``ReportView:`` key of the session."""
        if api is None:
            return '%s1' % FigureTypes.REPORTVIEWTYPE
        prefix = FigureTypes.REPORTVIEWTYPE
        frames = getattr(api, 'figureframes', {}) or {}
        numbers = [int(key[len(prefix):])
                   for key in frames
                   if key.startswith(prefix) and key[len(prefix):].isdigit()]
        return '%s%d' % (prefix, (max(numbers) + 1) if numbers else 1)

    def _register(self, api):
        """Register the window in the session's figureframes."""
        try:
            api.figureframes[self.figureKey] = self
        except AttributeError:
            # A stand-in api with no bookkeeping: the window still works, it
            # simply is not on the *Windows* menu.
            pass

    def windowApi(self):
        """The api this window is registered in -- the one that holds the
        close rule."""
        return self.api

    # ------------------------------------------------------------------ list

    def refresh(self):
        """The folder as it is now, and the page that was open stays open.

        Refilled on every ask rather than once: the point of the list is the
        page written a minute ago, in the run that wrote it. A folder the run
        cannot open is said in the status line and leaves an empty list -- a
        report is written one page at a time by a gesture that already named
        its refusal, and a window that crashed on the way to an empty folder
        would leave the user with neither. The refusal is the last word on that
        line: an empty folder and an unnameable folder look the same on screen
        and are not the same answer, and "no report yet" over a reason would
        send the user to write one when the reason is that the run cannot name
        where it would go.
        """
        from imasviz.VizAgent.report_document import reportFolder

        try:
            folder = reportFolder()
            found = pagesIn(folder)
        except (ValueError, OSError) as error:
            self._pages = []
            self.pages.clear()
            self.whereLabel.setText('')
            self._refused(error)
            return 0
        self._pages = found
        self.pages.clear()
        for page in found:
            item = QListWidgetItem(self._labelFor(page), self.pages)
            item.setData(Qt.ItemDataRole.UserRole, page['path'])
            item.setToolTip(page['path'])
            self.pages.addItem(item)
        self.whereLabel.setText(folder)
        if not found:
            self.status.setText(
                'No report in %s yet -- write one from the menu of a window '
                'of curves or from a case view.' % folder)
            return len(found)
        self.status.setText('%d report(s) in %s.' % (len(found), folder))
        return len(found)

    @staticmethod
    def _labelFor(page):
        """One row: the name the page is, its date, how big it came out."""
        import time

        return '%s — %s — %s' % (
            page['name'],
            time.strftime('%Y-%m-%d %H:%M', time.localtime(page['written'])),
            '%d Ko' % (page['bytes'] // 1024) if page['bytes'] >= 1024
            else '%d o' % page['bytes'])

    def listed(self):
        """The pages the list answers, newest first: name, path, date, size.

        Named ``listed`` and not ``pages`` because ``self.pages`` is the widget:
        an attribute and a method of one name cannot both live on a window, and
        the one that is asked last wins without a word.
        """
        return list(self._pages)

    # ------------------------------------------------------------------ read

    def openPath(self, path):
        """Select that page in the list and read it.

        A page not in the list is read anyway after the list has been refilled:
        the gesture that just wrote it asked for it by name, and a window that
        answers *nothing to show* to the page it was handed would be a window
        that missed the one thing the user asked it to do.
        """
        self.refresh()
        for row in range(self.pages.count()):
            item = self.pages.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == path:
                self.pages.setCurrentItem(item)
                return self._read(path)
        # Not on disk: say which one was asked for, and leave the reader as it
        # was rather than blanking a page that was readable.
        self._refused(ValueError('no page named %s' % path))
        return None

    def selected(self):
        """The page the list is on, or None."""
        return self._selected

    def _onSelect(self, item, _previous=None):
        if item is None:
            return
        self._read(item.data(Qt.ItemDataRole.UserRole))

    def _read(self, path):
        """The page, in the reader -- or the reason it is not there."""
        try:
            with open(path, 'r', encoding='utf-8') as handle:
                text = handle.read()
        except (OSError, UnicodeDecodeError) as error:
            self._refused(error)
            return None
        self.reader.setHtml(text)
        self._selected = path
        self.outsideButton.setEnabled(True)
        self.status.setText(path)
        return path

    # ----------------------------------------------------------------- show

    def openOutside(self):
        """Hand the page to the desktop, exactly as it was written.

        The button is the other half of the measurement above: everything the
        Qt engine drops -- the grid of the table, the tint of the comment
        block, the sizes -- is there in the file, and the file is what a report
        is for: it is mailed, printed, kept.
        """
        if not self._selected:
            self.status.setText('no page is open to show outside.')
            return None
        QDesktopServices.openUrl(QUrl.fromLocalFile(self._selected))
        return self._selected

    # --------------------------------------------------------------- refusal

    def _refused(self, error):
        """The reason, in the status line and the log of the session -- the
        line the user reads, not a crash out of a click."""
        self.status.setText('REFUSAL — %s' % error)
        logging.getLogger('logPanel').info('reports: %s' % error)


def pagesIn(folder):
    """The pages of one folder, newest first: name, path, date, size.

    Only what a report writer can produce -- a ``.html`` file directly in that
    folder. A sub-folder is not a page and a name that does not end that way is
    not one of ours: the folder is the user's own territory under
    ``~/.imasviz``, and the browser is not a file manager. The date is the file's
    own, because the name the writer invents carries a timestamp only when the
    caller named no page.
    """
    out = []
    try:
        names = os.listdir(folder)
    except OSError:
        return out
    for name in sorted(names):
        if not name.endswith('.html'):
            continue
        path = os.path.join(folder, name)
        try:
            info = os.stat(path)
        except OSError:
            continue
        if not os.path.isfile(path):
            continue
        out.append({'name': name[:-5], 'path': path,
                    'written': info.st_mtime, 'bytes': info.st_size})
    out.sort(key=lambda page: (-page['written'], page['name']))
    return out
