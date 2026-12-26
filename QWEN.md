# QWEN.md — IMASViz

Context for AI agents working in this repository. Derived from reading the sources, the
`Makefile`s, the Sphinx docs and `git log`.

## Project overview

**IMASViz** is the graphical visualization front-end of **IMAS** (Integrated Modelling
Analysis Suite, IRFM/CEA). It browses and plots plasma-fusion data stored in IMAS **IDS**
(Int Interface Data Structures) held in IMAS databases (HDF5 / MDS+), either local or reached
remotely through **UDA**.

- Language: Python 3, GUI built on **Qt for Python (PySide6)**; plotting on **pyqtgraph**
  (plus matplotlib where used).
- 135 `.py` files, all inside the single package `imasviz/`.
- License: **CeCILL-C**, holders CEA (France) and LECAD / University of Ljubljana (Slovenia).
  Authors banner: `L. Fleury, X. Li, D. Penko`.
- Depends on the IMAS **Python HLI** — the `imas` module. **Corrected by
  measurement**: the stack this checkout runs on loads `IMAS-Python/2.3.0-intel-2023b`
  (the profile's auto-loaded `IMAS-Core/5.7.1-intel-2023b` and `PySide6/6.6.2-GCCcore-13.2.0`
  with it, `UDA/2.9.3-intel-compilers-2023.2.1` among the auto-loaded), i.e. the ITER
  **IMAS-Python** bindings (they export `DBEntry`, `IDSFactory`,
  `convert_ids`, `OLDEST_SUPPORTED_VERSION`), not the old generated-module HLI at
  `ssh://git@git.iter.org/imas/al-python.git`. **The `*-foss-2023b` variants the older
  notes here and in `TESTING.md` name will not load on this node**: after
  `module unload SciPy-bundle`, `module load IMAS-Python/2.3.0-foss-2023b` answers
  `Load of requirement SciPy-bundle/2023.11-gfbf-2023b failed`, the default holding
  `SciPy-bundle/2023.12-iimkl-2023b`. Ask the `*intel-2023b` names. What the sources were
  written against is the older surface, so the mismatch is real but points the other way:
  `hasattr(imas, 'equilibrium')` is **False** here, so the idiom the sources were
  written against — `eval("imas." + idsName + "().getMaxOccurrences()")` — raises
  `AttributeError` wherever it appears. Since T13 it appears in **no executable
  statement**: the 6 places that asked it — the shot view's empty tree,
  `hasAvailableData`, the three `Viz_API` occurrence helpers and the Profiles plugin's
  entry — now ask the case through `DBEntry.list_all_occurrences` (0.10 s for the whole
  inventory of the reference case), and six mentions survive as comments naming what
  was replaced. What survived after T13 was `eval` on an **attribute path of a
  loaded IDS object** — `eval(self.ids_related + ".time[time_index]")`, **15** sites in
  `viz_Profiles/viz_profiles/VizProfiles.py` — fed by an `exec(idsName + " = …")` in
  the same breath, and `QVizTreeNode.evalPath`'s `eval(path)`. **T31 took all of it
  out**: a path is walked off the loaded IDS object now (`resolveIDSPath`), because
  the `exec`/`eval` pair only ever worked by leaving a name in the caller's frame
  locals — see the *Pitfalls* list. Since T27 nothing in the repository reaches the
  generated modules at
  all: `viz_equi/ids_read_multiprocess.py`, which called `imas.ids(shot, run)` and
  `idd.open_env(...)`, is gone.
  Do not write new code against generated `imas.<ids>()` classes; they do not exist
  on this node.
- **Two python HLIs are installed on this node, and only one of them runs IMASViz.**
  Measured: `IMAS-Python/2.0.1`, `2.1.0` and `2.3.0` (distribution `imas-python`,
  homepage `github.com/iterorganization/imas-python`) all ship `ids_data_type.py`,
  `ids_struct_array.py` and `ids_metadata.py`, and 2.3.0 exposes `IDSDataType` and
  `IDSStructArray` at the package root too. `IMAS-AL-Python/5.4.0-*-DD-<dd>` (the
  generated HLI from `git.iter.org/imas/al-python.git`, distribution `imas`, built
  once per data dictionary) holds `ids_base.py`, `ids_names.py`, `db_entry.py`,
  `dd_units.py` plus one generated module per IDS, exports `DBEntry`, `IDSName`,
  `IDSBase`, `get_al_version` — and the string `IDSDataType` appears in **none** of
  its files, so `import imas` and `imas.DBEntry` both succeed there while the
  metadata walk cannot start. The README used to state the opposite of this, which
  is how a user ends up on the wrong HLI; it now says what is measured, and
  `VizDataAccess/QVizAccessLayerHLI.py` asks the two reflection names once and
  refuses by name — printing the package that is in charge, what it lacks, and the
  `module load IMAS-Python/<version>` line to answer with — instead of dying on a
  `ModuleNotFoundError` inside a leaf import.
- Documentation is a first-class artifact of the repo: Sphinx/RST under `doc/source`, built with
  `make doc`. The RST manual is the authoritative user guide — consult it before inventing
  behavior. Its look is **in the repository**: Sphinx's own `basic` theme plus
  `doc/source/_static/imasviz.css` and `imasviz.js`, so a build needs no theme package. The sheet
  carries its colours as a light/dark token block between `/* tokens:begin … */` markers.

### Qt binding — corrected in this pass

`README` used to list **PyQt5** while no source imports it; the README now states **PySide6** and
documents the ACH module stack this node runs (`PySide6/6.6.2-GCCcore-13.2.0`,
`IMAS-Core/5.7.1-intel-2023b`, `IMAS-Python/2.3.0-intel-2023b`,
`PyQtGraph/0.13.7-intel-2023b`). All Qt references in the sources
are `PySide6`; legacy `PyQt5` mentions survive only inside comments. **PySide6 is the single
binding — there is no PyQt5 fallback shim.**

## Environment variables drive everything

The app has no CLI-installed configuration: `QVizGlobalValues.py` and `QVizGlobalOperations.py`
read/derive `os.environ` at import time. Importing `imasviz` without the environment set will
print warnings and take fallback paths.

| Variable | Meaning |
| --- | --- |
| `VIZ_HOME` | Repo root. Put on `sys.path`; used to locate `config`, `resources/VizIcons`, plugin `.ui` dirs. **Settled from the package's own position when not exported** (`QVizGlobalValues`, and the `QtVIZ_GUI.py` bootstrap); an exported value wins. |
| ~~`VIZ_PRODUCTION`~~ | **No longer read.** It selected a `TESTING` branch that stopped the process on an unknown hostname; every entry point set it to 1, so it bought an exit. Removed with the branch — a clone of the repository runs the production path. |
| `IMAS_VERSION` | The version of the **data dictionary**, not of the Access Layer. IMAS-Python reads this variable itself (`imas.dd_zip.dd_etree`), so nothing in `imasviz` needs it; it must be a version the distribution bundles — measured: 35 of them, `3.22.0` through `4.1.1`. The IMAS-Python module exports `AL_VERSION` (5.7.1) and **not** `IMAS_VERSION`; `QVizGlobalValues` used to copy the former into the latter when only the first was set, which is what made opening a pulse die (see the T28 row of `LEGACY_REPLACEMENT.md`). That copy is gone from both branches, and `IMAS_MAJOR_VERSION` with it: nothing reads either. **And the check answers the absence as a named warning now, not a `sys.exit()`**: `checkEnvSettings` used to refuse the production launch on an empty `IMAS_VERSION` (a `sys.exit()` with no argument — exit code **0**, so a silent death), while node profiles export `AL_VERSION` only and no shell file the repo hands out defines this one, and the read path answers the absence all along (a case without its dictionary in the URI opens at the newest bundled one, `4.1.1`): `tests/test_00_configuration.py` pins the warning in a child process, since the old refusal would have ended the whole run and answered 0. |
| `UDA_DISABLED` | `1` disables UDA. Read by the HLI, not by imasviz; `launch.sh` defaults it to 1 (overridable). |
| `AL_VERSION` | Exported by the IMAS-Python module (**5.7.1** here). **Nothing in `imasviz/` reads it any more**: since T29 no statement asks which Access Layer major version is loaded, so there is no Access Layer 4 branch left to feed — no entry built from six positional numbers, no `legacy_attributes`, no URI box disabled at start-up. Do not "restore" one. It is an Access Layer number, never a data dictionary version — see `IMAS_VERSION` above, and the T28 row for what confusing the two cost. |
| `IMAS_VIZ_VERSION` | Displayed in window titles; defaults to `local` when unset. |
| `HOME`, `USER` | Operating-system variables; `$HOME/.imasviz` holds the runtime state. `HOSTNAME`, `WEST`, `DATABASE_NAME` were used by the removed `TESTING` branch; nothing reads them now. |

Runtime state lives under **`$HOME/.imasviz/`**, not in the repo:
`preferences` and `*.pcfg` plot-configuration files
(`Viz_API.GetPlotConfigurationPath`). Never assume the repo-level
`config/preferences` is the file the app reads — it is not; `$HOME/.imasviz/preferences` is.
The former `VizGeneratedCode/` folder is gone: the data dictionary is walked at run time.

## Build / run / test commands

Always from the repo root with `VIZ_HOME` exported (`cd` into the checkout, not into a `viz`
directory — the README's `cd viz` predates the `imasviz/` rename). Nothing has to
be exported: `VIZ_HOME` is self-located and `launch.sh` settles the rest. On a
node with modules, load the stack first (see README), then:

```bash
./launch.sh                     # the GUI
./scripts/run_imasviz.sh        # loads the node's stack, delegates to launch.sh
```

| Command | Effect |
| --- | --- |
| `make` | Default is now `all: doc` — builds docs only. The `default` target (submodule fetch) still exists for explicit `make default`, but no submodule is configured any more (see ETSViz note). |
| `make doc` / `make -C doc html` | Sphinx route (`cd doc && make html`), and it **works**: `build succeeded`, exit 0, **0 warnings**, **3,87 s**, 21 sources → **23** pages under `doc/build/html` (gitignored). Nothing but Sphinx is needed — since T47 the manual wears `doc/source/_static/imasviz.css` over the `basic` theme. What it stopped on before is recorded because the docs and the README said the opposite: `sphinx-build` 7.2.6 has been on PATH here all along (no module), and what was missing was the theme `conf.py` asked for — `Theme error: no theme named 'sphinx_rtd_theme' found (missing theme.conf?)`, `make: *** [Makefile:27: doc] Error 2`. The two `conf.py` warnings the override route used to print (`language = None`, the pre-1.0 `intersphinx_mapping` form) are gone with those settings. |
| `make clean` | Deletes `doc/build` only. It used to delete `$HOME/.imasviz/VizGeneratedCode` as well; that folder is gone with the reflection based parser. |
| `make -C doc html` / `-M latexpdf` | Direct Sphinx route; `doc/Makefile` adds a custom `latexpdf` rule copying `source/_static/*.mp4` next to the LaTeX output. |

Running the GUI requires the IMAS HLI, which is **not vendored here** — on this ACH/Gateway
stack it comes from environment modules (the profile auto-loads most of it; PySide6 reports
6.6.3 through the Qt6 it pulls in):

```bash
module load ach-modules
module load PySide6/6.6.2-GCCcore-13.2.0
module load IMAS-Python/2.3.0-intel-2023b     # provides imas, numpy, matplotlib, AL_VERSION
module load PyQtGraph/0.13.7-intel-2023b      # provides pyqtgraph — the profile does NOT load this one

python $VIZ_HOME/imasviz/VizGUI/QtVIZ_GUI.py  # from sources, needs an X display
viz                                           # installed module (ITER HPC: module load Viz/2.3.7-...)
viz -u <user> -d <database> -s <shot> -r <run> -b <backend>   # backend 13 = HDF5, 12 = MDS+
```

`module` is a shell function: piping a `module load` into another command runs it in a subshell
and loses `MODULEPATH` — load it in the same shell as the consuming command. A `pytest tests/`
without `PyQtGraph` loaded answers **24 fixture ERRORs** (`ModuleNotFoundError: No module
named 'pyqtgraph'`, raised while an autouse fixture imports `imasviz`), not test failures.

Sphinx 7.2.6 is on this node and needs no module, and since T47 nothing else is needed either:
the manual's look is `doc/source/_static/imasviz.css` (+ `imasviz.js` for the light/dark choice)
over the `basic` theme, so `make doc` builds. `-D html_theme=alabaster` is no longer how the
manual is built and checked here — it is no longer *needed* — and the two `conf.py` warnings it
used to answer (`language = None`, the pre-1.0 `intersphinx_mapping` form) went with the settings
that caused them: `language = 'en'`, and `sphinx.ext.intersphinx` out of `extensions` (its one mapping —
`docs.python.org` — was fetched over the network for **0** `:py:` roles in a manual documenting a GUI).

There is a pytest suite (see Testing below), but **no CI config, linter config, or
packaging manifest** in this repo.

## Architecture map

```
imasviz/
├── Viz_API.py                 # Viz_API: scripting API + central session state (thin assembly; behaviour in the mixins below)
├── Viz_API_chrome.py         # helpers (getNodePath, titleWithCases, caseTooltip), QVizMdiSubWindow, QVizClosableWindow, QVizWindowRecord
├── Viz_API_windows.py        # QVizWindowBookkeepingMixin: windows openWindows/closeAll/...
├── Viz_API_figures.py        # QVizFigureRegistryMixin: figure keys, FigureKeyFor, openWindowOfPluginEntry
├── Viz_API_views.py          # QVizShotViewsMixin: DTV frames, CreateDataTree, ShowDataTree, load occurrences
├── Viz_API_selection.py      # QVizSelectionMixin: the selection record, SelectSignals(Group)
└── Viz_API_plotting.py       # QVizPlottingMixin: GetSignal, PlotSelectedSignals, MDI embed
├── VizUtils/                  # global constants (QVizGlobalValues: FigureTypes,
│                              # UserInputs, indices), prefs, logging, window geometry
├── VizDataSource/             # opens a case: URI building, DBEntry, factory,
│                              # QVizCaseOccurrences (which occurrences the case holds),
│                              # QVizDBEntryRegistry (one record per case: the entry, its
│                              # reference count, its IDS handles, and which of them are lazy)
├── VizDataAccess/             # QVizIDSViewParser: walks the dictionary through imas
│   ├── VizTimeSlices/         #   reflection; how many elements of a dynamic AOS a view keeps
│   └── QVizEquilibriumRead.py #   one read shared by the two equilibrium plugins and by
│                              #   the agent: grid(), surfaceAt(i), profilesAt(i), resolve(t), wall()
├── VizEntities/               # data-array handles
├── VizAnalysis/               # the physics, with no Qt and no case in it: detect.py
│                              #   (events), spectra.py (spectrum, cross-correlation) —
│                              #   asked both by the brick plugins and by the tool set
├── VizGUI/
│   ├── QtVIZ_GUI.py           # entry point: QVizMainWindow, MDI area, start window
│   ├── VizGUICommands/        # command objects (loading/selection/menus/opening/plotting,
│   │                          # VizSession/: QVizSaveSession, QVizRestoreSession)
│   ├── VizTreeView/           # the IDS tree view (shot view, "DTV")
│   ├── VizPlot/ + VizPlotFrames/  # plot widgets and frames (QVizEquilibriumFigure,
│   │                          #   QVizPlotStyling, QVizColourScales, QVizCurveErrors…)
│   ├── VizWidgets/            # db browser, nodes-selection window, VizNodeDocumentation/
│   │                          #   (QVizNodeFacts: what a node holds; the panel draws it)
│   ├── VizGuiCustomization/   # QVizDefault defaults, QVizStyle (the two themes)
│   └── VizConfigurations/
├── VizPlugins/                # plugin framework + the eight shipped plugins (see below)
├── VizAgent/                  # one core, five faces (see *One core, five faces*)
│   ├── core.py                # McpGuiCore: the gestures, offscreen-safe, no LLM in it
│   ├── tools.py               # the tool schema that face is offered through
│   ├── dispatcher.py          # the GUI-thread queue a worker hands a gesture to
│   ├── llm_client.py, agent.py, panel.py  # the endpoint, the loop, the in-app window
│   ├── journals.py, journals_index.py, QVizPromptHistory.py   # the transcript
│   └── rag_docs.py, rag_store.py          # the user's own document corpus + its index
└── VizExamples/               # example_*.py and test_*.py standalone scripts

mcp_server/                    # the session's tools as an MCP endpoint (:8765/mcp)
viz_cli/                       # the same loop on a line, offscreen by default
viz_web/                       # the same loop on a page (WebSession, GuiDispatcher)
viz_gateway/                   # one web session per user behind a token (spawner.py)
```

**One core, five faces.** `McpGuiCore` (`VizAgent/core.py`) is the only place a gesture is
implemented; the in-app agent, the MCP service, `viz_cli`, `viz_web` and `viz_gateway` are
all of them front-ends over it and over the same `Viz_API` session. A web turn goes
`WebSession.callGesture` → `GuiDispatcher` → the GUI thread, and the dispatcher answers
`The GUI thread did not answer in 300 s` when the thread never comes back — which is why
nothing on that path may open a dialog (see the plugin guard under *Pitfalls*). A turn's
transcript and its captures live under `~/.imasviz/gateway/homes/<user>/.imasviz/web/shots/NNN_<date>/`.
The assistant's own words (`LLM: …`) are the only lines a surface reads as markup, and the
reading is one: `VizAgent/rich.py` maps it onto the tags the panel's `QTextBrowser`
transcript paints (bold, italic, code, links — http/https/mailto only, and the model's
line breaks as `<br>` — the page reads them with `white-space: pre-wrap`, and this Qt
engine flattens a bare `\n` into a space, so a list the model gives with its `\n` lands
in separate lines rather than one), carries the math
the way the page carries it (the page's `MATH_TOKENS`/`convertMath`, ported: tokens to
unicode, `\frac`/`\sqrt` to their readable shapes, the unknown kept), and the console
(`viz_cli`, the one-shot) carries the same words with ANSI bold when stdout is a terminal
and no codes off one, its `\n` kept by `print`. The engine this Qt paints by composes no math at all — measured:
`$...$` stays spelled in the document, `setHtml` and `insertHtml` alike — which is why
the page's reading stands where a composition would; and the `transcript.txt` that is
audited stays plain text whatever the console paints.

Core concepts, in the vocabulary used by the code and docs:

- **DTV / shot view** — one `QVizDataTreeViewFrame` per opened case, tracked in
  `Viz_API.DTVframeList` / `DTVlist`.
- **figure frames** — `Viz_API.figureframes`, keyed by `FigureTypes` prefix + number
  (`SlicesPlot1`, `SlicesImage1`, `TablePlotView0`, `StackedPlotView0`, `ProfilesPlot…`).
  **Eight** kinds in `FigureTypes.MENU_ORDER` now — `TablePlotView`, `StackedPlotView`,
  `Profiles`, `Plot`, `Image`, `Equilibrium` (the matplotlib chart), `EquiSurfaces`
  (the flux-surface window) and `Agent`. The `Figure:` namespace the legacy curve window
  handed out is gone with the window, as the `Image:` one went before it — a prefix with
  no frame behind
  it is a *Windows* menu group that can never be filled. Because of that, `GetFiguresCount`,
  `GetNextKeyForFigure`, `GetFiguresKeys` and `GetFigureKey` take no default `figureType`:
  a call naming no kind used to mean the dead one silently.
  Allocate keys through
  the `GetNextKeyFor*` accessors, never by hand — **except when a key arrives from
  a session file**, which is answered by `Viz_API.FigureKeyFor(type, key)`: the key
  is the identity the *Windows* menu — its lines, and the *Delete* sub-menu beside
  them — and the *add to that figure* entries address
  a window by, so the three plot commands take a `figureKey=` and honour it, and a
  key a live window already holds is refused (measured before that: a file naming
  `SlicesPlot1` came back as `SlicesPlot2`, and `QVizPlotAsStacked` was the last of
  the three still asking for the next key).
- **the windows of a run** — `Viz_API.openWindows()` is the one answer to "what is open":
  the case views of `DTVframeList` first, then `figureframes` walked through
  `FigureTypes.MENU_ORDER`, each window a `QVizWindowRecord` (kind label, icon, label, and
  weakrefs to the frame and the api — a menu line that outlives its window costs nothing, and
  `QVizWindowRecord.frame()` asks `shiboken6.isValid` because a QWidget released with
  `deleteLater()` **keeps its Python wrapper** while anything else holds a reference, so asking
  that wrapper answers `RuntimeError: Internal C++ object … already deleted`).
  `VizGUICommands/VizMenusManagement/QVizWindowMenu.py` draws that list on the application menu
  bar **and** on every shot view's bar — one object, refilled on `aboutToShow` through
  `QVizMenuRefill.refill`. One checkable line per window (the check is the screen, the click
  toggles), grouped by kind, then `Show all` / `Hide all`, then a separate `Delete` sub-menu
  (one line per window plus one `All` per kind); `Next window` / `Previous window` on `Ctrl+Tab`
  / `Ctrl+Shift+Tab` hang on the application bar only, a shot view owning no MDI area. The node
  right-click pop-up lists no window any more — it is about the node under the mouse — and the
  shot view's old *Plot windows* menu is gone. Why `refill` exists: `QMenu.clear()` removes
  actions and **keeps the child QMenus** (measured: **7** children and **0** actions after three
  refills), while `refill()` leaves **1** once the deferred deletes are flushed. A record whose
  window Qt has already taken away is not a state but a leak: `openWindows` runs `Viz_API.
  releaseLeftBehind()` first — the dead registration (figure or case view) leaves the
  bookkeeping, its key goes back to the next window of the kind, and a line in the log of the
  panel names the window, its key and its case — and because the gestures (`windowsFor`) and
  `QVizSaveSession.execute` go through the same release, none of them meets the ghost: this is
  the named-repair for the state a close interrupted between its windows left behind (the T55
  line takes the window down when the case closes it; this one covers the pass that never got
  to it).
- **what the close box of a window costs** — **hide, and keep the key**.
  `QVizMdiSubWindow.closeEvent` and the `QVizClosableWindow` mixin (which answers `windowApi()`)
  ask `Viz_API.closeFromTitleBar`: the window leaves the screen, `figureframes` is left alone, so
  the *Windows* menu still names it (unchecked) and a saved session writes it `hidden`.
  `Close_button_deletes=1` in `$HOME/.imasviz/preferences` makes the box mean what the *Delete*
  line means — `closeWindow`, i.e. hide + `deleteLater()` + `forgetWindow`. Measured before the
  rule: a curve figure closed with its own box left `figureframes` **empty**, its subwindow
  hidden inside `subWindowList()`, its frame alive with no key reaching it, and the next figure
  of that kind was handed `SlicesPlot1` again — two windows under one name, one unreachable by
  any gesture. A plugin window the plugin shows itself (`PlotView:` and `EquiPlotView:` are both
  top-level, parented on the shot view) is not an MDI subwindow, so nothing routes its box for
  it: the frame mixes in `QVizClosableWindow` and answers `windowApi()` with the api it is
  registered in — held through a `weakref`, per the T25 rule.
- **commands** — everything user-facing is a `QViz*` object with an `.execute()` method
  (`QVizLoadOccurrence`, `QVizSelectNodes`, `QVizSelectFromConfiguration`,
  `QVizSaveNodeSelection`, `QVizSavePlotConfiguration`, `QVizPlotOneNode`,
  `QVizPlotAsSlices`, `QVizPlotAsTable`, `QVizPlotAsStacked`, `QVizExportToIDS`).
  `Viz_API` methods are
  thin wrappers that instantiate one of these and call `.execute()`. A command
  raises `ValueError` with the reason; the menu slot that fires it puts that
  reason in the log panel — no dialog lives inside a widget slot, and no gesture
  swallows a failure in a bare `except:`.
- **the selection** — one record only: `dataTreeView.selectedSignalsDict`, keyed by
  `dataSource.dataKey(node)` (name, uri, path, **occurrence**), holding the
  `QTreeWidgetItem` itself. The node carries no `isSelected` flag of its own, and
  neither the menu label nor the label colour reads one; both ask the dictionary.
  The AOS family is `getParametrizedDataPath()` (index *names*, e.g.
  `core.time_slice[i].a`) plus the occurrence — never a regular expression over the
  display path, which does not spell the occurrence.
- **configurations** — `VizConfigurations/QVizConfigurationFile.py` owns the file:
  an `<IMASVizConfiguration kind="plot|selection" version abscissa>` root with one
  `<Quantity path occurrence row column uri/>` each, under `$HOME/.imasviz`
  (`.pcfg`, `.lsp`). Reading dispatches on the **root element**, not the extension,
  and the two shapes the previous writers produced (`PlotConfiguration` with
  `GraphicsWindow/PlotItem/sourceInfo`, `SignalSelection` with `IDSPath`) are still
  read — their paths spelled with dots and brackets, converted by
  `QVizGlobalOperations.makeIMASPaths`, which is why that helper stays. Anything
  else is refused with a `ValueError` naming the root or the parse error; nothing
  about a configuration is raised out of a button or a menu slot. A file written
  now holds no styling, so the "styling is not applied" log line is only for the
  old ones (`styledPanels`).
- **a session** — `VizConfigurations/QVizSessionFile.py` owns the third kind,
  `.vsess` under the same folder and behind the same name guard and listing
  (`EXTENSIONS` gained `SESSION`): an `<IMASVizSession version="5">` root (`1`, `2`,
  `3` and `4` stay readable), one `<Case uri dd_version label>` per case holding
  `<Load ids occurrence slices>`, `<Expanded ids [occurrence]>`,
  `<Selection path occurrence>` and `<PluginWindow key plugin entry ids
  occurrence>`, then one `<Figure key kind [axis] [tensor]>`
  per window holding `<Quantity path occurrence [uri] [row column]/>` and —
  only when the user actually set something — `<Cursors folded><Cursor key
  index/></Cursors>`, `<View x0 x1 y0 y1 autoX autoY xInverted yInverted/>`,
  `<Errors bars="all|step=N" bands="1"/>` and `<Window x y w h maximized
  hidden/>`. Version 4 adds what a hand changed through *Configure Plot*: a
  `<Style trace color style width symbol size fill outline/>` under the
  `<Quantity>` that drew the trace — `trace` being its rank among **that quantity's**
  traces, never its position in the window — and a `<TextStyle side text bold italic
  size/>` under `<Figure>` for the window's own title and axes or under `<Quantity>` for
  the labels of one panel. Both are written **only** for what a hand touched: the frame
  records which traces and labels were touched and the values are read off the live
  curves at save time, so the palette a figure chose for itself is chosen again next
  time rather than frozen into the file (measured: an untouched two-trace figure writes
  **0** `<Style>`, one coloured trace writes **1**; an image window writes neither,
  having no trace to dress). Version 5 adds the colours of a picture window: one
  `<ColourScale map low high/>` under the `<Figure>` — **one for the window**, because
  its pictures share one map and one level range — again written only for the half a
  hand moved, so a window nobody dressed writes nothing and comes back with the map
  this node holds (`viridis`) and the span its own pictures settle on. `QVizSaveSession
  .scaleOf` reads it off `QVizImageColourScale.state()`, which answers `None` for a
  figure that holds no picture, and `QVizRestoreSession.applyColourScale` puts it back
  **after** the styling and **before** the cursors: on a picture window either half on
  its own is a whole answer, and a name this node cannot resolve is named in the log of
  the case while the **range still goes on** (measured: an undrawable map costs the
  colours and not the numbers). A `<ColourScale>` naming neither a map nor a range, an
  unknown attribute, an empty `map` and `low > high` are all refused at the file — the
  last one because pyqtgraph answers the *midpoint* of two reversed ends, so a range
  nobody wrote would reach the screen as a flat one.
  `VizGUICommands/VizSession/` holds the two commands: `QVizSaveSession`
  reads the screen out of the api, `QVizRestoreSession` **replays the gestures**
  rather than rebuilding widgets — the body of `QVizOpenShotView.Open`,
  `QVizLoadOccurrence`, `QVizPlotOneNode`, `QVizPlotAsTable`,
  `QVizPlotAsStacked`, and the plugin entry behind a plugin window — so a restored
  window owns its sliders, its abscissa and
  its menu line; the states are then put back **after** the window is drawn
  and re-shown, in that order: styling (a style is a hand, and a replayed one must be
  dressed before anything moves its traces), cursors (moving an index reloads the curves that
  stand on it), error lines, range, window. Three consequences of that choice,
  each said in the module: the loads are synchronous (a figure whose tree is
  still being built is an empty window), a case that cannot be opened costs
  **its own** windows and names the file and the URI in the log, and the
  selection is applied **last** because a Stacked Plot View is filled from the
  selection of its view. A plugin window (`PlotView:`, `EquiPlotView:`,
  `EquiSurfaces:`) is **not**
  a `<Figure>` — it is not in the MDI area and answers no key of its own — so it
  is a `<PluginWindow>` under the case whose view offered its entry, and the
  restore asks that entry again through `view.pluginCatalog` (built there if the
  menu was never opened) with `QVizPluginAnswers(occurrence, figureKey, time)` —
  `reuse` false, since a restore builds the window rather than redrawing one: nothing
  is asked of the user, where the Profiles occurrence question used to be a **modal
  `QInputDialog`** that held a probe **240 s**, and the `equilibrium` surfaces entry
  its instant the same way. That needs two things of a plugin,
  both in the howto: a `run(context)` that **reads** `context.answers` instead of
  asking, and a
  `QVizPluginWindow(uri, plugin, entry, ids, occurrence, time)` stamp left on the window
  it drew — `time` is what keeps a restore of `equilibriumsurfaces` entry 1 from opening
  that question a second time, and `QVizPluginCatalog.run(entry, answers=)` hands the
  refusal back when the entry asked anyway (its `_NoDialogGuard` takes the dialog down
  first). A window comes back **as its entry draws it**: the
  time index it starts on, not the one a slider was dragged to, and no tab the
  user added. Two things a `<Figure>`
  cannot say are said at the restore instead of pretended: the band of a table
  or stacked window belongs to a **panel**, and an image window answers one view
  box per **picture**. Two Qt facts behind the shape of those elements:
  `QMdiArea` has **no** `saveState`/`restoreState` on this PySide6 (measured with
  `hasattr`), so the place of a window is four numbers in the clear; and
  pyqtgraph **pads** a range it is asked for, so replaying a stored one needs
  `setRange(..., padding=0.)` — asking that box for `[0, 1]` answers
  `[[-0,0416, 1,0416]]` otherwise, and a window would widen at every save.
  A slider's key is the tuple `QVizAxis.key()` answers, spelled
  `AOS/magnetics/flux_loop`, with the **level as a number** — a letter matches
  no axis. Closing the application writes `last_session.vsess` from
  `QVizMainWindow.closeEvent` (before Qt starts taking windows away, not from a
  `destroyed` handler) and the next start **asks** whether to put it back; no
  file, no question, and *Load session* lists it like any other name. **Both ends
  of that are a preference now, and it is off** — `QVizPreferences.Auto_save_session`,
  read from `$HOME/.imasviz/preferences` like the four options before it, decided
  once by `QtVIZ_GUI.autoSavesSession()` (a module function, because `closeEvent`
  and `askForLastSession` are driven on stand-ins that cannot carry a new method).
  Off: nothing is written and nothing is asked, even when a `last_session.vsess`
  an earlier release left is still in the folder.
- **reading a case is lazy** — `QVizIMASDataSource.LAZY_READS` is `True`, so every
  `entry.get()` of the application asks IMAS-Python for a lazy IDS: the handle is a
  window onto the open file, and the values are read when something asks for them.
  Measured on the reference case, walking `equilibrium` occurrence 0: **0,10 s** and
  **+7,7 Mo** lazily, against **3,99 s** and **+122,8 Mo** read whole — and the tree
  is the same either way (**7203** elements, **7030** leaves). Two consequences to
  keep in mind. A lazy handle **dies with the entry**: after `entry.close()` it
  answers `RuntimeError: Cannot lazy load the requested data`, which is why
  `tests/support/caseTrees.py` releases its source through `request.addfinalizer`
  and why `QVizDBEntryRegistry.release()` forgets the lazy handles only once the
  entry is closed (`cache_ids(..., lazy=True)` records which ones). And a lazy IDS
  is **read-only** to IMAS-Python: `put(lazy=True)` answers `Lazy loaded IDSs
  cannot be used in put or put_slice` and `get(destination=lazy=True)` answers
  `Lazy-loaded IDSs are read-only`, so `QVizExportToIDS.wholeCopyOf` re-reads whole
  the IDS it is about to write instead of handing the lazy one over. The marker to
  ask is `ids._lazy`. To know whether a dataset holds anything without reading it,
  `DBEntry.list_filled_paths` answers the filled paths — **141** for `equilibrium`
  in **0,020 s** — but the tree is not built from it; the walk keeps its own rules.
- **MDI** — a `QMdiArea` under `QVizMainWindow` (root window `objectName() == "IMASViz root window"`);
  figures and shot views are `QMdiSubWindow`s inside it. Both the **figure** paths and the
  **shot view** paths ask what a frame's parent *is* (`Viz_API.mdiWindowOf`) before they show,
  hide or delete it — T21 took out of `QVizMainMenuController` the last three comparisons that
  asked what the top-level window was *called*, and the four copies of `getMDI` that no caller
  reached and that all four hinged on that name. The string is still load-bearing in one place:
  `GUIFrame.getMDI` walks it to find the area it hands to `QVizOpenShotView` at construction,
  and `QVizMainWindow.getMDI` returns its own area without deciding anything. Embedding is not
  showing: `QMdiArea.addSubWindow`
  leaves the subwindow hidden when the area is already on screen, which is the state of the
  running application, so `addPlotWidgetToMDI` shows what it embeds — and `ShowDataTree` shows
  the window it embeds a shot view in, since showing the frame is not what makes it visible.
- **the *File* menu belongs to the root window** — `QVizFileMenu` (T46) hangs
  `Save session` / `Load session ▸` / `Quit` (`Ctrl+Q`) on `QVizMainWindow.menuBar()`.
  Before it, the application window had **no menu bar at all** — the only menu bars
  in the package were a shot view's `Actions`/`Node Selection Actions`/`Plot windows`
  (`QVizDataTreeView.addMenuBar`) and the plugins' own — while the manual sent the
  user to `Actions → Save session` and `askForLastSession`'s log said "open it from
  the File menu": the two entries existed only on the start panel's right-click
  pop-up (`GUIFrame.showPopUpMenu`), under no title, and `updateMenu` no longer
  calls `menuSession`. Two things to keep: `Viz_API` is **not** a singleton
  (`QVizOpenShotView.__init__` makes one), so the entries are asked of the start
  window's controller through `QVizMainWindow.startMenuController()` — a controller
  of the menu's own would hold a second bookkeeping of the same windows and save an
  empty session; and the menu is refilled on `aboutToShow`, which means deleting the
  lines it is replacing — `QMenu.clear()` removes actions and **keeps the objects**,
  and a sub-menu parented on the menu (the only shape that survives, see T0/T7/T21)
  stays its child, so a refill that does not delete shows the same entries twice.
  Since T52 both that menu and the *Windows* menu answer it with the one helper,
  `VizGUICommands/VizMenusManagement/QVizMenuRefill.refill(menu)`; the *Windows* menu
  of the application bar hangs next to *File* (`QVizMainWindow.addWindowMenu`), and
  `Plot windows` is gone from the shot view, which hangs a *Windows* menu instead.

Naming convention: Qt widget classes are prefixed `QViz` (`QVizCurvePlot`, `QVizLogger`);
plain API/framework classes are not (`Viz_API`, `VizPlugin`). `__init__.py` files re-export with
relative imports (`from .QVizLogger import QVizLogger`) and a `# __init__.py` first line, so
callers import as `from imasviz.VizUtils import QVizLogger`.

## Plugin system

`imasviz/VizPlugins/` is an extension mechanism, not dead code. To add a plugin:

1. Create `imasviz/VizPlugins/viz_<name>/PluginName.py` subclassing `VizPlugin` and
   declare **two attributes**. The contract is declarative: no method is asked of a
   plugin any more.

   * `SCOPE = QVizPluginScope(kind, ids=(), where=None)` — one of **five** places,
     or a tuple of scopes when a plugin is offered in two places (`VizPearsonCoupling`
     is one line on the `magnetics` root and one on the case's own menu bar):
     `IDS` (an IDS root; `ids=` names which, empty meaning any root), `NODE` (a
     quantity; `where=` a predicate over the node), `CASE` (the case's own menu bar),
     `APP` (the application's), `FIGURE` (the right-click box of a window of curves).
     A plugin naming no `SCOPE` is offered nowhere and named in the log for it; a
     `CASE` / `APP` / `FIGURE` scope given an `ids=` or a `where=` is refused at
     construction, because those places have nothing to match.
   * `ACTIONS = (QVizPluginAction(key, label, run=), …)` — `key` is the stable number
     the menu, the session and the agent all address the line by, `label` what the
     line says (a plain string; its tooltip defaults to it), `run(context)` the work.
     `ACTIONS` is read while the class body runs, so any name a `run` refers to must be
     defined **before** the class. To offer a subset of the actions for one place and
     not another, or to refuse a place out loud, override `offered(context)` — raising a
     `ValueError` there drops the line and names the reason in the log of the case. No
     shipped plugin overrides it today; it is the extension point the framework asks.

   The one argument of `run` is a `QVizPluginContext`: `api` (always the session's
   own), `view` (the shot view — `None` for `APP` and `FIGURE`), `node` (the node the
   gesture was made on), `figure` (the frame whose menu box was clicked, `None`
   elsewhere), `scope`, `occurrence` (the one to draw: the session file's under a
   replay, otherwise the first the case holds) and `answers` — a
   `QVizPluginAnswers(occurrence, figureKey, time)`, `None` when the line came from a
   menu. A refusal is a `ValueError` with the reason in words.

   What the old contract made a plugin write — `isEnabled`, `getEntries`,
   `getAllEntries`, `getPluginsConfiguration`, `getDescription`,
   `execute(vizAPI, pluginEntry, number)` — is gone, and with it the
   `setSelectedTreeNode` / `setDataTreeView` binding: the context carries the case and
   the node, and `test_43` pins that `context.view` **is** the view whose catalog built
   the entry (the binding bug this replaced answered `AttributeError` inside the action
   and looked like a broken plugin rather than an unbound one).

   A window the plugin draws is in a session only if the plugin says so: it leaves a
   `QVizPluginWindow(uri, plugin, entry, ids, occurrence, time)` stamp on the frame it
   registered (`VizPlugins/VizPlugin.py`) — `time` is the instant that entry answered,
   `None` for one that asks none. A restore replays the action with
   `QVizPluginAnswers(occurrence, figureKey, time)` so the entry draws that window
   without asking again. Two things the framework now owes that caller:
   `QVizPluginCatalog.run(entry, answers=)` **returns the refusal** (`None` when the
   action ran) — the log panel is where a user at a menu reads a refusal, and a tool
   call has no log panel in front of it — and while answers are handed,
   `_NoDialogGuard` closes any modal window as it appears and refuses the entry by that
   dialog's title, because a `QDialog` runs a nested loop on the GUI thread and an
   offscreen session has nobody to press a button (measured: **300 s** and
   `The GUI thread did not answer in 300 s`). A window the plugin
   shows itself is a third thing the plugin owes: it is not an MDI subwindow, so nothing
   routes its close box — the frame mixes in `QVizClosableWindow` and answers `windowApi()`
   with the api it is registered in, which is what makes that box hide the window and keep
   its key (or close it for good under `Close_button_deletes=1`) instead of leaving a window
   no *Windows* menu line can bring back.

   **An entry asked twice draws into the window that stands.** The same stamp answers
   the other question — "did this entry already draw a window?" — through
   `Viz_API.openWindowOfPluginEntry(uri, plugin, entry, occurrence, time, ids_name)`.
   It has to be the stamp: the key says the kind, the registry says the case, and
   **nothing else says which entry** drew a window. `McpGuiCore.run_plugin` asks it and
   hands the answer back as `QVizPluginAnswers(…, figureKey=standing, reuse=True)`;
   `reuse` is the fourth field of that record and is **false** for a session replay,
   which names the key its file gave and means to build the window (so the strict
   refusal of `FigureKeyFor` — a key a live window holds is refused — still stands
   there). Each window-owning plugin answers `reuse` its own way, and only the three
   that stamp have anything to answer: the surfaces entries take the row and the
   profile stack back (`QVizEquilibriumFigure.clearDrawings`, called **after** the reads
   answer so a read that fails leaves the window as it was) and lay the new read down;
   the Profiles panel and the matplotlib chart put the standing window back on the
   screen instead of building a second one. `ids_name` is not decoration: one Profiles
   entry earns one panel per IDS, all stamped with the same plugin, entry and
   occurrence, so an ask for the `equilibrium` panel would otherwise redraw the
   `magnetics` one. What still doubles is asking an entry **and** the tool that entry
   answers with — `equilibriumsurfaces` entry 0 *is* `equilibrium_surfaces` — so the
   tool descriptions say « ask one ». A *menu* click is not a reuse (`answers is None`)
   and keeps its own behaviour per plugin: a second click on the chart line earns its
   own key (`test_53`), a second click on the Profiles line brings the panel forward
   (`test_88`). Pinned by `test_30` (the lookup), `test_53`, `test_54`, `test_88` and
   `test_100` (the entries, on the case).

2. Register the class in the `RegisteredPlugins` dict in `VizPlugins/VizPlugin.py`
   (`'PluginName': 'viz_<name>.PluginName'` — the class must bear the key's name, since
   that is what the catalog takes out of the module). **Eight** are active:
   `equilibriumcharts`, `equilibriumsurfaces` and `equilibriumprofile` (the three
   in `viz_equi/`), `VizProfiles_plugin`, `VizEventDetection`, `VizSpectral`,
   `VizDerivedQuantities` (`CASE` scope) and `VizPearsonCoupling`.
   Several entries are commented out —
   an unregistered plugin never loads, and a registered path that no longer resolves is
   refused in the log of the case without costing the other plugins. No submodule-provided
   plugin remains: the ETSViz submodule and `imasviz/VizPlugins/viz_ETS/` were removed on
   request, so `'ETSpluginIMASViz'` must stay commented out (an active entry would now
   raise `ModuleNotFoundError`). **That table is what IMASViz ships, and a plugin of the
   user's own does not belong in it** — see *Two origins* below. `registerPlugin`, which
   used to write into it at run time, is gone: a catalog is built once per shot view, so a
   plugin injected that way was on one view's menu for ever and on no other's at all, and
   it made a shipped name look editable when nothing in that table is.
3. `.ui`-based plugins register a **dictionary** in `RegisteredPlugins` instead of a
   module path — `UiFile`, `dir` (anchored on `os.environ['VIZ_HOME']`), `targetIDSroot`,
   `targetOccurrence` — and are loaded by `QVizPluginCatalog._loadUiPlugin` with
   `PySide6.QtUiTools.QUiLoader` (`from PySide6 import uic` does not exist in PySide6 6.6).
   Such a window claims one IDS, and its one menu entry is the window itself, which loads
   that IDS through `QVizLoadOccurrence`. Measured limit: a `.ui` drawn around a widget
   class of its own cannot be shown on this stack — Qt answers *"unable to create a custom
   widget of the class 'exampleWidget'; defaulting to base class 'QWidget'"* and drops the
   connections the file makes to it (10 in `examplePlugin.ui`), and overriding
   `createWidget` changes nothing because it is never called; such a plugin is refused by
   name, naming the class. **The repository's own sample of that shape is gone** —
   `9b438cf` took `imasviz/VizPlugins/viz_example/` away (its `exampleplugin.py`, its
   `.ui` and its `run_plugin_ui_standalone.py`), so there is nothing left here to try the
   loader on; the commented-out `example_UiPlugin` entry of `RegisteredPlugins` still
   names that deleted folder, as the shape and not as an offer. `_loadUiPlugin` itself is
   live and unchanged.
   The SOLPS plugin (`viz_solps/`, 11 files and 1 451 lines, with its own `SOLPSwidget`
   class and a `.ui` that lost 3 connections the same way) was removed on request: it was
   never registered, and the manual's section that documented it is gone with it.
   The Slice plugin (`viz_slice/`, one `IDS`-scoped line — *Draw the slice of the
   `<ids>` IDS…*) was removed on request for the same reason as SOLPS: the user who
   asked for it reported that it did not work. Its `draw()` was only a call to
   `McpGuiCore.plot_slice_all`, so that gesture went with it rather than stay as
   code nothing reaches; `plot_slice` (a value interpolated at an instant the caller
   names) is a **tool** and stays. `test_20` refuses the return of both names.

The menu side is two modules: `VizPlugins/QVizPluginCatalog.py` (the registered plugins of
one shot view, imported and built **once for that view**, each asked on its own, every
refusal named in the log of that case — reachable as `dataTreeView.pluginCatalog`) and
`VizGUI/VizGUICommands/VizMenusManagement/QVizPluginMenu.py` (the "Plugins" sub-menu the
three gestures share: right click on an IDS root, right click on a quantity, Shift+right
click anywhere; it answers how many lines it added, so an empty sub-menu is not left on
screen, and builds that sub-menu with its parent at construction — `addMenu(title)` hands
out a QMenu the Python wrapper owns, which then dies before it can be clicked).
The other three places ask the same catalog other ways: `caseEntries()` for a shot view's
own menu bar, `appEntries()` for the application's (`QVizPluginCatalog(api=...)`, no case),
and the module-level `figureMenuFor(frame, menu)` for a curve window's right-click box —
that one needs no catalog instance (the frame is the place, no per-view cache) and holds a
`weakref` to the frame in the lambda, never a context. `run(offer, answers=)` returns the
refusal, `None` when the action ran.
`QVizPluginsHandler` and `QVizPluginsPopUpMenu` are gone, and so are the per-name lookup
tables `VizPlugin` used to carry: a plugin is asked itself, once per view. **One asymmetry
to know before offering to fix it:** `figureMenuFor` walks `RegisteredPlugins` and imports
under `imasviz.VizPlugins.` only, so a plugin of the user's own that declares `FIGURE` is
offered nowhere — the other four places go through a catalog, which also looks at
`$HOME/.imasviz/plugins`.

**Writing one from a prompt** is `VizPlugins/plugin_coding.py` + `QVizPluginCodingWindow.py`, reached from `File → Create plugin with agent...` (`QVizFileMenu.openPluginCoding`). Two LLM roles on their own `LLMClient`s sharing the `AgentLLM*` endpoint and key: the coder on `AgentLLMModel`, the orchestrator on `AgentOrchestratorLLMModel` (empty = the coder's model; parsed as `option26` in `QVizGlobalValues`, edited in the preferences box). The orchestrator (`propose_spec` / `refuse`, `MAX_SPEC_TURNS=3`, `MAX_CLARIFY_ROUNDS=3`) turns the prompt into a spec and answers coder questions; `refuse` is now a pause, not a stop — the job emits `clarify`, the human answers, and it resumes. A valid spec pauses again on `specReview` for approval or editing (`MAX_SPEC_REVIEW=3`, re-validated by `_normalizeReviewedSpec`) before the coder starts, and the coder sees the specification alone. A coder (`MAX_CODER_TURNS=12`) writes one module via bounded tools (`read_template`, `read_shipped_plugin`, `ask_orchestrator`, `write_plugin`, `check_plugin`, `finish` — `finish` only after a passing check) and verifies by `compileCheck` + import. Pauses wait on `threading.Event`s polled against the stop flag; the tracking window answers through `submitAnswer`/`submitSpec`. Writes go through `writeGeneratedPlugin` at the disk boundary (name via `pluginNameFor`, folder-free, CeCILL header, AST shape: one `SCOPE = QVizPluginScope(IDS, ids=(<spec IDS>,))`, non-empty `ACTIONS`; the shipped template's `self.SCOPE`/`self.ACTIONS` form is accepted). The import check goes through `GuiDispatcher` → `watcher.reload()` + `QVizPluginMenu.appCatalogOf(api).refused` on the GUI thread; without a dispatcher it falls back to `_importProblemLocally` (forget → attach → import, in that order). `PluginCodingJob` is a `QObject` emitting `line`/`finished`/`clarify`/`specReview`; the tracking window runs it in a daemon thread, swallows the re-raise after `finished` (the signal already said it), and ends in a non-modal "loaded" state with editor/manager buttons. v1 is creation only, one module, `IDS` scope; pinned by `tests/test_240_plugin_coding_with_agent.py` (scripted fake LLMs, one per role).

### Two origins: what IMASViz ships, and what this user wrote

`VizPlugins/QVizPluginSource.py` owns the difference, and the whole point of it is what
may be **written**. A plugin is either `builtin` (the `RegisteredPlugins` table, code
under `$VIZ_HOME/imasviz/VizPlugins/`) or `user` (a folder of their own,
`$HOME/.imasviz/plugins`, next to `preferences` and the `.pcfg` files). `writable` is
`origin == USER` and nothing else, so the three places the boundary is answered cannot
disagree: the editor's text area, the *Read...* / *Edit...* button of the *Plugins*
window (a shipped plugin reads, a user's own edits), and `writeSource`, which refuses the
write whatever asked for it. Reading a shipped plugin is useful only if changing one starts
from it, so `copyIntoUserFolder` takes its **whole folder** — sub-packages included,
`__pycache__` left out — renames the module to the class name and rewrites that identifier
across every file it copies (measured for `VizProfiles_plugin`: the copy carries **3**
files — the entry module and the two of its sub-package — and rewrites the name in **1**
of them, because since the panel replaced the plugin's own grid only the entry module
spells `VizProfiles_plugin`; `test_82` pins both numbers and compiles every file of the
copy), and returns the
copy plus the files it touched; the file is renamed **before** the words are rewritten, or
the answer names paths that no longer exist.

What is in the user's folder is **found by looking**, not registered: a folder counts as a
plugin when it holds a module declaring a class of that module's name, read off the
*source* with `ast` (`declaresClass`). Listing must not import — importing is where the
cost is (the shipped set alone is where matplotlib comes in). A file that no longer parses
is still listed: the plugin the user broke in the editor is the one they most need to
open, and the catalog is where it is refused, by name. A name is a folder, a module and a
class at once, so `checkPluginName` refuses what is not an identifier and what IMASViz
already ships; `pluginNameFor` is the **one** spelling rule, asked by the creator and by
*copy into my plugins* alike (two rules is how a plugin ends up with a module whose class
has another name — the one thing the scan cannot read).

A user plugin is imported under a **synthetic package**, `imasviz_user_plugins`, a module
object with a `__path__` — not a `sys.path` entry, which is process-wide and already
mutated at import time here. One package name gives every plugin a stable import name,
which is what a reload needs: `forgetUserModules()` drops the whole subtree, the folder's
own package with it (`importlib.reload` of one module leaves its siblings and the parent's
cached attribute alone, so a deleted plugin would never be forgotten at all).

Four modules carry the feature: `QVizPluginSource` (the boundary and the disk),
`QVizPluginEditor` (a `QPlainTextEdit` with line numbers — every refusal IMASViz answers
about a plugin names a line), `QVizPluginManager` (the table of both origins, opened from
*File → Plugins...*, with `New plugin…`, `Read…`/`Edit…`, `Copy into my plugins…`, `Reload
now`, `Delete`), and `QVizPluginWatcher` (the hot reload, held by `QVizMainWindow` as
`pluginWatcher` — one instance per session, not per view). `File → New plugin...` and
`File → Plugins...` are two of the `QVizFileMenu` entries. `createPlugin` writes into the
user folder, and its template draws through `QVizPlotOneNode` — the same command the tree's
*Plot* gesture uses — so the first click on a freshly created plugin puts a real figure in
the MDI area instead of printing.

The manager's table answers **five questions in five cells** — name, whose, active, state,
where the file lives — and its indexes are named (`WHOSE`, `ACTIVE`, `STATE`, `WHERE`),
because for a while they were not: the active/inactive check box was appended to the
header but written at column 2, the column the state word had just been written into, so
`refused: SyntaxError …` and `not asked yet` disappeared from the screen and a plugin the
catalogue refused looked fine (`manual/plugins.rst` had been describing five columns
throughout). `ok` / `not asked yet` / `refused: <why>` is a different answer from *is it
switched on*, and `test_82` now pins that a row can carry both at once.

**What a reload does and does not do**: `QVizPluginCatalog.reload()` puts one view back to
the disk, `reloadEverywhere(api)` every open view (and answers how many, because a reload
nobody can count is a reload nobody believes); the sub-menu is rebuilt on every right click,
so no Qt menu surgery is needed. A window a plugin already opened is **not** re-drawn, and
a shipped plugin is never re-imported mid-session (two copies of its classes, with
matplotlib bound to both, is how a session ends up with figures that refuse each other).
Three `QFileSystemWatcher` facts decided the watcher's shape, measured on this Qt: an
in-place save is **one** `fileChanged`; a save by rename (vim, emacs) is **two** signals —
a `directoryChanged` and a `fileChanged` naming the *old* path — and afterwards the file is
**no longer in `files()`**, so `watch()` has to run again after every flush; a file that
appears announces itself **only** as a `directoryChanged`. Hence one debounce timer
(`DEBOUNCE = 300` ms) and a `compileCheck` **before** anything is replaced: a half-typed
file costs its own entry — named in the log of every open case with the line that stopped
it — and the module that answers the menu today stays.

Two PySide6 6.6 facts found the hard way while wiring this: `QFileSystemWatcher` is in
`QtCore`, not `QtWidgets`; and `QPlainTextEdit::viewportOffset` — the method every Qt
line-number snippet calls — is **protected in C++ and not exposed** (`hasattr` answers
False; `contentOffset` is the one that exists). Asking for it raised inside a paint event,
which left the paint device open (`QPaintDevice: Cannot destroy paint device that is being
painted`) and killed the process in a **later** paint event, in another window, with
nothing in the traceback naming the file at fault — so `paintLineNumbers` ends its painter
in a `finally`.

The two demo scripts that spoke the abrogated contract --
`imasviz/VizPlugins/test_imas_viz_plugin.py` and `imasviz/VizExamples/test_plugin.py` --
were deleted with the plugins they called. To exercise a plugin without the full GUI,
drive the framework instead: `tests/test_43_plugins_in_the_menu.py`
registers stub plugins through a fake module in `sys.modules` and asks the catalog, and
`tests/test_54_equilibrium_surfaces_on_a_real_case.py` runs a shipped entry against the
reference case through `catalog.run(entry, answers=...)`.

**Eight** plugins are registered (`VizPlugin.py:236-254`), and the case-running ones are
run end to end on the reference case by `tests/test_51_*` and `tests/test_85_*` (Profiles),
`tests/test_69_*` (what a session does with a Profiles window), `tests/test_53_*`
(the Equilibrium chart), `tests/test_54_equilibrium_surfaces_*` (the flux-surface
window — read, figure, menu and session) and `tests/test_equilibrium_profile_heatmap_*`
(the quantity overlaid on the geometry — read, figure, menu). The two bricks of the figure's right click
(`VizEventDetection`, `VizSpectral`) and the case brick (`VizDerivedQuantities`)
are pinned layer by layer by `tests/test_152_*`–`test_160_*` (pure,
surface, GUI), their scope and registration by `tests/test_162_bricks_as_plugins.py`, and
the user's switch over them by `tests/test_161_plugin_active_state.py` — not against a
pulse.
The Equilibrium chart (`viz_equi/equilibriumcharts.py`, **1 253 l.**, author J. Morales) is
the only matplotlib window in the application: it does not draw through the axes model, so
it is registered under its own `FigureTypes.EQUILIBRIUMPLOTTYPE` (`EquiPlotView:`) — one of
the **eight** `MENU_ORDER` kinds, so a line of the *Windows* menu and one of its *Delete*
sub-menu reach it.
sub-menu reach it. Like the Profiles panel it serves the case of the shot view that
opened it — a `None` node in `figToNodes`, registered **before** the frame is, so the
*Windows* menu lists it in the case's group and the case's gestures (*Close this case*,
*Show only this case*) reach it — while the "add this quantity to that figure" entries
still do not offer it, because they offer figures kind by kind and none of them fills a
matplotlib window. Its window is parented to the shot view and is **not** an MDI
subwindow (`mdiWindowOf` answers `None`), so it goes
with the view it came from — and since the parent closes it down, `RemoveDTVFrame`
releases its bookkeeping on the same pass (`Viz_API.windowsTakenDownWith`), which is
what stops a closed case from leaving a dead line in the *Windows* menu and a figure
number no window is ever entitled to again; **6,73 s** cold for the first run of a
process, **0,98–1,45 s**
once the IDS is in memory. And `QVizPreferences.Ignore_GGD` does **not** cover the plugin's
own `get`: with the GGD walk of the tree reactivated, the same case cost **287 s** in a
probe, which is why `test_53` pins that preference at **1**. Because that window is shown
by the plugin and not embedded, its close box is routed by the frame itself: `PlotFrame`
mixes in `QVizClosableWindow` and answers `windowApi()` with a `weakref` to the api it is
registered in, so its box hides it and keeps its key like every other window's.

### matplotlib is not pinned here

The plugin's drawing library comes from `~/.local/lib/python3.11/site-packages`, not from a
module — measured **3.11.2** on this node, while the sources were written against something
older. Two call shapes that file used are refused by it, and both failures land inside a Qt
slot, so the traceback prints and the caller is not told: `set_xdata(<number>)` answers
`RuntimeError: x must be a sequence` (a vertical line carries two points: `set_xdata([v, v])`),
and `grid(b=…, which=…, linestyle=…)` answers `ValueError: keyword grid_b is not recognized`
(as soon as another keyword follows `b=`, use `grid(True, which=…, linestyle=…)` /
`grid(False)`). Check the matplotlib version before blaming a plugin for a blank window.

## Development conventions

- **License header is mandatory and byte-exact.** Every `.py` file (and the RST files) begins with
  the 4-line CeCILL-C copyright block followed by the authors banner:

  ```python
  # ****************************************************
  #     Authors L. Fleury, X. Li, D. Penko
  # ****************************************************
  ```

  Any new source file must carry the identical header; `git log` shows it was applied repo-wide
  in one commit.
- **Commit messages**: plain capitalized imperatives, no Conventional-Commit prefixes —
  `Renaming UAL_VERSION to AL_VERSION`, `Adding license header to all source files`,
  `README: fixing requirments`. Match that style.
- **Branches**: `main` (current, `origin/HEAD`) and `origin/develop`. The README tells users to
  `git checkout develop`; verify the live branch with `git branch` before assuming which one a
  fix belongs on.
- `resources/VizIcons/` holds the `.svg`/`.png`/`.ico` icon set (the `README.txt` there
  documents the ImageMagick/Inkscape regeneration commands). Icons are resolved at runtime
  through `$VIZ_HOME` in `GlobalIcons`.
- `.gitignore` excludes IDE project files, `doc/build/`, and the test artefacts
  (`__pycache__/`, `.pytest_cache/`, `.coverage`, `/htmlcov/`).

## Testing

There is now a **pytest + pytest-qt suite in `tests/`** (outside the package), with
`pytest.ini` at the repo root and `TESTING.md` as the user guide. Run it from the repo
root after loading the modules:

```bash
python3 -m pytest tests/ -q     # 2254 passed, 12 warnings, 1118,81 s (0:18:38), offscreen
                                # — measured 2026-11-23 on feature/tensor-plot-core
```

The 12 warnings are pyqtgraph's own (`parametertree`: *Parameter has no default
value*), raised by `test_57` building the export dialogue — see the `pytest.ini` note
below. There is no xfail in the tree any more (`KNOWN_UNIMPORTABLE` is empty, see the
import sweep). Two ids were red on this branch until 2026-11-22, and what they were is
worth keeping, because both were **expectation against mechanism** misses rather than
flakes: `test_71` freezes the whole right-click menu of a curve figure and had taken no
notice of the two `FIGURE`-scoped sub-menus (`Événements`, `Spectre`) `27ceeaf` added —
the menu was right, the frozen list was old; and two `test_82` ids caught a real
regression from `e5bd281`, where `QVizPluginManager.refresh` wrote the *State* cell and
then put the active/inactive check box on top of it — same column — so a plugin the
catalogue refused answered an empty cell. The manager now names its column indexes
(`WHOSE, ACTIVE, STATE, WHERE`) and the check box has a column of its own, `Active?`. The
manual (`manual/plugins.rst`) had been describing **five** columns all along: the code
had drifted from the doc, not the other way round.

Two uncontended runs of the same tree (T50) agree at **874,27 s** and **875,65 s** for
**1429–1461** ids. Two runs on 2026-11-22 answer **1101,94 s** for **2247** ids and
**1075,56 s** for **2248**: 54 % more ids for ~35 % more wall time, so the growth of the
suite is not what pushed the wall clock past the ~13 min this section used to quote. ~13
to ~18 min is what this suite costs on this node right now. Wall time belongs to the node
(AFS, other tenants), not to the tree: quote it with its date, and never explain it
without measuring.

`tests/conftest.py` sets the whole environment (`VIZ_HOME`, `IMAS_VERSION`,
`UDA_DISABLED`, `QT_QPA_PLATFORM=offscreen`, …) at conftest
import time, **before** any test imports `imasviz` — which is mandatory, because
`QVizGlobalValues` and `QVizGlobalOperations.checkEnvSettings()` can `sys.exit()`.
Markers: `ui`, `dd`, `case`; `timeout = 180` caps every test. There is **no xfail left
in the suite**: the only imperative xfail list is `KNOWN_UNIMPORTABLE` of
`tests/test_99_import_sweep.py`, and it has been empty since `9b438cf` removed
`viz_example/exampleplugin.py`, the one module of the package that could not import.
(`TESTING.md` §4 still describes the old entry — not re-checked here.)

`pytest.ini` carries one `filterwarnings` line, narrowed to
`matplotlib.backends.backend_qt`, and its comment says why: that module asks Qt
for the deprecated `AA_UseHighDpiPixmaps` attribute **every time it is asked for
an icon pixmap**, and `QApplication.setStyle`/`setStyleSheet` re-polishes every
live widget — so a test that dresses the application while another file's
matplotlib toolbar is still alive collects one warning per icon per dressing
(**1940 warnings** on such a run before the filter, **0** from the same file run
alone; a real session dresses the application once, before any plugin window
exists). Anything raised from IMASViz's own code still shows. The 2026-11-22 run answers
**12 warnings**, and none of them are that module's: all 12 come from
`pyqtgraph/parametertree` (`Parameter has no default value. Pass a default, or use
setDefault()`), raised by `test_57` building the export dialogue. So the filter line is
not what keeps a run near-silent, and a warning count is not a signal to chase here.

The suite runs on **one numpy generation and the tool has to survive the other**.
Measured here: the module stack brings numpy **1.26.2**
(`SciPy-bundle/2023.12-iimkl-2023b` on the intel stack this checkout runs on) and
`~/.local` holds **2.4.6**, with the module
paths winning `sys.path` — so every case test, every plugin and every plot of this
suite runs on NumPy 1, and a name only NumPy 2 refuses is invisible to all of them.
That is how the Equilibrium overview plugin died in the field: `np.dtype((np.unicode_,
12))` answers `<U12>` under 1.26.2 and raises `AttributeError` under NumPy 2, and every
test that ever drove that plugin passed. The suite **cannot** be moved onto numpy 2 here
to watch it fail — forcing `~/.local` first makes `import imas` die in scipy with
`numpy.dtype size changed, may indicate binary incompatibility`, the Access Layer being
compiled against numpy 1. `tests/test_78_*` is the guard: an AST walk of every source of
the package (following `import numpy as np` and `from numpy import x` alike) against a
table of names measured present on NumPy 1 and refused on NumPy 2, the far generation
read in a subprocess and the table's own recommendations checked on both sides. Two
asymmetries worth knowing before editing that table: `np.float_` is refused by NumPy 2
and answered here — the canonical-looking spelling, and the shape of answer numpy's own
message suggests — while `np.bool` is refused **here** (removed in 1.24, with a
`FutureWarning`) and answered by NumPy 2, where it names the scalar type.

A test that **shows** a plot frame must keep it alive for the whole session —
`support/ownership.py`'s `keep()`, which is what the application does through
`Viz_API.figureframes`. Measured: of the 110 plot frames a run builds, 79 lose their
Python wrapper before the run ends, and the 11 that had been shown without being
closed are the ones a queued paint event can kill the process on — the run died at a
fixed position with `Fatal Python error: Segmentation fault` inside pyqtgraph's
`GraphicsView.paintEvent`, in a file several away from the one at fault. An autouse
fixture in `conftest.py` now names the test at fault at its own teardown; a frame
never shown, or closed before it is forgotten, is not a hazard (the production
refusal paths close the window they opened, and that cleanup is what tests check
for). Since T21 the guard counts **hidden** as another way out of the paint queue,
which is what production uses when it deletes a window rather than refusing:
`Delete` on a shot view hides the MDI window — a hide reaches the children
recursively — and then asks Qt to delete it, so the preview plot nested in that
frame dies legitimately. `test_44` pins both halves, including the recursive hide.

The suite does **not** isolate `$HOME`. A test that lets the application write a
configuration, a preference or a plot-configuration file writes into the real
`~/.imasviz`; `tests/test_39_configurations.py` shows the pattern — point `HOME`
at `tmp_path` with `monkeypatch`, which works because those helpers read `HOME`
when they are called, not at import.

It does **not** isolate the case either. `dataSource.data_entries` is
`QVizDBEntryRegistry.ids_cache(uri, mode, dd_version)` — one dict per **case** for
the whole process — so any file that opens the reference case shares its cache,
and a test that asserts that cache is empty, or asserts the exact set of files an
export writes, is reading whatever the earlier files left behind (measured in a
full run: `calorimetry/0` through `tf/0` before another file's first load). The
application never meets it, because `QVizOpenShotView.Open` reuses the one view of
a case. A test that needs a cache of its own has to own a case, and that case has
to be copied **through the Access Layer**: the reference run directory holds one
6 365-byte `master.h5` whose groups are HDF5 links into `../4/equilibrium.h5`, so
a file-system copy answers `Unable to open HDF5 group: equilibrium`.
`tests/test_49_export_then_open_what_was_written.py` shows both patterns.

`tests/test_45_one_user_journey.py` is the one file that joins gestures into a
continuous journey (open a case, load, select, draw, save, replay in a second
window on another shot, close it), and it carries two constraints worth knowing
before writing any case-driven test. A shot view **must** be built through
`Viz_API.CreateDataTree` — the call `QVizOpenShotView.Open` makes — because that
is what appends the frame to `DTVframeList` and the view to `DTVlist`; a frame
constructed by hand with a bare `Viz_API` passes each gesture in isolation and
then cannot draw a selection: `QVizPlotAsSlices` defaults to `all_DTV=True`, asks
`api.DTVlist`, and answers `ValueError: No signal selected.` on a selection the
view itself holds. Second, the journey is one scenario, so its tests run in the
order written and assert on the figure keys the api handed out while they ran.
`QVizDBEntryRegistry` is one dict for the process: other files open the same case,
so a reference count there is only meaningful as an invariant (the reference case
sits at 12 in a full run), and `RemoveDTVFrame` → `forget_case` drops the whole
record for the case it was the last to show.

The real-case files are where the suite's time goes, and one walk dominates:
`tests/test_46_time_slices_on_a_real_case.py` alone is **+42 s**, because asking
`equilibrium` for *all* its time slices keeps **164 792** signals and takes **26 s**
to walk (a plain load keeps one slice: **3 368** signals). Those numbers are pinned
in the file so nobody re-measures them; a slice index the case does not hold is
**not** raised at the caller — `QVizIDSViewParser.run()` catches the `ValueError`
and consigns it to the log of the case, so the assertion belongs on the log
(`caplog`), and the refused view is left with nothing loaded at all.

The environment modules must be loaded in a specific order here: `ach-modules`
auto-loads `UDA/2.9.0` and `IMAS-AL-Core/5.5.1`, which conflict with the
`IMAS-Core/5.7.1` stack, so both have to be unloaded first or `import imas` fails.

### The legacy scripts in VizExamples are demos, not tests

- `imasviz/VizExamples/example{1,2,2b,3,4}.py`, `test.py` — scripted usage of the
  `Viz_API` without the GUI. (`test_QVizPlotLayoutWidget.py` was one of them until T22(c)
  deleted the widget it drove; `test_plugin.py` and its counterpart `test_imas_viz_plugin.py`
  were deleted with the plugins they called.)
- They instantiate a `QApplication`, build a hardcoded datasource dict, and call the class
  directly. To "test" a change, add such a script and run it — but note it needs the IMAS HLI
  and a real case to be meaningful, which is unavailable in most checkouts.
- They are not self-bootstrapping: they need `$VIZ_HOME` on `sys.path`. Prepend it
  (`PYTHONPATH=$PWD:$PYTHONPATH`) — assigning `PYTHONPATH=$VIZ_HOME` *replaces* the
  `PYTHONPATH` the modules export and the `PySide6`/`imas` imports then fail.

### Why those scripts cannot be automated

Two verified properties make them unusable in automation:

- They end with `app.exec_()`, which **never returns** — wrap them in `timeout` or they hang
  until you kill the GUI (a `timeout 45` run of `test_QVizPlotLayoutWidget.py` exits 124).
- Most call `QVizGlobalOperations.askForShot()` (`QVizGlobalOperations.py:413`), which is a
  **`QInputDialog`**, not `stdin` — the shot cannot be fed from a pipe, and the process blocks
  on the dialog before doing any work.

## Pitfalls and code smells already present

Do not "clean these up" while doing unrelated work — they are existing, intentional-looking
artifacts of this codebase, and several are load-bearing:

- The `eval`-on-an-IMAS-symbol-name idiom is **gone** — T31 took out its last two
  homes, `QVizTreeNode.evalPath` and the **15** sites of the Profiles plugin's
  `viz_profiles/VizProfiles.py`. It was never a way to reach generated IDS classes
  (`imas.<ids>` does not exist on this node), and it was never a way to read a value
  either: every site was fed by `exec(idsName + " = self.getIDSRef()")`, which writes
  into the **frame-locals mapping of its caller** and leaves `eval` to find that name
  back there. That is a CPython implementation detail — it answers on this node's
  3.11.5, it stopped answering on a newer CPython elsewhere, and every node of a real
  session died with `NameError: name 'magnetics' is not defined` inside `updateStyle`,
  with nothing in the traceback naming the case or the IDS. A path is walked off the
  loaded IDS object now (`QVizTreeNode.resolveIDSPath`), which is also **3,6×** faster
  on a real view. Do not add an `exec`/`eval` pair back; `test_56` compiles the module
  and refuses the names. Earlier T12/T13 had already taken out the 6
  `eval("imas." + idsName + "().getMaxOccurrences()")` sites — do not "restore" those
  either; the case answers that through `DBEntry.list_all_occurrences`.
- `sys.path.append(os.environ['VIZ_HOME'])` is done for side effects at import time, so import
  order matters. It used to append `$HOME/.imasviz/VizGeneratedCode` too, for the generated
  parser classes: that folder is gone with the reflection based parser.
- Mutating `os.environ` as module state in `QVizGlobalValues` means import order and repeated
  imports have visible effects.
- `pyqtgraph.exporters.Exporter.Exporters` is a **class** attribute, and the export dialogue
  fills its format list from it each time it is built (`exportDialog.py:104`): a module that
  edits it edits every figure of the session, not the plot that asked. The Profiles plugin
  did exactly that from its view box's constructor — measured on one curve figure, the
  dialogue answered **5** formats before a `CustomizedViewBox` existed and **4** after, the
  missing one being the `Matplotlib Window` the manual documents — and the copy it meant to
  put in that place (`VizGUI/VizExporters/QVizMatplotlibExporter.py`) was imported by nobody,
  so its `register()` never ran and the patch only ever subtracted. T23 deleted the class,
  its directory and the patch; `test_57` refuses any module of the package naming
  `Exporter.Exporters`.
- `QVizGlobalOperations.check(...)` / `checkEnvSettings()` print and exit rather than raising
  typed exceptions — error handling at the GUI level expects `ValueError`, so wrap accordingly.
- The root `Makefile` default is now `all: doc`. The `default` (submodule-fetch) target is kept
  for explicit use but is a no-op: **no submodule is configured any more**.
- ETSViz was removed on request — `.gitmodules` and `imasviz/VizPlugins/viz_ETS/` are deleted
  (they held only `ETSpluginIMASViz.py`, `__init__.py` and two unpopulated submodule entries),
  and `'ETSpluginIMASViz'` stays commented out in `RegisteredPlugins`.
- Logging uses a dedicated logger named `'logPanel'` wired to an in-GUI `QPlainTextEdit`
  through `QVizLogger`'s custom Qt signal. Retrieve it as
  `logging.getLogger(self.dataTreeView.uri)` per-shot as the existing code does; a generic
  `logging.info` will not surface in the app.
- A thread that does not own a widget may not touch one, and on this Qt 6.6.3 stack the
  failure is not a warning but a **hang**: measured with no IMAS and no case in it, a
  `QThread` calling `close()` on a shown `QProgressBar` stayed inside `QWindow::close()`
  past a 20 s watchdog while the GUI thread pumped events. `QVizIDSViewParser.run()` used
  to do exactly that on its failure paths, which lost the walk thread, so `finished` never
  fired, the parser was never dropped from `dataSource.runningParsers`, and the occurrence
  stayed in `QVizDataTreeView.loadsInProgress` for the rest of the session — every later
  request for it then refused as "already being loaded". It no longer does (T18): the walk
  logs and, when it is synchronous only, takes its bar down; asynchronously the source's
  `_loadFinished` does it, on the thread that made the bar. A worker may compute, log and
  `postEvent`; anything that creates, shows, renames or closes a window belongs on the GUI
  thread. The symptom to recognise is a probe or test that stops printing with no exception
  — confirm it with `faulthandler.dump_traceback_later(n, exit=True)`, do not guess.
- **The colour of a leaf is settled by reading it**, so one leaf whose read the
  backend refuses is a build risk and not a cosmetic one. `QVizDataTreeViewBuilder.build_nodes`
  calls `QVizTreeNode.updateStyle()` and lets the exception go, and
  `QVizIDSViewParser.run()` catches it broadly (an ERROR line in the log of the case
  and nothing else), so the whole occurrence lands with **0** leaves — `showOccurrenceView`
  is reached from `endBuildView`, which the aborted build never got to, so `signalsList`
  never grew — while the load itself still reported success. Measured on the reference
  case: `hard_x_rays/code/output_flag` is a **filled** array whose dictionary coordinate
  `time` names a base that case does not hold (`homogeneous_time = 0`, `IDS.time` empty),
  so the Access Layer answers `Unable to open HDF5 dataset: time`, and `hard_x_rays`
  occurrence 0 kept **0** leaves against **5687** once the guard stands. Every later
  *Plot* and every `search_nodes` on that IDS was then refused as "not a leaf of the
  case" — the user's « je ne peux plus rien tracer ». `QVizTreeNode.styleValue()` answers
  `None` for such a read, names the leaf and the reason in the log of the case, and
  `updateStyle` leaves that leaf as not containing data; do not "simplify" it back to a
  bare `resolvePath`. `tests/test_165_one_leaf_that_cannot_be_read_costs_only_itself.py`
  pins the refusal (stub, three leaf shapes), the walk of the real branch, and the
  neighbours that must stay drawable. Two things that are **not** fixed: a read refused
  inside the parser's own walk (`buildLeaf` → `scalarContent`) has the same
  all-or-nothing shape, and `load_ids` still answers success after a build that died.
  The read refusal itself is a backend/data matter, not an `imasviz` one.
- A plain-Python helper stored on a Qt widget may not keep a **bound method** of that
  widget. `QVizCurvePlot` owns `QVizCurveErrors`, and that object has to ask the frame
  which curve came from which node; handing it `self.errorQuantities` — a bound method,
  so a strong reference back — makes a cycle, so the frame is freed by the **cyclic
  collector** instead of at its refcount, and on this stack a Qt widget freed there is
  freed while Qt still owes it a paint event: `Fatal Python error: Segmentation fault`
  under `Garbage-collecting`, in whichever file happens to call `gc.collect()`
  (`tests/test_44_plot_frame_ownership.py` died 2 runs in 2, and passes 3 in 3 without
  it). The shape to write instead is what T25 wrote: pass the owner and hold it through
  `weakref.ref`, answer `[]` once it is gone. `test_58`'s last test pins it —
  `weakref.ref(frame)()` answers `None` the moment the last reference goes.
- Two pytest runs of this suite **at the same time** are not two independent runs: they
  read the same reference case over AFS and one of them stalled past a 20 min `timeout`
  without printing a summary, in a position that had nothing to do with the code under
  test. One run at a time; when a run dies with no summary, check for a concurrent one
  before believing a hang (`-o faulthandler_timeout=45` is the flag that names a real
  hang — `--faulthandler-timeout` is not an option of this pytest).
- A curve figure's slice indices are **per trace**, not per figure (T35), and a plot
  entry draws an **element**: the arrays of structures the tree node stands on are
  pinned to the indices that node carries and written into the legend
  (`magnetics.flux_loop[3].flux.data`), so no control exists for them — only the leaf's
  own coordinate keeps one. The tensor representation is a **separate entry**,
  *Explore this tensor along \<axis\>* (`QVizPlotOneNode(tensor=True)`), which puts a
  slider on every axis the curve leaves out, opened on the indices the tree stood on,
  with *Keep this curve* freezing a trace so a family can pile up. There is **one such
  entry per abscissa** — `Explore this tensor along time axis`, `… along psi`,
  `… along its index` (`QVizCurveAbscissa.axisPhrase`) — because which arrays are left
  out depends on the axis the curve runs along: along time a quantity of the dynamic
  array has **nothing** to explore, so only the second heading exists for it. Each
  heading takes **its own** abscissa to the read (`exploreTensorCommand(alongTime=)`);
  measured before T41, a heading that only *named* an abscissa while the command was
  asked with no opinion opened a figure along the clock under a title saying `psi`. It
  is answered by `QVizSignalHandling.menuExploreThisTensor(parentMenu)` and hung at the
  **pop-up's top level**, right after the two single-curve entries (T37) — not inside
  `Plot <node> to → Figure`, where it sat below the list of figures it may join
  while it answers a different question than "which window". Since T38 each is a
  **sub-menu**: `New`, then one line per open figure drawn along that abscissa
  (`exploreTensorCommand(intoFigureKey=)`); since T57 the line is offered for a
  figure whatever arrays the figure already walks — the slider of one array moves
  only the curves of that array, so the tensor simply adds its own slider. Since
  T41
  there are several, held in `self.exploreTensorMenus` — the single `exploreTensorMenu`
  of T38 could only ever name one abscissa.
  A Qt fact came with it: `QMenu(title, parent)`
  only sets the Qt **parent** — nothing hung it on the pop-up, and a QMenu no Python
  reference holds dies with the wrapper that made it (the dangling submenu T0 removed);
  `parentMenu.addMenu(menu)` is what makes it appear.
  Beside its abscissa a curve figure now keeps **the arrays its band walks**
  (`QVizCurvePlot.walkingArrays`, and since T57 it is the **union** of the arrays of
  every tensor it received — `_settleArrays` grows it, one array one slider, and the
  slider of one array moves **only the curves of that array**, which is what
  `_pinning` already decided per trace and `refresh` per curve, so two tensors of two
  different arrays live in one window, each on its own slider). And one pure
  function — `QVizCurveAbscissa.axesLeftOut` / `arraysLeftOut` — is the **mirror of
  the read** for that: `QVizTensorDataAccess._plottedPositions` / `_timeAxis` delegate to
  it, and `QVizNodePlotting.tensorAxes(abscissa)` asks it. The **gate** the menus ask
  of an open figure is the **abscissa only** (T57): `QVizCurvePlot.accepts(treeNode,
  tensor)` ignores `tensor` and `Viz_API.figureDrawsSameCurveAxis(figureKey, treeNode,
  tensor=)` relays the same answer. What T38 kept and T57 did not touch: two plain
  elements still share only the abscissa (T36), which is what lets a flux loop
  and its neighbour probe be compared; and an element added to a banded figure is
  **frozen on all its axes** (no control, its legend spelling the whole index set) and
  does **not** grow the band — `frozen = bool(walkingArrays) and not tensor` is still
  the whole of `_pinning`. The "equal sets" refusal is gone (`_arraysAgree`,
  `spellArrays` and the `its sliders would walk one curve and leave the other where
  it is` sentence all removed, T57); and the tensor view's pop-up offers the open
  figures of an abscissa a node can run along (`menuPlotCurrentSignalNode(
  standalone=False)` in the `showOnlyTensorsRankGe1` branch — `test_96` pins it,
  `test_87` what that view still keeps and stops offering). Do not "restore" a
  control for a pinned AOS on a plain plot entry: measured before the change, that
  shared dict made
  two elements of one array answer **identical samples** (`flux_loop`, 17 filled
  elements of 17 344 samples). Two facts to keep when driving this: an AOS index is read
  back under its **level's** letter (`QVizGlobalValues.indices[level]`), not the letter
  spelled in the parametrized path — a stub writing `foo.ion[j]` for a level-1 array
  answers `axis.index is None` — and a curve figure's band **folds** to one summary line
  (`QVizSliceControls(foldable=True)`), while an image window and a table panel stay
  unfolded because there the rows are the only place saying which slice is drawn.
- A Table Plot View asks the width of its grid **once for the table** (`QVizTablePlot.layoutTable`), and
  lays the panels on that grid — never one panel at a time against a width read for
  that panel. Asked per arrival it answered 1, then 2 until the fifth, then 3, while the
  row came from the panel count: measured on a 15-panel table, **14 cells for 15
  panels**, row 0 holding only (0,0) and (0,1), cell **(1,1) holding two panels**, (0,2)
  never filled. `QGridLayout` accepts two widgets in one cell **without a word of
  warning** — no exception, no Qt warning — so the only symptom is what the user counts
  on screen. What keeps the two answers together: `panelsInTable()` reads the layout,
  and `getPlotItemsDict()` reads it through that, because recomputing the places from
  the panel count wrote a `.pcfg` naming (0,2) where no panel sat and (1,1) once for
  two panels, and re-applying such a file laid the overlap again. Since the profiles
  work of Nov 2026 the width is the combo of the profiles panel
  (`QVizProfilePanel.columnsBox` → `QVizPlotAsTable(..., columns=)` →
  `QVizTablePlot.setColumns`): told a number the rows keep it (told zero or less,
  refused by name), told none they keep the width the page size has always answered
  (`columnsFor`), which is what the tree's own gesture, a session and a configuration
  still give — the choice was asked of the panel's window, and of it alone. A quantity
  the read refuses keeps its panel now (`QVizTablePlot.plot` calls
  `QVizPanel.showRefusal` on the refusal and lays it like the rest): the words sit
  under the name the window itself would give the panel, in the log-error colour, the
  curve's widgets hidden under them, and the reason is still named in the log of the
  case — a page of 50 quantities of this case is a window of 50 panels, 37 of them
  drawn, the 13 saying why. A page that reads **nothing** is still refused out loud
  and left no window. `tests/test_65_*` pins the layout and the refusal on stubs,
  `test_90` pins the width, `test_51` the 50/37/13 page, `test_85` the whole-page
  refusal and the paging, and `test_88` the window-per-IDS, the width combo and the
  selection of the profiles list.
- **A panel says which element it holds, in its title as in its legend** — and it
  says it from its own controls, not from the tree. The user's report: « dans les
  plots de type table plot, les legendes n'indiquent pas les valeurs d'indice des
  AOS dans les chemins IMAS. Par exemple, on lit `magnetics.flux_loop[i].flux.data`
  mais 'i' n'est pas remplacee par sa valeur ». Measured on the reference case, the
  *curve* inside the panel had spelled the index since `be6a38fd`, while the title
  over it — the only words a Table Plot panel gives, and what a page of 50 panels is
  read by — came from `QVizTablePlot.dataPathOf`, i.e. the parametrized path, so it
  kept the loop letter (`[i]`, and `[itime]` for a dynamic AOS) forever. The same
  reading gave the second half: the band under a panel moves the element the read
  takes, and nothing moved the words with it — dragged from slice 0 to slice 42, a
  panel drew slice 42 under a legend still saying `(t = 32.1337 s)`, the instant of
  slice 0. `QVizPanel` keeps the read's plan now (`self._plan`: the axes spec and the
  positions it draws) and spells its words through `elementLabel` on **the axes the
  panel pins**, taking the indices from `sliceControls.indices()` and falling back on
  `axis.index`; `refresh()` ends with `sayWhereItStands()`, which rewrites the title
  and each legend entry (`legend.items[-1][1]` — `Legend.item(curve)` answers `None`
  for the item `plot()` hands back). One rule, two halves: substituting the array the
  curve *sweeps* would label a whole time base with one index, so a `TIME`-axis table
  legitimately keeps `[itime]`. The refusal a read leaves in a panel is named by the
  same words (`panel.displayedPath()`), not by the parametrized path. Pinned by
  `tests/test_208_a_panel_says_which_element_it_holds.py` (four ids: the ask, two
  elements of one array, the control moving the words, and the swept array keeping
  its letter); `test_37`'s stacked expectation moved with it, since it had frozen the
  defective spelling.
- **A widget a layout does not hold keeps the geometry Qt gave it at birth.** The
  equilibrium flux-surface window (`QVizEquilibriumFigure`, key `EquiSurfaces:N`) drew
  thirteen curves and answered a picture **91% empty body**: `addWidget(pgPlotWidget)`
  puts a widget at stretch **0**, so the `addStretch(1)` below it took the window's
  height and left the aspect-locked frames at their **68 px** minimum of a **772** px
  window; and `drawProfiles` built the profiles stack with the window as its **parent**
  without ever calling `layout().addWidget`, so eight panels whose own layout asked
  **592** px answered `QRect(0, 0, 100, 30)`, with `layout.indexOf(stack)` at `-1`.
  Neither a curve count nor a null-pixmap check says a word about that — `grab()`
  answers a perfectly good non-null pixmap, which is why `nonEmptyGrab` in
  `tests/test_54_equilibrium_surfaces_*` now asks what part of the window's height the
  widgets the layout manages really hold (a spacer answers no widget and contributes
  nothing), and `tests/test_163_*` refuses both shapes without opening a case. The house
  pattern is `QVizCurvePlot.py:204` / `QVizImagePlot.py:108`: the graphics widget is
  added with no trailing spacer.
- **A modal dialog asked where a call answers in the user's place stops the whole
  session**, and the symptom is a hang, not an error. `QDialog.exec()` runs a **nested
  event loop on the GUI thread**, so on `viz_web` / `viz_cli` / `viz_gateway` — where the
  gestures go through `GuiDispatcher` — nothing else is served and the caller answers
  `The GUI thread did not answer in 300 s`; the model retries, and the user sees an
  endless loop. `QVizPluginCatalog.run(offer, answers=)` installs `_NoDialogGuard` for
  the duration of the action and returns a refusal naming the dialog's title; from a menu
  (`answers is None`) the dialog is legitimate and is left alone. Two Qt facts, measured
  on this PySide6 6.6.3: a modal announces itself as a `QEvent.Show` that reaches the
  **application** event filter before its loop is entered, `isModal()` already true — so
  it is recognised by Qt's own word, not by a list of classes; and `done()` called inside
  that event leaves the loop running, because `exec()` starts pumping after the event is
  delivered, so the refusal goes through a zero `QTimer`. `test_43` pins all three
  (the `exec()` case, the `show()` case, and the menu case that must stay untouched).
  The `QPainter::end: Painter ended with 2 saved states` that came with the same report
  has **not** been reproduced alone — do not write a fix aimed at it.
- **Not every line of the shot view is a quantity, and the ones that are not have no
  path at all.** `QVizDataTreeViewBuilder.addQtNodes` hangs notes under every leaf it
  writes — `coordinate1=...`, `coordinate1_same_as=...`, `documentation= ...` — and
  `QVizDataTreeView` puts an `IDSs(uri)` line on top of the tree (`DTVRoot`, line 108).
  They all take the **two-argument** `QVizTreeNode` constructor, whose `infoDict` is
  empty: no data type, no occurrence, no name, and **no `Path`** — only a data node is
  sent through `setPath` (`QVizDataTreeViewBuilder.py:128`). `QVizNodeFacts` asked
  `makePythonPath(None)` anyway, and since `QVizNodeDocumentationPanel.showNode` builds
  **all** its rows before drawing one, that raise (`AttributeError: 'NoneType' object
  has no attribute 'replace'`, twice in the report of a session on another machine) left
  the panel naming the node clicked *before* the note — `Node: equilibrium.psi`,
  `Array size: 101` under a line the user had just clicked. It refuses by name now and
  names the line through `node.text(0)`, the only words a note carries. Pinned by three
  ids of `test_41` (the coordinate note of a real leaf, spelled from the coordinate the
  case carries, the `IDSs(uri)` line, and a note hung after a real read); the same `None`
  is what any new reader of `getPath()` meets — `getParametrizedDataPath` already answers
  `None` for these nodes, which is why it can be asked of a folder of the tree.
- **A picture's extent is measured off its coordinates, so a coordinate holding a
  non-number is not a place.** Both `QVizImagePlot._setExtent` and the thumbnail's
  `QVizPreviewPlot._layOver` span the picture on the min and the max of each drawn
  coordinate, and `high == low` is **False** when either end is not a number: an `inf`
  wins that comparison, goes into `setRect`, and leaves `QRectF(nan, nan, nan, nan)`
  around the item — a bounding box the scene then walks on every hover
  (`GraphicsScene.absZValue`, three frames deep, was where the reported session's thread
  stood). A `nan` was already answered by the ranks, two ends that refuse to compare; an
  `inf` was not. The rule sits in **one** place for the window,
  `QVizImagePlot._coordinateValues`, because the extent *and* `QVizDrawnAxis.interval()`
  both read through it; the thumbnail keeps the same test beside its own `setRect`, and
  resets that transform **first** — the same `ImageItem` answers every click of the
  session, so a metre box left standing is an answer about another node. Beside it: the
  thumbnail is the only place a picture reaches `setImage` **without** `levels` (a window
  settles its span over its pictures, and `QVizImagePlot._paint` refuses a read with no
  finite value by name), so an all-NaN slice made pyqtgraph ask numpy for the `nanmin` of
  nothing — `RuntimeWarning: All-NaN slice encountered` — and paint against no span; the
  thumbnail refuses that read too. Pinned by `test_190` (three coordinates: `inf` and
  `-inf` fail before the guard, with `nan`/`inf` in the rect; `nan` shows the rule was
  already true there) and `test_32` (the refusal, with the warning turned into an error;
  the extent honoured when both coordinates are numbers, back on its ranks when one is
  not). **What is *not* established**: the `Fatal Python error: none_dealloc` of that
  report is not reproduced here — its frames are pure-Python victims of a refcount error
  in a C extension, 200 synthetic hovers over an all-NaN picture survived, and the
  reported line numbers are not this library: the report's `ImageItem.py:731` is
  `return self._xp.nanmin(data), self._xp.nanmax(data)` at line **501** of this
  `PyQtGraph/0.13.7-intel-2023b` (`graphicsItems/ImageItem.py`), so that session runs
  another pyqtgraph. Do not quote these two fixes as the cause of the abort.

## Verified in situ (ACH/Gateway module stack)

Checked on this machine with `module load ach-modules` + `PySide6/6.6.2-GCCcore-13.2.0` +
`IMAS-Python/2.3.0-intel-2023b` + `PyQtGraph/0.13.7-intel-2023b` (re-checked 2026-11-22; the
numbers below were first taken on the `*-foss-2023b` build of an earlier state of this node,
and the foss variants no longer load here — see *Project overview*):

- `imas`, `PySide6` (reports **6.6.3**), `pyqtgraph` (0.13.7), `numpy`, `matplotlib` all import.
- Import sweep of the `imasviz` package (skipping `VizExamples/` and standalone scripts):
  measured **2026-11-22**, it walks **153** modules and **all 153 import** —
  `KNOWN_UNIMPORTABLE` is empty. The module that used to be the one failure,
  `viz_example/exampleplugin.py` (`QPyDesignerCustomWidgetPlugin` absent in PySide6 6.6 —
  only `QPyDesignerCustomWidgetCollection`), is gone: `9b438cf` removed the whole
  `viz_example/` folder. The counts below are **history**, taken state by state; they do
  not add up to today's number, and quoting one of them for the current tree is wrong.
  Before the SOLPS plugin was removed the sweep
  walked 126 modules with 5 failures; `viz_solps/` and its `src/` subtree accounted for 9
  of those modules, 4 of the failures. T22(c) took **7** more out of the walk — five
  production modules of the legacy figure island, the `viz_tests` package and its module.
  The HLI gate added **1** to the walk and T27 took **1** back:
  `viz_equi/ids_read_multiprocess.py`, the module that spoke the generated HLI; T23 took
  **1** more, `VizGUI/VizExporters/QVizMatplotlibExporter.py`, and the `VizExporters/`
  directory with it — that directory held no `__init__.py` and nothing else. T25 added
  **1**: `VizGUI/VizPlot/QVizCurveErrors.py`, the error bars and the confidence band of a
  figure's curves, which the curve frames and the Profiles plugin now share instead of
  each carrying a copy. T33 added **1**: `VizGUI/VizPlot/QVizCurveColors.py`, the palette
  of trace colours a curve figure hands out in the order the traces were drawn — pyqtgraph
  hands out none of its own, see the colour bullet below. T40a added **4**:
  `VizGUI/VizConfigurations/QVizSessionFile.py` and the `VizGUICommands/VizSession/`
  package (`__init__`, `QVizSaveSession`, `QVizRestoreSession`); T40b added **none** —
  version 2 of the session format lives in the module that owns version 1, and the last
  session is written and read by the two commands T40a created, from `QtVIZ_GUI`. T40c
  added **none** either: version 3 of the format, the `QVizPluginWindow` stamp and the
  `answers` argument all live in modules the sweep already walked, which is why the
  sweep answers **114** modules and **113** imports after both tasks. T43 added **1**:
  `VizGUI/VizPlot/QVizPlotStyling.py`, the *Configure Plot* entry of every window that
  draws curves, the record of **which** traces and labels a hand touched, the two
  readers/writers of a pen and of a label, and the window-level
  `sourcesOf`/`styledTraces`/`styledText`/`replayCurves`/`replayText` a session asks of
  a window — so the sweep answers **115** modules and **114** imports. T44 added **2**:
  `VizGUI/VizPlot/QVizColourScales.py` (the colour scale of a picture window — one map
  and one level range for all its pictures, the `viridis` default, the derived
  `rounding`, the swatch a chooser paints, and the record of whether a hand was on
  either) and `VizGUI/VizPlot/QVizColourScaleUI.py` (the *Colour Scale...* dialogue),
  so the sweep answers **117** modules and **116** imports — measured with
  `python3 -m pytest tests/test_99_import_sweep.py -q`, which prints **118 passed, 1
  xfailed** for those 117: two of the passed ids are `test_the_walk_finds_the_package`
  and `test_known_unimportable_list_is_not_stale`, not modules, so the module count is
  the id count minus two. T45 added **none** — the colours of a cut live in
  `QVizSliceLines`, the module that already owns the lines. T46 added **1**:
  `VizGUI/VizGUICommands/VizMenusManagement/QVizFileMenu.py`, the *File* menu of the
  application window (the session entries, the way out, and the refill on
  `aboutToShow`) — so the sweep answers **118** modules and **117** imports,
  measured with `python3 -m pytest tests/test_99_import_sweep.py -q`, which prints
  **119 passed, 1 xfailed** for those 118. T47 added **none** — the house style of
  the manual is a `.css`, a `.js` and an `.svg`, not a module. T48 added **1**:
  `VizGUI/VizGuiCustomization/QVizStyle.py`, the theme of the application (the two
  palettes, the palette a Qt style paints from, the style sheet that paints what a
  palette has no role for, the font resolution, the log colour, the window mark),
  so the sweep answers **119** modules and **118** imports — measured with
  `python3 -m pytest tests/test_99_import_sweep.py -q`, which prints **120 passed,
  1 xfailed** for those 119. T49 added **none** — the fix is one numpy name inside
  `viz_equi/equilibriumcharts.py` and its guard lives in `tests/`, so the sweep still
  answers 119 modules and 118 imports. T50 added **none** either — the sizes are
  constants of `QVizStyle.py` and one call in `QVizDataTreeView.py`, both modules the
  walk already took, and the guard is in `tests/`; still 119 modules and 118 imports.
  The plugin creator of the pass before this one added **2** (`VizPlugins/create_plugin.py`
  and `VizPlugins/QVizPluginCreatorDialog.py`), and this one adds **4**:
  `VizPlugins/QVizPluginSource.py` (where a plugin comes from, and whether it may be
  written), `VizPlugins/QVizPluginEditor.py`, `VizPlugins/QVizPluginManager.py` and
  `VizPlugins/QVizPluginWatcher.py` — so the sweep answers **125** modules and **124**
  imports, measured with `python3 -m pytest tests/test_99_import_sweep.py -q`, which
  prints **126 passed, 1 xfailed** for those 125. The first step of the Profiles
  rewrite adds **1**: `VizPlugins/viz_Profiles/viz_profiles/QVizProfileOffer.py`, what
  one IDS of one case can be drawn as, read off the tree that case built instead of
  listed by hand — so the sweep answers **126** modules and **125** imports, measured
  the same way, which prints **127 passed, 1 xfailed**. The second step takes **5**
  out and puts **1** back: the plugin's own figure island (`viz_profiles/VizProfiles.py`,
  `QVizTablePlotView.py`, `CustomizedViewBox.py`, `tabQt.py`, `menu.py` — 5 files that
  drew a grid the rest of the application could not see) goes, and
  `viz_profiles/QVizProfilePanel.py` replaces it — so the sweep answers **122** modules
  and **121** imports, measured the same way, which prints **123 passed, 1 xfailed**
  (two of those ids are `test_the_walk_finds_the_package` and
  `test_known_unimportable_list_is_not_stale`, not modules). The *Windows* menu of T52
  adds **2** — `VizGUICommands/VizMenusManagement/QVizWindowMenu.py` (the one menu, hung
  by both bars) and `QVizMenuRefill.py` (the refill that does not leave its sub-menus
  behind) — so the sweep answers **123** modules and **122** imports, measured the same
  way, which prints **125 passed, 1 xfailed**.
  Note that
  the sweep skips `test_*.py` by name, which is why the demo
  `viz_equi/test_equilibriumcharts_plugin.py` (59 l.) was never in that count and its
  removal costs no test. It collects the modules and parametrizes on them, so a new
  module costs four more ids and no counter anywhere.
  The in-app agent of that pass added **7** — `VizAgent/` (`__init__`,
  `core.py`, `dispatcher.py`, `llm_client.py`, `agent.py`, `tools.py`,
  `panel.py`) — so the sweep answered ~**132** passed, **1** xfail at the time
  (measured with `python3 -m pytest tests/test_99_import_sweep.py -q`).
  `VizAgent/` has **five modules more** since — `journals.py`, `journals_index.py`,
  `QVizPromptHistory.py`, `rag_docs.py`, `rag_store.py` — and the package holds
  `VizAnalysis/` (`detect.py`, `spectra.py`, `trend.py`) as well. Re-measured
  **2026-11-22**: `python3 -m pytest tests/test_99_import_sweep.py -q` answers **155
  passed in 4,98 s** — that is **153 modules, 153 imports, none refused** (the id count
  is the module count plus the two guards `test_the_walk_finds_the_package` and
  `test_known_unimportable_list_is_not_stale`). There is no "113 of 114" any more: since
  `9b438cf` took `viz_example/` out, `KNOWN_UNIMPORTABLE` is empty and the whole package
  imports. Nothing else in the repository carries that counter, so re-measure before
  quoting a different number.
- **The application wears a theme, and it is the manual's palette** (T48).
  `VizGUI/VizGuiCustomization/QVizStyle.py` holds both of them (`light`, `dark`),
  **19** colour names each, byte for byte the `tokens:begin` block of
  `doc/source/_static/imasviz.css` — `test_77` refuses the drift token by token and
  pins that `FONT_FAMILIES` is the head of the CSS `--font-sans`. `QtVIZ_GUI.main()`
  calls `QVizStyle.applyToApplication(app)` after `QVizPreferences().build()` and
  before `QVizMainWindow()`; the theme is the `Theme=` line of
  `$HOME/.imasviz/preferences`, `light` by default, chosen at start-up — there is no
  live switch, on purpose, because every colour on screen is read against the ground
  a theme moves. Three measured Qt facts decide the shape: `QStyleFactory.keys()`
  answers `['Windows', 'Fusion']` here and the `Windows` style ignores most of what a
  palette is handed, so `Fusion` is asked first; once a style sheet is set,
  `app.style()` is a `QStyleSheetStyle` whose `objectName()` is the **empty string**,
  so the style can only be recognised through a metric it delegates
  (`PM_ScrollBarExtent` **14** where Windows answers **16**, `PM_MenuPanelWidth` **0**
  where it answers **2**); and a `QMdiArea` paints its **own** ground from
  `QPalette::Dark`, read **once at construction** — a `background` rule in a style
  sheet never reaches it, and a palette changed after the widget exists does not move
  it either (`setBackground` does). Measured: `#9f9f9f` (Qt's stock derived grey)
  before, `#eef1f3` light / `#0f1317` dark after `paletteFor` named `Dark`. A fresh
  `QPalette` whose `Window` is set still answers `#9f9f9f` for `Dark` — derived roles
  are **not** recomputed from the colours you set. Two sheet rules that measured
  false were dropped for this reason (a `background` on `QMdiArea`, and
  `QStatusBar#statusbar`, an id the main window's bar does not carry); a rule that
  matches nothing is worse than no rule, because the next reader believes the colour
  is on screen. `titlebar-close-icon: none` went too — it removes the button that
  closes a dock.
- **A theme never reaches a plot.** No rule of `styleSheet` names a `QGraphicsView`
  and none names `QWidget` with a `background`; a pyqtgraph figure answers
  **`#000000`** under either theme (measured, and pinned by `test_77`), which is what
  keeps the trace palettes (T33/T34), the colour maps (T44) and the slice-line colours
  (T45) true. The chrome it does paint, per theme: tree `#ffffff`/`#181d22`, header
  and menu bar `#f7f9fa`/`#141a1f`, selection `#bfe3ea`/`#22505a`, input
  `#f4f7f8`/`#12171b`, log `#f6f8f9`/`#12171b`, the body of a sub-window
  `#ffffff`/`#181d22` inside a 12 px band of `line` (`#dde3e7`/`#2a333a`) — since T50
  the title bar of that window is **not** in the list: Fusion paints it from the
  palette (measured `#c9ecf3`-class tint in the light theme). `QWidget.grab()`
  renders a widget that was never `show()`n, which is how a theme test samples pixels
  without entering the paint-queue hazard `tests/support/ownership.py` exists for.
- **A style sheet takes over the subcontrol it names, and then the geometry of the
  control comes out of the rule** (T50). The report came from a tablet: a figure
  window could no longer be resized by its corner, and the data tree showed no arrows.
  Both were the T48 sheet's doing, and neither was a colour. `QMdiSubWindow` hit-tests
  its own frame with `QStyle.PM_MdiSubWindowFrameWidth`, and a style sheet answers that
  metric with the width of the `border` it declares: measured **4** with no sheet,
  **1** with the `border: 1px` the sheet carried, and exactly the declared number
  otherwise (8/12/16 all honoured). `QTreeView::branch { background: … }` with no
  `image` draws **no** branch indicator at all — 20 px of arrow with no sheet, 20 with
  the rule deleted, **0** with it, and **0 even when the rule carries an `image` that
  cannot be read** — and the colour it set (`surface`) was the ground the view already
  had. `QMdiSubWindow::title` stopped Fusion drawing the reduce/restore/close buttons:
  the 72 px at the right end of the bar answers **2** colours dressed, 23 light / 28
  dark undressed, and `PM_TitleBarHeight` fell 24 → 20. So the sheet now declares the
  band it wants and names neither the branch nor the title (`QVizStyle.POINTER` =
  `WINDOW_FRAME` 12, `SCROLL_BAR` 20 — style default 14, sheet of T48 12 — `SPLITTER`
  14 — rendered 14 although `PM_SplitterWidth` still answers 4 — and a tree row 26 px
  at the house font where T48 answered 20). `TREE_INDENTATION` 28 is **not** a QSS
  number: `QTreeView` reads it from `setIndentation`, so `QVizDataTreeViewFrame` asks
  `QVizStyle.TREE_INDENTATION` itself. `test_77` refuses the two rules by shape (a
  `QTreeView::branch` rule must carry an `image`; no rule may name `QMdiSubWindow::title`)
  — and that guard strips `/* */` comments before scanning, because the sheet *explains*
  both removals in prose that spells the two names out: with the comments in, it matched
  the sentence about the branch and read the body of the next real rule as its own. Two
  things to keep: a colour on screen is not a control under the hand — `test_77` pinned
  the colours of exactly these three subcontrols and none of their affordances — and the
  sizes are identical in both themes (measured, light and dark, one table): band
  1 → 12, bar 12 → 20, handle 4 → 14, arrows 0 → 20 px, row 20 → 26, indentation 20 → 28.
- **Naming a font is not getting one, and one bad preference line is not a stop.**
  `GlobalFonts` named `'Open Sans'` on all four of its fonts; `QFontInfo` answers
  `DejaVu Sans` for that name here. `QVizStyle.resolvedFontFamily()` asks
  `QFontInfo` over `FONT_FAMILIES` and returns the one that answers for itself —
  **Cantarell** on this node — at `POINT_SIZE` **10**, and `GlobalFonts.useFamily()`
  rebuilds the four on it (sizes and bold flags kept) in the same call that dresses
  the application. On the same path: `build()` is called by `main()` with nothing
  around it, and the two colour options were read with `int(text)` while the manual
  documents `Nodes_selection_colour=#ff0000` — the file the manual tells you to write
  raised `ValueError` and the run died before a window appeared. Each line answers for
  itself now (`QVizPreferences.colour` reads a hex with or without `#`, a Qt colour
  name, or the index **1..6**; `theme()` asks `QVizStyle` and names what was *typed*),
  the value is named in the log panel, and the rest of the file is still read.
- In this PySide6 build `Slot`, `Signal`, `QThread` and `exec_()` **do** exist, while
  `QVariant` and `pyqtProperty` do **not**. `QWidget`/`QGridLayout`/`QMainWindow` are in
  `QtWidgets`; `QIntValidator` is in `QtGui`.
- With no `VIZ_HOME`, `VIZ_PRODUCTION`, or `IMAS_VERSION` exported, the whole
  launch chain imports headless and settles `VIZ_HOME` from its own position:
  `QtVIZ_GUI` builds its `QApplication` inside `main()`
  (`if __name__ == '__main__'`), so importing the module constructs nothing and needs no
  `-platform` argv. A plain run stops only at `qt.qpa.plugin: Could not load the Qt platform
  plugin "xcb"`, i.e. no X display.
- What the suite **does** reach: the reference case is opened by `tests/conftest.py`
  (`imas:hdf5?path=…/west/3/54924/0`, pinned at data dictionary `3.35.0` while the
  harness dictionary is `4.0.0`), its shadow trees are walked, and since T12 a real
  `QVizDataTreeViewFrame` is built on it — **69** IDS roots, which are the IDS names
  the **entry** declares for the dictionary that case is stored with (`DBEntry.dd_version`
  → `IDSFactory.ids_names()`), not the contents of an `IDSDef_<version>.xml` file: since
  T28 no such file is read anywhere, and the `55` this section used to report was that
  file's count at `3.23.3`. Occurrences are read from the entry, one occurrence loaded.
  Since T30 a source built from a URI **without** an explicit pin no longer settles on the
  newest dictionary the package holds: `QVizIMASDataSource.pinToCaseDictionary` runs before
  the entry is taken from `QVizDBEntryRegistry` (the registry key *is* `(uri, mode,
  dd_version)`), reads the major the URI spells and asks the case the exact minor its first
  filled IDS names at `ids_properties/version_put/data_dictionary` — **slashes**, points
  answer `ValueError: Invalid node name` — so that case opens at `3.35.0` whatever the
  harness dictionary is. Measured cost: **0,10 s** for the occurrence inventory of the whole
  case, **0,41 s** for the version node of one IDS. The harness' explicit pin keeps the
  numbers above; an entry left unpinned on this node settles on **4.1.1** (the newest of the
  **35** dictionaries IMAS-Python bundles), which declares **82** roots for that case and
  then refuses **every** `get` with `RuntimeError: On-disk data is stored in DD 3.35.0 which
  has a different major version than the requested DD version (4.1.1)` — while
  `list_all_occurrences` answers through the major, which is why the view was built and only
  the loads died. Since the conversion fallback, that refusal is answered when the case was
  opened without an explicit pin: `QVizIMASDataSource.get` reads the occurrence whole with
  `autoconvert=False` and converts it with `imas.convert_ids` to `entry.dd_version`, caching
  it whole (`convert_ids` refuses lazy IDSs); an explicit pin keeps the refusal. Pinning the major alone is not enough either: the walk of `equilibrium`
  occurrence 0 holds **3519** leaves at `3.35.0` against **3594** at `3.42.2`.
  `QVizPreferences().build()` has to have run first, or
  `setStyleForIDS` calls `setForeground(0, None)` and answers `TypeError`; `QtVIZ_GUI`
  and `Viz_API` both call it at start-up, a test has to.
- A plugin entry **is** run end to end now — `tests/test_51_profiles_plugin_figure_menu.py`
  chooses the registered Profiles entry on the reference case and pins what it puts on
  screen (**10** tabs and **191** quantities for `equilibrium` occurrence 0, and the same
  entry offered for `core_profiles`, `magnetics` and `wall` — the two last of those never
  had a line, because the read that panel used kept only what it called dynamic). Two
  measured defects stood in the way when that file was written, and both went with the
  code that carried them: labelling the old window's time slider formatted a 0D time node,
  which on IMAS-Python is an `IDSFloat0D` — a `numbers.Real` wrapper with `__float__` and
  **no `__format__`** — so `f"{tmin:.2f}"` raised
  `TypeError: unsupported format string passed to IDSFloat0D.__format__`
  (`VizProfiles.py:504`) inside `setUI`, leaving everything under the tabs unbuilt (the
  Equilibrium plugin had the same defect in its own label, and still guards against it);
  and `CustomizedViewBox.getMenu` walked `self.menu.leftMenu`, which pyqtgraph **0.13.7**
  does not keep (the actions are in `ViewBoxMenu.mouseModes`), so the right click on a
  plugin plot answered `AttributeError` before the menu opened. That island — the plugin's
  grid, view box, tabs and page arithmetic — is gone: the panel names quantities and
  `QVizPlotAsTable` / `QVizPlotOneNode` draw them, so what the plugin puts in
  `figureframes` is one `PlotView:` window of its own plus the `TablePlotView:` and
  `SlicesPlot:` figures its clicks ask for.
  What is **no longer** true of it: the occurrence question is not a **modal
  `QInputDialog`** any more — that dialog is what a probe left alone for **240 s** on this
  case, and it is a combo bounded by the case now, which a session restore answers in the
  user's place. A test asserts the absence (`not hasattr(profilesPlugin, 'QInputDialog')`)
  rather than patching the dialog. And a plugin window is still registered like a figure
  (`PlotView:1` in `figureframes`) but is a **top-level** window: measured
  `parent() is None`, never embedded in the MDI area.
  The gestures inside that window run `QVizPlotOneNode` like every other gesture,
  so the frames they build are `SlicesPlot:` figures in the MDI area, and the
  "add this quantity to that figure" gate lives on `Viz_API`
  (`figureDrawsSameCurveAxis`, which since T36 asks **the frame** — `figureframes`
  and the abscissa it carries — and no longer re-walks the `figToNodes` record)
  where the shot
  view's menu and a plugin's view box ask the same question. The plugin no longer carries
  any error-bar behaviour of its own: `QVizCurveErrors` is owned by the curve frame alone
  (`test_58` pins it), so a panel of a Table Plot View — which is what a Profiles page is
  — answers *Configure Plot* and **no** error-bar line, and the error fields the offer
  counts reach their bars through *Draw the selected quantities*, with the one quantity
  alone selected.
  A curve figure answers those three lines too: its right click goes from pyqtgraph's
  **4** entries to **7**, and since T43 `Configure Plot` is **not** plugin-only any more:
  row T32 of `LEGACY_REPLACEMENT.md` is answered on every window that draws curves — the
  curve figure (whose right click then answers **8** lines), each panel of a Table Plot
  View, each display of a Stacked Plot View — by `VizGUI/VizPlot/QVizPlotStyling.py`,
  which owns the entry, the record of **which** traces and labels a hand touched, the two
  readers/writers of a pen (`curveStyle`/`applyCurveStyle`) and of a label
  (`textStyle`/`applyTextStyle`), and the window-level `styledTraces`/`replayCurves`/
  `styledText`/`replayText` a session asks of a window. `ENTRY` is spelled once in that
  module and hung by `QVizCurvePlot` and by `QVizPanel`, so a figure and a panel cannot
  drift apart in spelling — and since the plugin's own view box is gone, there is no third
  place it could.
  That dialogue **asks** its caller and does not name it: the view box answers
  `styleCurves()`, `styleText()` and `styleMargins()`; for a panel, `styleMargins()`
  delegates to its frame, and `QVizTablePlot.styleMargins()` and
  `QVizStackedPlot.styleMargins()` answer the **one** grid their panels live in — never one
  answer per panel, the same reason `layoutTable` asks its width once. A curve frame answers
  `None`, so it gets no margins section. (The window that used to answer it was the Profiles
  plugin's own grid; deleting that left the section with no caller, which is how the two
  methods came to exist.) T43 added a fourth
  question, `tracesForStyling()` answering `[(treeNode, rank, curve)]`, whose `rank`
  ranks a trace among **its own quantity's** traces and not in the figure: a figure of two
  single-trace quantities holds two traces both at rank **0** — and the session keys a
  style by `(path, occurrence)` (`styleKey()`), never by object identity, because a Table
  Plot View fills its panels from a configuration file, so the node a panel holds is not
  the node the gesture named. An image window answers no such entry: it has no trace to
  dress, and the manual says so.
- **The Profiles panel is a list of quantities and three buttons, and every window it
  opens is one of the application's.** `viz_Profiles/VizProfiles_plugin.py` (entry, offered
  on **any** IDS root) → `viz_profiles/QVizProfileOffer.py` (what this occurrence can be
  drawn as, walked off the view's nodes: groups, pages, error fields, time bases) →
  `viz_profiles/QVizProfilePanel.py` (the window: occurrence combo, abscissa combo, one tab
  per array of structures, a page list, three buttons, one folded `QVizSliceControls` band).
  `drawQuantities` builds a `QVizConfigurationFile(kind=PLOT, quantities=[QVizQuantity(
  path, occurrence, None, None, uri)])` and hands it to `QVizPlotAsTable(configuration=)` —
  the in-memory seam the command already offered — so a page is a `TablePlotView:` key in
  the MDI area, a line of the *Windows* menu, styled by *Configure Plot*, put back by a session
  (`test_69` restores a page and reads `panelCount()` and `getPlotAxis()` back off it).
  `drawQuantity` is `QVizPlotOneNode`, which is how a quantity of two axes of its own
  leaves the panel and becomes a picture. Six things this panel does **not** do, and each
  is pinned where it is said:
  * it does not draw a page that read nothing: `QVizPlotAsTable.execute()` **raises**
    `ValueError: Nothing to plot: none of the quantities named gave a value along an axis
    a panel can draw.` and deletes the frame it had started, so the panel logs the sentence
    in the log of the case and answers `None` — no empty window (measured on `wall`
    occurrence 0: 22 quantities, 0 panels);
  * it does not invent an occurrence: the entry asks `view.occurrences.occurrencesOf(ids)`
    and refuses by name — `the opened case holds no occurrence 7 of the wall IDS: it
    answers 0.` — which is what a session file naming another one reads back;
  * it does not load asynchronously: the offer walks the tree that load builds, so the
    entry and `ensureLoaded` both ask `QVizLoadOccurrence(..., asynch=False)` (**0,6 s** for
    `equilibrium`);
  * it does not offer a cursor for an axis a window draws: the band holds the subset of
    `offer().timeBases()` that an open window's panels actually pin, and `magnetics`
    (`homogeneous_time = 1`) answers no base at all;
  * it does not carry the plugin's own view box, grid or palette any more, so a table
    panel answers *Configure Plot* and no error-bar line (`QVizCurveErrors` belongs to the
    curve frame, `test_58`), and its traces wear the one palette every other frame uses;
  * it does not write anything: like the rest of the read path it works on the **lazy**
    handles IMAS-Python hands back, which are read-only to `put` — the export command is
    the one that has to re-read whole (see the lazy bullet above).
  Measured on the reference case: `equilibrium` 0 **0,67 s / 10 tabs / 191 quantities / 536
  error fields**; `core_profiles` **0,30 s / 9 / 220 / 558**; `magnetics` **0,91 s / 4 / 21
  / 16**; `wall` **0,20 s / 4 / 52 / 96**; occurrence **2** adds a `profiles_2d` tab, **289**
  quantities, and the one group longer than a page (**111** in `time_slice/constraints` —
  drawing that page costs **45 s**, so `test_85` pins the paging at the list level).
  **Never draw a `constraints` page in a test.**
- **pyqtgraph 0.13.7 hands out no colour of its own**, so a figure cannot rely on it:
  `colorCycle`, `colorLists` and `currentColor` appear **0** time in the package, and a
  curve drawn without a pen keeps the instance default `opts['pen'] == (200, 200, 200)`
  (`graphicsItems/PlotDataItem.py:348`). Measured on the reference case before T33, the
  two traces of a figure holding `magnetics/flux_loop(0)/flux/data` and
  `magnetics/bpol_probe(0)/field/data` both answered `tuple(200, 200, 200)` — the same
  grey twice, for the one window whose purpose is a comparison. `QVizCurveColors` answers
  the pen of the index-th trace now, cycling through **8** colours. Two measured facts
  decide that palette: the ground those lines are painted on is **black**, and it is the
  *window* that paints it — `PlotWidget.backgroundBrush()` answers `SolidPattern
  (0, 0, 0, 255)`, from pyqtgraph's own configuration default (`'background': 'k'`,
  `pyqtgraph/__init__.py:45`), not from any IMASViz preference, of which there is none
  about colours. **Do not read `viewBox.background.brush()`**: that `QGraphicsRectItem`
  is hidden and its brush `NoBrush` unless `setBackgroundColor` was called, which nowhere
  in this package does, while its `color()` still answers `(0, 0, 0, 255)` — that reading
  reported the Profiles plugin's **white** window as black; and the confidence band of
  `QVizCurveErrors` is filled with `(255, 0, 0)` in `DiagCrossPattern`, which is why
  neither palette holds pure red.
- **There is one trace palette, because there is one ground.** The other ground used to be
  the Profiles plugin's table window — the only `setBackground` in the package (white,
  `QVizTablePlotView.py:75`) — and it justified a second palette: **5** of the 8 colours of
  the black list answer a contrast under **2,5** on white (cyan 1,25, chartreuse 1,30,
  spring green 1,35, gold 1,40, orange 2,33), where the light list's weakest answered
  **4,77**. That window is gone, its curves are drawn by `QVizTablePlot` panels on the
  black every other frame paints, and `LIGHT_CURVE_COLOURS` / `LIGHT_CYCLE` /
  `lightColourFor` / `lightNameFor` went with it. `test_61` keeps the reason alive in both
  directions: an AST walk of the package refuses any call named `setBackground` or
  `setBackgroundColor` (so a second ground cannot come back unnoticed), pins the weakest
  contrast of the shipped palette on black at **4,66** (violet, floor 4,5), and pins that
  the same 8 colours would fail on white — **5** of them under **2,5** — so the palette is
  known to be ground-specific, not merely "the house colours". Until T34 that window drew
  all **41** of its curves in `getRGBColorList()[0]`, one blue reached by walking
  `GlobalColors.__dict__` for attributes ending in `HEX` — **8** of those 18 answers are
  under a contrast of 2 on the white they were drawn on. The function and the eighteen
  `*_HEX` attributes are gone (`GlobalColors` itself stays: the tree, the preferences and
  the documentation panel ask its six brushes).
- **A picture window colours with one map and one range** (T44), and the library pieces
  that promise is built on were measured on `PyQtGraph/0.13.7-foss-2023b` before being
  wired:

  * `ColorBarItem.__init__` takes **`colorMap=`**, not the `cmap=` of the online
    documentation — the snippet on the project's own docs page is for a newer release;
    `rounding` defaults to **1 unit**, so dragging the handles of a quantity spanning
    `0,011 .. 0,023` answers `(0, 1)` and empties the pictures. It is derived here
    (`span/1000`, measured on the real radiance at **2,4e8**) with a `1e-12` floor for a
    flat picture, which the library divides the drag by;
  * `setImageItem` **accepts a list** (`img_list = [weakref.ref(item) for item in img]`,
    `ColorBarItem.py:194`) and **replaces** it on every call. Calling it once per
    picture — which is what this window did, on the reading that a bar answers one
    image — leaves it driving the last one, and that single defect is what the manual's
    "no `Configure Plot` on an image window" was covering: `colorMapMenu` is **True** by
    default, so the right click on the bar already opened the library's map list and
    recoloured one picture of three (`images luts [False, False, False]` before any map
    was picked);
  * with no `values`, the bar takes its levels off the one image it is bound to —
    measured `(0.0, 15.0)` beside a window whose scale is `(0.0, 215.0)`. The numbers
    next to the ramp were not the scale the pictures were painted against, which is the
    one question a colour bar answers. So the window settles `_levels` over all the
    pictures **before** drawing them and hands the bar `values=`;
  * `setLevels(values=(low, None))` accepts a hole — "Either value can be None to leave
    the previous value unchanged" — and **emits nothing**; one drag of the handles emits
    `sigLevelsChanged` **3 times**. `setLevels` also refuses a reversal by answering the
    **midpoint** of the two ends, which is why `low > high` is refused at the session
    file rather than handed down;
  * `ImageItem.setImage(data)` **re-fits the levels to that array** — a re-read of a
    20x20 slice answered `(0, 399)` over a window scaled to `(0, 215)` — so every
    repaint would undo a range the user set. `setImage(data, levels=…)` holds them,
    which is what `_drawPicture` does now; and the lookup table **survives** both
    `setImage` and `clear()`, so a chosen map does not have to be re-applied on every
    refresh (an earlier probe said otherwise, from an ordering artifact: it looked at a
    LUT that had never been set). `ImageItem` answers `setColorMap`/`getColorMap`/
    `setLevels`/`getLevels` and has **no** `sigLevelsChanged` — the bar is the only
    thing that moves a level;
  * `pg.colormap.listMaps()` answers **71** names here (`colors/maps/*.csv|hex`);
    `get(name, source='matplotlib')` resolves **182** more, which is what the library's
    own bar menu offers. An unknown name raises `FileNotFoundError` naming a path inside
    the package, so `mapNamed` refuses by the *name*. `ColorMap` answers `getGradient()`
    (a `QLinearGradient` of **256** stops — that is what a chooser's swatch is painted
    from), `getLookupTable()` and `getColors()`; there is no `getLut()` and no
    `length()`;
  * a `ViewBox` builds its `menu` in `__init__` when `enableMenu`, so each picture has a
    real `QMenu` to hang *Colour Scale...* on; the bar's own view box answers `menu is
    None`, because `ColorBarItem` calls `setMenuEnabled(False)` — its right click goes
    through `mouseClickEvent` to a `ColorMapMenu` built on the spot.
  The default is `viridis`: it ships here (CC0), it is uniform in perceptual distance,
  and it stays legible to a colour-blind eye. Like the curve palette, it is a property
  of **this node** and never written to a file by a window nobody dressed.
- **The cuts of a picture window are coloured by their side** (T45), and what made one
  invisible was read off the library before being fixed: `pg.mkPen(width=1)` with no
  colour falls back on `mkColor('l')` = **(200,200,200)** (`functions.py:58` with
  `:355-356`) — the very grey a curve drawn without a pen gets — while
  `QVizSliceLines` drew its live cut with `color='k'` **on the black ground** (the
  user's report: *the plot under the pictures is invisible*) and every kept record
  with that grey, so no two records told apart and none could be told from the curve
  it was copied from. `QVizCurveColors` answers it now: `colourFor(0)` on the bottom
  side, `colourFor(1)` on the left, worn by the line, its markers and the live curve —
  the colour is the only cue saying which line a panel answers, since the panel under a
  vertical line runs along the *other* axis. Kept records cycle from `colourFor(2)` and
  close after `CYCLE - len(SIDES)` = **6** colours, so a record never wears a live
  colour. Three library facts decide the shape: `InfiniteLine` with no pen takes
  **(200,200,100)** olive with a pure-red hover pen (`InfiniteLine.py:87-93`) — the
  lines were never the invisible part; `InfLineLabel` hands its options to `TextItem`
  and does **not** follow the pen of its line, so a coloured line keeps a white label
  (pin the pen, never the label); and `PlotItem.addItem` takes a legend entry from
  `item.name()` **as it adds** (`PlotItem.py:516-552`), so `addLegend()` has to precede
  the named `plot()` — which is why `keep()` asks for the legend there and then, and
  `removeItem` drops the entry with the curve (`PlotItem.py:595`). A legend row is a
  `(sample, LabelItem)` pair and its text is `label.text`, **not** `toPlainText()`
  (`LegendItem.py:215-221`); `plotItem.titleLabel` is the same shape.
- **A picture window is never freed at its refcount** (measured, and **not** fixed
  here): a bare `QVizImagePlot` — nothing plotted, no colour scale involved — stays
  reachable from the closure cells of `_makeSliceButtons` (`cad1c3c`, the two
  `lambda checked=False, side=side:` connected to the *Keep this slice* and *Add a new
  marker* buttons) even after `gc.collect()`. This is a **leak**, not the dangling-owner
  crash of the T25 rule: the window is never freed at all, so nothing is freed while Qt
  owes it a paint event. What it costs is that `test_58`'s behavioural ownership check
  cannot be run on this frame, and that every picture window opened in a session is
  retained to the end of it.
- **A curve figure has one abscissa, and it is an identity, not a spelling** (T36).
  `QVizCurveAbscissa` answers it once: `TIME` unifies the three ways IMAS writes one
  clock — the dynamic array (`IDS.time`), `<aos>/time`, bare `time` — and which one a
  case uses follows `ids_properties.homogeneous_time`, measured on the reference case
  as **0** for `equilibrium` and **1** for `magnetics`; a coordinate named by the
  dictionary is keyed by that name with the loop decoration (`(itime)`, `[itime]`), the
  slashes and the IDS root taken out; an axis left unbounded (`1..N`) is keyed by its
  **units**, because what the read draws under it is the element rank. The figure
  settles its abscissa on its first curve (`QVizCurvePlot.abscissa`, and each
  `QVizTrace` carries the one it was drawn on), the read follows it (`plan` /
  `GetSignal` / `slicesFor` take `abscissa`), the bottom label is put **from the
  abscissa, once**, and `Viz_API.figureDrawsSameCurveAxis(figureKey, treeNode)` asks
  the frame. Two things to not "restore": a key spelled off one quantity's axes
  compared against another's — measured to answer **False** for
  `profiles_1d.f` and `profiles_1d.psi`, one structure, both read along time — and a
  `plotAxis` string on the curve frame, which is what made the plain entry draw **101**
  points against `psi` where the manual's walkthrough of that very leaf says X is
  `equilibrium.time` (**49** points). `plotAxis` / `getPlotAxis` stay on the **table**
  and the **stacked** window, whose entries *New (default axis)* and *New ('TIME'
  axis)* are documented, and `isPlotToPerformAlongTimeAxis` stays for the **3** legacy
  label sites of `QVizTreeNode`. A quantity with **no axis of its own** (a scalar held
  by an array) has nothing to disagree with, so it takes the figure's abscissa and is
  spread over it, said in the log; refused on an empty figure.
  `abscissae()` answers TIME **first**, and that is the reading of every plain entry —
  which left the coordinate half of the model with no way in from the tree: the preview
  panel asked the read with `along_time=False` and drew the profile while the pop-up
  could not (T41). `QVizNodePlotting.coordinateAbscissae()` is the answer, and
  `QVizSignalHandling.actionPlotAsFunctionOfCoordinate()` hangs it as a third top-level
  line titled by `axisPhrase` — **Plot as function of psi** on
  `equilibrium.time_slice[i].profiles_1d.f`, **101** points where its neighbour answers
  **49** — refusing the line where the leaf has no abscissa but the clock, a coordinate
  that *is* a time base (`flux_loop[i].flux.time`) being the same axis spelled
  differently, not a second curve to offer. `test_70` pins both entries, on the stubs
  and on the case.
- The manual **is** built and checked here, with no theme override: `make doc` answers
  `build succeeded`, exit 0 and **0 warnings** over **21** source files (**3,87 s**, 23 pages),
  because the look is in the repository — `doc/source/_static/imasviz.css` over `basic`, with
  `imasviz.js` choosing light or dark (T47). `tests/test_76_the_manual_wears_the_house_style.py`
  (**24**) is the guard: it builds the manual in process through
  `sphinx.cmd.build.build_main` into a `tmp_path_factory` folder, with the warnings going to a
  file of their own (`-q` silences the console, not the complaints), and reads what came out — so
  it refuses a build that warns, a sheet that loads before `basic.css`, a token used but never
  declared, a colour pair under the WCAG 4,5 floor, the five pale values of the theme this sheet
  replaces, and a `conf.py` that asks a theme this node does not have. Its one measured wrinkle:
  Sphinx appends a content hash to every static href (`_static/imasviz.css?v=8a249c91`), which
  the first cut of the sheet-order assertion read as `'imasviz.css' is not in list`. Its output
  is throwaway: `make clean` takes `doc/build` back, and the test never writes there.
