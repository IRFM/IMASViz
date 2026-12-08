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

"""The slope of one series: the derivative, and where it is steepest.

Companion of `spectra.py` and the same kind of thing: pure, numpy-only, no Qt
and no case beside it. It is driven from a synthetic signal in the test and,
on the surface, from the same read `get_signal` does, so the slope and the
figure it is drawn from are one answer. The units are the ones the case gives:
a derivative of a temperature in seconds answers K/s, and no conversion is
done here, and none is owed.

What is answered, and why those: a physicist asks "how fast does it move" and
"w.where does it move fastest", so the answer carries the **min, max, mean and
rms of the slope**, each extreme **at the abscissa it happens at**, and the
sample count. The slope series itself is answered by the figure it is drawn
on -- `figure_key` puts it on a curve figure, and `curve_stats` /
`export_curve` read numbers off a drawn curve -- the same contract the
windowed coupling keeps: the report is the facts, never the arrays.

The method is central differences on the grid the case gives
(`numpy.gradient`): second-order accurate between samples, first-order at the
two ends, and correct on a non-uniform clock -- which a time slice of a real
case is. No smoothing is done: a derivative of a noisy signal amplifies the
noise, and pretending otherwise with a hidden window would be worse than
saying nothing. What the signal is, `get_signal` and the figure answer.
"""

import numpy as np

# Two points answer one slope between them, which is a difference, not a
# derivative; three are the least a central difference has a neighbour on
# both sides of its middle.
MIN_SAMPLES = 3


def _arrays(x, y):
    """The two finite, strictly-increasing arrays, or a `ValueError` naming
    why not.

    The slope is read off the grid the series itself carries, so an `x` that
    is not a clock is a refusal, not an answer; the samples are paired (a NaN
    in one keeps the one beside it out) and at least `MIN_SAMPLES` of them
    must be left, or there is no slope a derivative could be read off.
    """
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if x.shape != y.shape:
        raise ValueError('the series answers %d abscissae to %d ordinates; '
                         'they are one signal, so they must match.'
                         % (x.size, y.size))
    keep = np.isfinite(x) & np.isfinite(y)
    x = x[keep]
    y = y[keep]
    if x.size < MIN_SAMPLES:
        raise ValueError('a series of %d point(s) left after the NaNs are out '
                         'has no slope a derivative could be read off. At '
                         'least %d are needed.' % (x.size, MIN_SAMPLES))
    if np.any(np.diff(x) <= 0):
        raise ValueError('the abscissae are not a strictly increasing clock: '
                         'two equal or out-of-order points would make the '
                         'slope between them ambiguous.')
    return x, y


def slope(x, y):
    """The validated series and its slope, as the two arrays to draw.

    The same read `derivative` answers the facts of, so the curve a figure
    draws and the numbers a report leads with are one computation. The
    surface asks this when `figure_key` names a window: the answer to the
    caller carries no arrays (the contract above), but the drawing does.
    """
    x, y = _arrays(x, y)
    return x, np.gradient(y, x)


def derivative(x, y):
    """The slope of the series, and the facts a reader asks of it.

    Answers the min, max, mean and rms of the slope, each extreme at the
    abscissa it happens at, the sample count and the method in words. The
    slope series itself is not in the answer -- the figure `figure_key` draws
    it on is, and `curve_stats` / `export_curve` read numbers off a drawn
    curve. A series too short, not on an increasing clock, or flat to a point
    is refused by the reason it is, never a plausible-looking number.

    Conventions:
    The slope is central differences on the grid the series itself carries
    (`numpy.gradient`): second-order accurate between samples, first-order at
    the two ends, and correct on a non-uniform clock -- which a time slice of
    a real case is. No smoothing is done: a derivative of a noisy signal
    amplifies the noise, and pretending otherwise with a hidden window would
    be worse than saying nothing. The units are the ones the case gives -- a
    derivative of a temperature in seconds answers K/s.
    """
    x, y = _arrays(x, y)
    slope = np.gradient(y, x)
    i_min = int(np.argmin(slope))
    i_max = int(np.argmax(slope))
    return {
        'method': ('central differences on the grid the series carries '
                   '(second order between samples, first order at the two '
                   'ends; numpy.gradient)'),
        'samples': int(x.size),
        'span': (float(x[0]), float(x[-1])),
        'min': float(slope[i_min]),
        'at_min': float(x[i_min]),
        'max': float(slope[i_max]),
        'at_max': float(x[i_max]),
        'mean': float(slope.mean()),
        'rms': float(np.sqrt((slope ** 2).mean())),
    }