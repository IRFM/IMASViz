
# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

import os
import logging
import re
from PySide6 import QtGui


class FigureTypes:
    TABLEPLOTTYPE = "TablePlotView:"
    STACKEDPLOTTYPE = "StackedPlotView:"
    PROFILESPLOTTYPE = "PlotView:"
    # The frames drawn through the axes model keep their own prefixes: the
    # "add to this figure" entries build their curves through another path and
    # would be handed a frame they do not know how to fill. Separate namespace,
    # same registry. Two prefixes died with the frames that produced them: the
    # legacy image frame's "Image:", and the "Figure:" one the legacy widget
    # handed out. A second namespace for one kind of window is two *Windows* menu
    # entries and one window the "add to" entries cannot fill; a namespace with
    # no frame left behind it is a *Windows* menu group that can never be filled.
    CURVEPLOTTYPE = "Plot"
    IMAGEPLOTTYPE = "Image"
    # The window the Equilibrium plugin builds is a figure like the others: it is
    # registered in `figureframes`, so the *Windows* menu and its *Delete*
    # sub-menu reach it. It is not drawn through the axes model, so it keeps its
    # own prefix: the "add this quantity to that figure" entries offer figures
    # kind by kind, and none of them fills a matplotlib window. Like the
    # Profiles panel it serves the case of the shot view it was opened from,
    # with a `None` node in `figToNodes` -- neither draws a curve of its own.
    EQUILIBRIUMPLOTTYPE = "EquiPlotView:"
    # The flux-surface row of the application's own equilibrium read
    # (`QVizEquilibriumFigure`): one frame per named instant, in the
    # application's own drawing style. Like the Equilibrium overview window it
    # keeps its own prefix, because it does not draw a curve through the axes
    # model the "add this quantity to that figure" entries offer -- that is the
    # prefix's contract, and a kind that none of them fills stays a namespace
    # of its own. Registered in `figureframes`, the *Windows* menu, its
    # *Delete* sub-menu, the sessions and the screenshots reach it like any
    # other.
    EQUISURFACES = "EquiSurfaces:"
    # The equilibrium overlaid with a quantity, and that quantity over flux and
    # time (`QVizEquilibriumProfileFigure`): the flux surfaces of a slice
    # coloured by the quantity at each level, beside its (normalised flux, time)
    # field. It does not draw a curve through the axes model either -- the
    # surface is the IDS-object read and the field is a per-slice read -- so,
    # like its two equilibrium siblings, it keeps its own prefix. The *Windows*
    # menu and its *Delete* sub-menu reach it in the same way, which is what the
    # line in MENU_ORDER is for.
    EQUIPROFILE = "EquiProfile:"
    # The wavelet coherence of two signals (`QVizArrayImagePlot`): the picture
    # of one computed array, not a leaf the case holds. It does not draw a
    # curve through the axes model the "add this quantity to that figure"
    # entries offer -- there is no node behind it -- so, like its equilibrium
    # siblings, it keeps its own prefix. Registered in `figureframes`, the
    # *Windows* menu, its *Delete* sub-menu, the sessions and the screenshots
    # reach it like any other.
    COUPLINGPLOTTYPE = "CouplingImage:"
    # The Pearson coupling map (`viz_pearson.VizPearsonCoupling`): one
    # matplotlib picture per phase of the shot, the sliding correlation of
    # every probe of an array of structures against one reference signal. It
    # does not draw a curve through the axes model -- the pictures are
    # computed arrays, not leaves the case holds -- so, like its coupling
    # sibling, it keeps its own prefix. Registered in `figureframes`, the
    # *Windows* menu, its *Delete* sub-menu, the sessions and the screenshots
    # reach it like any other.
    PEARSONPLOTTYPE = "PearsonView:"
    # The GGD grid fields of the `edge_profiles` IDS (`viz_edge_profiles.
    # edgeprofiles`): one field of one slice, drawn on the poloidal grid.
    # It is not drawn through the axes model either -- the picture is the
    # IDS object's own grid, read per slice -- so, like its equilibrium
    # siblings, it keeps its own prefix. The *Windows* menu and its *Delete*
    # sub-menu reach it in the same way.
    EDGEPROFILESPLOTTYPE = "EdgeProfilesView:"
    # The agent panel is a window like the others: it is registered in
    # `figureframes`, so the *Windows* menu and its *Delete* sub-menu reach it.
    # It is not a figure (it draws no curves), so it keeps its own prefix.
    AGENTTYPE = "Agent:"
    # The notes window (the two journals, personal and shared) is a window like
    # the agent: it is registered in `figureframes`, so the *Windows* menu and
    # its *Delete* sub-menu reach it. It is not a figure (it draws no curves of
    # a case), so it keeps its own prefix -- the same reason the agent panel
    # does, and the same rule that keeps a namespace with no frame behind it
    # from becoming an empty *Windows* menu group.
    NOTESTYPE = "Notes:"
    # The reports window (the pages under `~/.imasviz/reports`, read inside the
    # application) is a window like the agent and the notes: registered in
    # `figureframes`, so the *Windows* menu and its *Delete* sub-menu reach it.
    # It is not a figure -- it draws nothing, it reads a file -- so it keeps its
    # own prefix, and it is the one window a report gesture opens rather than a
    # window a report writes: the page is on disk before this shows it.
    REPORTVIEWTYPE = "ReportView:"

    # Every kind of figure the commands can draw, in menu order: the label the
    # user reads (it is what the window title shows -- `figureDisplayHeading`
    # answers the same word for a key of the same kind), the icon named in
    # GlobalIcons, and the prefix its key carries. The *Windows* menu and its
    # *Delete* sub-menu iterate this, because a kind missing here is a window the user has
    # no way left to close -- and a kind listed here that no command draws any
    # more is a sub-menu that can never be filled.
    MENU_ORDER = (('TablePlotView', 'TPV', TABLEPLOTTYPE),
                  ('StackedPlotView', 'SPV', STACKEDPLOTTYPE),
                  ('Profiles', 'Profiles', PROFILESPLOTTYPE),
                  ('Plot', 'Figure', CURVEPLOTTYPE),
                  ('Image', 'Image', IMAGEPLOTTYPE),
                  ('Equilibrium', 'Figure', EQUILIBRIUMPLOTTYPE),
                  ('EquiSurfaces', 'Figure', EQUISURFACES),
                  ('EquiProfile', 'Figure', EQUIPROFILE),
                  ('Coupling', 'Figure', COUPLINGPLOTTYPE),
                  ('Pearson', 'Figure', PEARSONPLOTTYPE),
                  ('EdgeProfiles', 'Figure', EDGEPROFILESPLOTTYPE),
                  ('Agent', 'Agent', AGENTTYPE),
                  ('Notes', 'Notes', NOTESTYPE),
                  ('Reports', 'Report', REPORTVIEWTYPE))

class UserInputs:
    inputs = None
    enable = False
    def setUserInputs(self, userInputs):
        UserInputs.inputs = userInputs

class Imas_Viz_Options:

    HIDE_EMPTY_SIGNALS = False
    HIDE_OBSOLESCENT_NODES = False


class PlotTypes:
    STACKED_PLOT = "STACKED_PLOT"
    TABLE_PLOT = "TABLE_PLOT"
    SIMPLE_PLOT = "SIMPLE_PLOT"
    PREVIEW_PLOT = "PREVIEW_PLOT"


class GlobalColors:
    """The colours the *interface* is painted with -- tree text, selection, the
    documentation panel -- through the preferences file.

    The eighteen `*_HEX` strings this class used to carry existed for one
    consumer: `getRGBColorList()`, which walked `GlobalColors.__dict__` to build
    the list a curve was drawn with, blue first because that walk happened to put
    `BLUE_HEX` first. Nothing draws a curve from this class any more -- a curve
    asks `QVizCurveColors`, which names its colours and picks them against the
    ground the window paints -- so the hex table and the walk are gone.
    """
    from PySide6.QtGui import QBrush, QColor

    BLUE = QBrush(QColor('#0000ff'))
    RED = QBrush(QColor('#ff0000'))
    BLACK = QBrush(QColor('#000000'))
    CYAN = QBrush(QColor('#00ffff'))
    LIGHT_CYAN = QBrush(QColor('#cce5ff'))
    LIGHT_GREY = QBrush(QColor('#d3d3d3'))

    def getAvailableColorForNodes(index):
        availableColors = []
        availableColors.append(GlobalColors.BLUE)
        availableColors.append(GlobalColors.RED)
        availableColors.append(GlobalColors.BLACK)
        availableColors.append(GlobalColors.CYAN)
        availableColors.append(GlobalColors.LIGHT_CYAN)
        availableColors.append(GlobalColors.LIGHT_GREY)
        return availableColors[index]


class QVizPreferences:

    userPreferencesInitialized = False
    SelectionColor = None
    ColorOfNodesContainingData = None
    Allow_data_to_be_plotted_with_different_units = 0
    Ignore_GGD = 1
    # Whether IMASViz writes the session it is closed with -- and offers it back
    # at the next start. Off: a run that ends leaves nothing behind on the disk,
    # and the next run asks nothing. The *File* menu saves whenever asked.
    Auto_save_session = 0
    Show_only_tensors_rank_ge_1 = 0
    # What the shot view does with the nodes the case holds no data at. The
    # walk mirrors the data dictionary, so it meets every leaf it declares,
    # filled or not, and building them all is the wall a load-all spends mostly
    # on. 0 (the default) prunes: the filled-paths oracle (``list_filled_paths``)
    # answers which families hold data, and a leaf whose family the oracle does
    # not name is left out of the tree before it is built. 1 builds every node
    # but leaves the unread ones plain, the read that would only answer they are
    # empty being skipped. An oracle that cannot be asked -- an occurrence the
    # case does not hold, a source that is not the IMAS one -- answers no
    # opinion, and the tree is built as the dictionary alone declares it.
    Show_empty_nodes = 0
    # Which of the two themes the application is dressed with -- see
    # ``VizGUI/VizGuiCustomization/QVizStyle.py``, which holds both palettes and
    # is what refuses a name it does not wear. Light is the default: the tool is
    # used on a desktop in a lit room, and it is what the manual's screenshots
    # were taken on.
    Theme = 'light'
    # Plugins the user has switched off (comma-separated names).
    # Empty (the default) = nothing disabled = every plugin stays active.
    # A name the application does not ship is refused by name; the rest of
    # the list keeps its meaning.
    Disabled_bricks = ''
    # What the box in the corner of a window title bar is worth. Off (the
    # default): it takes the window off the screen and keeps it -- the *Windows*
    # menu still names it, unchecked, and clicking the line puts it back. On: it
    # closes the window for good, out of the bookkeeping and out of the session.
    # Hiding is the default because a figure costs a read of the case to redraw,
    # and the box is where a user reaches for "get this out of my way" far more
    # often than for "throw it away".
    Close_button_deletes = 0
    # Whether a one-dimensional answer drawn on screen is reduced to one
    # sample per pixel of the viewport by LTTB (VizAnalysis/lttb.py) before
    # the frame stores it. On (the default): a history of 17 344 samples
    # costs one polyline per pixel instead of one per sample, and a zoom
    # re-reads on the window the view shows. Off: every drawing read
    # answers the history whole, at whatever cost that is. An explicit
    # `max_points` asked by a caller still wins either way, so a value
    # read is never reduced by this option either way.
    Downsample_curves = 1
    # Whether the fast Zarr backend (the ``imas_fast_data_access`` package)
    # carries the IDS named in ``Zarr_ids`` instead of the Access Layer's
    # own reading. Off (the default): every IDS is read through imas-core,
    # as it always was. On: those IDS are serialised into a Zarr store the
    # first time they are asked for, and read back from it -- a serialisation
    # that costs once per IDS and occurrence and a read that is then fast.
    # A backend that cannot be used -- the package absent, the store not
    # writable, a serialisation refused -- falls back to imas-core for that
    # read and says so in the log of the case; the switch never stops a
    # load. The switch is read when a case is opened, so a change takes
    # effect for the next case, not for the one already open.
    Zarr_backend = 0
    # The folder of the Zarr store, ``~`` expanded. The default is the
    # application's own state folder, beside ``preferences`` and the
    # ``.pcfg`` files; a relative path is taken from the folder the
    # application was started in.
    Zarr_cache_dir = '~/.imasviz/cache'
    # The total size the store may grow to before its least recently used
    # cases are evicted, in bytes. The default is 2 GiB, spelled in the
    # file as ``2GB``; ``cacheSize`` reads the human spellings the CLI
    # of the package answers with.
    Zarr_cache_bytes = 2 * 1024 ** 3
    # The IDS, by base name, the fast backend carries when it is switched
    # on -- ``equilibrium`` and ``edge_profiles``, the slow ones. Every
    # occurrence of a named IDS is carried, serialised on demand one
    # occurrence at a time; an IDS not named here is always read through
    # imas-core. The file spells a comma-separated list, as
    # ``Disabled_bricks`` does.
    Zarr_ids = 'equilibrium,edge_profiles'
    # How the MDI area lays its windows out -- windows, tabs, a tile grid, or a
    # cascade -- answered by the *Disposition* sub-menu of the *Windows* menu,
    # and read back at start-up to lay the area the first case is opened on.
    # Windowed is the default, and the only state the area opens in when no
    # choice is read: a pile of titled windows is the state a case is opened
    # into, and a line nobody wrote keeps the case where it was.
    Mdi_view_mode = 'windowed'
    LAYOUT_MODES = ('windowed', 'tabbed', 'tiled', 'cascaded')
    # The start window's list of local shots: which field it is laid out by,
    # in which sense, and which of the two protocols it shows. The field is one
    # of SORT_KEYS -- the user picks it with the *Sort by* box, and the arrow
    # beside it its sense -- and, whatever key is chosen, the shots are already
    # read in the order database, backend, shot, run, so an unchosen key answers
    # that order rather than nothing. The defaults are ``database`` and
    # ``asc`` -- the field the list used to be laid out by and the sense the
    # scanner spells it in -- so a run that has never chosen a sort sees the
    # list as it always was, with only shot and run read as numbers where they
    # used to read as words (12 before 999, not 999 before 54924... the point is
    # the number, in the number's order).
    Uri_list_sort_key = 'database'
    SORT_KEYS = ('uri', 'database', 'backend', 'shot', 'run')
    Uri_list_sort_direction = 'asc'
    SORT_DIRECTIONS = ('asc', 'desc')
    # Both on by default: a case a user holds locally is a case they expect to
    # see, and hiding half of them is a choice the user makes at the two boxes,
    # not a state the list starts in. They cannot both be read as off -- the
    # list is *which kind of case to open*, and an empty one is a place to look
    # at that shows nothing, so the selector refuses to uncheck the last one.
    # ``Uri_list_filter_MDSplus`` carries ``MDS+`` by a name Python allows in an
    # identifier, and the file line spells that same name -- ``MDSplus``, like
    # the identifiers the rest of this file keys on -- never the ``+``.
    Uri_list_filter_HDF5 = 1
    Uri_list_filter_MDSplus = 1
    # How the start window's list rows are shown. ``uri`` (the default) shows
    # each case as the URI it is opened with; ``parsed`` shows the backend,
    # database, shot and run the scanner read out of it. The box that offers
    # the two is what a user reaches for to switch them, and the choice is
    # remembered so the next session opens on the shape the user last wanted --
    # which is the point of a separate preference rather than a hard default.
    Uri_list_view = 'uri'
    URI_LIST_VIEWS = ('uri', 'parsed')
    # The in-app agent: the LLM endpoint, the model, and the (optional) key.
    # The local LLM server is the default: it is the stack the node already
    # runs, and it needs no key. The model is named so a fresh install drives
    # gestures without a preferences file; a model left empty is read from
    # `/v1/models` at first use (its first entry). A key named is sent as
    # `Authorization: Bearer`; an empty one is not.
    AgentLLMEndpoint = 'http://127.0.0.1:11434/v1'
    AgentLLMModel = 'qwen3.8:27b'
    AgentLLMApiKey = ''
    # The plugin-coding orchestrator's model. It shares the chat endpoint
    # and key above -- only the model differs, because turning a prompt
    # into a specification and answering the coder's questions is a
    # different job from writing code. Empty means the coder's model
    # (AgentLLMModel), so a fresh install needs no new line.
    AgentOrchestratorLLMModel = ''
    # Whether *Create plugin with agent...* is on the *File* menu at all.
    # Experimental, and off by default: the coding agent writes real files
    # into the user's plugins folder, so the entry stays hidden until the
    # user opts in. 1 puts the line on the menu; 0 (the default) leaves it
    # out entirely -- the feature is not offered, not greyed.
    AgentPluginCodingEnabled = 0
    # The embeddings endpoint: the journal search ranks by this when it
    # is named in the preferences, and by keyword when it is not. It is
    # the OpenAI-compatible /embeddings of a llama-server (--embeddings)
    # or an Ollama that serves an embedding model -- not the chat model
    # the agent runs (qwen3.8:27b is a chat model, it has no embedding
    # table). Empty means the search does not rank by this and falls
    # back to the keyword, and the answer says which one it used.
    AgentEmbedEndpoint = ''
    AgentEmbedModel = ''
    # The shared journal: the folder two users share. The personal one
    # is under ~/.imasviz (a per-user path), and this is the one the
    # shared one is -- an AFS path, the rule of the preferences that
    # points the two users at the folder they share. Empty is a
    # refusal by name: the shared journal has no folder to sit in until
    # this is set.
    SharedJournalDir = ''
    # The documents corpus: the folder the in-app agent indexes for its
    # own RAG over the user's notes and documents (test_150/151). The
    # agent reads the markdown, text, and (when pymupdf is importable)
    # the PDF under this folder, chunks them, and indexes them into one
    # SQLite (the same rag_store the two journals carry) so the search
    # ranks over the user's own writing, not just the two journals.
    # Empty is a refusal by name: the corpus has no folder to read from
    # until this is set (the journals still answer, and the search does
    # not pretend the documents corpus answered when it is not named).
    AgentDocsDir = ''
    # The shared prompt catalogue: the folder a team's reusable prompts
    # sit in, read the way ``SharedJournalDir`` is read (an AFS path the
    # writers can reach). The personal one is under ``~/.imasviz/prompts``
    # and needs no preference. Empty is a refusal by name, on the write
    # that names the shared catalogue and on a ``scope='shared'`` read: a
    # prompt its author believes shared is not one silently filed in the
    # personal folder. The list of both catalogues still answers on the
    # personal one and names this reason.
    SharedPromptsDir = ''
    # The agent's tools, and how its answer reads on the transcript. Three
    # shapes, and they are what the loop asks of the LLM:
    #   `hide`    -- the agent still runs its gestures, but the transcript
    #                shows only the prompt, the final answer and the refusals:
    #                no `-> tool(args)` / `<- result` line, no intermediate
    #                model chatter. The default: it is the verbosity cut,
    #                without cutting the work.
    #   `off`     -- the agent is offered no tools at all: a pure text
    #                answer, no gesture run, and the "ground it with a tool"
    #                guard skipped, because in this shape there is no tool to
    #                call it to. What the preference file reaches as
    #                `AgentToolsMode=off`.
    #   `verbose` -- the transcript shows the whole tool traffic, the shape
    #                the loop wore before the default moved: kept to trace a
    #                refusal back through the calls that produced it.
    AgentToolsMode = 'hide'
    AGENT_TOOLS_MODES = ('hide', 'off', 'verbose')

    def persist(**options):
        """Write `options` (``key`` -> ``value``) into the user preferences file.

        The file is ``$HOME/.imasviz/preferences`` -- the same one `build` reads --
        and a line that is not in `options` is left exactly where it was, in the
        order it was in. The file is created, with its folder, when neither
        exists yet: a fresh installation holds no preferences, and the first
        choice a user makes at the selector's sort box or protocol checkboxes
        has to land in one without the user creating it by hand. Each value is
        written as text; the reader (`build`) is what turns it back into the
        type it asks for, so a line this writer spells is a line that reader
        reads -- and the round trip is what the tests check.
        """
        home = os.environ.get('HOME', os.getcwd())
        folder = os.path.join(home, '.imasviz')
        path = os.path.join(folder, 'preferences')
        old = []
        if os.path.exists(path):
            with open(path) as f:
                old = list(f)
        new = []
        for line in old:
            if '=' in line and line.split('=', 1)[0].strip() in options:
                continue          # replaced below, where the option was asked
            new.append(line)
        for key, value in options.items():
            new.append('%s=%s\n' % (key, value))
        os.makedirs(folder, exist_ok=True)
        with open(path, 'w') as f:
            f.writelines(new)

    def sortKey(text):
        """Which field the list is laid out by, refusing a word it does not sort on.

        What the *Sort by* box offers is ``SORT_KEYS``; a file that names a
        field it does not offer is refused by the name it wrote, and the list
        keeps the field it was holding -- the same "the line answers for itself"
        rule `build` has always applied, so one bad line costs its own option
        and nothing else changes.
        """
        asked = text.strip().lower()
        if asked not in QVizPreferences.SORT_KEYS:
            raise ValueError(
                '%r is not a field the shot list sorts by: write %s'
                % (text.strip(),
                   ' or '.join(repr(one) for one in QVizPreferences.SORT_KEYS)))
        return asked

    def sortDirection(text):
        """Which sense the list is laid out in, refusing a sense it does not turn.

        ``asc`` puts the first before the last, ``desc`` the reverse; anything
        else is a word the arrow does not spell, refused by it, and the list
        keeps the sense it was holding.
        """
        asked = text.strip().lower()
        if asked not in QVizPreferences.SORT_DIRECTIONS:
            raise ValueError(
                '%r is not a sort sense: write %s'
                % (text.strip(),
                   ' or '.join(repr(one) for one in QVizPreferences.SORT_DIRECTIONS)))
        return asked

    def colour(text):
        """One of the two colour options, read as the manual writes it.

        The manual says ``Nodes_selection_colour=#ff0000``; the reader took an
        index into the six ``GlobalColors`` brushes with ``int(text) - 1``, so
        the file the manual tells the user to write answered ``ValueError`` --
        and ``build()`` is called by ``QtVIZ_GUI.main()`` with nothing around
        it, which stopped the application before a window appeared. Both
        spellings are read here, and a third one (a Qt colour name) comes along
        for free; what neither spelling can mean is named, not raised.
        """
        from PySide6.QtGui import QBrush, QColor

        asked = text.strip()
        if asked.isdigit():
            if not 1 <= int(asked) <= 6:
                raise ValueError('%r is not one of the six colours: number one '
                                 'from 1 to 6, or write it as #rrggbb' % asked)
            return GlobalColors.getAvailableColorForNodes(int(asked) - 1)
        # The hex first, and the bare name when the hex reads nothing: the
        # '#' this reader prepends makes QColor('#red') invalid, and the
        # fallback to QColor(asked) only ever ran for lengths the '#' pushed
        # out of (4, 5, 7, 9) -- so the names the manual spells (red,
        # darkBlue, gray) were refused, one length deciding it.
        hexed = asked if asked.startswith('#') else '#' + asked
        colour = QColor(hexed)
        if not colour.isValid():
            colour = QColor(asked)
        if not colour.isValid():
            raise ValueError('%r is not a colour: write it as #rrggbb, or number '
                             'one of the six from 1 to 6' % asked)
        return QBrush(colour)

    @staticmethod
    def disabledBricks(text):
        """Which plugins the user has switched off -- a comma-separated list
        of names. Empty (the default) is an empty frozenset, so no plugin is
        disabled; adding a new brick later does not require editing the
        preference. A name the application does not ship is refused by name,
        and the rest of the list is still read.
        """
        from imasviz.VizPlugins.VizPlugin import getRegisteredPlugins

        raw = text.strip()
        if raw == '':
            return frozenset()
        shipped = set(getRegisteredPlugins().keys())
        kept = set()
        for token in raw.split(','):
            name = token.strip()
            if not name:
                continue
            if name not in shipped:
                raise ValueError(
                    '%r is named in the disabled list, but IMASViz does not '
                    'ship a plugin of that name; the names it does ship are: '
                    '%s' % (name, ', '.join(sorted(shipped))))
            kept.add(name)
        return frozenset(kept)

    @staticmethod
    def cacheSize(text):
        """A cache size in bytes, from the human spelling the file writes.

        ``2GB`` is the default, ``512MiB`` and a bare ``1024`` are the
        other spellings the CLI of the package answers with: decimal
        (``GB``, ``MB``, ``KB``) and binary (``GiB``, ``MiB``, ``KiB``)
        units, case-insensitive, with the number and the unit optionally
        separated by a space. What is neither a number nor a unit it
        knows is refused by what the file says, and the size stays at
        its default: the line answers for itself, as every other one.
        """
        asked = text.strip()
        match = re.match(r'^([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]{0,3})$', asked)
        if not match:
            raise ValueError(
                '%r is not a cache size: write a number, optionally with a '
                'unit -- 2GB, 512MiB, 1024 --' % asked)
        number, unit = float(match.group(1)), match.group(2).lower()
        units = {'': 1, 'b': 1, 'kb': 10 ** 3, 'mb': 10 ** 6, 'gb': 10 ** 9,
                 'tb': 10 ** 12, 'kib': 1024, 'mib': 1024 ** 2,
                 'gib': 1024 ** 3, 'tib': 1024 ** 4}
        if unit not in units:
            raise ValueError(
                '%r is not a cache size: the unit %r is not one of %s'
                % (asked, unit, ', '.join(sorted(units))))
        return int(number * units[unit])

    @staticmethod
    def idsList(text):
        """The IDS the fast backend carries, a comma-separated list of names.

        ``Zarr_ids`` is spelled like ``Disabled_bricks``: base names,
        each stripped, empties dropped. An empty list is refused, so a
        blank line keeps the default (``equilibrium,edge_profiles``)
        rather than switching the backend on for nothing. The names are
        not checked against the dictionary here -- a name the case does
        not hold is simply never asked for; checking them would need a
        case, and this reader answers at start-up, before any.
        """
        names = [token.strip() for token in text.split(',')]
        names = [name for name in names if name]
        if not names:
            raise ValueError(
                '%r names no IDS: write a comma-separated list of base '
                'names, e.g. equilibrium,edge_profiles' % text.strip())
        return ','.join(names)

    def build(self):
        if not QVizPreferences.userPreferencesInitialized:
            QVizPreferences.ColorOfNodesContainingData = GlobalColors.BLUE
            QVizPreferences.SelectionColor = GlobalColors.RED
            option1 = "Colour_of_data_nodes_containing_data="
            option2 = "Nodes_selection_colour="
            option3 = "Allow_data_to_be_plotted_with_different_units="
            option4 = "Ignore_GGD="
            option5 = "Auto_save_session="
            option6 = "Theme="
            option7 = "Show_only_tensors_rank_ge_1="
            option8 = "Close_button_deletes="
            option9 = "Mdi_view_mode="
            option10 = "Uri_list_sort_key="
            option11 = "Uri_list_sort_direction="
            option12 = "Uri_list_filter_HDF5="
            option13 = "Uri_list_filter_MDSplus="
            option14 = "Uri_list_view="
            option15 = "AgentLLMEndpoint="
            option16 = "AgentLLMModel="
            option17 = "AgentLLMApiKey="
            option18 = "AgentToolsMode="
            option19 = "AgentEmbedEndpoint="
            option20 = "AgentEmbedModel="
            option21 = "SharedJournalDir="
            option22 = "AgentDocsDir="
            userPreferencesFile = os.environ['HOME'] + '/.imasviz/preferences'
            option23 = "Disabled_bricks="
            option24 = "SharedPromptsDir="
            option25 = "Show_empty_nodes="
            option26 = "AgentOrchestratorLLMModel="
            option27 = "AgentPluginCodingEnabled="
            option28 = "Downsample_curves="
            option29 = "Zarr_backend="
            option30 = "Zarr_cache_dir="
            option31 = "Zarr_cache_size="
            option32 = "Zarr_ids="
            if os.path.exists(userPreferencesFile):
                with open(userPreferencesFile) as f:
                    for line in f:
                        # One bad line used to cost the whole start-up. Each
                        # option now answers for itself: what it cannot read is
                        # named in the log and costs its own option, so a typo
                        # in the colour leaves the theme, the tree and the
                        # windows of the run exactly where they were.
                        try:
                            if line.startswith(option1):
                                QVizPreferences.ColorOfNodesContainingData = \
                                    QVizPreferences.colour(line[len(option1):])
                            elif line.startswith(option2):
                                QVizPreferences.SelectionColor = \
                                    QVizPreferences.colour(line[len(option2):])
                            elif line.startswith(option3):
                                QVizPreferences.Allow_data_to_be_plotted_with_different_units = \
                                    int(line[len(option3):])
                            elif line.startswith(option4):
                                QVizPreferences.Ignore_GGD = int(line[len(option4):])
                            elif line.startswith(option5):
                                QVizPreferences.Auto_save_session = \
                                    int(line[len(option5):])
                            elif line.startswith(option6):
                                QVizPreferences.Theme = QVizPreferences.theme(
                                    line[len(option6):])
                            elif line.startswith(option7):
                                QVizPreferences.Show_only_tensors_rank_ge_1 = \
                                    int(line[len(option7):])
                            elif line.startswith(option8):
                                QVizPreferences.Close_button_deletes = \
                                    QVizPreferences.yesNo(line[len(option8):])
                            elif line.startswith(option9):
                                QVizPreferences.Mdi_view_mode = \
                                    QVizPreferences.layoutMode(
                                        line[len(option9):])
                            elif line.startswith(option10):
                                QVizPreferences.Uri_list_sort_key = \
                                    QVizPreferences.sortKey(line[len(option10):])
                            elif line.startswith(option11):
                                QVizPreferences.Uri_list_sort_direction = \
                                    QVizPreferences.sortDirection(
                                        line[len(option11):])
                            elif line.startswith(option12):
                                QVizPreferences.Uri_list_filter_HDF5 = \
                                    QVizPreferences.yesNo(line[len(option12):])
                            elif line.startswith(option13):
                                QVizPreferences.Uri_list_filter_MDSplus = \
                                    QVizPreferences.yesNo(line[len(option13):])
                            elif line.startswith(option14):
                                QVizPreferences.Uri_list_view = \
                                    QVizPreferences.listView(line[len(option14):])
                            elif line.startswith(option15):
                                QVizPreferences.AgentLLMEndpoint = \
                                    QVizPreferences.stripComment(
                                        line[len(option15):])
                            elif line.startswith(option16):
                                QVizPreferences.AgentLLMModel = \
                                    QVizPreferences.stripComment(
                                        line[len(option16):])
                            elif line.startswith(option17):
                                QVizPreferences.AgentLLMApiKey = \
                                    QVizPreferences.stripComment(
                                        line[len(option17):])
                            elif line.startswith(option18):
                                QVizPreferences.AgentToolsMode = \
                                    QVizPreferences.toolsMode(
                                        line[len(option18):])
                            elif line.startswith(option19):
                                QVizPreferences.AgentEmbedEndpoint = \
                                    QVizPreferences.stripComment(
                                        line[len(option19):])
                            elif line.startswith(option20):
                                QVizPreferences.AgentEmbedModel = \
                                    QVizPreferences.stripComment(
                                        line[len(option20):])
                            elif line.startswith(option21):
                                QVizPreferences.SharedJournalDir = \
                                    QVizPreferences.stripComment(
                                        line[len(option21):])
                            elif line.startswith(option22):
                                QVizPreferences.AgentDocsDir = \
                                    QVizPreferences.stripComment(
                                        line[len(option22):])
                            elif line.startswith(option23):
                                QVizPreferences.Disabled_bricks = \
                                    QVizPreferences.disabledBricks(
                                        line[len(option23):])
                            elif line.startswith(option24):
                                QVizPreferences.SharedPromptsDir = \
                                    QVizPreferences.stripComment(
                                        line[len(option24):])
                            elif line.startswith(option25):
                                QVizPreferences.Show_empty_nodes = \
                                    int(line[len(option25):])
                            elif line.startswith(option26):
                                QVizPreferences.AgentOrchestratorLLMModel = \
                                    QVizPreferences.stripComment(
                                        line[len(option26):])
                            elif line.startswith(option27):
                                QVizPreferences.AgentPluginCodingEnabled = \
                                    QVizPreferences.yesNo(line[len(option27):])
                            elif line.startswith(option28):
                                QVizPreferences.Downsample_curves = \
                                    QVizPreferences.yesNo(line[len(option28):])
                            elif line.startswith(option29):
                                QVizPreferences.Zarr_backend = \
                                    QVizPreferences.yesNo(line[len(option29):])
                            elif line.startswith(option30):
                                QVizPreferences.Zarr_cache_dir = \
                                    QVizPreferences.stripComment(
                                        line[len(option30):]) \
                                    or QVizPreferences.Zarr_cache_dir
                            elif line.startswith(option31):
                                QVizPreferences.Zarr_cache_bytes = \
                                    QVizPreferences.cacheSize(
                                        line[len(option31):])
                            elif line.startswith(option32):
                                QVizPreferences.Zarr_ids = \
                                    QVizPreferences.idsList(
                                        line[len(option32):])
                        except ValueError as bad:
                            logging.warning('Ignoring %s in %s: %s',
                                            line.split('=', 1)[0],
                                            userPreferencesFile, bad)

                QVizPreferences.userPreferencesInitialized = True
            else:
                logging.info("No user preferences file found.")

    def theme(text):
        """Which theme to wear, refusing a name IMASViz does not dress in.

        What exists is asked of ``QVizStyle`` -- it holds the two palettes -- so
        the answer to ``Theme=`` cannot drift from the colours on screen. What
        the refusal *names* is what the file says, as it was typed: the name is
        matched case-insensitively, and a line reading ``Theme=Night`` answered
        ``unknown theme 'night'``, which is a word nobody wrote.
        """
        from imasviz.VizGUI.VizGuiCustomization import QVizStyle

        asked = text.strip().lower()
        try:
            QVizStyle.forName(asked)
        except ValueError:
            raise ValueError('%r is not a theme: IMASViz wears %s'
                             % (text.strip(),
                                ' or '.join(repr(one)
                                            for one in QVizStyle.NAMES)))
        return asked

    def yesNo(text):
        """One of the two switches that mean something else when they are on.

        ``int(text)`` would read ``Close_button_deletes=purple`` as a
        ``ValueError`` and say nothing about what the line was asked to hold,
        and would read ``2`` as a third state nothing answers. Both are refused
        by what the file says, and the switch stays at its default: the line
        answers for itself, the rest of the file is read (T48).
        """
        asked = text.strip()
        if asked not in ('0', '1'):
            raise ValueError('%r is not a yes/no switch: write 0 to keep the '
                             'default or 1 to change it' % asked)
        return int(asked)

    def layoutMode(text):
        """Which view the MDI area wears, refusing a name it cannot lay out in.

        ``QVizPreferences.LAYOUT_MODES`` is what the *Disposition* sub-menu
        answers, so a file that writes a name nobody wrote on a menu is a name
        the application does not wear, and the line that spelled it is the one
        that refuses it. The default the line reads to is what the MDI area
        already answers, so nothing else changes.
        """
        asked = text.strip().lower()
        if asked not in QVizPreferences.LAYOUT_MODES:
            raise ValueError(
                '%r is not a view for the MDI area: write %s'
                % (text.strip(),
                   ' or '.join(repr(one) for one in
                               QVizPreferences.LAYOUT_MODES)))
        return asked

    def listView(text):
        """Which shape the start window's list rows are shown in, refusing a
        form the box does not offer.

        What the *Display* box offers is ``URI_LIST_VIEWS`` -- ``uri`` shows
        the URI a shot is opened with, ``parsed`` the backend, database, shot
        and run behind it -- so a file that names a word the box never offers
        is refused by the word it wrote, and the list keeps the shape it was
        holding: the same "a line answers for itself" rule `build` has always
        applied to the other options of the file.
        """
        asked = text.strip().lower()
        if asked not in QVizPreferences.URI_LIST_VIEWS:
            raise ValueError(
                '%r is not a shape for the shot list: write %s'
                % (text.strip(),
                   ' or '.join(repr(one) for one in
                               QVizPreferences.URI_LIST_VIEWS)))
        return asked

    def toolsMode(text):
        """Which of the three tool shapes the agent wears, refusing any word
        it does not.

        ``AGENT_TOOLS_MODES`` is what the preference offers -- ``hide``
        (the default: gestures run, the transcript holds only the answer),
        ``off`` (no gesture offered, a pure text shape) and ``verbose``
        (the whole tool traffic shown) -- so a file that spells a fourth one
        is a word nobody wrote, refused by what the line says, and the loop
        keeps the shape it was holding: the same "a line answers for itself"
        rule ``layoutMode`` and ``listView`` apply.
        """
        asked = text.strip().lower()
        if asked not in QVizPreferences.AGENT_TOOLS_MODES:
            raise ValueError(
                '%r is not a shape for the agent\'s tools: write %s'
                % (text.strip(),
                   ' or '.join(repr(one)
                               for one in QVizPreferences.AGENT_TOOLS_MODES)))
        return asked

    def stripComment(text):
        """The value of the three AgentLLM lines, commentless.

        The example block of the README puts a comment on exactly these
        lines -- ``AgentLLMEndpoint=http://127.0.0.1:11434/v1   # point it
        at any OpenAI-compatible server`` -- so copying the block into
        ``~/.imasviz/preferences`` was how a user ended up with the comment
        inside the value: the endpoint then dies in urllib as ``URL can't
        contain control characters``, and the model is sent with words
        behind it. A ``#`` that follows a space or a tab ends the value;
        any other ``#`` is part of it, so a token carrying a ``#`` with no
        room on either side keeps it.
        """
        for i, letter in enumerate(text):
            if letter == '#' and i and text[i - 1] in ' \t':
                return text[:i].strip()
        return text.strip()


class QVizGlobalValues:

    # VIZ_HOME points at the repository (or installation) root -- the folder
    # that holds the imasviz package beside the resources/ and config/ trees.
    # It used to be mandatory from the environment; now it is derived from
    # this file's own location so a fresh clone runs with no export. An
    # exported VIZ_HOME always wins.
    if not os.environ.get("VIZ_HOME"):
        os.environ["VIZ_HOME"] = os.path.dirname(os.path.dirname(
            os.path.dirname(os.path.abspath(__file__))))

    # What the window titles carry. Settled from the environment when it is
    # named there, and the released version otherwise: the titles used to read
    # 'Undefined (please report to admin)' on a fresh clone, for a variable
    # nothing else reads, and a clone of the repository is a legitimate way to
    # run this.
    IMAS_VIZ_VERSION = os.environ.get('IMAS_VIZ_VERSION', '3.0.0')

    indices = {'1': 'i', '2': 'j', '3': 'k', '4': 'l', '5': 'q', '6': 'r', '7': 't'}
    max_indices = {'1': 'N', '2': 'M', '3': 'K', '4': 'L', '5': 'Q', '6': 'R', '7': 'T'}

    TORE_SUPRA = 'TS'
    IMAS_NATIVE = 'NATIVE'
    IMAS_UDA = "UDA"
    WEST = "WEST"
    TCV = "TCV"
    JET = "JET"
    AUG = "AUG"
    MAST = "MAST"

    ExternalSources = (MAST, WEST, TCV, JET, AUG)

    # The `VIZ_PRODUCTION` variable and the `TESTING` branch it selected are
    # gone. The branch was a testing environment from before this
    # application: the four CEA hostnames it knew (`r000u11l06`,
    # `spica.intra.cea.fr`, `sirrah`, `gemma.intra.cea.fr`) hardcoded, it
    # forced `WEST=1` and `UDA_DISABLED=1`, and it stopped the process with
    # `sys.exit(-1)` on any shell that did not export `IMAS_VERSION`. Every
    # entry point that has ever run this -- the test harness, the Makefile,
    # every launcher script, the manual -- set the variable to 1, so the
    # value 0 bought an exit, never a different application. A clone of the
    # repository runs the production path, and the variable itself is no
    # longer read anywhere in the package.
    #
    # What the branch used to get wrong is kept as a rule: `IMAS_VERSION` is
    # the version of the *data dictionary*, and IMAS-Python reads it itself
    # (`imas.dd_zip`). It was once filled here from `AL_VERSION` when unset,
    # which is what made opening a pulse die -- `AL_VERSION` is 5.7.1 on
    # this stack, an Access Layer number that is not a data dictionary at
    # all, while the distribution bundles 35 of them, 3.22.0 to 4.1.1.
    # Nothing invents that number any more, and its absence is a warning
    # (`QVizGlobalOperations.checkEnvSettings`), not a stop.

class GlobalIDs:
    """The one Qt event type the application posts to itself.

    This class used to carry 38 integer ids for menu items and actions, numbered
    for a Qt where a menu entry was addressed by a number (the comments named
    their consumers: `wxDataTreeView.py`, `SignalHandling.py`,
    `LoadDataHandling.py`). All three are gone, and a PySide6 menu entry is a
    QAction holding a callable, so nothing reads those numbers any more: counted,
    38 declared, 0 read, outside the declaration itself. They are gone with this
    pass. What stays is the event the tree view listens for.
    """
    RESULT_EVENT = 9999


class GlobalFonts:
    """The four fonts the chrome of the application is drawn with.

    A family name is a wish, not a font. ``QFont('Open Sans')``, which every one
    of these four used to name, is not installed on this node -- ``QFontInfo``
    answers ``DejaVu Sans`` for it -- so the tree, the menus and the labels were
    drawn with a substitute nobody had asked for, at a size the theme had no say
    in either. The family is decided once, by ``QVizStyle``, and put here with
    ``useFamily``, so the application font and these four cannot be two faces.
    """
    from PySide6.QtGui import QFont

    #: The family the four currently stand on.
    FAMILY = 'Sans Serif'

    TITLE_MEDIUM = QFont(FAMILY, 11)
    TITLE_MEDIUM.setBold(True)

    TITLE_BIG = QFont(FAMILY, 15)
    TITLE_BIG.setBold(True)

    TEXT_MEDIUM = QFont(FAMILY, 10)
    TEXT_BIG = QFont(FAMILY, 11)

    @staticmethod
    def useFamily(family):
        """Rebuild the four on one installed family, and answer that family.

        Called once, from ``QVizStyle.applyToApplication``, with the family
        ``QFontInfo`` resolved. The sizes stay -- they are what the tree and the
        labels were laid out for; only the face follows the theme.
        """
        from PySide6.QtGui import QFont
        GlobalFonts.FAMILY = family
        GlobalFonts.TITLE_MEDIUM = QFont(family, 11)
        GlobalFonts.TITLE_MEDIUM.setBold(True)
        GlobalFonts.TITLE_BIG = QFont(family, 15)
        GlobalFonts.TITLE_BIG.setBold(True)
        GlobalFonts.TEXT_MEDIUM = QFont(family, 10)
        GlobalFonts.TEXT_BIG = QFont(family, 11)
        return family


class GlobalQtStyles:
    """Global Qt styles dictionary.
    """
    from PySide6.QtCore import Qt

    # Set dictionary of line styles (keys) with their Qt style
    # counterpart (values)
    stylesDict = {'Solid Line' : Qt.SolidLine,
                  'Dash Line' : Qt.DashLine,
                  'Dot Line' : Qt.DotLine,
                  'Dash Dot Line' : Qt.DashDotLine,
                  'Dash Dot Dot Line' : Qt.DashDotDotLine,
                  'Hide Line': Qt.NoPen}


class GlobalPgSymbols:
    """Global pyqtgraph list of symbols.
    """

    # Set dictionary of plot symbols types description (keys) with their
    # pyqtgraph recognized label (variable).
    symbolsDict = { 'None'           : None,
                    'O'              : 'o',
                    '+'              : '+',
                    'Triangle Down'  : 't',
                    'Triangle Up'    : 't1',
                    'Triangle Right' : 't2',
                    'Triangle Left'  : 't3',
                    'Square'         : 's',
                    'Rhomb'          : 'd',
                    'Pentagon'       : 'p',
                    'Hexagon'        : 'h',
                    'Star'           : 'star'}


class GlobalIcons:
    """Global IMASViz icons.
    """

    def getCustomQIcon(application, label):
        """Get custom QIcon.
        TODO: Make it more efficient (maybe load everything at the start of
        the application etc.).

        Arguments:
            application (QApplication) : Running application object.
            label       (str)          : IMASViz QIcon label.
        """

        if label == 'unselect':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/minus.ico')
        if label == 'unselectMultiple':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/minus3x.ico')
        elif label == 'select':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/plus.ico')
        elif label == 'selectAOS':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/plus3x.ico')
        elif label == 'Figure' or label == 'Image':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/Figure.ico')
        elif label == 'TPV':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/TablePlotView.ico')
        elif label == 'SPV':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/StackedPlotView.ico')
        elif label == 'plotSingle':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/plotSingle.ico')
        elif label == 'plotMultiple':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/plotMultiple.ico')
        elif label == 'showHide':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/showHide.ico')
        elif label == 'publicdbs':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/publicdbs.ico')
        elif label == 'thisDTV':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/thisDTV.ico')
        elif label == 'allDTV':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/allDTV.ico')
        elif label == 'new':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/new.ico')
        elif label == 'bold':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/textIcons/bold.ico')
        elif label == 'italic':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/textIcons/italic.ico')
        elif label == 'underlined':
            return QtGui.QIcon(os.environ['VIZ_HOME'] +
                               '/resources/VizIcons/textIcons/underlined.ico')

    def getStandardQIcon(application, QStyleID):
        """Get standard QIcon by QStyle ID. Application must already run if the
        list is to be accessed.

        Arguments:
            application (QApplication) : Running application object.
            QStyleID    (int)          : QStyle icon ID.
        """
        return QtGui.QIcon(application.style().standardIcon(QStyleID))
