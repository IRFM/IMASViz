# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license is deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The surface that cuts a shot into its physical phases.

The math is pinned in `test_199` on a synthetic signal; this pins the wiring
around it, on the one read the surface already holds:

* the **read** -- `find_plasma_phases` answers on the same read
  `get_signal` does, so a leaf the read answers as anything but one curve
  is refused by name, and a leaf it answers empty is refused the way the
  read refuses;
* the **mark** -- one vertical per boundary on a curve figure, capped:
  past the cap the lines are a wall and the report is the shape that
  many wants, so the cap is a refusal with the report named; and
* the **report** -- the same cut, the segments in a table and the
  plateaus of every signal, on the one report page the other reports
  keep.

The stand-in parts need no case at all (the cap, a refusal the read
answers); the case parts run on the two cases the node holds -- 54924 for
the auxiliary source (its LH power, the on and the off, the plateaus the
source held) and 55799 for the current (its ramp-up, its plateau, its
flat-top, its shutdown) -- and skip when a case is not reachable, the
way `test_153` does.
"""

import types

import pyqtgraph as pg
import pytest

from imasviz.VizAgent.core import EVENT_MARKER_CAP
from imasviz.VizUtils import QVizPreferences
from mcp_server.core import McpGuiCore

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      RANK3_CASE_DATA_DICTIONARY_VERSION, RANK3_CASE_URI,
                      case_uri_or_skip, rank3_case_uri_or_skip)

LH_PATH = 'lh_antennas.antenna[0].power_forward.data'
IP_PATH = 'magnetics.method[0].ip.data'

pytestmark = [pytest.mark.case, pytest.mark.ui]


class FakePlot:
    """The one a stand-in curve figure keeps: it takes and drops markers."""

    def __init__(self):
        self.items = []

    def addItem(self, line):
        self.items.append(line)

    def removeItem(self, line):
        self.items.remove(line)


def _fakeCurveFigure():
    frame = types.SimpleNamespace()
    frame.pgPlotWidget = FakePlot()
    frame._eventMarkers = []
    return frame


def _plateaus(n):
    """`n` non-overlapping plateaus, each 1 s wide and 1 s apart: `2n`
    unique edges, the way a reported plateau list reads."""
    return [{'t0': float(2 * i), 't1': float(2 * i + 1)} for i in range(n)]


def _signal(name, role, n):
    """One signal's entry: `n` non-overlapping plateaus, the shape the cut
    answers per signal -- name, role, and the plateaus it holds."""
    return {'name': name, 'role': role, 'plateaus': _plateaus(n)}


def _phaseBlock(count):
    """`count` segments along 0..count, with the plateaus that cut them."""
    return {'window': [0.0, float(count)],
            'segments': [{'t0': float(i), 't1': float(i + 1),
                          'duration': 1.0, 'labels': [], 'states': {}}
                         for i in range(count)],
            'signals': []}


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the two cases open, the leaves loaded.

    Stand-in parts (the cap, the read refusals, the report) run against
    the same instance with its window and read stood in; the case parts
    run on the two cases. HOME is patched for the module and undone on
    the way out, the way `test_153` keeps the session clean.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    if rank3_case_uri_or_skip() is None:
        pytest.skip('rank 3 case not reachable: %s' % RANK3_CASE_URI)
    home = tmp_path_factory.mktemp('phasesHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    # The skeleton tree (Show_empty_nodes 1): the summary leaf this surface
    # is refused on holds the leaf but not its values, and the pruning that
    # is the default since 6.9 takes such leaves out of the tree -- the empty
    # read below would then never be reached, the node not being there to
    # address. The skeleton keeps every leaf the dictionary declares, which
    # is the tree this file was written against.
    previous = QVizPreferences.Show_empty_nodes
    QVizPreferences.Show_empty_nodes = 1
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.open_case(RANK3_CASE_URI,
                      RANK3_CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, 'lh_antennas', 0)
    session.load_ids(RANK3_CASE_URI, 'magnetics', 0)
    # the summary of 55799 holds the leaf but not its values: the one
    # case read this surface answers empty
    session.load_ids(RANK3_CASE_URI, 'summary', 0)
    try:
        yield session
    finally:
        QVizPreferences.Show_empty_nodes = previous
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


# ---------------------------------------------------------------------------
# the read: the same one get_signal holds
# ---------------------------------------------------------------------------

def test_a_leaf_the_read_does_not_answer_is_refused(core):
    core._readPhaseSignal(CASE_URI, LH_PATH, None, None)  # answers: the case
    old = core.get_signal
    core.get_signal = lambda *a, **k: {'kind': 'other', 'x': None, 'y': None}
    try:
        with pytest.raises(ValueError, match='multi-array'):
            core._readPhaseSignal(CASE_URI, 'any.leaf', None, None)
    finally:
        core.get_signal = old


def test_a_leaf_the_read_answers_empty_is_refused(core):
    # the case holds the leaf but not its values: the read answers an
    # empty curve, and a phase cannot be cut on that
    with pytest.raises(ValueError, match='no curve a phase can be cut on'):
        core.find_plasma_phases(
            RANK3_CASE_URI, ['summary.global_quantities.ip.value'])


def test_no_signals_is_refused(core):
    with pytest.raises(ValueError, match='signals'):
        core.find_plasma_phases(CASE_URI, [])


def test_signals_that_are_not_a_list_are_refused(core):
    with pytest.raises(ValueError, match='signals'):
        core.find_plasma_phases(CASE_URI, LH_PATH)


# ---------------------------------------------------------------------------
# the mark: capped so a wall does not come across the curve
# ---------------------------------------------------------------------------

def test_past_the_cap_the_report_is_named_not_a_figure(core):
    # 21 non-overlapping plateaus: 42 edges, one past the cap the figure
    # carries
    with pytest.raises(ValueError, match='report'):
        core._addPhaseMarkers(
            _fakeCurveFigure(), 'PlotNo',
            [_signal('lh_antennas.antenna[0].power_forward.data',
                     'aux_lh', 21)])


def test_within_the_cap_every_plateau_edge_gets_a_mark(core):
    frame = _fakeCurveFigure()
    count = core._addPhaseMarkers(
        frame, 'PlotYes',
        [_signal('magnetics.method[0].ip.data', 'current', 3)])
    # 3 plateaus: 3 starts and 3 ends, one mark on each
    assert count == 6
    assert len(frame._eventMarkers) == 6
    assert len(frame.pgPlotWidget.items) == 6
    for line in frame.pgPlotWidget.items:
        assert isinstance(line, pg.InfiniteLine)


def test_a_plateaus_start_is_marked_when_the_shot_opens_on_it(core):
    # the one a head sliver used to swallow: the shot's window opens a hair
    # before the first plateau, and the segment merge folded that sliver
    # into the plateau -- the plateau's start is still a mark, because the
    # marks read the reported plateaus and not the merged segments. The
    # numbers are the 54924 current: window 32.069..48.554, first plateau
    # 32.334..34.254, so the 0.265 s pre-plateau sliver is below the 5 %
    # floor and the merge drops the 32.334 edge of the merged segments.
    import imasviz.VizAnalysis.phases as P
    import numpy as np
    t = np.arange(32.069, 48.554, 0.001)
    v = np.zeros(t.size)
    v[(t >= 32.334) & (t <= 34.254)] = -300e3
    v[t > 34.254] = -500e3
    block = P.segment_phases([{'name': 'summary.global_quantities.ip.value',
                               't': t, 'v': v}])
    frame = _fakeCurveFigure()
    count = core._addPhaseMarkers(frame, 'PlotHead', block['signals'])
    edges = {round(float(p['t0']), 3)
             for s in block['signals'] for p in s['plateaus']} | \
        {round(float(p['t1']), 3)
         for s in block['signals'] for p in s['plateaus']}
    # the first plateau's start is in the marks, the way the text reports it
    first_start = round(
        float(block['signals'][0]['plateaus'][0]['t0']), 3)
    marked = {round(l.pos().x(), 3) for l in frame._eventMarkers}
    assert first_start in marked
    assert marked == edges
    assert count == len(edges)


def test_a_window_that_is_not_a_curve_figure_is_refused(core):
    frame = types.SimpleNamespace(_eventMarkers=[])
    with pytest.raises(ValueError, match='curve figure'):
        core._addPhaseMarkers(
            frame, 'NotACurve',
            [_signal('magnetics.method[0].ip.data', 'current', 2)])


# ---------------------------------------------------------------------------
# the mark, by signal: one colour per signal, the filter, and the clear
# ---------------------------------------------------------------------------

def test_the_marks_are_distinguished_by_their_origin_signal(core):
    # two signals, one colour each: a boundary says which signal made it,
    # so the current's plateaus are told apart from the auxiliary's
    ip = _signal('magnetics.method[0].ip.data', 'current', 2)
    lh = _signal('lh_antennas.antenna[0].power_forward.data', 'aux_lh', 2)
    frame = _fakeCurveFigure()
    count = core._addPhaseMarkers(frame, 'PlotTwo', [ip, lh])
    # 2 plateaus per signal: 4 edges each, 8 marks in all
    assert count == 8
    by_signal = frame._phaseMarkersBySignal
    assert set(by_signal) == {ip['name'], lh['name']}
    # a distinct pen per signal -- the current is not the auxiliary's colour
    assert by_signal[ip['name']]['pen'] != by_signal[lh['name']]['pen']
    # the flat set holds every mark, for the take-all clear
    assert len(frame._eventMarkers) == 8


def test_a_signal_filter_marks_only_that_signals_edges(core):
    # the ask: the ip curve carries the ip plateaus and not the auxiliary's
    ip = _signal('magnetics.method[0].ip.data', 'current', 2)
    lh = _signal('lh_antennas.antenna[0].power_forward.data', 'aux_lh', 3)
    frame = _fakeCurveFigure()
    count = core._addPhaseMarkers(frame, 'PlotIp', [ip, lh],
                                  signal=ip['name'])
    # only the ip edges: 2 plateaus -> 4 marks, the auxiliary's 6 not there
    assert count == 4
    assert set(frame._phaseMarkersBySignal) == {ip['name']}
    assert len(frame.pgPlotWidget.items) == 4


def test_a_signal_the_cut_does_not_hold_is_refused(core):
    # naming a path the cut is not built on is a mark the caller did not ask
    # for: refused, naming the signals the cut does hold
    with pytest.raises(ValueError, match='not one the cut is built on'):
        core._addPhaseMarkers(
            _fakeCurveFigure(), 'PlotRefused',
            [_signal('magnetics.method[0].ip.data', 'current', 2)],
            signal='equilibrium.time_slice[0].global_quantities.w_mhd')


def test_clear_event_marks_by_signal_takes_only_that_signals(core):
    # the current's marks off, the auxiliary's stay -- the tag tells them
    # apart, and the flat set keeps them in sync
    ip = _signal('magnetics.method[0].ip.data', 'current', 2)
    lh = _signal('lh_antennas.antenna[0].power_forward.data', 'aux_lh', 3)
    frame = _fakeCurveFigure()
    core._addPhaseMarkers(frame, 'PlotClear', [ip, lh])
    before = len(frame.pgPlotWidget.items)
    oldWindow = core._windowForKey
    record = types.SimpleNamespace(cases=['uri'])
    core._windowForKey = lambda key: (record, frame)
    try:
        out = core.clear_event_marks('PlotClear', signal=ip['name'])
    finally:
        core._windowForKey = oldWindow
    # the ip's 4 marks off, the auxiliary's 6 still there
    assert out['cleared'] == 4
    assert before - len(frame.pgPlotWidget.items) == 4
    assert len(frame.pgPlotWidget.items) == 6
    assert set(frame._phaseMarkersBySignal) == {lh['name']}
    assert len(frame._eventMarkers) == 6


def test_find_plasma_phases_limits_the_marks_to_the_named_signal(core):
    # the whole wiring: two signals cut, and `signal` keeps only the named
    # one's marks -- the ip curve carries the ip plateaus, not the auxiliary
    t = list(range(0, 100))
    v_ip = [1.0 if 20 <= tt <= 40 else 0.0 for tt in t]
    v_lh = [1.0 if 50 <= tt <= 70 else 0.0 for tt in t]
    ip = 'magnetics.method[0].ip.data'
    lh = 'lh_antennas.antenna[0].power_forward.data'

    def fakeGet(uri, path, **k):
        v = v_ip if 'ip' in str(path) else v_lh
        return {'kind': 'curve', 'x': t, 'y': list(v)}

    oldGet = core.get_signal
    oldWindow = core._windowForKey
    record = types.SimpleNamespace(cases=[CASE_URI])
    try:
        core.get_signal = fakeGet
        fAll = _fakeCurveFigure()
        core._windowForKey = lambda key: (record, fAll)
        outAll = core.find_plasma_phases(CASE_URI, [ip, lh],
                                         figure_key='FAll')
        fIp = _fakeCurveFigure()
        core._windowForKey = lambda key: (record, fIp)
        outIp = core.find_plasma_phases(CASE_URI, [ip, lh], figure_key='FIp',
                                        signal=ip)
    finally:
        core.get_signal = oldGet
        core._windowForKey = oldWindow
    # the answer names the ip as the source of the marks, and only the ip's
    # edges are on the figure -- fewer than the ip and the auxiliary together
    assert outIp['marker_signals'] == [ip]
    assert set(fIp._phaseMarkersBySignal) == {ip}
    assert outAll['marker_signals'] == [ip, lh]
    assert 1 <= outIp['markers'] < outAll['markers']
    assert len(fIp._eventMarkers) == outIp['markers']


def test_find_plasma_phases_refuses_a_signal_without_a_figure(core):
    # the marks sit on a figure: naming the signal without a figure is a
    # filter with nothing to filter
    ip = 'magnetics.method[0].ip.data'
    with pytest.raises(ValueError, match='the marks sit on a figure'):
        core.find_plasma_phases('uri', [ip], signal=ip)


# ---------------------------------------------------------------------------
# the report: one page, the segments and the plateaus in tables
# ---------------------------------------------------------------------------

def test_the_report_is_a_page_that_keeps_the_cut(core):
    record = types.SimpleNamespace(cases=[CASE_URI])
    frame = _fakeCurveFigure()
    oldWindow = core._windowForKey
    oldShot = core.screenshot
    core._windowForKey = lambda key: (record, frame)
    core.screenshot = lambda key: (_ for _ in ()).throw(
        ValueError('no window for the capture'))
    try:
        out = core.find_plasma_phases(CASE_URI, [LH_PATH],
                                      figure_key='PlotX', name='t200_phases')
    finally:
        core._windowForKey = oldWindow
        core.screenshot = oldShot
    assert out['figure'] == 'PlotX'
    assert out['markers'] >= 1
    path = out['saved_to']
    assert path.endswith('t200_phases.html')
    with open(path) as file:
        text = file.read()
    assert LH_PATH in text
    assert 'Phases of the shot' in text
    assert 'aux_heating:' in text
    assert 'aux_off:' in text


# ---------------------------------------------------------------------------
# the case: the two signals a shot is cut on, cut
# ---------------------------------------------------------------------------

def test_54924_cuts_the_auxiliary_source_its_way(core):
    out = core.find_plasma_phases(CASE_URI, [LH_PATH])
    # the shot's window: where the source's power is held
    lo, hi = out['window']
    assert 25.0 < lo < 45.0
    assert 45.0 < hi < 65.0
    labels = [l for s in out['segments'] for l in s['labels']]
    assert any(l.startswith('aux_heating:') for l in labels)
    assert any(l.startswith('aux_off:') for l in labels)
    # the source's plateaus, read off the case: an on and an off, the on
    # in megawatt
    sig = out['signals'][0]
    assert sig['role'] == 'aux_lh'
    assert any(p['value'] >= 1e6 for p in sig['plateaus'])
    assert any(abs(p['value']) <= 1e3 for p in sig['plateaus'])


def test_55799_cuts_the_current_its_way(core):
    out = core.find_plasma_phases(RANK3_CASE_URI, [IP_PATH])
    lo, hi = out['window']
    assert 0.0 <= lo < 10.0
    assert 40.0 < hi < 90.0
    labels = [l for s in out['segments'] for l in s['labels']]
    assert 'ramp_up' in labels
    assert 'flat_top' in labels
    assert 'current_off' in labels
    # the current's plateaus, read off the case: the flat-top in
    # mega-Ampere and the floor on either side of it
    sig = out['signals'][0]
    assert sig['role'] == 'current'
    values = [p['value'] for p in sig['plateaus']]
    assert any(v <= -4e5 for v in values)
    assert any(abs(v) <= 1e3 for v in values)
