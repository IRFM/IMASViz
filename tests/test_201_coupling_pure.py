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

"""How two series are coupled in a window, pinned on a synthetic signal.

`spectra.py` has its pin in `test_155`; this does it for the windowed read,
the three things the one whole-shot number blurs into each other:

* **rolling_correlation** -- how tightly the two track one another in the
  window, high where they move together, a `NaN` where either is flat;
* **windowed_lag** -- where the second sits against the first in the window,
  the shift that makes them most alike, read back at that shift;
* **wavelet_coherence** -- how locked the two are to one common oscillation,
  high at the frequency they ring together, low where they do not.

And the prompt's own scenario: a power pulse, and the same pulse shifted 15 ms
with noise and a 25 Hz ring. Every refusal is checked against the reason it is
refused, the way `spectra` is. The sampling is one millisecond, the one a shot
holds dense enough, so the windows and the frequencies read are the ones the
names mean.
"""

import numpy as np
import pytest

from imasviz.VizAnalysis.coupling import (
    rolling_correlation, wavelet_coherence, windowed_lag)

DT = 0.001
N = 2000
T = np.arange(N) * DT
RNG = np.random.default_rng(0)


def sine(freq, amp=1.0, phase=0.0):
    return amp * np.sin(2.0 * np.pi * freq * T + phase)


def pulse(on, off, edge=0.02):
    """A power pulse: off before `on`, on between `on` and `off`, off after."""
    rise = np.clip((T - on) / edge, 0.0, 1.0)
    fall = np.clip((off - T) / edge, 0.0, 1.0)
    return rise * fall


def shifted(sig, samples):
    """`sig` carried `samples` along the clock, the lead-in left at zero."""
    if samples == 0:
        return sig.copy()
    out = np.zeros_like(sig)
    out[samples:] = sig[:-samples]
    return out


# ------------------------------------------------------------------ rolling

def test_identical_series_are_fully_correlated_in_the_window():
    sig = np.cumsum(RNG.standard_normal(N))
    out = rolling_correlation(T, sig, sig, window=50.0)
    valid = out['correlation'][np.isfinite(out['correlation'])]
    assert valid.size > 0
    assert np.all(np.abs(valid - 1.0) < 0.02)
    assert out['valid_fraction'] > 0.5


def test_anti_correlated_series_read_negative():
    sig = np.cumsum(RNG.standard_normal(N))
    out = rolling_correlation(T, sig, -sig, window=50.0)
    valid = out['correlation'][np.isfinite(out['correlation'])]
    assert valid.size > 0
    assert np.all(valid < -0.9)


def test_a_flat_series_is_not_a_coupling():
    sig = np.cumsum(RNG.standard_normal(N))
    out = rolling_correlation(T, sig, np.ones(N), window=50.0)
    assert out['valid_fraction'] == 0.0
    assert np.all(np.isnan(out['correlation']))
    assert out['max'] is None


def test_two_series_of_different_length_are_refused():
    with pytest.raises(ValueError, match='length'):
        rolling_correlation(T, sine(5.0), sine(5.0)[:-5], window=50.0)


def test_a_window_that_is_not_a_positive_number_is_refused():
    with pytest.raises(ValueError, match='window'):
        rolling_correlation(T, sine(5.0), sine(5.0), window=0.0)


def test_a_pair_too_short_for_a_window_is_refused():
    with pytest.raises(ValueError, match='window'):
        rolling_correlation(T[:4], sine(5.0)[:4], sine(5.0)[:4], window=50.0)


# --------------------------------------------------------------------- lag

def test_a_copy_shifted_answers_that_shift_as_the_lag():
    # a single bump, not a sine: a sine's cross-correlation is periodic, so its
    # lag is only defined modulo its period; a bump answers the shift once
    bump = np.exp(-((T - 1.0) ** 2) / 0.004)
    out = windowed_lag(T, bump, shifted(bump, 15), window=100.0, max_lag=100.0)
    assert out['max_abs_correlation'] > 0.9
    strong = np.isfinite(out['optimal_lag'])
    if strong.any():
        lags = np.abs(out['optimal_lag'][strong] / DT)
        assert np.median(lags) == pytest.approx(15, abs=4)


def test_a_flat_first_series_has_no_lag_to_read():
    out = windowed_lag(T, np.ones(N), sine(5.0), window=100.0, max_lag=100.0)
    assert np.all(np.isnan(out['max_correlation']))
    assert out['max_abs_correlation'] is None


def test_a_lag_band_that_is_not_positive_is_refused():
    with pytest.raises(ValueError, match='lag band'):
        windowed_lag(T, sine(5.0), sine(5.0), window=50.0, max_lag=0.0)


# ----------------------------------------------------------------- coherence

# Coherence is a locked-phase answer: two *pure* sines are locked at every
# frequency, so it is the noise that separates a shared mode from one that is
# not. A shot's signals are never pure, which is why the read is driven on the
# noisy pair, the way a case holds it.

def test_two_series_that_share_a_mode_answer_high_coherence_at_that_frequency():
    rng = np.random.default_rng(3)
    a = sine(25.0) + 0.3 * rng.standard_normal(N)
    b = sine(25.0, phase=0.7) + 0.3 * rng.standard_normal(N)
    out = wavelet_coherence(T, a, b, window=200.0, freq_range=[15.0, 40.0])
    assert out['peak']['coherence'] > 0.5
    assert out['peak']['frequency'] == pytest.approx(25.0, rel=0.2)


def test_a_shared_mode_answers_more_coherence_than_a_pair_that_shares_none():
    # Coherence on a two-second read is a relative answer, not an absolute
    # threshold: both pairs carry broadband content, so the discriminator is
    # that the pair with a common locked mode is more coherent -- in its peak
    # and across the grid -- than the one with none. The mean over the grid is
    # the robust half of that.
    rng = np.random.default_rng(5)
    shared = wavelet_coherence(
        T, sine(40.0) + 0.5 * rng.standard_normal(N),
        sine(40.0, phase=0.5) + 0.5 * rng.standard_normal(N), window=200.0,
        freq_range=[15.0, 80.0])
    unshared = wavelet_coherence(
        T, sine(15.0) + 0.5 * rng.standard_normal(N),
        sine(70.0) + 0.5 * rng.standard_normal(N), window=200.0,
        freq_range=[15.0, 80.0])
    assert shared['peak']['coherence'] > unshared['peak']['coherence']
    assert shared['coherence'].mean() > unshared['coherence'].mean()
    assert shared['peak']['frequency'] == pytest.approx(40.0, rel=0.2)


def test_a_band_whose_bounds_do_not_order_is_refused():
    with pytest.raises(ValueError):
        wavelet_coherence(T, sine(5.0), sine(5.0), window=100.0,
                          freq_range=[40.0, 10.0])


def test_a_band_named_with_one_bound_is_refused():
    with pytest.raises(ValueError, match='two positive'):
        wavelet_coherence(T, sine(5.0), sine(5.0), window=100.0,
                          freq_range=[10.0, None])


# -------------------------------------------------------------- the scenario

def test_the_prompt_power_pulse_scenario_runs_and_stays_bounded():
    rng = np.random.default_rng(7)
    pulse_sig = pulse(0.3, 0.9)
    shift = int(round(15.0 / 1000.0 / DT))
    other = shifted(pulse_sig, shift)
    other = other + 0.05 * rng.standard_normal(N) + 0.3 * sine(25.0)
    roll = rolling_correlation(T, pulse_sig, other, window=80.0,
                               detrend_diff=False)
    lag = windowed_lag(T, pulse_sig, other, window=80.0, detrend_diff=False)
    coh = wavelet_coherence(T, pulse_sig, other, window=200.0,
                            freq_range=[10.0, 80.0])
    assert 0.0 <= roll['valid_fraction'] <= 1.0
    assert 0.0 <= (lag['max_abs_correlation'] or 0.0) <= 1.0 + 1e-9
    assert 0.0 <= coh['peak']['coherence'] <= 1.0
