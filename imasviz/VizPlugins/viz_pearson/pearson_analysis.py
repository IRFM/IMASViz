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

The isolation options -- the high-pass that takes the slow equilibrium out
(`highpass_filter_uniform`, which resamples onto a uniform grid first
because the WEST `magnetics` clock is not uniform), the Hilbert envelope of
the reference, and the poloidal mode decomposition m = 1..4
(`project_poloidal_modes`) -- are all **off by default**: `analyze_coupling`
answers the map as it was drawn before they existed, and the y axis of that
map comes back as `y_axis` / `y_label` so a window can say what its columns
are. The decomposition has a third reading -- `analysis_mode='amplitudes'`
-- which answers the mode amplitude and the unwrapped phase themselves
instead of their correlation with the reference: a mode rotating at a steady
frequency carries a near-zero Pearson r with the current and a strong
|B_m|, and this is the reading that finds it.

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
from scipy.signal import butter, filtfilt, hilbert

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

# The poloidal mode numbers the decomposition fits, m = 1..4: the modes a
# MHD break of a WEST-like shock carries.
MODE_NUMBERS = (1, 2, 3, 4)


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


def sliding_cross_correlation(sig_x, sig_y, window_pts, dt_med, max_lag_pts):
    """The sliding cross-correlation: per window, the signed peak r and its lag.

    The causality reading: for every window position and every column of
    `sig_y`, the Pearson r(tau) of the reference window against the column
    window shifted by every integer lag in `[-max_lag_pts, +max_lag_pts]`
    samples, and the **signed** value of the largest |r(tau)| -- the peak
    correlation -- together with the lag tau of that peak, in milliseconds.

    The signals must already be on a **uniform** clock: the lag is an integer
    number of samples, and a clock whose step jumps (the WEST `magnetics`
    clock does -- median 2.05 ms, mean 4.2 ms) would answer a lag in samples
    that is not one in time. `analyze_coupling` resamples before asking;
    `dt_med` is the uniform step the samples carry, in seconds.

    Sign convention, the one the map draws and the log reads:

    * `tau < 0` -- the probe (or mode) column **leads** the reference: its
      variation happens first, the precursor reading;
    * `tau > 0` -- the **reference leads** the column: the column reacts to
      what the reference already did.

    Ties in |r(tau)| keep the most negative lag, the leading one: when two
    lags correlate equally well, the reading that names a precursor is the
    one a causality question asks for.

    Arguments:
        sig_x (array-like) : the reference signal, (N,), on the uniform clock.
        sig_y (array-like) : the K columns, (N, K), on that same clock.
        window_pts (int) : the window length in samples, at least
            `MIN_WINDOW`.
        dt_med (float) : the uniform step of the clock, in seconds.
        max_lag_pts (int) : the largest lag, in samples, at least 1.

    Answers `(peak_corr, lag_ms, centers)`: `peak_corr` and `lag_ms` are
    (M, K) -- the signed peak correlation and the lag of that peak in
    milliseconds -- and `centers` is (M,), the middle-sample index of every
    window on the input clock, the same convention `sliding_pearson`
    answers. A segment that cannot hold the window plus the lag on both
    sides is refused by name: the lags that would run off the segment are
    not windows, and answering them as noise would paint the map with them.
    """
    sig_x = np.asarray(sig_x, dtype=float).ravel()
    sig_y = np.asarray(sig_y, dtype=float)
    if sig_y.ndim != 2:
        raise ValueError('the probe matrix is rank %d: a cross-correlation '
                         'window reads one clock against K columns, so it is '
                         '(N, K) and no more.' % sig_y.ndim)
    if sig_y.shape[0] != sig_x.size:
        raise ValueError('the reference holds %d samples and the matrix %d: '
                         'the two must be read on one clock.'
                         % (sig_x.size, sig_y.shape[0]))
    window_pts = int(window_pts)
    max_lag_pts = int(max_lag_pts)
    dt_med = float(dt_med)
    if window_pts < MIN_WINDOW:
        raise ValueError('a window of %d samples is too short: at least %d '
                         'are needed for a correlation to mean anything.'
                         % (window_pts, MIN_WINDOW))
    if max_lag_pts < 1:
        raise ValueError('a maximum lag of %d samples is not a lag: it must '
                         'be at least 1.' % max_lag_pts)
    if dt_med <= 0:
        raise ValueError('a uniform step of %g s is not a step.' % dt_med)
    n = sig_x.size
    needed = window_pts + 2 * max_lag_pts
    if n < needed:
        raise ValueError('the segment holds %d samples: its %d-sample window '
                         'and its ±%d-sample lag need %d.'
                         % (n, window_pts, max_lag_pts, needed))

    # Every lag reads the reference against the column shifted by it, over
    # the window positions every lag shares: a window starting at p reads
    # the column at p + lag, so p must keep the shifted window on the
    # segment for the two outermost lags. The peak is accumulated lag by
    # lag -- stacking (2L+1, M, K) would cost more memory than the map
    # reads, and one column of probes is already a large matrix.
    lags = np.arange(-max_lag_pts, max_lag_pts + 1)
    span = n - 2 * max_lag_pts  # the samples every lag shares
    peak_corr = None
    abs_peak = None
    lag_pick = None
    for lag in lags:
        corr, _centers = sliding_pearson(sig_x[max_lag_pts:n - max_lag_pts],
                                         sig_y[max_lag_pts + lag:
                                                 n - max_lag_pts + lag],
                                         window_pts)
        if peak_corr is None:
            peak_corr = corr
            abs_peak = np.abs(corr)
            lag_pick = np.full(corr.shape, lag, dtype=int)
            continue
        better = np.abs(corr) > abs_peak  # a tie keeps the earlier, leading lag
        peak_corr = np.where(better, corr, peak_corr)
        abs_peak = np.where(better, np.abs(corr), abs_peak)
        lag_pick = np.where(better, lag, lag_pick)
    lag_ms = lag_pick * dt_med * 1000.0
    n_win = span - window_pts + 1
    centers = np.arange(max_lag_pts, max_lag_pts + n_win) + window_pts // 2
    return peak_corr, lag_ms, centers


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


def ml_descriptors(corr, t_centers, lag_ms=None, lag_threshold=0.5):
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

    The time-lag reading hands `lag_ms` -- the (M, K) matrix of optimal
    lags its `corr` (the signed peak correlation) was read at -- and the
    dict grows the two numbers that reading asks for:

    * `mean_abs_lag_ms` -- the mean of |lag| over the windows and columns
      whose |r| is above `lag_threshold`: how far, on average, the probes
      sit from the reference in time;
    * `dominant_lag_ms` -- the **median signed lag** over those same
      windows and columns: the lag the phase carries when one column does
      not. Both answer NaN when no window reaches the threshold -- a phase
      over noise has no lag to read, and a zero would say the columns sit
      exactly on the reference.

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
    answer = {'mean_abs_corr': mean_abs_corr, 'std_spatial': std_spatial,
              'max_rate_change': max_rate_change}
    if lag_ms is not None:
        lag = np.asarray(lag_ms, dtype=float)
        strong = np.abs(corr) > lag_threshold
        if strong.any():
            answer['mean_abs_lag_ms'] = float(np.mean(np.abs(lag[strong])))
            answer['dominant_lag_ms'] = float(np.median(lag[strong]))
        else:
            answer['mean_abs_lag_ms'] = float('nan')
            answer['dominant_lag_ms'] = float('nan')
    return answer


def highpass_filter_uniform(t, signals, f_low, order=4):
    """A phase-less high-pass filter, applied after a uniform resampling.

    Needed on WEST, where the `magnetics` clock is not uniform (measured on
    the reference case: median step 2.05 ms, mean 4.2 ms): a Butterworth
    filter assumes uniform sampling, so the signal is resampled linearly
    onto a grid of the median step, filtered with `butter` + `filtfilt`
    (zero phase shift), and re-interpolated back onto the original clock.

    Arguments:
        t : the clock of the samples, (N,).
        signals : the signal or signals, (N,) or (N, K).
        f_low : the cutoff frequency in Hz; `None` or <= 0 answers the
            signal unchanged.
        order : the Butterworth filter order.

    A cutoff at or above the Nyquist frequency of the median step is
    refused by name -- a filter there cannot mean anything.
    """
    if f_low is None or f_low <= 0.0:
        return signals
    t = np.asarray(t, dtype=float)
    signals = np.asarray(signals, dtype=float)
    dt_med = float(np.median(np.diff(t)))
    fs = 1.0 / dt_med
    nyq = 0.5 * fs
    if f_low >= nyq:
        raise ValueError(
            'high-pass cutoff %.1f Hz exceeds Nyquist frequency %.1f Hz '
            '(median dt = %g s).' % (f_low, nyq, dt_med))

    # The uniform grid the IIR filter is built for: the median step over
    # the whole span, endpoints kept so the re-interpolation back onto the
    # original clock does not extrapolate.
    n_unif = int(round((t[-1] - t[0]) / dt_med)) + 1
    t_unif = np.linspace(t[0], t[-1], n_unif)
    is_1d = (signals.ndim == 1)
    sig_2d = signals[:, np.newaxis] if is_1d else signals

    sig_unif = interp1d(t, sig_2d, axis=0, kind='linear',
                        fill_value='extrapolate')(t_unif)
    b, a = butter(order, f_low / nyq, btype='highpass')
    filtered_unif = filtfilt(b, a, sig_unif, axis=0)
    filtered = interp1d(t_unif, filtered_unif, axis=0, kind='linear',
                        fill_value='extrapolate')(t)
    return filtered.ravel() if is_1d else filtered


def project_poloidal_modes(probe_matrix, angles_rad, m_list=MODE_NUMBERS,
                           return_phase=False):
    """Project an (N, K) probe matrix onto cos(m·theta) and sin(m·theta).

    The poloidal mode decomposition: for every sample the K probes are
    fitted, by a Moore-Penrose pseudo-inverse, against the design matrix
    `[cos(1·theta), sin(1·theta), ..., cos(M·theta), sin(M·theta)]` built
    from the probes' `poloidal_angle` (in radians), and the instantaneous
    amplitude sqrt(c_cos² + c_sin²) of every mode m is answered.

    Probes that are dead on this shock -- a NaN anywhere in their column or
    a variance at or below 1e-12 -- are masked out of the fit; at least
    `2 * len(m_list)` active probes are needed and the ask is refused by
    name below that.

    Arguments:
        probe_matrix : the probe signals, (N, K).
        angles_rad : the poloidal angle of every probe, (K,), in radians.
        m_list : the mode numbers to fit.
        return_phase : answer the phase of every mode too, as a second
            array of the same shape -- `atan2(c_sin, c_cos)`, wrapped to
            (-pi, pi]. A mode rotating at a steady frequency carries a
            phase that ramps at that frequency (wrapped); `analyze_coupling`
            unwraps it along the clock when it draws it, which is what makes
            the rotation rate dphi/dt readable as a slope.

    Answers `(N, len(m_list))`, one column per mode of `m_list`, in order --
    and `(amplitudes, phases)` when `return_phase` is set. The default is
    the amplitude alone, as before the phase was asked for.
    """
    if angles_rad is None:
        raise ValueError(
            'poloidal mode decomposition requires poloidal_angle on the '
            'selected probe family.')
    probe_matrix = np.asarray(probe_matrix, dtype=float)
    angles_rad = np.asarray(angles_rad, dtype=float)
    valid = (~np.isnan(probe_matrix).any(axis=0)) & (
        np.std(probe_matrix, axis=0) > 1e-12)
    if valid.sum() < 2 * len(m_list):
        raise ValueError(
            'only %d active probes: at least %d are needed to fit modes %s.'
            % (int(valid.sum()), 2 * len(m_list), m_list))

    theta_v = angles_rad[valid]
    basis = []
    for m in m_list:
        basis.append(np.cos(m * theta_v))
        basis.append(np.sin(m * theta_v))
    design = np.column_stack(basis)  # (K_valid, 2M)
    pinv = np.linalg.pinv(design)  # (2M, K_valid)
    coeffs = probe_matrix[:, valid] @ pinv.T

    amplitudes = []
    phases = []
    for idx in range(len(m_list)):
        c_cos = coeffs[:, 2 * idx]
        c_sin = coeffs[:, 2 * idx + 1]
        amplitudes.append(np.sqrt(c_cos ** 2 + c_sin ** 2))
        phases.append(np.arctan2(c_sin, c_cos))
    if return_phase:
        return np.column_stack(amplitudes), np.column_stack(phases)
    return np.column_stack(amplitudes)


def analyze_coupling(t_ref, v_ref, t_probes, probe_matrix,
                     markers=None, durations=DEFAULT_DURATIONS,
                     ref_name='reference',
                     analysis_mode='raw', highpass_hz=0.0,
                     use_envelope=False, angles=None, max_lag_s=0.0):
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
        analysis_mode : `'raw'` (the default -- the K probe signals as
            columns of the map), `'modes'` (the poloidal mode decomposition
            of `project_poloidal_modes`, one column per m of `MODE_NUMBERS`,
            correlated against the reference), `'amplitudes'` (the same
            decomposition, but what each phase answers is the mode amplitude
            and phase themselves -- `|B_m|` in the units of the probes and
            the unwrapped `phi_m` -- not their correlation with the
            reference: a mode rotating at a steady frequency carries a
            near-zero Pearson r with the current and a strong amplitude, and
            this is the reading that finds it), `'time_lag'` (the sliding
            cross-correlation of the K probe columns against the reference:
            per window, the signed peak correlation and the lag of that
            peak -- which signal moves first) or `'time_lag_modes'` (the
            same cross-correlation of the mode amplitudes m = 1..4).
        max_lag_s : the largest lag the time-lag readings search, in
            seconds -- required (above 0) by `'time_lag'` and
            `'time_lag_modes'`, ignored by the others. The lag is an
            integer number of samples of the **uniform** clock the
            cross-correlation resamples onto (the WEST `magnetics` clock is
            not uniform -- median 2.05 ms, mean 4.2 ms -- and a lag in
            samples is not one in time on it).
        highpass_hz : a high-pass cutoff in Hz applied to the reference on
            the probes' clock and to the probe signals before the
            correlation, through `highpass_filter_uniform`; 0.0 (the
            default) leaves both untouched.
        use_envelope : correlate against the Hilbert envelope
            (`abs(hilbert(...))`) of the reference instead of the reference
            itself -- what a high-passed reference is usually read with.
        angles : the poloidal angle of every probe, (K,), in radians -- the
            y axis of the raw map when the family carries one, and what the
            mode decomposition fits when `analysis_mode='modes'`.

    The defaults are the map as it was before the isolation options: the
    answer is:

        {'markers': {...}, 'dt': float, 'n_probes': int,
         'y_axis': angles or None, 'y_label': str,
         'phases': {name: {'t': centers, 'corr': (M, K'), 'window_pts': int,
                           'duration_s': float, 'descriptors': {...}}},
         'skipped': [(name, reason), ...]}

    with K' the number of columns the map draws -- K in `'raw'` mode,
    `len(MODE_NUMBERS)` in `'modes'` mode.

    In `'time_lag'` and `'time_lag_modes'` a phase answers the cross-
    correlation instead of the plain one, and the answer carries the lag
    range the colour bar spans:

        {'max_lag_ms': float, ...}
        {name: {'t': centers, 'peak_corr': (M, K'), 'lag_ms': (M, K'),
                'window_pts': int, 'duration_s': float,
                'descriptors': {... + 'mean_abs_lag_ms', 'dominant_lag_ms'}}}

    -- `peak_corr` the signed largest |r(tau)| of every window against
    every column, `lag_ms` the lag (in milliseconds) of that peak, `tau < 0`
    meaning the column leads the reference and `tau > 0` the reference leads
    it.

    In `'amplitudes'` mode there is no correlation to slide, and a phase
    answers the two readings of the modes on its window instead:

        {name: {'t': (W,), 'amplitude': (W, M), 'phase': (W, M),
                'window_pts': int, 'duration_s': float}}

    -- `t` the clock of the window's samples, `amplitude` the |B_m| in the
    units the probes carry, `phase` the mode phase **unwrapped along the
    whole clock before the window is cut** (so a rotating mode reads as a
    slope whose steepness is its rotation rate, and the steps between
    windows stay continuous), and no `corr` and no `descriptors`: there is
    nothing there to describe.
    """
    if analysis_mode not in ('raw', 'modes', 'amplitudes', 'time_lag',
                             'time_lag_modes'):
        raise ValueError('unknown analysis mode %r: the map reads raw, '
                         'modes, amplitudes, time_lag or time_lag_modes.'
                         % (analysis_mode,))
    is_time_lag = analysis_mode in ('time_lag', 'time_lag_modes')
    if is_time_lag and not (max_lag_s and max_lag_s > 0.0):
        raise ValueError('the time-lag reading searches lags up to a maximum: '
                         'max_lag_s is %g s.' % max_lag_s)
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

    # The isolation options, all off by default -- the map below is the one
    # the study drew until a hand asks for something else.
    # 1. The optional high-pass that takes the slow equilibrium out.
    if highpass_hz and highpass_hz > 0.0:
        v_ref_on_probes = highpass_filter_uniform(
            t_probes, v_ref_on_probes, highpass_hz)
        target_matrix = highpass_filter_uniform(
            t_probes, probe_matrix, highpass_hz)
    else:
        target_matrix = probe_matrix

    # 2. The analytic envelope of the reference (what a high-passed
    #    reference is read with: the correlation follows the burst, not the
    #    carrier).
    if use_envelope:
        v_ref_on_probes = np.abs(hilbert(v_ref_on_probes))

    # 3. The poloidal mode decomposition m = 1..4, when it is asked for.
    #    In 'amplitudes' mode the phases answer the amplitude and the phase
    #    themselves -- the phase unwrapped along the whole clock here, so
    #    the windows cut from it stay continuous and a rotating mode reads
    #    as a slope of its rotation rate.
    y_axis = angles
    y_label = 'Poloidal angle (rad)' if angles is not None else 'Probe index'
    mode_amplitudes = None
    mode_phases = None
    if analysis_mode == 'modes':
        target_matrix = project_poloidal_modes(
            target_matrix, angles, m_list=MODE_NUMBERS)
        y_axis = np.asarray(MODE_NUMBERS, dtype=float)
        y_label = 'Poloidal mode m'
    elif analysis_mode == 'amplitudes':
        mode_amplitudes, mode_phases = project_poloidal_modes(
            target_matrix, angles, m_list=MODE_NUMBERS, return_phase=True)
        mode_phases = np.unwrap(mode_phases, axis=0)
        target_matrix = mode_amplitudes
        y_axis = np.asarray(MODE_NUMBERS, dtype=float)
        y_label = 'Poloidal mode m'
    elif analysis_mode == 'time_lag_modes':
        target_matrix = project_poloidal_modes(
            target_matrix, angles, m_list=MODE_NUMBERS)
        y_axis = np.asarray(MODE_NUMBERS, dtype=float)
        y_label = 'Poloidal mode m'

    # The time-lag readings run on a uniform clock: their lag is an integer
    # number of samples, and a clock whose step jumps (the WEST `magnetics`
    # clock does) would answer a lag in samples that is not one in time.
    # The reference and the columns are resampled linearly onto the median-
    # step grid -- the same grid `highpass_filter_uniform` builds -- and
    # the phases are cut on it.
    max_lag_pts = 0
    if is_time_lag:
        max_lag_pts = int(round(float(max_lag_s) / dt))
        if max_lag_pts < 1:
            raise ValueError('a maximum lag of %g s is under one sample of '
                             'the clock (dt = %g s).' % (max_lag_s, dt))
        n_unif = int(round((t_probes[-1] - t_probes[0]) / dt)) + 1
        clock = np.linspace(t_probes[0], t_probes[-1], n_unif)
        v_ref_on_probes = interp1d(t_probes, v_ref_on_probes,
                                   kind='linear')(clock)
        target_matrix = interp1d(t_probes, target_matrix, axis=0,
                                 kind='linear')(clock)
    else:
        clock = t_probes

    bounds = ((values[0], values[1]), (values[1], values[2]),
              (values[2], values[3]))
    phases = {}
    skipped = []
    for name, (low, high), duration in zip(PHASES, bounds, durations):
        window_pts = int(round(duration / dt))
        mask = (clock >= low) & (clock <= high)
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
        if is_time_lag:
            # The window plus the lag on both sides must fit in the phase:
            # the lags that would run off it are not windows.
            needed = window_pts + 2 * max_lag_pts
            if held < needed:
                skipped.append((
                    name,
                    'the %s phase holds %d samples and its %g s window with '
                    'a ±%g s lag needs %d: widen the phase or shorten the '
                    'window.' % (name, held, duration, max_lag_s, needed)))
                continue
            peak_corr, lag_ms, positions = sliding_cross_correlation(
                v_ref_on_probes[mask], target_matrix[mask], window_pts,
                dt, max_lag_pts)
            centers = clock[mask][positions]
            phases[name] = {'t': centers, 'peak_corr': peak_corr,
                            'lag_ms': lag_ms, 'window_pts': window_pts,
                            'duration_s': duration,
                            'descriptors': ml_descriptors(
                                peak_corr, centers, lag_ms=lag_ms)}
            continue
        if analysis_mode == 'amplitudes':
            # There is no correlation to slide: the phase answers the mode
            # amplitude and the unwrapped phase on the window's own samples,
            # one column per mode, in the order of MODE_NUMBERS -- the time
            # first, the same convention `corr` answers.
            phases[name] = {'t': t_probes[mask],
                            'amplitude': mode_amplitudes[mask],
                            'phase': mode_phases[mask],
                            'window_pts': held, 'duration_s': duration}
            continue
        corr, window_positions = sliding_pearson(v_ref_on_probes[mask],
                                                 target_matrix[mask],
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
    answer = {'markers': {name: float(v) for name, v in zip(names, values)},
              'dt': dt, 'n_probes': int(target_matrix.shape[1]),
              'y_axis': y_axis, 'y_label': y_label,
              'phases': phases, 'skipped': skipped}
    if is_time_lag:
        # The lag range the colour bar spans, in milliseconds.
        answer['max_lag_ms'] = max_lag_pts * dt * 1000.0
    return answer