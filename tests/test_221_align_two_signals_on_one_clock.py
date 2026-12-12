# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Two series on one clock, pinned before a case and wired to the wire after.

`test_155` pins the spectral facts of one series and of a pair that already
shares a clock; this pins the read that makes a pair on **two** clocks
answerable -- `VizAnalysis.align` -- the way it is offered: the pure layer
first (a known lag survives the resampling, the grid follows the slower
clock unless a step is named, the window narrows and clamps, the refusals
name their reasons), then the gesture through the wire (``align`` is an
action of ``analyze_signal`` and resolves to the gesture), then the same
gesture on the reference case, skipping when it is not reachable.

The synthetic pair is the shape the alignment exists for: a slow series
(100 Hz) and a fast one (1 kHz) carrying the same 3 Hz oscillation, the
fast one shifted by a known lag. `cross_correlation` refuses that pair on
its native clocks -- by its length first, by its spacing once the lengths
match -- and answers it once both stand on one grid.
"""

import numpy as np
import pytest

from imasviz.VizAnalysis.align import align_signals
from imasviz.VizAnalysis.spectra import cross_correlation
from imasviz.VizAgent.tools import resolveCall
from mcp_server.core import McpGuiCore

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)

pytestmark = [pytest.mark.case, pytest.mark.ui]

FLUX = 'magnetics.flux_loop[3].flux.data'
BPOLO = 'magnetics.bpol_probe[0].field.data'

# --- the synthetic pair -------------------------------------------------

DT_SLOW = 0.01          # 100 Hz
DT_FAST = 0.001         # 1 kHz
FREQ = 3.0
LAG_S = 0.05            # the fast series trails the slow one by 50 ms

T_SLOW = np.arange(0.0, 2.0 - DT_SLOW / 2, DT_SLOW)
T_FAST = np.arange(0.0, 2.0 - DT_FAST / 2, DT_FAST)
Y_SLOW = np.sin(2.0 * np.pi * FREQ * T_SLOW)
Y_FAST = np.sin(2.0 * np.pi * FREQ * (T_FAST - LAG_S))


def _lagOf(block):
    """The lag and correlation `cross_correlation` reads off the aligned pair."""
    return cross_correlation(block['time'], block['y1'],
                             block['time'], block['y2'])


# ---------------------------------------------------------------- the grid

def test_the_lag_survives_the_alignment():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST)
    out = _lagOf(block)
    assert out['lag_time'] == pytest.approx(LAG_S, abs=0.02)
    assert out['correlation'] > 0.75


def test_the_pair_correlate_refuses_is_the_pair_align_answers():
    # The refusal first, so the alignment is pinned as the answer to it.
    # Two shapes, and the order they refuse in is the pin: a pair of
    # different lengths is refused by its length, and a pair of one length
    # on two clocks by its clock -- the alignment answers both, because it
    # resamples before anything is measured. Each refusal also names the way
    # out -- the align read -- not just the reason it stops, so an agent (or a
    # user reading it) sees the exit without knowing the gesture's name.
    with pytest.raises(ValueError, match=r'length.*align'):
        cross_correlation(T_SLOW, Y_SLOW, T_FAST, Y_FAST)
    tShort = np.arange(len(T_SLOW)) * DT_FAST
    with pytest.raises(ValueError, match=r'clock.*align'):
        cross_correlation(T_SLOW, Y_SLOW, tShort,
                          np.sin(2.0 * np.pi * FREQ * (tShort - LAG_S)))
    out = _lagOf(align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST))
    assert out['lag_time'] == pytest.approx(LAG_S, abs=0.02)


def test_the_grid_follows_the_slower_clock_by_default():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST)
    assert block['dt_s'] == pytest.approx(DT_SLOW)
    assert block['t_start_s'] == pytest.approx(0.0, abs=DT_FAST)
    assert block['t_end_s'] <= T_FAST[-1] + 1e-9
    assert block['num_points'] == len(block['time']) >= 5
    assert block['native_fs_hz'] == pytest.approx([1.0 / DT_SLOW,
                                                   1.0 / DT_FAST])


def test_a_named_step_sets_the_grid():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST, dt=0.005)
    assert block['dt_s'] == pytest.approx(0.005)
    assert block['fs_hz'] == pytest.approx(200.0)


def test_the_window_narrows_to_what_it_names():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST,
                          t_start=0.5, t_end=1.0)
    assert block['t_start_s'] == pytest.approx(0.5, abs=DT_SLOW)
    assert block['t_end_s'] <= 1.0 + 1e-9


# ------------------------------------------------------- the anti-aliasing

def test_the_fast_series_is_the_one_filtered():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST)
    assert block['anti_aliased'] == [False, True]


def test_anti_alias_off_leaves_both_series_unfiltered():
    block = align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST, anti_alias=False)
    assert block['anti_aliased'] == [False, False]
    # The lag still answers -- the point of the filter is a correlation read
    # off a folded series, and this pin does not claim the unfiltered read
    # fails, only that the switch says which series it touched.
    assert _lagOf(block)['lag_time'] == pytest.approx(LAG_S, abs=0.02)


# ---------------------------------------------------------------- refusals

def test_a_pair_that_does_not_overlap_is_refused_by_its_spans():
    with pytest.raises(ValueError, match='do not overlap'):
        align_signals(T_SLOW, Y_SLOW, T_FAST + 10.0, Y_FAST)


def test_a_window_outside_the_overlap_is_refused():
    with pytest.raises(ValueError, match='do not overlap'):
        align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST, t_start=5.0)


def test_a_window_too_narrow_for_its_step_is_refused():
    with pytest.raises(ValueError, match='narrow'):
        align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST,
                      dt=0.005, t_start=0.0, t_end=0.01)


def test_a_step_that_is_not_a_step_is_refused():
    with pytest.raises(ValueError, match='positive'):
        align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST, dt=0.0)


def test_a_series_of_one_point_has_no_clock_to_align_on():
    with pytest.raises(ValueError, match='two are the least'):
        align_signals(T_SLOW[:1], Y_SLOW[:1], T_FAST, Y_FAST)


def test_abscissae_and_ordinates_must_pair():
    with pytest.raises(ValueError, match='must match'):
        align_signals(T_SLOW, Y_SLOW, T_FAST, Y_FAST[1:])


# ------------------------------------------------- the cleaning of a read

def test_nans_and_an_unsorted_clock_are_cleaned_before_the_grid():
    t = T_SLOW.copy()
    y = Y_SLOW.copy()
    t[10], t[11] = t[11], t[10]          # one swapped pair: not monotone
    y[50] = np.nan                       # a point without a value
    block = align_signals(t, y, T_FAST, Y_FAST)
    assert np.all(np.diff(block['time']) > 0)
    assert np.all(np.isfinite(block['y1']))
    assert _lagOf(block)['lag_time'] == pytest.approx(LAG_S, abs=0.02)


# ------------------------------------------------------- the wire, and the case

def test_align_is_an_action_of_analyze_signal_and_reaches_the_gesture():
    member, args = resolveCall(
        'analyze_signal', {'action': 'align', 'uri': 'imas:hdf5?path=/fake',
                           'path': 'a.b', 'path_b': 'a.c', 'dt_ms': 5.0})
    assert member == 'align_signals'
    assert args == {'uri': 'imas:hdf5?path=/fake', 'path': 'a.b',
                    'path_b': 'a.c', 'dt_ms': 5.0}


@pytest.fixture(scope='module')
def core(qapp, tmp_path_factory):
    """One self-contained session: the case open and magnetics loaded, the
    way `test_156` keeps its session."""
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    home = tmp_path_factory.mktemp('alignHome')
    patch = pytest.MonkeyPatch()
    patch.setenv('HOME', str(home))
    session = McpGuiCore()
    session.open_case(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    session.load_ids(CASE_URI, 'magnetics', 0)
    try:
        yield session
    finally:
        for key in list(getattr(session.api, 'figureframes', []) or {}):
            try:
                session.close_window(key)
            except Exception:
                pass
        patch.undo()


def test_align_answers_on_the_reference_case(core):
    out = core.align_signals(CASE_URI, FLUX, BPOLO)
    assert out['path'] == FLUX and out['path_b'] == BPOLO
    assert out['dt_ms'] > 0
    assert out['num_points'] >= 5
    assert out['t_start_s'] < out['t_end_s']
    assert len(out['native_fs_hz']) == 2
    assert len(out['anti_aliased']) == 2
    corr = out['correlation']
    assert -1.0 <= corr['correlation'] <= 1.0
    assert isinstance(corr['lag_samples'], int)


def test_a_leaf_the_case_does_not_hold_is_refused(core):
    with pytest.raises(ValueError):
        core.align_signals(CASE_URI, 'magnetics.not_a_leaf.data', BPOLO)


def test_an_anti_alias_left_out_is_the_true_the_note_promises(core):
    # The schema answers `boolean | null` with "true left out": an explicit
    # null is the default, not a switch off.
    out = core.align_signals(CASE_URI, FLUX, BPOLO, anti_alias=None)
    assert out['num_points'] >= 5