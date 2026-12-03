# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""Cut one shot into its physical phases, in pure numpy + scipy.

Companion of `detect.py` and `spectra.py`, the same kind of thing: pure, no Qt
and no case beside it, driven from a synthetic signal in the test and, on the
surface, from the same read `get_signal` does. `detect` finds events *within*
a steady state; this one finds the steady states themselves -- the **plateaus**
of a signal, the intervals where it holds a value -- and cuts the shot along
them into the phases a physicist segments a discharge by:

* the current (`I_p`) on a high plateau is the **flat-top**; the rise into it is
  the **ramp-up**, the fall out of it the **current-down**, and a fall to the
  floor (or the shot's own `disruption.time`) the **disruption**;
* an auxiliary source (`P_LH`, `P_ICRH`) on a plateau above its off level is
  **auxiliary heating**, named for the source;
* a sharp step in a signal, held too short to be a plateau, is a
  **transition** (the L-H / H-L kind, read off whichever signal the caller
  gives -- `h_98`, a beta, `W_MHD` -- the confinement jump it carries).

The plateaus themselves come off a kernel-density read of the signal's values:
the values a steady state holds are the densest ones, the peaks of that
density, and each is kept where it is held long enough (`min_plateau`) and
separated enough from its neighbour (`dist_plateau`). This is the algorithm of
CEA's `signal_plateau_recognition` (J. Morales), written in the house style and
with the two corrections the node and WEST need: the kernel is a numpy one
(this node has no scikit-learn, and installing it would pull a numpy that
breaks `import imas`), and the density's scale is the signal's **amplitude**
(`max(|min|, |max|)`), not `|max|` alone -- a WEST current is negative and
starts at zero, where `|max|` is zero and the scale would die.

A refusal is never silent: a flat series, one too short to hold a plateau, or a
parameter outside its domain answers a `ValueError` that names what it tried,
the way `detect` and `spectra` refuse.
"""

import numpy as np

# The density is read on this many points across the signal's value range:
# enough to resolve two plateaus a `error_plateau` apart, cheap enough to read
# a 23 000-sample antenna power on a batch node.
_NUM_GRID = 1000

# A plateau is a steady state, not a blip: below this fraction of the shot's
# own length it is not held long enough to be one. At 2 % a shot's small
# amplitude wobbles read as 1-2 s plateaus (measured on the reference cases:
# 0.6-1.1 s on the 24 s auxiliary source, a 1.9 s blip on the 69 s current),
# so the floor sits at 5 % -- still far below a real steady state, and short
# enough that a 2 s flat-top in a short discharge keeps its label.
_DEFAULT_MIN_FRACTION = 0.05
# Two plateaus closer than this fraction of the shot are one, wobbling: split
# only where the signal leaves and comes back.
_DEFAULT_DIST_FRACTION = 0.01


# ---------------------------------------------------------------------------
# the read this layer takes: one time axis, one value axis, same length
# ---------------------------------------------------------------------------

def _arrays(t, v, name='signal'):
    """The two finite, one-dimensional, same-length arrays, or a `ValueError`
    naming why not. A `nan` gap breaks the pair it sits in; the finite rest is
    what the plateau is read on, and the drop is said, not hidden."""
    try:
        t = np.asarray(t, dtype=float).reshape(-1)
        v = np.asarray(v, dtype=float).reshape(-1)
    except (TypeError, ValueError):
        raise ValueError('%s is not a numeric series of one dimension.' % name)
    if t.size != v.size:
        raise ValueError('%s: the time axis holds %d sample(s), the value '
                         'axis %d.' % (name, t.size, v.size))
    if t.size < 3:
        raise ValueError('%s holds %d sample(s): a plateau is read on at '
                         'least three.' % (name, t.size))
    m = np.isfinite(t) & np.isfinite(v)
    if not m.any():
        raise ValueError('%s holds no finite sample.' % name)
    if m.size != t.size:
        t, v = t[m], v[m]
        if t.size < 3:
            raise ValueError('%s holds %d finite sample(s): a plateau is '
                             'read on at least three.' % (name, t.size))
    order = np.argsort(t, kind='stable')
    t, v = t[order], v[order]
    if np.any(np.diff(t) <= 0):
        raise ValueError('%s: the time axis must be strictly increasing; it '
                         'holds equal or falling instants.' % name)
    return t, v


def _amplitude(v):
    """The scale a plateau's tolerance is spoken in: the signal's amplitude,
    `max(|min|, |max|)`. `|max|` alone is the original read, and it is zero
    for a signal that runs from zero negative -- a WEST current -- where the
    tolerance would die; the amplitude keeps it honest for either sign."""
    a = max(abs(float(v.min())), abs(float(v.max())))
    if a <= 0:
        raise ValueError('the signal is flat (every value 0): a plateau is '
                         'a held value, and there is none to hold.')
    return a


def _kde_linear(values, grid, bandwidth):
    """The triangular-kernel density of `values` at each point of `grid`.

    The linear kernel `K(u) = max(1 - |u|, 0)`, banded at `bandwidth`:
    `p(x) = mean_i K((x - s_i) / bandwidth) / bandwidth`. Block vectorised so a
    23 000-sample signal read on a 1000-point grid stays a few hundred
    megabytes at most, on the node without scikit-learn. This is the faithful
    stand-in for the `KernelDensity(kernel='linear')` the original algorithm
    asks of scikit-learn, which this node does not hold."""
    n = values.size
    h = float(bandwidth)
    if h <= 0:
        raise ValueError('the density bandwidth is %g: it must be positive.' % h)
    out = np.zeros(grid.size)
    block = 1024
    for a in range(0, grid.size, block):
        g = grid[a:a + block]
        d = np.abs(g[:, None] - values[None, :]) / h
        k = np.maximum(1.0 - d, 0.0)
        out[a:a + block] = k.sum(axis=1) / (n * h)
    return out


def find_plateaus(t, v, error_plateau=0.05, min_plateau=None,
                  dist_plateau=None):
    """The plateaus of one time series, in time order.

    A plateau is a held value: the points of the series that sit within
    `error_plateau` (relative to the amplitude) of one of the signal's dense
    values, gathered in runs held for at least `min_plateau` of the time axis
    and separated from one another by at least `dist_plateau`. A run shorter
    than `min_plateau` is a blip, not a steady state; two dense values
    closer than `error_plateau` apart, and a gap shorter than `dist_plateau`,
    are one plateau, not two.

    `min_plateau` and `dist_plateau` are in the time axis's units (seconds);
    left out they are a small fraction of the shot's own length, so the same
    call reads a 5 s and a 20 s discharge sensibly. A flat series, or one too
    short, is refused by name, the way `detect` refuses a flat event.

    Returns one dict per plateau, in time order: `t0`, `t1`, `value` (the
    median the run holds), `duration`, and `samples`.
    """
    t, v = _arrays(t, v)
    span = float(t[-1] - t[0])
    if span <= 0:
        raise ValueError('the time axis holds no span: a plateau needs one.')

    if min_plateau is None:
        min_plateau = _DEFAULT_MIN_FRACTION * span
    if dist_plateau is None:
        dist_plateau = _DEFAULT_DIST_FRACTION * span
    try:
        min_plateau = float(min_plateau)
        dist_plateau = float(dist_plateau)
        error_plateau = float(error_plateau)
    except (TypeError, ValueError):
        raise ValueError('error_plateau, min_plateau and dist_plateau are '
                         'numbers (the two last in the time axis units).')
    if not (0.0 < error_plateau < 1.0):
        raise ValueError('error_plateau is %g: a relative tolerance in (0, 1).'
                         % error_plateau)
    if min_plateau < 0 or dist_plateau < 0:
        raise ValueError('min_plateau and dist_plateau are lengths: they are '
                         'not negative (%g, %g).' % (min_plateau,
                                                     dist_plateau))
    if min_plateau >= span:
        raise ValueError('min_plateau is %g s, the whole shot spans %g s: no '
                         'run could be that long.' % (min_plateau, span))

    amplitude = _amplitude(v)
    tol = error_plateau * amplitude
    bandwidth = 0.5 * error_plateau * amplitude

    # read the density on the signal's own value range, widened by a
    # bandwidth: a plateau held exactly at the min or the max (the -1000
    # placeholder a case writes for a power that is off) sits at the edge
    # of the range, and a kernel half cut off there reads lower than the
    # one inside the range -- find_peaks then misses it, and the off
    # plateau the shot is cut by is not in the answer.
    lo, hi = float(v.min()), float(v.max())
    grid = np.linspace(lo - bandwidth, hi + bandwidth, _NUM_GRID) \
        if hi > lo else np.array([lo, lo + 1.0])
    pdf = _kde_linear(v, grid, bandwidth)

    from scipy.signal import find_peaks
    distance = max(1, int(_NUM_GRID * error_plateau))
    peaks, _ = find_peaks(pdf, distance=distance)
    if peaks.size == 0:
        # a monotone ramp has no dense value: say so, do not invent a plateau
        raise ValueError('no plateau in the signal: its values never hold '
                         'long enough to be dense (min_plateau %g s over a '
                         '%g s span).' % (min_plateau, span))

    # the peaks that name one held level are one plateau: read the density
    # on the grid, and a level held across a transition the signal makes
    # back and forth shows as two peaks within the tolerance of each other.
    # Clustering on the value before the runs is what keeps one held level
    # one plateau, and the cut from gaining an edge the signal never
    # crossed.
    clusters = []
    for p in peaks:
        value = float(grid[p])
        if clusters and abs(value - clusters[-1][-1]) <= tol:
            clusters[-1].append(value)
        else:
            clusters.append([value])
    plateaus = []
    for cluster in clusters:
        # the plateau holds the median of the samples near the level
        near = np.zeros(v.size, dtype=bool)
        for value in cluster:
            near |= (v >= value - tol) & (v <= value + tol)
        if near.sum() < 3:
            continue
        held_value = float(np.median(v[near]))
        # the run(s) of samples held at that value, split where the signal
        # leaves for more than dist_plateau
        run_mask = (v >= held_value - tol) & (v <= held_value + tol)
        idx = np.nonzero(run_mask)[0]
        if idx.size == 0:
            continue
        # a break is a real gap: two consecutive samples off the level. One
        # sample in between is a transition the signal made back and forth,
        # not a leaving and a coming back -- splitting there would give one
        # held level two plateaus, and the cut would gain an edge the signal
        # never crossed.
        breaks = np.nonzero(np.diff(idx) > 2)[0]
        start = [0] + list(breaks + 1)
        end = list(breaks) + [idx.size - 1]
        for s, e in zip(start, end):
            i0, i1 = idx[s], idx[e]
            t0, t1 = float(t[i0]), float(t[i1])
            if t1 - t0 < min_plateau:
                continue
            plateaus.append({'t0': t0, 't1': t1,
                             'value': held_value,
                             'duration': t1 - t0,
                             'samples': int(i1 - i0 + 1)})
    if not plateaus:
        raise ValueError('the dense values the signal holds are never held '
                         'for min_plateau (%g s): no plateau, so no segment '
                         'to cut the shot on.' % min_plateau)
    plateaus.sort(key=lambda d: d['t0'])
    return plateaus


# ---------------------------------------------------------------------------
# the roles, from the name the caller gave the signal
# ---------------------------------------------------------------------------

def _roleOf(name):
    """The role a signal's name says it plays, so a segment can be labelled.

    `current` (the discharge's `I_p`), `aux_lh` / `aux_icrh` (the auxiliary
    sources), `mhd` (`W_MHD` and the like), or `other`. Read from the leaf's
    name or its IMAS path the same way -- the last segments of the path are
    what name the quantity. A name none of these reads is `other`: its
    plateaus are still cut, just not labelled for a phase of their own."""
    n = (name or '').lower().replace('-', '_').replace(' ', '_')
    if 'icrh' in n or 'icrf' in n or 'ic_antenna' in n:
        return 'aux_icrh'
    if 'lower_hybrid' in n or 'lh_antenna' in n or \
            n.endswith('_lh') or n.endswith('/lh'):
        return 'aux_lh'
    if 'w_mhd' in n:
        return 'mhd'
    # the plasma current: the leaf the case names it by -- the `ip` of
    # `magnetics.method[i].ip.data` or the summary's `global_quantities.ip` --
    # or a name that says so. `ip` is one segment of the path, not a substring
    # of one: the `ip` of `flux_loop` is a letter in a name, not the current.
    if 'i_p' in n or 'plasma_current' in n or 'current' in n:
        return 'current'
    segs = [s for s in n.replace('[]', '.').split('.') if s]
    if segs:
        head = segs[-2] if len(segs) >= 2 else ''
        if segs[-1] == 'ip' or (segs[-1] in ('data', 'value')
                                and (head == 'ip' or head.endswith('_ip'))):
            return 'current'
    return 'other'


# ---------------------------------------------------------------------------
# the segmentation: the plateaus of every signal, cut into one timeline
# ---------------------------------------------------------------------------

def segment_phases(signals, disruption_time=None,
                   power_on=None,
                   flat_top_fraction=0.8,
                   disruption_floor=0.2,
                   step_fraction=0.25,
                   error_plateau=0.05,
                   min_plateau=None, dist_plateau=None):
    """Cut a shot into its physical phases, from the plateaus of its signals.

    `signals` is a list of `{name, t, v}` -- the series the caller read off
    the case, each on its own clock. The shot's window is the overlap of the
    signals' times; every signal's plateaus are found on that window, and the
    shot is cut at every plateau's edges into elementary intervals. Each
    interval is labelled for the phase(s) it holds, from the states of the
    signals on it:

    * `ramp_up` -- the current rising into a plateau;
    * `flat_top` -- the current on a plateau at or above
      `flat_top_fraction` of its amplitude;
    * `current_down` -- the current falling out of a plateau;
    * `disruption` -- the current at or below `disruption_floor` of its
      amplitude, or the interval holding `disruption_time`;
    * `aux_heating:<name>` -- an auxiliary source on a plateau at or above
      `power_on` (left out, a tenth of its amplitude -- its off level is
      near zero, so a held non-zero is on);
    * `transition` -- a signal stepping by more than `step_fraction` of its
      amplitude across an interval too short to be any signal's plateau: the
      L-H / H-L kind, read off whichever signal carries the jump.

    A series that is flat, or too short to hold a plateau, is refused by name
    and the whole ask is refused -- a phase cut that ignored a signal the
    caller named would be a cut the caller did not ask for. The answer is the
    `segments` in time order (each `t0`, `t1`, `labels`, and the `states` of
    every signal on it), the per-signal `plateaus`, and the `window`.
    """
    if not isinstance(signals, (list, tuple)) or not signals:
        raise ValueError('`signals` is the list of {name, t, v} the shot is '
                         'cut on, and none was given.')
    reads = []
    for sig in signals:
        if not isinstance(sig, dict) or 'name' not in sig:
            raise ValueError('each signal is {name, t, v}; %r is not one.'
                             % (sig,))
        name = str(sig['name'])
        t = np.asarray(sig.get('t'), dtype=float).reshape(-1)
        v = np.asarray(sig.get('v'), dtype=float).reshape(-1)
        m = np.isfinite(t) & np.isfinite(v)
        if m.size != t.size:
            t, v = t[m], v[m]
        reads.append({'name': name, 't': t, 'v': v, 'role': _roleOf(name)})

    # the shot's window: the overlap of the signals' times, where they all
    # hold values to cut on
    t_start = max(float(r['t'][0]) for r in reads if r['t'].size)
    t_end = min(float(r['t'][-1]) for r in reads if r['t'].size)
    if not (t_end > t_start):
        raise ValueError('the signals hold no common time window to cut the '
                         'shot on (earliest start %g s, latest end %g s).'
                         % (t_start, t_end))

    def in_window(r):
        m = (r['t'] >= t_start) & (r['t'] <= t_end)
        return r['t'][m], r['v'][m]

    per_signal = []
    all_edges = {t_start, t_end}
    for r in reads:
        tw, vw = in_window(r)
        if tw.size < 3:
            raise ValueError('the signal %s holds %d sample(s) on the shot '
                             'window (%g to %g s): too few to cut a phase '
                             'on.' % (r['name'], tw.size, t_start, t_end))
        plateaus = find_plateaus(tw, vw,
                                 error_plateau=error_plateau,
                                 min_plateau=min_plateau,
                                 dist_plateau=dist_plateau)
        for p in plateaus:
            all_edges.add(p['t0'])
            all_edges.add(p['t1'])
        per_signal.append({'name': r['name'], 'role': r['role'],
                           't': tw, 'v': vw, 'plateaus': plateaus})

    edges = sorted(all_edges)
    # the current's amplitude, for the flat-top / disruption floors
    current = next((s for s in per_signal if s['role'] == 'current'), None)
    if current is not None:
        cur_amp = _amplitude(current['v'])
        flat_top_level = flat_top_fraction * cur_amp
        disruption_level = disruption_floor * cur_amp
    else:
        flat_top_level = None
        disruption_level = None

    def plateauAt(sig, c):
        for p in sig['plateaus']:
            if p['t0'] <= c <= p['t1']:
                return p
        return None

    def valueAt(sig, c):
        t, v = sig['t'], sig['v']
        i = int(np.searchsorted(t, c, side='right')) - 1
        i = min(max(i, 0), v.size - 1)
        return float(v[i])

    segments = []
    for a, b in zip(edges[:-1], edges[1:]):
        if b - a <= 0:
            continue
        c = 0.5 * (a + b)
        states = {}
        labels = []
        for sig in per_signal:
            p = plateauAt(sig, c)
            val = valueAt(sig, c)
            role = sig['role']
            if p is not None:
                state = 'plateau'
            else:
                # rising or falling: the levels the interval's two edges
                # hold -- the level at the start edge, the level at the end
                # edge -- not a sample in the middle of the fall, which is
                # where the level is a question, not an answer. A current is
                # read on its magnitude: a WEST ramp-up runs 0 to -500 kA,
                # a signed value falling while the discharge builds, so the
                # direction is the magnitude's, not the sign's.
                v0 = valueAt(sig, a)
                v1 = valueAt(sig, b)
                if role == 'current':
                    state = 'rising' if abs(v1) > abs(v0) else 'falling'
                else:
                    state = 'rising' if v1 > v0 else 'falling'
            states[sig['name']] = {'state': state, 'value': val,
                                   'plateau': (p['value'] if p else None)}
            if role == 'current' and flat_top_level is not None:
                if p is not None:
                    # on a held value: which one, by the current's amplitude
                    lv = abs(p['value'])
                    if lv >= flat_top_level:
                        labels.append('flat_top')
                    elif lv <= disruption_level:
                        labels.append('current_off')
                    else:
                        labels.append('current_plateau')
                else:
                    # a transition: read the two edge levels on the
                    # current's magnitude. A sliver that sits on one
                    # plateau's edge has its ends at the same level and
                    # takes that level, not a direction; the build-up is a
                    # rise in magnitude, the shutdown a fall, and a fall
                    # from the flat-top to the floor in one step is the
                    # disruption.
                    va = valueAt(sig, a)
                    vb = valueAt(sig, b)
                    if abs(vb - va) <= 0.05 * cur_amp:
                        lv = 0.5 * (abs(va) + abs(vb))
                        if lv >= flat_top_level:
                            labels.append('flat_top')
                        elif lv <= disruption_level:
                            labels.append('current_off')
                        else:
                            labels.append('current_plateau')
                    elif abs(vb) > abs(va):
                        labels.append('ramp_up')
                    elif abs(va) >= flat_top_level and \
                            abs(vb) <= disruption_level:
                        labels.append('disruption')
                    else:
                        labels.append('current_down')
            elif role in ('aux_lh', 'aux_icrh'):
                on = power_on
                if on is None:
                    amp = _amplitude(sig['v']) if sig['v'].size else 0.0
                    on = 0.1 * amp
                if p is not None and abs(p['value']) >= on:
                    labels.append('aux_heating:%s' % sig['name'])
                elif p is not None:
                    labels.append('aux_off:%s' % sig['name'])
            elif role == 'mhd':
                if p is not None:
                    labels.append('mhd_plateau')
        # a transition: a signal stepping a large share of its amplitude
        # across an interval it does not hold as a plateau. It is checked
        # per signal, not only when the interval is labelled at all: the
        # auxiliary source ramping inside the current's flat-top is a
        # transition of the source, and the interval is both -- the
        # physicist works on the flat-top with the source coming on.
        for sig in per_signal:
            amp = _amplitude(sig['v']) if sig['v'].size else 0.0
            if amp <= 0:
                continue
            v0 = valueAt(sig, a)
            v1 = valueAt(sig, b)
            vc = valueAt(sig, c)
            # the step across the interval, and the excursion the interval
            # holds in its middle (a spike the signal makes and takes back
            # moves neither edge, and the edges would not say it was there)
            moved = max(abs(v1 - v0), abs(v0 - vc), abs(v1 - vc))
            if moved >= step_fraction * amp and plateauAt(sig, c) is None:
                labels.append('transition:%s' % sig['name'])
                break
        # the shot's own disruption instant, named, cuts its interval
        if disruption_time is not None and a <= float(disruption_time) <= b:
            if 'disruption' not in labels:
                labels.append('disruption')
        segments.append({'t0': float(a), 't1': float(b),
                         'duration': float(b - a),
                         'labels': sorted(set(labels)),
                         'states': states})

    # a sliver is a transition the signals make in a blink: two of their
    # plateau edges a hair apart. It is not a phase a physicist works on, so
    # it goes into the neighbour that holds it, the one before when there is
    # one, the one after at the head of the shot.
    floor = max(_DEFAULT_MIN_FRACTION, 0.005) * (t_end - t_start)
    merged = []
    for seg in segments:
        if merged and seg['duration'] < floor:
            prev = merged[-1]
            prev['t1'] = seg['t1']
            prev['duration'] = seg['t1'] - prev['t0']
            prev['labels'] = sorted(set(prev['labels']) | set(seg['labels']))
            prev['states'].update(seg['states'])
            continue
        merged.append(dict(seg))
    # a sliver at the head goes into the first real segment instead
    if len(merged) > 1 and merged[0]['duration'] < floor:
        head, first = merged[0], merged[1]
        first['t0'] = head['t0']
        first['duration'] = first['t1'] - first['t0']
        first['labels'] = sorted(set(first['labels']) | set(head['labels']))
        for name, st in head['states'].items():
            first['states'].setdefault(name, st)
        merged = [first] + merged[2:]

    return {
        'window': [t_start, t_end],
        'segments': merged,
        'signals': [{'name': s['name'], 'role': s['role'],
                     'plateaus': s['plateaus']} for s in per_signal],
    }
