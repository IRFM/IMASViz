<p align="center">
  <img width="300" alt="Logo IMASViz" src="https://github.com/user-attachments/assets/fa0c0e0f-6f9b-4072-9fc4-6dd056aa56cf" />
</p>

<p align="center">
  <a href="https://IRFM.github.io/IMASViz/"><img alt="Documentation" src="https://img.shields.io/badge/Documentation-IMASViz-blue" /></a>
</p>

# IMASViz

**IMASViz** is a visualization tool developed within
**Integrated Modelling Analysis Suite** (**IMAS**) for the purposes of
visualizing static and dynamic IMAS data, stored within IMAS
**Interface Data Structures** (**IDSs**).

Copyright holders : Commissariat � l�Energie Atomique et aux Energies Alternatives (CEA), France;
and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.


## Getting started

The quickest way to start the application from the sources:

1. Clone the repository and enter it:

       git clone https://github.com/IRFM/IMASViz.git
       cd IMASViz

2. Load the python/IMAS module stack of your node (see
   [Setting the environment](#setting-the-environment) below for the exact
   lines; on a node with environment modules the site launchers below already
   do it for you).

3. Start the GUI — it needs an X display:

       ./scripts/run_imasviz.sh      # gateway (EFGW): loads the stack, then the app
       ./launch.sh                   # any node where the stack is already on the path

The main window title carries the release: **IMASViz 3.0.0** (settled by the
`IMAS_VIZ_VERSION` environment variable, overridable). The full procedure —
requirements, modules per site, UDA, the terminal client and the web
interface — is in the sections below, starting at
[Installing and launching IMASViz from sources](#installing-and-launching-imasviz-from-sources).


## IMASViz 3.0.0 — what is new

This release transforms IMASViz from a standalone plotter into an interactive, agent-driven session:

* **Built-in LLM Agent.** A native agent now drives the application directly—no external agent or MCP client required. It is accessible through five entry points: 

* The **Agent** entry in the `File` menu 
* The `viz_cli` terminal REPL 
* The `viz_web` browser interface 
* The multi-user gateway (providing isolated, token-authenticated instances per user) 
* **MCP tools** for external clients such as Qwen Code 

A **one-shot mode** is also available to execute a prompt headlessly (no display required), saving both the generated plots and the session transcript directly to disk.

* **Flexible Multi-Axis Plotting.** Plot any quantity along the axis that matters: time, or the leaf's native coordinate (e.g., equilibrium pressure profile as a function of ψ). You can slice data at any instant using `plot` in slice mode, and overlay multiple slices on the same figure with each curve's instant preserved in the legend via `into_figure_key`—as documented in `AGENT_HELP.md` at the repository root.

* **Persistent Analysis Cache.** Compute-heavy operations (leaf spectra, events, correlations, physics cuts, and campaign trends) now store their results in a persistent cache at `$HOME/.imasviz/cache`. Results are keyed by computation, turning repeat requests into instant reads rather than recomputations. The agent can inspect cached entries using `inspect_cache`.  * *Backend:* Powered by `py-lmdb` (`pip install --user lmdb`), installed automatically on first run by the launchers. Sessions started outside the launchers will still run gracefully without it—logging the absence without blocking computations.

* **Major Bug Fixes & Test Coverage.** Long-standing defects from earlier releases have been resolved and locked down by the test suite in `tests/` (see `TESTING.md`) to prevent regressions.

## Installing and launching IMASViz from sources

### Requirements

IMASViz walks the data dictionary through the Access Layer metadata of each IDS, so it
needs the python HLI hosted at https://github.com/iterorganization/IMAS-Python.git
(the IMAS-Python module, distribution "imas-python").

IMASViz CANNOT run on the generated python HLI hosted at
ssh://git@git.iter.org/imas/al-python.git (the IMAS-AL-Python module, distribution that pack
"imas"). IMAS-AL-Python is deprecated and carries no metadata reflection API at all. 

IMASViz requires the following libraries:

- IMAS (the IMAS Python HLI, provided by the IMAS-Python module)

- Python3.x and the following Python libraries:
   - PySide6 (Qt for Python — the sources import PySide6, not PyQt5)
   - pyqtgraph
   - matplotlib
   - lmdb (py-lmdb — the store the analysis gestures keep their results in,
     under `$HOME/.imasviz/cache`; the wheel carries its own LMDB C library,
     so no system module is needed)
   (pip3 install --user lmdb — the launchers install it on first run, and a
   node that will not take it is refused by name rather than started without
   it)

   - Sphinx
   (pip3 install sphinx)
   No Sphinx theme is needed: the manual is built on Sphinx's own ``basic``
   theme and dressed by ``doc/source/_static/imasviz.css``, which is in the
   repository. (It used to ask for ``sphinx_rtd_theme``, which is not installed
   on the nodes IMASViz is built on -- ``make doc`` stopped there.)


### Obtaining the source code

Clone the IMASViz repository from **https://github.com/IRFM/IMASViz.git**.

By default, the main branch will be created.

To switch to the develop branch:

    git checkout develop

### Setting the environment

The only part of the setup that depends on the site is the Python/IMAS module
stack (IMAS-Core, IMAS-Python, PySide6, pyqtgraph, matplotlib). Load it from
the node's environment modules. The environment variables the application used
to require are no longer required: it locates the repository from its own
position, and the launcher settles the rest (see **Running IMASViz from
sources** below).

On the Eurofusion Gateway (EFGW), load the following modules:

    module load ach-modules
    module load IMAS-Core/5.7.1-intel-2023b
    module load PySide6/6.6.2-GCCcore-13.2.0
    module load IMAS-Python/2.3.0-intel-2023b
    module load PyQtGraph/0.13.7-intel-2023b

On EFGW nodes the foss variant fails to load that requirement, and what runs
is the **intel** HLI instead — `IMAS-Python/2.3.0-intel-2023b`,
`PyQtGraph/0.13.7-intel-2023b`. The launcher for this node is
`scripts/run_imasviz.sh`; it loads that stack and starts the app in one line.

On the ITER cluster, load the following modules:

    module load IMAS-Core
    module load IMAS-Python
    module load PyQtGraph
    module load matplotlib

The launcher for the ITER HPC is `scripts/iter/run_imasviz.sh`.


IMASViz reads the IMAS Data Dictionary at run time through the Access Layer
Python bindings (imas.ids_metadata), so no parser code is generated any more.
No dictionary file is needed either: the shot view asks the case it has opened
which data dictionary version that case is stored with (DBEntry.dd_version) and
takes the list of IDSs and their documentation from the factory of that version
(imas.IDSFactory), which the IMAS-Python distribution carries inside its own
package. A data entry (case) is opened **at its own version**: an entry left unpinned settles
on the newest dictionary the package holds (4.1.1 on the stack above), and the
Access Layer then reads every IDS of a case written under another major version
while still listing its contents -- so IMASViz reads the version the URI spells
(version=3, or the <db>/<data version>/<shot>/<run> of a path case), asks the
case the exact version its first filled IDS names, and opens the entry there.
**IMAS_VERSION**, if you export it, is the version of the data
dictionary — IMAS-Python reads that variable itself. 

The repository Makefile builds the documentation only:

        # Main command (documentation)
        make

### Configuring UDA

1. The IMAS access layer used by IMASViz should support UDA for accessing remote UDA servers.

2. The file 'UDA_machines' located in directory $VIZ_HOME/config lists all tokamaks with remote UDA servers which
can be accessed from the current machine where IMASViz is installed.
Please refers to the documentation for the required prerequisites for accessing a particular remote UDA server.


### Running IMASViz from sources

The launcher at the repository root finds the repository, settles the common
environment (VIZ_HOME, UDA off, the version the window title carries —
3.0.0 by default), and starts the GUI: the main window reads
**IMASViz 3.0.0**. A graphical display (X) is needed to show the window:

    ./launch.sh

On a node with environment modules, the site script loads the stack and
delegates to the same launcher:

    ./scripts/run_imasviz.sh           # gateway (this node)
    ./scripts/iter/run_imasviz.sh      # ITER HPC
    ./scripts/west/run_imasviz.sh      # WEST

Or, if the stack is already on your path, drive the entry point directly:

    python imasviz/VizGUI/QtVIZ_GUI.py

### Installing and browsing IMASViz documentation

The HTML manual is published on **GitHub Pages**: <https://IRFM.github.io/IMASViz/> — built from `main` by [`.github/workflows/docs.yml`](.github/workflows/docs.yml), no installation needed. It can also be generated locally to multiple formats, e.g. **HTML**, **PDF**...

In $VIZ_HOME directory execute:

    make doc

    # to open PDF documentation
    xdg-open doc/build/latex/IMASViz.pdf

    # to open HTML documentation
    firefox doc/build/html/index.html



### Saving and restoring a session

**File -> Save session** or **File -> Load session** (from the application window's *File* menu) allows saving and restoring what is on the screen — the cases that are open, the IDS occurrences they have loaded and the time slices each was asked for, the selection, the plot windows with the key the Windows menu and its Delete lines address them by, and the windows a plugin drew — to **$HOME/.imasviz/<name>.vsess**. 

**File -> Load session** lists those files and puts one back: the cases are reopened and the windows drawn again by the same commands that drew them the first time, so a restored window owns its sliders, its axis and its legend. What had been *set* on a window comes back with it: where its time sliders stood, which of the error lines were on and at what step, the range a plot figure was zoomed onto, and where its window sat in the area — maximized or hidden, hidden not closed. A plugin window comes back by the same rule: the file names which plugin, which entry of it, on which IDS and at which occurrence, and the restore asks that entry again with those answers, so the user is asked nothing — the window returns as its entry draws it, which means a tab added by hand is gone. See the manual, *Other GUI features -> Save/Load Session*, for what the file keeps and what it does not keep.

Closing IMASViz writes the session that was on screen to
**$HOME/.imasviz/last_session.vsess**, and the next start asks once whether to
put it back — only when the `Auto_save_session` preference is on (it is off
by default, so a run that ends leaves nothing behind and the next start asks
nothing, even if a file from an earlier run is still there).

The IDSs of a session are read lazily through IMAS-Python, which is what makes
putting a session back affordable: on the reference case, building the tree of
one *equilibrium* occurrence costs 0,10 s and 7,7 Mo this way against 3,99 s and
122,8 Mo read whole, with the same tree either way.

## Drawing a curve: LTTB downsampling and the zoom re-read

A one-dimensional answer drawn on screen is reduced to **one sample per pixel
of the viewport** by LTTB (*Largest Triangle Three Bucket*) downsampling
before the frame stores it, so a history of 17 344 samples costs one polyline
per pixel instead of one per sample — the first and last sample are always
kept, the ones farthest from the line between them are preferred, and a sample
that is not finite leaves the answer whole. The cap is bounded (10 to 10 000
samples; 1024 until the frame is laid out and its real width can be asked).
A two-dimensional answer — a picture — is never reduced, and neither is a
value read: a caller that asks for the values themselves (`get_signal`, a
preview) gets the history whole.

The reduction is a drawing budget, not a property of the data, and it is
off by default: every sample the case holds is drawn, at whatever cost
that is. Turn it on with `Downsample_curves=1` in
`$HOME/.imasviz/preferences` (or the box in *File → Preferences…*). An
explicit sample count asked by a caller still wins over the preference
either way.

Zooming re-reads rather than just spreading what the cap kept: when the
visible span falls below 70% of the drawn span and the range has stood still
for 300 ms, the curve figure and the panels of a table or stacked window
re-read on the visible window through `DBEntry.get_sample` asked with the
native time base as an explicit `dtime` — interpolating at the knots returns
the native values, so the read is windowed, not resampled. Zooming back out
past the window restores the whole history, and a read the backend refuses
keeps the curve as drawn and names itself in the log.

## Driving IMASViz from an agent (MCP tools)

IMASViz can be driven by an MCP agent the way it is driven by its menus:
`mcp_server/` exposes the gestures of one application session as tools of the
official `mcp` SDK (v1 `FastMCP`), over `streamable_http` on a local socket.
The application stays the main program — the GUI runs its event loop and is
visible; the transport is one daemon thread, and every tool is executed on the
GUI thread through `mcp_server/dispatcher.py`, whatever thread the request
came from.

### Requirements

The same stack as the application, plus the SDK (v1 — the 2.x line renamed the
surface). On the ACH nodes whose default profile pins
`SciPy-bundle/2023.12-iimkl`, the HLI is the **intel** variant (the foss one
fails to load its SciPy-bundle requirement there; verified 2026-11-05):

    module load PySide6/6.6.2-GCCcore-13.2.0
    module load IMAS-Python/2.3.0-intel-2023b
    module load PyQtGraph/0.13.7-intel-2023b
    pip install --user "mcp[http]<2"     # FastMCP + starlette + uvicorn
    pip install --user lmdb              # the store the analysis gestures
                                         # keep their results in (see
                                         # Requirements above)

### Starting the session with its tools

From the repository root, with `VIZ_HOME` and the environment as above:

    python -m mcp_server --port 8765          # the GUI comes up and is visible
    python -m mcp_server --offscreen          # a node without a display

and any MCP client pointed at the endpoint. In Qwen Code, the entry goes in
the `mcpServers` of `settings.json`, on the `httpUrl` field (the streamable
transport; `url` is the SSE one), and the server must be running before the
session starts — Qwen Code loads its MCP servers at startup:

    { "mcpServers": { "imasviz": {
          "httpUrl": "http://127.0.0.1:8765/mcp",
          "timeout": 600000,
          "discoveryTimeoutMs": 15000 } } }

What a tool answers is the answer of the application: a refused gesture
returns the named `ValueError` the command raises (as an error of the
call), and `get_logs(uri)` holds those refusals the way the log panel holds
them for the user.

### The tools

| Group | Tools |
| --- | --- |
| cases | `manage_case` — one tool, and its `action` picks the ask: `open` (one IMAS case by URI — an HDF5 path, or an UDA URI; `dd_version` pins the data dictionary the case is read at, and left out the case is asked which one its own IDSs were written with; the answer carries the IDS the case holds, each with the occurrences it holds for it), `list` (the cases open, with their loaded occurrences), `close` (one open case, its view, its windows and its bookkeeping, for good) |
| IDSs | `manage_idss` — one tool, and its `action` picks the ask: `declared` (every IDS the case's data dictionary declares, with the occurrences each one holds, the roots that hold no data included), `filled` (only the IDS the case **actually** holds, read through `DBEntry.list_all_occurrences` — the list to answer "what is in this case" with, never a recalled one), `load` (one occurrence of one IDS into the tree, `slices` being `first` for the slice a plain load keeps or `all` for the whole dynamic array) |
| tree | `inspect_tree` — one tool, and its `action` picks the ask: `search` (the leaves whose spelling carries a word, each with its three spellings and the `kind` a plot would make of it), `node` (what one leaf holds: units, size, finite min/max, the zero/nan/inf counts, a bounded preview), `ids` (what the data dictionary says of an IDS), `quantities` (the filled tensors of one occurrence, grouped by the array that drives them) |
| selection | `manage_selection` — one tool, and its `action` picks the ask: `select` (the named paths go in, as the tree clicks would; a path the case does not hold is refused by name, `additive=false` empties the selection first), `clear` (empty it, answering how many were dropped), `list` (read it back in the order it was put in — empty is `count: 0`, an answer and not a refusal) |
| plotting | `plot` — one tool, and its `mode` picks the drawing: `single` (along the clock or a leaf coordinate, `time`/`time_interp` for a slice, `into_figure_key` to stack on an open figure), `slice` (one value at one instant, read by the Access Layer), `selection`, `table`, `stacked` — plus `get_signal` |
| windows | `manage_window` — one tool, and its `action` picks the gesture: `list` (every window, in the order the menus draw them), `show`, `hide`, `close`, `focus` (bring a window to the front, at the size it holds — pixels only when named) |
| plugins | `plugin` — one tool, and its `action` picks the ask: `list` (the entries an IDS root earns, in registration order, the plugins the case cannot offer **named alongside**), `run` (one entry, with the answers the entry would have asked the user — `occurrence`, and the `time` of an entry that asks an instant; the IDS branch left out is **resolved** from the case, and several branches earning that entry is refused with them named; what the entry drew comes back as `drawn`, and an entry whose window already stands is drawn **into that window** rather than opening a second over it) — and ask one per window: the two `equilibriumsurfaces` entries **are** `equilibrium(action="surfaces")` and `equilibrium(action="at_time")` |
| session | `manage_session` — one tool, and its `action` picks the ask: `save` (the whole screen as the application writes it), `restore` (the cases open again, the loads replayed, the windows drawn as the file named them), `new` (every case view and every figure closed, **nothing written** — the clean slate the *File* menu offers), `list_sessions` (the `.vsess` files), `list_configurations` (the `.pcfg` and `.lsp` files, `kind` narrowing to one), `apply` (one saved configuration selected on the case, the missing IDSs loaded first), `save_selection`, `save_plot_configuration` — plus `export_to_ids` |
| inspection | `get_screenshot` (PNG of a window — a figure key it does not hold is refused by name), `get_logs` (the case log panel) |
| reports | `generate_report` — one tool, and `scope` says which report: `plot` (a window of curves as self-contained HTML with stats), `case_loaded` (the whole loaded tree as HTML with stats), `case_ids` (the case itself: the IDSs it holds, the occurrences of each, what the session loaded) |

Stylage and cursors are kept in the hands of the user; they are not offered
as tools. The suite drives this layer in `tests/test_100_mcp_core_offscreen.py`
(without the SDK) and `tests/test_101_mcp_tools_http.py` (over a real
transport).

### The one-shot agent mode

The same agent on a node without a display: one prompt, the pictures it
drew and its transcript left on disk, then the process leaves. No MCP
service is served on that path, and the exit code is the verdict — 0 when
the loop answered, 1 when it refused (the refusal is named, in the
transcript and on the line that follows it):

    python -m mcp_server --agent "Ouvre le cas …, trace le champ" \
        --llm-url http://127.0.0.1:8080/v1 \
        [--llm-model NAME] [--llm-key KEY] \
        [--max-turns 12] [--shots ./agent_shots] [--extra-shots app,case-views]

Each figure the run left open is saved as `<figure key>.png` (the `:` of a
key spelled `_`) beside its `transcript.txt`; `--extra-shots` names the
interface captures to save as well — `app` (`00_app.png`) and `case-views`
(`case_…`) — and a capture is an ask, never a by-product. An endpoint named
without a model takes the endpoint's first `/v1/models` entry; a figure key
the session does not hold is refused by name. `viz_cli`'s one prompt
delegates to this same path, and so does `AGENT_HELP.md`'s
walkthrough. `tests/test_112_offscreen_agent_mode.py` pins the images, the
transcript and the exit code.

### The terminal client (viz_cli)

The same gestures, from the shell, without a window: `viz_cli` is the in-app
agent on your own keyboard. It holds **one** agent session open for its whole
life — the offscreen application, its core, and one `AgentLoop` — so a prompt
can point at what the one before it named. The arrow keys, the tab-completion
and the history are the client's own (this node's Python has no C module behind
`readline`), and the history file is the one it keeps in
`$HOME/.imasviz/cli_history`, between runs, as the preferences are kept.

    python3 -m viz_cli                          # the REPL, offscreen
    python3 -m viz_cli "trace le champ"         # one prompt, then exit (0 if it
                                                # answered, 1 if it refused)

The one-shot takes the same flags as the [one-shot agent mode](#the-one-shot-agent-mode)
above — `--llm-url` / `--llm-model` / `--llm-key`, `--max-turns` (default 12,
this run's loop limit), `--shots DIR` (default `~/.imasviz/cli/shots`) and
`--history FILE` (default `~/.imasviz/cli_history`) — plus `--display` to
keep the window when you have one (offscreen is the point of the client,
the default on a node without a display).

Inside the REPL, a line runs the agent; the `/` commands steer it:

- `/help` — the commands and the gestures this instance offers;
- `/llm <field> <value>` — the model it runs against. `endpoint`, `model` and
  `key` are persisted in the **same** `$HOME/.imasviz/preferences` the GUI
  reads (`AgentLLMEndpoint`, `AgentLLMModel`, `AgentLLMApiKey`), so the two
  interfaces stay on the same endpoint; `/llm` alone reads them back.
  `max_turns`, `temperature` and `max_tokens` live on the live client, for
  that run only; `/llm model auto` makes the sent name the endpoint's first
  `/v1/models` entry, read on first use;
- `/mcp [name]` — the services this session answers today (endpoint, models,
  tools) and, for one tool, its words and its parameters
  (e.g. `/mcp plot`);
- `/ids [URI]` — the IDS the open case actually holds, raw: the names and
  their occurrences read off the case's entry, with no LLM in between
  (with no URI, the one open case, refused by name when there is no
  single one);
- `/session` — the cases open in this session, or `/session save <name>` and
  `/session restore <name>` to write and put one back;
- `/shots [dir]` — where the turns' images and transcripts are saved;
- `/history` — the prompts of this client run;
- `/quit` — leave (the arrows keep your prompts for the next run).

What a turn answers is the answer of the application the way `test_100` pins
it: a refused gesture is named, and `get_logs` holds those refusals; the
REPL itself is pinned by `tests/test_113_viz_cli.py`, and the one prompt
behaves the way `tests/test_112_offscreen_agent_mode.py` pins the
[one-shot agent mode](#the-one-shot-agent-mode).

### The web interface (viz_web)

The same gestures, from a browser — and the IMASViz window stays offscreen:
a node without a display (a tablet) drives the whole session through one
self-contained page, `viz_web/static/index.html`, no build step and no new
dependency (it is served by the `starlette` + `uvicorn` the MCP server
already required).

    python3 -m viz_web                          # on http://127.0.0.1:8770
    python3 -m viz_web --host 0.0.0.0 --port 8771   # another device on the box

`--offscreen` forces the offscreen platform even when a `DISPLAY` is set (it
is the default when there is none); `--llm-url` / `--llm-model` /
`--llm-key` name the local model for the run, otherwise the `AgentLLM*`
lines of `$HOME/.imasviz/preferences` stand, the same file the REPL and the
in-app agent read; `--max-turns` (default 12) is that run's loop limit, and
`--shots DIR` names where the turns' images and transcripts go (default
`~/.imasviz/web/shots`). A device on the network points its browser at the
box's address and port.

The page is the REPL with a picture. The left column runs the agent: a
prompt, the transcript streamed in the order the loop writes it — refusals
included, in the log colour they wear in the panel — the *Requests* list
naming the turns the session has had, and beneath it a closed *Raw
gestures* group (the rarely used one), one form per tool with its
parameters, run the way the loop runs them (so `plot` given an
argument its mode does not take is refused by name, the names that mode
does hold beside it). The right column re-draws under *Screenshots* and *Reports*
what each turn left on disk in `~/.imasviz/web/shots/<n>/` — its
transcript, and the PNG of the application and of each of its windows:
a turn's captures are the figures it drew, the ones its gestures moved,
and the ones the user explicitly asked (a `get_screenshot`, or the
`manage_window(action="focus")` of a "show me this") — a figure the agent
merely named in its answer is not recaptured, because showing a figure is
the user's command, not the agent's; the previous turns' pictures stay,
folded under their name. The model's running parameters are read from
and written to the same preferences through the page's own `/llm` line.

The suite drives it in `tests/test_119_viz_web_session.py` (one turn at a
time, the refusals named, the context between turns),
`tests/test_120_viz_web_routes.py` (the routes, the stream, the shots read
back), `tests/test_121_viz_web_house_style.py` (the page wears the
application's colours in both themes, and nothing of it imports a web
framework this node does not hold),
`tests/test_127_web_show_focus_and_report.py` (show, focus and report),
`tests/test_128_web_redraw_captured.py` (a turn's stack on an open figure
re-draws it), `tests/test_129_web_turn_keeps_the_session_on_screen.py` and
`tests/test_131_web_figures_visible_and_kept.py` (the figures the agent
names are shown and kept, the way `tests/test_136_agent_shows_the_figures_it_names.py`
pins the loop itself).

### The multi-user gateway (viz_gateway)

One browser per user at the same time. `viz_gateway` wraps `viz_web` so a
node answers **more than one user at a time** — and it does not modify
them: `imasviz/`, `viz_web/`, `viz_cli/` and `mcp_server/` do not budge.
The model is one instance per user: a *local* user's token answers on a
`viz_web` the gateway spawns, isolated by its own process and its own
`$HOME` (under `~/.imasviz/gateway/homes/<user>`); a *remote* user's token
points at a backend URL that has its own process and configuration
elsewhere. The gateway itself owns **no** widget — it is an HTTP proxy and
a process supervisor, and the children it spawns inherit the module stack
the launching shell loaded, changing only their `HOME`.

Start it from a shell that already loaded the HLI stack (the *Gateway*
block of [Setting the environment](#setting-the-environment) above, or the
site's launcher minus the launch itself), then:

    python3 -m viz_gateway --port 8760 --max-users 20 --max-turns 12 --llm-url http://127.0.0.1:8080/v1 --idle-timeout 1800

The users sit in `~/.imasviz/gateway/users.json` (token → user → backend),
written by hand or scripted through `viz_gateway.userstore.UserStore`. A
browser is pointed at `http://127.0.0.1:8760`: the login page takes the
token in, keeps it in an `HttpOnly` cookie (`imasviz_token`), and then the
page, the agent stream and the tool calls are all proxied through. For a
script: the `Authorization: Bearer <token>` header, or `POST /login` with
`{"token": "…"}` to collect the cookie.

The budget counts live instances, not ports: `--max-users` (default 20)
caps how many local instances may be alive at once (`--max-users` is also
the answer to "how many users on this node?"), and an instance idle for
`--idle-timeout` (default 1800 s) is reaped — the token survives, the
session (cases, figures, selection) does not, and the user's next request
restarts one behind its token without the caller noticing. The real limit
is memory, one Qt process per user (≈ 150–300 Mo), long before the port
space runs out. `--max-turns` (default 12) and `--llm-url` (default none — each local
instance then reads its own preferences' `AgentLLMEndpoint`) are forwarded
to every local instance it spawns, and stay changeable on a live one with
`POST /api/llm`.

The refusals are named the way the application names them: a `401` naming
both the token it was given and the users the file holds, a `503` naming
the live instances and the budget, and a backend that does not come up
naming its port, its `HOME` and its exit code. The known limit of v1:
local backends listen on `127.0.0.1`, a socket any account on the box can
technically reach — the token controls the *content*, and the route to a
per-user socket is the v2 plan, spelled in `viz_gateway/README.md` with the
doctrine. The how-to is `viz_gateway/USAGE.md`, and what to say to the
agent about the multi-axis plots is `AGENT_HELP.md` at the repository
root. The suite pins it in `tests/test_127_gateway_token.py` (the catalog,
the refusals by name), `tests/test_128_gateway_proxy_streams.py` (the
proxy against a real stub backend, the SSE stream end to end),
`tests/test_129_gateway_pool.py` (one instance and one port per user, the
budget, the reaping) and
`tests/test_130_gateway_two_real_users_are_isolated.py`
(`@pytest.mark.case` — two **real** `viz_web` instances the spawner
launches: the case user A opens, user B does not see).

## Starting from sources (Gateway, ITER HPC, WEST)

`launch.sh` at the repository root is the single launcher: it locates the
repository from its own path, settles the common environment, and starts the
GUI. Each site has a pair of wrappers in `scripts/` — one for the **visible
application** (needs X) and one for the **terminal client** (offscreen, or
with `--display`) — that load the site's module stack and delegate to
`launch.sh` (or hand off to `viz_cli`), so they can be run from anywhere.
`module` is a shell function and is never piped — a pipe would run the load
in a subshell and lose the environment it sets.

### Gateway (EFGW)

Loads the **intel** HLI (the foss variant does not load its SciPy-bundle
requirement here).

    scripts/run_imasviz.sh                      # the application, with its window
    scripts/run_viz_cli.sh                      # the terminal client
    scripts/run_viz_cli.sh "one prompt"         # one-shot, exit 0/1

The web page and the multi-user gateway serve on exactly this stack — load
the same modules (the launchers above already do, minus the launch), then
`python3 -m viz_web --port 8770` (or `python3 -m viz_web --host 0.0.0.0`
for a browser on another device) and/or
`python3 -m viz_gateway --port 8760 --max-users 20`: see
[The web interface](#the-web-interface-viz_web) and
[The multi-user gateway](#the-multi-user-gateway-viz_gateway) above. The
one-shot prompt of the [in-app agent](#the-one-shot-agent-mode) works on
this node without a display:
`python -m mcp_server --agent "Ouvre le cas …, trace …" --shots ./shot`.

### ITER HPC

Loads the four standard modules (no version pin, the profile resolves the
active stack).

    scripts/iter/run_imasviz.sh                 # the application, with its window
    scripts/iter/run_viz_cli.sh                 # the terminal client
    scripts/iter/run_viz_cli.sh "one prompt"    # one-shot

### WEST

Creates a Python virtualenv at `~/.imasviz/venv` on first run, pip-installs
`IMAS-Python`, `PySide6`, `PyQtGraph` and `matplotlib` into it (the stack is
re-verified on every run), then loads the IMAS core with `module load IMAS`.

    scripts/west/run_imasviz.sh                 # the application, with its window
    scripts/west/run_viz_cli.sh                 # the terminal client
    scripts/west/run_viz_cli.sh "one prompt"    # one-shot

For the run, the common environment — `VIZ_HOME`, `UDA_DISABLED=1`,
`IMAS_VIZ_VERSION` — is settled by `launch.sh` (the `run_viz_cli.sh` wrappers
set the same three themselves). Each is overridable from the environment;
`IMAS_VIZ_VERSION` defaults to the release, `3.0.0`, which is what the main
window title reads.
Nothing replaces the modules' `PYTHONPATH`; the code appends `VIZ_HOME` to
`sys.path` itself, and settles `VIZ_HOME` from its own position when it is not
exported. `run_viz_cli.sh` hands any argument straight to `viz_cli`, so it is
the one to start a one-shot prompt from the shell.

The web interface keeps no site launcher of its own: it starts with
`python3 -m viz_web` once the same loading above holds, on the one condition
that `starlette` and `uvicorn` import (on Gateway, the MCP requirement's
`pip install --user "mcp[http]<2"` already brought them; elsewhere they come
from the same line, or from the site's virtualenv).

## The in-app agent

IMASViz can run the agent itself: the application talks to a local
OpenAI-compatible server — `llama-server`, Ollama, or any endpoint that
answers `/v1/chat/completions` and `/v1/models` — and drives its own
gestures through the same `McpGuiCore` the MCP surface uses. No external
agent or MCP client is needed in production.

It is opened from the **Agent** line of the application's *File* menu:
one window per session — the entry reuses it on every click after the
first rather than rebuilding a second loop on the same api — and it sits
in the *Windows* menu as `Agent:1`, alongside the figures the user drew.
Type a prompt, click *Tourner*, and the LLM chooses the gestures — the
transcript shows each step, and refusals are named the same way they
appear in the log panel; *Arrêter* stops the turn at the next tool
boundary and *Effacer* clears the transcript.

Configuration (in `$HOME/.imasviz/preferences`, the values the code ships):

    AgentLLMEndpoint=http://127.0.0.1:11434/v1   # point it at any OpenAI-compatible server
    AgentLLMModel=qwen3.8:27b                     # empty = the endpoint's first /v1/models entry
    AgentLLMApiKey=                               # empty = no auth header

The suite drives the agent loop and panel in `tests/test_110_agent_loop.py`
(scripted LLM, no network) and `tests/test_111_agent_panel.py` (widget,
registered in `figureframes`).
