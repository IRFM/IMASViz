# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The API the plugin coder is given, in one place.

Two halves, because the two halves age differently. ``API_SUMMARY`` is
hand-written: the shape of a plugin, the rules that are not in any single
docstring (log through the case, refuse with ``ValueError``, never open a
dialog where nobody can answer), and the pointer to the detail. The detail
itself -- signatures and first paragraphs -- is **extracted** from the code
it describes, through ``extract_api_card``, the same way
``VizAnalysis.methods.card`` reads its own methods: a signature that
changes in a command changes here too, with no edit. ``api_reference`` joins
the two: the curated text of one section, then the cards of the names it
is about.

The coder asks for a section by name through the ``read_api_reference``
tool, and for the human how-to through ``read_howto``. The orchestrator
sees the summary only; it answers the coder's questions from the
specification, and the contract is the coder's to read.
"""

import importlib
import inspect
import os

# The summary both agents are given. Kept short on purpose: the detail
# lives in the sections, asked for by name. Every name it spells is one
# ``api_reference`` can extract a card for.
API_SUMMARY = """\
IMASViz plugin API, in brief.

Contract (module `imasviz.VizPlugins.VizPlugin`):
- A plugin class subclasses `VizPlugin` and declares exactly two things:
  `SCOPE` (where it is offered) and `ACTIONS` (what it offers), each a
  `QVizPluginScope` / tuple of `QVizPluginAction(key, label, run=...)`.
  `ACTIONS` is read while the class body runs, so every `run` callable
  must be defined before the class.
- Scopes: `IDS` (an IDS root; `ids=(...)`, empty means any root), `NODE`
  (a quantity; `where=` a predicate over the node), `CASE` (the case's
  own menu bar), `APP` (the application's menu bar), `FIGURE` (the
  right-click box of a window of curves). `CASE`/`APP`/`FIGURE` take no
  `ids=` or `where=`. A tuple of scopes is allowed. `FIGURE` is
  documented in the reference but refused for a user plugin: only
  shipped plugins are looked for there.
- Each action's `run(context)` receives one `QVizPluginContext`:
  `api` (always the session's own), `view` (the shot view, `None` for
  `APP`/`FIGURE`), `node` (the node under the gesture, `None` for
  `CASE`/`APP`/`FIGURE`), `figure` (the frame, for `FIGURE` only),
  `scope`, `occurrence`, and `answers` (`QVizPluginAnswers(occurrence,
  figureKey, time, reuse)`, `None` from a menu). Override `offered`
  (context) -> list of actions to offer a subset for one place.
- Refuse with `ValueError` and a reason in words; the framework puts it
  in the log of the case and hands it back. Log through
  `logging.getLogger(context.view.uri)`, never `print`. Open no modal
  dialog: while answers are handed in the user's place a modal is closed
  as it appears and the entry is refused by its title.
- Which occurrence to draw: `occurrenceToDraw(context, idsName)` --
  answers first, then the clicked node's occurrence, then the first the
  case holds; it refuses by name an occurrence the case does not hold.
  It is a function of the `VizPlugin` module, not a method: import it
  (`from imasviz.VizPlugins.VizPlugin import occurrenceToDraw`) and
  call it bare -- never `self.occurrenceToDraw(...)`.

Reading the case:
- `view.occurrences.occurrencesOf(idsName)` -- which occurrences the
  case holds. `QVizLoadOccurrence(view, idsName, occurrence,
  asynch=False).execute()` loads one into the tree (synchronously, or
  the tree walk that follows finds nothing). `api.LoadIDSData` /
  `api.IDSDataAlreadyFetched` are the same gesture in `Viz_API` form.
- `view.dataSource.get(idsName, occurrence)` reads the lazy IDS; a
  refusal raises `ValueError` naming the case, the dictionary and why.
- `QVizTreeNode`: `getIDSName()`, `getOccurrence()`, `getPath()`,
  `getParametrizedDataPath()` (leaves only), `getName()`, `isIDSRoot()`,
  `isOccurrenceEntry()`, `isStructure()`, `isArrayOfStructure()`,
  `is1D()`/`is0D()`/`is2D()`, `hasAvailableData()`, `getUnits()`,
  `getCoordinate(n)`. The tree is walked through `childCount()` /
  `child(row)` (QTreeWidgetItem), and `api.getAll_0D_1D_Nodes(node)`
  collects the 1D signals under a node.

Plotting (commands only -- never `McpGuiCore`):
- `QVizPlotOneNode(dataTreeView, treeNode, intoFigureKey=None,
  alongTime=None, tensor=False, figureKey=None, timeIndex=None,
  namedIndices=None)` -- one quantity, curve or picture by its axes;
  `execute()` returns the frame (None when refused); embed a figure it
  built with `api.addPlotWidgetToMDI(frame)` when `command.builtFigure`.
- `QVizPlotAsSlices(dataTreeView, all_DTV=True, intoFigureKey=None)` --
  the view's selection, one curve figure + one picture per 2D quantity.
- `QVizPlotAsTable(dataTreeView, all_DTV=False, plotAxis=None,
  configFile=None, configuration=None, figureKey=None, columns=None,
  rows=None, intoFigureKey=None)` -- one panel per quantity. With
  `configuration=`, quantities are named by path through
  `QVizConfigurationFile(kind=PLOT, quantities=[QVizQuantity(path,
  occurrence, None, None, uri), ...])` instead of the selection.
- `QVizPlotAsStacked(dataTreeView, all_DTV=False, plotAxis='TIME',
  figureKey=None, rows=None, intoFigureKey=None)` -- one panel per
  quantity on one shared abscissa; a quantity on another axis is refused
  by name.
- A window a plugin draws itself (not through these commands) is
  registered like a figure, mixes in `QVizClosableWindow` and answers
  `windowApi()`, and is stamped `frame.pluginWindow =
  QVizPluginWindow(uri=..., plugin=..., entry=..., ids=...,
  occurrence=..., time=...)` so a session can put it back.
"""


def extract_api_card(dotted):
    """One name's card, read off the code that computes it.

    ``dotted`` is a module path, optionally with an attribute chain
    (``module.Class.method``). The answer is the signature and the
    first paragraph of the docstring, plus where the name stands.
    A name that does not import answers as unavailable rather than
    raising: the tool that calls this must never kill the job.
    """
    parts = dotted.split('.')
    for split in range(len(parts) - 1, 0, -1):
        try:
            target = importlib.import_module('.'.join(parts[:split]))
        except Exception:
            continue
        try:
            for attr in parts[split:]:
                target = getattr(target, attr)
        except Exception:
            continue
        doc = inspect.getdoc(target) or ''
        summary = doc.split('\n\n')[0].strip() if doc else ''
        card = ['### %s' % dotted]
        try:
            card.append('signature: %s' % inspect.signature(target))
        except (TypeError, ValueError):
            pass
        if summary:
            card.append(summary)
        try:
            card.append('defined at %s:%d'
                        % (inspect.getsourcefile(target),
                           inspect.getsourcelines(target)[1]))
        except (OSError, TypeError):
            pass
        return '\n'.join(card)
    return '### %s\nunavailable: the name could not be imported.' % dotted


# Curated text per section, then the names whose cards follow it. The
# curated text says what to do and what not to do; the cards say what the
# names are. A section the coder has not asked for stays out of the
# prompt, which is the point of asking.
REFERENCE_SECTIONS = {
    'contract': (
        """\
The declarative contract, in full.

SCOPE is one `QVizPluginScope` or a tuple of them; ACTIONS is a tuple
of `QVizPluginAction`. The catalog calls `plugin.offered(context)` at
every menu build and offers what it returns, so `offered` is the place
to offer a subset for one scope and to refuse a place by raising
`ValueError` (the line is dropped and the reason logged). ACTIONS is
read while the class body runs: define every `run` callable before the
class, or the class body names something that is not there yet.

Keys are stable numbers: the menu, the session and the agent all
address a line by its key, so number actions in the order a user meets
them and never renumber one that exists. A label may be a string or a
callable taking the context (the Profiles entry spells the IDS in its
label that way).

FIGURE is a real scope -- a sub-menu on the right-click box of a
window of curves, titled by the plugin's `LABEL` -- but only shipped
plugins are looked for there: `figureMenuFor` walks
`RegisteredPlugins` alone. A user plugin declaring FIGURE builds and
imports fine and is offered nowhere. That is why generated plugins
refuse it; read the how-to for the shape anyway.""",
        ['imasviz.VizPlugins.VizPlugin.VizPlugin',
         'imasviz.VizPlugins.VizPlugin.QVizPluginScope',
         'imasviz.VizPlugins.VizPlugin.QVizPluginAction',
         'imasviz.VizPlugins.VizPlugin.QVizPluginContext',
         'imasviz.VizPlugins.VizPlugin.QVizPluginAnswers',
         'imasviz.VizPlugins.VizPlugin.QVizPluginWindow',
         'imasviz.VizPlugins.VizPlugin.occurrenceToDraw']),
    'context': (
        """\
What `run` sees, and where the occurrence comes from.

`context.api` is always the session's own `Viz_API`. `context.view` is
the shot view for IDS/NODE/CASE gestures and `None` for APP and FIGURE;
`context.node` is the node the gesture was made on (a root, an
occurrence entry, or a quantity) and `None` for CASE/APP/FIGURE;
`context.figure` is the frame for FIGURE only. `context.uri` and
`context.idsName` are properties over `view` / `node`.

`context.occurrence` is the first occurrence the case holds -- the
catalog fills it for every line, so it cannot tell a click on
`occurrence 1` from a click on the bare root. Use
`occurrenceToDraw(context, idsName)` instead: answers first, then the
clicked node's `getOccurrence()`, then the first held; it refuses by
name an occurrence the case does not hold. Import it from
`imasviz.VizPlugins.VizPlugin` and call it bare -- it is a module
function, not a `VizPlugin` method. `context.answers` is the
`QVizPluginAnswers` a session or a tool call handed in the user's
place (`occurrence`, `figureKey`, `time`, `reuse`); `None` from a menu.
Read it rather than asking again -- and refuse by name when an answer
you need is missing, because a dialog opened where nobody is there to
answer it stops the session.""",
        ['imasviz.VizPlugins.VizPlugin.QVizPluginContext',
         'imasviz.VizPlugins.VizPlugin.QVizPluginAnswers',
         'imasviz.VizPlugins.VizPlugin.occurrenceToDraw']),
    'nodes': (
        """\
Walking the tree a plugin was offered on.

A node is a `QVizTreeNode` (a `QTreeWidgetItem`). Roots answer
`isIDSRoot()` and `getIDSName()`; occurrence entries answer
`isOccurrenceEntry()` and carry their number in `getOccurrence()`;
structures and arrays of structures are folders (`isStructure()` /
`isArrayOfStructure()`); leaves answer `is1D()` / `is0D()` / `is2D()`
and `hasAvailableData()`. `getParametrizedDataPath()` is spelled only
on a leaf (`magnetics.flux_loop[i].flux.data`); on a folder it is
`None`, so fall back to `getName()` there. `getPath()` is the tree
path a `QVizQuantity` names.

Walk with `childCount()` / `child(row)`, or take the 1D signals under
a node in one call with `api.getAll_0D_1D_Nodes(node)` (it returns
`(children_id, children)`). A node the tree does not hold answers
nothing: a quantity named by path must be found in the tree as it
stands, and a path the tree does not hold is refused by name rather
than drawn from a guess.""",
        ['imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getIDSName',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getOccurrence',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getPath',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getParametrizedDataPath',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getName',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.isIDSRoot',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.isOccurrenceEntry',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.isStructure',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.isArrayOfStructure',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.is1D',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.is2D',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.hasAvailableData',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getUnits',
         'imasviz.VizGUI.VizTreeView.QVizTreeNode.QVizTreeNode.getCoordinate',
         'imasviz.Viz_API_plotting.QVizPlottingMixin.getAll_0D_1D_Nodes']),
    'loading': (
        """\
Loading an occurrence, and reading the IDS behind it.

`QVizLoadOccurrence(view, idsName, occurrence, asynch=False).execute()`
loads one occurrence into the tree, synchronously -- an asynchronous
load answers "no tree" to whatever walks the tree next. The
`Viz_API` spelling is `api.LoadIDSData(view, idsName, occurrence)` /
`api.IDSDataAlreadyFetched(view, idsName, occurrence)`, the same
gesture through the api. A plugin that only reads the IDS (no tree
walk) does not need the load at all: `view.dataSource.get(idsName,
occurrence)` returns the lazy IDS directly, cached by the data source,
and a refusal raises `ValueError` naming the case, the dictionary and
why. Occurrences are the case's answer, never the data dictionary's:
`view.occurrences.occurrencesOf(idsName)` (there is no
`getMaxOccurrences` on this IMAS-Python).""",
        ['imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence.QVizLoadOccurrence',
         'imasviz.Viz_API_plotting.QVizPlottingMixin.LoadIDSData',
         'imasviz.Viz_API_plotting.QVizPlottingMixin.IDSDataAlreadyFetched',
         'imasviz.VizDataSource.QVizIMASDataSource.QVizIMASDataSource.get']),
    'plotting': (
        """\
Drawing through the commands the tree's own gestures use.

`QVizPlotOneNode` draws one quantity and picks the frame by its axes
(one axis to a curve, two to a picture, a 0D quantity along time).
`execute()` returns the frame, or `None` when refused -- the reason is
already in the log of the case. Embed a figure the command built with
`api.addPlotWidgetToMDI(frame)` when `command.builtFigure` is true
(it returns the subwindow, so `subWindow.raise_()` brings it to the
front). `alongTime=True/False` reads along time / along the quantity's
own coordinate; `tensor=True` explores the array under sliders.

Several quantities on shared axes -- every flux loop of `magnetics`
on one curve figure, not one panel each -- is one `QVizPlotOneNode`
per quantity into the same figure: draw the first one, keep its
`frame.figureKey`, and pass `intoFigureKey=frame.figureKey` for each
of the rest. Only the first call builds (and embeds) a figure; the
rest add a trace to it. All the quantities must run along the same
abscissa -- a quantity on another axis is refused by name, so filter
first (for example `alongTime=True` for every one). The leaves to
overlay come from `api.getAll_0D_1D_Nodes(node)`, which returns
`(children_id, children)` for the node the gesture was made on.

`QVizPlotAsSlices` draws the view's selection (one shared curve figure
plus one picture per 2D quantity). `QVizPlotAsTable` draws one panel
per quantity -- from the selection, or from a `configuration=` naming
quantities by path (see the `configuration` section). `QVizPlotAsStacked`
draws one panel per quantity on one shared abscissa and refuses a
quantity read along another axis by name. All four return the frame(s)
or raise `ValueError` with the reason; none opens a dialog. Never use
`McpGuiCore` from a plugin: it is the agent's face, with a dispatcher
a plugin run does not have.""",
        ['imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode.QVizPlotOneNode',
         'imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsSlices.QVizPlotAsSlices',
         'imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsTable.QVizPlotAsTable',
         'imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsStacked.QVizPlotAsStacked',
         'imasviz.Viz_API_plotting.QVizPlottingMixin.addPlotWidgetToMDI']),
    'configuration': (
        """\
Naming quantities by path, instead of taking the selection.

`QVizPlotAsTable` accepts `configuration=` -- a `QVizConfigurationFile`
already built in memory, the same shape a `.pcfg` file holds:

    configuration = QVizConfigurationFile(
        kind=PLOT,
        quantities=[QVizQuantity(leaf.getPath(), occurrence, None, None,
                                 view.dataSource.uri) for leaf in leaves],
        abscissa=TIME if along_time else None,
        path='the %s IDS panel of occurrence %d' % (idsName, occurrence))
    frame = QVizPlotAsTable(view, plotAxis='TIME' if along_time
                            else 'DEFAULT', configuration=configuration,
                            columns=columns).execute()

`QVizQuantity` is the namedtuple `(path, occurrence, row, column, uri)`;
`row`/`column` place a panel in the table. A path the tree does not
hold is refused by name. This is the seam the Profiles panel uses to
draw a page of quantities.""",
        ['imasviz.VizGUI.VizConfigurations.QVizConfigurationFile.QVizConfigurationFile',
         'imasviz.VizGUI.VizConfigurations.QVizConfigurationFile.QVizQuantity']),
    'figures': (
        """\
Figure keys and the bookkeeping behind them.

Keys are allocated through the api, never by hand: `api.GetNextKeyForFigure(figureType)` for the next key of a kind, `api.FigureKeyFor(figureType, figureKey)` when a session names one (it refuses a key a live window already holds). `api.GetFiguresKeys(figureType)` lists the open ones. A frame a plugin registers itself sets `frame.figureKey` and is put in `api.figureframes` before it is shown, so the *Windows* menu and the case gestures reach it. `api.openWindowOfPluginEntry(uri, plugin, entry, occurrence, time, ids_name)` answers the window a previous run of one entry left standing -- the agent's reuse lookup.""",
        ['imasviz.Viz_API_figures.QVizFigureRegistryMixin.GetNextKeyForFigure',
         'imasviz.Viz_API_figures.QVizFigureRegistryMixin.FigureKeyFor',
         'imasviz.Viz_API_figures.QVizFigureRegistryMixin.GetFiguresKeys',
         'imasviz.Viz_API_figures.QVizFigureRegistryMixin.openWindowOfPluginEntry']),
    'window': (
        """\
A window a plugin draws itself, outside the MDI area.

When a plugin draws its own top-level window (a panel, a matplotlib
chart) instead of going through the plot commands, three things make
it behave like the rest of the application:

1. Mix in `QVizClosableWindow` and answer `windowApi()` with the api
   the window is registered in -- the close box then hides it and
   keeps its key (or closes it for good under
   `Close_button_deletes=1`) instead of leaving a window no menu can
   bring back.
2. Stamp the frame: `frame.pluginWindow = QVizPluginWindow(uri=...,
   plugin=<registered name>, entry=<action key>, ids=<ids>,
   occurrence=<occurrence>, time=<instant or None>)`. The stamp is
   what a session writes, and what a second ask finds.
3. On a second ask (`answers is not None and answers.reuse`), do not
   draw a second window: put the standing one back on screen
   (`api.setWindowVisible(frame, True)`, `frame.raise_()`), or clear
   the previous drawings first if the window re-reads the case.

Example (a top-level panel that shows a number, registered like a
figure):

    from PySide6.QtWidgets import QMainWindow, QLabel
    from imasviz.Viz_API import QVizClosableWindow
    from imasviz.VizPlugins.VizPlugin import QVizPluginWindow, \
        occurrenceToDraw

    class MyPanel(QVizClosableWindow, QMainWindow):
        def __init__(self, api, uri, idsName, occurrence):
            super().__init__()
            self.api = api
            self.setWindowTitle('My panel')
            self.setCentralWidget(QLabel('hello', self))
            self.figureKey = api.GetNextKeyForFigure('Plot')
            api.figureframes[self.figureKey] = self
            self.pluginWindow = QVizPluginWindow(
                uri=uri, plugin='MyPlugin', entry=0, ids=idsName,
                occurrence=occurrence)
            self.show()

        def windowApi(self):
            return self.api

    def _run(self, context):
        occurrence = occurrenceToDraw(context, 'equilibrium')
        panel = MyPanel(context.api, context.view.uri, 'equilibrium',
                        occurrence)
        return panel""",
        ['imasviz.Viz_API_chrome.QVizClosableWindow',
         'imasviz.VizPlugins.VizPlugin.QVizPluginWindow']),
}

# The human how-to, read by name through `read_howto`. The coder reads
# the how-to the way a human would; the reference above is the API
# summary, the how-to is the worked example.
HOWTO_FILES = {
    'getting_started': 'doc/source/howto/plugins/plugin_getting_started.rst',
    'several_functionalities':
        'doc/source/howto/plugins/plugin_providing_several_functionalities.rst',
    'introduction': 'doc/source/howto/plugins/plugin_introduction.rst',
}


def api_reference(section=None):
    """The API reference, one section at a time.

    Without a section, the list of sections and what each covers.
    With one, its curated text followed by the cards of the names it
    is about, extracted from the code. An unknown section is refused
    by name, listing the sections there are.
    """
    if not section:
        lines = ['Sections, asked for by name:', '']
        for name in REFERENCE_SECTIONS:
            text, _targets = REFERENCE_SECTIONS[name]
            first = text.strip().split('\n\n')[0].strip().split('\n')[0]
            lines.append('- %s: %s' % (name, first))
        return '\n'.join(lines)
    if section not in REFERENCE_SECTIONS:
        raise ValueError('no API reference section %r; the sections are %s'
                         % (section, ', '.join(REFERENCE_SECTIONS)))
    text, targets = REFERENCE_SECTIONS[section]
    parts = [text.strip()]
    for dotted in targets:
        parts.append('')
        parts.append(extract_api_card(dotted))
    return '\n'.join(parts)


def howto_reference(name=None):
    """One how-to of the manual, read by name.

    Without a name, the list of how-tos there are. The text is the
    manual's own, read from the repository; a missing file answers as
    unavailable rather than raising.
    """
    if not name:
        return 'How-tos, asked for by name:\n' + '\n'.join(
            '- %s: %s' % (key, path) for key, path in HOWTO_FILES.items())
    if name not in HOWTO_FILES:
        raise ValueError('no how-to %r; the how-tos are %s'
                         % (name, ', '.join(HOWTO_FILES)))
    root = os.environ.get('VIZ_HOME') or os.getcwd()
    path = os.path.join(root, HOWTO_FILES[name])
    try:
        with open(path, encoding='utf-8') as handle:
            return handle.read()
    except OSError as error:
        return 'unavailable: %s could not be read (%s)' % (path, error)
