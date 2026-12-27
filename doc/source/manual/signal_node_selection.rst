..
   Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
   and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
   CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
   The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

.. include:: ../icons.inc


.. _signal_node_selection:

Node selection features
=======================

:guilabel:`IMASViz` offers the user the ability to set or mark a
selection of plottable arrays (nodes) as once. This way plotting multiple
plots to the same :guilabel:`Figure` or to a :guilabel:`MultiPlot View`
is more convenient and faster, avoiding "one-by-one" plotting.

.. Note::
   How to plot selection is described later in section
   :ref:`plotting_1d_arrays`.

In the continuation of this section different methods of node selection are
described.

Select One-by-one
-----------------

To select nodes one by one, first, right-click on the wanted node.
From the shown pop-up menu, select the command
:guilabel:`Select <node name>` |icon_plus|.

.. figure:: images/DTV_popupmenu_select.png
   :align: center
   :scale: 75%

   Selecting a plottable node.

The selected node label gets colored red, indicating that it is added
to the selection.

.. figure:: images/DTV_node_red.png
   :align: center
   :scale: 75%

   Node colored red -> node is selected.

Repeat that procedure until all wanted nodes are selected.

.. figure:: images/DTV_node_selection.png
   :align: center
   :scale: 75%

   Example of multiple nodes selection.

.. Note::
   At the same time, nodes from other opened IDS databases too can be
   selected.

.. Note::
   A node coloured red is a node the plotting commands will draw, and a node
   coloured blue is a node they will not: the colour and the selection are one
   and the same record, so the tree cannot show a selection different from the
   one the next plot uses. Selecting a node that is already selected leaves the
   selection as it was; unselecting a node that is not selected does nothing.
   The order in which the nodes were picked is kept, and re-selecting a node does
   not move it.

Select All Nodes of the same Structure (AOS)
--------------------------------------------

To select all nodes of the same structure (same node structure type),
right-click on one of the nodes and from the shown popup-menu select the option
:guilabel:`Select All Nodes From The Same AOS` |icon_plus3x|.

.. figure:: images/DTV_popupmenu_select_AOS.png
   :align: center
   :scale: 75%

   Selecting plottable nodes of the same structure/type.

All nodes of the same structure will be selected and their label will be
colored to red, indicating that they were added to the selection.

.. figure:: images/DTV_node_selection_AOS.png
   :align: center
   :scale: 75%

   Node colored red -> node is selected. All plottable nodes of the
   same structure/type are selected, in this case, 17 nodes.

.. Note::
   The structure is the array of structures the node under the mouse belongs to,
   and the selection covers every element of that array -- in the example above,
   the 17 probes of one flux loop array. It stays inside the occurrence of the
   IDS that node was reached through: if the same IDS is loaded at several
   occurrences in the same view, the nodes of the other occurrences are not
   selected, and are not selected by a node right-clicked in one of them either.
   A quantity held by several nested arrays of structures is selected across all
   of their elements, since the structure it sits in is the same one.

Save Node Selection Configuration
---------------------------------

Any node selection can be saved to a configuration file and used later with any
opened IMAS database. To save a selection, follow the next steps:

1. In the main tree browser menu navigate to **Node Selection** ->
   **Save Node Selection**.

2. In opened GUI window type the name of the configuration.

   .. figure:: images/SavePlotSelection_dialog.png
      :align: center
      :scale: 75%

      Save Node Selection Dialog.

3. Press **OK** button.

.. Note::
   The configurations are saved to ``$HOME/.imasviz`` folder.

.. Note::
   A node selection configuration holds the quantities it names, in the order
   they were selected, with the occurrence of the IDS each was reached through.
   Nothing about how the tree looked is saved.

.. Note::
   Saving an empty selection says so in the log panel of the shot view instead of
   writing a configuration that names nothing.

.. _apply_selection_from_configuration:

Apply Selection From Saved Configuration
----------------------------------------

Applying saved node selection can be performed using both
:guilabel:`Node Selection Configuration` and
:guilabel:`MultiPlot Configuration`.

Apply Selection From Saved Node Selection Configuration
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

To apply selection from :guilabel:`Node Selection Configuration`, follow the
next steps:

1. In the main tree browser menu navigate to **Actions** ->
   **Apply Configuration**. In the shown window switch to
   :guilabel:`Available Node Selection Configurations` tab.

   .. figure:: images/ApplyPlotConfiguration_NodeSelection.png
     :align: center
     :scale: 75%

     :guilabel:`Apply Node Selection Configuration` tab.

2. Select the configuration from the list.

3. Press **Apply selection only**.

   The signal nodes, found in the configuration file, will then be selected.
   The selection this leaves is the same as the one the tree mouse makes: the
   nodes are coloured as selected and a plot entry started from here draws them.

.. Note::
   Applying a configuration names the IDS each quantity belongs to, and an IDS
   whose data are not in the tree yet is loaded first. A quantity this database
   does not hold is named in the log panel of the shot view and skipped; the rest
   of the configuration is selected.

.. Note::
   Applying a configuration replaces the selection that was there. The list in
   the window is read from :file:`$HOME/.imasviz` every time the window is shown,
   so a configuration saved from a :guilabel:`Table Plot View`, from another shot
   view, or with the user's own editor, is there without restarting anything.

Apply Selection From MultiPlot Configuration
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

To apply selection from :guilabel:`MultiPlot Configuration`, follow the
next steps:

.. seealso::
   How the create MultiPlot Configuration is described in
   :ref:`TPV`.

1. In Main Tree View Window menu navigate to **Actions** ->
   **Apply Configuration**. In the shown window switch to
   :guilabel:`Apply Plot Configuration` tab.

   .. figure:: images/ApplyPlotConfiguration_window.png
     :align: center
     :scale: 75%

     :guilabel:`Apply Plot Configuration` tab.

2. Select the configuration from the list.

3. Press **Apply selection only**.

   The signal nodes, found in the configuration file, will then be selected.

Unselect selected Node Signals
------------------------------

There are few features that allow node signal unselection.

Unselect One-by-one
~~~~~~~~~~~~~~~~~~~

To unselect nodes one by one, first, right-click on the selected node.
From the shown pop-up menu, select the command
:guilabel:`Unselect <node name>` |icon_minus|.

.. figure:: images/DTV_popupmenu_unselect.png
   :align: center
   :scale: 75%

   Unselecting plottable node.

Unselect All
~~~~~~~~~~~~

To unselect all selected nodes, first, right-click on the selected node.
From the shown pop-up menu, select the command
:guilabel:`Unselect Nodes` |icon_minus3x| ->
:guilabel:`This IMAS Database` |icon_thisDTV| or
:guilabel:`All IMAS Databases` |icon_allDTV|.

.. figure:: images/DTV_popupmenu_unselect_all.png
   :align: center
   :scale: 75%

   Unselecting multiple plottable nodes at once.

.. Note::
   :guilabel:`This IMAS Database` clears the selection of the view the command
   was asked from; :guilabel:`All IMAS Databases` clears the selection of every
   opened view. Either clears the whole selection, including a node whose IDS was
   closed and loaded again since it was selected: what is cleared is the
   selection, and the label of every node it held goes back to its unselected
   colour.

.. _baskets_of_nodes:

Baskets of nodes
----------------

A basket is a named shortlist of nodes of one shot, kept in the same
tree panel as the IDS roots. Unlike a selection -- which is one list,
shared by every gesture -- a basket is a list of its own, made by
searching the tree by name, and it stays until its owner takes it out.

Create a basket from **Actions** -> :guilabel:`New basket...` in the shot
view's menu bar and give it a name. The basket appears as a root of the
tree, anchored just below the root of the IDS tree and above the IDS
roots, in the order the baskets were made. It is a list, not a branch of
the case: it is not a child of the IDS tree root, and it can be folded
like any other root.

Right-click the basket's root to add, rename or remove it:
:guilabel:`Add node...` opens a search dialog whose matches -- the
leaves of the occurrences loaded in this view -- appear as you type;
choose one by double-clicking it or with Enter, and it joins the basket
(the dialog stays open for the next one). Only leaves of loaded
occurrences are offered; a search never loads an occurrence to find a
node, and a node already in the basket is taken out of the matches. A
node can be in several baskets, but only once in each.
:guilabel:`Rename...` asks for a new name, and :guilabel:`Remove basket`
takes the basket and its entries down.

An entry names a **tensor**, not one of its instances: `a[i].b[j].q`
joins the basket once, however many elements `a` and `b` hold, and the
entry stands for the tensor at zero -- every array of structures at
index 0. Clicking it selects the entry and shows the documentation and
the preview of that representative. Right-clicking it offers the same
menu as right-clicking that node -- plot, select, preview,
documentation -- and :guilabel:`Remove from basket`. When the tensor
can be drawn as a curve along an abscissa with arrays left out, the
menu also offers one :guilabel:`Explore this tensor along <axis>`
sub-menu per such abscissa, each with :guilabel:`New` and one line per
open curve figure drawn along that abscissa; choosing one draws the
tensor with a slider per array of structures, opened at zero. An entry
whose occurrence is not loaded stays in the list and says so when a
gesture is made on it.

Baskets are part of the session: a saved session restores them, once the
case's occurrences are loaded, with the entries the case still holds.














