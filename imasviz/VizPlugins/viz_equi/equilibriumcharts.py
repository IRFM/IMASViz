# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Author J. Morales
# ****************************************************

'''
    This demo demonstrates how to embed a matplotlib (mpl) plot
    into a PyQt5 GUI application for IMAS visualization, including:
    * Using the navigation toolbar
    * Adding data to the plot
    * Dynamically modifying the plot's properties
    * Processing mpl events
    * Saving the plot to a file from a menu
    The main goal is to serve as a basis for developing rich wx GUI
    applications featuring mpl plots (using the mpl OO API).
    Jorge Morales (jorge.morales2@cea.fr)
    Based on a work by:
    Eli Bendersky (eliben@gmail.com)
    Coverted from wxPython to PyQt5 by:
    Dejan Penko (dejan.penko@lecad.fs.uni-lj.si)
    License: this code is in the public domain
'''
# Standard python modules
from datetime import datetime
import matplotlib
# matplotlib.use('Qt5Agg')
from matplotlib.figure import Figure
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
import matplotlib.ticker as tick
import numpy as np
import logging
import weakref
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenuBar, QMainWindow, QWidget, QVBoxLayout, QLineEdit, QSlider, QPushButton, QHBoxLayout, \
    QLabel, QMessageBox, QStatusBar, QCheckBox
from PySide6 import QtCore

from imasviz.VizPlugins.VizPlugin import (IDS, QVizPluginAction,
                                          QVizPluginScope, QVizPluginWindow,
                                          VizPlugin, occurrenceToDraw)
from imasviz.VizUtils import FigureTypes
from imasviz.Viz_API import (QVizClosableWindow, caseTooltip,
                             titleWithCases)

# Figures options
nbr_levels         = 30  # For Psi (magnetic flux function)
fontsize_requested = 9   # Font size for axis labels and subfigure titles
fontsize_req_ticks = 9   # Font size for tick labels
fontsize_title     = 11  # Font size for title

def DataGen(vizTreeNode, vizAPI, dataTreeView, occurrence=0, wall_occurrence=0):

    dataSource = vizAPI.GetDataSource(dataTreeView)
    uri = dataSource.uri
    print('uri    =', uri)
    print('Reading data...')
    # The occurrence of `equilibrium`, resolved by the entry that opened this
    # window: the node it was offered on, or the answer a session or a tool
    # call already gave. The `wall` occurrence is the first the case holds --
    # the limiter is the case's geometry, not a per-equilibrium choice, and
    # the reference case holds only occurrence 0 of it. The reads below go
    # through the data source directly, so no tree load is asked for.
    log = logging.getLogger(uri)

    log.warning("----->Here are the requirements for the ''Equilibrium'' plugin:")

    log.info("--> non empty equilibrium IDS with time slices")
    log.info("--> non empty GGD (equilibrium.time_slice[:].ggd")
    log.info("--> non empty IDS Wall")
    log.info("---------------------------------------------------------")  

    log.warning("----->Here are the required data for the 'equilibrium' IDS for all time slices:")
    log.info("--> time_slice[itime].profiles_1d.q")
    log.info("--> time_slice[itime].profiles_1d.elongation")
    log.info("--> time_slice([itime].profiles_1d.triangularity_upper")
    log.info("--> time_slice[itime].profiles_1d.triangularity_lower")
    log.info("--> time_slice[itime].profiles_1d.j_tor")
    log.info("--> time_slice[itime].profiles_1d.pressure")
    log.info("--> time_slice[itime].profiles_1d.f_df_dpsi")
    log.info("--> time_slice[itime].profiles_1d.dpressure_dpsi")
    log.info("--> time_slice[itime].global_quantities.ip")
    log.info("--> time_slice[itime].global_quantities.q_95")
    log.info("--> time_slice[itime].global_quantities.q_axis")
    log.info("--> time_slice[itime].global_quantities.li_3")
    log.info("--> time_slice[itime].global_quantities.w_mhd")
    log.info("--> time_slice[itime].global_quantities.magnetic_axis.r")
    log.info("--> time_slice[itime].global_quantities.magnetic_axis.z")
    log.info("--> time_slice[itime].boundary.outline.r")
    log.info("--> time_slice[itime].boundary.outline.z")
    log.info("--> time_slice[itime].ggd[0]")
    log.info("--> grids_ggd[0]")
    log.info("---------------------------------------------------------") 
    
    log.warning("----->Here are the required data for the 'wall' IDS:")
    log.info("--> description_2d[0].limiter.unit[0].outline.r")
    log.info("--> description_2d[0].limiter.unit[0].outline.z")
    log.info("---------------------------------------------------------") 

    equilibrium = dataSource.get('equilibrium', occurrence)
    if equilibrium is None:
        # `QVizIMASDataSource.get` logs the Access Layer error and answers None
        # when a read fails, so asking that answer for a node would answer
        # AttributeError rather than name the IDS that could not be read.
        raise ValueError("Unable to start the Equilibrium plugin: occurrence %d "
                         "of the 'equilibrium' IDS could not be read from %s."
                         % (occurrence, uri))
    ht = equilibrium.ids_properties.homogeneous_time
    if ht != 0 and ht != 1 and ht != 2:
        raise ValueError("Unable to start the Equilibrium plugin: the "
                         "'equilibrium' IDS occurrence %d is empty (its "
                         "ids_properties.homogeneous_time reads %s)."
                         % (occurrence, ht))
    if len(equilibrium.time_slice) == 0:
        raise ValueError("Unable to start the Equilibrium plugin: the "
                         "'equilibrium' IDS occurrence %d holds no time slice, "
                         "and this plugin draws one chart per time slice."
                         % occurrence)

    wall_ids = dataSource.get('wall', wall_occurrence)
    if wall_ids is None:
        raise ValueError("Unable to start the Equilibrium plugin: occurrence %d "
                         "of the 'wall' IDS could not be read from %s. The "
                         "limiter outline is drawn from it."
                         % (wall_occurrence, uri))
    ht = wall_ids.ids_properties.homogeneous_time
    if ht != 0 and ht != 1 and ht != 2:
        raise ValueError("Unable to start the Equilibrium plugin: the 'wall' IDS "
                         "occurrence %d is empty (its "
                         "ids_properties.homogeneous_time reads %s)."
                         % (wall_occurrence, ht))

    # Array with all times requested
    lenArrTimes = len(equilibrium.time)
    if lenArrTimes != len(equilibrium.time_slice):
        raise ValueError("Unable to start the Equilibrium plugin: the "
                         "'equilibrium' IDS occurrence %d reads %d values along "
                         "time and %d time slices; the charts need one slice per "
                         "time value." % (occurrence, lenArrTimes,
                                          len(equilibrium.time_slice)))

    log.info('Equilibrium plugin: preparing data...')

    timeEquiIDS = np.zeros(lenArrTimes)
    timeEquiIDS = equilibrium.time
    #print('timeEquiIDS    =', timeEquiIDS)
    print('len equilibrium.time       =', len(equilibrium.time))
    print('len equilibrium.time_slice =', len(equilibrium.time_slice))

    # Declaration of arrays time traces
    Ip       = np.zeros(lenArrTimes)
    q95      = np.zeros(lenArrTimes)
    q_axis   = np.zeros(lenArrTimes)
    li_3     = np.zeros(lenArrTimes)
    w_mhd    = np.zeros(lenArrTimes)
    mag_ax_R = np.zeros(lenArrTimes)
    mag_ax_Z = np.zeros(lenArrTimes)
    NbrPoints = 0
    triKnots = []

    equi_tSlice = equilibrium.time_slice[0]

    num_ggd_slices = len(equilibrium.time_slice[0].ggd)
    num_grids_ggd_slices = len(equilibrium.grids_ggd)
    num_grid_slices = 0

    if num_grids_ggd_slices > 0:
        num_grid_slices = len(equilibrium.grids_ggd[0].grid)

    print(f"Number of GGD slices: {num_ggd_slices}")
    if num_ggd_slices > 0:
        print("Searching for grid in ggd node")
        equi_space  = equilibrium.time_slice[0].ggd[0]

        if len(equi_space.grid.space) != 0:
            NbrPoints   = len(equi_space.grid.space[0].objects_per_dimension[0].object)
            print('NbrPoints (number of grid points) =', NbrPoints)
            # Declaration of arrays 2d plots
            RNodes   = np.zeros(NbrPoints)
            ZNodes   = np.zeros(NbrPoints)

            for i in range(NbrPoints):
                RNodes[i] = equi_space.grid.space[0].objects_per_dimension[0]. \
                            object[i].geometry[0]
                ZNodes[i] = equi_space.grid.space[0].objects_per_dimension[0]. \
                            object[i].geometry[1]

            Ntri = len(equi_space.grid.space[0].objects_per_dimension[2].object)
            triKnots = np.zeros((Ntri, 3))
            print('Ntri (number of grid triangles) =', Ntri)
            # Read triangle knots indices
            for i in range(0,Ntri):
                triKnots[i,0] = equi_space.grid.space[0].objects_per_dimension[2]. \
                                object[i].nodes[0]
                triKnots[i,1] = equi_space.grid.space[0].objects_per_dimension[2]. \
                                object[i].nodes[1]
                triKnots[i,2] = equi_space.grid.space[0].objects_per_dimension[2]. \
                                object[i].nodes[2]

        elif (num_grids_ggd_slices > 0) and (num_grid_slices > 0):
            print("Searching for grid in grids_ggd node")
            equi_grid = equilibrium.grids_ggd[0].grid[0]
            NbrPoints = len(equi_grid.space[0].objects_per_dimension[0].object)
            print('NbrPoints (number of grid points) =', NbrPoints)
            # Declaration of arrays 2d plots
            RNodes = np.zeros(NbrPoints)
            ZNodes = np.zeros(NbrPoints)

            for i in range(NbrPoints):
                RNodes[i] = equi_grid.space[0].objects_per_dimension[0]. \
                    object[i].geometry[0]
                ZNodes[i] = equi_grid.space[0].objects_per_dimension[0]. \
                    object[i].geometry[1]

            Ntri = len(equi_grid.space[0].objects_per_dimension[2].object)
            triKnots = np.zeros((Ntri, 3))
            print('Ntri (number of grid triangles) =', Ntri)
            # Read triangle knots indices
            for i in range(0, Ntri):
                triKnots[i, 0] = equi_grid.space[0].objects_per_dimension[2]. \
                    object[i].nodes[0]
                triKnots[i, 1] = equi_grid.space[0].objects_per_dimension[2]. \
                    object[i].nodes[1]
                triKnots[i, 2] = equi_grid.space[0].objects_per_dimension[2]. \
                    object[i].nodes[2]

    # If GGD is empty
    else:
        print("GGD is empty. Searching for grid in profiles_2d node")
        print("Number of progiles_2d slices: ", len(equilibrium.time_slice[0].profiles_2d))
        for j in range(len(equilibrium.time_slice[0].profiles_2d)):
            if equilibrium.time_slice[0].profiles_2d[j].grid_type.index == 1:
                print("profiles_2D for grid type index 1 found.")
                NbrPoints = len(equilibrium.time_slice[0].profiles_2d[j].r)
                print('NbrPoints (number of grid points) =', NbrPoints)
                # Declaration of arrays 2d plots
                RNodes = []
                ZNodes = []

                for i in range(NbrPoints):
                    RNodes = equilibrium.time_slice[0].profiles_2d[j].r
                    ZNodes = equilibrium.time_slice[0].profiles_2d[j].z

                break

    if NbrPoints == 0:
        # Measured on the reference case, the grid is not where the first branch
        # looks: `time_slice[0].ggd[0].grid.space` holds 0 elements and the
        # 7229-point grid lives in `grids_ggd[0].grid[0]`. When neither carries
        # one, every 2D array below would be built over 0 points and the first
        # contour call would fail far from the reason.
        raise ValueError(
            "Unable to start the Equilibrium plugin: occurrence %d of the "
            "'equilibrium' IDS carries no 2D grid -- neither "
            "time_slice[i].ggd[j].grid.space, nor grids_ggd[i].grid[j].space, "
            "nor a profiles_2d slice of grid_type.index 1. The magnetic-surfaces "
            "chart needs one." % occurrence)

    # np.str_, not np.unicode_: the second was removed in NumPy 2.0, and the
    # run that asked for it died here -- before a single chart was drawn -- with
    # nothing in the log but the AttributeError. np.str_ is the name both
    # generations answer (measured: <U12 under 1.26.2 and under 2.4.6), which is
    # what this plugin needs, since the suite runs on the 1.x of the module
    # stack and cannot meet a name only NumPy 2 refuses.
    unicode_type = np.dtype((np.str_, 12))

    min_Psi_val = np.zeros(lenArrTimes)
    max_Psi_val = np.zeros(lenArrTimes)
    Psi_val     = np.zeros((lenArrTimes, NbrPoints))

    levels1_requested = np.zeros((lenArrTimes, nbr_levels))

    boundPlasma = np.zeros((lenArrTimes, 2, 201))

    magAxis = np.zeros((lenArrTimes, 2))
    xPoint  = np.zeros((lenArrTimes, 2))

    # The limiter outline is read once, and its length is what sizes the wall
    # array. Measured on the reference case, `description_2d` holds 2 entries and
    # `limiter.unit[0].outline` 164 points. Reading it here rather than inside a
    # `try` that only logs the error means a case without a limiter is refused by
    # name instead of answering IndexError two statements later.
    outline = wall_ids.description_2d[0].limiter.unit[0].outline
    wallR, wallZ = outline.r, outline.z
    if len(wallR) == 0 or len(wallR) != len(wallZ):
        raise ValueError(
            "Unable to start the Equilibrium plugin: occurrence %d of the "
            "'wall' IDS gives a limiter outline of %d r values and %d z values; "
            "the vessel is drawn from matched pairs."
            % (occurrence, len(wallR), len(wallZ)))
    wall = np.zeros((2, len(wallR)))
    wall[0, :] = wallR
    wall[1, :] = wallZ

    b0 = np.zeros(lenArrTimes)

    # profiles 1d
    lenProf1d = len(equi_tSlice.profiles_1d.rho_tor)
    print('length of rho_tor = ', lenProf1d)
    if lenProf1d == 0:
        raise ValueError(
            "Unable to start the Equilibrium plugin: time_slice[0] of "
            "'equilibrium' occurrence %d has an empty profiles_1d: the seven "
            "radial charts are drawn along it." % occurrence)
    prof_1d       = np.zeros((lenArrTimes, 9, lenProf1d))
    rho_tor_label = np.array([None]*lenArrTimes, dtype=unicode_type)

    # b0 vacuum toroidal field and r0
    b0 = equilibrium.vacuum_toroidal_field.b0
    r0 = equilibrium.vacuum_toroidal_field.r0

    # Organise quantities for plot
    for timeit in range(lenArrTimes):
        startTime = datetime.now()

        print('-----')
        print('It:', timeit, ', time in equilibrium IDS =', timeEquiIDS[timeit])

        equi_tSlice = equilibrium.time_slice[timeit]

        try:
            Ip[timeit]       = 1e-3*equi_tSlice.global_quantities.ip
            q95[timeit]      = equi_tSlice.global_quantities.q_95
            q_axis[timeit]   = equi_tSlice.global_quantities.q_axis
            li_3[timeit]     = equi_tSlice.global_quantities.li_3
            w_mhd[timeit]    = 1e-3*equi_tSlice.global_quantities.w_mhd
            mag_ax_R[timeit] = equi_tSlice.global_quantities.magnetic_axis.r
            mag_ax_Z[timeit] = equi_tSlice.global_quantities.magnetic_axis.z
        except Exception as error:
            raise ValueError("Unable to start the Equilibrium plugin: time_slice"
                             "[%d] of 'equilibrium' occurrence %d does not answer "
                             "the global quantities the six time traces are drawn "
                             "from (%s: %s)."
                             % (timeit, occurrence, type(error).__name__, error))

        # Asked of the slice being read, not of slice 0: this loop used to test
        # `time_slice[0].ggd` and then read `time_slice[timeit].ggd[0]`, so a case
        # whose first slice carries a GGD and a later one does not answered
        # IndexError at that later slice. Measured here, all 49 slices of the
        # reference occurrence hold one GGD with 7229 psi values.
        if len(equi_tSlice.ggd) == 0:
            continue
        equi_space = equi_tSlice.ggd[0]
        if len(equi_space.psi) == 0:
            raise ValueError(
                "Unable to start the Equilibrium plugin: ggd[0] of time_slice[%d] "
                "of 'equilibrium' occurrence %d holds no psi, and the "
                "magnetic-surfaces chart contours it." % (timeit, occurrence))
        psiValues = equi_space.psi[0].values
        if len(psiValues) != NbrPoints:
            raise ValueError(
                "Unable to start the Equilibrium plugin: ggd[0].psi[0] of "
                "time_slice[%d] of 'equilibrium' occurrence %d reads %d values on "
                "a grid of %d points." % (timeit, occurrence, len(psiValues),
                                          NbrPoints))
        # Psi and plasma boundary
        Psi_val[timeit, :] = psiValues

        min_Psi_val[timeit] = np.min(Psi_val[timeit, :])
        max_Psi_val[timeit] = np.max(Psi_val[timeit, :])

        levels1_requested[timeit, :] = np.linspace(min_Psi_val[timeit], \
                                         max_Psi_val[timeit], nbr_levels)
        # else:
        #    print("Getting psi values from profiles_2d")

            # psi = equilibrium.time_slice[timeit].profiles_2d[0].psi # 2D array
            # Psi_val[timeit, :] = np.sqrt( abs( psi[:, - min(psi) ] ))

            # min_Psi_val[timeit] = np.min(Psi_val[timeit, :])
            # max_Psi_val[timeit] = np.max(Psi_val[timeit, :])

            # levels1_requested[timeit, :] = np.linspace(min_Psi_val[timeit], \
            #                                  max_Psi_val[timeit], nbr_levels)

        print('len equi_tSlice.boundary.outline.r =', len(equi_tSlice.boundary.outline.r))
        boundPlasma[timeit, 0, :] = np.interp(np.linspace(0, 1, 201), \
                                    np.linspace(0, 1, len(equi_tSlice.boundary.outline.r)), \
                                    equi_tSlice.boundary.outline.r)
        boundPlasma[timeit, 1, :] = np.interp(np.linspace(0, 1, 201), \
                                    np.linspace(0, 1, len(equi_tSlice.boundary.outline.z)), \
                                    equi_tSlice.boundary.outline.z)

        magAxis[timeit, 0] = equi_tSlice.global_quantities.magnetic_axis.r
        magAxis[timeit, 1] = equi_tSlice.global_quantities.magnetic_axis.z

        if (len(equi_tSlice.boundary.x_point) != 0):
            if (equi_tSlice.boundary.x_point[0].r != 0):
                xPoint[timeit, 0] = equi_tSlice.boundary.x_point[0].r
                xPoint[timeit, 1] = equi_tSlice.boundary.x_point[0].z
            else:
                xPoint[timeit, 0] = None
                xPoint[timeit, 1] = None
        else:
            xPoint[timeit, 0] = None
            xPoint[timeit, 1] = None

        # Compute profiles 1d
        prof_1d[timeit, 1, :] = equi_tSlice.profiles_1d.q
        prof_1d[timeit, 2, :] = equi_tSlice.profiles_1d.elongation
        prof_1d[timeit, 3, :] = equi_tSlice.profiles_1d.triangularity_upper
        prof_1d[timeit, 4, :] = equi_tSlice.profiles_1d.triangularity_lower
        prof_1d[timeit, 5, :] = 1e-6*equi_tSlice.profiles_1d.j_tor
        prof_1d[timeit, 6, :] = 1e-3*equi_tSlice.profiles_1d.pressure
        prof_1d[timeit, 7, :] = equi_tSlice.profiles_1d.f_df_dpsi
        prof_1d[timeit, 8, :] = equi_tSlice.profiles_1d.dpressure_dpsi
        if (equi_tSlice.profiles_1d.rho_tor[-1] != 0.):
            prof_1d[timeit, 0, :] = equi_tSlice.profiles_1d.rho_tor \
                                    / equi_tSlice.profiles_1d.rho_tor[-1]
            rho_tor_label[timeit] = 'rho_tor_norm'
        else:
            print('WARNING: final value of rho_tor (at separatrix) is:', \
                   equi_tSlice.profiles_1d.rho_tor[-1])
            print('!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!')
            print('WARNING: using points instead of rho_tor_norm !!!')
            print('!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!')
            prof_1d[timeit, 0, :] = np.linspace(0, 1, lenProf1d)
            rho_tor_label[timeit] = 'Eq_space_pts'

        # Print time of the loop
        #print('Time loop', timeit, '=', datetime.now() - startTime)
        #print('In DataDen id(Psi_val) =', id(Psi_val))
    log.info('Equilibrium plugin: data ready.')


    return uri, \
           timeEquiIDS, lenArrTimes, \
           Ip, q95, q_axis, li_3, w_mhd, mag_ax_R, mag_ax_Z, \
           Psi_val, RNodes, ZNodes, triKnots, levels1_requested, \
           rho_tor_label, prof_1d, \
           boundPlasma, magAxis, wall, b0, r0, xPoint

class PlotFrame(QVizClosableWindow, QMainWindow):
    """ The main frame of the application
    """

    title = 'Equilibrium charts'

    def __init__(self, vizTreeNode, vizAPI, parent=None, title=title,
                 fromIds=None, occurrence=0, wall_occurrence=0):

        super(PlotFrame, self).__init__(parent)
        # The entry that opened this window registered it in that api, and the
        # api is what knows what the close box of a window means here. Held
        # weakly: this window is the Qt owner of nothing that may keep the api's
        # lifetime back, so the answer is simply None once the api is gone.
        self._api = weakref.ref(vizAPI)
        # The title names the registry key the window was handed, and the
        # *Windows* menu lists that key: measured before, the title
        # argument was accepted by this signature and used by no statement, so
        # the window sat on screen with an empty title bar while its entry in
        # those menus read 'EquiPlotView:1' -- nothing told the user which
        # window a line was addressing, and two of them look identical.
        self.setWindowTitle(title)

        self.uri,          self.timeEquiIDS,       self.lenArrTimes,\
        self.Ip,            self.q95,               self.q_axis, \
        self.li_3,          self.w_mhd,             self.mag_ax_R, \
        self.mag_ax_Z,      self.Psi_val,           self.RNodes, \
        self.ZNodes,        self.triKnots,          self.levels1_requested, \
        self.rho_tor_label, self.prof_1d,           self.boundPlasma, \
        self.magAxis,       self.wall,              self.b0, \
        self.r0,            self.xPoint = DataGen(vizTreeNode, vizAPI,
                                                  dataTreeView=parent,
                                                  occurrence=occurrence,
                                                  wall_occurrence=wall_occurrence)

        # Nothing to guard here: what DataGen cannot answer, it refuses with a
        # ValueError naming what the case lacks, which the plugin menu logs. The
        # sentinel it used to return left this method before the main widget was
        # built, and `execute` then showed the empty window anyway.

        # The title now names the case this window drew, the IDS its entry ran
        # on, and the whole URI stays behind the hover. Done here, not where
        # the heading was first set: the URI is only known once DataGen has
        # answered with it.
        self.setWindowTitle(titleWithCases(title, [self.uri],
                                           fromIds=fromIds))
        self.setToolTip(caseTooltip([self.uri]))

        # Set main widget
        self.mainWidget = QWidget(self)

        self.dataTimes = [round(0.5*(self.timeEquiIDS[0]+self.timeEquiIDS[-1]), 1)]
        self.dataTimes_old = self.dataTimes
        self.boolOnTextEnter = False
        self.line_color = ('#1f77b4', 'darkorange', 'g', 'Brown', \
                           'r', 'Purple', 'Blue', 'm', 'c', 'k')
        self.nt_line_color = 0

        self.create_menu()
        self.create_status_bar()
        self.create_main_panel()

        self.setCentralWidget(self.mainWidget)

        self.redraw_timer = QtCore.QTimer(self)
        self.redraw_timer.timeout.connect(self.on_redraw_timer)

        self.textbox.setText(' '.join(map(str, self.dataTimes)))
        self.draw_figure()

    def windowApi(self):
        """The api this window is registered in -- the one that holds the rule.

        This window stands on its own: the entry parents it on the shot view and
        shows it itself, so it is not an MDI subwindow and :class:`QVizMdiSubWindow`
        never sees its close box. Mixing in :class:`QVizClosableWindow` is what
        routes that box to the same rule the *Windows* menu follows -- hide, unless
        ``Close_button_deletes`` says the box means close.
        """
        return self._api()

    def create_menu(self):

        # Main menu bar
        self.menuBar = QMenuBar(self)

        menu_file = self.menuBar.addMenu('File')
        #TODO m_exit = menu_file.Append(wx.ID_EXIT, "Exit\tCtrl-X", "Exit")
        exitAction = QAction('Exit', self)
        # exitAction.triggered.connect(self.close)
        exitAction.triggered.connect(self.on_exit)
        menu_file.addAction(exitAction)

        menu_help = self.menuBar.addMenu('Help')
        #TODO m_about = menu_help.Append(wx.ID_ABOUT, "About\tF1", "About the demo")
        aboutAction = QAction('About', self)
        aboutAction.triggered.connect(self.on_about)
        menu_help.addAction(aboutAction)

        # Set menu bar
        self.setMenuBar(self.menuBar)

    def create_main_panel(self):
        """ Creates the main panel with all the controls on it:
             * mpl canvas
             * mpl navigation toolbar
             * Control panel for interaction
        """
        self.panel = self.mainWidget

        # Create the mpl Figure and FigCanvas objects.
        # 100 dots-per-inch
        self.dpi = 110
        self.fig = Figure(dpi=self.dpi)
        # self.fig = Figure(figsize=(5, 3))
        # Set canvas containing plots
        self.canvas = FigCanvas(self.fig)

        self.fig.subplots_adjust(left=0.08, right=0.99, bottom=0.1, top=0.9, \
                                 wspace=0.3, hspace=0.0)

        self.fig.suptitle('Equilibrium' \
                        + '       ' + 'URI ' + self.uri \
                        , fontsize=fontsize_title)

        # Since we have only one plot, we can use add_axes
        # instead of add_subplot, but then the subplot
        # configuration tool in the navigation toolbar wouldn't
        # work.

        # For semi-automatic configuration...
        #self.numAxes = (nrow*ncol + 1)
        #self.axes    = [None]*self.numAxes
        #for nplt in range(nrow*ncol):
        #    print('nplt =', nplt)
        #    self.axes[nplt] = self.fig.add_subplot(nrow, ncol, nplt+1)

        grid_subp    = matplotlib.gridspec.GridSpec(6, 3)
        self.numAxes = 14
        self.axes    = [None]*self.numAxes
        self.pltaxv  = [None]*6

        # 1 column
        # Ip
        self.axes[0] = self.fig.add_subplot(grid_subp[0, 0])
        # q95 and q_axis
        self.axes[1] = self.fig.add_subplot(grid_subp[1, 0], sharex=self.axes[0])
        # li3
        self.axes[2] = self.fig.add_subplot(grid_subp[2, 0], sharex=self.axes[0])
        # w_mhd
        self.axes[3] = self.fig.add_subplot(grid_subp[3, 0], sharex=self.axes[0])
        # mag ax R
        self.axes[4] = self.fig.add_subplot(grid_subp[4, 0], sharex=self.axes[0])
        # mag ax Z
        self.axes[5] = self.fig.add_subplot(grid_subp[5, 0], sharex=self.axes[0])

        # 2 column
        # Psi 2D
        self.axes[6] = self.fig.add_subplot(grid_subp[:4, 1])
        # q
        self.axes[7] = self.fig.add_subplot(grid_subp[5, 1])

        # 3 column
        # elong
        self.axes[8]  = self.fig.add_subplot(grid_subp[0, 2], xticklabels=[])
        # triang
        self.axes[9]  = self.fig.add_subplot(grid_subp[1, 2], xticklabels=[])
        # j_tor
        self.axes[10] = self.fig.add_subplot(grid_subp[2, 2], xticklabels=[])
        # Pressure
        self.axes[11] = self.fig.add_subplot(grid_subp[3, 2], xticklabels=[])
        # ff'
        self.axes[12] = self.fig.add_subplot(grid_subp[4, 2], xticklabels=[])
        # P'
        self.axes[13] = self.fig.add_subplot(grid_subp[5, 2])

        # Set checkbox to enable/disable grid in plots
        self.cb_grid = QCheckBox('Grid', self.panel)
        self.cb_grid.setChecked(False)
        self.cb_grid.setObjectName("GridCheckBox")
        self.cb_grid.setText("Enable Grid")
        self.cb_grid.stateChanged.connect(self.on_cb_grid)

        # Set time value text box
        self.textbox = QLineEdit(self.panel)
        self.textbox.setObjectName("TimeTextBox")
        self.textbox.returnPressed.connect(self.on_text_enter)

        self.drawButtonRun = QPushButton("Run", self.panel)
        self.drawButtonRun.clicked.connect(self.on_draw_buttonRun)
        # Set a flag to mark the status if the run is operating
        self.runIsActive = False

        self.drawButtonStop = QPushButton("Stop", self.panel)
        self.drawButtonStop.clicked.connect(self.on_draw_buttonStop)

        # Set time slider
        self.slider_time = QSlider(QtCore.Qt.Horizontal, self.panel)
        self.slider_time.setValue(0)
        self.slider_time.setMinimum(0)
        self.slider_time.setMaximum(self.lenArrTimes-1)
        # self.slider_time.adjustSize()
        self.slider_time.setMinimumWidth(600)

        # Set slider event handling
        self.slider_time.valueChanged.connect(self.on_slider)
        # self.slider_time.sliderMoved.connect(self.on_slider_track)
        self.slider_time.sliderReleased.connect(self.on_slider_time)

        self.textbox_label = QLabel('Time value to draw (press enter)',
                                    self.panel)

        # Create the navigation toolbar, tied to the canvas
        self.toolbar = NavigationToolbar(self.canvas, self.panel)

        # Set vertical box layout
        self.vboxLayout = QVBoxLayout(self.mainWidget)
        # Add canvas to box layout of the main widget
        self.vboxLayout.addWidget(self.canvas)
        self.vboxLayout.addWidget(self.toolbar)
        self.vboxLayout.addSpacing(20)

        # Add widget for buttons etc.
        self.interface_widget = QWidget(self.panel)
        # Add horizontal layout
        self.hboxLayout = QHBoxLayout(self.interface_widget)
        # Add buttons etc.
        self.hboxLayout.addWidget(self.slider_time)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.drawButtonRun)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.drawButtonStop)
        self.hboxLayout.addSpacing(3)
        self.hboxLayout.addWidget(self.cb_grid)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.textbox_label)
        self.hboxLayout.addSpacing(10)
        self.hboxLayout.addWidget(self.textbox)
        self.hboxLayout.addSpacing(10)

        self.vboxLayout.addWidget(self.interface_widget)

    def create_status_bar(self):
        # self.statusBar = self.CreateStatusBar()
        self.statusBar = QStatusBar()
        self.setStatusBar(self.statusBar)

    def draw_figure(self):
        """ Draws figure
        """

        sliderValue = int(round(self.slider_time.value()))
        # sliderValue = 0

        print('In draw_figure, self.slider_time.value = ', sliderValue)

        self.axes[0].plot(self.timeEquiIDS, self.Ip)
        self.axes[0].set_ylabel('Ip [kA]', fontsize=fontsize_requested)

        self.axes[1].plot(self.timeEquiIDS, self.q95, label='q95')
        self.axes[1].plot(self.timeEquiIDS, self.q_axis, \
                          color='g', linestyle='--', label='q_axis')
        self.axes[1].set_ylabel('q', fontsize=fontsize_requested)
        self.axes[1].legend(loc=1, fontsize=fontsize_requested)

        self.axes[2].plot(self.timeEquiIDS, self.li_3)
        self.axes[2].set_ylabel('li3', fontsize=fontsize_requested)

        self.axes[3].plot(self.timeEquiIDS, self.w_mhd)
        self.axes[3].set_ylabel('Wmhd [kJ]', fontsize=fontsize_requested)

        self.axes[4].plot(self.timeEquiIDS, self.mag_ax_R)
        self.axes[4].set_ylabel('Ax R [m]', fontsize=fontsize_requested)

        self.axes[5].plot(self.timeEquiIDS, self.mag_ax_Z)
        self.axes[5].set_xlabel('Time [s]', fontsize=fontsize_requested)
        self.axes[5].set_ylabel('Ax Z [m]', fontsize=fontsize_requested)

        for it_ax in range(6):
            self.pltaxv[it_ax] = \
                 self.axes[it_ax].axvline(self.timeEquiIDS[sliderValue], \
                 color='r', linestyle='--')
            self.axes[it_ax].label_outer()

        if len(self.triKnots) > 0:
            self.axes[6].tricontour(self.RNodes, self.ZNodes, self.triKnots, \
                                    self.Psi_val[sliderValue], \
                                    colors='#1f77b4', \
                                    linestyles='solid', linewidths=0.7, \
                                    levels=self.levels1_requested[sliderValue, :])
        self.plt6a, = self.axes[6].plot(self.boundPlasma[sliderValue, 0, :], \
                                        self.boundPlasma[sliderValue, 1, :], 'r')
        self.plt6b, = self.axes[6].plot(self.magAxis[sliderValue, 0], \
                                        self.magAxis[sliderValue, 1], \
                                        '+r', markersize=15)
        self.plt6c, = self.axes[6].plot(self.xPoint[sliderValue, 0], \
                                        self.xPoint[sliderValue, 1], \
                                        'x', color='k', markersize=20)
        self.plt6d, = self.axes[6].plot(self.wall[0, :], \
                                        self.wall[1, :], '-k', linewidth=2)
        self.axes[6].set(aspect=1)
        self.axes[6].set_title('Psi with B0='+ \
                      '{:.3f}'.format(float(self.b0[sliderValue]))+ \
                      ' [T] at R0=' + '{:.3f}'.format(float(self.r0)) + ' [m]', \
                      fontsize=fontsize_requested)
        self.axes[6].set_xlabel('R [m]', fontsize=fontsize_requested)
        self.axes[6].set_ylabel('Z [m]', fontsize=fontsize_requested)

        #if (not self.boolOnTextEnter):
        self.timeText = self.axes[7].set_title('Time = ' \
                                        + str(self.timeEquiIDS[sliderValue]), \
                                        fontsize=fontsize_title)
        #else:
        #    self.timeText.set_text('')

        self.plt7, = self.axes[7].plot(self.prof_1d[sliderValue, 0], \
                                       self.prof_1d[sliderValue, 1])
        self.axes[7].axhline(1, color='k', linestyle='--')
        self.axes[7].set_xlabel(self.rho_tor_label[sliderValue], fontsize=fontsize_requested)
        self.axes[7].set_ylabel('q', fontsize=fontsize_requested)

        self.plt8, = self.axes[8].plot(self.prof_1d[sliderValue, 0], \
                                       self.prof_1d[sliderValue, 2])
        self.axes[8].set_ylabel('elong', fontsize=fontsize_requested)

        self.plt9a, = self.axes[9].plot(self.prof_1d[sliderValue, 0], \
                                        self.prof_1d[sliderValue, 3], \
                                        label='triang up')
        self.plt9b, = self.axes[9].plot(self.prof_1d[sliderValue, 0], \
                                        self.prof_1d[sliderValue, 4], \
                                        label='triang low', color='g', \
                                        linestyle='--')
        self.axes[9].set_ylabel('triang', fontsize=fontsize_requested)
        self.axes[9].legend(loc=1, fontsize=fontsize_requested)

        self.plt10, = self.axes[10].plot(self.prof_1d[sliderValue, 0], \
                                         self.prof_1d[sliderValue, 5])
        self.axes[10].set_ylabel('jtor [MA/m2]', fontsize=fontsize_requested)

        self.plt11, = self.axes[11].plot(self.prof_1d[sliderValue, 0], \
                                         self.prof_1d[sliderValue, 6])
        self.axes[11].set_ylabel('P [kPa]', fontsize=fontsize_requested)

        self.plt12, = self.axes[12].plot(self.prof_1d[sliderValue, 0], \
                                         self.prof_1d[sliderValue, 7])
        self.axes[12].set_ylabel('ff\'', fontsize=fontsize_requested)

        self.plt13, = self.axes[13].plot(self.prof_1d[sliderValue, 0], \
                                         self.prof_1d[sliderValue, 8])
        self.axes[13].set_ylabel('P\'', fontsize=fontsize_requested)
        self.axes[13].yaxis.set_major_formatter(tick.FormatStrFormatter('%2.0e'))
        self.axes[13].set_xlabel(self.rho_tor_label[sliderValue], fontsize=fontsize_requested)

        for it_ax in range(8, (self.numAxes - 1)):
            self.axes[it_ax].set_xticklabels([])

        for it_ax in range(self.numAxes):
            for label in (self.axes[it_ax].get_xticklabels() + \
                          self.axes[it_ax].get_yticklabels()):
                label.set_fontsize(fontsize_req_ticks)

        self.canvas.draw()


    def update_figure(self):
        """ Updates the figure
        """

        sliderValue = int(round(self.slider_time.value()))
        #print('self.slider_time.value = ', sliderValue)

        #self.timeText.set_text('Time = ' + str(self.timeEquiIDS[sliderValue]))

        self.axes[6].cla()
        if len(self.triKnots) > 0:
            self.axes[6].tricontour(self.RNodes, self.ZNodes, self.triKnots, \
                                    self.Psi_val[sliderValue], \
                                    colors='#1f77b4', \
                                    linestyles='solid', linewidths=0.7, \
                                    levels=self.levels1_requested[sliderValue, :])
        self.axes[6].plot(self.boundPlasma[sliderValue, 0, :], \
                          self.boundPlasma[sliderValue, 1, :], 'r')
        self.axes[6].plot(self.magAxis[sliderValue, 0], \
                          self.magAxis[sliderValue, 1], \
                          '+r', markersize=15)
        self.axes[6].plot(self.xPoint[sliderValue, 0], \
                          self.xPoint[sliderValue, 1], \
                          'x', color='k', markersize=20)
        self.axes[6].plot(self.wall[0, :], \
                          self.wall[1, :], '-k', linewidth=2)
        self.axes[6].set(aspect=1)
        self.axes[6].set_title('Psi with B0='+ \
                      '{:.3f}'.format(float(self.b0[sliderValue]))+ \
                      ' [T] at R0=' + '{:.3f}'.format(float(self.r0)) + ' [m]', \
                      fontsize=fontsize_requested)
        self.axes[6].set_xlabel('R [m]', fontsize=fontsize_requested)
        self.axes[6].set_ylabel('Z [m]', fontsize=fontsize_requested)

        for label in (self.axes[6].get_xticklabels() + \
                      self.axes[6].get_yticklabels()):
            label.set_fontsize(fontsize_req_ticks)

        if (self.cb_grid.isChecked()):
            self.axes[6].minorticks_on()
            # The visibility is given positionally. Measured on matplotlib
            # 3.11.2: with any other keyword present, `Axes.grid` forwards `b`
            # into the tick parameters and answers `ValueError: keyword grid_b
            # is not recognized`, so this branch took the whole redraw down with
            # it -- `canvas.draw` is never reached, and the picture stays stale.
            self.axes[6].grid(True, which='major', linestyle='-', \
                              linewidth=0.5)
            self.axes[6].grid(True, which='minor', linestyle=':', \
                              linewidth=0.2)

        #if (not self.boolOnTextEnter):
        self.timeText = self.axes[7].set_title('Time = ' \
                                        + str(self.timeEquiIDS[sliderValue]), \
                                        fontsize=fontsize_title)
        #else:
        #    self.timeText.set_text('')

        self.plt7.set_data(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 1])
        self.axes[7].relim()
        self.axes[7].autoscale_view(scalex=False)
        self.axes[7].set_xlabel(self.rho_tor_label[sliderValue], \
                                fontsize=fontsize_requested)

        self.plt8.set_data(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 2])
        self.axes[8].relim()
        self.axes[8].autoscale_view(scalex=False)

        self.plt9a.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 3])
        self.plt9b.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 4])
        self.axes[9].relim()
        self.axes[9].autoscale_view(scalex=False)

        self.plt10.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 5])
        self.axes[10].relim()
        self.axes[10].autoscale_view(scalex=False)

        self.plt11.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 6])
        self.axes[11].relim()
        self.axes[11].autoscale_view(scalex=False)

        self.plt12.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 7])
        self.axes[12].relim()
        self.axes[12].autoscale_view(scalex=False)

        self.plt13.set_data(self.prof_1d[sliderValue, 0], \
                            self.prof_1d[sliderValue, 8])
        self.axes[13].relim()
        self.axes[13].autoscale_view(scalex=False)
        self.axes[13].set_xlabel(self.rho_tor_label[sliderValue], \
                                 fontsize=fontsize_requested)

        # A vertical line carries two points, and matplotlib 3.11.2 refuses a
        # bare number: measured, `set_xdata(scalar)` answers `RuntimeError: x
        # must be a sequence`, which used to end this method before `canvas.draw`
        # and leave the window showing the previous slice.
        for it_ax in range(6):
            self.pltaxv[it_ax].set_xdata([self.timeEquiIDS[sliderValue]] * 2)

        self.canvas.draw()
        self.canvas.show()

    def draw_figure_on_text(self):
        """ Draws figure when enter on text
        """

        sliderValue = int(round(self.slider_time.value()))
        print('In draw_figure, self.slider_time.value = ', sliderValue)

        if (self.nt_line_color == 0):
            self.axes[0].plot(self.timeEquiIDS, self.Ip, 'k')
            self.axes[0].set_ylabel('Ip [kA]', fontsize=fontsize_requested)

            self.axes[1].plot(self.timeEquiIDS, self.q95, 'k', label='q95')
            self.axes[1].plot(self.timeEquiIDS, self.q_axis, \
                              color='k', \
                              linestyle='--', label='q_axis')
            self.axes[1].set_ylabel('q', fontsize=fontsize_requested)
            self.axes[1].legend(loc=1, fontsize=fontsize_requested)

            self.axes[2].plot(self.timeEquiIDS, self.li_3, 'k')
            self.axes[2].set_ylabel('li3', fontsize=fontsize_requested)

            self.axes[3].plot(self.timeEquiIDS, self.w_mhd, 'k')
            self.axes[3].set_ylabel('Wmhd [kJ]', fontsize=fontsize_requested)

            self.axes[4].plot(self.timeEquiIDS, self.mag_ax_R, 'k')
            self.axes[4].set_ylabel('Ax R [m]', fontsize=fontsize_requested)

            self.axes[5].plot(self.timeEquiIDS, self.mag_ax_Z, 'k')
            self.axes[5].set_xlabel('Time [s]', fontsize=fontsize_requested)
            self.axes[5].set_ylabel('Ax Z [m]', fontsize=fontsize_requested)

            for it_ax in range(6):
                self.axes[it_ax].label_outer()
                for label in (self.axes[it_ax].get_xticklabels() + \
                              self.axes[it_ax].get_yticklabels()):
                    label.set_fontsize(fontsize_req_ticks)

        color_index = self.nt_line_color % len(self.line_color)
        #print('color_index =', color_index)

        for it_ax in range(6):
            self.pltaxv[it_ax] = \
                 self.axes[it_ax].axvline(self.timeEquiIDS[sliderValue], \
                 color=self.line_color[color_index], linestyle='--')

        self.axes[6].plot(self.boundPlasma[sliderValue, 0, :], \
                          self.boundPlasma[sliderValue, 1, :], \
                          color=self.line_color[color_index], \
                          label='t='+str(self.timeEquiIDS[sliderValue]))
        self.axes[6].plot(self.magAxis[sliderValue, 0], \
                          self.magAxis[sliderValue, 1], \
                          color=self.line_color[color_index], \
                          marker='+', markersize=15)
        self.axes[6].plot(self.xPoint[sliderValue, 0], \
                          self.xPoint[sliderValue, 1], \
                          color=self.line_color[color_index], \
                          marker='x', markersize=20)
        if (self.nt_line_color == 0):
            self.axes[6].plot(self.wall[0, :], \
                                        self.wall[1, :], '-k', linewidth=2)
        self.axes[6].set(aspect=1)
        self.axes[6].set_xlabel('R [m]', fontsize=fontsize_requested)
        self.axes[6].set_ylabel('Z [m]', fontsize=fontsize_requested)
        self.axes[6].legend(loc=1, fontsize=fontsize_requested)

        self.axes[7].plot(self.prof_1d[sliderValue, 0], \
                          self.prof_1d[sliderValue, 1], \
                          color=self.line_color[color_index])
        self.axes[7].axhline(1, color='k', linestyle='--')
        self.axes[7].set_xlabel(self.rho_tor_label[sliderValue], fontsize=fontsize_requested)
        self.axes[7].set_ylabel('q', fontsize=fontsize_requested)

        self.axes[8].plot(self.prof_1d[sliderValue, 0], \
                          self.prof_1d[sliderValue, 2], \
                          color=self.line_color[color_index])
        self.axes[8].set_ylabel('elong', fontsize=fontsize_requested)

        self.axes[9].plot(self.prof_1d[sliderValue, 0], \
                          self.prof_1d[sliderValue, 3], \
                          color=self.line_color[color_index], \
                          label='triang up')
        self.axes[9].plot(self.prof_1d[sliderValue, 0], \
                          self.prof_1d[sliderValue, 4], \
                          color=self.line_color[color_index], \
                          label='triang low', \
                          linestyle='--')
        self.axes[9].set_ylabel('triang', fontsize=fontsize_requested)
        if (self.nt_line_color == 0):
            self.axes[9].legend(loc=1, fontsize=fontsize_requested)

        self.axes[10].plot(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 5], \
                           color=self.line_color[color_index])
        self.axes[10].set_ylabel('jtor [MA/m2]', fontsize=fontsize_requested)

        self.axes[11].plot(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 6], \
                           color=self.line_color[color_index])
        self.axes[11].set_ylabel('P [kPa]', fontsize=fontsize_requested)

        self.axes[12].plot(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 7], \
                           color=self.line_color[color_index])
        self.axes[12].set_ylabel('ff\'', fontsize=fontsize_requested)

        self.axes[13].plot(self.prof_1d[sliderValue, 0], \
                           self.prof_1d[sliderValue, 8], \
                           color=self.line_color[color_index])
        self.axes[13].set_ylabel('P\'', fontsize=fontsize_requested)
        self.axes[13].yaxis.set_major_formatter(tick.FormatStrFormatter('%2.0e'))
        self.axes[13].set_xlabel(self.rho_tor_label[sliderValue], fontsize=fontsize_requested)

        for it_ax in range(8, (self.numAxes - 1)):
            self.axes[it_ax].set_xticklabels([])

        for it_ax in range(6, self.numAxes):
            for label in (self.axes[it_ax].get_xticklabels() + \
                          self.axes[it_ax].get_yticklabels()):
                label.set_fontsize(fontsize_req_ticks)

        self.canvas.draw()

    def update_time_line(self):
        ''' Updates vertical time line
        '''
        sliderValue = int(round(self.slider_time.value()))

        for it_ax in range(6):
            self.pltaxv[it_ax].set_xdata([self.timeEquiIDS[sliderValue]] * 2)

        self.canvas.draw()

    def on_cb_grid(self, event=None):
        if (self.cb_grid.isChecked()):
            for it_ax in range(self.numAxes):
                self.axes[it_ax].minorticks_on()
                # Positional, as in `update_figure`: the `b=` spelling is refused
                # by matplotlib 3.11.2 as soon as another keyword follows it.
                self.axes[it_ax].grid(True, which='major', linestyle='-', \
                                      linewidth=0.5)
                self.axes[it_ax].grid(True, which='minor', linestyle=':', \
                                      linewidth=0.2)
        else:
            for it_ax in range(self.numAxes):
                self.axes[it_ax].minorticks_off()
                self.axes[it_ax].grid(False)
        self.canvas.draw()

    def on_text_enter(self, event=None):
        if (self.redraw_timer.isActive()):
            self.redraw_timer.stop()
        str_in = self.textbox.text()
        dataTimes_in = list(map(float, str_in.split()))
        # If no data in text entry
        if (not dataTimes_in):
            for it_ax in range(self.numAxes):
                self.axes[it_ax].cla()
            if (self.cb_grid.isChecked()):
                self.on_cb_grid.stateChanged.emit()
            self.boolOnTextEnter = False
            self.slider_time.setValue(0)
            self.draw_figure()
            return
        if (not self.boolOnTextEnter):
            for it_ax in range(self.numAxes):
                self.axes[it_ax].cla()
            if (self.cb_grid.isChecked()):
                self.on_cb_grid.stateChanged.emit()
            self.dataTimes_old = dataTimes_in
            self.dataTimes     = dataTimes_in
            self.boolOnTextEnter = True
            self.nt_line_color = 0
        else:
            self.dataTimes = []
            for valT in dataTimes_in:
                if (not valT in self.dataTimes_old):
                    self.dataTimes.append(valT)
                    self.dataTimes_old.append(valT)
            # If no new data
            if (not self.dataTimes):
                # If double click with one time: draw new image and return
                if (len(self.dataTimes_old) == 1):
                    for it_ax in range(self.numAxes):
                        self.axes[it_ax].cla()
                    if (self.cb_grid.isChecked()):
                        self.on_cb_grid.stateChanged.emit()
                    self.boolOnTextEnter = False
                    idxTime = \
                     (np.abs(self.timeEquiIDS-self.dataTimes_old[0])).argmin()
                    print('idxTime in old==1 =', idxTime)
                    self.slider_time.setValue(idxTime)
                    self.draw_figure()
                    return
                # If some time entries are removed from text:
                # redraw image (clean axes)
                if (len(self.dataTimes_old) > len(dataTimes_in)):
                    print('old > new')
                    for it_ax in range(self.numAxes):
                        self.axes[it_ax].cla()
                    if (self.cb_grid.isChecked()):
                        self.on_cb_grid.stateChanged.emit()
                    self.dataTimes_old = dataTimes_in
                    self.dataTimes     = dataTimes_in
                    self.nt_line_color = 0
        #print('self.dataTimes =', self.dataTimes)
        if (self.dataTimes):
            for varTime in self.dataTimes:
                idxTime = (np.abs(self.timeEquiIDS-varTime)).argmin()
                print('idxTime =', idxTime)
                self.slider_time.setValue(idxTime)
                self.draw_figure_on_text()
                self.nt_line_color += 1

    def on_draw_buttonRun(self, event=None):
        # Update the run status
        self.runIsActive = True
        if (self.redraw_timer.isActive()):
            pass
        else:
            if (self.boolOnTextEnter):
                self.boolOnTextEnter = False
                for it_ax in range(self.numAxes):
                    self.axes[it_ax].cla()
                if (self.cb_grid.isChecked()):
                    self.on_cb_grid.stateChanged.emit()
                self.draw_figure()
            self.it_data = int(round(self.slider_time.value()))
            self.redraw_timer.start(400)

    def on_draw_buttonStop(self, event=None):
        # Update the run status
        self.runIsActive = False
        self.redraw_timer.stop()

    def on_redraw_timer(self, event=None):
        self.slider_time.setValue(self.it_data)
        self.update_figure()
        self.it_data += 1
        self.it_data %= self.lenArrTimes
        #print('self.it_data =', self.it_data)

    def on_slider(self, event=None):
        """Run either on_slider_time or on_slider_track routines,
        depending how the slider is moved.
        """

        if self.slider_time.isSliderDown() == True:
            self.on_slider_track()
        elif self.runIsActive != True:
            # Only if 'run' is not running
            # (otherwise the run operation will be interrupted)
            self.on_slider_time()

    def on_slider_time(self, event=None):
        """Redraw ALL plots for current slider time value.
        """
        if (self.redraw_timer.isActive()):
            self.redraw_timer.stop()
        if (self.boolOnTextEnter):
            self.boolOnTextEnter = False
            for it_ax in range(self.numAxes):
                self.axes[it_ax].cla()
            if (self.cb_grid.isChecked()):
                self.on_cb_grid.stateChanged.emit()
            self.draw_figure()
        else:
            self.update_figure()

    def on_slider_track(self, event=None):
        """Redraw only time track plot for current slider time value.
        """
        if (self.redraw_timer.isActive()):
            self.redraw_timer.stop()
            self.update_time_line()
        else:
            self.update_time_line()

    def on_pick(self, event=None):
        # The event received here is of the type
        # matplotlib.backend_bases.PickEvent
        #
        # It carries lots of information, of which we're using
        # only a small amount here.
        #
        box_points = event.artist.get_bbox().get_points()
        msg = "You've clicked on a bar with coords:\n %s" % box_points

        dlg = QMessageBox(self.panel)
        dlg.setText(msg)
        # dlg.setInformativeText("...")
        dlg.setDefaultButton(QMessageBox.Ok)
        dlg.setWindowTitle("Click")
        dlg.setWindowModality(QtCore.Qt.ApplicationModal)
        dlg.exec_()
        dlg.close()

    def on_exit(self, event=None):
        self.redraw_timer.stop()
        self.close()

    def on_about(self, event=None):
        """Set 'About' dialog."""
        msg = \
            ''' VACTH-EQUINOX results visualization using PyQt5 with Matplotlib:

                * Drag the Slider to explore time
                * Click on Run to animate the equilibrium plots
                * Use the Text Box to compare multiple times
                * Show or hide the grid
                * Save plot to a file (png, jpeg, pdf...) using
                    the Matplotlib Navigation Bar located on top     '''

        dlg = QMessageBox(self.panel)
        dlg.setText(msg)
        # dlg.setInformativeText("...")
        dlg.setDefaultButton(QMessageBox.Ok)
        dlg.setWindowTitle("About")
        dlg.setWindowModality(QtCore.Qt.ApplicationModal)
        dlg.exec_()
        dlg.close()


class equilibriumcharts(VizPlugin):

    def __init__(self):
        self.frame = None
        # Offered on the `equilibrium` IDS, and nowhere else: the question it
        # answers is about the equilibrium, so it is declared once and not tested
        # under every node the gesture reaches.
        self.SCOPE = QVizPluginScope(IDS, ids=('equilibrium',))
        self.ACTIONS = (
            QVizPluginAction(
                0,
                'Equilibrium overview...',
                run=self.draw,
                description=('Equilibrium plugin allows to plot magnetic '
                             'surfaces, separatrix and other equilibrium '
                             'quantities as a function of time and space, read '
                             'from the occurrence of the equilibrium and wall '
                             'IDSs the line was offered on.\n'
                             'The window answers: the matplotlib navigation '
                             'toolbar; a time slider and a time value box, '
                             'updating all the plots; a Run / Stop pair '
                             'animating through the time slices; an '
                             '"Enable Grid" checkbox laying a grid on every '
                             'plot.\n'
                             'Jorge Morales (jorge.morales2@cea.fr); '
                             'Eli Bendersky; Ludovic Fleury; Dejan Penko. '
                             'License: this code is in the public domain')),
        )

    def draw(self, context):
        """Draw the equilibrium chart, from the IDS it was offered on.

        `context` carries the api, the case it was offered from, and the node it
        was offered on. `answers` is in `context.answers`, and from the menu it is
        None -- nothing has been asked, and an entry that asks nothing re-asks
        nothing, whatever the user was about to do.
        """
        # The key is taken before the window is built and handed to the registry
        # only once it exists: `FigureKeyFor` reads the registry, so a refused
        # run (a case missing what this plugin needs) costs nothing and the next
        # run is handed the same number. Registered, the window is reachable from
        # the *Windows* menu and its *Delete* sub-menu like measured before, when
        # `figureframes` stayed empty and the only way out of a window was its
        # own Exit entry, while each new click on the menu built another one on
        # top of the previous.
        #
        # A second call of this entry on a window that already stands gets that
        # window back on the screen, not a second chart of the same case: the
        # caller (the agent's `run_plugin`) found the window by the stamp this
        # entry leaves on the frame and handed its key with `reuse`. A session
        # replay is not a reuse -- it names the key its file gave the window and
        # means to build it.
        if context.answers is not None and context.answers.reuse:
            standing = context.api.figureframes.get(context.answers.figureKey)
            if standing is not None:
                self.frame = standing
                context.api.setWindowVisible(standing, True)
                standing.raise_()
                standing.activateWindow()
                logging.getLogger(context.view.dataSource.uri).info(
                    'The Equilibrium chart of this case is already open: %s is '
                    'put back on the screen instead of drawing a second chart.'
                    % context.answers.figureKey)
                return
        figureKey = context.api.FigureKeyFor(FigureTypes.EQUILIBRIUMPLOTTYPE,
                                             None if context.answers is None
                                             else context.answers.figureKey)
        # The occurrence of `equilibrium` is the one the line was offered on
        # -- the node it was clicked on, or the answer a session or a tool
        # call already gave -- and the stamp below carries the same number
        # the window reads, so a replay puts the chart back on the
        # occurrence it drew. The `wall` occurrence is the first the case
        # holds: the limiter is the case's geometry, not a per-equilibrium
        # choice.
        occurrence = occurrenceToDraw(context, 'equilibrium')
        wall_held = context.view.occurrencesOf('wall')
        wall_occurrence = wall_held[0] if wall_held else 0
        # The case this window serves is registered before the frame is, the
        # way the Profiles panel does it: `AddNodeToFigure` rewrites the title
        # of a registered frame, so the order keeps the heading this window sets
        # itself, and the node of a window that draws no curve of its own is
        # `None` -- what the panel already carries. With it, the *Windows*
        # menu lists the window in the case's group, and the case's gestures
        # -- *Close this case*, *Show only this case* -- reach it instead of
        # leaving it at the top level of the menu, alive after the case is
        # closed and uncloseable by any line of it.
        idsName = context.node.getIDSName()
        self.frame = PlotFrame(context.node, context.api,
                               parent=context.view,
                               title=figureKey, fromIds=idsName,
                               occurrence=occurrence,
                               wall_occurrence=wall_occurrence)
        uri = context.view.dataSource.uri
        context.api.AddNodeToFigure(figureKey,
                                    context.view.dataSource.dataKey2(figureKey),
                                    (uri, None))
        context.api.figureframes[figureKey] = self.frame
        # What a session needs to put this window back: measured, the frame
        # answers neither its key nor its entry, and `mdiWindowOf` answers None --
        # it is a top-level window parented to the shot view, so its place in the
        # file is the case of that view, not an MDI geometry.
        self.frame.pluginWindow = QVizPluginWindow(
            uri=self.frame.uri, plugin='equilibriumcharts',
            entry=0, ids=idsName, occurrence=occurrence)
        self.frame.show()
