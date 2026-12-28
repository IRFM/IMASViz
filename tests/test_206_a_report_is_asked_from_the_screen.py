# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""A report asked from the screen, and the pages already written read back.

The objective of this chantier is one sentence: **a report must be reachable
without going through the agent.** Every page IMASViz writes was written by a
face that takes a prompt -- the in-app agent, the MCP service, ``viz_cli``,
``viz_web`` -- so a user who drew every curve of a case and never typed a word
to a model never learned that the same session can put them on a page. The lines
pinned here sit where each question belongs:

* *Report this window…* -- the right click of a window of curves, beside
  *Configure Plot*;
* *Report → Report the loaded tree…* / *… the IDSs of this case* -- the bar of
  the case view, which is the only thing that knows which case "this" is when
  several are open;
* *File → Reports…* -- the pages that already exist, on the bar that is on screen
  whatever the user is looking at, beside the *Load session* list it is the same
  kind of ask as.

**What is pinned hardest is that no second writer came in.** Every line calls one
of the three gestures a prompt calls (``plot_report``, ``case_report``,
``case_ids_report``), so the page a click produces is the page a prompt produces:
the same tables, the same screenshot, the same comment block. One id runs both
halves on one real window of the reference case and compares the two files. That
is the promise chantier B was closed on -- one page builder, ``report_document``.

Four decisions are pinned rather than left to whoever reads the code next:

* **the folder is named in one place** (``reportFolder()``), so the writer that
  saves a page and the window that lists them cannot disagree;
* **an empty folder is not offered**: the *Reports…* sub-menu is not hung at all
  when there is no page -- an empty list to open is not an offer -- and it is not
  left on the bar as an empty object either, since a sub-menu built on its parent
  and then refused stays one of its children (``deleteLater`` is not delivered by
  ``processEvents`` on this Qt), one more per opening;
* **a page is read inside the application and handed outside on ask**. A
  ``QTextBrowser`` was measured on a real page before this was wired. It keeps
  the headings, the table as a real table frame, the picture (a ``data:`` URI is
  loaded), the monospace of a path cell and the bold of the comment. It drops
  every descendant selector, the ``rem`` sizes, the tint of the comment block and
  the grid of the table: ``border: 1px solid`` on ``th, td`` answers a border of
  **0**. *Open outside* is the answer to that difference, not a convenience, and
  ``test_the_reader_keeps_what_qt_keeps`` pins both halves;
* **the comment block is labelled neutrally** -- "what was said about these
  readings -- not a measurement". The same box is filled by a hand at a menu as
  by a prompt, so a label naming the assistant would attribute to the model words
  a person typed.

The core the lines reach is the session's own api, asked of the window the frame
sits in and never rebuilt (``Viz_API`` is not a singleton). The stub ids patch the
gesture's ``_ask`` -- the way a session replay answers an agent's arguments in the
user's place -- so no modal window is opened in an offscreen run: ``QDialog.exec``
is a nested event loop on the GUI thread, which is what freezes ``viz_web`` at
300 s (``QVizPluginCatalog.run`` takes a dialog down for the same reason).
"""

import base64
import os
import types
from importlib import import_module

import pytest

from PySide6.QtCore import Qt, QUrl
from PySide6.QtWidgets import QMenu, QMenuBar

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.report_document import (COMMENT_LABEL, ReportDocument,
                                              quantity, reportFolder, value)
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizFileMenu import \
    QVizFileMenu
from imasviz.VizGUI.VizReport import QVizReportGestures as gestures
from imasviz.VizGUI.VizReport.QVizReportAsk import QVizReportAsk
from imasviz.VizGUI.VizReport.QVizReportBrowser import (QVizReportBrowser,
                                                        pagesIn)
from imasviz.VizGUI.VizReport.QVizReportGestures import (CASE_MENU, MAX_LISTED,
                                                         MORE, REPORTS,
                                                         THIS_CASE, THIS_TREE,
                                                         THIS_WINDOW)
from imasviz.VizUtils import FigureTypes, QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

# The module, not the class of the same name: the package attribute answers the
# class (its re-export rebinds the name), so the module the window's outside
# hand-off lives in is asked by its dotted name.
browserModule = import_module('imasviz.VizGUI.VizReport.QVizReportBrowser')

IDS_NAME = 'magnetics'
OCCURRENCE = 0
FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'

WORDS = 'the flat top holds from 2 s on'

# A page is worth reading only with its picture, and the picture of a report is
# inside the file -- the same 1x1 PNG the web tests carry.
PNG_1x1 = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJ'
    'AAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')

#: The resource type ``QTextDocument.resource`` wants for a picture -- the C++
#: ``QFont::ImageFormat``. Spelled as a number because this PySide6 exposes no
#: name for it: ``QFont`` answers no attribute holding ``Image``, and
#: ``QTextFormat`` none of its property enums either. The id that asks it is the
#: one that refuses a change of meaning.
IMAGE_RESOURCE = 2

pytestmark = [pytest.mark.ui]


# ------------------------------------------------------------------ stand-ins

class FakeWindow:
    """A stand-in application window: the session's api, and nothing else.

    A plain class and not a namespace because the menus hold it through a weak
    reference, which a namespace cannot take. It answers the one call the report
    lines make of the window -- ``sessionApi()`` -- the call the *Windows* menu,
    the agent panel and the notes menu make.
    """

    MDI = None

    def __init__(self, api):
        self._api = api

    def sessionApi(self):
        return self._api


class FakeFrame:
    """A window that is not a widget: enough for the lines whose only question
    is which session they belong to."""

    figureKey = 'PlotView:7'

    def __init__(self, window):
        self._window = window

    def window(self):
        return self._window


class FakeView:
    """A case view: a uri, and the window it sits in."""

    def __init__(self, window, uri='imas:hdf5?case=1'):
        self.uri = uri
        self._window = window

    def window(self):
        return self._window


class RecordingCore:
    """A core that records the gesture a menu line asked, and writes a page.

    The page is written by the application's own builder, so the window that
    shows the answer has a real file to read. ``figureKeyOf`` is answered here
    because the real lookup walks a session's bookkeeping; it is pinned against a
    real one on the case below.
    """

    def __init__(self):
        self.askedFor = []

    def figureKeyOf(self, frame):
        return frame.figureKey

    def _page(self, gesture, args):
        path = os.path.join(reportFolder(), '%s.html' % args.get('name'))
        document = ReportDocument(gesture, sub='the stand-in page',
                                  comment=args.get('comment'))
        document.table(['quantity', 'n'], [[quantity(FIRST), value(2)]])
        document.write(path)
        return path

    def _ask(self, gesture, args):
        self.askedFor.append((gesture, args))
        return {'ok': True, 'saved_to': self._page(gesture, args)}

    def plot_report(self, figure_key, name=None, comment=None):
        return self._ask('plot_report', {'figure_key': figure_key,
                                         'name': name, 'comment': comment})

    def case_report(self, uri=None, name=None, comment=None):
        return self._ask('case_report', {'uri': uri, 'name': name,
                                         'comment': comment})

    def case_ids_report(self, uri=None, name=None, comment=None):
        return self._ask('case_ids_report', {'uri': uri, 'name': name,
                                             'comment': comment})


class RefusingCore:
    """A core that answers what a real one answers when it has nothing to show:
    a named ``ValueError``. A menu line has to carry that reason to the log, not
    out of the click."""

    def plot_report(self, **args):
        raise ValueError('the window holds 1 trace, none of which has a '
                         'number to stat')

    def case_report(self, **args):
        raise ValueError('no occurrence of that case is loaded')


def aSession():
    """A stand-in session: an api with a bookkeeping, and the window answering it."""
    api = types.SimpleNamespace(figureframes={})
    return api, FakeWindow(api)


# --------------------------------------------------------------------- pages

@pytest.fixture(autouse=True)
def reportHome(tmp_path, monkeypatch):
    """A private ``$HOME``: every report lives under ``~/.imasviz/reports``, and
    ``reportFolder`` reads ``HOME`` when it is called, not at import -- the
    pattern ``test_39`` uses for a configuration and ``test_198`` for a journal."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


def writePage(name, comment=None, title='Curves of PlotView:1', image=False):
    """A page written the way the application writes one: the same builder."""
    document = ReportDocument(title, sub='WEST 54924 run 0 — 2 trace(s)',
                              comment=comment, stamp=True)
    if image:
        document.image(PNG_1x1, alt='window PlotView:1')
    document.section('Curves')
    document.table(['quantity', 'n', 'min', 'max'],
                   [[quantity(FIRST), value(17344), value(0.072), value(72.851)],
                    [quantity(SECOND), value(17344), value(0.001),
                     value(0.115)]])
    path = os.path.join(reportFolder(), name + '.html')
    document.write(path)
    return path


def aFileMenu(window=None):
    """A *File* menu on a bar of its own, filled the way the window fills it.

    The window is kept alive here: ``QVizFileMenu`` holds it through a
    ``weakref`` -- the cycle rule of the house -- and ``refresh`` answers nothing
    once it is gone. A helper that let its own window die would show an empty
    menu and read that as the *Reports…* entry being refused.
    """

    class AWindow:
        def close(self):
            return True

    bar = ownership.keep(QMenuBar())
    menu = ownership.keep(bar.addMenu(QVizFileMenu.TITLE))
    owner = window or AWindow()
    fileMenu = QVizFileMenu(menu, owner)
    # The bar owns the menu and the menu holds the window weakly; in a real run
    # QVizMainWindow keeps both, and here nothing does.
    fileMenu._keep = (bar, menu, owner)
    fileMenu.show()
    return fileMenu


def labels(menu):
    return [action.text() for action in menu.actions() if action.text()]


def subMenuOf(menu, title):
    for action in menu.actions():
        submenu = action.menu()
        if submenu is not None and submenu.title() == title:
            return submenu
    return None


def actionNamed(menu, title):
    for action in menu.actions():
        if action.text() == title:
            return action
    raise AssertionError('no line %r on %r, which answers %r'
                         % (title, menu.title(), labels(menu)))


def framesIn(document):
    """The frames of a Qt rich-text document (a table is one, a paragraph is not).

    ``QTextDocument`` of this PySide6 has no ``firstFrame``: the walk starts at
    ``rootFrame``, and its iterator answers ``None`` for every item that is not a
    frame, which is most of them.
    """
    root = document.rootFrame()
    out = []
    it = root.begin()
    while it != root.end():
        frame = it.currentFrame()
        if frame is not None:
            out.append(frame.format())
        it += 1
    return out


def picturesIn(document):
    """What a document resolved for its pictures, one entry per picture.

    The name Qt gives an image written as a ``data:`` URI is that URI, and asking
    the document for that name answers the loaded pixmap -- or nothing when the
    bytes never arrived. ``QTextDocument`` has no ``allImages`` here and its
    ``QTextFormat`` exposes none of the C++ property enums, so the pictures are
    found the way the layout finds them: a cursor over the characters, asking
    each one's char format.
    """
    from PySide6.QtGui import QTextCursor

    out = []
    cursor = QTextCursor(document)
    for position in range(document.characterCount() - 1):
        cursor.setPosition(position)
        cursor.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
        format = cursor.charFormat()
        if format.isImageFormat():
            name = format.toImageFormat().name()
            out.append(document.resource(IMAGE_RESOURCE, name))
    return out


# ------------------------------------------------------------------- the folder

def test_the_writer_and_the_window_name_the_same_folder():
    """One function names the folder, and both ends ask it.

    Before this the writer spelled the path inside ``_namedReport``, so a reader
    of the folder had to spell it a second time -- and two spellings of one
    folder is how a page written by a click ends up invisible to the window that
    lists them.
    """
    from imasviz.Viz_API import Viz_API

    core = McpGuiCore(main_window=None, api=Viz_API())
    folder = reportFolder()
    assert folder == os.path.join(os.environ['HOME'], '.imasviz', 'reports')
    assert os.path.isdir(folder)
    written = core._namedReport('agreement', 2)
    assert os.path.dirname(written) == folder
    assert os.path.basename(written) == 'agreement.html'

    path = writePage('agreement')
    assert [page['path'] for page in pagesIn(folder)] == [path]


def test_the_list_is_newest_first_and_holds_only_pages():
    """``pagesIn`` answers the folder as a report writer fills it.

    A sub-folder named ``.html`` and a name that is not ``.html`` are both in
    that folder and neither is a page: the folder is the user's own territory
    under ``~/.imasviz``, and a browser that wanders into it is a file manager.
    """
    first = writePage('first')
    second = writePage('second')
    third = writePage('third')
    for rank, path in enumerate((first, second, third)):
        os.utime(path, (1700000000 + rank, 1700000000 + rank))
    with open(os.path.join(reportFolder(), 'notes.txt'), 'w') as handle:
        handle.write('not a page')
    os.mkdir(os.path.join(reportFolder(), 'a-sub-folder.html'))

    found = pagesIn(reportFolder())
    assert [page['name'] for page in found] == ['third', 'second', 'first']
    assert [page['written'] for page in found] == sorted(
        (page['written'] for page in found), reverse=True)
    assert all(page['bytes'] > 0 for page in found)
    assert [os.path.basename(page['path']) for page in found] == \
        ['third.html', 'second.html', 'first.html']


# ----------------------------------------------------------------- the menus

def test_the_file_menu_lists_the_pages_newest_first(qapp):
    """*File → Reports…* carries one line per page, the newest first -- the same
    order the window's list answers, because what was written last is what a hand
    came for."""
    monday = writePage('monday')
    weekend = writePage('weekend')
    # The dates are set, as in the ``pagesIn`` id above: two pages written in
    # one breath of the same second arrive with one mtime, and a tie is broken
    # by name -- which would pin the menu on an accident of the clock instead of
    # on the order the list answers.
    os.utime(monday, (1700000000, 1700000000))
    os.utime(weekend, (1700000600, 1700000600))

    reports = subMenuOf(aFileMenu().menu, REPORTS)
    assert reports is not None
    assert labels(reports) == ['weekend', 'monday']
    assert actionNamed(reports, 'weekend').toolTip() == \
        os.path.join(reportFolder(), 'weekend.html')


def test_a_page_written_a_minute_later_is_on_the_menu_without_restarting(qapp):
    """The sub-menu is refilled on every opening, like the *Load session* list
    beside it: a page written by the click a minute ago is on the list in the run
    that wrote it -- and a refill leaves no duplicate of a line."""
    fileMenu = aFileMenu()
    assert subMenuOf(fileMenu.menu, REPORTS) is None

    writePage('just-now')
    fileMenu.menu.aboutToShow.emit()
    assert labels(subMenuOf(fileMenu.menu, REPORTS)) == ['just-now']

    fileMenu.menu.aboutToShow.emit()
    assert labels(subMenuOf(fileMenu.menu, REPORTS)) == ['just-now']


def test_the_menu_stops_listing_and_says_where_the_rest_is(qapp):
    """Past ``MAX_LISTED`` the list stops being a menu; the window is where the
    rest is, and the last line says so rather than hiding pages."""
    for rank in range(MAX_LISTED + 3):
        writePage('page-%02d' % rank)

    lines = labels(subMenuOf(aFileMenu().menu, REPORTS))
    assert len(lines) == MAX_LISTED + 1
    assert lines[-1].startswith(MORE) and '3 more' in lines[-1]
    assert all(line.startswith('page-') for line in lines[:-1])


def test_a_click_on_a_page_line_opens_it_in_the_session_window(qapp, monkeypatch):
    """The line is not a label: it opens that page, in the one window of the
    session -- and another line reads its page in the same window rather than
    opening a second list of one folder."""
    page = writePage('clickable', comment=WORDS)
    api, window = aSession()
    monkeypatch.setattr(gestures, 'coreFor', lambda owner: RecordingCore())

    actionNamed(subMenuOf(aFileMenu(window).menu, REPORTS),
                'clickable').trigger()

    windows = [frame for key, frame in api.figureframes.items()
               if key.startswith(FigureTypes.REPORTVIEWTYPE)]
    assert len(windows) == 1
    assert windows[0].selected() == page
    assert WORDS in windows[0].reader.toPlainText()

    other = writePage('second-click')
    actionNamed(subMenuOf(aFileMenu(window).menu, REPORTS),
                'second-click').trigger()
    assert len([key for key in api.figureframes
                if key.startswith(FigureTypes.REPORTVIEWTYPE)]) == 1
    assert windows[0].selected() == other


def test_the_case_view_bar_carries_the_two_questions(qapp, monkeypatch):
    """A case view's own bar asks about *this case*, and its two lines are two
    different questions: what the view has loaded, and what the case holds.

    The view is the only thing that answers which case "this" is when several are
    open -- which is why the lines sit on its bar and not on the application's.
    """
    core = RecordingCore()
    api, window = aSession()
    monkeypatch.setattr(gestures, 'coreFor', lambda owner: core)
    monkeypatch.setattr(gestures, '_ask',
                        lambda what, owner: ('the case', WORDS))

    bar = ownership.keep(QMenuBar())
    view = FakeView(window)
    menu = ownership.keep(gestures.addCaseReportEntries(bar, view))

    assert menu.title() == CASE_MENU
    assert labels(menu) == [THIS_TREE, THIS_CASE]
    actionNamed(menu, THIS_TREE).trigger()
    actionNamed(menu, THIS_CASE).trigger()

    assert [gesture for gesture, _ in core.askedFor] == ['case_report',
                                                         'case_ids_report']
    assert all(args['uri'] == view.uri for _, args in core.askedFor)
    assert all(args['comment'] == WORDS for _, args in core.askedFor)
    # The page each line wrote is the one the session's window then shows -- and
    # there is one such window, not one per line.
    assert [key for key in api.figureframes
            if key.startswith(FigureTypes.REPORTVIEWTYPE)] == \
        [FigureTypes.REPORTVIEWTYPE + '1']


def test_the_line_asks_the_gesture_of_the_prompt(qapp, monkeypatch):
    """A click happens **on** a frame and has to name itself; a prompt names a
    key. Either way the answer is one of the three existing gestures, with the
    name and the words the box asked for."""
    core = RecordingCore()
    api, window = aSession()
    monkeypatch.setattr(gestures, 'coreFor', lambda owner: core)
    monkeypatch.setattr(gestures, '_ask',
                        lambda what, owner: ('the window', WORDS))

    menu = ownership.keep(QMenu('the box'))
    frame = FakeFrame(window)
    action = gestures.addReportEntry(frame, menu)
    assert action.text() == THIS_WINDOW
    action.trigger()

    assert core.askedFor == [('plot_report',
                              {'figure_key': 'PlotView:7',
                               'name': 'the window', 'comment': WORDS})]
    # The window the page was written about is the window the session shows it in.
    assert [key for key in api.figureframes
            if key.startswith(FigureTypes.REPORTVIEWTYPE)] == \
        [FigureTypes.REPORTVIEWTYPE + '1']


def test_a_frame_the_session_does_not_hold_is_refused_by_name(qapp, caplog):
    """The two ways a window line has nothing to report about, and the one way it
    says so: a line in the log panel, not a traceback out of a click."""
    # a window in no window at all;
    assert gestures.reportFigure(FakeFrame(None)) is None
    assert 'no session' in caplog.text
    # and a window the session's bookkeeping does not know: no key, no *Windows*
    # menu line, no page -- `figureKeyOf` refuses it and the line names why.
    api, window = aSession()
    api.openWindows = lambda: []
    core = McpGuiCore(main_window=window, api=api)
    with pytest.raises(ValueError) as refused:
        core.figureKeyOf(FakeFrame(window))
    assert 'not one of this session' in str(refused.value)
    monkeypatch_answer = gestures._write(core, 'plot_report',
                                         {'figure_key': 'PlotView:9',
                                          'name': 'x', 'comment': ''}, window)
    assert monkeypatch_answer is None
    assert 'PlotView:9' in caplog.text


# ---------------------------------------------------------------- the window

def test_the_reports_kind_is_a_window_of_the_session():
    """A registered window needs a kind the *Windows* menu walks.

    A prefix no frame is ever registered under is a menu group that can never be
    filled, and a frame registered under a prefix the menu does not walk cannot
    be hidden or deleted by any line -- the rule ``test_30`` pins for every kind.
    """
    assert FigureTypes.REPORTVIEWTYPE == 'ReportView:'
    kinds = {figureType: label
             for label, _icon, figureType in FigureTypes.MENU_ORDER}
    assert kinds[FigureTypes.REPORTVIEWTYPE] == 'Reports'


def test_the_window_lists_the_folder_and_reads_the_page_it_is_taken_to(qapp):
    """The two questions a report file leaves open on a screen: what have I got,
    and what does that page say."""
    older = writePage('older', comment='an older reading')
    newer = writePage('newer', comment=WORDS)
    api, window = aSession()

    browser = ownership.keep(QVizReportBrowser(main_window=window, api=api))
    assert browser.figureKey == FigureTypes.REPORTVIEWTYPE + '1'
    assert api.figureframes[browser.figureKey] is browser
    assert browser.windowApi() is api

    assert [page['name'] for page in browser.listed()] == ['newer', 'older']
    assert browser.pages.count() == 2
    assert browser.pages.item(0).data(Qt.ItemDataRole.UserRole) == newer
    assert browser.pages.item(0).text().startswith('newer — ')

    browser.pages.setCurrentRow(1)
    assert browser.selected() == older
    assert 'an older reading' in browser.reader.toPlainText()
    assert FIRST in browser.reader.toPlainText()
    assert COMMENT_LABEL in browser.reader.toPlainText()
    assert browser.status.text() == older

    assert browser.openPath(newer) == newer
    assert browser.selected() == newer


def test_the_window_refuses_a_page_it_cannot_find_without_losing_one(qapp):
    """A page that is not on disk is named, and the page that was readable stays
    on screen. Blanking the reader would be the worse answer: the user asked for
    one page and lost another to get the refusal."""
    page = writePage('here')
    api, window = aSession()
    browser = ownership.keep(QVizReportBrowser(main_window=window, api=api))
    browser.openPath(page)

    assert browser.openPath(os.path.join(reportFolder(), 'gone.html')) is None
    assert 'REFUSAL' in browser.status.text()
    assert 'gone' in browser.status.text()
    assert browser.selected() == page
    assert FIRST in browser.reader.toPlainText()


def test_a_folder_that_cannot_be_named_leaves_a_status_and_no_crash(qapp,
                                                                    monkeypatch):
    """``reportFolder`` refuses when the environment names no ``HOME``: the folder
    every report is written under and read from is then unnameable, and a window
    that raised on the way to an empty list would leave the user with neither the
    list nor the reason."""
    monkeypatch.delenv('HOME', raising=False)
    browser = ownership.keep(QVizReportBrowser(main_window=None, api=None))
    assert 'REFUSAL' in browser.status.text()
    assert browser.listed() == []
    assert browser.pages.count() == 0
    # The *File* line costs itself over the same refusal, and leaves the rest of
    # the menu alone.
    assert subMenuOf(aFileMenu().menu, REPORTS) is None
    assert labels(aFileMenu().menu)[-1] == QVizFileMenu.QUIT


def test_an_empty_folder_costs_no_sub_menu_object_at_all(qapp):
    """Nothing to offer means no ``QMenu`` on the bar, not a ``QMenu`` with no
    line on it.

    The difference is a leak, not a detail. A sub-menu needs its parent at birth
    (one with no parent and no Python reference dies with the wrapper that made
    it, leaving a line with nothing behind it), so a sub-menu built on the menu
    and then refused is a child of the *File* menu for the rest of the run:
    measured on this PySide6, one built on the menu and ``deleteLater``'d is
    still answered by ``findChildren(QMenu)`` after ``processEvents``. A refill
    would leave one more each time -- the same pile ``QVizMenuRefill`` exists
    for, one level down -- so the pages are asked **before** the sub-menu is
    built.
    """
    fileMenu = aFileMenu()
    assert labels(fileMenu.menu)[-1] == QVizFileMenu.QUIT
    assert [sub.title() for sub in fileMenu.menu.findChildren(QMenu)] == []

    for _ in range(3):
        fileMenu.menu.aboutToShow.emit()
    assert [sub.title() for sub in fileMenu.menu.findChildren(QMenu)] == []

    # One page on disk: one sub-menu, and it is the line on the bar.
    writePage('appeared')
    fileMenu.menu.aboutToShow.emit()
    assert [sub.title() for sub in fileMenu.menu.findChildren(QMenu)] == [REPORTS]
    assert labels(subMenuOf(fileMenu.menu, REPORTS)) == ['appeared']


def test_the_reader_keeps_what_qt_keeps(qapp):
    """The measurement the reader's shape rests on, pinned on a real page.

    A ``QTextBrowser`` is not a browser. What it keeps is what makes the internal
    view worth having: the table as a table, the picture carried inside the file,
    the numbers, the paths, the bold of the comment. What it drops is what makes
    the outside button necessary: the grid. Pinning both halves is what stops the
    next reader from believing the internal view is the page.
    """
    from PySide6.QtWidgets import QTextBrowser

    page = writePage('readable', comment='the **flat top** holds', image=True)
    api, window = aSession()
    browser = ownership.keep(QVizReportBrowser(main_window=window, api=api))
    assert isinstance(browser.reader, QTextBrowser)
    browser.openPath(page)

    tables = [format for format in framesIn(browser.reader.document())
              if format.isTableFormat()]
    pictures = [pix for pix in picturesIn(browser.reader.document())
                if pix is not None]

    assert len(tables) == 1, 'the page arrived without its table'
    assert pictures, 'the picture inside the file did not arrive'
    assert all(pix.width() == 1 and pix.height() == 1 for pix in pictures), \
        'the picture arrived as something other than the PNG the page carries'
    text = browser.reader.toPlainText()
    assert FIRST in text and '17344' in text
    assert 'flat top' in text and COMMENT_LABEL in text
    assert 'font-weight:700' in browser.reader.toHtml(), \
        'the bold of the comment is not painted'
    assert tables[0].border() == 0, \
        'Qt drew a table grid: the measured reason for *Open outside*'


def test_open_outside_is_off_until_a_page_is_open(qapp, monkeypatch):
    """The button is the other half of the reading, and it is offered only over a
    page that is actually open. ``QDesktopServices`` is asked through the module
    that imported it, so the URL handed to the desktop is checked without
    launching anything on a cluster node."""

    asked = []

    class FakeDesktop:
        @staticmethod
        def openUrl(url):
            asked.append(url)
            return True

    monkeypatch.setattr(browserModule, 'QDesktopServices', FakeDesktop)

    api, window = aSession()
    browser = ownership.keep(QVizReportBrowser(main_window=window, api=api))
    assert browser.outsideButton.isEnabled() is False
    assert browser.openOutside() is None
    assert 'no page' in browser.status.text()
    assert asked == []

    page = writePage('outside')
    browser.openPath(page)
    assert browser.outsideButton.isEnabled() is True
    assert browser.openOutside() == page
    assert len(asked) == 1
    assert asked[0] == QUrl.fromLocalFile(page)


def test_the_window_is_reused_and_reaches_the_session_bookkeeping(qapp):
    """One reports window per session, the way the notes window and the agent
    panel are one: a second would be a second list of one folder and a second
    *Windows* menu line naming it."""
    api, window = aSession()
    first = gestures.browserFor(window)
    ownership.keep(first)
    assert first.figureKey == FigureTypes.REPORTVIEWTYPE + '1'
    assert gestures.browserFor(window) is first
    assert list(api.figureframes) == [FigureTypes.REPORTVIEWTYPE + '1']


def test_the_box_answers_a_name_and_words(qapp):
    """The dialogue, without its modal loop.

    ``ask`` opens the box, and a test offscreen has nobody to press a button --
    so what is pinned is the record the box answers: the name, the words, and the
    blanks that say none was asked for. A cancel answers ``None`` and not two
    empties, so a stopped gesture writes no page rather than an unnamed one.
    """
    box = QVizReportAsk('The curves of PlotView:1.')
    assert box.what.text() == 'The curves of PlotView:1.'
    assert box.nameEdit.text() == '' and box.commentEdit.toPlainText() == ''
    box.nameEdit.setText('a page')
    box.commentEdit.setPlainText(WORDS)
    assert box.answers() == ('a page', WORDS)

    blank = QVizReportAsk('The curves of PlotView:2.')
    assert blank.answers() == ('', '')


def test_the_report_line_is_hung_beside_styling_and_before_the_bricks(qapp):
    """Where the line sits on a window's right click, and why that is not
    decoration: the box lists the window's own asks first and what the plugins
    add after. ``test_71`` and ``test_58`` freeze the whole box."""
    from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot

    frame = ownership.keep(QVizCurvePlot())
    texts = [action.text() for action
             in frame.pgPlotWidget.getViewBox().menu.actions() if action.text()]
    assert THIS_WINDOW in texts
    assert texts.index(THIS_WINDOW) == texts.index('Configure Plot') + 1
    # The bricks come after the window's own asks: only `Spectrum` stands,
    # the `Events` sub-menu coming from VizEventDetection, deactivated in
    # RegisteredPlugins.
    assert texts.index('Spectrum') > texts.index(THIS_WINDOW)
    frame.close()
    qapp.processEvents()


# ------------------------------------------------------------------ refusals

def test_a_refusal_goes_to_the_log_and_not_out_of_the_menu(qapp, caplog):
    """A gesture that refuses is a reason the user reads in the log panel.

    A ``ValueError`` out of a slot leaves a traceback on the console and a menu
    that looks broken; the rest of the application already answers this way, and
    the lines here are no different. A fault in the code, on the other hand, is
    not caught: only ``ValueError`` is, and that is what keeps a real bug from
    arriving as a quiet log line.
    """
    api, window = aSession()
    assert gestures._write(RefusingCore(), 'plot_report',
                           {'figure_key': 'PlotView:1', 'name': 'x',
                            'comment': ''}, window) is None
    assert 'none of which has a number to stat' in caplog.text
    assert gestures._write(RefusingCore(), 'case_report',
                           {'uri': 'imas:hdf5?case=1', 'name': 'x',
                            'comment': ''}, window) is None
    assert 'no occurrence of that case is loaded' in caplog.text
    # No page was written, so no window was asked to show one.
    assert list(api.figureframes) == []

    class Faulty:
        def plot_report(self, **args):
            raise KeyError('a fault is not a refusal')

    with pytest.raises(KeyError):
        gestures._write(Faulty(), 'plot_report',
                        {'figure_key': 'PlotView:1', 'name': 'x',
                         'comment': ''}, window)


# ------------------------------------------------- the same page, on a case

@pytest.fixture(scope='module')
def session(qapp):
    """One shot view of the reference case, with `magnetics` loaded in it."""
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')

    from imasviz.Viz_API import Viz_API
    from imasviz.VizDataSource.QVizDataSourceFactory import \
        QVizDataSourceFactory
    from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
        import QVizLoadOccurrence

    QVizPreferences().build()
    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()
    return {'view': view, 'api': api, 'shotView': frame,
            'uri': uri,
            'nodes': {node.getPath(): node for node in view.signalsList}}


@pytest.mark.case
def test_a_click_writes_the_page_a_prompt_writes(session, monkeypatch):
    """The point of the chantier, pinned where the two faces meet one window.

    A prompt names a key and reaches the frame; a click happens on the frame and
    has to name itself -- that is what ``figureKeyOf`` is for, and it is asked
    here against a real session's bookkeeping. Then both faces write about the
    same real window of the reference case, and the two files are compared: one
    table, one picture, one page builder.
    """
    from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
        import QVizPlotOneNode

    api = session['api']
    figure = None
    for path in (FIRST, SECOND):
        figure = QVizPlotOneNode(dataTreeView=session['view'],
                                 treeNode=session['nodes'][path],
                                 intoFigureKey=None if figure is None
                                 else figure.figureKey,
                                 alongTime=True).execute()
    ownership.keep(figure)
    key = figure.figureKey

    core = McpGuiCore(main_window=None, api=api)
    assert core.figureKeyOf(figure) == key
    with pytest.raises(ValueError):
        core.figureKeyOf(object())

    # The click: the line on the window's own right click, the box answered in
    # the user's place, and the frame answering the window it sits in -- in the
    # application that window is `QVizMainWindow`, which is where `sessionApi`
    # lives; a test has no main window, so the frame is asked to name one.
    monkeypatch.setattr(gestures, '_ask',
                        lambda what, owner: ('from the screen', WORDS))
    monkeypatch.setattr(figure, 'window', lambda: FakeWindow(api),
                        raising=False)
    actionNamed(figure.pgPlotWidget.getViewBox().menu, THIS_WINDOW).trigger()

    page = os.path.join(reportFolder(), 'from the screen.html')
    assert os.path.isfile(page)
    text = open(page, encoding='utf-8').read()
    assert 'Curves of %s' % key in text
    assert WORDS in text and COMMENT_LABEL in text
    # The page spells a quantity the way the node names its data
    # (``getDataName``: ``magnetics.flux_loop[0].flux.data``), not the way the
    # tree displays it (``magnetics/flux_loop(0)/flux/data``) -- the label the
    # page is built from is ``_nodeLabel``, asked of the node itself.
    names = [session['nodes'][path].getDataName() for path in (FIRST, SECOND)]
    assert all(name in text for name in names), \
        'the page does not name the two traces it was asked about'

    # The prompt, on the same window, with no comment.
    answer = core.plot_report(figure_key=key, name='from the prompt')
    fromPrompt = open(answer['saved_to'], encoding='utf-8').read()
    assert COMMENT_LABEL not in fromPrompt, \
        'a page nobody commented on printed the label'

    # One writer: the two faces put the same table on the page, and each its
    # picture of the window.
    assert text[text.index('<table>'):text.index('</table>')] == \
        fromPrompt[fromPrompt.index('<table>'):fromPrompt.index('</table>')]
    assert 'data:image/png;base64,' in text and \
        'data:image/png;base64,' in fromPrompt

    # And the page the click wrote is the page the session's window shows.
    windows = [item for item in api.figureframes.values()
               if isinstance(item, QVizReportBrowser)]
    assert len(windows) == 1
    assert windows[0].selected() == page
    assert WORDS in windows[0].reader.toPlainText()


@pytest.mark.case
def test_a_case_view_hangs_its_two_lines_on_its_own_bar(session, monkeypatch):
    """The shot view builds the two lines itself, on the bar of the view that
    knows which case is meant -- and they answer about that view, whatever else
    is open."""
    view = session['view']
    menu = session['shotView'].reportMenu
    assert menu.title() == CASE_MENU
    assert labels(menu) == [THIS_TREE, THIS_CASE]

    core = RecordingCore()
    monkeypatch.setattr(gestures, 'coreFor', lambda owner: core)
    monkeypatch.setattr(gestures, '_ask',
                        lambda what, owner: ('the loaded tree', WORDS))
    actionNamed(menu, THIS_TREE).trigger()
    actionNamed(menu, THIS_CASE).trigger()

    assert [gesture for gesture, _ in core.askedFor] == ['case_report',
                                                         'case_ids_report']
    assert [args['uri'] for _, args in core.askedFor] == [session['uri'],
                                                          session['uri']]
