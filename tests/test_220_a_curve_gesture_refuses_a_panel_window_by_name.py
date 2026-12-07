# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A curve gesture asked of a window of panels is refused by name.

The mirror of `test_219`, and the hole beside it: `plot_one` (and the two
instant reads, which share `QVizPlotOneNode.frameFor`) took **any** open
figure the `into_figure_key` named and handed the node to it. Asked of a
Table or a Stacked Plot View, the frame went on to `draw`, which calls
`frame.plot(...)` with the curve kwargs a window of panels does not take --
a `TypeError` out of the call, logged and wrapped into "could not be drawn",
with nothing in it saying what the window is or which gesture fills it.

The refusal is in `frameFor`, the one place all three curve gestures and the
GUI's "Plot to an open figure" entries pass through: a table or a stacked
window named by a curve gesture is refused by name, saying what the window
is and that its panels are added with `plot(mode="table"/"stacked",
into_figure_key=...)` -- the merge of its own kind (`test_219`). A curve
window is answered as it stood, and a key no window answers keeps its own
refusal.

`plot_slice` and `plot_slices` carried their own kind check
(`hasattr(frame, 'pgPlotWidget')`) and keep it: it still answers the frames
that are neither curves nor panels, and the named refusal above now fires
first for the two panel windows.
"""

import pytest

from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode import \
    QVizPlotOneNode
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizStackedPlot import QVizStackedPlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizTablePlot import QVizTablePlot

from support import ownership


class StubNode:
    """The tree node the command is asked to draw."""

    def getName(self):
        return 'core_profiles.profiles_1d[0].electrons.temperature'

    def getParametrizedDataPath(self):
        return 'core_profiles.profiles_1d[i].electrons.temperature'

    def getData(self):
        return None


class StubDataSource:
    def __init__(self):
        self.uri = 'imas:hdf5?path=case-a'

    def dataKey(self, treeNode):
        return 'key/%s' % treeNode.getName()


class StubApi:
    def __init__(self, figureframes=None):
        self.figureframes = figureframes if figureframes is not None else {}


class StubView:
    """One shot view as the command reads it."""

    def __init__(self, api):
        self.imas_viz_api = api
        self.uri = 'imas:hdf5?path=case-a'
        self.selectedItem = None
        self.dataSource = StubDataSource()


def one_node(into_figure_key):
    api = StubApi()
    view = StubView(api)
    return QVizPlotOneNode(view, StubNode(), intoFigureKey=into_figure_key), \
        api


@pytest.mark.ui
def test_a_curve_refuses_a_table_window_by_name(qapp):
    """The field shape of the hole: `plot_one` into a Table Plot View. The
    refusal names the window, says what it is, and points at the gesture
    that fills it -- not a TypeError out of the draw."""
    frame = ownership.keep(QVizTablePlot(title='TablePlotView:1'))
    command, api = one_node('TablePlotView:1')
    api.figureframes['TablePlotView:1'] = frame
    with pytest.raises(ValueError,
                       match='is a table window, not a window of curves'):
        command.frameFor()


@pytest.mark.ui
def test_a_curve_refuses_a_stacked_window_by_name(qapp):
    """The same refusal for the stacked window, in its own word."""
    frame = ownership.keep(QVizStackedPlot(title='StackedPlotView:1'))
    command, api = one_node('StackedPlotView:1')
    api.figureframes['StackedPlotView:1'] = frame
    with pytest.raises(ValueError,
                       match='is a stacked window, not a window of curves'):
        command.frameFor()


@pytest.mark.ui
def test_a_curve_window_is_answered_as_it_stands(qapp):
    """The merge of the other kind is untouched: a curve window named by a
    curve gesture is the frame it is, the way it always was."""
    frame = ownership.keep(QVizCurvePlot(title='Plot1'))
    command, api = one_node('Plot1')
    api.figureframes['Plot1'] = frame
    assert command.frameFor() is frame


@pytest.mark.ui
def test_an_unknown_key_keeps_its_own_refusal(qapp):
    """A key no window answers names the key -- the refusal that was already
    there, unchanged."""
    command, api = one_node('Ghost9')
    with pytest.raises(ValueError, match='No open figure "Ghost9"'):
        command.frameFor()


@pytest.mark.ui
def test_the_command_returns_nothing_and_the_log_carries_the_name(
        qapp, caplog):
    """How the refusal reaches the agent: `execute` catches it, logs it in
    the case and answers None -- the gesture wraps that into "could not be
    drawn: <the named reason>". The name is in what the model reads either
    way."""
    frame = ownership.keep(QVizTablePlot(title='TablePlotView:1'))
    command, api = one_node('TablePlotView:1')
    api.figureframes['TablePlotView:1'] = frame
    with caplog.at_level('ERROR'):
        assert command.execute() is None
    assert 'is a table window' in caplog.text
    assert frame.panelCount() == 0, 'the refusal drew nothing into it'