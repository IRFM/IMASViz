# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""What a session file says, and what the application puts into it.

Nothing in IMASViz remembers a session today: closing the window drops the cases,
the occurrences that were loaded, the selection and every figure that was drawn.
The manual keeps two files for coming back -- a node selection (``.lsp``) and a
plot configuration (``.pcfg``) -- and neither says which windows were open
together, under which keys, with which occurrences loaded.

This file pins the format and the writer; ``test_67`` puts a session back on a
real case. What the format refuses, and how, is what makes it safe to keep a file
over a release: every refusal below names the file, because a session that
silently describes less than it says is worse than one that is not read at all --
the configuration reader measured before this format existed answered "no
quantities" for a file whose extension it did not recognise, without a word.

The stand-ins are the ones the plot tests already use: a leaf answering the axes
model and the tree questions, and a shot view answering the selection record. The
figures are not stand-ins -- they are the frames the commands build, registered
in the api's bookkeeping, because that bookkeeping is exactly what the session
writer reads, and a stand-in for it would test the writer against a state the
application never holds.
"""

import os
import xml.etree.ElementTree as ET

import pytest
from PySide6.QtWidgets import QMdiArea

from imasviz.VizGUI.VizConfigurations.QVizConfigurationFile import \
    QVizConfigurationFile
from imasviz.VizGUI.VizConfigurations.QVizSessionFile import (
    QVizSessionFile, QVizSessionCase, QVizSessionLoad, QVizSessionExpanded,
    QVizSessionSelection, QVizSessionFigure, QVizSessionQuantity,
    QVizSessionCursor, QVizSessionCursors, QVizSessionView, QVizSessionErrors,
    QVizSessionWindow, QVizSessionPluginWindow,
    QVizSessionCurveStyle, QVizSessionTextStyle, QVizSessionColourScale,
    QVizSessionTransform,
    CURVE_STYLE_ATTRIBUTES, TEXT_STYLE_ATTRIBUTES, TEXT_SIDES,
    COLOUR_SCALE_ATTRIBUTES, TRANSFORM_ATTRIBUTES,
    CURVE, IMAGE, TABLE, STACKED,
    cursorKeyOf, cursorKeyText)
from imasviz.VizPlugins.VizPlugin import QVizPluginWindow
from imasviz.VizGUI.VizGUICommands.VizDataSelection.QVizSelectNodes import \
    QVizSelectNodes
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsTable import \
    QVizPlotAsTable
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotAsStacked import \
    QVizPlotAsStacked
from imasviz.VizGUI.VizGUICommands.VizPlotting.QVizPlotOneNode import \
    QVizPlotOneNode
from imasviz.VizGUI.VizGUICommands.VizSession.QVizSaveSession import \
    QVizSaveSession
from imasviz.VizDataAccess.VizTimeSlices import ALL_SLICES, ONE_IN_TEN, \
    FIRST_SLICE, atIndex
from imasviz.Viz_API import Viz_API

from support.fakes import FakeAxesNode
from support import ownership

TIMES = [0., 1., 2., 3., 4.]
RHO = [0., 1., 2., 3.]
URI = 'imas:hdf5?case=1'


@pytest.fixture(autouse=True)
def configurationFolder(tmp_path, monkeypatch):
    """Keep the session inside the test, and out of the real ~/.imasviz."""
    monkeypatch.setenv('HOME', str(tmp_path))
    return tmp_path


# ---------------------------------------------------------------------------
# The stand-ins: a leaf, a source, a shot view.

def _ids():
    ids = type(str('StubIds'), (), {})()
    ids.ids_properties = type(str('Props'), (), {})()
    ids.ids_properties.homogeneous_time = 1
    ids.time = list(TIMES)
    ids.rho_tor = list(RHO)
    ids.time_slice = []
    for timeIndex in range(len(TIMES)):
        timeSlice = type(str('TimeSlice'), (), {})()
        timeSlice.time = TIMES[timeIndex]
        timeSlice.vector = [100. * timeIndex + 10. * i for i in range(len(RHO))]
        ids.time_slice.append(timeSlice)
    return ids


class Node(FakeAxesNode):
    """A leaf answering what the tree and the selection ask it."""

    def is0DAndDynamic(self):
        return self._dataType == 'FLT_0D'

    def is1DAndDynamic(self):
        return self._dataType == 'FLT_1D'

    def hasTimeAxis(self):
        return True

    def getPath(self):
        return self.getInfoDict().get('Path')

    def getOccurrence(self):
        return self.getInfoDict().get('occurrence')

    def parent(self):
        return None

    def setStyleWhenSelected(self):
        pass

    def setStyleWhenContainingData(self):
        pass


def leaf(name='vector', path='foo/time_slice(i)/vector', occurrence=0):
    return Node(_ids(), 'foo', 'foo.time_slice[itime]', 'FLT_1D', name=name,
                units='K', itimeIndex=0, coordinates=('rho_tor',),
                coordinateUnits={1: 'm'}, indices={'i': '1'},
                lengths={'i': str(len(TIMES))},
                infoDict={'Path': path, 'occurrence': occurrence, 'name': name})


class FakeBranch:
    """An IDS root or an occurrence node, answering whether it is unfolded."""

    def __init__(self, unfolded=False):
        self.unfolded = unfolded

    def isExpanded(self):
        return self.unfolded


class FakeSource:
    name = 'NATIVE'
    uri = URI
    dd_version = '3.35.0'

    def getKey(self):
        return 'URI:' + self.uri

    def dataKey(self, treeNode):
        return self.uri + '::' + treeNode.getPath()


class FakeView:
    """One shot view: the case it reads, the loads it shows, the selection it holds."""

    def __init__(self, uri=URI):
        self.uri = uri
        self.dataSource = FakeSource()
        self.selectedItem = None
        self.selectedSignalsDict = {}
        self.signalsList = []
        self.IDSRoots = {'foo': FakeBranch(unfolded=True),
                         'bar': FakeBranch()}
        self.ids_roots_occurrence = {'foo/0': FakeBranch(),
                                     'foo/1': FakeBranch(unfolded=True)}
        self.sliceSelections = {'foo/0': ALL_SLICES, 'foo/1': atIndex(7)}
        self.loaded = {'foo': [0, 1], 'bar': []}

    def loadedOccurrences(self, idsName):
        return self.loaded.get(idsName, [])

    def sliceSelectionFor(self, idsName, occurrence):
        return self.sliceSelections.get(idsName + '/' + str(occurrence),
                                        FIRST_SLICE)

    def parent(self):
        return None


def aSession(*views):
    """An api holding those views, as `CreateDataTree` would."""
    api = Viz_API()
    api.DTVlist = list(views)
    for view in views:
        view.imas_viz_api = api
    return api


# ---------------------------------------------------------------------------
# A session written by this release.

def aSessionFile():
    return QVizSessionFile(
        cases=[QVizSessionCase(
            uri=URI, dd_version='3.35.0', label='west 54924.0',
            loads=[QVizSessionLoad('equilibrium', 0, 'first'),
                   QVizSessionLoad('magnetics', 0, 'all'),
                   QVizSessionLoad('core_profiles', 1, 'index=7')],
            expanded=[QVizSessionExpanded('equilibrium', None),
                      QVizSessionExpanded('equilibrium', 0)],
            selection=[QVizSessionSelection('magnetics/flux_loop(3)/flux/data',
                                            0)]),
            QVizSessionCase(uri='imas:hdf5?case=2', dd_version=None,
                            label=None, loads=[], expanded=[], selection=[])],
        figures=[QVizSessionFigure('Plot1', CURVE,
                                   [QVizSessionQuantity(
                                       'magnetics/flux_loop(3)/flux/data', 0,
                                       URI, None, None),
                                    QVizSessionQuantity('magnetics/bpol(0)/x', 0,
                                                        'imas:hdf5?case=2',
                                                        None, None)],
                                   axis=None, tensor=False),
                 QVizSessionFigure('TablePlotView:1', TABLE,
                                   [QVizSessionQuantity('a/b', 0, URI, 0, 1),
                                    QVizSessionQuantity('c/d', 0, URI, 1, 1)],
                                   axis='TIME', tensor=False),
                 QVizSessionFigure('Image1', IMAGE,
                                   [QVizSessionQuantity('e/f', 0, URI, None,
                                                        None)],
                                   axis=None, tensor=True)])


@pytest.mark.ui
def test_a_session_comes_back_as_the_session_it_was_written():
    written = aSessionFile().write(QVizSessionFile.named('weekend'))
    read = QVizSessionFile.read(written)

    assert [(case.uri, case.dd_version, case.label) for case in read.cases] \
        == [(URI, '3.35.0', 'west 54924.0'), ('imas:hdf5?case=2', None, None)]
    assert read.cases[0].loads == [
        QVizSessionLoad('equilibrium', 0, 'first'),
        QVizSessionLoad('magnetics', 0, 'all'),
        QVizSessionLoad('core_profiles', 1, 'index=7')]
    assert read.cases[0].expanded == [QVizSessionExpanded('equilibrium', None),
                                      QVizSessionExpanded('equilibrium', 0)]
    assert read.cases[0].selection == [
        QVizSessionSelection('magnetics/flux_loop(3)/flux/data', 0)]
    assert [figure.key for figure in read.figures] \
        == ['Plot1', 'TablePlotView:1', 'Image1']
    assert [figure.kind for figure in read.figures] == [CURVE, TABLE, IMAGE]
    assert read.figures[1].axis == 'TIME'
    assert read.figures[2].tensor is True
    assert read.figures[0].tensor is False


@pytest.mark.ui
def test_a_figure_belongs_to_the_session_and_its_quantities_name_their_case():
    """A curve figure can hold quantities read from two shot views.

    That is what *Plot the selection in a figure* with *all databases* does, so a
    `<Figure>` nested inside a `<Case>` could not describe it.
    """
    written = aSessionFile().write(QVizSessionFile.named('two_shots'))
    root = ET.parse(written).getroot()

    assert [element.tag for element in root] \
        == ['Case', 'Case', 'Figure', 'Figure', 'Figure']
    assert [quantity.uri for quantity in aSessionFile().figures[0].quantities] \
        == [URI, 'imas:hdf5?case=2']


@pytest.mark.ui
def test_a_place_in_the_table_is_written_only_when_there_is_one():
    """`str(None)` used to be written for an absent place, and the reader then
    answered `invalid literal for int() with base 10: 'None'`."""
    path = aSessionFile().write(QVizSessionFile.named('places'))
    body = open(path).read()
    read = QVizSessionFile.read(path)

    assert 'row="0"' in body and 'column="1"' in body
    assert 'None' not in body
    assert [(q.row, q.column) for q in read.figures[0].quantities] \
        == [(None, None), (None, None)]
    assert [(q.row, q.column) for q in read.figures[1].quantities] \
        == [(0, 1), (1, 1)]


@pytest.mark.ui
def test_a_half_place_is_refused_and_says_which_half_is_missing():
    path = _write('half.vsess', """
    <IMASVizSession version="1">
      <Figure key="TablePlotView:1" kind="table">
        <Quantity path="a/b" occurrence="0" row="1"/>
      </Figure>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'half a place' in str(raised.value) and 'column' in str(raised.value)
    assert path in str(raised.value)


# ---------------------------------------------------------------------------
# What the format refuses, and how it says it.

@pytest.mark.ui
def test_a_file_of_another_root_is_refused_naming_that_root():
    path = _write('other.vsess', '<PulseFile><shot>54924</shot></PulseFile>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '<PulseFile>' in str(raised.value) and '<IMASVizSession>' \
        in str(raised.value)


@pytest.mark.ui
def test_a_file_of_another_version_is_refused_naming_both_versions():
    """Guessing a format this module does not know is how a session comes back
    describing less than it says. Version 7 is read -- it simply carries no
    `<Basket>`, the same answer as a shot view with no basket; version 9 is
    not, because there is nothing to guess from."""
    path = _write('future.vsess', '<IMASVizSession version="9"><Case uri="x"/>'
                                  '</IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '"9"' in str(raised.value) and 'writes version 8' \
        in str(raised.value)


@pytest.mark.ui
def test_a_file_that_is_not_well_formed_xml_answers_with_a_reason():
    path = _write('broken.vsess', '<?xml version="1.0"?><IMASVizSession')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'well-formed' in str(raised.value)


@pytest.mark.ui
def test_a_missing_file_answers_with_a_reason():
    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read('/no/such/session.vsess')

    assert 'Cannot read' in str(raised.value)


@pytest.mark.ui
def test_a_slice_choice_outside_the_four_names_the_words_that_are_accepted():
    path = _write('slices.vsess', """
    <IMASVizSession version="1">
      <Case uri="imas:hdf5?case=1">
        <Load ids="equilibrium" occurrence="0" slices="all time slices"/>
      </Case>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'all / one_in_ten / first' in str(raised.value)


@pytest.mark.ui
def test_a_time_slice_index_is_read_as_a_number_and_not_as_a_word():
    path = _write('index.vsess', """
    <IMASVizSession version="1">
      <Case uri="imas:hdf5?case=1">
        <Load ids="equilibrium" occurrence="0" slices="index=7"/>
      </Case>
    </IMASVizSession>""")

    assert QVizSessionFile.read(path).cases[0].loads[0].slices == 'index=7'


@pytest.mark.ui
def test_a_slice_index_that_is_not_a_number_is_refused_with_what_the_file_said():
    path = _write('bad_index.vsess', """
    <IMASVizSession version="1">
      <Case uri="imas:hdf5?case=1">
        <Load ids="equilibrium" occurrence="0" slices="index=seven"/>
      </Case>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'index=seven' in str(raised.value)


@pytest.mark.ui
def test_an_element_this_format_does_not_know_is_refused_by_name():
    """A misspelled `<Selections>` used to read as "no selection at all"."""
    path = _write('typo.vsess', """
    <IMASVizSession version="1">
      <Case uri="imas:hdf5?case=1">
        <Selections path="a/b" occurrence="0"/>
      </Case>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '<Selections>' in str(raised.value)


@pytest.mark.ui
def test_a_window_of_a_kind_this_application_does_not_draw_is_refused_by_name():
    path = _write('kind.vsess', """
    <IMASVizSession version="1">
      <Figure key="PlotView:1" kind="profiles">
        <Quantity path="a/b" occurrence="0"/>
      </Figure>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'profiles' in str(raised.value)


@pytest.mark.ui
def test_a_element_missing_what_it_cannot_be_replayed_without_is_named():
    path = _write('keyless.vsess', """
    <IMASVizSession version="1">
      <Figure kind="curve">
        <Quantity path="a/b" occurrence="0"/>
      </Figure>
    </IMASVizSession>""")

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'no key' in str(raised.value)


# ---------------------------------------------------------------------------
# Version 2: what the user had left on a window.

def aStatefulFigure():
    """One curve figure as the user left it: band moved, view set, lines on."""
    return QVizSessionFigure(
        key='Plot1', kind=CURVE,
        quantities=[QVizSessionQuantity('magnetics/flux_loop(0)/flux/data', 0,
                                        URI, None, None)],
        axis=None, tensor=True,
        cursors=QVizSessionCursors(folded=True, cursors=[
            QVizSessionCursor(key=('AOS', 'magnetics', 'flux_loop'), index=12),
            QVizSessionCursor(key=('LEAF', 'magnetics', 'time'), index=3)]),
        view=QVizSessionView(x0=-1.2927234, x1=77.8152, y0=-5.0859, y1=8.941,
                             autoX=False, autoY=True, xInverted=True,
                             yInverted=False),
        errors=QVizSessionErrors(bars=10, bands=True),
        window=QVizSessionWindow(x=120, y=90, w=640, h=420, maximized=True,
                                 hidden=False))


@pytest.mark.ui
def test_what_was_left_on_a_window_comes_back_through_the_file():
    """Measured on the reference case, all four are worth the ~400 bytes they add
    to a 944-byte session: putting a range back costs 0,0007 s and **survives the
    re-read** the sliders cause, a slider 0,001 s, the bars 0,012 s and the band
    0,051 s."""
    written = QVizSessionFile(cases=[], figures=[aStatefulFigure()]).write(
        _path('state.vsess'))
    figure = QVizSessionFile.read(written).figures[0]

    assert figure.cursors.folded is True
    assert [(cursor.key, cursor.index) for cursor in figure.cursors.cursors] \
        == [(('AOS', 'magnetics', 'flux_loop'), 12),
            (('LEAF', 'magnetics', 'time'), 3)]
    assert figure.view.x0 == -1.2927234 and figure.view.x1 == 77.8152
    assert figure.view.autoX is False and figure.view.autoY is True
    assert figure.view.xInverted is True and figure.view.yInverted is False
    assert figure.errors.bars == 10 and figure.errors.bands is True
    assert (figure.window.x, figure.window.y, figure.window.w,
            figure.window.h) == (120, 90, 640, 420)
    assert figure.window.maximized is True and figure.window.hidden is False


@pytest.mark.ui
def test_a_window_left_as_the_drawing_left_it_writes_no_state():
    """Nothing set is not the same thing as a range. A stale range written here
    pins what the restore's own drawing is about to choose, and the numbers the
    drawing answers are the ones the case gives."""
    path = aSessionFile().write(QVizSessionFile.named('untouched'))
    body = open(path).read()

    assert '<Cursors' not in body and '<View' not in body \
        and '<Errors' not in body and '<Window' not in body


@pytest.mark.ui
def test_a_version_1_file_is_read_and_its_windows_carry_no_state():
    """A session written by the release before this one still opens: it simply
    says nothing about what was set on its windows, which is the same answer as a
    user who set nothing -- the windows come back as the drawing leaves them."""
    path = _write('v1.vsess', """
    <IMASVizSession version="1">
      <Figure key="Plot1" kind="curve">
        <Quantity path="a/b" occurrence="0"/>
      </Figure>
    </IMASVizSession>""")
    figure = QVizSessionFile.read(path).figures[0]

    assert figure.cursors is None and figure.view is None \
        and figure.errors is None and figure.window is None


@pytest.mark.ui
def test_the_two_error_bar_entries_are_told_apart_by_the_words_they_ask_with():
    """*Show/Hide error bars* draws one bar per sample; *Show error bars (with
    slicing)* asks a step. A restore that re-asked that question would make the
    user answer their own click, so the file says which of the two it holds."""
    for step, word in ((1, 'all'), (10, 'step=10')):
        where = _path('bars.vsess')
        figure = QVizSessionFigure(key='Plot1', kind=CURVE, quantities=[],
                                   axis=None, tensor=False,
                                   errors=QVizSessionErrors(bars=step,
                                                            bands=False))
        QVizSessionFile(figures=[figure], path=where).write(where)

        assert 'bars="%s"' % word in open(where).read()
        assert QVizSessionFile.read(where).figures[0].errors.bars == step


@pytest.mark.ui
def test_a_cursor_key_is_spelled_the_way_the_window_answers_that_slider():
    assert cursorKeyText(('AOS', 'magnetics', 'flux_loop')) \
        == 'AOS/magnetics/flux_loop'
    assert cursorKeyOf('AOS/magnetics/flux_loop', URI) \
        == ('AOS', 'magnetics', 'flux_loop')
    assert cursorKeyOf('LEAF/magnetics/time', URI) \
        == ('LEAF', 'magnetics', 'time')
    # An axis the dictionary names only by its nesting level comes back as a
    # number: left as text it matches no axis, and the restore would then refuse
    # a slider that does exist.
    assert cursorKeyOf('AOS/magnetics/1', URI) == ('AOS', 'magnetics', 1)


@pytest.mark.ui
def test_a_range_naming_three_of_its_four_numbers_is_refused_naming_the_fourth():
    """Half a range is a range along one axis, and pyqtgraph would answer the
    other one with whatever the drawing chose -- the guess this file refuses."""
    path = _write('half_range.vsess', '<IMASVizSession version="2">'
                     '<Figure key="F" kind="curve"><View x0="1" x1="2" y0="3"/>'
                     '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '<View>' in str(raised.value) and 'y1' in str(raised.value)


@pytest.mark.ui
def test_a_window_place_missing_its_height_is_refused_at_the_file_not_in_the_restore():
    """Found while measuring this format: a `<Window>` with three numbers was
    read, and the restore asked `setGeometry` for a height of none -- far from
    the line of the file that caused it, and in a Qt call no session code checks.
    """
    path = _write('flat.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><Window x="1" y="2" w="3"/>'
                   '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '<Window>' in str(raised.value) and 'h' in str(raised.value)


@pytest.mark.ui
def test_a_slicing_step_of_less_than_one_sample_is_refused_naming_the_word_it_would_repeat():
    path = _write('no_step.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><Errors bars="step=0"/>'
                   '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'step=0' in str(raised.value) and 'all' in str(raised.value)


@pytest.mark.ui
def test_a_yes_written_as_a_word_is_refused_naming_the_attribute_and_its_element():
    """`autoX="no"` answered True for any non-empty string: the file that means
    "leave this axis alone" ends up pinning a range nobody asked for."""
    path = _write('word_for_a_flag.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><View x0="1" x1="2" y0="3" '
                   'y1="4" autoX="no"/></Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'autoX' in str(raised.value) and '<View>' in str(raised.value)


@pytest.mark.ui
def test_a_number_that_is_not_one_is_refused_with_what_the_file_said():
    path = _write('wide.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><View x0="wide" x1="2" y0="3" '
                   'y1="4"/></Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'wide' in str(raised.value) and 'not a number' in str(raised.value)


@pytest.mark.ui
def test_a_slider_naming_its_axis_but_not_where_it_stands_is_refused_by_that_axis():
    """An absent index is not defaulted to the element the tree stands on: that
    is the silent assumption this element exists to remove."""
    path = _write('slider.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><Cursors>'
                   '<Cursor key="AOS/magnetics/flux_loop"/>'
                   '</Cursors></Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'AOS/magnetics/flux_loop' in str(raised.value) \
        and 'index' in str(raised.value)


@pytest.mark.ui
def test_a_cursor_key_that_leaves_out_one_of_its_three_parts_is_refused_naming_them():
    path = _write('short_key.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><Cursors>'
                   '<Cursor key="magnetics/flux_loop" index="3"/>'
                   '</Cursors></Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'origin' in str(raised.value) and 'magnetics/flux_loop' \
        in str(raised.value)


@pytest.mark.ui
def test_an_element_named_for_the_sliders_is_refused_naming_the_one_that_exists():
    path = _write('sliders.vsess', '<IMASVizSession version="2">'
                   '<Figure key="F" kind="curve"><Sliders/></Figure>'
                   '</IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert '<Sliders>' in str(raised.value) and '<Cursors>' \
        in str(raised.value)


# ---------------------------------------------------------------------------
# The folder, shared with the configurations.

@pytest.mark.ui
def test_a_session_is_named_like_a_configuration_and_kept_in_the_same_folder():
    assert os.path.basename(QVizSessionFile.named('weekend')) == 'weekend.vsess'
    assert os.path.basename(QVizSessionFile.named('weekend.vsess')) \
        == 'weekend.vsess'
    assert os.path.dirname(QVizSessionFile.named('weekend')) \
        == QVizConfigurationFile.directory()


@pytest.mark.ui
def test_a_name_that_names_a_place_rather_than_a_session_is_refused():
    for typed in ('../outside', 'a/b', '', '.'):
        with pytest.raises(ValueError):
            QVizSessionFile.named(typed)

    assert QVizSessionFile.listing() == []


@pytest.mark.ui
def test_the_folder_lists_the_sessions_and_nothing_else():
    for name in ('one.vsess', 'two.pcfg', 'three.notvsess'):
        _write(name, '<IMASVizSession version="1"/>')

    assert QVizSessionFile.listing() == ['one.vsess']


# ---------------------------------------------------------------------------
# What the writer reads out of the application as it stands.

@pytest.mark.ui
def test_the_session_says_how_each_loaded_occurrence_was_asked_for():
    """The slice choice only ever reached the label of the occurrence node.

    Four words are written, and one of them carries the index: `index=7` is the
    fourth choice of the manual, and the two singleton choices are not
    distinguishable by anything but the object itself.
    """
    api = aSession(FakeView())

    figures = QVizSaveSession(api, path=_path('loads.vsess'))
    session = QVizSessionFile.read(figures.execute())

    assert session.cases[0].loads == [QVizSessionLoad('foo', 0, 'all'),
                                      QVizSessionLoad('foo', 1, 'index=7')]


@pytest.mark.ui
def test_an_occurrence_asked_for_the_default_comes_out_as_the_first_slice():
    view = FakeView()
    view.sliceSelections = {}
    api = aSession(view)

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('default.vsess')).execute())

    assert [load.slices for load in session.cases[0].loads] == ['first',
                                                                'first']


@pytest.mark.ui
def test_the_session_records_which_branches_were_open_and_tells_them_apart():
    """`<Expanded ids="foo"/>` is the IDS branch; with an occurrence, the node
    under it. Defaulting one to the other would unfold the wrong level."""
    api = aSession(FakeView())

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('unfolded.vsess')).execute())

    assert session.cases[0].expanded == [QVizSessionExpanded('foo', None),
                                         QVizSessionExpanded('foo', 1)]


@pytest.mark.ui
def test_the_selection_is_written_in_the_order_it_was_picked(qapp):
    view = FakeView()
    api = aSession(view)
    first, second = leaf('a', 'foo/a'), leaf('b', 'foo/b')
    view.signalsList = [first, second]
    QVizSelectNodes(view).selectNode(second)
    QVizSelectNodes(view).selectNode(first)

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('picked.vsess')).execute())

    assert [selection.path for selection in session.cases[0].selection] \
        == ['foo/b', 'foo/a']


@pytest.mark.ui
def test_a_saved_figure_keeps_the_key_the_api_handed_it(qapp):
    """A key is not a label: the *Windows* menu and its *Delete* lines address a
    window by
    it, so a file that renumbered its windows would stop describing the screen."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    assert frame is not None

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('keys.vsess')).execute())

    assert [figure.key for figure in session.figures] == ['Plot1']
    assert [quantity.path for quantity in session.figures[0].quantities] \
        == ['foo/time_slice(i)/vector']
    assert session.figures[0].kind == CURVE


@pytest.mark.ui
def test_a_table_writes_the_cell_each_panel_sits_in(qapp):
    """Read from the layout, the same reading a plot configuration uses."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    first = leaf('vector', 'foo/time_slice(i)/vector')
    second = leaf('theta_vector', 'foo/time_slice(i)/theta_vector')
    view.signalsList = [first, second]
    QVizSelectNodes(view).selectNode(first)
    QVizSelectNodes(view).selectNode(second)
    frame = ownership.keep(QVizPlotAsTable(view, plotAxis='TIME').execute())
    assert frame is not None

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('cells.vsess')).execute())

    figure = session.figures[0]
    assert figure.kind == TABLE
    assert figure.axis == 'TIME'
    assert [(q.path, q.row, q.column) for q in figure.quantities] \
        == [(panel.treeNode.getPath(), row, column)
            for row, column, panel in frame.panelsInTable()]


@pytest.mark.ui
def test_a_window_drawn_by_a_plugin_is_left_out_and_named_by_its_key(qapp,
                                                                     caplog):
    """A plugin window is saved from what the plugin says about it.

    Measured before that stamp existed: four plugin windows of a probe wrote a
    432-byte file holding **0** `<Figure>`, and the same warning came out four
    times -- a session that named its lost windows and lost all of them. A frame
    still without a stamp is named for what it is: a window nothing in the file
    says how it was drawn.
    """
    view = FakeView()
    api = aSession(view)
    api.figureframes['PlotView:1'] = type(str('StubPluginWindow'), (), {})()

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('plugin.vsess')).execute())

    assert session.figures == []
    assert session.cases[0].pluginWindows == []
    assert 'PlotView:1' in caplog.text


@pytest.mark.ui
def test_a_plugin_window_is_written_under_the_case_that_offered_its_entry(qapp,
                                                                        caplog):
    """The gesture belongs to a shot view, so its window is written there.

    The key comes from `figureframes`, which is what the *Windows* menu and its
    *Delete* lines
    menus read; the entry number and the occurrence come from the stamp, because
    measured, neither registered window keeps them: the Profiles panel answers
    neither `figureKey` nor `key`, and the Equilibrium chart has neither.
    """
    view = FakeView()
    api = aSession(view)
    window = type(str('StampedPluginWindow'), (), {})()
    window.pluginWindow = QVizPluginWindow(uri=URI, plugin='VizProfiles_plugin',
                                           entry=0, ids='foo', occurrence=2)
    api.figureframes['PlotView:1'] = window

    path = QVizSaveSession(api, path=_path('stamped.vsess')).execute()
    session = QVizSessionFile.read(path)

    assert session.cases[0].pluginWindows == [
        QVizSessionPluginWindow(key='PlotView:1', plugin='VizProfiles_plugin',
                                entry=0, ids='foo', occurrence=2)]
    assert session.figures == []
    with open(path) as handle:
        body = handle.read()
    assert 'plugin="VizProfiles_plugin"' in body and '<Figure' not in body
    assert 'is not saved' not in caplog.text


@pytest.mark.ui
def test_a_plugin_window_of_a_case_that_is_no_longer_open_is_named(qapp,
                                                                   caplog):
    """Its entry is a line of that view's Plugins menu: with no view, no replay.

    The window is still in `figureframes`, so the save meets it -- and saying
    nothing would leave the user looking for a window the next session will not
    show.
    """
    view = FakeView()
    api = aSession(view)
    window = type(str('OrphanPluginWindow'), (), {})()
    window.pluginWindow = QVizPluginWindow(uri='imas:hdf5?case=9',
                                           plugin='VizProfiles_plugin',
                                           entry=0, ids='foo', occurrence=2)
    api.figureframes['PlotView:1'] = window

    session = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('orphan.vsess')).execute())

    assert session.cases[0].pluginWindows == []
    assert 'PlotView:1' in caplog.text and 'no shot view' in caplog.text


# ---------------------------------------------------------------------------
# The window a plugin drew, and the two answers its entry would have asked.

@pytest.mark.ui
def test_a_plugin_window_comes_back_with_the_answers_its_entry_would_ask():
    """Which entry of which plugin, on which IDS of which case, at which
    occurrence.

    The occurrence is not optional here, even when it is 0: a restore that does
    not carry it must ask for it, and the Profiles plugin asks it through a modal
    `QInputDialog` -- measured, a probe left to answer that one sat for 240 s.
    """
    written = QVizSessionFile(
        cases=[QVizSessionCase(
            uri=URI, dd_version='3.35.0', label=None,
            loads=[QVizSessionLoad('foo', 2, 'first')], expanded=[],
            selection=[],
            pluginWindows=[
                QVizSessionPluginWindow('PlotView:1', 'VizProfiles_plugin', 1,
                                        'foo', 2),
                QVizSessionPluginWindow('EquiPlotView:1', 'equilibriumcharts',
                                        0, 'foo', 0)])],
        figures=[]).write(QVizSessionFile.named('plugins'))
    read = QVizSessionFile.read(written)

    assert read.cases[0].pluginWindows == [
        QVizSessionPluginWindow('PlotView:1', 'VizProfiles_plugin', 1, 'foo', 2),
        QVizSessionPluginWindow('EquiPlotView:1', 'equilibriumcharts', 0,
                                'foo', 0)]
    assert read.figures == []


@pytest.mark.ui
@pytest.mark.parametrize('part', ['key', 'plugin', 'entry', 'ids',
                                  'occurrence'])
def test_a_plugin_window_missing_one_of_its_five_parts_is_refused_naming_it(
        part):
    """Half a gesture is not a gesture the restore can replay.

    A missing occurrence would open the dialog again; a missing entry number
    would draw the other window the same plugin offers -- the Profiles plugin
    offers two on this case, and the key in the file would then name a window
    that is not the one that was saved.
    """
    attributes = {'key': 'PlotView:1', 'plugin': 'VizProfiles_plugin',
                  'entry': '1', 'ids': 'foo', 'occurrence': '2'}
    del attributes[part]
    path = _write('half_window.vsess', """
    <IMASVizSession version="3">
      <Case uri="imas:hdf5?case=1">
        <PluginWindow %s/>
      </Case>
    </IMASVizSession>""" % ' '.join('%s="%s"' % item
                                    for item in attributes.items()))

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert part in str(raised.value) and path in str(raised.value)


@pytest.mark.ui
def test_a_session_of_an_older_version_names_no_plugin_window():
    """Version 1 and version 2 are still read, and hold no plugin window.

    That is the same answer as a screen with none open, which is why nothing here
    is guessed: what a version does not say comes back as the drawing leaves it.
    """
    for version in ('1', '2'):
        path = _write('v%s.vsess' % version, """
        <IMASVizSession version="%s">
          <Case uri="imas:hdf5?case=1"/>
        </IMASVizSession>""" % version)

        assert QVizSessionFile.read(path).cases[0].pluginWindows == []


@pytest.mark.ui
def test_a_plugin_window_written_by_this_release_is_version_8():
    written = QVizSessionFile(
        cases=[QVizSessionCase(uri=URI, dd_version=None, label=None, loads=[],
                               expanded=[], selection=[],
                               pluginWindows=[QVizSessionPluginWindow(
                                   'PlotView:1', 'VizProfiles_plugin', 0,
                                   'foo', 0)])],
        figures=[]).write(QVizSessionFile.named('version'))
    with open(written) as handle:
        body = handle.read()

    assert 'version="8"' in body and '<PluginWindow' in body


@pytest.mark.ui
def test_a_figure_key_already_held_by_a_live_window_is_refused_in_the_log(qapp,
                                                                          caplog):
    """Two frames under one key make one of them unreachable.

    The refusal is consigned to the log panel and costs no window, which is this
    command's contract for every refusal: a session that cannot put one of its
    windows back says so in the log of the case it belongs to, and puts the rest
    back.
    """
    view = FakeView()
    api = aSession(view)
    view.signalsList = [leaf()]
    QVizPlotOneNode(view, view.signalsList[0]).execute()

    assert QVizPlotOneNode(view, view.signalsList[0],
                           figureKey='Plot1').execute() is None

    assert 'Plot1' in caplog.text
    assert list(api.figureframes) == ['Plot1']


@pytest.mark.ui
def test_a_figure_key_the_api_hands_out_is_the_one_the_command_asks_for(qapp):
    view = FakeView()
    api = aSession(view)
    view.signalsList = [leaf()]

    frame = QVizPlotOneNode(view, view.signalsList[0],
                            figureKey='Plot7').execute()

    assert frame.figureKey == 'Plot7'
    assert list(api.figureframes) == ['Plot7']


@pytest.mark.ui
def test_the_stacked_command_takes_the_key_its_file_names(qapp):
    """The third plot command, the same promise.

    A Stacked Plot View is filled from the selection, so its key was the one the
    api handed out whatever the session asked for: a file naming
    `StackedPlotView:7` came back as `StackedPlotView:1`, and the key is the name
    the *Windows* menu and its *Delete* lines address that window by -- the two
    commands
    that read the session's own file.
    """
    view = FakeView()
    api = ownership.keep(aSession(view))
    first = leaf('vector', 'foo/time_slice(i)/vector')
    second = leaf('theta_vector', 'foo/time_slice(i)/theta_vector')
    view.signalsList = [first, second]
    QVizSelectNodes(view).selectNode(first)
    QVizSelectNodes(view).selectNode(second)

    frame = QVizPlotAsStacked(view, plotAxis='TIME',
                              figureKey='StackedPlotView:7').execute()

    assert frame is not None
    assert frame.figureKey == 'StackedPlotView:7'
    assert list(api.figureframes) == ['StackedPlotView:7']


# ---------------------------------------------------------------------------
# What version 2 reads out of a window that is on screen.

@pytest.mark.ui
def test_a_slider_the_user_moved_is_written_with_the_key_that_window_answers(qapp):
    """`sliceControls.indices()` is the band the user moved, and its keys are the
    axes: writing the index alone would leave the restore to guess which slider of
    the figure it belongs to."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    keys = frame.sliceControls.keys()
    assert keys, 'this figure keeps a band of sliders'
    frame.sliceControls.setIndex(keys[0], 2)

    figure = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('moved.vsess')).execute()
    ).figures[0]

    assert [cursor.key for cursor in figure.cursors.cursors] == list(keys)
    assert [cursor.index for cursor in figure.cursors.cursors] \
        == list(frame.sliceControls.indices().values())


@pytest.mark.ui
def test_a_folded_band_is_written_as_folded(qapp):
    """A curve figure folds its band to one summary line; whether it was folded
    is on the screen and costs one attribute."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    assert frame.sliceControls.isFoldable()

    figure = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('unfolded.vsess')).execute()
    ).figures[0]
    assert figure.cursors.folded is False

    frame.sliceControls.toggleFold()
    figure = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('folded.vsess')).execute()
    ).figures[0]
    assert figure.cursors.folded is True


@pytest.mark.ui
def test_a_window_that_fits_itself_writes_no_range_and_a_zoom_writes_one_axis_at_a_time(qapp):
    """The axes are pinned apart, because `setRange` with `disableAutoRange`
    turns auto off only for the axes whose range arrives."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    box = frame.pgPlotWidget.getViewBox()

    def saved():
        return QVizSessionFile.read(
            QVizSaveSession(api, path=_path('range.vsess')).execute()
        ).figures[0].view

    assert saved() is None

    box.setRange(xRange=[0., 1.], padding=0., disableAutoRange=True)
    state = saved()
    assert (state.autoX, state.autoY) == (False, True)
    assert state.x0 == pytest.approx(0.) and state.x1 == pytest.approx(1.)


@pytest.mark.ui
def test_the_place_of_a_window_is_taken_from_the_mdi_window_that_holds_it(qapp):
    """`mdiWindowOf` is the reading the *Windows* menu uses, so the
    file describes the window those menus address -- hidden included, because
    hidden is not closed."""
    area = ownership.keep(QMdiArea())
    api = ownership.keep(Viz_API(parent=area))
    view = FakeView()
    view.imas_viz_api = api
    api.DTVlist = [view]
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    api.addPlotWidgetToMDI(frame)

    window = api.mdiWindowOf(frame)
    assert window is not None
    window.setGeometry(120, 90, 640, 420)
    window.hide()

    state = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('place.vsess')).execute()
    ).figures[0].window
    assert (state.x, state.y, state.w, state.h) == (120, 90, 640, 420)
    assert state.hidden is True and state.maximized is False


@pytest.mark.ui
def test_a_figure_with_no_window_of_its_own_says_so_and_keeps_the_rest(qapp,
                                                                      caplog):
    """An api with no MDI area holds figures with no subwindow: their geometry is
    not invented, and the user hears why the restore will place that window
    itself."""
    view = FakeView()
    api = ownership.keep(aSession(view))
    view.signalsList = [leaf()]
    frame = ownership.keep(QVizPlotOneNode(view, view.signalsList[0]).execute())
    assert api.mdiWindowOf(frame) is None

    figure = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('no_window.vsess')).execute()
    ).figures[0]

    assert figure.window is None
    assert figure.key == 'Plot1'
    assert 'Plot1' in caplog.text and 'MDI area' in caplog.text


@pytest.mark.ui
def test_a_window_of_panels_writes_neither_a_range_nor_a_band(qapp):
    """What a version 2 `<Figure>` cannot say, and so does not pretend to keep.

    A table keeps one band of sliders **per panel**, and a panel's sliders belong
    to a cell: the element would have to name the cell, which is the shape of the
    table's places and not of a `<Cursors>` under a `<Figure>`. An image window
    answers one view box per picture, so one range for several pictures would say
    something nobody set. Both come back as the drawing leaves them.
    """
    view = FakeView()
    api = ownership.keep(aSession(view))
    first = leaf('vector', 'foo/time_slice(i)/vector')
    second = leaf('theta_vector', 'foo/time_slice(i)/theta_vector')
    view.signalsList = [first, second]
    QVizSelectNodes(view).selectNode(first)
    QVizSelectNodes(view).selectNode(second)
    frame = ownership.keep(QVizPlotAsTable(view, plotAxis='TIME').execute())
    assert frame.panels()[0].sliceControls.keys()

    figure = QVizSessionFile.read(
        QVizSaveSession(api, path=_path('table.vsess')).execute()
    ).figures[0]

    assert figure.kind == TABLE
    assert figure.view is None and figure.errors is None
    assert figure.cursors is None


# ---------------------------------------------------------------------------
# The session of the run that is ending.

@pytest.mark.ui
def test_the_session_the_close_writes_is_a_file_of_the_folder_that_can_be_found():
    """The last session is not a hidden state: it is a session of the folder, and
    the *Load session* menu lists it under this name."""
    assert os.path.basename(QVizSessionFile.lastSession()) \
        == 'last_session.vsess'
    assert QVizSessionFile.hasLastSession() is False

    aSessionFile().write(QVizSessionFile.lastSession())

    assert QVizSessionFile.hasLastSession() is True
    assert QVizSessionFile.listing() == ['last_session.vsess']


# ---------------------------------------------------------------------------
# The two entries of the main menu moved to ``test_75`` with the menu itself:
# they had been pinned on the start panel's right-click pop-up, and a session is
# the whole screen, so it is the application window's *File* menu that offers
# them. What this file owns is the file -- including that the name the close
# writes is one the *Load session* list shows.

# ---------------------------------------------------------------------------

def _write(name, body):
    path = os.path.join(QVizConfigurationFile.directory(), name)
    with open(path, 'w') as handle:
        handle.write(body)
    return path


def _path(name):
    return os.path.join(QVizConfigurationFile.directory(), name)


# ---------------------------------------------------------------------------
# Version 4: what a hand left on a trace or a label.

def aStyledFigure():
    """One figure, its second trace coloured, its left axis bolded, its title set."""
    coloured = QVizSessionQuantity(
        'magnetics/bpol(0)/x', 0, URI, None, None,
        styles=(QVizSessionCurveStyle(
            trace=1,
            attributes={'color': '#ff0000', 'width': '3',
                        'symbol': 'circle'}),))
    panel = QVizSessionQuantity(
        'foo/time_slice(i)/vector', 0, URI, 1, 1,
        styles=(QVizSessionCurveStyle(trace=0,
                                      attributes={'color': '#00ff00'}),),
        text=(QVizSessionTextStyle(side='left', attributes={'bold': '1'}),))
    return QVizSessionFigure(
        key='Plot1', kind=CURVE,
        quantities=[QVizSessionQuantity('magnetics/flux_loop(3)/flux/data', 0,
                                        URI, None, None),
                    coloured, panel],
        axis=None, tensor=False,
        text=(QVizSessionTextStyle(side='title',
                                   attributes={'text': 'Flux loops',
                                               'size': '22px'}),
              QVizSessionTextStyle(side='left',
                                   attributes={'bold': '1',
                                               'italic': '0',
                                               'size': '20px'})))


@pytest.mark.ui
def test_what_a_hand_left_on_a_trace_and_a_label_comes_back_through_the_file():
    written = QVizSessionFile(cases=[], figures=[aStyledFigure()]).write(
        QVizSessionFile.named('styled'))
    read = QVizSessionFile.read(written)

    assert read.figures[0].text == aStyledFigure().text
    assert read.figures[0].quantities[0].styles == ()
    assert read.figures[0].quantities[0].text == ()
    assert read.figures[0].quantities[1].styles == \
        aStyledFigure().quantities[1].styles
    # The labels of a panel live under its quantity, and the labels of the figure
    # under the figure: two places because a panel owns its plot item.
    assert read.figures[0].quantities[2].text == \
        aStyledFigure().quantities[2].text
    assert read.figures[0].quantities[2].styles == \
        aStyledFigure().quantities[2].styles


@pytest.mark.ui
def test_a_cleared_title_is_written_as_cleared_and_not_as_no_title():
    """`text=""` is a style: a file holding only the font would write the default back."""
    figure = QVizSessionFigure(
        key='Plot1', kind=CURVE, quantities=[], axis=None, tensor=False,
        text=(QVizSessionTextStyle(side='title',
                                   attributes={'text': '', 'size': '18px'}),))

    written = QVizSessionFile(cases=[], figures=[figure]).write(
        QVizSessionFile.named('cleared'))
    read = QVizSessionFile.read(written)

    assert read.figures[0].text == (QVizSessionTextStyle(
        side='title', attributes={'text': '', 'size': '18px'}),)
    assert 'text=""' in open(written).read()


@pytest.mark.ui
def test_a_window_nobody_styled_writes_neither_element():
    """Every trace carries a pen since T33, so writing them all would pin the palette.

    A session that wrote the colour of every trace would come back with the colours
    of the day it was saved; the file says nothing about a trace nobody touched and
    the palette colours it again for the case it is read against.
    """
    written = QVizSessionFile(cases=[], figures=[QVizSessionFigure(
        'Plot1', CURVE,
        [QVizSessionQuantity('a/b', 0, URI, None, None)], axis=None,
        tensor=False)]).write(QVizSessionFile.named('plain'))
    with open(written) as handle:
        body = handle.read()

    assert '<Style' not in body and '<TextStyle' not in body
    assert QVizSessionFile.read(written).figures[0].text == ()


@pytest.mark.ui
@pytest.mark.parametrize('version', ['1', '2', '3'])
def test_a_file_of_an_older_version_names_no_style(version):
    """A version 3 file holds no `<Style>`, which is a figure nobody coloured."""
    path = _write('v%s_style.vsess' % version, """
    <IMASVizSession version="%s">
      <Figure key="Plot1" kind="curve">
        <Quantity path="a/b" occurrence="0"/>
      </Figure>
    </IMASVizSession>""" % version)

    read = QVizSessionFile.read(path)
    assert read.figures[0].text == ()
    assert read.figures[0].quantities[0].styles == ()
    assert read.figures[0].quantities[0].text == ()


@pytest.mark.ui
@pytest.mark.parametrize('body,expected', [
    ('<Style color="#ff0000"/>', 'no trace'),
    ('<Style trace="0"/>', 'styles nothing'),
    ('<Style trace="0" colour="#ff0000"/>', 'a style names'),
    ('<Style trace="zero" color="#ff0000"/>', 'trace'),
    ('<Style trace="-1" color="#ff0000"/>', 'ranked from 0'),
    ('<Stlye trace="0" color="#ff0000"/>', '<Stlye>'),
])
def test_a_style_that_cannot_be_put_back_is_refused_at_the_file(body, expected):
    """Half a style is not a style with the other half missing: it is a guess."""
    path = _write('style.vsess',
                  '<IMASVizSession version="4"><Figure key="F" kind="curve">'
                  '<Quantity path="a/b" occurrence="0">%s</Quantity>'
                  '</Figure></IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)
    assert 'style.vsess' in str(raised.value)


@pytest.mark.ui
@pytest.mark.parametrize('body,expected', [
    ('<TextStyle side="middle" bold="1"/>', 'a plot item labels'),
    ('<TextStyle side="title"/>', 'it styles nothing'),
    ('<TextStyle side="left" weight="bold"/>', 'a style names'),
])
def test_a_label_style_that_names_nothing_puttable_is_refused(body, expected):
    path = _write('label.vsess',
                  '<IMASVizSession version="4"><Figure key="F" kind="curve">'
                  '%s</Figure></IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)


@pytest.mark.ui
def test_the_words_of_the_file_are_the_words_the_frame_answers():
    """The seam between the format and the styling record, pinned in both halves.

    `QVizPlotStyling` names the attributes of a pen and `QVizSessionFile` names the
    attributes of a `<Style>`. Two lists that drift apart are a style silently
    dropped on the way to the file, and neither module would say a word.
    """
    from imasviz.VizGUI.VizPlot.QVizPlotStyling import CURVE_ATTRIBUTES, \
        TEXT_ATTRIBUTES

    assert CURVE_STYLE_ATTRIBUTES == tuple(CURVE_ATTRIBUTES)
    assert TEXT_STYLE_ATTRIBUTES == tuple(TEXT_ATTRIBUTES)
    assert TEXT_SIDES == ('title', 'bottom', 'left', 'top', 'right')


# ---------------------------------------------------------------------------
# Version 5: the colours of a picture window.

def aPictureFigure(map=None, low=None, high=None):
    """A picture window, and whatever of its colour scale a hand was on."""
    return QVizSessionFigure(
        key='Image1', kind=IMAGE,
        quantities=[QVizSessionQuantity('e/f', 0, URI, None, None)],
        axis=None, tensor=True,
        scale=QVizSessionColourScale(map=map, low=low, high=high))


@pytest.mark.ui
def test_the_colours_and_the_range_of_a_picture_come_back_through_the_file():
    """One map, one range, and both are the window's -- not one per picture.

    The pictures of a window share a scale because comparing them is the whole
    point of laying them side by side, so the file has one element to say it and
    the restore has one answer to put back.
    """
    written = QVizSessionFile(cases=[], figures=[aPictureFigure(
        map='CET-L9', low=1.5, high=2000.0)]).write(
        QVizSessionFile.named('colours'))
    read = QVizSessionFile.read(written)

    assert read.figures[0].scale == QVizSessionColourScale(map='CET-L9',
                                                           low=1.5,
                                                           high=2000.0)
    body = open(written).read()
    assert '<ColourScale map="CET-L9"' in body, body
    assert 'low="1.5"' in body and 'high="2000.0"' in body, body


@pytest.mark.ui
@pytest.mark.parametrize('arguments', [
    {'map': 'turbo'},
    {'low': 12., 'high': 40.},
    {'low': -3.5, 'high': 3.5},
    {'map': 'CET-D1', 'low': 0.0},
    {'high': 1.0},
])
def test_either_half_of_a_colour_scale_is_a_whole_answer(arguments):
    """A hand that only picked colours left the span the pictures settle on, and
    one that only dragged the handles left the colours this node opens with. Both
    are complete answers, so a file naming one of them is not half a file."""
    written = QVizSessionFile(cases=[],
                              figures=[aPictureFigure(**arguments)]).write(
        QVizSessionFile.named('half'))

    read = QVizSessionFile.read(written)

    assert read.figures[0].scale == QVizSessionColourScale(
        *[arguments.get(name) for name in COLOUR_SCALE_ATTRIBUTES])


@pytest.mark.ui
def test_a_picture_nobody_coloured_writes_no_colour_scale():
    """The default is a property of this node, not a choice of that user.

    Writing the map every window opens with would pin it: a release changing its
    default, or a case opened on a node that resolves the name to another file,
    and the figure comes back dressed in colours nobody picked. The range is the
    same argument about the values of the case the file was written on.
    """
    written = QVizSessionFile(cases=[], figures=[aPictureFigure()]).write(
        QVizSessionFile.named('plain_picture'))
    body = open(written).read()

    assert '<ColourScale' not in body
    assert QVizSessionFile.read(written).figures[0].scale is None, \
        'an element naming nothing is no answer, and the reader says so'


@pytest.mark.ui
@pytest.mark.parametrize('body,expected', [
    ('<ColourScale/>', 'naming none of'),
    ('<ColourScale colour="turbo"/>', 'a colour scale names'),
    ('<ColourScale map=""/>', 'map=""'),
    ('<ColourScale map="   "/>', 'map=""'),
    ('<ColourScale map="turbo" low="20." high="5."/>', 'runs from its low end'),
    ('<ColourScale low="a"/>', 'not a number'),
    ('<ColourScale map="turbo" values="1,2"/>', 'a colour scale names'),
])
def test_a_colour_scale_that_cannot_be_put_back_is_refused_at_the_file(body,
                                                                      expected):
    """Every one of these would reach the window as a guess.

    `low > high` is the one that would not even raise there: pyqtgraph answers the
    midpoint of two reversed ends, so the window would come back with a flat range
    nobody wrote.
    """
    path = _write('scale.vsess',
                  '<IMASVizSession version="5"><Figure key="F" kind="image">'
                  '<Quantity path="e/f" occurrence="0"/>%s'
                  '</Figure></IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)
    assert 'scale.vsess' in str(raised.value)


@pytest.mark.ui
def test_a_colour_scale_under_a_quantity_is_refused_naming_the_quantity():
    """The scale belongs to the window, because the pictures of a window share it.

    A reader that accepted it under a `<Quantity>` would answer a picture whose
    neighbour is drawn with other colours -- the one thing the bar above them
    denies.
    """
    path = _write('scale_on_quantity.vsess',
                  '<IMASVizSession version="5"><Figure key="F" kind="image">'
                  '<Quantity path="e/f" occurrence="0">'
                  '<ColourScale map="turbo"/></Quantity>'
                  '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'ColourScale' in str(raised.value), str(raised.value)


@pytest.mark.ui
@pytest.mark.parametrize('version', ['1', '2', '3', '4'])
def test_a_file_of_an_older_version_names_no_colour_scale(version):
    """A version 4 file holds no `<ColourScale>`, which is a picture drawn with
    the colours it opens with -- not the colours of the run that saved it."""
    path = _write('v%s_colour.vsess' % version, """
    <IMASVizSession version="%s">
      <Figure key="Image1" kind="image">
        <Quantity path="e/f" occurrence="0"/>
      </Figure>
    </IMASVizSession>""" % version)

    read = QVizSessionFile.read(path)

    assert read.figures[0].scale is None


@pytest.mark.ui
def test_the_words_of_the_colour_scale_are_the_words_of_its_record():
    """The file's attributes and the record's fields are one list, not two.

    The other half of this seam -- the three-part answer a picture window gives the
    session, in this order -- is pinned in `test_74`, where a real window is
    present to answer it.
    """
    assert COLOUR_SCALE_ATTRIBUTES == QVizSessionColourScale._fields


# ---------------------------------------------------------------------------
# Version 6: the scale a hand gave the values of a trace.

def aDressedFigure(*transforms):
    """One figure of two curves, and whatever a hand scaled on the first one."""
    return QVizSessionFigure(
        key='Plot1', kind=CURVE,
        quantities=[QVizSessionQuantity('magnetics/flux_loop(0)/flux/data', 0,
                                        URI, None, None,
                                        transforms=transforms),
                    QVizSessionQuantity('magnetics/bpol_probe(0)/field/data', 0,
                                        URI, None, None)],
        axis=None, tensor=False)


@pytest.mark.ui
def test_the_affine_of_a_trace_comes_back_through_the_file():
    """Two numbers under the quantity whose trace they dress.

    The rank is `<Style>`'s rank -- among the traces of *that* quantity -- because
    a quantity read at several rows draws several traces, and the order the window
    holds them in is the order they were drawn, not an identity.
    """
    written = QVizSessionFile(cases=[], figures=[aDressedFigure(
        QVizSessionTransform(trace=0, factor=10.0, offset=-2.5),
        QVizSessionTransform(trace=1, factor=0.25, offset=0.0))]).write(
        QVizSessionFile.named('scaled'))
    read = QVizSessionFile.read(written)

    assert read.figures[0].quantities[0].transforms == (
        QVizSessionTransform(trace=0, factor=10.0, offset=-2.5),
        QVizSessionTransform(trace=1, factor=0.25, offset=0.0))
    assert read.figures[0].quantities[1].transforms == ()
    body = open(written).read()
    assert '<Transform trace="0"' in body and 'factor="10.0"' in body, body
    assert 'offset="-2.5"' in body, body


@pytest.mark.ui
def test_a_reference_that_is_not_a_round_number_comes_back_as_it_was():
    """A normalisation divides by the peak of the case, and the peak is not round.

    The factor is written as `repr(float)`, as a `<View>` range and a
    `<ColourScale>` write their numbers: rounded, a save and a restore would move
    the curve, and two traces divided by one reference would stop being comparable
    by the hundredth the rounding cost them.
    """
    reference = 0.06196762900799513
    written = QVizSessionFile(cases=[], figures=[aDressedFigure(
        QVizSessionTransform(trace=0, factor=1. / reference,
                             offset=0.0))]).write(
        QVizSessionFile.named('normalised'))

    assert (QVizSessionFile.read(written).figures[0].quantities[0]
            .transforms[0].factor == 1. / reference)


@pytest.mark.ui
def test_a_curve_nobody_scaled_writes_no_transform():
    """(1, 0) is what a freshly drawn curve answers, so it needs no saying.

    A transform is the one state of a window that can be recognised by its own
    value -- no palette hands an affine out, as it hands out a pen -- so there is
    no hand to mistake for the drawing and no record of which traces were touched
    needed to tell them apart.
    """
    written = QVizSessionFile(cases=[], figures=[aDressedFigure()]).write(
        QVizSessionFile.named('plain_curve'))
    body = open(written).read()

    assert '<Transform' not in body
    assert QVizSessionFile.read(
        written).figures[0].quantities[0].transforms == ()


@pytest.mark.ui
@pytest.mark.parametrize('version', ['1', '2', '3', '4', '5'])
def test_a_file_of_an_older_version_names_no_transform(version):
    """A version 5 file holds no `<Transform>`, which is the same answer as a curve
    at the scale the case holds -- not the scale of the run that saved it."""
    path = _write('v%s_transform.vsess' % version, """
    <IMASVizSession version="%s">
      <Figure key="Plot1" kind="curve">
        <Quantity path="a/b" occurrence="0"/>
      </Figure>
    </IMASVizSession>""" % version)

    assert QVizSessionFile.read(
        path).figures[0].quantities[0].transforms == ()


@pytest.mark.ui
@pytest.mark.parametrize('body,expected', [
    ('<Transform factor="2"/>', 'no trace'),
    ('<Transform trace="0"/>', 'transforms nothing'),
    ('<Transform trace="0" factor="1"/>', '(1, 0)'),
    ('<Transform trace="0" factor="1" offset="0"/>', '(1, 0)'),
    ('<Transform trace="0" facteur="2"/>', 'a transform names'),
    ('<Transform trace="zero" factor="2"/>', 'trace'),
    ('<Transform trace="-1" factor="2"/>', 'ranked from 0'),
    ('<Transform trace="0" factor="a"/>', 'not a number'),
    ('<Tranform trace="0" factor="2"/>', '<Tranform>'),
])
def test_a_transform_that_cannot_be_put_back_is_refused_at_the_file(body,
                                                                    expected):
    """The same refusals as a `<Style>`, one level deeper than the element guard.

    A transform that does not say which trace it dresses would have to go on every
    trace of its quantity: a figure of three rows of one quantity would come back
    with three curves scaled by a gesture made on one of them.
    """
    path = _write('transform.vsess',
                  '<IMASVizSession version="6"><Figure key="F" kind="curve">'
                  '<Quantity path="a/b" occurrence="0">%s</Quantity>'
                  '</Figure></IMASVizSession>' % body)

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert expected in str(raised.value), str(raised.value)
    assert 'transform.vsess' in str(raised.value)


@pytest.mark.ui
def test_a_file_that_names_only_a_factor_puts_the_curve_there():
    """`<Transform trace="1" factor="2"/>` is a scale, not an incomplete answer.

    The offset of a curve nobody shifted is 0, and a hand correcting a file by hand
    writes the number it changed. A refusal here would send that hand back through
    the application to say what the file already says.
    """
    path = _write('factor_only.vsess',
                  '<IMASVizSession version="6"><Figure key="F" kind="curve">'
                  '<Quantity path="a/b" occurrence="0">'
                  '<Transform trace="1" factor="2"/></Quantity>'
                  '</Figure></IMASVizSession>')

    assert (QVizSessionFile.read(path).figures[0].quantities[0].transforms
            == (QVizSessionTransform(trace=1, factor=2.0, offset=0.0),))


@pytest.mark.ui
def test_a_transform_under_the_figure_is_refused_naming_the_figure():
    """The affine belongs to a trace, not to the window.

    `<View>` and `<ColourScale>` are the window's, because a zoom and a colour map
    answer for a whole window. A scale over values answers for one curve: dressing
    every curve of a figure because one was multiplied is the opposite of what the
    gesture asked for.
    """
    path = _write('transform_on_figure.vsess',
                  '<IMASVizSession version="6"><Figure key="F" kind="curve">'
                  '<Transform trace="0" factor="2"/>'
                  '<Quantity path="a/b" occurrence="0"/>'
                  '</Figure></IMASVizSession>')

    with pytest.raises(ValueError) as raised:
        QVizSessionFile.read(path)

    assert 'Transform' in str(raised.value), str(raised.value)


@pytest.mark.ui
def test_the_words_of_the_transform_are_the_words_of_its_record():
    """`factor` then `offset`, in the file and in the record -- one list, not two.

    `QVizCurveTransform.affine()` answers a factor and then an offset, and the file
    writes its attributes in that order; `trace` is the identifier, as it is for a
    `<Style>`, and is not part of the answer. The other half of the seam -- a real
    window answering the affine -- is pinned in `test_181`.
    """
    assert TRANSFORM_ATTRIBUTES == QVizSessionTransform._fields[1:]
