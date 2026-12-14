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

"""The Pearson coupling map: one sliding correlation per phase of the shot.

The study this module adapts computed, for a 1D reference signal and a 2D
matrix of K probe signals on one clock, the Pearson correlation of every
probe against the reference in a sliding window, cut the shot into three
phases (ramp-up, flat-top, ramp-down) and reported three descriptors per
phase. Three things changed in the adaptation, and each is said where it
bites:

* **pandas is not in this stack.** The study handed its descriptors back as
  a `pd.Series`; the repository holds no pandas and the module stack does
  not bring one, so the descriptors are a plain dict of floats -- the three
  numbers and their names are the study's, the carrier is not.
* **the markers are read, not typed.** The study's four phase markers were
  hand-entered. `VizAnalysis.phases` already cuts a shot into its phases
  from the plateaus of its signals and labels the current's flat-top, so
  `phase_markers` reads them off the reference signal and the window still
  lets a hand move them.
* **a phase the windows cannot cut is named, not swallowed.** The study's
  default window durations (0.02 / 0.20 / 0.01 s) assume a kilohertz clock;
  measured on the reference case (WEST 54924 run 0), `magnetics` holds
  17 344 samples over 72.9 s whose **median** step is 2.05 ms (its mean is
  4.2 ms -- the clock is not uniform), so the defaults answer 10 / 98 / 5
  samples and all three phases are cut, the ramp-down window standing right
  on the floor. A duration a hand shortens below it -- 0.005 s is two
  samples on this clock -- goes into `skipped` with the reason named in
  numbers; the window logs it and draws what there is.

Conventions:
    The correlation is the Pearson r of each probe column against the
    reference inside a window of `window_pts` consecutive samples, stepped
    by `step_pts`; a window shorter than `MIN_WINDOW` samples is refused --
    the same floor `VizAnalysis.coupling` holds for its rolling read. The
    reference is interpolated linearly onto the probes' clock before
    anything is correlated, its ends clamped to the first and last reference
    value (`bounds_error=False`), so a probe clock a hair longer than the
    reference's does not empty a phase. The phase bounds are inclusive on
    both ends. The descriptors of a phase are the study's three: the mean
    absolute correlation over the whole matrix, the mean over windows of the
    spatial spread of the K probes, and the largest |dR/dt| per second over
    every probe and every pair of consecutive windows.
"""

import numpy as np
from scipy.interpolate import interp1d

from imasviz.VizAnalysis.phases import segment_phases

# The floor a correlation window stands on, the same one `coupling.py` holds
# for its rolling read: fewer samples and the Pearson r is noise with a
# name.
MIN_WINDOW = 5

# The three phases of the study, in the order the map draws them.
PHASES = ('ramp_up', 'flat_top', 'ramp_down')

# The study's default window durations, in seconds. Kept as the defaults the
# window shows; on a slow clock they are refused per phase by name (see the
# module docstring) rather than silently widened.
DEFAULT_DURATIONS = (0.02, 0.20, 0.01)


def sliding_pearson(sig_x, sig_y, window_pts, step_pts=1):
    """The Pearson correlation of a 1D reference against a 2D matrix, sliding.

    Arguments:
        sig_x (array-like) : the reference signal, (N,) -- one clock.
        sig_y (array-like) : the K probe signals, (N, K), on that same clock.
        window_pts (int) : the window length in samples, at least
            `MIN_WINDOW` and no more than N.
        step_pts (int) : the step between two window positions, in samples.

    Answers `(corr, centers)`: `corr` is (M, K), the correlation of each of
    the K columns against the reference over the M window positions, and
    `centers` is (M,), the time of the middle sample of each window. The
    vectorisation is the study's: a strided view of the matrix, the means
    and the centred products over the window axis, one division.
    """
    sig_x = np.asarray(sig_x, dtype=float).ravel()
    sig_y = np.asarray(sig_y, dtype=float)
    if sig_y.ndim != 2:
        raise ValueError('the probe matrix is rank %d: a correlation window '
                         'reads one clock against K columns, so it is (N, K) '
                         'and no more.' % sig_y.ndim)
    n = sig_x.size
    if sig_y.shape[0] != n:
        raise ValueError('the reference holds %d samples and the matrix %d: '
                         'the two must be read on one clock.'
                         % (n, sig_y.shape[0]))
    window_pts = int(window_pts)
    step_pts = int(step_pts)
    if step_pts < 1:
        raise ValueError('a step of %d samples is not a step: it must be at '
                         'least 1.' % step_pts)
    if window_pts < MIN_WINDOW:
        raise ValueError('a window of %d samples is too short: at least %d '
                         'are needed for a correlation to mean anything.'
                         % (window_pts, MIN_WINDOW))
    if window_pts > n:
        raise ValueError('a window of %d samples does not fit in %d: shorten '
                         'the window or widen the clock.'
                         % (window_pts, n))

    # Vectorized sliding window via stride tricks. A window of `window_pts`
    # samples starts at every one of the `n - window_pts + 1` positions the
    # clock holds; the study strided `n - window_pts` of them and so dropped
    # the last window.
    shape = (n - window_pts + 1, window_pts) + (sig_y.shape[1],)
    strides = (sig_y.strides[0],) + sig_y.strides
    windows_y = np.lib.stride_tricks.as_strided(sig_y, shape=shape,
                                                strides=strides)
    windows_x = np.lib.stride_tricks.as_strided(
        sig_x, shape=(n - window_pts + 1, window_pts),
        strides=(sig_x.strides[0], sig_x.strides[0]))[::step_pts]
    windows_y = windows_y[::step_pts]

    # Compute means along the window axis (axis 1): one mean per window and
    # per column. The study averaged `windows_y` over axis 2 -- the column
    # axis -- and centred each window by the mean across probes at every
    # sample position, which is not what a correlation reads.
    mean_x = np.mean(windows_x, axis=1)
    mean_y = np.mean(windows_y, axis=1)

    # Center the data
    centered_x = windows_x - mean_x[:, np.newaxis]
    centered_y = windows_y - mean_y[:, np.newaxis, :]

    # Compute covariance and variances. Every mean runs over the **window**
    # axis (axis 1 of the (M, w, K) view); the study averaged `centered_y`
    # over axis 2 -- the column axis -- which answers (M, w) instead of
    # (M, K) and is the second reason its `var_x * var_y` could not broadcast.
    cov = np.mean(centered_x[:, :, np.newaxis] * centered_y, axis=1)
    var_x = np.mean(centered_x ** 2, axis=1)
    var_y = np.mean(centered_y ** 2, axis=1)

    # Compute Pearson correlation. The study spelled this `var_x * var_y`,
    # which cannot broadcast: `var_x` is (M,) and `var_y` is (M, K), so the
    # product aligns M against K and raises whenever the two differ. The
    # window variance is one number per window, worn by every column.
    denom = np.sqrt(var_x[:, np.newaxis] * var_y)
    with np.errstate(divide='ignore', invalid='ignore'):
        corr = np.where(denom > 0, cov / denom, 0.0)

    # Time at the middle of every window that was kept. The study spelled
    # this `arange(window_pts//2, n - window_pts//2, step_pts)`, which is one
    # sample short of the window count whenever `window_pts` is even -- and
    # the flat-top window of the reference case is even (98 samples), so the
    # correlation and its times would have answered different lengths.
    starts = np.arange(0, n - window_pts + 1, step_pts)
    centers = starts + window_pts // 2
    return corr, centers


def phase_markers(t_ref, v_ref, name='reference'):
    """The four markers the map is cut on, read off the reference's own phases.

    `segment_phases` cuts the shot at the plateaus of the signal and labels
    the current's flat-top; this reads the longest `flat_top` segment it
    answers, or the longest plateau of the signal when nothing is labelled
    flat-top (a reference that is not the plasma current), or the middle of
    the window when the signal holds no plateau at all. `t_start` and `t_end`
    are the bounds of the shot window -- the overlap of the signals' times,
    which for one signal is its own clock.

    A series too short or flat to hold a plateau is refused by name, the way
    `segment_phases` refuses it: the caller logs the refusal and keeps the
    markers a hand set.
    """
    plan = segment_phases(signals=[{'name': name, 't': t_ref, 'v': v_ref}])
    window = plan['window']
    flats = [seg for seg in plan['segments'] if 'flat_top' in seg['labels']]
    if flats:
        flat = max(flats, key=lambda seg: seg['duration'])
        t_flat_start, t_flat_end = flat['t0'], flat['t1']
    else:
        plateaus = plan['signals'][0]['plateaus']
        if plateaus:
            flat = max(plateaus, key=lambda plateau: plateau['duration'])
            t_flat_start, t_flat_end = flat['t0'], flat['t1']
        else:
            t_flat_start = t_flat_end = 0.5 * (window[0] + window[1])
    return {'t_start': float(window[0]),
            't_flat_start': float(t_flat_start),
            't_flat_end': float(t_flat_end),
            't_end': float(window[1])}


def ml_descriptors(corr, t_centers):
    """The three numbers one phase reports, as a plain dict.

    The study handed them back as a `pd.Series`; this stack holds no pandas,
    so the three keep their names and their definitions and lose the carrier:

    * `mean_abs_corr` -- the mean of |r| over the whole (M, K) matrix: how
      strongly the probes follow the reference, wherever they sit;
    * `std_spatial` -- the mean over windows of the spread of the K
      correlations across the probes: how much the probes disagree;
    * `max_rate_change` -- the largest |dR/dt| per second of the correlation
      over every probe and every pair of consecutive windows (the study's
      `np.max(np.abs(np.diff(corr_mat, axis=0)))`, in per-second units): how
      fast the coupling moves inside the phase. The step is read off the
      centres, which already carry it, rather than assumed.

    An empty matrix answers zeros: a phase with no window is a phase with
    nothing to say, and the refusal of that phase is named elsewhere.
    """
    corr = np.asarray(corr, dtype=float)
    if corr.size == 0:
        return {'mean_abs_corr': 0.0, 'std_spatial': 0.0,
                'max_rate_change': 0.0}
    mean_abs_corr = float(np.mean(np.abs(corr)))
    std_spatial = float(np.mean(np.std(corr, axis=1)))
    max_rate_change = 0.0
    t = np.asarray(t_centers, dtype=float)
    if corr.shape[0] > 1 and t.size > 1:
        dt = float(np.median(np.diff(t)))
        if dt > 0:
            max_rate_change = float(np.max(np.abs(np.diff(corr, axis=0))) / dt)
    return {'mean_abs_corr': mean_abs_corr, 'std_spatial': std_spatial,
            'max_rate_change': max_rate_change}


def analyze_coupling(t_ref, v_ref, t_probes, probe_matrix,
                     markers=None, durations=DEFAULT_DURATIONS,
                     ref_name='reference'):
    """The whole map: aligned clocks, three phase windows, one sliding Pearson each.

    Arguments:
        t_ref, v_ref : the reference signal on its own clock.
        t_probes : the probes' clock, (N,).
        probe_matrix : the K probe signals, (N, K).
        markers : dict with `t_start`, `t_flat_start`, `t_flat_end`, `t_end`
            -- `phase_markers` reads them off the reference when left out.
        durations : the three window lengths in seconds, one per phase of
            `PHASES`, in order.
        ref_name : the name the reference is read under for the phase cut
            (`segment_phases` labels a current from its name).

    A phase whose window does not fit in its bounds, or whose window is under
    `MIN_WINDOW` samples on this clock, is not drawn: it goes into `skipped`
    with the reason named in numbers. The answer is:

        {'markers': {...}, 'dt': float, 'n_probes': int,
         'phases': {name: {'t': centers, 'corr': (M, K), 'window_pts': int,
                           'duration_s': float, 'descriptors': {...}}},
         'skipped': [(name, reason), ...]}
    """
    t_ref = np.asarray(t_ref, dtype=float).ravel()
    v_ref = np.asarray(v_ref, dtype=float).ravel()
    t_probes = np.asarray(t_probes, dtype=float).ravel()
    probe_matrix = np.asarray(probe_matrix, dtype=float)
    if t_ref.size != v_ref.size:
        raise ValueError('the reference holds %d times and %d values.'
                         % (t_ref.size, v_ref.size))
    if probe_matrix.ndim != 2:
        raise ValueError('the probe matrix is rank %d: the map reads (N, K) '
                         'and no more.' % probe_matrix.ndim)
    if t_probes.size != probe_matrix.shape[0]:
        raise ValueError('the probes clock holds %d samples and the matrix '
                         '%d rows.' % (t_probes.size, probe_matrix.shape[0]))
    if t_probes.size < MIN_WINDOW:
        raise ValueError('the probes clock holds %d samples: a map needs at '
                         'least %d.' % (t_probes.size, MIN_WINDOW))
    durations = tuple(float(d) for d in durations)
    if len(durations) != len(PHASES):
        raise ValueError('the map cuts %d phases and was handed %d window '
                         'durations.' % (len(PHASES), len(durations)))
    if any(d <= 0 for d in durations):
        raise ValueError('the window durations are lengths of time: %s.'
                         % ', '.join('%g s' % d for d in durations))
    if t_probes.size > 1:
        dt = float(np.median(np.diff(t_probes)))
    else:
        dt = 0.0
    if dt <= 0:
        raise ValueError('the probes clock holds no span: every window on it '
                         'would be one sample.')

    if markers is None:
        markers = phase_markers(t_ref, v_ref, ref_name)
    names = ('t_start', 't_flat_start', 't_flat_end', 't_end')
    values = [float(markers[name]) for name in names]
    if any(high < low for low, high in zip(values, values[1:])):
        raise ValueError('the phase markers are not in order: %s.'
                         % ', '.join('%s=%g' % (n, v)
                                     for n, v in zip(names, values)))

    # The reference on the probes' clock, its ends clamped: a probe clock a
    # hair longer than the reference's must not empty a phase.
    v_ref_on_probes = interp1d(t_ref, v_ref, bounds_error=False,
                               fill_value=(v_ref[0], v_ref[-1]))(t_probes)

    bounds = ((values[0], values[1]), (values[1], values[2]),
              (values[2], values[3]))
    phases = {}
    skipped = []
    for name, (low, high), duration in zip(PHASES, bounds, durations):
        window_pts = int(round(duration / dt))
        mask = (t_probes >= low) & (t_probes <= high)
        held = int(mask.sum())
        if window_pts < MIN_WINDOW:
            skipped.append((
                name,
                'the %s window of %g s is %d samples at dt %g s: a correlation '
                'needs at least %d.' % (name, duration, window_pts, dt,
                                        MIN_WINDOW)))
            continue
        if held < window_pts:
            skipped.append((
                name,
                'the %s phase holds %d samples and its %g s window is %d: '
                'widen the phase or shorten the window.'
                % (name, held, duration, window_pts)))
            continue
        corr, window_positions = sliding_pearson(v_ref_on_probes[mask],
                                                 probe_matrix[mask],
                                                 window_pts)
        # `sliding_pearson` answers the middle **sample** of every window;
        # the study mapped them through the segment's own clock
        # (`t_corr = t_seg[idx]`) before drawing and before reading a rate
        # off them. Keeping the sample indices here would draw the heatmap
        # against a sample count and answer a rate per sample.
        centers = t_probes[mask][window_positions]
        phases[name] = {'t': centers, 'corr': corr,
                        'window_pts': window_pts, 'duration_s': duration,
                        'descriptors': ml_descriptors(corr, centers)}
    return {'markers': {name: float(v) for name, v in zip(names, values)},
            'dt': dt, 'n_probes': int(probe_matrix.shape[1]),
            'phases': phases, 'skipped': skipped}