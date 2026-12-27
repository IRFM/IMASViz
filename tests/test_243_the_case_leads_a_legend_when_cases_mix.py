# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The case of a trace leads its legend, once a figure mixes cases.

The window title already names every case a figure serves, but two curves
of the same path from two shots are two legends carrying one name. When a
1D figure, a table or a stacked window holds quantities from two or more
cases, each legend (and each panel title) is prefixed with the short label
of its own case -- `west 54924.6 — magnetics...` -- so the two curves can
be told apart where they are actually compared. A window of one case
spells no case at all, and taking the last curve of a case back strips the
prefixes from the legends that are left.
"""

import pytest

from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizDataSource.QVizIMASDataSource import caseLabel
from imasviz.VizGUI.VizGUICommands.VizDataLoading.QVizLoadOccurrence \
    import QVizLoadOccurrence
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode \
    import QVizPlotOneNode
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizCurvePlot import QVizCurvePlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizStackedPlot import QVizStackedPlot
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizTablePlot import QVizTablePlot
from imasviz.VizUtils import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip
from support import ownership

IDS_NAME = 'magnetics'
OCCURRENCE = 0
FLUX = 'magnetics/flux_loop(0)/flux/data'
SECOND_RUN = '5'


def otherRunUri(uri, run):
    """The same case, another run: the path form of the URI, last segment swapped."""
    head, _, path = uri.partition('?path=')
    if not head:
        return None
    parts = path.split('/')
    if len(parts) < 5 or parts[-1] == '':
        return None
    parts[-1] = run
    return head + '?path=' + '/'.join(parts)


@pytest.fixture(scope='module')
def twoCases(qapp):
    """Two shot views of the reference pulse, `magnetics` loaded in each."""
    uri = case_uri_or_skip()
    other = otherRunUri(uri, SECOND_RUN) if uri else None
    if uri is None or other is None:
        pytest.skip('the reference case is not on disk')

    QVizPreferences().build()
    from imasviz.Viz_API import Viz_API

    api = Viz_API()
    ownership.keep(api)
    views = {}
    for label, caseUri in (('first', uri), ('second', other)):
        source = QVizDataSourceFactory().create(caseUri)
        source.dd_version = CASE_DATA_DICTIONARY_VERSION
        frame = api.CreateDataTree(source)
        view = frame.dataTreeView
        ownership.keep(view)
        ownership.keep(frame)
        QVizLoadOccurrence(dataTreeView=view, idsName=IDS_NAME,
                           occurrence=OCCURRENCE, asynch=False).execute()
        views[label] = {'view': view,
                        'nodes': {node.getPath(): node
                                  for node in view.signalsList}}
    return {'api': api, 'views': views,
            'prefixes': {label: caseLabel(caseUri) + ' — '
                         for label, caseUri in
                         (('first', uri), ('second', other))}}


def legendTexts(frame):
    return [text.text
            for _, text in frame.pgPlotWidget.getPlotItem().legend.items]


def panelTitle(panel):
    return panel.plotItem().titleLabel.text


def panelLegend(panel):
    return [text.text for _, text in panel.plotItem().legend.items]


def test_a_single_case_figure_spells_no_case_in_its_legend(twoCases):
    first = twoCases['views']['first']
    frame = ownership.keep(QVizPlotOneNode(
        dataTreeView=first['view'], treeNode=first['nodes'][FLUX],
        alongTime=True).execute())

    assert legendTexts(frame) == ['magnetics.flux_loop[0].flux.data']


def test_a_second_case_prefixes_every_legend_of_the_figure(twoCases):
    first, second = (twoCases['views'][label] for label in ('first', 'second'))
    frame = ownership.keep(QVizPlotOneNode(
        dataTreeView=first['view'], treeNode=first['nodes'][FLUX],
        alongTime=True).execute())
    QVizPlotOneNode(dataTreeView=second['view'],
                    treeNode=second['nodes'][FLUX],
                    intoFigureKey=frame.figureKey,
                    alongTime=True).execute()

    firstPrefix = twoCases['prefixes']['first']
    secondPrefix = twoCases['prefixes']['second']
    assert legendTexts(frame) == [
        firstPrefix + 'magnetics.flux_loop[0].flux.data',
        secondPrefix + 'magnetics.flux_loop[0].flux.data']
    # The window title still names both cases; only the legends changed.
    assert firstPrefix.rstrip(' — ') in frame.windowTitle()
    assert secondPrefix.rstrip(' — ') in frame.windowTitle()


def test_taking_the_second_case_back_strips_the_prefixes(twoCases):
    first, second = (twoCases['views'][label] for label in ('first', 'second'))
    frame = ownership.keep(QVizPlotOneNode(
        dataTreeView=first['view'], treeNode=first['nodes'][FLUX],
        alongTime=True).execute())
    QVizPlotOneNode(dataTreeView=second['view'],
                    treeNode=second['nodes'][FLUX],
                    intoFigureKey=frame.figureKey,
                    alongTime=True).execute()
    frame.removeCurve(1)

    assert legendTexts(frame) == ['magnetics.flux_loop[0].flux.data']


def test_a_table_prefixes_its_panel_titles_and_legends(twoCases):
    first, second = (twoCases['views'][label] for label in ('first', 'second'))
    table = ownership.keep(QVizTablePlot(title='TablePlotView:1'))
    table.plot(first['nodes'][FLUX])

    assert panelTitle(table.panels()[0]) == \
        'magnetics.flux_loop[0].flux.data'

    table.plot(second['nodes'][FLUX])

    firstPanel, secondPanel = table.panels()
    firstPrefix = twoCases['prefixes']['first']
    secondPrefix = twoCases['prefixes']['second']
    assert panelTitle(firstPanel).startswith(firstPrefix)
    assert panelTitle(secondPanel).startswith(secondPrefix)
    assert panelLegend(firstPanel)[0].startswith(firstPrefix)
    assert panelLegend(secondPanel)[0].startswith(secondPrefix)


def test_a_stacked_window_prefixes_its_panel_titles_and_legends(twoCases):
    first, second = (twoCases['views'][label] for label in ('first', 'second'))
    stacked = ownership.keep(QVizStackedPlot(title='StackedPlotView:1'))
    stacked.plot(first['nodes'][FLUX])

    assert panelTitle(stacked.panels()[0]) == \
        'magnetics.flux_loop[0].flux.data'

    stacked.plot(second['nodes'][FLUX])

    firstPanel, secondPanel = stacked.panels()
    firstPrefix = twoCases['prefixes']['first']
    secondPrefix = twoCases['prefixes']['second']
    assert panelTitle(firstPanel).startswith(firstPrefix)
    assert panelTitle(secondPanel).startswith(secondPrefix)
    assert panelLegend(firstPanel)[0].startswith(firstPrefix)
    assert panelLegend(secondPanel)[0].startswith(secondPrefix)
