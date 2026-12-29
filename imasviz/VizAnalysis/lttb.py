# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Largest Triangle Three Bucket downsampling, in pure numpy.

A curve the reader hands back whole -- 17 344 samples for one
`tf` history on the reference case -- costs the plot one polyline per
sample and the frame one stored copy of the values. Most of those
samples are invisible: between two adjacent pixels of the screen the
curve is a single segment whatever the samples between them say. LTTB
(Sveinn Steinarsson, 2013) keeps the samples that carry the picture
and drops the rest:

* the first and the last sample always survive, so the curve keeps
  its extent;
* the samples between them are split into `threshold - 2` buckets of
  roughly equal size;
* from each bucket the sample forming the largest triangle with the
  previously kept sample and the *average* of the next bucket is kept
  -- the sample farthest from the line the curve would take without
  it. A peak, a valley, a kink: those are the samples that win, which
  is what a uniform stride (every k-th sample) loses.

The walk is O(n): one pass over the samples, one area per sample.

This layer takes one ordered (x, y) pair and answers the kept
samples; it knows nothing of Qt, of the Access Layer, or of which
quantity the samples came from, and a test drives it on a synthetic
signal. Two refusals are deliberate, and both answer the input
unchanged rather than a guess:

* a `threshold` at or above the number of samples has nothing to
  drop, so the input is returned as it was;
* a non-finite sample (a `nan` gap, an `inf` the read can hold)
  breaks the triangle arithmetic, so the input is returned as it was
  too -- a downsampled curve that silently bridged a hole would lie
  about where the data stops.

A `threshold` below 3 is refused by name: three samples -- first,
one bucket, last -- is the smallest a picture can be.
"""

import numpy as np

MIN_THRESHOLD = 3


def _arrays(x, y):
    """The two axes usable: one-dimensional, float, the same length."""
    x = np.asarray(x, dtype=float).reshape(-1)
    y = np.asarray(y, dtype=float).reshape(-1)
    if x.shape != y.shape:
        raise ValueError('LTTB needs x and y of the same length, got '
                         '%d and %d.' % (x.size, y.size))
    return x, y


def lttb_indices(x, y, threshold):
    """The indices of the `threshold` samples to keep, in order.

    `threshold` is a number of samples, not a stride: the answer
    holds exactly `threshold` indices when there are more samples
    than that, and every index otherwise.
    """
    x, y = _arrays(x, y)
    threshold = int(threshold)
    if threshold < MIN_THRESHOLD:
        raise ValueError('The LTTB threshold is %d: three samples -- '
                         'first, one bucket, last -- is the smallest a '
                         'picture can be.' % threshold)
    n = x.size
    if n <= threshold or not np.isfinite(x).all() or not np.isfinite(y).all():
        return np.arange(n)

    bucket_size = (n - 2) / (threshold - 2)
    kept = [0]
    a_x, a_y = x[0], y[0]  # the previously kept sample
    for bucket in range(threshold - 2):
        start = int(bucket * bucket_size) + 1
        end = int((bucket + 1) * bucket_size) + 1
        # The average of the *next* bucket, the third vertex of every
        # triangle this bucket is judged by. The last bucket is judged
        # against the final sample, which is kept unconditionally.
        if end < n:
            next_end = int((bucket + 2) * bucket_size) + 1
            avg_x = x[end:next_end].mean()
            avg_y = y[end:next_end].mean()
        else:
            avg_x, avg_y = x[-1], y[-1]
        candidates_x = x[start:end]
        candidates_y = y[start:end]
        # Twice the signed area of (kept, candidate, next average):
        # the constant factor does not change which candidate wins.
        areas = np.abs((a_x - avg_x) * (candidates_y - a_y)
                       - (a_x - candidates_x) * (avg_y - a_y))
        pick = start + int(np.argmax(areas))
        kept.append(pick)
        a_x, a_y = x[pick], y[pick]
    kept.append(n - 1)
    return np.asarray(kept, dtype=int)


def downsample_lttb(x, y, threshold):
    """(x, y) reduced to `threshold` samples by LTTB, first and last kept.

    Answers the input unchanged when there is nothing to drop or a
    sample is not finite -- see the module note. Otherwise the answer
    holds exactly `threshold` samples, in the order they were read.
    """
    x, y = _arrays(x, y)
    indices = lttb_indices(x, y, threshold)
    return x[indices], y[indices]
