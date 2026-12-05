# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The report asks of the application: the menu lines, and the gestures behind them.

Until now a report existed only on the faces that take a prompt: the agent, the
page, the line. A user of the application could draw every curve of a case and
never learn that the same session can put them on a page. This module is that
missing path, and it adds no second writer -- every line here answers one of
the three gestures that already write a page (``plot_report``, ``case_report``,
``case_ids_report``), so the page a click produces and the page a prompt
produces are the same page, from the same module, with the same tables.

The lines sit where their question belongs, which is not one place:

* the right click of a window of curves -- the question is *this window*, and
  the window is under the cursor;
* the menu bar of a case view -- the question is *this case*, and the view is
  the only thing that knows which case "this" is when several are open;
* the *File* menu -- the question is *the pages that already exist*, and that
  belongs on the bar that is on screen whatever the user is looking at, beside
  the session entries it is the same kind of ask as.

The window each line reaches is the session's own api, asked of the window it
was built on and never rebuilt: ``Viz_API`` is not a singleton, and a second
bookkeeping writes a report about windows nothing displays.

Two rules the lines keep, both already the house rule:

* **a refusal is named, not raised.** The gesture behind a menu line can
  refuse -- no session, a window that is not one of the session's, a tree with
  no curve loaded, a folder that cannot be written. The reason goes to the log
  panel; a ``ValueError`` out of a slot would leave the user with a traceback
  and a menu that looks broken.
* **the frame is held weakly.** A QAction lives in a menu the frame owns, so a
  slot closing over the frame is a cycle through a Qt widget, and that is the
  shape that frees a widget on the cyclic collector while Qt still owes it a
  paint event (``QVizPluginCatalog.figureMenuFor`` measures it).
"""

import logging
import weakref

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu

#: The sub-menu of the *File* menu. ``…`` because it opens a choice rather than
#: doing the thing -- the same spelling as *Load session* beside it.
REPORTS = 'Reports…'
#: One line per page, newest first, and past that many the list stops being a
#: menu. The window is the browser; the sub-menu is the shortcut.
MAX_LISTED = 12
MORE = 'All the reports…'

#: The line on the right click of a window of curves.
THIS_WINDOW = 'Report this window…'
#: The two lines of a case view's bar.
THIS_TREE = 'Report the loaded tree…'
THIS_CASE = 'Report the IDSs of this case…'
#: The title of the menu those two sit under, on the view's own bar.
CASE_MENU = 'Report'


def log(reason):
    """A refusal, in the log panel -- where a user reads why nothing happened."""
    logging.getLogger('logPanel').error('reports: %s' % reason)


# ------------------------------------------------------------------- sessions


def sessionApiOf(owner):
    """The api of the session ``owner`` belongs to, or None.

    A frame's ``window()`` is the application window, which is where the api of
    the session lives -- reached through ``sessionApi``, the same call the
    *Windows* menu, the agent panel and the notes menu use. A frame that is not
    in a window (a probe, a test) answers None, which is a refusal, not a
    crash.
    """
    window = owner
    getter = getattr(window, 'sessionApi', None)
    if getter is None:
        window = owner.window() if hasattr(owner, 'window') else None
        getter = getattr(window, 'sessionApi', None)
    return getter() if callable(getter) else None


def windowOf(owner):
    """The application window ``owner`` sits in, or None."""
    getter = getattr(owner, 'sessionApi', None)
    if getter is not None:
        return owner
    return owner.window() if hasattr(owner, 'window') else None


def coreFor(owner):
    """The core that carries the report gestures for ``owner``'s session.

    Built on the session's api, so the window the report is about, the case it
    names and the log it writes to are the ones on screen. None when the owner
    is not in a session -- and the caller says so out loud rather than writing
    a page about nothing.
    """
    api = sessionApiOf(owner)
    if api is None:
        return None
    from imasviz.VizAgent.core import McpGuiCore

    return McpGuiCore(main_window=windowOf(owner), api=api)


# ------------------------------------------------------------------ the asks


def reportFigure(frame):
    """*Report this window…* -- the curves of the window the click was made on.

    The frame is turned into the key the page is titled by (``figureKeyOf``),
    because a report names the window the *Windows* menu names -- and the
    screenshot, the trace count and the refusal message all come back keyed.
    """
    if frame is None:
        return None
    core = coreFor(frame)
    if core is None:
        log('%s: that window is in no session, so there is nothing to report '
            'about it.' % THIS_WINDOW)
        return None
    try:
        key = core.figureKeyOf(frame)
    except ValueError as error:
        log('%s: %s' % (THIS_WINDOW, error))
        return None
    name, comment = _ask('The curves of %s.' % key, frame)
    if name is None:
        return None
    return _write(core, 'plot_report', {'figure_key': key, 'name': name,
                                        'comment': comment}, frame)


def reportCase(view, ids=False):
    """A case view's line: the loaded tree, or the IDSs the case holds.

    ``ids`` picks the second of the two, and the two are different questions:
    one lists the curves the view has loaded, with their statistics, and the
    other lists what the case *holds* -- every IDS its dictionary declares, how
    many occurrences, and the header of each loaded one. The first refuses when
    nothing is loaded, and says so in the words the view's own log carries.
    """
    if view is None:
        return None
    core = coreFor(view)
    if core is None:
        log('%s: that view is in no session, so there is nothing to report '
            'about it.' % CASE_MENU)
        return None
    uri = getattr(view, 'uri', None)
    gesture = 'case_ids_report' if ids else 'case_report'
    line = THIS_CASE if ids else THIS_TREE
    name, comment = _ask('%s\n%s' % (line, uri), view)
    if name is None:
        return None
    return _write(core, gesture, {'uri': uri, 'name': name,
                                  'comment': comment}, view)


def _ask(what, owner):
    """The name and the words, or ``(None, None)`` when the hand stopped.

    Asked through the module name so a test can answer in the user's place the
    way a session replay answers an agent's arguments, without opening a modal
    window on a thread that has nobody to press a button.
    """
    from imasviz.VizGUI.VizReport.QVizReportAsk import QVizReportAsk

    answers = QVizReportAsk.ask(what, owner)
    return answers if answers is not None else (None, None)


def _write(core, gesture, args, owner):
    """The gesture, its refusal named, and the page it wrote shown.

    Only ``ValueError`` is caught: that is what a refusal of the application
    costs (a window with nothing to stat, a name that names a place, a folder
    that cannot be written). Anything else is a fault in the code and has to
    reach the traceback, not a line in a log the user reads as an answer.
    """
    try:
        answer = getattr(core, gesture)(**args)
    except ValueError as error:
        log('%s' % error)
        return None
    showPage(owner, answer['saved_to'])
    return answer


# ------------------------------------------------------------------- reading


def browserFor(owner, create=True):
    """The reports window of the session, reused rather than rebuilt.

    Reached through the session's api the way ``QVizNotesMenu`` reaches its
    notebook: the window is registered in ``figureframes``, so it is on the
    *Windows* menu, and a second one would be a second list of one folder and
    a second line naming it.
    """
    api = sessionApiOf(owner)
    from imasviz.VizGUI.VizReport.QVizReportBrowser import QVizReportBrowser
    from imasviz.VizUtils import FigureTypes

    frames = getattr(api, 'figureframes', {}) or {}
    prefix = FigureTypes.REPORTVIEWTYPE
    for key, frame in list(frames.items()):
        if key.startswith(prefix) and isinstance(frame, QVizReportBrowser):
            frame.show()
            frame.raise_()
            return frame
    if not create:
        return None
    window = QVizReportBrowser(main_window=windowOf(owner), api=api)
    window.show()
    return window


def showPage(owner, path):
    """The page just written, on screen -- the answer to the click that asked
    for it."""
    window = browserFor(owner)
    if window is None:
        return None
    window.openPath(path)
    return path


def openPage(owner, path):
    """A page named on the *File* sub-menu: opened in the session's window."""
    return showPage(owner, path)


# ---------------------------------------------------------------- the menus


def reportPages():
    """The pages of the reports folder, newest first -- as a list, always.

    Asking this **before** a menu is built is what keeps an empty folder from
    costing a menu: the folder is named by the same function the writers use, and
    a folder that cannot be named is said in the log panel and answers no page,
    which for the question a menu asks is the same answer as an empty one.
    """
    from imasviz.VizGUI.VizReport.QVizReportBrowser import pagesIn

    try:
        from imasviz.VizAgent.report_document import reportFolder
        return pagesIn(reportFolder())
    except ValueError as error:
        log(str(error))
        return []


def hangPages(menu, windowRef, pages):
    """Hang those pages on ``menu``, newest first; answer how many lines.

    Split out of ``fillReportsMenu`` because a caller that has not decided to
    fill anything must not have to build a menu first to find out. A ``QMenu``
    needs its parent at birth -- a sub-menu no Python reference and no parent
    holds dies with the wrapper that made it, which is how a line ends up with
    nothing behind it -- and a sub-menu built and then refused stays a child of
    the menu: ``deleteLater`` is not delivered by ``processEvents`` on this Qt, so
    every opening would leave one more, invisible and unreachable.

    Past ``MAX_LISTED`` the menu stops and says where the rest is, because a menu
    a hand has to scroll is not a menu.
    """
    for page in pages[:MAX_LISTED]:
        action = QAction(page['name'], menu)
        action.setToolTip(page['path'])
        action.triggered.connect(
            lambda checked=False, path=page['path']: _openFrom(windowRef, path))
        menu.addAction(action)
    if len(pages) > MAX_LISTED:
        action = QAction('%s (%d more)' % (MORE, len(pages) - MAX_LISTED),
                         menu)
        action.triggered.connect(lambda checked=False: _browse(windowRef))
        menu.addAction(action)
    return min(len(pages), MAX_LISTED) + (1 if len(pages) > MAX_LISTED else 0)


def fillReportsMenu(menu, windowRef):
    """Hang the pages of the folder on ``menu``; answer how many lines.

    ``windowRef`` is a callable giving the application window -- the *File*
    menu's own weak reference. A sub-menu is filled on every opening, so a page
    written a minute ago is on the list without restarting, the way the *Load
    session* list beside it is.

    Answering the count is what lets the caller avoid an empty sub-menu on the
    bar: no page on disk is not an empty list to look at, it is nothing to
    offer. A caller that has not built its sub-menu yet asks ``reportPages``
    first, and only hangs one over the pages there are.
    """
    return hangPages(menu, windowRef, reportPages())


def _openFrom(windowRef, path):
    window = windowRef()
    if window is None:
        return None
    return openPage(window, path)


def _browse(windowRef):
    window = windowRef()
    if window is None:
        return None
    return browserFor(window)


def addReportEntry(frame, menu):
    """Hang *Report this window…* on a window of curves; answer the action.

    Called by the frame itself, beside the two other lines the manual
    documents on that right click (*Error Bars*, *Configure Plot*). The lambda
    holds a ``weakref`` to the frame: the menu is the view box's, the view box
    is the frame's child, and a slot closing over the frame is the cycle that
    ``test_58`` measures as a frame surviving its last ``del``.
    """
    ref = weakref.ref(frame)
    action = QAction(THIS_WINDOW, menu)
    action.triggered.connect(lambda checked=False: reportFigure(ref()))
    menu.addAction(action)
    return action


def addCaseReportEntries(menuBar, view):
    """Hang the *Report* menu on a case view's bar; answer the menu.

    Two lines, on the bar of the view that knows which case is meant: with
    several case views open, *this case* is only ever answered by the view the
    gesture was made on. The menu is built once with the bar -- a QMenu that no
    Python reference and no bar holds dies before it can be clicked -- and the
    two lines are hung on it the same way, each holding the view weakly.
    """
    ref = weakref.ref(view)
    menu = QMenu(CASE_MENU, menuBar)
    for title, ids in ((THIS_TREE, False), (THIS_CASE, True)):
        action = QAction(title, menu)
        action.triggered.connect(
            lambda checked=False, which=ids: reportCase(ref(), which))
        menu.addAction(action)
    menuBar.addMenu(menu)
    return menu
