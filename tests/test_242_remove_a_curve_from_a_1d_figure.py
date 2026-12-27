# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Taking one curve off a 1D figure from its right-click menu.

`QVizCurvePlot.removeCurve` and the agent's `remove_curve` existed before
this row, but a user at the window had no way to ask for either: the
ViewBox menu offered the errors, *Configure Plot*, the report and the
plugins, and nothing about the curves themselves. The *Remove curve*
sub-menu lists each curve by the name its legend gives it, rebuilt on
every opening, and taking a curve off takes it out of `figToNodes` too --
the record a session is saved from -- so it does not come back on a
restore. The window stays open when its last curve goes.
"""

import pytest

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
    import QVizPlotOneNode
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

IDS_NAME = 'magnetics'
OCCURRENCE = 0
FIRST = 'magnetics/flux_loop(0)/flux/data'
SECOND = 'magnetics/bpol_probe(0)/field/data'

pytestmark = [pytest.mark.ui]


@pytest.fixture(scope='module')
def session(qapp):
    """One shot view of the reference case, with `magnetics` loaded in it."""
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')

    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API

    api = Viz_API()
    source = QVizDataSourceFactory().create(uri)
    source.dd_version = CASE_DATA_DICTIONARY_VERSION
    frame = api.CreateDataTree(source)
    view = frame.dataTreeView
    ownership.keep(api)
    ownership.keep(view)
    ownership.keep(frame)
    QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                       occurrence=OCCURRENCE, asynch=False).execute()
    return {'view': view, 'api': api,
            'nodes': {node.getPath(): node for node in view.signalsList}}


def figureOf(session, paths=()):
    """A curve figure holding `paths`, drawn the way the shot view draws them."""
    frame = None
    for path in paths:
        frame = QVizPlotOneNode(dataTreeView=session['view'],
                                treeNode=session['nodes'][path],
                                intoFigureKey=None if frame is None
                                else frame.figureKey,
                                alongTime=True).execute()
        assert type(frame) is QVizCurvePlot
    return ownership.keep(frame)


def openRemoveMenu(frame):
    """The *Remove curve* sub-menu, refilled the way an opening refills it."""
    frame._removeMenu.aboutToShow.emit()
    return [action for action in frame._removeMenu.actions() if action.text()]


def legendTexts(frame):
    return [text.text
            for _, text in frame.pgPlotWidget.getPlotItem().legend.items]


def test_the_submenu_lists_each_curve_by_its_legend_name(session):
    frame = figureOf(session, [FIRST, SECOND])

    lines = openRemoveMenu(frame)

    assert [action.text() for action in lines[:-1]] == legendTexts(frame)
    assert lines[-1].text() == 'Remove all curves'


def test_the_submenu_is_rebuilt_when_a_curve_joins(session):
    frame = figureOf(session, [FIRST])
    assert [action.text() for action in openRemoveMenu(frame)][:-1] == \
        legendTexts(frame)

    QVizPlotOneNode(dataTreeView=session['view'],
                    treeNode=session['nodes'][SECOND],
                    intoFigureKey=frame.figureKey,
                    alongTime=True).execute()

    assert [action.text() for action in openRemoveMenu(frame)][:-1] == \
        legendTexts(frame)


def test_taking_a_curve_off_takes_only_that_one(session):
    frame = figureOf(session, [FIRST, SECOND])
    before = frame.curves()

    openRemoveMenu(frame)[0].trigger()

    assert frame.curveCount() == 1
    assert frame.curves() == [before[1]]
    assert legendTexts(frame) == [before[1].opts['name']]
    # The session is saved from figToNodes: the removed quantity must
    # not be in it any more, and the one left must still be.
    dic = session['api'].figToNodes[frame.figureKey]
    source = session['view'].dataSource
    assert source.dataKey(session['nodes'][FIRST]) not in dic
    assert source.dataKey(session['nodes'][SECOND]) in dic


def test_removing_all_curves_keeps_the_window_open(session):
    frame = figureOf(session, [FIRST, SECOND])

    openRemoveMenu(frame)[-1].trigger()

    assert frame.curveCount() == 0
    assert session['api'].figureframes[frame.figureKey] is frame
    assert not session['api'].figToNodes.get(frame.figureKey)
    assert not openRemoveMenu(frame)
    assert not frame._removeMenu.isEnabled()


def test_a_removed_curve_takes_its_error_bars_with_it(session):
    frame = figureOf(session, [FIRST, SECOND])
    frame.errors.showErrorBars(step=1)
    if not frame.errors.bars:
        pytest.skip('this case holds no error field for these curves')
    bars_before = len(frame.errors.bars)

    openRemoveMenu(frame)[0].trigger()

    # Only the curves still held are redrawn under bars, and every bar
    # the figure still claims is actually in the view box.
    assert len(frame.errors.bars) <= bars_before
    assert all(bar in frame.pgPlotWidget.getViewBox().scene().items()
               for bar in frame.errors.bars)
