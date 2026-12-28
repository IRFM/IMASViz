# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""A table (or stacked) window can draw only some of a two-axis panel's rows.

The field shape (west 54924, `hard_x_rays`, "Fais une table pour comparer la
radiance du canal 0 et du canal 1 pour energy_band=0 à energy_band=5.
Respecte ces valeurs et n'ajoute pas d'autres bandes."): a two-axis leaf
draws one curve per element of its non-time coordinate, so the window drew
every band -- eight curves under an ask of six -- and no parameter of
`plot_table` or `plot_stacked` could say otherwise. The model had nothing to
change its call into, retried the identical one nine times against the repeat
guard, and the run ended at `max_turns` on a refusal line.

`rows` is the parameter now: `{"energy_band": [0, 1, 2]}` names the axis the
panel's rows walk at the 0-based indices to keep, and the panel draws exactly
those rows. Four readings, pinned here, all hermetic -- the reference case
holds no two-axis leaf the suite may load (`hard_x_rays` being the IDS whose
whole re-read the backend refuses, and loading it into the shared per-case
cache poisons later whole-case exports), so the shape is the stub of the
field's that test_217 established, and the end-to-end run was measured once
by probe: `plot_table(..., rows={'energy_band': [0, 1, 2]})` answered
`{'figure': 'TablePlotView:1', 'panels': 2, ...}` with
`drawn: [{'path': 'hard_x_rays.channel[0].radiance.data', 'curves': 3,
'along': 'channel.energy_band', 'rows': 'energy_band',
'rows_drawn': [0, 1, 2]}]`, and the out-of-range refusal fired on a
one-band leaf.

* the panel: a restricted draw draws the named rows and only them
  (`rowsApplied`, the legend suffixes, the values on the curves); a `rows`
  naming another axis leaves the panel whole -- the restriction is a
  window-level ask a sibling panel may be the one it is for; an index past
  the rows and an empty list are refused by name before a curve is drawn.
* `refresh`: the curve drawn at position k re-reads the real band it stands
  for, not position k -- the bug a restriction would otherwise expose, since
  reading `y[position]` under `rows=[2, 5]` would re-read band 0 into the
  curve that draws band 2 and the restriction would come off the first time
  a control moved.
* the answer: `_drawnReport` carries `rows_drawn`, the indices kept, so "did
  my bands 0 to 5 get drawn" is answered by the answer and not by a re-read.
* the window: a `rows` no drawn panel walked is refused by name -- the axes
  the panels do walk are named in the refusal -- instead of drawn as every
  row beside a restriction that did nothing.
"""

import inspect

import numpy as np
import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.tools_tables import ACTION_PARAMETERS
from imasviz.VizDataAccess.QVizAxesSpec import QVizAxis, QVizAxesSpec
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsStacked import \
    QVizPlotAsStacked
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsTable import \
    QVizPlotAsTable
from imasviz.VizGUI.VizPlot.VizPlotFrames.QVizPanel import QVizPanel

BANDS = 8
PATH = 'hard_x_rays.channel[3].radiance.data'
LABEL = 'hard_x_rays.channel[i].radiance.data'


def band_values(index):
    """The ten samples the stub read holds for band `index`."""
    return np.arange(float(index) * 10.0, float(index) * 10.0 + 10.0)


# ------------------------------------------------------------- the stubs

class StubNode:
    """The tree node the panel is drawn from: the spellings the label reads."""

    def getName(self):
        return PATH

    def getParametrizedDataPath(self):
        return 'hard_x_rays.channel[i].radiance.data'

    def getUnits(self):
        return 'W'

    def getDataSource(self):
        # The case prefix reads a source's uri through the node; no case
        # stands behind a stub, so there is none to spell.
        return None


class StubPanelFrame:
    """The frame a panel is drawn into: the panel itself, nothing else.

    `QVizPanel._casePrefix` asks `self._frame.panels()` for the window's
    cases; a panel drawn on its own is a window of one, whose prefix is
    empty whatever the node answers.
    """

    def __init__(self, panel):
        self._panel = panel

    def panels(self):
        return [self._panel]


class StubAccess:
    """The read the panel asks: a leaf whose rows walk one band coordinate,
    drawn along the clock -- the `hard_x_rays` field shape, eight bands of
    ten samples each (test_217's shape, same numbers)."""

    def plan(self, treeNode, plotWidget, as_function_of_time=None):
        axes = [QVizAxis(origin=QVizAxis.AOS, level=1, placeholder='i',
                         name='channel', idsName='hard_x_rays'),
                QVizAxis(origin=QVizAxis.LEAF, level=1,
                         coordinate='hard_x_rays.energy_band',
                         idsName='hard_x_rays')]
        return QVizAxesSpec(axes, idsName='hard_x_rays'), None, True, [1]

    def GetSignal(self, treeNode=None, plotWidget=None,
                  as_function_of_time=None):
        x = np.array([np.arange(10.0)])
        y = np.arange(float(BANDS) * 10.0).reshape(BANDS, 10)
        return x, y

    def slicesFor(self, treeNode, plotWidget=None, as_function_of_time=None):
        return []


def restricted_panel(**plot_kwargs):
    """A real panel on the stub read, drawn as asked."""
    panel = QVizPanel(None)
    panel.accessFor = lambda node: StubAccess()
    panel._frame = StubPanelFrame(panel)
    return panel


class StubPanel:
    """A panel as the report reads it, with the row restriction's own field."""

    def __init__(self, path, curves, along=None, rows=None, rows_applied=None,
                 refused=None):
        self._path = path
        self._curves = curves
        self.abscissa = (('time',), along) if along else (None, None)
        self.rowAxis = rows
        self.rowsApplied = rows_applied
        self.refusalText = refused

    def displayedPath(self):
        return self._path

    def curveCount(self):
        return self._curves


class StubFrame:
    """A window as the report reads it."""

    def __init__(self, panels, axis='DEFAULT', key='TablePlotView:1'):
        self._panels = list(panels)
        self.figureKey = key
        self.plotAxis = axis

    def panels(self):
        return list(self._panels)

    def panelCount(self):
        return len(self._panels)

    def getPlotAxis(self):
        return self.plotAxis


class StubApi:
    """The api as the refusal reads it: the figures it deletes, and nothing
    else -- the refusal owes the window its deletion and no window at all."""

    def __init__(self):
        self.deleted = []

    def DeleteFigure(self, figureKey):
        self.deleted.append(figureKey)


class StubFigure:
    """The window the refusal reads: its panels and its key."""

    def __init__(self, panels, key='TablePlotView:3'):
        self._panels = list(panels)
        self.figureKey = key

    def panels(self):
        return list(self._panels)


def command_without_a_view(command_class, rows, panels, api):
    """A command with only the fields `refuseUnusedRows` reads. The whole
    `__init__` wants a tree view and an api session; the refusal is a reading
    of `rows`, the drawn panels and the api, and nothing else -- the same
    `__new__` idiom the tool-resolution tests use."""
    made = command_class.__new__(command_class)
    made.rows = rows
    made.figure = StubFigure(panels)
    made.api = api
    made.intoFigureKey = None  # the merge field the reading now asks too
    return made


# ------------------------------------------------------- the panel's draw

@pytest.mark.ui
def test_a_restricted_panel_draws_only_the_named_rows(qapp):
    """The ask the field could not express: bands 0 to 2 of eight. Three
    curves, the legend suffixes of those bands and no others, and the values
    of those bands on the curves -- not the first three of eight."""
    panel = restricted_panel()
    drawn = panel.plot(StubNode(), 0, rows={'energy_band': [0, 1, 2]})
    assert drawn == 3
    assert panel.curveCount() == 3
    assert panel.rowsApplied == [0, 1, 2]
    texts = [item.text for _sample, item in panel.plotItem().legend.items]
    assert texts == [LABEL + ' (energy_band=%d)' % index
                     for index in (0, 1, 2)]
    for position, curve in enumerate(panel._curves):
        _x, y = curve.getData()
        assert np.allclose(y, band_values(position)), \
            'the curve at position %d holds band %d, not band %d' \
            % (position, position, position)


@pytest.mark.ui
def test_rows_naming_another_axis_leave_the_panel_whole(qapp):
    """A restriction is a window-level ask: a panel that does not walk the
    named axis draws every row and says so through `rowsApplied` staying
    None -- a sibling panel may be the one the ask is for, and the window
    refuses a `rows` no panel walked, so the name is never a silent no-op."""
    panel = restricted_panel()
    drawn = panel.plot(StubNode(), 0, rows={'channel': [0, 1]})
    assert drawn == BANDS
    assert panel.curveCount() == BANDS
    assert panel.rowsApplied is None


@pytest.mark.ui
def test_an_out_of_range_index_is_refused_by_name(qapp):
    """Band 10 of an eight-band leaf is an ask the case cannot answer, not a
    curve off the end of the array: the refusal names the index asked for and
    the rows the quantity holds, before a curve is drawn."""
    panel = restricted_panel()
    with pytest.raises(ValueError,
                       match='asks for energy_band at index 10'):
        panel.plot(StubNode(), 0, rows={'energy_band': [0, 10]})
    assert panel.curveCount() == 0


@pytest.mark.ui
def test_an_empty_row_list_is_refused(qapp):
    """An empty list is not "draw nothing", it is an ask with no answer in
    it: refused by name, with the way out said in the same words."""
    panel = restricted_panel()
    with pytest.raises(ValueError, match='asks for no energy_band'):
        panel.plot(StubNode(), 0, rows={'energy_band': []})


# ------------------------------------------------------- the re-read of it

@pytest.mark.ui
def test_refresh_re_reads_the_real_band_under_a_restriction(qapp):
    """The bug the restriction would otherwise expose. `refresh` re-reads
    every curve after a control moves; reading `y[position]` under
    `rows=[2, 5]` would re-read band 0 into the curve that draws band 2 and
    band 3 into the one that draws band 5 -- the restriction would come off
    the first time anything moved. The curve stands for its real band now,
    and the re-read goes to that band's values."""
    panel = restricted_panel()
    panel.plot(StubNode(), 0, rows={'energy_band': [2, 5]})
    panel.refresh()
    for position, curve in enumerate(panel._curves):
        _x, y = curve.getData()
        assert np.allclose(y, band_values((2, 5)[position])), \
            'the re-read went to position %d instead of band %d' \
            % (position, (2, 5)[position])


@pytest.mark.ui
def test_a_whole_panel_still_refreshes_by_position(qapp):
    """The other half of the same reading: a panel that drew every row keeps
    re-reading by position, which is the row it stands for -- the restriction
    moved the re-read, it did not invent a second rule beside the old one."""
    panel = restricted_panel()
    panel.plot(StubNode(), 0)
    panel.refresh()
    assert panel.rowsApplied is None
    for position, curve in enumerate(panel._curves):
        _x, y = curve.getData()
        assert np.allclose(y, band_values(position))


# ------------------------------------------------------------- the answer

@pytest.mark.ui
def test_the_report_carries_the_rows_drawn(qapp):
    """`rows_drawn` is the answer to "did my bands get drawn": the indices
    the panel kept, beside the axis its curves walk. Left out when every row
    was drawn -- the key is there for the restriction, not for every panel."""
    core = McpGuiCore()
    restricted = StubPanel(PATH, 3, along='time', rows='energy_band',
                           rows_applied=[0, 1, 2])
    whole = StubPanel(PATH, BANDS, along='time', rows='energy_band')
    drawn = core._drawnReport(StubFrame([restricted, whole]))
    assert drawn[0] == {'path': PATH, 'curves': 3, 'along': 'time',
                        'rows': 'energy_band', 'rows_drawn': [0, 1, 2]}
    assert 'rows_drawn' not in drawn[1]


# ---------------------------------------------------------- the refusal

@pytest.mark.ui
def test_the_table_refuses_a_rows_no_panel_walked(qapp):
    """A misspelled axis would otherwise draw every row beside a restriction
    that did nothing. The refusal names the axes the panels do walk, deletes
    the window it started, and leaves the command with no figure."""
    api = StubApi()
    walked = StubPanel(PATH, BANDS, rows='channel')
    command = command_without_a_view(QVizPlotAsTable, {'band': [0, 1]},
                                     [walked], api)
    with pytest.raises(ValueError, match=r'"rows" names .*no panel drawn'):
        command.refuseUnusedRows()
    assert api.deleted == ['TablePlotView:3']
    assert command.figure is None


@pytest.mark.ui
def test_a_rows_a_panel_walked_is_not_refused(qapp):
    """The restriction answered: a panel drew the named rows, so the window
    stands and nothing is deleted."""
    api = StubApi()
    walked = StubPanel(PATH, 3, rows='energy_band', rows_applied=[0, 1, 2])
    command = command_without_a_view(QVizPlotAsTable, {'energy_band': [0, 1, 2]},
                                     [walked], api)
    assert command.refuseUnusedRows() is None
    assert api.deleted == []


@pytest.mark.ui
def test_a_panel_the_read_refused_is_not_the_rows_refusal(qapp):
    """A panel whose read failed already says why, in its place and in the
    log: the window is short for that reason, not for a `rows` nothing
    answered, so the refusal does not pile a second reason on it."""
    api = StubApi()
    refused = StubPanel(PATH, 0, refused='no values along the plotted axis')
    command = command_without_a_view(QVizPlotAsTable, {'energy_band': [0]},
                                     [refused], api)
    assert command.refuseUnusedRows() is None
    assert api.deleted == []


@pytest.mark.ui
def test_the_stacked_refuses_it_the_same_way(qapp):
    """The same reading on the stacked window: its own `refuseUnusedRows`,
    the same three answers -- refuse by name and delete, keep a restriction
    answered, keep a window short for its own refused read."""
    api = StubApi()
    walked = StubPanel(PATH, BANDS, rows='channel')
    refused = StubPanel(PATH, 0, rows='energy_band', rows_applied=[0])

    misspelled = command_without_a_view(QVizPlotAsStacked,
                                        {'band': [0, 1]}, [walked], api)
    with pytest.raises(ValueError, match=r'"rows" names .*no panel drawn'):
        misspelled.refuseUnusedRows()
    assert api.deleted == ['TablePlotView:3']

    api2 = StubApi()
    answered = command_without_a_view(QVizPlotAsStacked,
                                      {'energy_band': [0]}, [refused], api2)
    assert answered.refuseUnusedRows() is None
    assert api2.deleted == []


# ------------------------------------------- the wiring the call depends on

def test_both_table_members_accept_rows():
    """The schema declares `rows` for both members of the plot group, and a
    member that does not take it would answer a TypeError at dispatch -- the
    parameter check measures a group call against the member's own row, so
    the declaration and the signature have to agree."""
    for name in ('plot_table', 'plot_stacked'):
        parameters = inspect.signature(getattr(McpGuiCore, name)).parameters
        assert 'rows' in parameters, \
            '%s does not take rows, but the schema declares it' % name
        assert 'rows' in ACTION_PARAMETERS[name][0], \
            '%s declares no rows parameter row' % name