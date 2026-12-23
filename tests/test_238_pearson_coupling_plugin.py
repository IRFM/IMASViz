# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The Pearson coupling plugin, pinned on all three of its layers.

The plugin adapts the study of `pearson.md`: a sliding Pearson correlation of
a 1D reference against a matrix of K probe signals, cut into the ramp-up,
flat-top and ramp-down phases of the shot, reported as three descriptors per
phase and drawn as one heatmap per phase. What this file pins, layer by layer:

* **the analysis is the study's, with its vectorisation bugs fixed.**
  `sliding_pearson` is checked against `np.corrcoef` brute force, window by
  window: the study averaged `windows_y` over the **column** axis instead of
  the window axis, spelled `var_x * var_y` -- shapes (M,) against (M, K),
  which cannot broadcast -- strided `n - window_pts` positions and dropped
  the last window, and took its window centres from an `arange` one sample
  short whenever the window is even. The reference case's flat-top window
  (98 samples) is even, so that last one would have answered a correlation
  and its times at different lengths.
* **the phases are read, and a hand moves them.** `phase_markers` over
  `VizAnalysis.phases.segment_phases` finds the flat-top of a current-shaped
  signal; the spin boxes stay editable and *Auto phases* reads them again.
* **a window the case cannot answer costs a sentence, not a dialog.** A
  duration a hand shortens below `MIN_WINDOW` samples on the case's clock
  goes into `skipped` with the reason named in numbers; a redraw the first
  read refuses says its sentence over the canvas, not as a white window;
  a case with no probe family is refused by the catalog in the plugin's own
  words.
* **the isolation options are off by default, and pinned.** The high-pass
  resamples onto a uniform grid first (the WEST clock is not uniform) and
  refuses a cutoff past Nyquist by name; the poloidal mode decomposition
  pulls one pure mode out of a matrix exactly and masks dead probes;
  `analyze_coupling` called with its defaults answers the map it answered
  before the options existed; and the window's mode combo pre-fills the
  high-pass at 10.0 Hz going to the modes -- keeping the slow modes and
  the locking precursors, which a 50.0 Hz cutoff erases -- and resets it
  going back. The envelope stays unchecked: correlating two strictly
  positive envelopes leaves a pink floor over the whole plateau.
* **the window is a figure like the others.** Registered under its own
  `FigureTypes` prefix (`PearsonView:`), in `MENU_ORDER`, parented on the
  shot view and not embedded in the MDI area, stamped for the sessions, put
  back on the screen by a reuse call, hidden and keyed by its close box.
* **the reference spans every IDS the tree holds.** The reference combo
  walks every loaded IDS and occurrence -- the probes' own keeps its bare
  path, any other stands behind its origin (`magnetics/1: …`) -- and
  another IDS keeps its own clock, which `analyze_coupling` interpolates on
  the probes'. The *Reference IDS* combo and its *Load* button ask the case
  for an IDS the tree has not built yet. Measured: `magnetics` occurrence 1
  does not hold the occurrence-0 structure at all -- no `method`, no
  `bpol_probe` -- but `b_field_pol_probe[i].voltage.data` on a **1 MHz**
  clock of 1 000 000 samples over 32.07 to 42.07 s; and `equilibrium`
  (homogeneous_time = 0, loaded in 0.26 s for its first slice) is the named
  refusal of a reference on no single clock.

Measured on the reference case (WEST 54924 run 0, DD 3.35.0): `magnetics`
holds occurrences **[0, 1]**; occurrence 0 carries **17 344** samples on a
clock of 1.84 to 74.69 s (`homogeneous_time = 1`, **median** step
**2.05 ms** -- its mean is 4.2 ms, the clock is not uniform), `bpol_probe`
**130** elements of `field.data` and `flux_loop` **17**; the study's default
window durations (0.02 / 0.20 / 0.01 s) answer **10 / 98 / 5** samples and
all three phases are cut, the ramp-down window standing right on the floor.
The element order of `bpol_probe` is **not** its angle order -- 72 of its
129 steps go backwards and 51 pairs are equal -- so `readMatrix` sorts the
columns by `poloidal_angle` (radians, 0.023 to 6.283 rad): unsorted, the map
answers a jumping y axis and matplotlib warns it cannot build cell edges.
The first run costs **1.34 s**, a second one **0.82 s**.
"""

import logging

import numpy as np
import pytest

# PySide6 before the plugin's matplotlib backend: `backend_qt5agg` walks the
# Qt bindings in order and falls back on PyQt5/PySide2 candidates when
# PySide6.QtCore is not in sys.modules yet, which answers an ImportError at
# import time -- and this file imports the plugin at collection time, before
# any fixture has run.
from PySide6.QtWidgets import QMainWindow, QMenu, QMdiArea  # noqa: F401

from imasviz.Viz_API import titleWithCases
from imasviz.VizDataSource.QVizDataSourceFactory import QVizDataSourceFactory
from imasviz.VizDataSource.QVizIMASDataSource import caseLabel
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizMainMenuController \
    import QVizMainMenuController
from imasviz.VizGUI.VizGUICommands.VizMenusManagement.QVizWindowMenu \
    import QVizWindowMenu
from imasviz.VizPlugins.QVizPluginCatalog import QVizPluginCatalog
from imasviz.VizPlugins.VizPlugin import (IDS, QVizPluginAnswers,
                                          RegisteredPlugins)
from imasviz.VizUtils import FigureTypes, QVizPreferences
from imasviz.VizPlugins.viz_pearson import VizPearsonCoupling \
    as pearson_module
from imasviz.VizPlugins.viz_pearson.pearson_analysis import (
    DEFAULT_DURATIONS, MIN_WINDOW, MODE_NUMBERS, PHASES, analyze_coupling,
    highpass_filter_uniform, ml_descriptors, phase_markers,
    project_poloidal_modes, sliding_cross_correlation, sliding_pearson)
from imasviz.VizPlugins.viz_pearson.VizPearsonCoupling import (
    VizPearsonCoupling, _subpathAfter, defaultReferenceIndex)

from conftest import (CASE_DATA_DICTIONARY_VERSION, CASE_URI,
                      case_uri_or_skip)
from support import ownership

IDS_NAME = 'magnetics'
PLUGIN = 'VizPearsonCoupling'
ENTRY_LABEL = 'Pearson coupling map...'
KIND = FigureTypes.PEARSONPLOTTYPE
FIRST_KEY = KIND + '1'
SECOND_KEY = KIND + '2'
THIRD_KEY = KIND + '3'
REFERENCE_PATH = 'magnetics.method[i].ip.data'

# What the reference case answers, which is what the numbers below are read
# from (see the module docstring for where each one was measured).
OCCURRENCES = [0, 1]
N_SAMPLES = 17344
N_PROBES = 130
FLUX_LOOP_ELEMENTS = 17
DT_MEDIAN = 0.002048492431640625
CORR_SHAPES = {'ramp_up': (7107, N_PROBES),
               'flat_top': (6598, N_PROBES),
               'ramp_down': (3527, N_PROBES)}
WINDOW_PTS = {'ramp_up': 10, 'flat_top': 98, 'ramp_down': 5}
MARKERS = {'t_start': 1.8358, 't_flat_start': 35.0889,
           't_flat_end': 48.8063, 't_end': 74.6867}

pytestmark = [pytest.mark.case, pytest.mark.dd, pytest.mark.ui]


# --------------------------------------------------------------------------
# The analysis: the study's numbers, without its vectorisation bugs
# --------------------------------------------------------------------------

def test_sliding_pearson_matches_brute_force():
    rng = np.random.default_rng(7)
    n, k, window, step = 40, 3, 6, 2
    x = np.cumsum(rng.standard_normal(n))
    y = rng.standard_normal((n, k))
    corr, centers = sliding_pearson(x, y, window, step_pts=step)
    starts = np.arange(0, n - window + 1, step)
    assert corr.shape == (starts.size, k)
    # The centres are the middle sample of every kept window: the study took
    # them from an arange one sample short whenever the window is even.
    assert centers.tolist() == (starts + window // 2).tolist()
    for m, start in enumerate(starts):
        for j in range(k):
            expected = np.corrcoef(x[start:start + window],
                                   y[start:start + window, j])[0, 1]
            assert corr[m, j] == pytest.approx(expected), (m, j)


def test_the_last_window_is_kept():
    # The study strided `n - window_pts` positions and dropped the last one.
    n, window = 12, MIN_WINDOW
    x = np.arange(n, dtype=float)
    corr, centers = sliding_pearson(x, np.column_stack([x * 2 + 1]), window)
    assert corr.shape == (n - window + 1, 1)
    assert centers.tolist() == \
        list(range(window // 2, n - window + 1 + window // 2))


def test_sliding_pearson_refuses_what_it_cannot_read():
    x = np.arange(20, dtype=float)
    with pytest.raises(ValueError, match='rank 1'):
        sliding_pearson(x, x, 5)
    with pytest.raises(ValueError, match='one clock'):
        sliding_pearson(x, np.zeros((19, 2)), 5)
    with pytest.raises(ValueError, match='too short'):
        sliding_pearson(x, np.zeros((20, 2)), MIN_WINDOW - 1)
    with pytest.raises(ValueError, match='does not fit'):
        sliding_pearson(x, np.zeros((20, 2)), 21)
    with pytest.raises(ValueError, match='not a step'):
        sliding_pearson(x, np.zeros((20, 2)), 5, step_pts=0)


def test_a_flat_column_answers_zero_not_a_warning():
    # A column with no variance divides by nothing: the guard answers 0 for
    # every window, and numpy is told to keep quiet about it.
    x = np.arange(20, dtype=float)
    y = np.zeros((20, 2))
    corr, _centers = sliding_pearson(x, y, 5)
    assert corr.shape == (16, 2)
    assert np.all(corr == 0.0)


def test_sliding_cross_correlation_finds_a_known_lead():
    # The sign convention the map draws and the log reads: tau < 0 the
    # column leads the reference (the precursor), tau > 0 the reference
    # leads. The column is a cyclic shift of the reference itself, so the
    # peak is exact -- r = 1 at the shift and, on random noise, nowhere
    # near it -- and every window reads it.
    dt = 0.002
    n, window, max_lag, L = 100, 10, 5, 3
    f = np.random.default_rng(7).standard_normal(n)
    # The column leads the reference by L samples: probe[n] = f[n + L].
    lead, lag_ms, centers = sliding_cross_correlation(
        f, np.roll(f, -L)[:, np.newaxis], window, dt, max_lag)
    n_win = (n - 2 * max_lag) - window + 1
    assert lead.shape == (n_win, 1)
    assert lag_ms.shape == lead.shape
    assert lead == pytest.approx(1.0, abs=1e-9)
    assert lag_ms == pytest.approx(-L * dt * 1000.0)
    # The centres are the middle-sample indices on the input clock, the
    # same convention `sliding_pearson` answers -- but the windows every
    # lag shares start at max_lag, not at 0: the lags that would run off
    # the segment are not windows.
    assert centers.tolist() == \
        list(range(max_lag + window // 2, max_lag + n_win + window // 2))
    # The reference leading: the same shift the other way, positive lag.
    _peak, lag_ms, _centers = sliding_cross_correlation(
        f, np.roll(f, L)[:, np.newaxis], window, dt, max_lag)
    assert lag_ms == pytest.approx(L * dt * 1000.0)


def test_sliding_cross_correlation_refuses_what_it_cannot_read():
    x = np.arange(40, dtype=float)
    with pytest.raises(ValueError, match='rank 1'):
        sliding_cross_correlation(x, x, 5, 0.001, 2)
    with pytest.raises(ValueError, match='one clock'):
        sliding_cross_correlation(x, np.zeros((39, 2)), 5, 0.001, 2)
    with pytest.raises(ValueError, match='too short'):
        sliding_cross_correlation(x, np.zeros((40, 2)), MIN_WINDOW - 1,
                                  0.001, 2)
    with pytest.raises(ValueError, match='not a lag'):
        sliding_cross_correlation(x, np.zeros((40, 2)), 5, 0.001, 0)
    with pytest.raises(ValueError, match='not a step'):
        sliding_cross_correlation(x, np.zeros((40, 2)), 5, 0.0, 2)
    # The segment must hold the window plus the lag on both sides: the
    # lags that would run off it are not windows.
    with pytest.raises(ValueError, match='need 15'):
        sliding_cross_correlation(np.arange(14, dtype=float),
                                  np.zeros((14, 2)), 5, 0.001, 5)


def test_phase_markers_read_a_current_shaped_signal():
    t = np.arange(0.0, 100.0, 0.1)
    v = np.piecewise(t, [t < 20, (t >= 20) & (t <= 80), t > 80],
                     [lambda t: 0.25 * t, lambda t: 5.0,
                      lambda t: 5.0 - 0.25 * (t - 80)])
    markers = phase_markers(t, v, 'ip')
    assert markers['t_start'] < markers['t_flat_start'] \
        < markers['t_flat_end'] < markers['t_end']
    assert markers['t_flat_start'] == pytest.approx(20.0, abs=3.0)
    assert markers['t_flat_end'] == pytest.approx(80.0, abs=3.0)


def test_phase_markers_fall_back_to_the_longest_plateau():
    # A reference that is not the current carries no `flat_top` label: the
    # longest plateau of the signal is what the map is cut on -- not the
    # midpoint the no-plateau fallback answers.
    t = np.arange(0.0, 50.0, 0.1)
    v = np.piecewise(t, [t < 15, (t >= 15) & (t <= 35), t > 35],
                     [lambda t: t / 15.0 * 2.0, lambda t: 2.0,
                      lambda t: 2.0 * (50.0 - t) / 15.0])
    markers = phase_markers(t, v, 'some_quantity')
    assert markers['t_flat_start'] == pytest.approx(15.0, abs=3.0)
    assert markers['t_flat_end'] == pytest.approx(35.0, abs=3.0)


def test_phase_markers_refuse_a_flat_signal():
    with pytest.raises(ValueError):
        phase_markers(np.arange(10.0), np.ones(10), 'ip')


def test_ml_descriptors_are_the_studys_three():
    corr = np.array([[0.0], [1.0], [0.5]])
    out = ml_descriptors(corr, [0.0, 1.0, 2.0])
    assert out['mean_abs_corr'] == pytest.approx((0.0 + 1.0 + 0.5) / 3.0)
    # One column: the probes cannot disagree, and the profile's largest step
    # is 1.0 over a median step of 1 s.
    assert out['std_spatial'] == pytest.approx(0.0)
    assert out['max_rate_change'] == pytest.approx(1.0)

    two = ml_descriptors(np.array([[1.0, -1.0]]), [0.0])
    assert two['mean_abs_corr'] == pytest.approx(1.0)
    assert two['std_spatial'] == pytest.approx(1.0)
    assert two['max_rate_change'] == pytest.approx(0.0)

    empty = ml_descriptors(np.zeros((0, 3)), [])
    assert empty == {'mean_abs_corr': 0.0, 'std_spatial': 0.0,
                     'max_rate_change': 0.0}
    # Without the lag matrix the dict keeps its three numbers and no more.
    assert set(out) == {'mean_abs_corr', 'std_spatial', 'max_rate_change'}


def test_ml_descriptors_grows_the_two_lag_numbers():
    # The time-lag reading hands the optimal lags along: the two extra
    # numbers are read over the windows whose |r| is strong enough to carry
    # a lag -- below the threshold the argmax of noise is noise with a sign.
    corr = np.array([[0.9, 0.1], [-0.8, 0.2]])
    lag = np.array([[-3.0, 7.0], [5.0, -1.0]])
    out = ml_descriptors(corr, [0.0, 1.0], lag_ms=lag)
    assert set(out) == {'mean_abs_corr', 'std_spatial', 'max_rate_change',
                        'mean_abs_lag_ms', 'dominant_lag_ms'}
    # |r| > 0.5: the 0.9 (lag -3) and the -0.8 (lag +5) -- the 0.1 and the
    # 0.2 do not reach the threshold and their lags are not read.
    assert out['mean_abs_lag_ms'] == pytest.approx((3.0 + 5.0) / 2.0)
    assert out['dominant_lag_ms'] == pytest.approx(np.median([-3.0, 5.0]))
    # A phase over noise has no lag to read: NaN, not zero -- a zero would
    # say the columns sit exactly on the reference.
    weak = ml_descriptors(np.full((2, 2), 0.1), [0.0, 1.0],
                          lag_ms=np.ones((2, 2)))
    assert np.isnan(weak['mean_abs_lag_ms'])
    assert np.isnan(weak['dominant_lag_ms'])


def _current_like(dt=0.001, span=100.0):
    t = np.arange(0.0, span, dt)
    v = np.piecewise(t, [t < 0.2 * span, (t >= 0.2 * span) & (t <= 0.7 * span),
                         t > 0.7 * span],
                     [lambda t: 5.0 * t / (0.2 * span), lambda t: 5.0,
                      lambda t: 5.0 * (span - t) / (0.3 * span)])
    return t, v


def test_analyze_coupling_cuts_the_three_phases():
    dt = 0.001
    t, v_ref = _current_like(dt)
    rng = np.random.default_rng(3)
    probes = rng.standard_normal((t.size, 5))
    markers = {'t_start': 0.0, 't_flat_start': 0.2 * 100.0,
               't_flat_end': 0.7 * 100.0, 't_end': 100.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers)
    assert result['dt'] == pytest.approx(dt)
    assert result['n_probes'] == 5
    assert set(result['phases']) == set(PHASES)
    assert result['skipped'] == []
    for name, duration in zip(PHASES, DEFAULT_DURATIONS):
        phase = result['phases'][name]
        window_pts = int(round(duration / dt))
        assert phase['window_pts'] == window_pts
        assert phase['corr'].shape[1] == 5
        assert phase['corr'].shape[0] == phase['t'].size
        assert phase['corr'].shape[0] > 0
        assert set(phase['descriptors']) == {'mean_abs_corr', 'std_spatial',
                                             'max_rate_change'}


def test_a_phase_the_window_cannot_cut_is_named_not_drawn():
    dt = 0.001
    t, v_ref = _current_like(dt)
    probes = np.zeros((t.size, 3))
    markers = {'t_start': 0.0, 't_flat_start': 20.0, 't_flat_end': 70.0,
               't_end': 100.0}
    # A window under the floor on this clock.
    result = analyze_coupling(t, v_ref, t, probes, markers=markers,
                              durations=(0.0001, 0.0001, 0.0001))
    assert result['phases'] == {}
    assert [name for name, _reason in result['skipped']] == list(PHASES)
    assert all('at least %d' % MIN_WINDOW in reason
               for _name, reason in result['skipped'])

    # A phase too short to hold its window: the flat-top window is 0.2 s
    # (200 samples on this clock), and this phase holds 101.
    short = {'t_start': 0.0, 't_flat_start': 49.0, 't_flat_end': 49.1,
             't_end': 100.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=short)
    assert 'flat_top' not in result['phases']
    reasons = [reason for name, reason in result['skipped']
               if name == 'flat_top']
    assert reasons and 'widen the phase or shorten the window' in reasons[0]


def test_a_probe_clock_a_hair_longer_than_the_reference_does_not_empty_a_phase():
    # The reference is interpolated onto the probes' clock with its ends
    # clamped, so the samples past the reference's last instant read the last
    # value instead of emptying the ramp-down.
    dt = 0.001
    t_ref, v_ref = _current_like(dt, span=10.0)
    t_probes = np.arange(0.0, 10.5, dt)
    probes = np.random.default_rng(5).standard_normal((t_probes.size, 4))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.4}
    result = analyze_coupling(t_ref, v_ref, t_probes, probes, markers=markers)
    assert result['skipped'] == []
    assert set(result['phases']) == set(PHASES)


def test_analyze_coupling_refuses_what_it_cannot_read():
    t, v_ref = _current_like(0.001, span=10.0)
    probes = np.zeros((t.size, 3))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    with pytest.raises(ValueError, match='rank 1'):
        analyze_coupling(t, v_ref, t, np.zeros(t.size))
    with pytest.raises(ValueError, match='rows'):
        analyze_coupling(t, v_ref, t[:-1], probes)
    with pytest.raises(ValueError, match='not in order'):
        analyze_coupling(t, v_ref, t, probes,
                         markers={'t_start': 0.0, 't_flat_start': 8.0,
                                  't_flat_end': 2.0, 't_end': 10.0})
    with pytest.raises(ValueError, match='window durations'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         durations=(0.02, 0.2))
    with pytest.raises(ValueError, match='lengths of time'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         durations=(0.0, 0.2, 0.01))
    with pytest.raises(ValueError, match='no span'):
        flat_t = np.zeros(t.size)
        analyze_coupling(flat_t, v_ref, flat_t, probes, markers=markers)


# --------------------------------------------------------------------------
# The isolation options: high-pass, Hilbert envelope, poloidal modes
# --------------------------------------------------------------------------

def test_highpass_passes_through_and_refuses_beyond_nyquist():
    dt = 0.002  # fs 500 Hz -> Nyquist 250 Hz
    t = np.arange(0.0, 10.0, dt)
    sig = np.sin(2 * np.pi * 5.0 * t)
    # A cutoff of 0.0 (the window's default) or None answers the signal as
    # it came -- the map is untouched until a hand asks for a filter.
    assert np.array_equal(highpass_filter_uniform(t, sig, 0.0), sig)
    assert np.array_equal(highpass_filter_uniform(t, sig, None), sig)
    with pytest.raises(ValueError, match='exceeds Nyquist'):
        highpass_filter_uniform(t, sig, 300.0)


def test_highpass_keeps_the_fast_and_takes_the_drift_out():
    dt = 0.001  # fs 1000 Hz: the resampling grid is the clock itself here
    t = np.arange(0.0, 10.0, dt)
    fast = np.sin(2 * np.pi * 120.0 * t)
    drift = np.linspace(0.0, 1.0, t.size)
    out = highpass_filter_uniform(t, fast + drift, 50.0)
    core = slice(2000, -2000)  # past the filter's transients
    # The 120 Hz component survives the 50 Hz cutoff; the slow drift is gone.
    assert np.max(np.abs(out[core] - fast[core])) < 0.15
    alone = highpass_filter_uniform(t, drift, 50.0)
    assert np.max(np.abs(alone[core])) < 0.02


def test_highpass_reads_a_clock_that_is_not_uniform():
    # The WEST magnetics clock, in miniature: gaps of two sizes around a
    # median step (measured on the reference case: median 2.05 ms, mean
    # 4.2 ms). The filter resamples onto the median-step grid and comes
    # back, so the answer keeps the original clock's length.
    rng = np.random.default_rng(19)
    n = 4000
    steps = np.where(rng.random(n - 1) < 0.5, 0.001, 0.004)
    t = np.concatenate([[0.0], np.cumsum(steps)])
    fast = np.sin(2 * np.pi * 60.0 * t)
    drift = np.linspace(0.0, 1.0, n)
    out = highpass_filter_uniform(t, fast + drift, 50.0)
    assert out.shape == (n,)
    core = slice(500, -500)
    assert np.max(np.abs(out[core] - fast[core])) < 0.3


def test_highpass_keeps_the_matrix_shape():
    dt = 0.001
    t = np.arange(0.0, 5.0, dt)
    rng = np.random.default_rng(2)
    matrix = rng.standard_normal((t.size, 3))
    out = highpass_filter_uniform(t, matrix, 50.0)
    assert out.shape == matrix.shape
    one = highpass_filter_uniform(t, matrix[:, 0], 50.0)
    assert one.ndim == 1
    assert one.size == t.size


def test_poloidal_modes_pull_one_mode_out_of_the_matrix():
    n, k = 400, 8
    dt = 0.001
    theta = np.linspace(0.05, 2 * np.pi - 0.05, k)
    t = np.arange(n) * dt
    envelope = 0.5 + 0.5 * np.sin(2 * np.pi * 0.7 * t)
    # A pure m = 2 mode with a breathing amplitude: every sample's spatial
    # profile is one column of the design matrix, so the fit is exact.
    signal = envelope[:, np.newaxis] * np.sin(2 * theta)[np.newaxis, :]
    amps = project_poloidal_modes(signal, theta)
    assert amps.shape == (n, len(MODE_NUMBERS))
    assert amps[:, MODE_NUMBERS.index(2)] == pytest.approx(envelope,
                                                           abs=1e-8)
    for m in MODE_NUMBERS:
        if m != 2:
            assert np.max(amps[:, MODE_NUMBERS.index(m)]) < 1e-6


def test_poloidal_modes_mask_dead_probes():
    theta = np.linspace(0.1, 6.0, 10)
    n = 100
    t = np.arange(n) * 0.01
    envelope = 0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t)
    # A pure m = 1 mode over ten probes, two of them dead: a NaN column and
    # a flat one. The fit runs on the eight that are alive.
    signal = envelope[:, np.newaxis] * np.sin(theta)[np.newaxis, :]
    signal[:, 3] = np.nan
    signal[:, 7] = 0.0
    amps = project_poloidal_modes(signal, theta)
    assert amps.shape == (n, len(MODE_NUMBERS))
    assert amps[:, MODE_NUMBERS.index(1)] == pytest.approx(envelope,
                                                           abs=1e-6)
    for m in MODE_NUMBERS:
        if m != 1:
            assert np.max(amps[:, MODE_NUMBERS.index(m)]) < 1e-6


def test_poloidal_modes_refuse_what_they_cannot_fit():
    theta = np.linspace(0.1, 6.0, 10)
    with pytest.raises(ValueError, match='requires poloidal_angle'):
        project_poloidal_modes(np.zeros((50, 10)), None)
    # Six active probes out of ten: fewer than the two per mode the fit
    # needs for m = 1..4.
    t = np.arange(50) * 0.01
    envelope = 0.5 + 0.5 * np.sin(2 * np.pi * 0.3 * t)
    signal = np.zeros((50, 10))
    signal[:, :6] = envelope[:, np.newaxis] * np.sin(theta[:6])
    with pytest.raises(ValueError, match='only 6 active probes'):
        project_poloidal_modes(signal, theta)


def test_project_poloidal_modes_answers_the_phase_too():
    # A pure m = 2 mode with a positive breathing envelope: every sample's
    # spatial profile is one column of the design matrix, so the fit is
    # exact -- the amplitude is the envelope, and the phase is the constant
    # atan2(sin, cos) = pi/2 of a mode that lives on the sine alone. A mode
    # rotating at a steady frequency would carry a phase ramping at that
    # frequency instead; the unwrapping that turns it into a readable slope
    # is analyze_coupling's, not this projection's.
    n, k = 200, 8
    dt = 0.01
    theta = np.linspace(0.05, 2 * np.pi - 0.05, k)
    t = np.arange(n) * dt
    envelope = 1.0 + 0.3 * np.sin(2 * np.pi * 0.5 * t)
    signal = envelope[:, np.newaxis] * np.sin(2 * theta)[np.newaxis, :]
    amps, phases = project_poloidal_modes(signal, theta, return_phase=True)
    assert amps.shape == (n, len(MODE_NUMBERS))
    assert phases.shape == amps.shape
    assert amps[:, MODE_NUMBERS.index(2)] == pytest.approx(envelope,
                                                           abs=1e-8)
    assert phases[:, MODE_NUMBERS.index(2)] == pytest.approx(np.pi / 2,
                                                             abs=1e-8)
    for m in MODE_NUMBERS:
        if m != 2:
            assert np.max(amps[:, MODE_NUMBERS.index(m)]) < 1e-6
    # The default stays the amplitude alone, as before the phase was asked
    # for -- a bare array, not a pair.
    alone = project_poloidal_modes(signal, theta)
    assert isinstance(alone, np.ndarray)
    assert alone == pytest.approx(amps)


def test_analyze_coupling_amplitudes_mode_answers_amplitude_and_phase():
    # The reading that finds the modes the correlation misses: the phases
    # answer the amplitude and the unwrapped phase on their windows, and no
    # correlation -- a mode rotating at a steady frequency carries a
    # near-zero Pearson r with the current and a strong |B_m|.
    dt = 0.001
    t, v_ref = _current_like(dt, span=10.0)
    theta = np.linspace(0.05, 2 * np.pi - 0.05, 8)
    envelope = 1.0 + 0.3 * np.sin(2 * np.pi * 0.5 * t)
    probes = envelope[:, np.newaxis] * np.sin(2 * theta)[np.newaxis, :]
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers,
                              analysis_mode='amplitudes', angles=theta)
    assert result['n_probes'] == len(MODE_NUMBERS)
    assert result['y_label'] == 'Poloidal mode m'
    assert result['y_axis'].tolist() == [float(m) for m in MODE_NUMBERS]
    assert set(result['phases']) == set(PHASES)
    for name in PHASES:
        phase = result['phases'][name]
        assert 'corr' not in phase and 'descriptors' not in phase
        # Time first, the convention `corr` answers: one column per mode.
        assert phase['amplitude'].shape[1] == len(MODE_NUMBERS)
        assert phase['amplitude'].shape[0] == phase['t'].size
        # The m = 2 column is the envelope on the window's own samples.
        window_t = phase['t']
        assert phase['amplitude'][:, MODE_NUMBERS.index(2)] == \
            pytest.approx(envelope[(t >= window_t[0]) & (t <= window_t[-1])],
                          abs=1e-8)
        assert phase['phase'][:, MODE_NUMBERS.index(2)] == pytest.approx(
            np.pi / 2, abs=1e-8)
    # The decomposition needs the angles: asked for the amplitudes without
    # them, the refusal names what is missing.
    with pytest.raises(ValueError, match='requires poloidal_angle'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         analysis_mode='amplitudes', angles=None)


def test_analyze_coupling_defaults_are_the_map_before_the_options():
    dt = 0.002
    t, v_ref = _current_like(dt, span=10.0)
    probes = np.random.default_rng(13).standard_normal((t.size, 4))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    default = analyze_coupling(t, v_ref, t, probes, markers=markers)
    explicit = analyze_coupling(t, v_ref, t, probes, markers=markers,
                                analysis_mode='raw', highpass_hz=0.0,
                                use_envelope=False, angles=None)
    assert default['n_probes'] == explicit['n_probes'] == 4
    assert default['y_axis'] is None and explicit['y_axis'] is None
    assert default['y_label'] == explicit['y_label'] == 'Probe index'
    for name in PHASES:
        assert default['phases'][name]['corr'] == pytest.approx(
            explicit['phases'][name]['corr'])


def test_analyze_coupling_modes_answers_one_column_per_mode():
    dt = 0.001
    t, v_ref = _current_like(dt, span=10.0)
    theta = np.linspace(0.05, 2 * np.pi - 0.05, 8)
    probes = np.random.default_rng(11).standard_normal((t.size, 8))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers,
                              analysis_mode='modes', angles=theta)
    assert result['n_probes'] == len(MODE_NUMBERS)
    assert result['y_label'] == 'Poloidal mode m'
    assert result['y_axis'].tolist() == [float(m) for m in MODE_NUMBERS]
    assert set(result['phases']) == set(PHASES)
    for name in PHASES:
        phase = result['phases'][name]
        assert phase['corr'].shape[1] == len(MODE_NUMBERS)
        assert phase['corr'].shape[0] == phase['t'].size
    # The decomposition needs the angles: asked for the modes without
    # them, the refusal names what is missing.
    with pytest.raises(ValueError, match='requires poloidal_angle'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         analysis_mode='modes', angles=None)


def test_analyze_coupling_highpass_and_envelope_run_together():
    dt = 0.001  # Nyquist 500 Hz: a 50 Hz cutoff is inside the band
    t, v_ref = _current_like(dt, span=10.0)
    probes = np.random.default_rng(17).standard_normal((t.size, 3))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers,
                              highpass_hz=50.0, use_envelope=True)
    assert set(result['phases']) == set(PHASES)
    for name in PHASES:
        assert result['phases'][name]['corr'].shape[1] == 3
    # A cutoff above the band is refused, envelope or not.
    with pytest.raises(ValueError, match='exceeds Nyquist'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         highpass_hz=600.0, use_envelope=True)


def test_time_lag_reads_a_known_lead_and_a_known_lag():
    # The sign convention end to end: tau < 0 the column leads the
    # reference (the precursor), tau > 0 the reference leads. The column
    # is a cyclic shift of the reference itself, so the peak is exact.
    dt = 0.002
    t = np.arange(0.0, 10.0, dt)
    f = np.random.default_rng(5).standard_normal(t.size)
    L = 5
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    lead = analyze_coupling(t, f, t, np.roll(f, -L)[:, np.newaxis],
                            markers=markers, analysis_mode='time_lag',
                            max_lag_s=0.02)
    # The lag range the answer carries: 20 ms asked, 10 samples of dt.
    assert lead['max_lag_ms'] == pytest.approx(10 * dt * 1000.0)
    assert set(lead['phases']) == set(PHASES)
    flat = lead['phases']['flat_top']
    assert flat['peak_corr'].shape[1] == 1
    assert flat['peak_corr'].shape[0] == flat['t'].size
    assert flat['lag_ms'].shape == flat['peak_corr'].shape
    assert flat['peak_corr'][:, 0] == pytest.approx(1.0, abs=1e-9)
    assert flat['lag_ms'][:, 0] == pytest.approx(-L * dt * 1000.0)
    desc = flat['descriptors']
    assert {'mean_abs_lag_ms', 'dominant_lag_ms'} <= set(desc)
    assert desc['dominant_lag_ms'] == pytest.approx(-L * dt * 1000.0)
    # The reference leading: the same shift the other way, positive lag.
    follow = analyze_coupling(t, f, t, np.roll(f, L)[:, np.newaxis],
                              markers=markers, analysis_mode='time_lag',
                              max_lag_s=0.02)
    assert follow['phases']['flat_top']['lag_ms'][:, 0] == \
        pytest.approx(L * dt * 1000.0)


def test_time_lag_resamples_a_clock_that_is_not_uniform():
    # The WEST `magnetics` clock is not uniform (median 2.05 ms, mean
    # 4.2 ms) and a lag in samples is not one in time on it: the reading
    # resamples onto the median-step grid first. The steps below alternate
    # 0.4 dt and 1.6 dt in equal counts -- the median answers dt, the mean
    # dt too, and the grid is jagged either way.
    dt = 0.002
    steps = dt * np.where(np.arange(5000) % 2 == 0, 0.4, 1.6)
    t = np.concatenate([[0.0], np.cumsum(steps)])
    assert t.size == 5001
    assert float(np.median(np.diff(t))) == pytest.approx(dt)
    L = 5  # the column leads the reference by 10 ms in time
    v_ref = np.sin(2 * np.pi * 5.0 * t)
    probes = np.sin(2 * np.pi * 5.0 * (t + L * dt))[:, np.newaxis]
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers,
                              analysis_mode='time_lag', max_lag_s=0.02)
    assert result['dt'] == pytest.approx(dt)
    for name in PHASES:
        phase = result['phases'][name]
        # The centres lie on the uniform grid, not on the jagged clock --
        # the resampling is what makes a lag in samples one in time.
        assert np.ptp(np.diff(phase['t'])) < 1e-9
    # The lag reads as it was built: the column leads by L samples, and
    # the lags are whole multiples of the median step.
    strong = np.abs(result['phases']['flat_top']['peak_corr'])[:, 0] > 0.5
    assert strong.any()
    lags = result['phases']['flat_top']['lag_ms'][strong, 0]
    assert np.all(lags == pytest.approx(-L * dt * 1000.0))
    assert result['phases']['flat_top']['descriptors']['dominant_lag_ms'] \
        == pytest.approx(-L * dt * 1000.0, abs=0.5)


def test_the_time_lag_reading_refuses_what_it_cannot_read():
    dt = 0.001
    t, v_ref = _current_like(dt, span=10.0)
    probes = np.random.default_rng(13).standard_normal((t.size, 4))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    # The lag range is required by the time-lag readings: asked without
    # it, the refusal names the argument.
    with pytest.raises(ValueError, match='max_lag_s'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         analysis_mode='time_lag')
    # A maximum lag under one sample of the clock is not a lag.
    with pytest.raises(ValueError, match='under one sample'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         analysis_mode='time_lag', max_lag_s=dt / 4.0)
    # An unknown reading is refused by name.
    with pytest.raises(ValueError, match='unknown analysis mode'):
        analyze_coupling(t, v_ref, t, probes, markers=markers,
                         analysis_mode='correlation')


def test_the_default_map_carries_no_lag():
    # Backward compatibility: the map as it was before the time-lag
    # reading -- no lag range, no peak correlation, no lag matrix.
    dt = 0.002
    t, v_ref = _current_like(dt, span=10.0)
    probes = np.random.default_rng(13).standard_normal((t.size, 4))
    markers = {'t_start': 0.0, 't_flat_start': 2.0, 't_flat_end': 8.0,
               't_end': 10.0}
    result = analyze_coupling(t, v_ref, t, probes, markers=markers)
    assert 'max_lag_ms' not in result
    for name in PHASES:
        phase = result['phases'][name]
        assert 'peak_corr' not in phase and 'lag_ms' not in phase


# --------------------------------------------------------------------------
# The plugin's declared surface: no case needed
# --------------------------------------------------------------------------

def test_the_plugin_is_registered_under_its_class_name():
    assert RegisteredPlugins['VizPearsonCoupling'] == \
        'viz_pearson.VizPearsonCoupling'


def test_the_plugin_declares_one_line_on_the_magnetics_root_and_the_case():
    from imasviz.VizPlugins.VizPlugin import CASE, declaredScopes
    plugin = VizPearsonCoupling()
    scopes = declaredScopes(plugin.SCOPE)
    assert len(scopes) == 2
    assert scopes[0].kind == IDS
    assert scopes[0].ids == frozenset({'magnetics'})
    assert scopes[1].kind == CASE
    assert scopes[1].appliesToCase()
    assert len(plugin.ACTIONS) == 1
    action = plugin.ACTIONS[0]
    assert (action.key, action.label) == (0, ENTRY_LABEL)
    assert callable(action.run)


def test_the_kind_is_in_the_menu_order():
    assert KIND == 'PearsonView:'
    assert ('Pearson', 'Figure', KIND) in FigureTypes.MENU_ORDER


def test_the_subpath_after_names_the_quantity_inside_the_array():
    assert _subpathAfter('magnetics.bpol_probe[i].field.data',
                         'bpol_probe') == 'field.data'
    assert _subpathAfter('magnetics.flux_loop[j].flux.data',
                         'bpol_probe') is None
    assert _subpathAfter('magnetics.method[i].ip.data', 'bpol_probe') is None


def test_the_reference_combo_prefers_the_plasma_current():
    def ref(label, ids, occ, path):
        return (label, ids, occ, path, None)

    references = [ref('magnetics.a.b.data', 'magnetics', 0,
                      'magnetics.a.b.data'),
                  ref('magnetics.method[i].ip.data', 'magnetics', 0,
                      'magnetics.method[i].ip.data')]
    assert defaultReferenceIndex(references, 'magnetics', 0) == 1
    assert defaultReferenceIndex([references[0]], 'magnetics', 0) == 0
    # The current of the probes' own IDS and occurrence is preferred over
    # another IDS's: the map phases on the current of the case it studies.
    mixed = [references[1],
             ref('wall/0: wall.time', 'wall', 0, 'wall.time')]
    assert defaultReferenceIndex(mixed, 'magnetics', 0) == 0
    # A case whose current stands on another IDS opens on it rather than on
    # nothing.
    elsewhere = [ref('bolometer/0: channel[i].power.data', 'bolometer', 0,
                     'bolometer.channel[i].power.data'),
                 references[1]]
    assert defaultReferenceIndex(elsewhere, 'magnetics', 0) == 1
    # Nothing holds a current: the first entry.
    assert defaultReferenceIndex([references[0]], 'bolometer', 0) == 0


# --------------------------------------------------------------------------
# The plugin run end to end on the reference case
# --------------------------------------------------------------------------

class BrowserStub:
    """The database browser, reduced to what the session reads from it."""

    def getActiveUsername(self):
        return ''

    def addUserDB(self, username):
        pass


class RootWindow(QMainWindow):
    """The application's root window, named the way the application names it."""

    def __init__(self):
        super().__init__()
        self.setObjectName('IMASViz root window')
        self.MDI = QMdiArea(self)
        self.IMASdbBrowserWidget = BrowserStub()

    def getMDI(self):
        return self.MDI


def subMenuNamed(menu, title):
    for action in menu.actions():
        if action.menu() is not None and action.text() == title:
            return action.menu()
    return None


def windowsMenu(api):
    """The *Windows* menu, as a menu bar builds it."""
    menu = QMenu()
    ownership.keep(menu)
    QVizWindowMenu(menu, api).show()
    return menu


class Session:
    """One application session: one case, one shot view, one plugin entry run.

    Built the way test_53 builds it: a source from the factory, the data
    dictionary the case was written with, then the api building the view, and
    the view's own catalog so the plugin is asked on the node the menu was
    built on.
    """

    def __init__(self, qapp, root):
        self.qapp = qapp
        self.root = root
        self.api = QVizMainMenuController(root).openShotView.api
        self.view = None
        self.catalog = None
        self.entry = None
        self.frame = None
        self.keys = []

    def openCase(self, uri, ddVersion):
        source = QVizDataSourceFactory().create(uri)
        source.dd_version = ddVersion
        self.view = self.api.CreateDataTree(source).dataTreeView
        self.catalog = self.view.pluginCatalog or QVizPluginCatalog(self.view)
        self.view.pluginCatalog = self.catalog
        self.api.ShowDataTree(self.view)
        self.qapp.processEvents()

    def entriesOn(self, idsName):
        return self.catalog.entriesFor(self.view.IDSRoots[idsName])

    def pearsonEntry(self):
        chosen = [entry for entry in self.entriesOn(IDS_NAME)
                  if entry.pluginName == PLUGIN]
        assert len(chosen) == 1, [entry.pluginName
                                  for entry in self.entriesOn(IDS_NAME)]
        self.entry = chosen[0]
        return self.entry

    def run(self, entry=None):
        before = set(self.api.figureframes)
        refusal = self.catalog.run(entry or self.entry)
        self.qapp.processEvents()
        new = sorted(set(self.api.figureframes) - before)
        self.keys.extend(new)
        if new:
            self.frame = self.api.figureframes[new[-1]]
        return new, refusal


@pytest.fixture(scope='module')
def session(qapp):
    """One case, one entry, one run -- shared below, so these tests run in the
    order written and each reads what the one before it left on the screen.
    """
    if case_uri_or_skip() is None:
        pytest.skip('reference case not reachable: %s' % CASE_URI)
    QVizPreferences.Ignore_GGD = 1
    root = RootWindow()
    root.show()
    qapp.processEvents()
    made = Session(qapp, root)
    made.openCase(CASE_URI, CASE_DATA_DICTIONARY_VERSION)
    made.run(made.pearsonEntry())
    # The api holding `figureframes`, and the view holding that api, are what
    # keeps every matplotlib canvas in this file alive.
    ownership.keep(made)
    yield made


def test_the_case_holds_the_probe_matrix(session):
    assert session.view.occurrences.occurrencesOf(IDS_NAME) == OCCURRENCES
    ids = session.view.dataSource.get(IDS_NAME, 0)
    assert int(ids.ids_properties.homogeneous_time) == 1
    assert len(ids.time) == N_SAMPLES
    assert len(ids.bpol_probe) == N_PROBES
    assert len(ids.flux_loop) == FLUX_LOOP_ELEMENTS


def test_the_entry_is_offered_on_the_magnetics_root_only(session):
    entry = session.entry
    assert (entry.number, entry.label) == (0, ENTRY_LABEL)
    assert PLUGIN not in [e.pluginName
                          for e in session.entriesOn('equilibrium')]


def test_the_case_menu_offers_the_same_line(session):
    """The case's own *Plugins* bar carries the line too, with no node.

    `caseEntries()` is what `refillCasePluginMenu` hangs on the shot
    view's bar; the line means the same `magnetics` of this case as the
    root line, so its context carries the view and no node.
    """
    chosen = [entry for entry in session.catalog.caseEntries()
              if entry.pluginName == PLUGIN]
    assert len(chosen) == 1
    assert (chosen[0].number, chosen[0].label) == (0, ENTRY_LABEL)
    assert chosen[0].node is None
    assert chosen[0].context.scope == 'case'
    assert chosen[0].context.view is session.view


def test_the_window_is_registered_under_its_own_kind(session):
    assert session.keys == [FIRST_KEY]
    assert session.api.GetFiguresKeys(figureType=KIND) == [FIRST_KEY]
    assert session.api.GetFiguresCount(figureType=KIND) == 1
    assert type(session.frame).__name__ == 'PearsonWindow'
    assert session.frame.isVisible()
    # A plugin window is not embedded in the MDI area: its parent is the shot
    # view that opened it, and `mdiWindowOf` answers None.
    assert session.frame.parent() is session.view
    assert session.api.mdiWindowOf(session.frame) is None


def test_the_window_is_titled_with_the_key_it_is_registered_under(session):
    expected = titleWithCases(FIRST_KEY, (CASE_URI,), fromIds=IDS_NAME)
    assert session.frame.windowTitle() == expected
    assert session.frame.toolTip() == CASE_URI


def test_the_window_serves_the_case_that_opened_it(session):
    assert session.api.casesServedBy(session.frame) == (CASE_URI,)
    [served] = session.api.figToNodes[FIRST_KEY].values()
    assert served == (CASE_URI, None)
    # The stamp a session replay reads the window back through.
    stamp = session.frame.pluginWindow
    assert stamp.uri == CASE_URI
    assert stamp.plugin == PLUGIN
    assert stamp.entry == 0
    assert stamp.ids == IDS_NAME
    assert stamp.occurrence == 0
    assert stamp.time is None
    # The *Windows* menu lists it in the case's group, beside the case view.
    menu = windowsMenu(session.api)
    submenu = subMenuNamed(menu, caseLabel(CASE_URI))
    assert submenu is not None, [a.text() for a in menu.actions()]
    line = titleWithCases(FIRST_KEY, (CASE_URI,), fromIds=IDS_NAME)
    texts = [a.text() for a in submenu.actions() if not a.isSeparator()]
    assert line in texts


def test_the_combos_open_on_the_widest_array_and_the_current(session):
    frame = session.frame
    labels = [family.label() for family in frame.families]
    assert labels == ['flux_loop / flux.data — %d elements'
                      % FLUX_LOOP_ELEMENTS,
                      'bpol_probe / field.data — %d elements' % N_PROBES]
    # The map is a study of a probe matrix: the combo opens on the widest
    # array, not the one the tree holds first.
    family = frame.probeCombo.currentData()
    assert (family.name, family.count) == ('bpol_probe', N_PROBES)
    assert frame.probeCombo.currentText() == family.label()
    assert frame.refCombo.currentText() == REFERENCE_PATH


def test_the_matrix_reads_in_angle_order(session):
    frame = session.frame
    t, matrix, angles = frame.readMatrix()
    assert t.shape == (N_SAMPLES,)
    assert matrix.shape == (N_SAMPLES, N_PROBES)
    assert angles.shape == (N_PROBES,)
    # Measured: the element order of `bpol_probe` is not its angle order
    # (72 steps go backwards), and the read sorts the columns -- otherwise
    # the map answers a jumping y axis and matplotlib cannot build cell
    # edges on it. `poloidal_angle` is in radians: the array spans 2 pi.
    assert np.all(np.diff(angles) >= 0)
    assert angles[0] == pytest.approx(0.0228, abs=0.001)
    assert angles[-1] == pytest.approx(2 * np.pi, abs=0.001)


def test_the_window_draws_the_three_phases(session):
    frame = session.frame
    result = frame.lastResult
    assert result is not None, 'the window opened without drawing anything'
    assert result['dt'] == pytest.approx(DT_MEDIAN)
    assert result['n_probes'] == N_PROBES
    assert result['skipped'] == []
    assert set(result['phases']) == set(PHASES)
    for name in PHASES:
        phase = result['phases'][name]
        assert phase['window_pts'] == WINDOW_PTS[name]
        assert phase['corr'].shape == CORR_SHAPES[name]
        assert phase['t'].size == phase['corr'].shape[0]
        assert set(phase['descriptors']) == {'mean_abs_corr', 'std_spatial',
                                             'max_rate_change'}
    # The detected markers, read off the plasma current when the window
    # opened: the flat-top of WEST 54924's current.
    for name, value in MARKERS.items():
        assert result['markers'][name] == pytest.approx(value, abs=0.01)
    # Three pictures, one per phase, plus the colorbar: four axes, and one
    # QuadMesh per phase axis.
    assert len(frame.fig.axes) == 4
    assert sum(len(axis.collections) for axis in frame.fig.axes[:3]) == 3
    assert frame.fig.axes[0].get_title().startswith('ramp_up')
    assert frame.fig.axes[2].get_title().startswith('ramp_down')
    assert frame.fig.axes[0].get_xlabel() == 'Time [s]'
    # The dictionary spells `poloidal_angle` in radians.
    assert frame.fig.axes[0].get_ylabel() == 'Poloidal angle (rad)'


def test_the_descriptors_label_reports_the_three_phases(session):
    text = session.frame.descriptorsLabel.text()
    for name in PHASES:
        assert name in text
    assert 'skipped' not in text
    # The numbers on the label are the ones the analysis answered.
    flat = session.frame.lastResult['phases']['flat_top']['descriptors']
    assert 'flat_top: |r| mean %.3f' % flat['mean_abs_corr'] in text


def test_the_auto_phases_button_reads_the_markers_back(session):
    frame = session.frame
    frame.markerBoxes['t_flat_start'].setValue(1.0)
    assert frame.autoPhases() is True
    for name, value in MARKERS.items():
        assert frame.markerBoxes[name].value() == pytest.approx(value,
                                                                abs=0.01)


def modesIndex(frame):
    return [frame.modeCombo.itemData(i)
            for i in range(frame.modeCombo.count())].index('modes')


def amplitudesIndex(frame):
    return [frame.modeCombo.itemData(i)
            for i in range(frame.modeCombo.count())].index('amplitudes')


def timeLagIndex(frame):
    return [frame.modeCombo.itemData(i)
            for i in range(frame.modeCombo.count())].index('time_lag')


def timeLagModesIndex(frame):
    return [frame.modeCombo.itemData(i)
            for i in range(frame.modeCombo.count())].index('time_lag_modes')


def test_the_mode_controls_prefill_the_mode_reading(session):
    frame = session.frame
    # The window opens on the study's defaults: the raw map, no filter.
    assert frame.modeCombo.currentData() == 'raw'
    assert frame.hpSpin.value() == 0.0
    assert not frame.envCheck.isChecked()
    # Selecting the poloidal modes pre-fills the high-pass at 10.0 Hz:
    # enough to take the global ramp out while keeping the slow modes and
    # the locking precursors -- a 50.0 Hz cutoff erases the slow events the
    # decomposition is read for. The envelope stays unchecked: correlating
    # two strictly positive envelopes leaves a uniform pink floor over the
    # whole plateau.
    frame.modeCombo.setCurrentIndex(modesIndex(frame))
    assert frame.hpSpin.value() == 10.0
    assert not frame.envCheck.isChecked()
    # The amplitudes reading takes the same pre-fill: the raw probe signals
    # carry the equilibrium field on top of the modes, and the
    # decomposition has no constant column to absorb it.
    frame.modeCombo.setCurrentIndex(amplitudesIndex(frame))
    assert frame.hpSpin.value() == 10.0
    assert not frame.envCheck.isChecked()
    # Back to the raw probes, the high-pass resets: the window returns to
    # the map it opened with.
    frame.modeCombo.setCurrentIndex(0)
    assert frame.hpSpin.value() == 0.0
    assert not frame.envCheck.isChecked()


def test_the_modes_map_draws_one_column_per_mode(session):
    frame = session.frame
    try:
        frame.modeCombo.setCurrentIndex(modesIndex(frame))
        result = frame.redraw()
        assert result is not None, \
            'the modes map was refused: see the log of the case'
        assert result['n_probes'] == len(MODE_NUMBERS)
        assert result['y_label'] == 'Poloidal mode m'
        assert result['y_axis'].tolist() == [float(m) for m in MODE_NUMBERS]
        assert result['skipped'] == []
        for name in PHASES:
            phase = result['phases'][name]
            assert phase['corr'].shape[1] == len(MODE_NUMBERS)
            assert phase['corr'].shape[0] == phase['t'].size
        # Three pictures, no colorbar -- the modes are four integers, not a
        # continuum, so they are drawn as curves, one per mode, on a
        # correlation axis.
        assert len(frame.fig.axes) == 3
        first = frame.fig.axes[0]
        # Every phase wears the correlation as its y axis -- the mode number
        # the legend names, not the axis; the phases share the y axis, so a
        # label left on one picture only is a label the others contradict.
        for axis in frame.fig.axes:
            assert axis.get_ylabel() == 'Pearson r'
        assert first.get_ylim() == (-1.05, 1.05)
        # The four mode curves plus the dashed zero line the axis carries.
        lines = first.get_lines()
        assert len(lines) == len(MODE_NUMBERS) + 1
        legend = first.get_legend()
        assert legend is not None
        assert [text.get_text() for text in legend.texts] == \
            ['m = %d' % m for m in MODE_NUMBERS]
        for axis in frame.fig.axes:
            assert not axis.collections, 'no heatmap in the modes map'
        suptitle = frame.fig._suptitle.get_text()
        assert 'poloidal modes' in suptitle
        assert 'probes' not in suptitle
        assert frame.lastAngles.tolist() == [float(m) for m in MODE_NUMBERS]
    finally:
        # The window comes back as it opened: the raw map of this case, so
        # the tests below read the state the entry drew.
        frame.modeCombo.setCurrentIndex(0)
        result = frame.redraw()
        assert result is not None
        assert result['n_probes'] == N_PROBES
        assert result['y_label'] == 'Poloidal angle (rad)'


def test_the_amplitudes_map_draws_amplitude_and_phase(session):
    # The reading that finds the modes the correlation misses: a mode
    # rotating at a steady frequency carries a near-zero Pearson r with the
    # current and a strong |B_m|. The window draws the modes themselves --
    # one row of amplitude in the units the probes carry, one row of the
    # unwrapped phase whose slope is the rotation rate.
    frame = session.frame
    try:
        frame.modeCombo.setCurrentIndex(amplitudesIndex(frame))
        result = frame.redraw()
        assert result is not None, \
            'the amplitudes map was refused: see the log of the case'
        assert result['n_probes'] == len(MODE_NUMBERS)
        assert result['y_label'] == 'Poloidal mode m'
        assert result['y_axis'].tolist() == [float(m) for m in MODE_NUMBERS]
        assert result['skipped'] == []
        for name in PHASES:
            phase = result['phases'][name]
            # The phase answers the two readings of the modes on its
            # window -- and no correlation, and no descriptors: there is
            # nothing there to describe. Time first, the convention `corr`
            # answers, one column per mode.
            assert 'amplitude' in phase and 'phase' in phase
            assert 'corr' not in phase and 'descriptors' not in phase
            assert phase['amplitude'].shape[1] == len(MODE_NUMBERS)
            assert phase['phase'].shape[1] == len(MODE_NUMBERS)
            assert phase['amplitude'].shape[0] == phase['t'].size
            assert phase['phase'].shape[0] == phase['t'].size
        # Two rows of three phases, no colorbar: the amplitude row and the
        # phase row share the x axis with their own column, the y axis with
        # their own row.
        assert len(frame.fig.axes) == 2 * len(PHASES)
        # The phase titles name the phase alone: the amplitude and the
        # phase are read at every sample of the phase, and no sliding
        # window here has a duration -- the correlation maps wear
        # "(0.2 s window)", this reading wears nothing but the phase.
        for column, name in enumerate(PHASES):
            if name in result['phases']:
                assert frame.fig.axes[column].get_title() == name
        amp_axis = frame.fig.axes[0]
        phase_axis = frame.fig.axes[len(PHASES)]
        assert amp_axis.get_ylabel().startswith('Mode amplitude |B_m|')
        # The unit is read off the dictionary: bpol_probe.field is in T.
        assert amp_axis.get_ylabel().endswith('[T]')
        assert 'Phase' in phase_axis.get_ylabel()
        assert amp_axis.get_ylim()[0] == 0.0
        assert len(amp_axis.get_lines()) == len(MODE_NUMBERS)
        # The phase row carries the four curves plus the dashed zero line.
        assert len(phase_axis.get_lines()) == len(MODE_NUMBERS) + 1
        legend = amp_axis.get_legend()
        assert legend is not None
        assert [text.get_text() for text in legend.texts] == \
            ['m = %d' % m for m in MODE_NUMBERS]
        suptitle = frame.fig._suptitle.get_text()
        assert 'Poloidal modes' in suptitle
        assert 'Pearson' not in suptitle
        assert frame.lastAmplitudeUnit == 'T'
    finally:
        # The window comes back as it opened: the raw map of this case.
        frame.modeCombo.setCurrentIndex(0)
        result = frame.redraw()
        assert result is not None
        assert result['n_probes'] == N_PROBES


def test_the_time_lag_controls_enable_only_for_the_causality_reading(session):
    frame = session.frame
    # The window opens on the study's defaults: the raw map, the lag box
    # standing disabled -- it means nothing outside the time-lag readings.
    assert not frame.maxLagSpin.isEnabled()
    assert frame.maxLagSpin.value() == pytest.approx(20.0)
    frame.modeCombo.setCurrentIndex(timeLagIndex(frame))
    assert frame.maxLagSpin.isEnabled()
    # The precursor question is asked of the fluctuations: the raw probe
    # signals carry the equilibrium field on top of them, the same reason
    # the mode readings get the 10.0 Hz pre-fill.
    assert frame.hpSpin.value() == pytest.approx(10.0)
    frame.modeCombo.setCurrentIndex(timeLagModesIndex(frame))
    assert frame.maxLagSpin.isEnabled()
    # Back to the raw probes: the lag box goes back to standing disabled
    # and the high-pass resets with it.
    frame.modeCombo.setCurrentIndex(0)
    assert not frame.maxLagSpin.isEnabled()
    assert frame.hpSpin.value() == pytest.approx(0.0)


def test_the_time_lag_map_draws_peak_and_lag(session):
    # The causality reading of the probes: one row of the signed peak
    # correlation, one row of the lag it was read at, each with its colour
    # bar. The lag bar says which way a negative lag reads.
    frame = session.frame
    try:
        frame.modeCombo.setCurrentIndex(timeLagIndex(frame))
        result = frame.redraw()
        assert result is not None, \
            'the time-lag map was refused: see the log of the case'
        # The lag range the colour bars span: 20 ms asked of the spin box,
        # 10 samples of this case's clock (dt = 2.05 ms) -- the range is
        # what the samples carry, not what the box says.
        assert result['max_lag_ms'] == pytest.approx(10 * DT_MEDIAN * 1000.0)
        assert result['skipped'] == []
        for name in PHASES:
            phase = result['phases'][name]
            assert phase['peak_corr'].shape[0] == phase['t'].size
            assert phase['peak_corr'].shape[1] == N_PROBES
            assert phase['lag_ms'].shape == phase['peak_corr'].shape
            assert np.all(np.abs(phase['lag_ms'])
                          <= result['max_lag_ms'] + 1e-9)
            desc = phase['descriptors']
            assert {'mean_abs_lag_ms', 'dominant_lag_ms'} <= set(desc)
        # Two rows of three phases, each with its colour bar. The bar
        # labels wear on the bar axes (a vertical colour bar carries its
        # label as its y label, not as a text of its own).
        assert len(frame.fig.axes) == 2 * len(PHASES) + 2
        assert frame.fig.axes[0].get_ylabel() == 'Poloidal angle (rad)'
        assert frame.fig.axes[len(PHASES)].get_ylabel() == 'Optimal lag [ms]'
        bars = [axis for axis in frame.fig.axes
                if axis.get_label() == '<colorbar>']
        assert len(bars) == 2
        assert any(axis.get_ylabel() == 'Pearson r' for axis in bars)
        assert any('(<0: probe leads)' in axis.get_ylabel()
                   for axis in bars)
        suptitle = frame.fig._suptitle.get_text()
        assert 'Time-lag causality' in suptitle
        assert 'probes' in suptitle
        # The descriptors label grew the two lag numbers.
        assert 'dominant lag' in frame.descriptorsLabel.text()
    finally:
        # The window comes back as it opened: the raw map of this case.
        frame.modeCombo.setCurrentIndex(0)
        result = frame.redraw()
        assert result is not None
        assert result['n_probes'] == N_PROBES


def test_the_time_lag_modes_map_draws_curves(session):
    # The modes answer the causality question as four integers and four
    # curves -- no colour bar -- as in the correlation and amplitudes
    # readings.
    frame = session.frame
    try:
        frame.modeCombo.setCurrentIndex(timeLagModesIndex(frame))
        result = frame.redraw()
        assert result is not None, \
            'the time-lag modes map was refused: see the log of the case'
        assert result['y_label'] == 'Poloidal mode m'
        assert result['n_probes'] == len(MODE_NUMBERS)
        assert len(frame.fig.axes) == 2 * len(PHASES)
        top = frame.fig.axes[0]
        bottom = frame.fig.axes[len(PHASES)]
        assert top.get_ylabel() == 'Pearson r'
        assert bottom.get_ylabel() == 'Optimal lag [ms]'
        assert top.get_ylim() == (-1.05, 1.05)
        assert bottom.get_ylim() == pytest.approx(
            (-result['max_lag_ms'], result['max_lag_ms']))
        # The four mode curves plus the dashed zero line, each row.
        for axis in (top, bottom):
            assert len(axis.get_lines()) == len(MODE_NUMBERS) + 1
        legend = top.get_legend()
        assert legend is not None
        assert [text.get_text() for text in legend.texts] == \
            ['m = %d' % m for m in MODE_NUMBERS]
        # The mask rule, read off the drawn curves whatever this case's
        # correlations answer: the lag is NaN wherever the peak is below
        # |r| = 0.3 -- the argmax of noise is noise with a sign.
        mode_lines_top = [line for line in top.get_lines()
                          if line.get_linestyle() != '--']
        mode_lines_bottom = [line for line in bottom.get_lines()
                             if line.get_linestyle() != '--']
        assert len(mode_lines_top) == len(MODE_NUMBERS)
        for top_line, bottom_line in zip(mode_lines_top, mode_lines_bottom):
            peak = np.asarray(top_line.get_ydata(), dtype=float)
            lag = np.asarray(bottom_line.get_ydata(), dtype=float)
            weak = np.abs(peak) < 0.3
            assert np.all(np.isnan(lag[weak]))
            assert np.all(~np.isnan(lag[~weak]))
    finally:
        frame.modeCombo.setCurrentIndex(0)
        result = frame.redraw()
        assert result is not None
        assert result['n_probes'] == N_PROBES


def test_the_drawn_lag_is_masked_where_the_peak_is_weak(session):
    # The mask rule with data that answers both halves at once: a drawing
    # built so that half its windows correlate strongly and half are noise,
    # read off the curves the window draws.
    frame = session.frame
    try:
        t = np.linspace(0.0, 1.0, 60)
        peak = np.full((t.size, len(MODE_NUMBERS)), 0.9)
        peak[::2] = 0.1  # every other window: noise with a sign
        lag = np.tile(np.linspace(-15.0, 15.0, t.size)[:, np.newaxis],
                      (1, len(MODE_NUMBERS)))
        phases = {}
        for name in PHASES:
            phases[name] = {'t': t, 'peak_corr': peak, 'lag_ms': lag,
                            'window_pts': 10, 'duration_s': 0.2,
                            'descriptors': ml_descriptors(peak, t,
                                                          lag_ms=lag)}
        fake = {'y_label': 'Poloidal mode m',
                'y_axis': np.asarray(MODE_NUMBERS, dtype=float),
                'n_probes': len(MODE_NUMBERS), 'max_lag_ms': 20.0,
                'phases': phases, 'skipped': []}
        # The clearing `drawResult` does before it dispatches: called
        # directly, the drawing starts from an empty figure.
        frame.fig.clf()
        frame.drawTimeLag(fake, list(PHASES), fake['y_axis'])
        top = frame.fig.axes[0]
        bottom = frame.fig.axes[len(PHASES)]
        mode_lines_top = [line for line in top.get_lines()
                          if line.get_linestyle() != '--']
        mode_lines_bottom = [line for line in bottom.get_lines()
                             if line.get_linestyle() != '--']
        assert len(mode_lines_top) == len(MODE_NUMBERS)
        for top_line, bottom_line in zip(mode_lines_top, mode_lines_bottom):
            drawn_peak = np.asarray(top_line.get_ydata(), dtype=float)
            drawn_lag = np.asarray(bottom_line.get_ydata(), dtype=float)
            weak = np.abs(drawn_peak) < 0.3
            assert weak.any() and (~weak).any()
            assert np.all(np.isnan(drawn_lag[weak]))
            assert np.all(~np.isnan(drawn_lag[~weak]))
    finally:
        # The window comes back as it opened: the raw map of this case.
        frame.modeCombo.setCurrentIndex(0)
        result = frame.redraw()
        assert result is not None
        assert result['n_probes'] == N_PROBES


def test_a_refused_redraw_says_why_on_the_canvas(session):
    # The white window: a redraw the first read refuses used to leave the
    # canvas empty and put the sentence in the log of the case, where
    # nobody watching a map fail to appear is looking. The refusal now
    # wears the shape the no-phase branch always wore -- on the canvas.
    frame = session.frame
    original = frame.readMatrix

    def refuse():
        raise ValueError('the test refusal: no matrix on this clock')

    frame.readMatrix = refuse
    try:
        assert frame.redraw() is None
        texts = [text.get_text() for axis in frame.fig.axes
                 for text in axis.texts]
        assert any('the test refusal' in text for text in texts), texts
    finally:
        del frame.readMatrix
        assert frame.redraw() is not None


def test_the_clock_refusal_names_the_case_and_the_occurrence(session):
    # A field report of "the elements of bpol_probe hold 0 samples and the
    # magnetics clock 17344" named neither the case nor the occurrence, and
    # the state it described was unfindable: no occurrence of the reference
    # case, on any of its runs, answers that. The refusal now names what it
    # read and where -- pinned here with a family whose columns answer empty
    # against the case's real clock.
    frame = session.frame

    class _StubNode:
        def evaluateDataPath(self):
            return 'magnetics.bpol_probe[0].field.data'

        def resolvePath(self, path):
            return np.zeros(0)

    class _StubFamily:
        name = 'bpol_probe'
        subpath = 'field.data'
        members = [(0, _StubNode())]

        def label(self):
            return 'bpol_probe / field.data -- 1 elements'

    stub = _StubFamily()
    index = frame.probeCombo.count()
    frame.probeCombo.addItem(stub.label(), stub)
    frame.probeCombo.setCurrentIndex(index)
    try:
        with pytest.raises(ValueError) as caught:
            frame.readMatrix()
        message = str(caught.value)
        assert 'hold 0 samples' in message
        assert 'occurrence 0' in message
        assert frame.uri in message
        assert 'field.data' in message
        assert 'magnetics.bpol_probe[0].field.data' in message
    finally:
        frame.probeCombo.removeItem(index)
        frame.probeCombo.setCurrentIndex(0)


def test_a_duration_below_the_floor_is_named_not_drawn(session, caplog):
    frame = session.frame
    # 0.001 s is under half a sample on this clock (median step 2.05 ms):
    # every window is refused, and the map says so over an empty canvas.
    for box in frame.durationBoxes:
        box.setValue(0.001)
    with caplog.at_level(logging.WARNING, logger=CASE_URI):
        result = frame.redraw()
    assert set(result['phases']) == set()
    assert [name for name, _reason in result['skipped']] == list(PHASES)
    assert 'needs at least %d' % MIN_WINDOW in caplog.text
    assert len(frame.fig.axes) == 1
    assert frame.descriptorsLabel.text().count('skipped') == len(PHASES)

    # The study's defaults cut all three again: the refusal was the duration,
    # not the case.
    for box, duration in zip(frame.durationBoxes, DEFAULT_DURATIONS):
        box.setValue(duration)
    result = frame.redraw()
    assert result['skipped'] == []
    assert set(result['phases']) == set(PHASES)
    assert len(frame.fig.axes) == 4


def test_a_second_click_earns_its_own_key(session):
    before = set(session.api.figureframes)
    new, refusal = session.run()
    assert new == [SECOND_KEY]
    assert refusal is None
    assert set(session.api.figureframes) == before | {SECOND_KEY}


def test_a_tool_call_for_the_map_that_stands_gets_it_back(session):
    """A second *call* is not a second click on the line.

    The id above pins that a click earns its own key. The agent's `run_plugin`
    is different: it looks the window up by the stamp this entry leaves on the
    frame and hands its key with `reuse`. The window is hidden first: one the
    close box only hides keeps its key, and putting it back on the screen is
    what the redraw owes whoever asked.
    """
    frame = session.api.figureframes[SECOND_KEY]
    session.api.setWindowVisible(frame, False)
    assert not frame.isVisible()
    keys = list(session.api.GetFiguresKeys(figureType=KIND))

    answers = QVizPluginAnswers(occurrence=0, figureKey=SECOND_KEY,
                                reuse=True)
    refusal = session.catalog.run(session.entry, answers=answers)
    session.qapp.processEvents()

    assert refusal is None, refusal
    assert session.api.GetFiguresKeys(figureType=KIND) == keys, \
        'the call drew a second map of the same case'
    assert session.api.figureframes[SECOND_KEY] is frame
    assert frame.isVisible(), 'the map was left off the screen'


def test_the_case_menu_line_draws_the_map(session):
    """Running the case-bar line draws the same map, from no node.

    The case line resolves `magnetics` and its first occurrence itself,
    so a click on the shot view's *Plugins* bar opens the window the
    root line opens, under its own key.
    """
    chosen = [entry for entry in session.catalog.caseEntries()
              if entry.pluginName == PLUGIN][0]
    before = set(session.api.figureframes)
    new, refusal = session.run(chosen)
    assert refusal is None, refusal
    assert new == [THIRD_KEY]
    assert set(session.api.figureframes) == before | {THIRD_KEY}
    assert session.frame.parent() is session.view
    assert session.frame.pluginWindow.ids == IDS_NAME
    assert session.frame.pluginWindow.occurrence == OCCURRENCES[0]


def test_the_close_box_hides_the_window_and_keeps_its_key(session,
                                                          monkeypatch):
    # The window is not in the MDI area, so nothing routes its close box but
    # the mixin: it hides the window and keeps the key, like every other.
    monkeypatch.setattr(QVizPreferences, 'Close_button_deletes', 0)
    frame = session.api.figureframes[SECOND_KEY]
    assert frame.isVisible()

    frame.close()
    session.qapp.processEvents()
    assert not frame.isVisible()
    assert session.api.GetFiguresKeys(figureType=KIND) == [FIRST_KEY,
                                                           SECOND_KEY,
                                                           THIRD_KEY]


def test_a_case_that_holds_no_probe_family_is_refused_by_name(session,
                                                              monkeypatch,
                                                              caplog):
    # The refusal is the plugin's own words, named in the log of the case and
    # handed back by the catalog: a window that cannot read its matrix says so
    # instead of drawing nothing.
    monkeypatch.setattr(pearson_module, 'probeFamilies',
                        lambda view, idsName, occurrence: [])
    before = set(session.api.figureframes)
    nextKeyBefore = session.api.GetNextKeyForFigure(KIND)
    with caplog.at_level(logging.ERROR, logger=CASE_URI):
        new, refusal = session.run()
    assert new == []
    assert refusal is not None
    assert 'holds no array of structures with more than one element' \
        in refusal
    assert 'Plugin %s could not run:' % PLUGIN in caplog.text
    assert set(session.api.figureframes) == before
    # A key is taken before the window is built but the registry is only
    # written once that window exists, so a refused run hands the same number
    # to the next one.
    assert session.api.GetNextKeyForFigure(KIND) == nextKeyBefore


# --------------------------------------------------------------------------
# The reference spans every IDS: another occurrence, another diagnostic
#
# These three run last and in this order: the first loads `magnetics/1` into
# the shared view through the window's own *Load* button, the second loads
# `equilibrium/0` the same way -- the case's inventory is shared, and each
# reads what the one before it loaded.
# --------------------------------------------------------------------------

def test_the_load_combo_offers_what_the_case_holds_but_the_tree_has_not(session):
    frame = session.frame
    labels = [frame.loadCombo.itemText(i)
              for i in range(frame.loadCombo.count())]
    # The case holds 26 IDSs and 42 (IDS, occurrence) pairs; the window
    # opened with `magnetics/0` on the tree, so the combo offers the other
    # 41 -- sorted by IDS name, then by occurrence.
    assert len(labels) == 41
    assert labels == sorted(labels)
    assert 'magnetics/1' in labels
    assert 'equilibrium/0' in labels
    # What the tree already holds is not offered twice.
    assert 'magnetics/0' not in labels
    # The reference combo at this point holds the probes' own occurrence
    # only: every entry is a bare path, none wears an origin.
    texts = [frame.refCombo.itemText(i) for i in range(frame.refCombo.count())]
    assert texts
    assert all(': ' not in text for text in texts)


def test_the_load_button_loads_an_occurrence_and_offers_its_quantities(session):
    frame = session.frame
    labels = [frame.loadCombo.itemText(i)
              for i in range(frame.loadCombo.count())]
    frame.loadCombo.setCurrentIndex(labels.index('magnetics/1'))
    assert frame.loadReferenceIds() is True

    # The reference combo now offers the occurrence's quantities behind
    # their origin, and opens on the first of them. Measured: occ 1 does
    # not hold the occ-0 structure -- no `method`, no `bpol_probe` -- but
    # `b_field_pol_probe[i].voltage.data` and `time`, the 1 MHz pickcoil
    # acquisition of the same shot.
    data = frame.refCombo.currentData()
    assert (data[0], data[1]) == ('magnetics', 1)
    texts = [frame.refCombo.itemText(i) for i in range(frame.refCombo.count())]
    VOLTAGE_REF = 'magnetics/1: magnetics.b_field_pol_probe[i].voltage.data'
    assert VOLTAGE_REF in texts
    # The standing occ-0 entries keep their bare paths.
    assert REFERENCE_PATH in texts
    # The load combo no longer offers what was just loaded.
    labels = [frame.loadCombo.itemText(i)
              for i in range(frame.loadCombo.count())]
    assert 'magnetics/1' not in labels
    assert 'equilibrium/0' in labels

    # The read goes through the occurrence's own IDS: its clock is the
    # 1 MHz one -- 1 000 000 samples over 32.07 to 42.07 s --, not the
    # probes' 17 344 over the whole shot.
    frame.refCombo.setCurrentIndex(texts.index(VOLTAGE_REF))
    t, v = frame.readReference()
    assert t.size == 1_000_000
    assert v.size == t.size
    assert t[0] == pytest.approx(32.0693, abs=0.001)
    assert t[-1] == pytest.approx(42.0692, abs=0.001)


def test_a_reference_on_a_dynamic_ids_is_refused_by_name(session):
    frame = session.frame
    labels = [frame.loadCombo.itemText(i)
              for i in range(frame.loadCombo.count())]
    frame.loadCombo.setCurrentIndex(labels.index('equilibrium/0'))
    assert frame.loadReferenceIds() is True

    # The equilibrium quantities join the list behind their origin, and the
    # combo opens on the first of them.
    data = frame.refCombo.currentData()
    assert (data[0], data[1]) == ('equilibrium', 0)
    assert frame.refCombo.currentText().startswith('equilibrium/0: ')
    texts = [frame.refCombo.itemText(i) for i in range(frame.refCombo.count())]
    assert any(text.startswith('equilibrium/0: ') for text in texts)
    # The occ-0 magnetics entries are still offered beside them.
    assert REFERENCE_PATH in texts

    # The equilibrium keeps its time along a dynamic array of structures
    # (homogeneous_time = 0): it holds no single clock, and the refusal
    # names the IDS, the occurrence and the path it read.
    with pytest.raises(ValueError, match='does not hold a single clock'):
        frame.readReference()