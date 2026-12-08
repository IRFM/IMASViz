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

"""Two series on one clock: the alignment a correlation of two reads needs.

Companion of `spectra.py` and the same kind of thing: pure, numpy and scipy
only, no Qt and no case beside it. `cross_correlation` reads a lag off two
series that already share a clock and refuse two that do not; this is the
read that makes the second case answerable -- both series projected on one
uniform grid, over the window they overlap, before anything is measured
between them.

The grid is the slower of the two clocks unless the caller names a step, so
the fast series is the one resampled, and resampled it is **filtered
first**: a 4th-order Butterworth low-pass at 0.8 of the target Nyquist,
zero-phase (`sosfiltfilt`), applied only where the native rate is more than
2.5 times the target and the series is long enough for the filter to settle.
Skipping that step is the aliasing trap -- interpolating an unfiltered fast
series onto a slow grid folds its high frequencies into the low ones, and a
correlation read off the folded series is a number that means nothing.

The window is the intersection of the two spans unless the caller names
`t_start` / `t_end`, and a named window is clamped to that intersection: a
window the series do not overlap answers nothing, and the refusal says so
with the two spans rather than drawing a flat line.
"""

import numpy as np
from scipy.signal import butter, sosfiltfilt

# The least a grid can hold and still be a window: four points below this is
# a span, not a series (the user-facing refusal names it).
MIN_POINTS = 5
# The least a series may hold for the anti-alias filter to be applied at all:
# `sosfiltfilt` needs its edges to settle, and a short series filtered is a
# series with its ends invented.
FILTER_MIN_SAMPLES = 30
# A series is "significantly faster" than the grid once its rate is this
# many times the target's; below that the interpolation loses nothing the
# correlation would read, and the filter would only smooth it.
RATE_RATIO = 2.5
# The cutoff sits below the target Nyquist, at this fraction of it: a filter
# cut exactly at Nyquist passes the very frequencies the slower grid cannot
# hold, which is the fold it exists to prevent.
CUTOFF_FRACTION = 0.8
FILTER_ORDER = 4


def _clean(t, y, name):
    """The finite, strictly increasing pair of one series, and its native rate.

    The NaNs are out (a point without a value is not a point), the clock is
    sorted -- an IMAS base is not promised monotone, and a median gap read
    off an unsorted clock is a guess -- and the duplicated instants are
    taken out, because `np.interp` asks an increasing abscissa and a flat
    stretch of it answers nothing. What is left is at least two points and
    a positive median gap, or the refusal says which of the two failed.
    """
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    if t.shape != y.shape:
        raise ValueError('%s answers %d abscissae to %d ordinates; they are '
                         'one signal, so they must match.'
                         % (name, t.size, y.size))
    keep = np.isfinite(t) & np.isfinite(y)
    t, y = t[keep], y[keep]
    if t.size < 2:
        raise ValueError('%s holds %d finite point(s): two are the least a '
                         'clock can be aligned on.' % (name, t.size))
    order = np.argsort(t, kind='stable')
    t, y = t[order], y[order]
    keep = np.concatenate(([True], np.diff(t) > 0))
    dropped = int((~keep).sum())
    t, y = t[keep], y[keep]
    dt = float(np.median(np.diff(t)))
    if not (dt > 0) or not np.isfinite(dt):
        raise ValueError('%s answers no positive step after its %d duplicate '
                         'instant(s) were taken out: there is no clock to '
                         'align on.' % (name, dropped))
    return t, y, 1.0 / dt


def align_signals(t1, y1, t2, y2, dt=None, t_start=None, t_end=None,
                  anti_alias=True):
    """Both series on one uniform clock, over the window they overlap.

    `dt` is the target step in **seconds** (left out, the slower of the two
    native steps sets it); `t_start` / `t_end` name the window in seconds
    (left out, the intersection of the two spans does, and a named window is
    clamped to it). `anti_alias` low-passes a series significantly faster
    than the grid before it is resampled -- true, the shape that answers a
    correlation.

    The answer carries the common clock (`time`), both series as they stand
    on it (`y1`, `y2`), the grid's facts (`dt_s`, `fs_hz`, `num_points`,
    `t_start_s`, `t_end_s`), the native rate of each series
    (`native_fs_hz`) and which of them was filtered (`anti_aliased`). The
    arrays are numpy: a surface that answers JSON reads the scalars and
    leaves the arrays to a figure.

    Conventions:
    The grid is uniform, over the intersection of the two spans (a named
    window is clamped to it), at the slower of the two native steps unless
    `dt` names one -- the fast series is the one resampled, and resampled it
    is **filtered first**: a 4th-order Butterworth low-pass at 0.8 of the
    target Nyquist, zero-phase (`sosfiltfilt`), applied only where the
    native rate is more than 2.5 times the target and the series is long
    enough for the filter to settle (30 samples). Skipping that step is the
    aliasing trap -- interpolating an unfiltered fast series onto a slow
    grid folds its high frequencies into the low ones, and a correlation
    read off the folded series is a number that means nothing. The
    resampling itself is linear interpolation.

    References:
    The Nyquist-Shannon sampling theorem: what the anti-alias filter exists
    to keep true before the interpolation.
    """
    t1, y1, fs1 = _clean(t1, y1, 'the first series')
    t2, y2, fs2 = _clean(t2, y2, 'the second series')

    if dt is not None:
        dt = float(dt)
        if not (dt > 0) or not np.isfinite(dt):
            raise ValueError('the target step is %s: a grid is a positive '
                             'number of seconds.' % (dt,))
    else:
        dt = max(1.0 / fs1, 1.0 / fs2)

    span1, span2 = (float(t1[0]), float(t1[-1])), (float(t2[0]), float(t2[-1]))
    start = max(span1[0], span2[0]) if t_start is None \
        else max(float(t_start), span1[0], span2[0])
    end = min(span1[1], span2[1]) if t_end is None \
        else min(float(t_end), span1[1], span2[1])
    if not (end > start):
        raise ValueError('the two series do not overlap: the first spans '
                         '[%g, %g] s, the second [%g, %g] s, so no window '
                         'holds both.' % (span1[0], span1[1],
                                          span2[0], span2[1]))

    target_fs = 1.0 / dt
    n_samples = int(np.floor((end - start) / dt)) + 1
    if n_samples < MIN_POINTS:
        raise ValueError('the window [%g, %g] s holds %d point(s) at the '
                         'target step of %g s: a window that narrow is a '
                         'span, not a series.' % (start, end, n_samples, dt))
    time = np.linspace(start, start + (n_samples - 1) * dt, n_samples)

    aligned = []
    filtered = []
    for (t, y, fs) in ((t1, y1, fs1), (t2, y2, fs2)):
        if anti_alias and fs > RATE_RATIO * target_fs \
                and y.size > FILTER_MIN_SAMPLES:
            cutoff = CUTOFF_FRACTION * 0.5 * target_fs
            sos = butter(FILTER_ORDER, cutoff, btype='lowpass',
                         fs=fs, output='sos')
            y = sosfiltfilt(sos, y)
            filtered.append(True)
        else:
            filtered.append(False)
        aligned.append(np.interp(time, t, y))

    return {'time': time,
            'y1': aligned[0],
            'y2': aligned[1],
            'dt_s': float(dt),
            'fs_hz': float(target_fs),
            'num_points': int(n_samples),
            't_start_s': float(time[0]),
            't_end_s': float(time[-1]),
            'native_fs_hz': [float(fs1), float(fs2)],
            'anti_aliased': filtered}