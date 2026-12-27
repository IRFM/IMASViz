..
   Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
   and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
   CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
   The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

.. include:: ../icons.inc


.. _plotting_1d_arrays:

Plotting 1D arrays
==================

Plotting 1D arrays and plot handling are the main features and
purposes of the :guilabel:`IMASViz`.

This section describes the basics of plotting a 1D array stored in
an IDS and how to handle the existing plots.

.. _plotting_single_1d_array:

Plotting a single 1D array to a figure
-----------------------------------------

The procedure to plot 1D array is as follows:

1. Navigate through the **magnetics IDS** and search for the node containing
   **FLT_1D** data, for example **magnetics.flux_loop[0].flux.data**.
   Plottable FLT_1D nodes are colored **blue** (array length > 0).

   .. figure:: images/DTV_magnetics_IDS_contents_FLT_1D.png
     :align: center
     :scale: 80%
     :alt: FLT_1D plot

     Example of plottable FLT_1D node.

   By clicking on the node, the preview plot will be displayed in the
   :guilabel:`Preview Plot`, located in the main window. This
   feature helps to quickly check how the data, stored in the FLT_1D, looks
   when plotted on other figures.

   .. figure:: images/DTV_preview_plot.png
     :align: center
     :width: 550px
     :alt:   Preview Plot

     Preview Plot

2. Right-click on the **magnetics.flux_loop[0].flux.data (FLT_1D)** node.

3. From the pop-up menu, select the command
   :guilabel:`Plot ids.magnetics.flux_loop[0].flux.data to` |icon_plotSingle| ->
   :guilabel:`figure` |icon_Figure| -> :guilabel:`New` |icon_new|.

   .. figure:: images/DTV_popupmenu_plotting_single_plot.png
     :align: center
     :scale: 80%

     Navigating through right-click menu to plot data on a figure.

   The plot should display in a figure as shown in the image below.

   .. figure:: images/plotWidget_basic.png
     :align: center
     :width: 550px

     Basic plot figure display.


Basic plot display features
~~~~~~~~~~~~~~~~~~~~~~~~~~~

The features described below are available for any :guilabel:`plot display`. Most of them
are available in the right-click menu.

.. Note::
   Term :guilabel:`Plot Display` is used for any base subwindow for displaying
   plots. Following that the :guilabel:`Plot Figure` contains a single
   :guilabel:`Plot Display`, while :guilabel:`Table Plot View`
   and :guilabel:`Stacked Plot View` consist of multiple
   :guilabel:`Plot Displays`.

.. note::
   What a right click answers depends on which window it was asked of. On a
   :guilabel:`Plot Figure` or :guilabel:`Image` drawn by the entries described
   here, the menu starts with pyqtgraph's own -- :guilabel:`View All`,
   :guilabel:`X axis` and :guilabel:`Y axis` (whose sub-window holds the range,
   the Auto/Manual choice, :guilabel:`Invert Axis`, :guilabel:`Mouse Enabled`
   and the axis link) and :guilabel:`Mouse Mode` -- and the scene adds one line,
   :guilabel:`Export...`. A :guilabel:`Plot Figure` adds the four IMASViz lines
   named below -- :guilabel:`Show/Hide error bars`,
   :guilabel:`Show error bars (with slicing)`,
   :guilabel:`Show/Hide confidence bands` and :guilabel:`Configure Plot` --
   a :guilabel:`Remove curve` sub-menu, which lists each curve of the
   figure by the name its legend gives it, so one curve can be taken off
   without touching the others (see :ref:`removing_a_curve`) -- and a
   :guilabel:`Transform curve` sub-menu, which scales, shifts or
   normalises one curve, or every curve at once (see
   :ref:`transforming_a_curve`) -- and a :guilabel:`Rename curve`
   sub-menu, which gives a curve a name of its own (see
   :ref:`renaming_a_curve`) --
   because the figure that drew the curve is the one holding it -- and two
   **sub-menus**, :guilabel:`Événements` and :guilabel:`Spectre`, which answer a
   question about the curve on screen rather than about the window that holds it
   (:ref:`physical_bricks`). An
   :guilabel:`Image` figure answers pyqtgraph's lines only: it draws no trace, and
   what says how a picture is read is its colour scale, which belongs to the
   picture. The same :guilabel:`Configure Plot` line is answered one panel at a
   time on a :guilabel:`Table Plot View` and a :guilabel:`Stacked Plot View` --
   which covers the windows the :ref:`Profiles plugin <plugins>` opens, since a page
   of that panel is a table of these. The menu that
   carried these entries on the old figure window was deleted with that window,
   and the frames drawn today answer the error-bar lines themselves. Two of the
   sections below describe lines that menu carried: :guilabel:`Auto Range` is
   not a line of its own on these frames -- it is the Auto/Manual pair in the
   axis sub-window, and :guilabel:`View All` applies it -- and no frame offers
   grid or log-scale choices from a right click. (A log axis is reachable from
   :ref:`agentics`: ``configure_axes(operation="log")`` names the axis and
   turns one around, and
   refuses where the values cross zero.)

.. figure:: images/plotDisplay_popupmenu.png
  :align: center
  :width: 450px

  Window right-click menu of a plot.

.. Disable/Enable Mouse
.. ^^^^^^^^^^^^^^^^^^^^

.. Allows enabling or disabling mouse.
.. This feature can ticked on/off on bottom left corner

View All
^^^^^^^^

Zoom to view whole plot area.

   .. figure:: images/plotDisplay_popupmenu_viewAll.png
     :align: center
     :scale: 75%

     :guilabel:`View All` feature in the right-click menu.

Auto Range
^^^^^^^^^^

Similar to :guilabel:`View All` feature with the difference that it shows
plot area between values ``X_min`` -> ``X_max`` and ``Y_min`` -> ``Y_max``,
without additional "plot margins" on the sides.

   .. figure:: images/plotDisplay_popupmenu_autoRange.png
     :align: center
     :scale: 75%

     :guilabel:`Auto Range` feature in the right-click menu.

Left Mouse Button Mode Change
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Change between :guilabel:`Pan Mode` (move plot around) and
:guilabel:`Area Zoom Mode` (choose selectable area to zoom into).

   .. figure:: images/plotDisplay_popupmenu_mouseMode.png
     :align: center
     :scale: 75%

     :guilabel:`Mouse Mode` feature in the right-click menu.

   .. figure:: images/plotDisplay_area_zoom.png
     :align: center
     :width: 300px

     :guilabel:`Area Zoom` example: Marking zoom area using.


   .. figure:: images/plotDisplay_area_zoom_result.png
     :align: center
     :width: 300px

     :guilabel:`Area Zoom` example: Result.

Axis options
^^^^^^^^^^^^

X and Y axis range, inverse, mouse enable/disable options and more.

   .. figure:: images/plotDisplay_popupmenu_axisOptions.png
     :align: center
     :scale: 75%

     :guilabel:`Axis Options` feature in the right-click menu.

Curve colours
^^^^^^^^^^^^^

Every trace a :guilabel:`Plot Figure` draws is given a colour of its own, taken
in the order the traces were laid down: the first quantity plotted takes the
first colour, the quantity added to that figure next takes the second, and so
on. This is what makes the comparison the window exists for possible, whichever
entry drew the trace -- :ref:`a plot added to an existing figure
<add_plot_to_existing_figure>`, or :ref:`a selection plotted to one figure
<plotting_a_selection_to_figure>`, where every selected quantity shares the
same figure. A figure holding more traces than the palette holds colours
(**8**) starts over from its first colour.

   .. note::
      When one quantity is drawn as several traces, each takes its colour and
      its own legend label, spelled ``path[row index]`` -- the path alone would
      name two different traces identically. And the ``path`` of a trace taken
      from an array of structures names the **element** it came from,
      ``magnetics.flux_loop[3].flux.data`` and not ``flux_loop[i]`` -- see
      :ref:`element_or_tensor`.

Two things are left out of that palette, on purpose. The confidence bands of
section :ref:`Displaying error bars and/or confidence bands
<plotting_error_bars_and_confidence_bands>` keep their own red hatched fill and
grey borders: a band belongs to a curve, it is not one. And an :guilabel:`Image`
figure draws pictures, not traces -- one colour scale already answers for all of
them, and there is no trace there to tell apart.

Plot Configuration and Customization
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Setting color and line properties of plots shown in the Plot Display.

   .. figure:: images/plotDisplay_popupmenu_configurePlot.png
     :align: center
     :scale: 75%

     :guilabel:`Configure Plot` feature in the right-click menu.

Each plot can be customized. By selecting this feature a separate GUI window
will open, listing the curves of the plot whose menu was used and the properties
that can be changed on each of them by hand. On a :guilabel:`Plot Figure` that
window lists every trace the figure draws; on a :guilabel:`Table Plot View` or a
:guilabel:`Stacked Plot View`, it lists the traces of the one panel whose menu was
used -- styling a panel changes that panel and no neighbour.

   .. figure:: images/plotDisplay_configurePlot_window.png
     :align: center

     :guilabel:`Configure Plot` GUI.

   .. figure:: images/plot_configuration_example.png
     :align: center

     Plot configuration example for single plot.

The window answers three questions, in three sections: the properties of each
drawn curve -- colour, line style and thickness, symbol, symbol size and the two
symbol colours; the text of the plot and of the axes it draws a label for, with
bold, italic and size; and, for a window that lays several plots out in one
layout, the margins around them -- a :guilabel:`Plot Figure` has one plot above
its own controls, so it answers no margins section. Each change is applied to the
plot as it is made. :guilabel:`Cancel` puts back what the window found when it
opened, and :guilabel:`OK` leaves the changes in place.

A curve drawn without a symbol offers :guilabel:`None` in its symbol list, which
is how a symbol already drawn is taken back off. The error bars and confidence
bands of section :ref:`plotting_error_bars_and_confidence_bands` are not listed
as curves to style: they belong to a curve, and are turned on and off from the
right-click menu.

What was changed by hand is kept by a saved session (see
:ref:`save_load_session`) and nothing else is: the colour the figure
gave a trace on its own is chosen again the next time the case is drawn, which is
what keeps two traces of a new figure legible side by side.

Plot options
^^^^^^^^^^^^

Enable/Disable grid, log scale and more.

   .. figure:: images/plotDisplay_popupmenu_plotOptions.png
     :align: center
     :scale: 75%

     :guilabel:`Plot Options` feature in the right-click menu.

Export feature
^^^^^^^^^^^^^^

The :guilabel:`Plot Display` scene can be exported to:
   - image file (PNG, JPG, ...). A total of **16** image formats are supported.
   - scalable vector graphics (SVG) file
   - matplotlib window
   - CSV file
   - HDF5 file

   .. figure:: images/plotDisplay_popupmenu_export.png
     :align: center
     :scale: 75%

     :guilabel:`Export` feature in the right-click menu.

   .. figure:: images/plotDisplay_export_window.png
     :align: center
     :scale: 75%

     Export GUI window.

   .. figure:: images/plotDisplay_export_matplotlib.png
     :align: center
     :width: 550px

     Comparison of IMASViz :guilabel:`Plot Figure` and
     :guilabel:`matplotlib window`

.. _add_plot_to_existing_figure:

Adding a plot to existing figure
--------------------------------

The procedure of adding a plot to an already existing figure is as follows:

1. From the previous navigation tree, navigate to the wanted node, for example
   **ids.magnetics.flux_loop[16].flux.data**

2. Right-click on the node.

3. From the pop-up menu, navigate and select
   :guilabel:`Plot <node name> to` |icon_plotSingle| ->
   :guilabel:`Figure` |icon_Figure| -> :guilabel:`Plot1`

   .. figure:: images/DTV_popupmenu_plot_to_existing_figure.png
     :align: center
     :scale: 75%

     Plotting to existing figure.

The plot will be added to the selected existing plot as shown in the image
below.

   .. figure:: images/DTV_popupmenu_plot_to_existing_figure_result.png
     :align: center
     :width: 550px

     Plotting to existing figure - result.

.. Note:: A plot figure has **one** abscissa: the axis its first curve was read
          along, and the label under it says which. Every quantity added to that
          figure is read along the same axis, so its curves are comparable point by
          point — and the quantities offered in that submenu are the ones that can
          be read along it. A quantity that cannot be read along it is not offered;
          asked for by another route, it is refused in the log panel of that shot,
          naming both the axis of the figure and the axis that quantity runs along.
          The same clock counts as one axis whichever way the IDS writes it: an IDS
          with a homogeneous time base keeps it in the IDS **time** node, an
          inhomogeneous one spells it under the array that carries the quantity
          (``time_slice(itime).time``); the two are one abscissa, and a history of
          one can be joined by a history of the other.


Comparing plots between two IDS databases
-----------------------------------------

:guilabel:`IMASViz` allows comparing of FLT_1D arrays between two different
IDS URIs. The procedure is very similar to the one
presented in the section :ref:`add_plot_to_existing_figure`:

1. Open another IMAS database, same as shown in section :ref:`loading_IDS`.
   In this manual this will be demonstrated using IDS with :guilabel:`shot`
   **52682** and :guilabel:`run` **0** parameters.

   +-------------------------+-----+
   | **Manual IDS case**           |
   +--------------------+----------+
   | parameters         | values   |
   +--------------------+----------+
   | User name          | g2penkod |
   +--------------------+----------+
   | IMAS database name | viztest  |
   +--------------------+----------+
   | Shot number        | 52682    |
   +--------------------+----------+
   | Run number         | 0        |
   +--------------------+----------+


2. Load **occurrence 0** of **magnetics** IDS

3. Navigate through the IDS search for the wanted node, for example
   **ids.magnetics.flux_loop[0].flux.data**.

4. Right-click on the node.

5. From the pop-up menu, navigate and select
   :guilabel:`Plot <node name> to` |icon_plotSingle| ->
   :guilabel:`Figure` |icon_Figure| -> :guilabel:`Plot1`

The plot will be added to the existing plot as shown in the image below.

   .. figure:: images/DTV2_popupmenu_plot_to_existing_figure_result.png
     :align: center
     :width: 550px

     Plotting from other IDS to existing figure - result.

.. _plotting_a_selection_to_figure:

Plotting a selection of 1D arrays to figure
-------------------------------------------

The procedure of 1D arrays selection and plotting to a figure is as
follows:

1. In main tree view window set a selection of nodes holding 1D arrays.

   .. note::
      How to create a selection of arrays is described in section
      :ref:`signal_node_selection`.

2. When finished with node selection, either:
   - right-click on any FLT_1D node, or
   - click :guilabel:`Node Selection` menu on menubar of the main tree view
   window.

3. From the pop-up menu, navigate and select
   :guilabel:`Plot selected nodes to` |icon_plotMultiple| ->
   :guilabel:`Figure` |icon_Figure| -> :guilabel:`New` |icon_new|->
   :guilabel:`This IMAS database` |icon_thisDTV|.

   .. Note::
      The same procedure applies plotting the selection to an existing figure.

   .. figure:: images/DTV_popupmenu_plot_selected_nodes_to_figure_thisDTV.png
     :align: center
     :scale: 75%

     Plotting selection to a new figure using selection from the currently
     opened IDS database.

   .. figure:: images/DTV_plot_selected_nodes_to_figure_thisDTV_result.png
     :align: center
     :width: 550px

     Example of plot figure, created by plotting data from node selection.

.. _element_or_tensor:

One element of an array, or the array itself
--------------------------------------------

The shot view shows the **elements** of an array: right-clicking
**magnetics.flux_loop[3].flux.data** asks for one of the **17** things that array
holds, not for the array. IMASViz answers that in two ways, and they are not the
same picture:

* an **element** — every plot entry of the tree. The arrays the node stands on are
  fixed at the element the node names, and that element is written where the user
  can read it: the legend says **flux_loop[3]**, not **flux_loop[i]**. Nothing on
  the figure offers to move those indices, because moving one would answer a
  different quantity than the one asked for. What the tree does *not* fix is the
  leaf's own coordinate -- the index inside **flux.data** -- and that keeps a
  control of its own. An index the caller **names** for that coordinate, as the
  ``indices`` of an agentic ask does (:ref:`agentics`), is fixed the same way as
  the arrays: no control, because a slider under a value the ask has just fixed
  only invites moving it, and the value ends the legend instead --
  ``...profiles_1d.pressure (psi=30)``. One rule covers both spellings: the
  label says the index that nothing on the figure carries on a control of its
  own.

  When a figure mixes quantities from two or more cases -- two shots, say --
  each legend is prefixed with the short label of the case its curve came
  from, ``west 54924.0 — magnetics...``, so two curves of the same path
  from different shots are two legends and not one name twice. A figure
  drawn from a single case spells no case in its legends. The same rule
  prefixes the title of each panel of a Table Plot View and a Stacked
  Plot View. The window title still names every case the figure serves.
* the **tensor** — :guilabel:`Explore this tensor along <axis>`, in the pop-up
  menu itself, just under the two entries that draw a single curve
  (:guilabel:`Plot as function of time`, and :guilabel:`Plot as function of psi`
  for a quantity that has a coordinate of its own) and above the
  :guilabel:`Plot <node> to` submenu. Those entries answer one question about the
  quantity — run along time, run along its own coordinate, or walk the arrays that
  hold it — and none of them needs a window picked, so they sit side by side; the
  submenu below them is the one that says *which window*. One figure where every
  axis the curve leaves out gets a slider, so the elements of that array can be
  walked one after the other. The figure opens on the element the tree was
  standing on, not on the first one.

  There is **one such heading per abscissa** — :guilabel:`Explore this tensor
  along time axis` for the history, :guilabel:`Explore this tensor along psi` for
  the profile — because which arrays are left out of the curve depends on the axis
  it runs along. A quantity held only by the dynamic array has nothing left to
  explore along time: that array *is* the curve, and it gets the second heading
  only. Drawn along ``psi`` instead, the same quantity leaves **time_slice** out,
  and that is the slider it earns there. Each heading opens the figure it names:
  the abscissa travels with the line that was clicked, so *New* under
  :guilabel:`along psi` cannot open a window running along the clock.

  The entry is a sub-menu, because a tensor is not tied to a new window.
  :guilabel:`New` opens a figure of its own; every open figure drawn along that
  abscissa is offered under its key, and the tensor is drawn there instead. No
  figure is refused for the arrays it already walks: a slider drives the curves
  of the array it names only, so a tensor of another array takes its own slider
  beside the ones the figure holds.

Superposing tensors, and adding an element to one
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

A figure of curves grows a band of sliders for every array of structures its
tensors walk, and a slider moves only the curves of the array it names. What
may be added to a figure follows from that -- the gate the menu asks is what
the figure *draws*, and that is its abscissa:

+-------------------------+-------------------------------------------------------------+
| added to the figure     | asked                                                       |
+=========================+=============================================================+
| an **element** (any     | its abscissa only — each element pins the arrays the tree   |
| plot entry) to an       | stands on and writes them in its legend, so two elements of |
| ordinary figure         | different arrays can be compared on one abscissa            |
+-------------------------+-------------------------------------------------------------+
| a **tensor** to an      | its abscissa — a figure with no sliders yet adopts the      |
| ordinary figure         | arrays the tensor brings, which is what opens its band      |
+-------------------------+-------------------------------------------------------------+
| a **tensor** to a       | its abscissa — and it keeps the arrays it walks with its    |
| tensor figure           | **own slider** beside the ones the figure already holds,    |
|                         | so each family of elements keeps walking on its own         |
+-------------------------+-------------------------------------------------------------+
| an **element** to a     | the figure's abscissa — and the element is then frozen on   |
| tensor figure           | **all** the arrays it stands on: neither the array sliders  |
|                         | nor its own coordinate moves it, and its legend spells the  |
|                         | whole index set                                             |
+-------------------------+-------------------------------------------------------------+

That last row is what makes the two representations comparable in one window: the
tensor walks, the element the user asked for stays where it was, and the legend
says which is which.

:guilabel:`Keep this curve`, under the sliders, freezes the curve that is live at
the indices it stands on; the sliders then carry on with a new curve, and the
frozen one stays. Unchecking it takes the frozen curve back out. That is how a
family of elements -- **flux_loop[0]**, **flux_loop[5]**, **flux_loop[12]** -- is
laid on one figure to be compared.

A slider costs a line of the window, so the sliders of a figure of curves are
folded behind one summary line, **flux_loop 5 / 16**, with a
:guilabel:`More` / :guilabel:`Fewer` button to open them. A folded band still
answers: it is hidden, not dismantled. An :guilabel:`Image` figure and a
:guilabel:`Table Plot View` panel keep theirs open -- there, the rows are the only
place saying which slice the colours and the numbers stand for (see
:ref:`plotting_2d_arrays`).

A quantity of two axes to draw at once belongs on an :guilabel:`Image` figure, and
an image window does not explore its tensor: the axis an exploration would move is
the one the pictures are already spread over. Such a request is named in the log
panel of the shot view and costs no window.

Plotting 1D array as a function of coordinate1 along the time axis
------------------------------------------------------------------

One of the IMASViz features is to plot data along coordinate1 specified
in the IMAS Data Dictionary.
This is allowed for IDS nodes, located within **time_slice[:]** structure, and it
is what the entry :guilabel:`Plot as function of psi` does -- the entry takes the
name of the coordinate the dictionary declares for that quantity, and sits in the
pop-up menu just under :guilabel:`Plot as function of time`. An entry that names
no abscissa runs along the clock, so the reading described here is the one that
entry asks for.

The curve answers the time slice the node names: right-clicking
**equilibrium.time_slice[0].profiles_1d.phi** draws slice **0**, and the legend
says so. The other slices are reached through :guilabel:`Explore this tensor
along psi` — the entry names the axis that figure runs along — which puts a
slider on **time_slice** (:ref:`element_or_tensor` above).

The procedure to plot such 1D array is quite identical as in section
:ref:`plotting_single_1d_array`. The procedure is described and demonstrated
on **equilibrium.time_slice[0].profiles_1d.phi** (Torodial Flux) array.

1. Navigate through the **equilibrium IDS** and search for the time slice node
   containing
   **FLT_1D** data, for example **equilibrium.time_slice[0].profiles_1d.phi**.

   .. figure:: images/DTV_plot_as_a_function_of_coordinate1.png
     :align: center
     :scale: 80%

     Example of plottable FLT_1D time slice node.

2. Right-click on the **equilibrium.time_slice[0].profiles_1d.phi (FLT_1D)**
   node.

3. From the pop-up menu, select the command
   :guilabel:`Plot as function of psi` |icon_plotSingle|.

   .. figure:: images/DTV_popupmenu_plotting_as_a_function_of_coordinate1.png
     :align: center
     :scale: 80%

     Navigating through right-click menu to plot data to plot figure.

   The plot should display in plot figure as shown in the image below.
   Note that **coordinate1 = ids.equilibrium.time_slice[0].profiles_1d.psi**
   for this FLT_1D data array.

   .. figure:: images/plotWidget_function_of_coordinate1.png
     :align: center
     :width: 550px

     Time slice plot figure display. The data are represented as a function of
     coordinate1 (**ids.equilibrium.time_slice[0].profiles_1d.psi**) for the
     first **phi** time slice
     (**ids.equilibrium.time_slice[0].profiles_1d.phi**).

   The slice drawn is the one the node names. To walk the time axis, ask
   :guilabel:`Explore this tensor along psi`: it puts a slider on **time_slice**,
   starting at the slice that was clicked, and the plot changes with it
   (:ref:`element_or_tensor`).

   .. figure:: images/plotWidget_function_of_coordinate1_2.png
     :align: center
     :width: 550px

     Time slice plot figure display for
     **ids.equilibrium.time_slice[48].profiles_1d.phi**. The data are
     represented as a function of coordinate1
     (**ids.equilibrium.time_slice[48].profiles_1d.psi**).

.. Note:: Adding a plot (presented in :ref:`add_plot_to_existing_figure`) to such
          an existing figure adds a curve of its own, read at the element the tree
          was standing on and labelled with it. The slices of one quantity are
          shared by the curves that sample on them; the element an array of
          structures stands on is not shared, and a curve added later does not
          move an earlier one.

Plotting 1D arrays at given coordinate1 index as a function of the time
-----------------------------------------------------------------------

One of the IMASViz features is to plot data as a function of time for a given
coordinate1 index which can be set using a slider. This is allowed for IDS nodes,
located within **time_slice[:]** structure, and it is already set as a
default plotting feature for such arrays.

The procedure is described and demonstrated
on **equilibrium.time_slice[0].profiles_1d.f** (Torodial Flux) array.

1. Navigate through the **equilibrium IDS** and search for the time slice node
   containing
   **FLT_1D** data, for example **equilibrium.time_slice[0].profiles_1d.f**.

   .. figure:: images/DTV_plot_as_a_function_of_coordinate1.png
     :align: center
     :scale: 80%

     Example of plottable FLT_1D time slice node.

2. Right-click on the **equilibrium.time_slice[0].profiles_1d.f (FLT_1D)**
   node.

3. From the pop-up menu, select the command
   :guilabel:`Plot as function of time` |icon_plotSingle|.

   :guilabel:`Plot as function of psi` sits just under it and draws the profile of
   that same slice instead — one entry per abscissa the quantity has, each naming
   the one it runs against.

   .. figure:: images/DTV_popupmenu_plotting_as_a_function_of_time.png
     :align: center
     :scale: 80%

     Navigating through right-click menu to plot data to plot figure.

   The plot should display in plot figure as shown in the image below.
   Note that Y-axis values are an array of
   **equilibrium.time_slice[:].profiles_1d.f[0]** values through all time slices
   (marked by **[:]**) and X-axis values are time values found in
   **equilibrium.time**.

   .. figure:: images/plotWidget_function_of_time_1.png
     :align: center
     :width: 550px

     Plot as a function of time. Y-axis values are an array of
     **equilibrium.time_slice[:].profiles_1d.f[0]** values through all time
     slices (marked by **[:]**) and X-axis values are time values found in
     **equilibrium.time**.

   The coordinate1 slider allows you to move along the array index and the plot
   will change accordingly. That slider belongs to the quantity itself: the tree
   does not fix an index inside **profiles_1d.f**, and the curve follows it. The
   time slices are not fixed either — the curve runs along them, which is what
   the abscissa is: asking :guilabel:`Explore this tensor along time axis` for
   such a node would leave no array under a slider, so the entry is not offered
   for it. The slices are walked by the abscissa here, and by a slider on the
   figure drawn along **psi** (:ref:`element_or_tensor`).

   .. figure:: images/plotWidget_function_of_time_2.png
     :align: center
     :width: 550px

     Plot as a function of time. Y-axis values are an array of
     **equilibrium.time_slice[:].profiles_1d.f[23]** values through all time
     slices (marked by **[:]**) and X-axis values are time values found in
     **equilibrium.time** node (array of FLT_1D values).

.. Note:: Adding a plot (presented in :ref:`add_plot_to_existing_figure`) to such
          an existing figure adds a curve of its own, and the coordinate1 slider
          moves the curves that sample on that coordinate. On a figure built by
          :guilabel:`Explore this tensor along <axis>`, :guilabel:`Keep this
          curve` freezes the live curve at the indices it stands on before the
          sliders go on to another element, so the elements of one array can be
          compared at once — and an element added to such a figure stays at its
          own element while the sliders walk (:ref:`element_or_tensor`).

.. _multiplot_features:

Plotting 1D arrays as a function of the '1..N' coordinate
---------------------------------------------------------
Any 1D array can be plotted against the values of its indices (the so-called '1..N' coordinate).

As an example, the procedure is described below for the **magnetics.flux_loop[0].flux.data (FLT_1D)** node:

1. Load the 'magnetics' IDS from an existing URI.

2. Right-click on the **magnetics.flux_loop[0].flux.data (FLT_1D)** node.

3. Select 'Set coordinate1 of magnetics flux_loop[0].flux.data to' from the popup menu.

   .. figure:: images/set_coordinate1.png
     :align: center
     :width: 550px

4. Select the '1..N' coordinate. The preview should be updated, plotting now the node against the '1..N' coordinate.

.. Note:: After this change, all subsequent plots will be performed along the '1..N' coordinate. To restore the
          defaut value of coordinate1, step 3 should be repeated by selecting 'flux_loop(i1).flux.time'. 



.. _plotting_error_bars_and_confidence_bands:

Displaying error bars and/or confidence bands
---------------------------------------------
If data for fields error_upper and/or error_lower are available, errors bars and
confidence bars can be displayed.
Right clicking on a plot figure will display a popup menu as shown in
the image below.

.. note::
   The three lines below are answered by a :guilabel:`Plot Figure` -- the window
   that drew the curve is the one asked. They are **not** offered on an
   :guilabel:`Image` figure, on a MultiPlot display, or on a panel of one: an error
   bar or a band is read off a curve, and it lives in the frame that drew that
   curve. A :ref:`Profiles plugin <plugins>` window therefore answers
   :guilabel:`Configure Plot` on a panel and no error-bar line; the curve those
   bars belong to is the one :guilabel:`Draw the selected quantities` opens when
   that quantity alone is chosen. The
   image below shows the three lines beside pyqtgraph's own, as a window that drew
   a curve answers them; the :guilabel:`Auto Range` line it also carries belonged
   to that window's view box, and on the frames drawn today the equivalent is the
   Auto/Manual pair in the axis sub-window.

  .. figure:: images/plot_menu_error_bars.png
     :align: center
     :width: 550px

'Show/Hide error bars' displays error bars for each data point while
'Show error bars (with slicing)' diplays error bars every N data points
where N is a value asked to the user.

'Show/Hide confidence bands' displays confidence bands as shown in
the image below.

.. _removing_a_curve:

Taking a curve off a figure
~~~~~~~~~~~~~~~~~~~~~~~~~~~

The :guilabel:`Remove curve` sub-menu of the right-click menu lists each
curve of the figure by the name its legend gives it. Choosing one takes
that curve -- and its legend entry, its error bars and its confidence
band -- off the figure, leaving the other curves, their sliders and the
window itself untouched; the window stays open even when its last curve
goes, ready for the next quantity. :guilabel:`Remove all curves` takes
them all off at once. A curve taken off this way is also forgotten by
the figure's bookkeeping, so a session saved afterwards does not bring
it back on a restore. Curves drawn from explicit values (``plot`` with
``mode="values"``) are not listed: the sub-menu answers for the
quantities of the case only.

  .. figure:: images/confidence_bands.png
     :align: center
     :width: 550px

A bar is an **extent** over the curve it belongs to, so it wears whatever scale
that curve was given. A curve multiplied, shifted or divided by
``transform_curve`` keeps its uncertainty at the same scale -- the reference of a
normalisation divides the error as it divides the value -- and taking the
transform off takes it off the bars and the band with it. An offset costs the two
extents nothing, because adding to a value adds to neither side of its error, and
a factor under zero leaves each side on its own side of the curve.
 

.. _transforming_a_curve:

Dressing the values of a curve
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The :guilabel:`Transform curve` sub-menu of the right-click menu dresses
the values a curve displays: :guilabel:`Scale...` multiplies them by a
factor, :guilabel:`Shift...` adds an offset, and :guilabel:`Normalize...`
divides them by a reference of their own -- the largest sample, the first
sample, or the mean, as the dialogue asks. Each operation is offered for
every curve of the figure at once (:guilabel:`All curves`) or for one curve,
named by the name its legend gives it, and each composes on the transform
the curve already carries: scaling a curve that was shifted scales the
shift too, and a normalisation divides by the reference of the values as
they stand. A reference that is zero or not a number is refused, and the
dialogue stays open for another ask.

A transform is a property of the window, not of the quantity: it is kept
beside the values the figure read, so moving a slider or re-reading the
curve brings the new values under the same factor, and a session saves it
with the window and puts it back on restore.

Under the figure, a strip lists the curves a hand has dressed. Each row
carries the factor and the offset of the curve's transform as fields of
their own -- :guilabel:`× 2` with an offset of :guilabel:`0`, say -- and
either number can be edited where it stands: type a new value and press
Enter (or leave the field), and the curve is redrawn with the other number
kept as it stands. A factor of zero is refused, and the field is put back
to the value it was edited from. The strip appears as soon as one curve
is transformed, and disappears when none is. Each row carries its own
:guilabel:`Reset`, and the header carries a :guilabel:`Reset all`; the
strip can also be folded to its header alone. Taking a transform off puts
the values back exactly as the last read left them.

The same sub-menu and strip are answered one panel at a time on a
:guilabel:`Table Plot View` and a :guilabel:`Stacked Plot View`.

.. _renaming_a_curve:

Naming a curve
~~~~~~~~~~~~~~

The :guilabel:`Rename curve` sub-menu of the right-click menu gives a
curve a name of its own. Each curve is listed by the name its legend
currently gives it, and choosing one opens a dialogue prefilled with
that name. The new name replaces the whole legend -- the path, the array
indices, the case prefix and the time at a time-based array all go -- so
a figure of two probes from two cases can be read as ``Probe A`` and
``Probe B`` rather than as two paths. A blank name is refused, and the
dialogue stays open for another ask.

The name is kept on the curve, so moving a slider or re-reading the
curve spells the name again rather than the derived label, and a session
saves it with the window and puts it back on restore. A renamed curve
offers :guilabel:`Restore original name` in its sub-menu, which puts the
derived label back. The same sub-menu is answered one panel at a time on
a :guilabel:`Table Plot View` and a :guilabel:`Stacked Plot View`.

MultiPlot features
------------------

IMASViz provides few features that allow plotting a selection of 1D data
to different plot figure templates (view).

Currently there are two views available:
   - :guilabel:`Table Plot View` and
   - :guilabel:`Stacked Plot View`.

Each of those Plot Views displays interactive menu for interaction features.

.. Note::
   In the old IMASViz, the :guilabel:`Table Plot View` is known as
   :guilabel:`MultiPlot` and the :guilabel:`Stacked Plot View` is known as
   :guilabel:`SubPlot`. The decision to rename those features was made due to
   the previous names not properly describing the feature itself and both of
   those features being a form of 'MultiPlot' - a window consisting of multiple
   plot displays.

.. _TPV:

Table Plot View
~~~~~~~~~~~~~~~

:guilabel:`Table Plot View` allows the user to create a multiplot window by
plotting every array from selection to its own plot display.
The plots are arranged to resemble a table layout as shown in the figure
below. The number of columns follows the number of panels: one panel gets a
row of its own, up to four panels share two columns, and more than four are
laid out in three columns.

That width is the :guilabel:`Table Plot View`'s own, decided by how many panels
it holds, and every panel gets a cell of its own: a panel is never laid on top of
another, and no cell is left empty before the last panel. So a selection of
fifteen quantities comes out as five rows of three, and a sixteenth quantity
starts a sixth row holding it alone.

.. figure:: images/TablePlotView_example.png
    :align: center
    :scale: 50%

    MultiPlot - :guilabel:`Table Plot View` Example.

Each panel holds one quantity of the selection. A panel is read on the axes
that quantity sits on and is labelled from that reading, so a selection mixing
quantities on different coordinates gives one labelled panel each rather than
one abscissa label for the whole window. Every panel carries a named control for
each axis its reading had to fix: the control says which element of that axis the
panel answers for, and moving it re-reads that panel alone.

Those words spell the **element**, in the title over the panel and in the name of
the curve under it: a panel taken from the fourth element of **flux_loop** is
titled **magnetics.flux_loop[3].flux.data**, never **flux_loop[i]**. A page of
panels is read by those words -- two panels of one array carry the same array
name, and the index is the only thing saying which element each holds (see
:ref:`element_or_tensor`). For an element of a time-based array, the curve name
adds when it was taken: ``...profiles_1d.pressure (t = 32.1337 s)`` -- the panel's
row says the slice number, never its instant. And the words move with the
control: re-read the panel on another element and its title and its legend are
rewritten, so a page never names an element it no longer holds. The one array
that keeps its letter is the one the curve itself runs along -- drawn along
**time**, a curve *is* every element of **time_slice**, and a single index would
mislabel all of them.

Creating New View
^^^^^^^^^^^^^^^^^

To create a new :guilabel:`Table Plot View`, follow the following steps:

1. Create a selection of data nodes, as described in section
   :ref:`plotting_a_selection_to_figure`.

2. When finished with node selection, either:
      - right-click on any **FLT_1D** node or
      - click :guilabel:`Node Selection` menu on menubar of the main tree view
        window.

3. From the pop-up menu, navigate and select
   :guilabel:`Plot selected nodes to` |icon_plotMultiple| ->
   :guilabel:`TablePlotView` |icon_TablePlotView| -> :guilabel:`New (default axis)` |icon_new|->
   :guilabel:`This IMAS Database` |icon_thisDTV| or
   :guilabel:`All IMAS Databases` |icon_allDTV|.

   or

   :guilabel:`Plot selected nodes to` |icon_plotMultiple| ->
   :guilabel:`TablePlotView` |icon_TablePlotView| -> :guilabel:`New ('TIME' axis)` |icon_new|->
   :guilabel:`This IMAS Database` |icon_thisDTV| or
   :guilabel:`All IMAS Databases` |icon_allDTV|.

   When the selection contains 1D nodes located in dynamic AOS, 'TIME' plots
   these nodes along the time axis and fixes their coordinate -- which element is
   fixed is named on the panel and can be moved there. The default strategy plots
   1D data in dynamic AOS along the coordinate axis and fixes the time slice,
   again named and movable on the panel. A node with no time base is read the
   same way by both entries.

   .. figure:: images/DTV_plot_selected_nodes_to_TPV_thisDTV2.png
     :align: center
     :scale: 75%

     Plotting selection to a new figure using selection from the currently
     opened IDS database.

   The :guilabel:`Table Plot View` window will then be created and shown.

.. note::
   A quantity that needs two axes to be drawn at once -- a 2D array read along
   its two coordinates -- is not drawn in a :guilabel:`Table Plot View`: a panel
   holds one curve, and a picture needs a colour scale and controls of its own.
   Such a quantity is named in the log panel of the shot view, saying what was
   refused and why, and the rest of the selection is drawn. To see it as a
   picture, select only that node and use :guilabel:`Figure` (see
   :ref:`plotting_2d_arrays`).

.. note::
   Each panel is drawn from the data, and each one answers the same
   :guilabel:`Configure Plot` line every window that draws curves answers:
   the right click is asked of a panel,
   and the window it opens lists that panel's traces and labels -- the curves of a
   neighbour are untouched. What else can be changed is what the panel answers
   for, through the controls it carries.

.. note::
   Scrolling down the :guilabel:`Table Plot View` window using the middle mouse
   button is disabled as the same button is used to interact with the plot
   display (zoom in and out). Scrolling can be done by clicking the scroll bar
   on the right and dragging it up and down.

.. _save_multiplot_configuration:

Save MultiPlot Configuration
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

MultiPlot configuration (currently available only for
:guilabel:`Table Plot View` feature) allows the user to save the MultiPlot
session and load it later.

To create MultiPlot configuration, follow the next steps:

1. Create a selection of nodes, as described in section
   :ref:`plotting_a_selection_to_figure`.

2. Create a :guilabel:`Table Plot View`, as described in :ref:`TPV`.

3. Press the **Save Plot Configuration** button at the top of the
   :guilabel:`Table Plot View` window.

   .. figure:: images/SavePlotConfiguration_dialog.png
     :align: center
     :scale: 75%

     Save Plot Configuration Dialog Window.

4. Type configuration name in the text area.

5. Press **OK**.

.. Note::
   The configurations files are saved to :file:`$HOME/.imasviz` folder.

.. _apply_multiplot_configuration:

Applying MultiPlot configuration to other IMAS database
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

To apply MultiPlot configuration to any IMAS database, follow the next steps:

1. Open IMAS database.

   .. See also::
      How to open IMAS database is described in :ref:`loading_IDS`.

2. In Main Tree View Window menu navigate to **Actions** ->
   **Apply Configuration**. In the shown window switch to
   :guilabel:`Apply Plot Configuration` tab.

   .. figure:: images/ApplyPlotConfiguration_window.png
     :align: center
     :scale: 75%

     Apply Plot Configuration GUI Window.

3. Select the configuration from the list.

4. Press **Apply selection and plot selected data**.

   The :guilabel:`Table Plot View` will be created using the data stored in the
   configuration file.

.. Note::
   A configuration file holds three things: which quantities were plotted, where
   each panel sat in the table, and along which abscissa the window was drawn.
   All three are put back: the quantities are selected again in the database that
   is open and their panels are laid where they were -- in the same cells, which
   are the cells the saved window showed. A file that leaves a panel's place out
   -- one written by a release that did not record it, or naming a cell another
   panel already claims -- puts that panel in the first cell left free rather
   than laying it on top of another. How the panels *looked*
   (pen, symbols, axis ranges) is not in a file written by this release, because
   the panels are drawn from the data. A configuration written by an older
   release does hold that styling; the log panel of the shot view then says so and
   how many panels it leaves out, so the difference between the saved window and
   the new one is stated rather than left to be discovered.

.. Note::
   The abscissa saved with the window is the one the configuration is applied
   with. Applying one through the menu of a shot view therefore gives back the
   window that was saved; the scripted entries that name an abscissa themselves
   (:ref:`scripting`) keep what they name.

.. Note::
   A quantity named by the file that this tree does not hold is named in the log
   panel and skipped: load the IDS it belongs to first. The rest of the
   configuration is drawn.

.. Note::
   Currently this feature will take all plot data from single (currently)
   opened IMAS database, event though MultiPlot configuration was made using
   plots from multiple IMAS databases at once. This feature is to be improved
   in the future.

.. warning::
   The plots order depends on the order in which the data selection has
   been performed. First selected data will be the first plots in the
   :guilabel:`Table Plot View` window.

Stacked Plot View
~~~~~~~~~~~~~~~~~

:guilabel:`Stacked Plot View` allows the user to create a multiplot window by
plotting every array from selection to its own plot display.
The plot displays are arranged to resemble a stack layout, as shown in figure
below. All plots displays always share the same X and Y range, even when
using plot interaction features such as :guilabel:`Zoom in/out`,
:guilabel:`Pan Mode`, :guilabel:`Area Zoom Mode` etc.: the ranges of the first
display are the ranges of the window, and interacting with any display moves all
of them.

.. figure:: images/StackedPlotView_example.png
    :align: center
    :scale: 50%

    MultiPlot - :guilabel:`Stacked Plot View` Example.

What a display holds, and how it is read
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

Each display holds one quantity of the selection, with the controls for the axes
its reading had to fix -- the same display as in a :guilabel:`Table Plot View`
(see :ref:`TPV`). What differs is that the displays of a
:guilabel:`Stacked Plot View` are drawn against one abscissa, because the point
of the window is to compare several quantities over one span. The quantity read
first fixes that abscissa, and every other quantity is read along it.

Two checkboxes at the top of the window control what the displays share:

* :guilabel:`Group pan mode`, on by default, keeps the X and Y ranges of every
  display linked to the first one. Turned off, each display pans and zooms on its
  own; the quantities still come from the same abscissa.
* :guilabel:`Display X axis of all plots`, off by default, shows the abscissa
  graduations under every display. Off, they are drawn under the bottom display
  only, since all displays are scaled the same way.

Creating New View
^^^^^^^^^^^^^^^^^

To create a new :guilabel:`Stacked Plot View`, follow the next steps:

1. Create a selection of nodes, as described in section
   :ref:`plotting_a_selection_to_figure`.

2. When finished with node selection, either:
      - right-click on any FLT_1D node or
      - click :guilabel:`Node Selection` menu on menubar of the main tree view
        window.

3. From the pop-up menu, navigate and select
   :guilabel:`Plot selected nodes to` |icon_plotMultiple| ->
   :guilabel:`StackedPlotView` |icon_StackedPlotView| ->
   :guilabel:`New (default axis)` |icon_new|->
   :guilabel:`This IMAS Database` |icon_thisDTV| or
   :guilabel:`All IMAS Databases` |icon_allDTV|.

   or

   :guilabel:`Plot selected nodes to` |icon_plotMultiple| ->
   :guilabel:`StackedPlotView` |icon_StackedPlotView| ->
   :guilabel:`New ('TIME' axis)` |icon_new|->
   :guilabel:`This IMAS Database` |icon_thisDTV| or
   :guilabel:`All IMAS Databases` |icon_allDTV|.

   The two entries answer the same question as in a :guilabel:`Table Plot View`:
   :guilabel:`New ('TIME' axis)` reads every quantity along time, which is what
   puts a scalar and a 1D array of a dynamic AOS on one abscissa;
   :guilabel:`New (default axis)` leaves the answer to the reading of each
   quantity, so a 1D array of a dynamic AOS is read along its own coordinate.

   .. figure:: images/DTV_plot_selected_nodes_to_SPV_thisDTV.png
     :align: center
     :scale: 75%

     Plotting selection to a new figure using selection from the currently
     opened IDS database.

   The :guilabel:`Stacked Plot View` window will then be shown.

.. note::
   Because the window has one abscissa, a quantity the reading would take along
   another one is not drawn: the log panel of the shot view names the quantity,
   says which axis it is read along and which one the window draws everything
   against, and points at :guilabel:`Table Plot View` -- the window for
   quantities that do not agree, where each display carries its own abscissa. The
   rest of the selection is drawn. Selecting the two quantities under
   :guilabel:`New ('TIME' axis)`, or in a :guilabel:`Table Plot View`, is what
   shows them both.

.. note::
   A quantity that needs two axes to be drawn at once -- a 2D array read along
   its two coordinates -- is not drawn in a :guilabel:`Stacked Plot View` either:
   a display holds one curve. It is named in the log panel, and the rest of the
   selection is drawn (see :ref:`plotting_2d_arrays` to see it as a picture).

.. note::
   Each display is drawn from the data, and each one answers the same
   :guilabel:`Configure Plot` line every window that draws curves answers:
   the right click is asked of a display,
   and the window it opens lists that display's traces and labels -- a neighbour's
   curves are untouched. What else can be changed is what the display answers
   for, through the controls it carries, and what it
   shares with its neighbours, through the two checkboxes.

.. note::
   Scrolling down the :guilabel:`Stacked Plot View` window using the middle mouse
   button is disabled as the same button is used to interact with the plot
   display (zoom in and out). Scrolling can be done by clicking the scroll bar
   on the right and dragging it up and down.

