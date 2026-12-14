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

"""How two time series are coupled, in the window that resolves it.

Companion of `spectra.py` and the same kind of thing: pure, numpy and scipy
only, no Qt and no case beside it. `spectra` answers how far one series lags
the other **over the whole shot** and at what they ring; this answers the same
question **in a window**, which is what separates the slow drift of a coupling
(a plateau, a ramp), a propagation delay that moves with time, and an
oscillation that locks and unlocks -- the three things a physicist asks of two
signals and that the one whole-shot number of `cross_correlation` blurs into
each other.

The units are the ones the case gives (`t` in seconds), and the window is
named in milliseconds because that is how the shot is felt. No unit conversion
is done but the window, and none is owed. What is answered is a number per
window position, and the arrays it is read off: the summary a report leads
with, and the curve (or the picture, for the coherence) the figure is drawn
from. Everything a window where the read is flat -- below the noise floor of
the signal itself -- is a `NaN`, never a plausible-looking zero, because a
flat window holds no coupling to read and a number there would be a guess.

Conventions:
The three reads the surface answers under `coupling`: `rolling` is the
rolling Pearson correlation of the two series over the window -- how tightly
they track one another; `lag` is the shift, within `max_lag`, that makes them
most alike in each window; `coherence` is the wavelet coherence of the pair,
read on a Morlet wavelet of `w0 = 6` over the frequency range named. A
window below the noise floor of the signal itself (`noise_floor_ratio`) is
`NaN`, never a plausible-looking zero.

Progress:
The three reads take an optional `progress` callback -- the one the surfaces
watch a long call with: `progress(percent, message)`, `percent` an int from
0 to 100. It is said at the stages of the read, and inside the loops that
carry a long shot (the point-by-point pass of the rolling correlation, the
position-by-position scan of the lag, the frequency-by-frequency transform
of the wavelet) every tenth of the way through them. It is never called when
it is left out, the answer is the same either way, and a refusal is the
refusal: the reports stop where the raise stands.

References:
C. Torrence, G.P. Compo, "A practical guide to wavelet analysis", Bulletin
of the American Meteorological Society 79, 61 (1998) -- the Morlet wavelet
coherence the third read answers.
"""

import numpy as np
from scipy.signal import fftconvolve
from scipy.ndimage import gaussian_filter1d

# A window of fewer points than this cannot be told from its own floor; and a
# pair too short to hold one window is a refusal, not a zero.
MIN_WINDOW = 5


def _say(progress, percent, message):
    """One progress report, when the caller asked for them.

    The callback is the caller's: this only guards the call, so a read left
    without `progress` pays nothing and says nothing.
    """
    if progress is not None:
        progress(int(percent), message)


def _pair(t, a, b):
    """The two finite, same-clock arrays, or a `ValueError` naming why not.

    A coupling is read point for point, so the two series must be the same
    length and on the same clock: a pair of different length, or on two
    spacings, is a refusal the way `cross_correlation` refuses it, not a read
    that would not mean one. The median gap is the sampling, the way
    `spectra` takes it -- one gap a read left out must not move the grid every
    window sits on.
    """
    t = np.asarray(t, dtype=float)
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if not (t.shape == a.shape == b.shape):
        raise ValueError('the three arrays answer %d, %d and %d points: a '
                         'coupling is read point for point, so the clock and '
                         'the two series are one length.'
                         % (t.size, a.size, b.size))
    keep = np.isfinite(t) & np.isfinite(a) & np.isfinite(b)
    t, a, b = t[keep], a[keep], b[keep]
    if t.size < MIN_WINDOW:
        raise ValueError('the pair holds %d point(s) left after the NaNs are '
                         'out: a window of at least %d points is owed before '
                         'a coupling could be read.' % (t.size, MIN_WINDOW))
    if np.any(np.diff(t) <= 0):
        raise ValueError('the abscissae are not a strictly increasing clock: '
                         'two equal or out-of-order points would make the '
                         'window spacing ambiguous.')
    dt = float(np.median(np.diff(t)))
    if dt <= 0 or not np.isfinite(dt):
        raise ValueError('the median gap of the clock is not positive, so no '
                         'window could be laid on it.')
    return t, a, b, dt, 1.0 / dt


def _windowSamples(window_ms, dt):
    """The window in samples, floored at MIN_WINDOW.

    Named in milliseconds because that is how a shot is felt; a window that
    resolves to fewer than MIN_WINDOW samples is a window that cannot be told
    from its own floor, so the floor stands.
    """
    if window_ms is None or not np.isfinite(window_ms) or window_ms <= 0:
        raise ValueError('the window is a positive number of milliseconds; '
                         'it was %s.' % (window_ms,))
    return max(MIN_WINDOW, int(round((window_ms / 1000.0) / dt)))


def _rollingPearson(a, b, half, progress=None, band=(20, 70)):
    """The centred Pearson correlation and the centred standard deviations,
    point by point, over a window of `half` either side.

    A prefix sum per quantity makes it a pass over the arrays, so a long shot
    is not a window at a time. A window with too few points at the head or the
    tail is a `NaN`, and a window whose two series are both flat there is a
    `NaN` too -- the floor the caller puts on them is what keeps a flat window
    from reading as a coupling.

    `progress`, when named, is said every tenth of the way through the pass,
    between `band`'s two percents -- the pass is the long half of the read on
    a long shot, and a surface watching the call wants it to move.
    """
    n = len(a)
    A1 = np.cumsum(a); B1 = np.cumsum(b)
    A2 = np.cumsum(a * a); B2 = np.cumsum(b * b); AB = np.cumsum(a * b)

    def seg(prefix, lo, hi):
        value = prefix[hi - 1] if hi - 1 >= 0 else 0.0
        if lo - 1 >= 0:
            value -= prefix[lo - 1]
        return value

    minPts = max(3, half)
    corr = np.full(n, np.nan)
    stdA = np.full(n, np.nan)
    stdB = np.full(n, np.nan)
    bandLo, bandHi = band
    mark = max(1, n // 10)
    for i in range(n):
        if progress is not None and i and i % mark == 0:
            progress(bandLo + int((bandHi - bandLo) * i / n),
                     'the rolling correlation is read point by point')
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        cnt = hi - lo
        if cnt < minPts:
            continue
        sa = seg(A1, lo, hi); sb = seg(B1, lo, hi)
        saa = seg(A2, lo, hi); sbb = seg(B2, lo, hi); sab = seg(AB, lo, hi)
        meanA = sa / cnt; meanB = sb / cnt
        va = saa / cnt - meanA * meanA
        vb = sbb / cnt - meanB * meanB
        cov = sab / cnt - meanA * meanB
        va = max(va, 0.0); vb = max(vb, 0.0)
        stdA[i] = np.sqrt(va); stdB[i] = np.sqrt(vb)
        denom = np.sqrt(va * vb)
        if denom > 0:
            corr[i] = cov / denom
    return corr, stdA, stdB


def _diff(s):
    """The change between consecutive samples, the flat lead-in kept constant.

    A plateau is a level held, not a slope, so the difference is what a
    coupling of plateaus and ramps is read on; the first sample has no
    predecessor, so it is left at its own value and reads flat.
    """
    return np.diff(s, prepend=s[0])


def rolling_correlation(t, a, b, window, noise_floor_ratio=0.05,
                        detrend_diff=True, progress=None):
    """How tightly the two series track one another, in the named window.

    The Pearson correlation of the two, over a window centred on each point
    (`window` in milliseconds, `half` the samples either side), read on the
    change between samples when `detrend_diff` is set -- a level held is not a
    coupling, its slope is. A window where either series is flat, below
    `noise_floor_ratio` of its own spread, is a `NaN`, because a flat window
    has no coupling to read and a number there would be a guess.

    The answer is the correlation per point (`NaN` where the window is flat),
    the standard deviation the window carried on each side, the share of the
    time that is valid, and its most and least positive reading -- the
    numbers a report leads with, and the curve a figure is drawn from.

    `progress` is the optional callback the read reports to, every tenth of
    the way through the pass that carries a long shot (see the module
    docstring); left out, nothing is said and the answer is the same.
    """
    _say(progress, 5, 'the two series are laid on their clock')
    t, a, b, dt, _fs = _pair(t, a, b)
    _say(progress, 15, 'the pair holds %d points on one clock' % t.size)
    win = _windowSamples(window, dt)
    half = max(1, win // 2)
    sA = _diff(a) if detrend_diff else a
    sB = _diff(b) if detrend_diff else b
    _say(progress, 20, 'the rolling correlation is read point by point')
    corr, stdA, stdB = _rollingPearson(sA, sB, half, progress=progress,
                                       band=(20, 70))
    _say(progress, 75, 'the window floor is put on the correlation')
    floorA = noise_floor_ratio * float(np.nanstd(sA))
    floorB = noise_floor_ratio * float(np.nanstd(sB))
    valid = (stdA > floorA) & (stdB > floorB) & np.isfinite(corr)
    corr[~valid] = np.nan
    finite = corr[np.isfinite(corr)]
    _say(progress, 100, 'the rolling correlation is read')
    return {
        'time': t,
        'correlation': corr,
        'window_samples': int(win),
        'valid_fraction': float(valid.mean()),
        'max': float(np.nanmax(corr)) if finite.size else None,
        'min': float(np.nanmin(corr)) if finite.size else None,
    }


def windowed_lag(t, a, b, window, max_lag=None, noise_floor_ratio=0.05,
                 detrend_diff=True, progress=None):
    """Where the second series sits against the first, in the named window.

    At each position (stepped, so a long shot is not a window at a lag at a
    point), the second series is shifted against the first through a band of
    lags `max_lag` either side of it (in milliseconds; a quarter of the window
    left out) and the shift that makes them most alike is kept: the
    correlation at that shift and the lag, in seconds. A window whose first
    series is flat, below `noise_floor_ratio` of its own spread, is a `NaN`.

    The answer is the best correlation and the lag that earned it, per
    position, the median lag over the positions where the two are strongly
    alike (|corr| above 0.5, the ones a physicist would call coupled), and
    the strongest reading -- the numbers a report leads with, and the two
    curves a figure is drawn from.

    `progress` is the optional callback the read reports to, every tenth of
    the way through the scan that carries a long shot (see the module
    docstring); left out, nothing is said and the answer is the same.
    """
    _say(progress, 5, 'the two series are laid on their clock')
    t, a, b, dt, _fs = _pair(t, a, b)
    _say(progress, 15, 'the pair holds %d points on one clock' % t.size)
    win = _windowSamples(window, dt)
    half = win // 2
    if max_lag is None:
        max_lag = window / 4.0
    if max_lag <= 0:
        raise ValueError('the lag band is a positive number of milliseconds '
                         'either side of the window; it was %s.' % (max_lag,))
    maxLagSamples = max(1, int(round((max_lag / 1000.0) / dt)))
    sA = _diff(a) if detrend_diff else a
    sB = _diff(b) if detrend_diff else b
    floorA = noise_floor_ratio * float(np.nanstd(sA))
    floorB = noise_floor_ratio * float(np.nanstd(sB))

    n = len(t)
    step = max(1, min(win // 10, maxLagSamples))
    best = np.full(n, np.nan)
    bestLag = np.full(n, np.nan)
    lo = half + maxLagSamples
    hi = n - half - maxLagSamples
    positions = range(lo, hi, step)
    total = len(positions)
    mark = max(1, total // 10)
    _say(progress, 25, 'the lag is read position by position')
    for count, i in enumerate(positions):
        if progress is not None and count and count % mark == 0:
            progress(25 + int(60 * count / total),
                     'the lag is read position by position')
        segA = sA[i - half: i + half]
        if segA.size < 2:
            continue
        stdA = float(np.std(segA))
        if stdA <= floorA:
            continue
        segA = (segA - segA.mean()) / stdA
        for lag in range(-maxLagSamples, maxLagSamples + 1):
            segB = sB[i - half + lag: i + half + lag]
            if segB.size < 2 or segB.size != segA.size:
                continue
            stdB = float(np.std(segB))
            if stdB <= floorB:
                continue
            segB = (segB - segB.mean()) / stdB
            c = float(np.mean(segA * segB))
            if not np.isfinite(c):
                continue
            if np.isnan(best[i]) or abs(c) > abs(best[i]):
                best[i] = c
                bestLag[i] = lag * dt
    _say(progress, 90, 'the positions are interpolated between the marks')
    if step > 1:
        filled = np.isfinite(best)
        if filled.any():
            stepped = np.arange(n)[filled]
            best = np.interp(np.arange(n), stepped, best[filled])
            bestLag = np.interp(np.arange(n), stepped, bestLag[filled])
        # np.interp clamps at the ends: the head and tail, outside the read,
        # are not a lag, so they go back to NaN.
        best[:lo] = np.nan
        best[hi:] = np.nan
        bestLag[:lo] = np.nan
        bestLag[hi:] = np.nan

    strong = np.isfinite(best) & (np.abs(best) > 0.5)
    medianLag = float(np.nanmedian(bestLag[strong])) if strong.any() else None
    finite = best[np.isfinite(best)]
    _say(progress, 100, 'the windowed lag is read')
    return {
        'time': t,
        'max_correlation': best,
        'optimal_lag': bestLag,
        'median_lag': medianLag,
        'max_abs_correlation': float(np.nanmax(np.abs(best))) if finite.size
        else None,
        'window_samples': int(win),
        'max_lag': max_lag,
    }


def _morletCWT(x, fs, freqs, w0=6.0, support=5.0, progress=None,
               band=(0, 100)):
    """The continuous wavelet transform of `x`, per frequency, by Morlet.

    The wavelet at a frequency is the complex Morlet the reference named,
    `exp(i w0 u) exp(-u^2/2)` with `u` the sample index scaled to the
    frequency's spread -- `sigma = w0 fs / (2 pi f)` samples, the one that
    makes the wavelet ring at `f`. It is convolved with the series by an FFT
    convolution, not `scipy.signal.cwt`: that is deprecated from SciPy 1.14
    and gone after, while the convolution is the same transform and stands on
    a function that does not go. The transform is the same for both series,
    so the coherence it feeds is a relative answer and not a convention.
    """
    out = np.zeros((len(freqs), len(x)), dtype=complex)
    bandLo, bandHi = band
    mark = max(1, len(freqs) // 10)
    for idx_f, f in enumerate(freqs):
        if progress is not None and idx_f and idx_f % mark == 0:
            progress(bandLo + int((bandHi - bandLo) * idx_f / len(freqs)),
                     'the wavelet transform is read frequency by frequency')
        if f <= 0 or not np.isfinite(f):
            continue
        sigma = (w0 * fs) / (2.0 * np.pi * f)
        half = int(round(support * sigma)) + 1
        u = np.arange(-half, half + 1) / sigma
        psi = np.exp(-0.5 * u * u) * np.exp(1j * w0 * u)
        norm = float(np.sqrt(np.sum(np.abs(psi) ** 2)))
        if norm <= 0:
            continue
        out[idx_f] = fftconvolve(x, psi.conj() / norm, mode='same')
    return out


def wavelet_coherence(t, a, b, window, freq_range=None, progress=None):
    """How locked the two series are to one common oscillation, and where.

    The wavelet coherence of the two, per frequency and per point in time:
    the squared magnitude of their shared oscillation against the product of
    what each one does on its own, from 0 (they do not ring together) to 1
    (every point of one is read off the other at that frequency). The
    smoothing is the reference's own -- a gaussian pass over time, per
    frequency, with the spread widening as the frequency falls, and a pass
    over frequency beside it, so the coherence is a surface read off the
    windows rather than a spike at one point.

    The band is `freq_range` when it is named (two bounds, in Hz); left out it
    settles on the window's own scale -- the lowest that a window of that
    width can resolve up to just under the Nyquist -- so a band the sampling
    cannot hold is refused the way the series is, not read on a guess. The
    answer is the coherence surface and the phase it carries, per frequency
    and per point, and the peak of it: the frequency, the time, the
    coherence, the phase -- the numbers a report leads with and the picture a
    figure is drawn from.

    `progress` is the optional callback the read reports to, every tenth of
    the way through the two transforms that carry a long shot (see the module
    docstring); left out, nothing is said and the answer is the same.
    """
    _say(progress, 5, 'the two series are laid on their clock')
    t, a, b, dt, fs = _pair(t, a, b)
    _say(progress, 15, 'the pair holds %d points on one clock' % t.size)
    win = _windowSamples(window, dt)
    if freq_range is None:
        fmin = max(2.0 / (win * dt), 2.0 / len(t))
        fmax = fs / 2.5
    else:
        lo, hi = freq_range
        for name, value in (('freq_low', lo), ('freq_high', hi)):
            if value is None or not np.isfinite(value) or value <= 0:
                raise ValueError('%s is %s: a band is two positive numbers '
                                 'in Hz.' % (name, value))
        if lo > hi:
            raise ValueError('the lower bound of the band (%g) is above the '
                             'upper (%g): a band holds the frequencies '
                             'between them, so swap them.' % (lo, hi))
        fmin, fmax = float(lo), float(hi)
    if fmax <= fmin:
        raise ValueError('the band holds no frequency above its lower bound: '
                         '%g to %g is a point, not a band.' % (fmin, fmax))
    freqs = np.geomspace(fmin, fmax, num=40)
    _say(progress, 20, 'the band is laid over %d frequencies' % len(freqs))

    aNorm = (a - a.mean()) / (a.std() + 1e-12)
    bNorm = (b - b.mean()) / (b.std() + 1e-12)
    cwtA = _morletCWT(aNorm, fs, freqs, progress=progress, band=(25, 50))
    cwtB = _morletCWT(bNorm, fs, freqs, progress=progress, band=(50, 75))
    _say(progress, 80, 'the coherence is smoothed over time and frequency')
    Wab = cwtA * np.conj(cwtB)
    Waa = np.abs(cwtA) ** 2
    Wbb = np.abs(cwtB) ** 2

    Sab = np.zeros_like(Wab)
    Saa = np.zeros_like(Waa)
    Sbb = np.zeros_like(Wbb)
    for idx_f, f in enumerate(freqs):
        sigma_t = max(1.0, (win / 4.0) * (fmin / f) ** 0.5)
        Sab[idx_f] = (gaussian_filter1d(Wab[idx_f].real, sigma=sigma_t)
                      + 1j * gaussian_filter1d(Wab[idx_f].imag,
                                               sigma=sigma_t))
        Saa[idx_f] = gaussian_filter1d(Waa[idx_f], sigma=sigma_t)
        Sbb[idx_f] = gaussian_filter1d(Wbb[idx_f], sigma=sigma_t)
    Sab = (gaussian_filter1d(Sab.real, sigma=1.0, axis=0)
           + 1j * gaussian_filter1d(Sab.imag, sigma=1.0, axis=0))
    Saa = gaussian_filter1d(Saa, sigma=1.0, axis=0)
    Sbb = gaussian_filter1d(Sbb, sigma=1.0, axis=0)

    coherence = (np.abs(Sab) ** 2) / (Saa * Sbb + 1e-12)
    coherence = np.clip(coherence, 0.0, 1.0)
    phase = np.degrees(np.angle(Sab))
    _say(progress, 95, 'the peak is read off the surface')
    peakF, peakT = np.unravel_index(np.argmax(coherence), coherence.shape)
    _say(progress, 100, 'the wavelet coherence is read')
    return {
        'time': t,
        'frequencies_hz': freqs,
        'coherence': coherence,
        'phase_deg': phase,
        'peak': {
            'frequency': float(freqs[peakF]),
            'time': float(t[peakT]),
            'coherence': float(coherence[peakF, peakT]),
            'phase_deg': float(phase[peakF, peakT]),
        },
        'freq_range': [float(fmin), float(fmax)],
    }
