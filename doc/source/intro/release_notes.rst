..
   Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
   and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
   CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
   The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

.. _IMASViz_release_notes:

.. My notes:
.. use >>> git log --oneline -b master
.. git log $from_commit..$to_commit --pretty=oneline | wc -l
.. git diff --stat $from_commit $to_commit -- . ':!*enerated*' ':!*.xml'

.. from_commit = d25c4b8bddf
.. to_commit = d9253fedf12d63761299a61c6930bc77f0d9b90c

=============
Release notes
=============

-------------
Version 3.0.0
-------------
Released 11/12/2026

- Agentic interfaces: IMASViz is addressed by name as well as it is
  clicked. One core and one tool set, seen through five faces
  (section :ref:`agentics` of the manual):

    - the in-app agent: the :guilabel:`File --> Agent` entry of the
      application window -- the transcript, the prompt, the loop -- one
      window of the session, its figures indistinguishable from the ones
      the user drew;
    - the MCP service: ``python -m mcp_server``, the session's tools as a
      Model Context Protocol endpoint, ``http://127.0.0.1:8765/mcp``;
    - the line client: ``python3 -m viz_cli``, the same loop without its
      window -- offscreen by default, its images and its transcript on
      disk, and a one-shot mode for a node without a display;
    - the web client: ``python3 -m viz_web``, the same loop on a page --
      the chat, the gestures, the captures of the turns -- the
      application's window offscreen;
    - the multi-user gateway: ``python3 -m viz_gateway``, one web session
      per user behind a token -- the pool, the login page, the budget of
      live instances.

- The model of the session: three preferences lines --
  ``AgentLLMEndpoint`` (default ``http://127.0.0.1:11434/v1``),
  ``AgentLLMModel`` (an empty name is the endpoint's first
  ``/v1/models`` entry, read on the first connect) and ``AgentLLMApiKey``
  (sent only when non-empty).
- The reading of a multi-axis quantity is one shape on every face: the
  ``along`` the quantity runs with, and the ``indices`` of the axes it
  pins -- a shared schema of the plot and of the read, so the figure a
  viewer sees and the numbers a read reports are the same element of the
  same array.
- An index the caller names is **pinned, not offered**. A figure asked for one
  quantity at several named indices of an array of structures draws one curve
  per index and lays no slider under an axis the ask has already fixed -- a
  control under a value the user has just fixed invites moving it. Measured on
  the reference case before this, the first of those curves kept the figure's
  shared coordinate slider while the later ones were frozen, so dragging it
  moved exactly the one curve the ask had pinned first (the pressure of
  ``psi[0]`` read ``psi[50]``: its peak going 50 317 -> 13 196 Pa). A coordinate
  nobody named keeps its slider: that is what the tree's element and
  :guilabel:`Explore this tensor` ask for.
  And the legend of a pinned curve says what it is pinned at -- those four
  profiles were four identical legend entries, and now each ends on its own
  value, ``...profiles_1d.pressure (psi=30)``. The rule behind the two halves is
  one: the label spells the index that nothing on the figure carries on a
  control, which is why a coordinate under a slider is not repeated there and a
  curve frozen under someone else's sliders spells its whole index set.
- The refusals of the runs are named, and cost nothing: a refusal opens no
  empty figure, takes no figure number, and says its reason where the face
  that asked for it reads it. A **plugin entry** refused is now heard by the
  caller too: the tool that asked it answers the plugin's own words instead of
  reporting a window that was never drawn, a call that names no IDS branch is
  answered from the case (and refused with the branches named when several earn
  that line), and an entry that asks an instant is handed one or refuses — never
  left to open a dialog nobody is there to answer. That last half is a guard now,
  not a promise: a modal window opened while a call answers in the user's place is
  closed as it appears and refused by its title, because the loop a dialog runs
  belongs to the GUI thread, and on the web surface it holds everything until the
  caller gives up (measured: 300 s, and the retries looked like a loop).
- **A plugin window is asked for, not taken.** Loading an IDS opens no plugin
  window, and neither does an ask that names none: the agent now refuses a
  ``plugin(action="run")`` whose request names no plugin, and answers with the
  entries ``plugin(action="list")`` gave instead of laying a window beside the
  curves that were asked for (the report: « charge l'équilibre, trace la
  pression pour psi=0, 30 60 et 100 » came back with an *Equilibriumcharts*
  overview nobody had asked for). The gate is keyed on the **run**, never on
  the read -- listing what a case offers opens nothing, and it is how a refusal
  asks which entry was meant. The ask that runs it names the plugin: the word
  *plugin* or *extension*, or the name as ``list`` spelled it. A generic word
  for what such a window shows -- a graph, a profile, a surface -- is kept out
  on purpose, because that is what ``plot`` and
  ``equilibrium(action="surfaces")`` already answer. The same rule is said in
  the instructions both faces send, and the gate is the one a close and a
  shared-journal write already wear (:ref:`agentics`).
- **A plugin says where it sits.** The contract is declarative: a plugin
  declares ``SCOPE`` -- one of five places, an IDS root, a quantity, a case,
  the application, or a window of curves -- and ``ACTIONS``, one entry per
  line it earns. The five methods the old contract asked (``isEnabled``,
  ``getEntries``, ``getAllEntries``, ``getPluginsConfiguration``,
  ``execute``) are gone, and where a plugin applies is read where it is
  written (:ref:`IMASViz_plugins`).
- **Four facts about the plasma, offered where the question lives.** The
  events a curve carries (ELM, sawtooth, L-H), what it oscillates at, the
  Greenwald fraction / normalised beta / total pressure of a case, and the
  trend of a leaf across the shots of a session are four plugins -- on the
  figure's right click for the first two, on the case's own menu bar for the
  third, on the application's for the fourth -- and all four read the same
  numbers a figure draws, through one layer with no Qt and no case in it
  (:ref:`physical_bricks`).
- **A plugin can be switched off.** The *Active?* column of
  :menuselection:`File --> Plugins...`, and ``Disabled_bricks`` in the
  preferences: a plugin the user switched off is refused **by name** in the
  log of every case, not left as a silent gap, and what it owns besides the
  menu -- a window's curves, the tools that read them -- is untouched.
  That column came in over an answer, though: the check box was written on top of
  the *State* cell a line above had just filled, so a plugin the catalogue refused
  -- a half-typed file, a name that is not an identifier -- answered an **empty**
  cell, and an empty cell reads as "nothing is wrong" while the log named the
  syntax error. ``Active?`` and ``State`` are two columns now, so one row can say
  it is switched off *and* say why it was refused; ``not asked yet`` stays an
  answer, never a blank.
- **The tool set grew where the screen had grown.** A loop now works on the
  curves a figure already drew (scale, offset, normalise, reset, remove,
  their statistics and their export), on the axes and the slider bands of a
  window, on the physics of a leaf (events, spectrum, cross-correlation, and
  their reports), on the derived quantities of a case and on a campaign of
  shots -- and it reads a corpus of the user's own documents, which is a
  folder of their choosing and an index of their choosing
  (:ref:`agentics_documents`).
  A transform of that family is the state of the window, not a coat of paint on
  one read: a curve a hand normalised stays normalised when a slider or a posed
  row brings another element under it, and the window answers that element
  divided by the reference that was asked for -- not re-scaled to its own peak.
  ``reset`` takes the transform off the values the window holds *now*, which is
  the element the row stands on, not the one the hand started on.
  The error bars and the confidence band of that curve go with it: they are
  extents *over* the curve, so a factor reaches them as it reaches the values, an
  offset reaches their two sides not at all, and ``reset`` puts them back at the
  error the case holds.
  A saved session keeps it too, at **version 6** of its file: the two numbers a
  composition settled are written under the quantity whose trace was dressed, the
  traces nobody scaled write nothing, and the run that opens the session divides by
  *the same reference* rather than deriving a new one off the curve that came back.
  An affine whose quantity or whose trace rank the reopened case no longer draws is
  named in the log of the case and costs its own entry; the error lines of a dressed
  curve come back at the dressed extent, because the affine goes on before they are
  asked for.
- **A report page says what a quantity is, not only what it measured.** The
  three ``generate_report`` pages carry the data dictionary's own description
  under every quantity: its documentation, its units in a column of their own,
  and -- only where the dictionary names one -- its lifecycle status
  (``obsolescent``, ``alpha``), the same three rows the *Node Documentation*
  panel answers when the tree is clicked, read the same way. The inventory
  page (``case_ids``) gained the same column beside each listed signal, so a
  list of names of an IDS the reader has never browsed still says what each
  name is. Measured on the reference case: of the 7203 elements of
  ``equilibrium`` occurrence 0, 3684 carry a documentation and 2559 carry
  units, while **94** carry a status -- which is why the status is printed
  only when it is named, and a quantity the dictionary says nothing about
  leaves nothing printed.
- **One page for every report.** The eight report gestures -- the three
  ``generate_report`` scopes, ``find_plasma_phases``, ``events_report``,
  ``windowed_coupling``, the spectrum page and the campaign trend -- wrote
  seven HTML pages between them, each spelled out on its own: the same four
  head lines, the same style, the same table arithmetic, and three different
  spellings of the refusal of a write that failed. The page -- its head, its
  sheet, its title, its timestamped subtitle, its embedded picture, its
  sections, its tables, the cells and their escaping, the write -- is now one
  module, ``report_document``, and each report keeps what only it knows: which
  tables it holds, what its columns are called, and the sentence under each
  heading. Nothing a reader sees changed; what changed is that a page is found
  once when it is dressed, and that a refusal of a failed write is one
  sentence rather than three.
- **A report can carry the words said about its readings.** Every page of the
  application now takes a ``comment`` on the call that writes it: the caller's
  own words about the numbers it just asked for, printed under the title and
  above every table, read by the same engine as the agent's answer --
  emphasis, ``code``, a fence, the line breaks kept, and a link only for a
  scheme a reader can open. The block wears a label saying it is what was
  *said*, not what was measured: a report page is grounded on what a read
  answered this run, and its prose must not borrow that grounding. No comment
  or an empty one and the page has no block at all; a comment given as
  anything but one text is refused by naming its type. It is a parameter of
  the four tools that write the pages, not a rereading of the transcript, so
  the same words reach a page asked from the agent's window, from the MCP
  service, from ``viz_cli``, from the page or from the gateway -- and they are
  grounded on the same read the page prints.
- **A report is asked from the screen, and not only from a prompt.** Until now a
  page existed only on the faces that take a prompt, so a user who drew every
  curve of a case and never typed a word to a model never learned that the same
  session can put them on a page. Three lines ask the three ``generate_report``
  gestures directly: :guilabel:`Report this window...` on the right click of a
  window of curves, beside :guilabel:`Configure Plot`;
  :menuselection:`Report --> Report the loaded tree...` and
  :menuselection:`Report --> Report the IDSs of this case...` on the menu bar of
  the case view -- on *that* bar, because with several cases open the view is the
  only thing that answers which case "this" is; and :menuselection:`File -->
  Reports...`, the pages that already exist, one line each and the newest first,
  not hung at all while the folder is empty. A box asks a name and the words
  about the readings, both optional. What comes back is the page a prompt would
  write, from the same builder: measured on the reference case, the ``<table>``
  of the page written by a click and the one written by a call on the same window
  are the same bytes. The folder gets a window of its own -- the list on the
  left, the page read on the right -- registered under a new ``Reports`` kind, so
  the :ref:`Windows menu <other_GUI_features>` reaches it and a second ask brings
  it back instead of opening a second list of one folder. Qt's rich-text engine
  keeps the table, the embedded picture, the monospace of a path and the bold of
  the words, and drops the grid of the table (a cell's ``border`` answers **0**
  where the page asks ``1px solid``), the tint of the comment block and the
  ``rem`` sizes -- so that window carries :guilabel:`Open outside`, and the
  manual says which of the two is the page. The comment block's label is neutral
  now, "what was said about these readings -- not a measurement": the same box is
  filled by a hand at a menu as by a prompt, and a label naming the assistant
  would put a person's sentence in another mouth.
- **A window that draws is a window that holds its own height.** The
  equilibrium window of :ref:`IMASViz_plugins` drew its thirteen curves and
  answered a picture 91% empty body: an invisible spacer had left its row of
  flux-surface frames a **68** px strip of a **772** px window, and its stack of
  eight radial profiles was the window's *child* without being a line of its
  *layout*, so it kept the geometry Qt gives a child at birth -- ``100 x 30``
  for eight panels whose own layout asked **592** px. The two halves now carry a
  share of the window, and the same case at the same instant answers the row
  ``1192 x 383`` with the stack ``1192 x 383`` under it.

-------------
Version 2.8.0
-------------
Released 12/15/2023

- IMAS-4887: Update AL API usage in VIZ (fix)
- IMAS-4996: equilibrium.time_slice[i].time not written out (fix)
- IMAS-5025: Allow viz install without access to submodules (ETS-VIZ) (fix)
- IMAS-4974: Incorrect plotting of wall thickness (feature)


-------------
Version 2.7.2
-------------
Released 08/31/2023

- IMAS-4838: Plugin feature broken in version 2.7.1
- Improving the Profiles plugin to work on any IDS occurrence

-------------
Version 2.7.1
-------------
Released 07/25/2023

- IMAS-4655: data availability (missing time slices)
- IMAS-4808: handling max handled occurrences
- Fixing non reported bugs

-------------
Version 2.7.0
-------------
Released 07/20/2023

- IMAS-4325 : Refactor Viz to use PySide6 rather than PyQt5
- IMAS-4470: fix
- Replacing map by a stack in code generator

-------------
Version 2.6.1
-------------
Released 11/29/2022

- IMAS-4405: fixing issues of the new profiles plugin and improvements
- Fixing regressions on StackedPlots and TablePlots

-------------
Version 2.6.0
-------------
Released 11/15/2022

- IMAS-4394: fix
- IMAS-3183: 'VizProfiles' plugin development, adding documentation
- IMAS-4380: fix
- IMAS-2696: fix
- IMAS-3823: implementation
- Fixing imports for pyQtGraph 0.13.1
- Viz documentation update
- Remove automatically generated parser files if too old
- DB Browser: asynchoneous loading of database entries
- Improvements of the time/coordinate1 display value when using slider with several plots

-------------
Version 2.5.0
-------------
Released 09.07.2022

- IMAS-4303: apply auto range automatically for the preview plot window
- IMAS-2696: option for plotting incertainty intervals
- IMAS-3845: fix
- IMAS-4142: printing requirements of the equilibrium plugins in the log window
- IMAS-3824: closing 1D outline plots when closed=1
- IMAS-4186: support of STR_1D data type	
- IMAS-4264: update shots browser for hdf5 support
- IMAS-4014: adding 'public' user in the browser
- Updating Makefile: removing useless code generation at install	
- 'ignore_ggd' user preference bug fix
- Import fixes such as QtGui->QtWidgets to work with PyQtGraph == 0.11.1 or PyQtGraph == 0.12.4 and matplotlib == 3.5.1 or matplotlib == 3.3.3

IMPORTANT NOTE:

if you are using Viz before 2.5.0, you need to clean Viz cache before to start the tool in order to see the expected change by IMAS-4186 fix:
rm -rf ~/.imasviz/VizGeneratedCode/\*.py

-------------
Version 2.4.7
-------------

Released 01.20.2021

- IMAS-3967: fixing display of popup menus
- IMAS-3115: enable plot of 1D static data

-------------
Version 2.4.5
-------------

Released 10.18.2021

- Bug fix for IMAS-3658: setting x and y ranges manually for 1D plots (workaround)   
- Displaying help for Viz (IMAS-3386)
- IMAS-3386: Option to specify user/device/shot/run on the command line    
- IMAS-3601: Warning running Viz/1.4.4 (fix)

-------------
Version 2.4.4
-------------

Released 25.03.2021

- Bug fix for IMAS-3564, IMAS-3552
- Added patch to prevent plotting 2D arrays located in dynamic AOS (a feature not yet supported)
- Added patch to warn users (at IDS loading time) that NBC management is not available for pulse files created with DD version < 3.26.0

-------------
Version 2.4.3
-------------

Released 16.12.2020

IMASViz parsers: Remove all IMAS data dictionaries from the installation. Use only parser files that are generated in ~/.imasviz/VizGeneratedCode

- IMAS database browser:
    - Fix display of cases with run number larger than 5 digits eg. 10001. Add strategy for displaying cases found in /1, /2, ..., /9 directory
    - Fix display of cases with run number larger than 5 digits eg.10001
    - Add strategy for displaying cases found in /1, /2, ..., /9 directory

-------------
Version 2.4.2
-------------

Released 28.7.2020

- IMAS database browser:
    - Rename "IDS case browser" to "IMAS database browser"
    - Improved tooltip
    - Add try/except statement in case a non-valid .datafile name is found.

- Makefile: included "git submodule init" and "git submodule update"
  (necessary for plugins-submodules such as ETSViz)
- PlotConfigUI:

    - Improved Text Properties tab
    - Introduced Legend Properties tab
    - Fix "show/hide legend" feature
    - Enable editing plot title and axes (text size, bold, italic)
    - Improve the interface to recognize the current text styles
    - Improved margins and overall design
    - Bugfixes and improvements concerning TablePlotView and StackedPlotView
    - Improve the strategy of accessing the correct target plot when
      opening the **Configure Plot** menu

-------------
Version 2.4.1
-------------

Released 18.5.2020

- Fix bug when .imasviz/VizgeneratedCode directory is missing
  (for generation of parser files) (IMAS-3113)
- Add new widget - IDS case browser (similar to 'imasdbs' command). At startup
  shows the available IDSs (in a form of a tree view). Browsing and double
  clicking the 'run' parameter will update the IDS parameters text boxes above.
  For searching IDS cases of other users fist an existing username must be
  set in the Username textbox and confirmed (either by pressing enter key or
  by clicking anywhere else outside the text box). The available IDS cases for
  given users will be extracted and added to the IDS case browser widget.
  Note that this widget searches for IDS cases only in 'username/public/imasdb'.

-------------
Version 2.4.0
-------------

Released: 15.5.2020

- Introduced tooltips and status bar
- Support for visualization of 2D arrays
- Improved the strategy for generating parser files to use the IDSDef.xml
  files found in $IMAS_PREFIX. This offers automatic support for any IMAS
  version (including the future releases). The path for generated parser files
  was changed to $HOME/.imasviz/VizGeneratedCode
- Fixed crash when looking into transport_solver_numerics (IMAS-2934)
- Plugins:

    - Improved plugin strategy
    - Removed ETSplugin source code and Setting ETS Viz submodule
      (where the source code is now present).
    - Plugins documentation update

-------------
Version 2.3.8
-------------

Released: 18.3.2020

- Plugins documentation update
- Major GUI and feature improvements to the ETS plugin (remains work in progress):

    - Added debug options, added in-code debug checks
    - Enabled '<<', '<', '>' and '>>' buttons
    - Display actual tmin and tmax values to labels right and left from the slider
    - Display number of time slices
    - Improved handling the widgets update on time index value change
    - Improved widgets functionality (use of the 'enter' key etc.)
    - Added status bar at the bottom of the window
    - Included  the Equilibrium IDS quantities
    - Added 'Main 0-D Parameters' and 'Main 1-D Parameters' tabs (the second one
      is not yet fully finished)

- Transition from using 'device/machine' to 'database'
- Added the missing strategy for displaying contents of the static tree items
  in the Node Documentation Widget
- Added support for DD 3.27.0
- Improved exception catching
- Fixed coordinate1/time slider bug
- Fixed default strategy on StackedPlots
- Fixed progress bar when loading shots from UDA
- Fixed issue with UDA_DISABLED flag
- Fixed some parser issues

-------------
Version 2.3.7
-------------

Released: 23.1.2020

- Added strategies for plotting data
- Added support for DD3.26.0
- Fixed regressions
- Added all parser versions
- GGD can now be ignored or not according to user preferences
- Fixed bugs in xlabels of plots
- Fixed regression after refactoring
- Fixed bug on documentation display of 0D nodes
- Fixed regression for preview plots

-------------
Version 2.3.6
-------------

Released: 12.12.2019

- Code refactoring: renaming functions and other improvements
- Tofu plugin: fixed import
- Added MDI feature for windows management
- Added comments to VIZ_API
- Prevent to overlap data with different time vectors when using the time slider
- Prevent to overlap data with different coordinates when using the coord. slider
- Bugs fixes

-------------
Version 2.3.5
-------------

Released: 18.11.2019

- Fixed issue when mixing 0D and 1D data on stacked plots
- Automatically adding sliders for plots of multiple data selection
- Fixed bug which modifies user selection order
- Improved time/coordinate1 sliders labels
- Added occurrence in labels when occurrence > 0
- Fixed bug when applying selection with occurrence > 0

-------------
Version 2.3.4
-------------

Released: 15.11.2019

- Converting exception to warning when 0D data under dynamic AOS are plotted
  along a coordinate1 dimension
- Set warning message in red in the log output
- Removed old code in comments

-------------
Version 2.3.3
-------------

Released: 13.11.2019

Released on GW as RC version (08.11.2019)

- Added logic for plotting 1D and 0D data as function of time or coordinate1D
- Added support to DD3.25.0
- Fixed bugs related to overlapped plots with available slider on time or coordinate1
- Removed unwanted print command to console output
- Fixed minor issue when checking if data plots are compatibles

-------------
Version 2.3.2
-------------

Released: 29.10.2019

Changes:

- Improvement of plugins interface making plugins integration much easier
- Code refactoring
- Still improvement on nodes colours management according to their state and their types
- Check that a shot view is opened only once
- Menu added in menu bar of shots views for plots windows management
- The list of plugins can be now displayed from right-click menu (more convenient)
- Reducing font size of documentation widget to display more text
- Added log widget on the main panel - The logging mechanism is the same that shots views, uses the same logging handler (singleton)

-------------
Version 2.3.1
-------------

Released: 25.10.2019

Changes:

- Equilibrium plugin displays prints now requirements in the log
- Equilibrium plugin raises an error if requirements are not satisfied
- Fixed IMASViz menu items of shot views management when using UDA
- Check prerequisites for using UDA
- UDA: removed MAST from available remote machines
- Available UDA remote servers can now be configured from a configuration file
- User preferences available now for colors of nodes containing data and for data selection
- Fixed bug preventing time arrays to be previewed or plotted
- Code refactoring around IMAS path handling
- Update of the README file

-------------
Version 2.3.0
-------------

Released: 18.10.2019

Changes:

- IMAS-2640: Introduced IMASViz variant of Matplotlib exporter (overwrite the
  faulty pyqtgraph default Matplotlib exporter).
- Add Makefile for generating the IDSDef_Parser.py files instead of keeping them
  in the project GIT repository.
- Improved logging messages.
- IMAS-2629: Enabled creating plots for 0D signals.
- IMAS-2651: Improvement of the time required to build the tree view.
- IMAS-2641: Added display of size for 2D signals.
- IMAS-2630: Fixed wrong units.
- Plot Configuration UI improvements:

  - Overall UI improvement
  - Replaced plot line number (marked with #) with colored plot marker.

-------------
Version 2.2.5
-------------

Released: 3.9.2019

Changes:

- Add support for IMAS versions 3.24.0
- Patches for the generation of IDSDef_XMLParser.py files.
- **Documentation Widget** fix related to 'Contents' component.
- Optimization of the display of the node/signal contents in the
  **Documentation Widget**.
- Fixed bug when clicking twice on the root node resulted in a crash
- Additional checks while plotting added (disabled mixing plots of quantities
  with different units).
- Added a new command for displaying current selection as IMAS paths.
- Added time unit label for the time slider value in plots as a function of
  coordinate1.

-------------
Version 2.2.4
-------------

Released: 1.8.2019

Changes:

- Minor code improvements and fixes.

-------------
Version 2.2.3
-------------

Released: 30.7.2019

Changes:

- Improved customization of legend labels in the plot configuration UI.
- IMAS-2475: Fixed display of multi-line strings (e.g. ids_properties.comment).

-------------
Version 2.2.2
-------------

Released: 5.7.2019

Changes:

- Add support for IMAS versions 3.23.3
- Improved data handling and checks for the signal paths and occurrences.

----------------------
Versions 2.1.0 - 2.2.1
----------------------

Released: 2.7.2019

Changes:

- Add support for IMAS versions 3.22.0, 3.23.1, 3.23.2
- Improvements for the features:
  - Export IDS,
  - 1D plotting,
  - UDA,
  - plot legend labels (in case when using UDA)
- Introduce development of standalone UI plugins (using QtDesigner) in a way
  that they can be also embedded within IMASViz (HowTo documentation included)
- Addition of SOLPS plugin (suitable for reading Edge Profiles IDSs written by
  SOLPS-ITER)
- Patch for handling Core Profiles IDS profiled_1d array
- Work done tickets:

  - IMAS-2387: Changed string on IMASviz display from 'IMAS database name' to
    'TOKAMAK'.
  - IMAS-2404: Highlight/Enable only populated IDSs in the IMAS tree.

-------------
Version 2.0.0
-------------

Released: 4.2.2019

Changes:

- **Full GUI migration from wxPython and wxmPlot to PyQt and pyqtgraph Python**
  **libraries** (including Equilibrium overview plugin)
- Basic plot feature performance improved greatly.
  Quick comparison for plotting 17 plots to a single panel using default
  plotting options:
  - wxPython IMASViz: ~13s
  - PyQt5 IMASViz:  less than 1s (more than **13x speed improvement**!)
- Improved tree view build performance (wxPython IMASViz was practically
  unable to build tree view for arrays containing 1500+ time slices)
- Superior plot export possibilities
- GUI improvements
- Database tree browser interface display improvements
- Added first 'node contents display' feature (displayed in the
  :guilabel:`Node Documentation` Widget)
- Reduced the number of separate windows, introduce docked widgets
- Introduce first GUI icons
- MultiPlot feature relabeled to TablePlotView
- SubPlot feature relabeled to StackedPlotView
- Add support for IMAS versions 3.19.0, 3.20.0, 3.21.0 and 3.21.1
- Included **documentation + manual** (~60 pages in PDF) in a form of
  reStructuredText source files for document generation (single source can be
  generated into multiple formats e.g. PDF, HMTL...)
- In-code documentation greatly improved and extended
- and more...

Short summary of files and line changes count (ignoring generated files and
scripts):

- 193 commits,
- 268 files changed,
- 13316 insertions(+),
- 10162 deletions(-)

.. Note::
   The migration to PyQt5 due to IMASViz containing a large code sets is not
   yet fully complete.
   List of known features yet to migrate to IMASViz 2.0:
   ``Add selected nodes to existing TablePlotView``, and
   ``StackedPlotView manager``.

A quick GUI comparison between the **previous** and the **new** IMASViz GUI is
shown below.

Overview of IMASViz 1.2 GUI:

.. image:: images/GUI_overview_old.png
   :align: center
   :width: 550px

Overview of IMASViz 2.0 GUI:

.. image:: images/GUI_overview_2.0.png
   :align: center
   :width: 550px

-----------
Version 1.2
-----------

Released: 24.8.2018

Changes:

- New functionality: selection command of nodes belonging to same parent AOS
  (Array of Structures)
- MultiPlot and SubPlot design improvements
- Added support for IMAS versions 3.19.0

-----------
Version 1.1
-----------

Released: 8.6.2018

Changes (since March 2017):

- Bugs fixes & performance improvement
- Code migration to Python3
- GUI improvements
- UDA support for visualizing remote shots data
- Reuse of plots layout (multiplots customization can be saved as a script file
  to be applied for any shot)
- A first plugins mechanism has been developed which allows developers to
  integrate their plugins to IMASViz
- The 'Equilibrium overview plugin' developed by Morales Jorge has been
  integrated into IMASViz
- Concerning UDA, WEST shots can be accessed if a SSH tunnel can be established
  to the remote WEST UDA server.
- Introducing MultiPlot and SubPlot features
- Add support for IMAS version 3.18.0


.. - From our first tests, SSH tunnel cannot be established from the Gateway. The issue will be analyzed during this Code Camp.
