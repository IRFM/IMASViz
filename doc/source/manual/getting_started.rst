..
   Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
   and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
   CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
   The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.


.. _getting_started:

Getting Started
===============

This section describes setting the environment configuration required
to run the IMASViz tool and how to run the application itself.

.. _running_on_gateway_as_a_module:

Running IMASViz as a module
---------------------------

The procedure below describes how to load and run IMASViz which is available
as a module on the GateWay and ITER HPC cluster.


On the GateWay HPC
~~~~~~~~~~~~~~~~~~

Setting the Environment
^^^^^^^^^^^^^^^^^^^^^^^

In a new terminal, execute the following command in order to load the required
modules:

.. code-block:: console

    module load cineca
    module load imasenv   # or any other specific imasenv module version
    module load imas-viz/v2

    # The next few modules should be loaded together with imasenv module
    # Listing them all here in case of module related issues.
    # module load itm-gcc/6.1.0
    # module unload itm-python/2.7
    # module load itm-python/3.6
    # module load itm-qt/5.8.0

.. code-block:: console

    # Listing all available imas-viz modules can be done by running
    module av imas-viz

.. code-block:: console

    # With the imas-viz module loaded (version 2.3.0 or never)
    # the documentation can be accessed by running
    viz-doc

.. Warning::
   **IMPORTANT!** IMAS databases (IDSs) were written using specific version of
   IMAS. In order to open these IDSs the **same IMAS module version** should
   be used due to possible IDS database structure changes through different
   versions. Any tools or utilities that work with IDSs, including ``IMASViz``,
   cannot work properly if this "IMAS version mismatch" is too great (!).

Running IMASViz
^^^^^^^^^^^^^^^

With the environment set, run the IMASviz by simply typing the following
command:

.. code-block:: console

    viz

The main GUI window of IMAS_VIZ should display, as shown in the figure below:

.. image:: images/startup_window_default.png
   :align: center
   :scale: 80%

The description of the above input parameters is as follows:

+--------------------+---------------------------------------------------------+
| **GUI Fields**     | **Description**                                         |
+====================+=========================================================+
| User name          | Creator/owner of the IMAS IDSs database                 |
+--------------------+---------------------------------------------------------+
| IMAS database name | IMAS database label, usually device/machine name of the |
|                    | IMAS IDS database (i. e. iter, aug, west...)            |
+--------------------+---------------------------------------------------------+
| Shot number        | Pulse shot number                                       |
+--------------------+---------------------------------------------------------+
| Run number         | Pulse run number                                        |
+--------------------+---------------------------------------------------------+


Available test IMAS databases
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

On the GateWay HPC there are a few **test IMAS IDS cases** available. These
databases are the main source of data used for IMASViz testing purposes and
were also included in writing the this documentation. Users can freely use them
for examples and practice purposes.

.. Note:: There IMAS IDS cases are confirmed to work with IMAS versions
          **3.23.2** - **3.29.0**.

+-----------------------------------------------------+
| **Available IMAS IDS Case Parameters**              |
+--------------------+----------+----------+----------+
| Parameters         | Case 1   | Case 2   | Case 3   |
+====================+==========+==========+==========+
| User name          | g2penkod | g2penkod | g2penkod |
+--------------------+----------+----------+----------+
| IMAS database name | viztest  | viztest  | viztest  |
+--------------------+----------+----------+----------+
| Shot number        | 52344    | 52682    | 53223    |
+--------------------+----------+----------+----------+
| Run number         | 0        | 0        | 0        |
+--------------------+----------+----------+----------+

On ITER HPC
~~~~~~~~~~~

Setting the Environment
^^^^^^^^^^^^^^^^^^^^^^^

In a new terminal, execute the following command in order to load the required
modules:

.. code-block:: console

    module load
    module load IMAS   # or any other specific IMAS module version
    module load Viz

    # The next few modules should be loaded together with imasenv module
    # Listing them all here in case of module related issues.
    # Qt5/5.10.1-intel-2018a
    # PyQt5/5.9.2-intel-2018a-Python-3.6.4
    # PyQtGraph/0.10.0-intel-2018a-Python-3.6.4

.. code-block:: console

    # Listing all available Viz modules can be done by running
    module av Viz

.. Warning::
   **IMPORTANT!** IMAS databases (IDSs) were written using specific version of
   IMAS. In order to open these IDSs the **same IMAS module version** should
   be used due to possible IDS database structure changes through different
   versions. Any tools or utilities that work with IDSs, including ``IMASViz``,
   cannot work properly if this "IMAS version mismatch" is too great (!).

Running IMASViz
^^^^^^^^^^^^^^^

With the environment set, run the IMASViz by simply typing the following
command:

.. code-block:: console

    viz

The main GUI window of IMAS_VIZ should display, as shown in the figure below:

.. image:: images/startup_window_default.png
   :align: center
   :scale: 80%

The description of input parameters located in the top left corner is as
follows:

+--------------------+---------------------------------------------------------+
| **GUI Fields**     | **Description**                                         |
+====================+=========================================================+
| User name          | Creator/owner of the IMAS IDSs database                 |
+--------------------+---------------------------------------------------------+
| IMAS database name | IMAS database label, usually device/machine name of the |
|                    | IMAS IDS database (i. e. iter, aug, west...)            |
+--------------------+---------------------------------------------------------+
| Shot number        | Pulse shot number                                       |
+--------------------+---------------------------------------------------------+
| Run number         | Pulse run number                                        |
+--------------------+---------------------------------------------------------+

Available test IMAS databases
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

On the ITER HPC there are a few **test IMAS IDS cases** available. These
databases are the main source of data used for IMASViz testing purposes and
were also included in writing the this documentation. Users can freely use them
for examples and practice purposes.

.. Note:: There IMAS IDS cases are confirmed to work with IMAS versions
          **3.23.2** - **3.29.0**

+------------------------------------------+
| **Available IMAS IDS Case Parameters**   |
+--------------------+----------+----------+
| Parameters         | Case 1   | Case 2   |
+====================+==========+==========+
| User name          | penkod   | penkod   |
+--------------------+----------+----------+
| IMAS database name | viztest  | viztest  |
+--------------------+----------+----------+
| Shot number        | 52344    | 52682    |
+--------------------+----------+----------+
| Run number         | 0        | 0        |
+--------------------+----------+----------+


.. _running_from_source:

Running IMASViz from source
---------------------------

The procedure below describes how to run IMASViz from source.

.. _IMASVIZ_requirements:

Requirements
~~~~~~~~~~~~

The fundamental requirements in order to locally run IMASViz are:

- IMAS, and its **python HLI** — see the note below, the two HLIs ITER ships are
  not interchangeable
- Python3 and Python libraries:
   - PySide6 (Qt for Python)
   - pyqtgraph
   - matplotlib
   - Sphinx (:command:`pip3 install sphinx`)
   - Sphinx RTD theme (:command:`pip3 install sphinx_rtd_theme`)

.. Note:: **Which python HLI is loaded decides whether IMASViz starts.** IMASViz
          walks the data dictionary through the Access Layer *metadata* of each
          loaded IDS, so it needs the IMAS-Python bindings (the
          ``IMAS-Python`` module, distribution ``imas-python``, hosted at
          https://github.com/iterorganization/IMAS-Python). It cannot run on the
          generated python HLI (the ``IMAS-AL-Python`` module, distribution
          ``imas``, hosted at ssh://git@git.iter.org/imas/al-python.git): that one
          exports :code:`DBEntry` and one module per IDS, but carries no metadata
          reflection API at all. Loading it is not silent — IMASViz stops at
          start-up naming the package it found, what it lacks
          (:code:`IDSDataType`, :code:`IDSStructArray`) and the module to load
          instead::

              IMASViz cannot start: the IMAS-Python HLI is not loaded.

.. _source_code:

Obtaining the source code
~~~~~~~~~~~~~~~~~~~~~~~~~

To obtain the IMASViz code source the next two steps are required:

1. Clone repository from **git.iter.org** (permissions are required!).

   .. code-block:: console

      git clone ssh://git@git.iter.org/vis/viz.git

   Direct link to the **IMASViz** git.iter repository:
   `IMASViz <https://git.iter.org/projects/VIS/repos/viz/browse>`_.

2. Switch to IMASViz2.0 branch (required if master branch is not updated yet)

   .. code-block:: console

      git fetch # optional
      git branch -r # optional
      git checkout develop

Setting the environment
~~~~~~~~~~~~~~~~~~~~~~~

The only part of the setup that depends on the site is the Python/IMAS module
stack (IMAS-Core, IMAS-Python, PySide6, pyqtgraph, matplotlib); load it from
the node's environment modules. The environment variables the application used
to require are no longer required: it locates the repository from its own
position, and the launcher settles the rest.

Then proceed with the next instructions.

GateWay HPC
^^^^^^^^^^^

Load next modules:

.. TODO: Update for IMASViz2.0
.. code-block:: console

    module load cineca
    module load imasenv
    module load itm-gcc/6.1.0
    module load itm-python/3.6
    module load itm-qt/5.8.0

ITER HPC
^^^^^^^^

Load next module:

.. code-block:: console

    module load IMAS/3.20.0-3.8.3 # or IMAS module of different version

Running IMASViz
~~~~~~~~~~~~~~~

From the repository root, the single launcher finds the repository, settles
the common environment, and starts the GUI:

.. code-block:: console

   ./launch.sh

On a node with environment modules, the site script loads the stack and
delegates to the same launcher:

.. code-block:: console

   ./scripts/run_imasviz.sh           # gateway
   ./scripts/iter/run_imasviz.sh      # ITER HPC
   ./scripts/west/run_imasviz.sh      # WEST

Or, if the stack is already on the path, drive the entry point directly:

.. code-block:: console

   python3 imasviz/VizGUI/QtVIZ_GUI.py

The main GUI window of IMAS_VIZ should display, as shown in the figure below:

.. image:: images/startup_window_default.png
   :align: center
   :scale: 80%

The description of the input parameters located in the top left corner is as
follows:

+--------------------+---------------------------------------------------------+
| **GUI Fields**     | **Description**                                         |
+====================+=========================================================+
| User name          | Creator/owner of the IMAS IDSs database                 |
+--------------------+---------------------------------------------------------+
| IMAS database name | IMAS database label, usually device/machine name of the |
|                    | IMAS IDS database (i. e. iter, aug, west...)            |
+--------------------+---------------------------------------------------------+
| Shot number        | Pulse shot number                                       |
+--------------------+---------------------------------------------------------+
| Run number         | Pulse run number                                        |
+--------------------+---------------------------------------------------------+

Latest documentation and manual
-------------------------------

The documentation provided on other sources (confluence pages etc.) than the
project repository might not be up to date. To get the latest documentation,
first obtain the IMASViz source code (see :ref:`source_code`).

Then navigate to

.. code-block:: console

    cd $VIZ_HOME/doc

and run

.. code-block:: console

    # for PDF documentation
    module load texlive
    make pdflatex
    firefox build/latex/IMASViz.pdf
    # for HTML documentation
    make html
    firefox build/html/index.html

.. Note:: Additional prerequisites for generating the documentation:
          **Sphinx** and **Sphinx RTD** theme (listed in
          :ref:`IMASViz_requirements`)
