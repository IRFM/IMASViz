# __init__.py
"""The reports of the session: the box that asks for a page, the window that
reads the pages on disk, and the menu lines that write them.

The names are re-exported one by one, the way the package does everywhere
(``from .QVizLogger import QVizLogger``), and not with ``import *``: a star import
also drags every Qt name those modules import into the package namespace. One
consequence to know before reaching for a name here -- the module
``QVizReportBrowser`` holds a class of that same name, so the re-export rebinds
the **package attribute** to the class. Anything that needs the module itself (a
test replacing the desktop hand-off its window makes, for one) asks it through
``importlib.import_module``.
"""
from .QVizReportAsk import QVizReportAsk
from .QVizReportBrowser import QVizReportBrowser, pagesIn
from .QVizReportGestures import (CASE_MENU, MAX_LISTED, MORE, REPORTS,
                                 THIS_CASE, THIS_TREE, THIS_WINDOW,
                                 addCaseReportEntries, addReportEntry,
                                 browserFor, coreFor, fillReportsMenu,
                                 hangPages, log, openPage, reportCase,
                                 reportFigure, reportPages, sessionApiOf,
                                 showPage, windowOf)
