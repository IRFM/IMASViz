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

"""The pure layer that cuts a shot into its physical phases.

No IMAS, no Qt: a synthetic signal is all this layer wants, so the rules a
caller is offered against are pinned without a case and without a figure.
The core will ask it through the one read ``get_signal`` already gives
(``find_plasma_phases``), so what is cut and what a figure of the same
leaf draws are the same read: this tests only the reading, not the wiring.

* **the plateaus** -- the held values of a series, read in time (a level is
  a plateau where the signal holds it within `error_plateau` for long enough,
  even when a slow drift piles more samples against another level), in time
  order, and the refusals: a flat series, one too short, one that holds one
  value for the whole span, a time axis that does not increase;
* **the roles** -- the leaf's name is what says which phase it can carry,
  and it is read the way the case spells it (``…ip.data``, ``…ip.value``),
  not the way a person writes it; and
* **the cut** -- the shot along the plateaus' edges, each interval
  labelled: ramp_up, flat_top, current_off, current_plateau, disruption,
  aux_heating / aux_off for the source, transition for a step too short to
  be a plateau -- including the WEST current, which runs negative, so the
  direction is read on the magnitude.
"""

import numpy as np
import pytest

from imasviz.VizAnalysis import find_plateaus, segment_phases
from imasviz.VizAnalysis.phases import _roleOf

pytestmark = [pytest.mark.ui]


# ---------------------------------------------------------------------------
# the plateaus: the held values, in time order
# ---------------------------------------------------------------------------

def _two_levels():
    """One series with two held values: 0 on 0..20 and 20..100, 4 on 40..60."""
    t = np.arange(0.0, 100.0, 0.5)
    v = np.zeros(t.size)
    v[(t >= 40.0) & (t <= 60.0)] = 4.0
    return t, v


def test_a_two_level_series_answers_its_plateaus():
    t, v = _two_levels()
    plateaus = find_plateaus(t, v)
    # the 0 level is held in two separate periods with the 4 level between
    # them: two of those periods, one of the level, in time order
    assert len(plateaus) == 3
    first, middle, last = plateaus
    assert first['value'] == pytest.approx(0.0, abs=0.5)
    assert middle['value'] == pytest.approx(4.0, abs=0.5)
    assert last['value'] == pytest.approx(0.0, abs=0.5)
    assert first['t0'] == pytest.approx(0.0, abs=1.0)
    assert middle['t0'] == pytest.approx(40.0, abs=1.0)
    assert middle['t1'] == pytest.approx(60.0, abs=1.0)
    assert last['t0'] == pytest.approx(60.0, abs=1.0)
    assert first['duration'] == first['t1'] - first['t0']
    assert first['samples'] > 0


def test_a_plateau_held_at_the_value_range_edge_is_found():
    # a level exactly at the min or the max of the series (the placeholder a
    # case writes for a power that is off) sits at the edge of the density's
    # grid: it is found, not clipped by the edge. It is held in two
    # separate periods with the 8 level between them, so two of those
    # periods.
    t = np.arange(0.0, 100.0, 0.5)
    v = np.full(t.size, 4.0)
    v[(t >= 30.0) & (t <= 70.0)] = 8.0
    plateaus = find_plateaus(t, v)
    values = sorted(p['value'] for p in plateaus)
    assert len(values) == 3
    assert values[0] == pytest.approx(4.0, abs=1.0)
    assert values[1] == pytest.approx(4.0, abs=1.0)
    assert values[2] == pytest.approx(8.0, abs=1.0)
    assert any(p['value'] == pytest.approx(4.0, abs=1.0)
               and p['t0'] == pytest.approx(0.0, abs=1.0)
               for p in plateaus)


def test_a_series_below_the_kept_length_is_not_a_plateau():
    t, v = _two_levels()
    # the 4 level is held 20 s; asking 30 s of holding removes it, and
    # what is left is the two periods of the 0 level
    plateaus = find_plateaus(t, v, min_plateau=30.0)
    assert len(plateaus) == 2
    for plateau in plateaus:
        assert plateau['value'] == pytest.approx(0.0, abs=0.5)


def test_a_wobble_held_briefly_is_not_a_plateau_by_default():
    # a signal that wobbles to a low value for a few seconds and comes
    # back: the wobble is a small amplitude variation, not a steady state,
    # so the default floor (5 % of the span) does not count it -- the two
    # periods of the level it leaves are. At the old 2 % floor the wobble
    # (held longer than 2 % of this span) would have been a plateau, which
    # is the 1-2 s blip the reader does not want.
    t = np.arange(0.0, 100.0, 0.25)
    v = np.full(t.size, 1.0)
    v[(t >= 48.0) & (t <= 51.0)] = 0.5
    plateaus = find_plateaus(t, v)
    for plateau in plateaus:
        assert plateau['value'] == pytest.approx(1.0, abs=0.05)
    assert len(plateaus) == 2


def test_a_short_plateau_in_a_short_shot_still_counts_by_default():
    # the flip side of the wobble: a plateau held 2 s in a short shot is
    # a real steady state, and the default floor is a fraction of the span,
    # so it stays -- it is only the wobble in a long shot that drops.
    t = np.arange(0.0, 20.0, 0.25)
    v = np.zeros(t.size)
    v[(t >= 3.0) & (t <= 5.0)] = 1.0
    plateaus = find_plateaus(t, v)
    assert any(plateau['value'] == pytest.approx(1.0, abs=0.05)
               for plateau in plateaus)


def test_a_level_held_longest_is_a_plateau_even_out_weighted_by_a_drift():
    # the 65782 shape: a level held for a long stretch early, then a slow
    # drift that piles more samples against a neighbouring level. The held
    # level is the steady state, so it is a plateau -- not lost to the
    # drift's middle, which is where a density over the values would look
    # for it. This is the read in time, not in the count of values at each
    # level.
    t = np.arange(0.0, 100.0, 0.05)
    v = np.empty(t.size)
    v[t < 10.0] = 0.0                       # off
    v[(t >= 10.0) & (t < 30.0)] = 2.0       # the held level
    v[t >= 30.0] = 2.0 + 0.6 * (t[t >= 30.0] - 30.0) / 70.0  # the drift
    plateaus = find_plateaus(t, v)
    # the held 2.0 level is one of the plateaus, starting near where it is
    # held -- even though the drift holds more samples than it does
    assert any(p['value'] == pytest.approx(2.0, abs=0.1)
               and p['t0'] == pytest.approx(10.0, abs=2.0)
               for p in plateaus)


# ---------------------------------------------------------------------------
# the refusals: never silent, each naming what it tried
# ---------------------------------------------------------------------------

def test_a_flat_series_is_refused_by_name():
    t = np.arange(0.0, 10.0, 0.5)
    with pytest.raises(ValueError, match='flat'):
        find_plateaus(t, np.zeros(t.size))


def test_a_series_too_short_is_refused_by_name():
    with pytest.raises(ValueError, match='least three'):
        find_plateaus([0.0, 1.0], [1.0, 2.0])


def test_axes_of_different_length_are_refused_by_name():
    with pytest.raises(ValueError, match='sample'):
        find_plateaus([0.0, 1.0, 2.0, 3.0], [1.0, 2.0, 3.0])


def test_a_time_axis_that_does_not_increase_is_refused_by_name():
    with pytest.raises(ValueError, match='strictly increasing'):
        find_plateaus([0.0, 2.0, 2.0, 4.0], [1.0, 2.0, 2.0, 1.0])


def test_error_plateau_outside_its_domain_is_refused_by_name():
    t, v = _two_levels()
    with pytest.raises(ValueError, match='error_plateau'):
        find_plateaus(t, v, error_plateau=0.0)


def test_min_plateau_of_the_whole_shot_is_refused_by_name():
    t, v = _two_levels()
    with pytest.raises(ValueError, match='min_plateau'):
        find_plateaus(t, v, min_plateau=200.0)


# ---------------------------------------------------------------------------
# the roles: read the way the case spells the leaf
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('spelling, role', [
    ('magnetics.method[0].ip.data', 'current'),
    ('summary.global_quantities.ip.value', 'current'),
    ('P_LH', 'aux_lh'),
    ('lh_antennas.antenna[0].power_forward.data', 'aux_lh'),
    ('ic_antennas.antenna[0].module[0].power_forward.data', 'aux_icrh'),
    ('equilibrium.time_slice[0].global_quantities.w_mhd.data', 'mhd'),
    ('equilibrium.time_slice[0].global_quantities.h_98.value', 'other'),
    ('magnetics.flux_loop[3].flux.data', 'other'),
])
def test_the_leafs_name_says_the_role(spelling, role):
    assert _roleOf(spelling) == role


# ---------------------------------------------------------------------------
# the cut: the shot along the plateaus' edges
# ---------------------------------------------------------------------------

def _syntheticShot():
    """I_p: off on 0..10, ramp 10..20, flat-top 20..80, down 80..81, off;
    P_LH: off on 0..30 and 50..100, on at 4 on 30..50."""
    t = np.arange(0.0, 100.0, 0.25)
    ip = np.zeros(t.size)
    ip[(t >= 10.0) & (t < 20.0)] = \
        (t[(t >= 10.0) & (t < 20.0)] - 10.0) / 10.0
    ip[(t >= 20.0) & (t <= 80.0)] = 1.0
    ip[(t > 80.0) & (t < 81.0)] = 1.0 - (t[(t > 80.0) & (t < 81.0)] - 80.0)
    lh = np.zeros(t.size)
    lh[(t >= 30.0) & (t <= 31.0)] = 4.0 * (t[(t >= 30.0) & (t <= 31.0)]
                                          - 30.0)
    lh[(t > 31.0) & (t < 49.0)] = 4.0
    lh[(t >= 49.0) & (t <= 50.0)] = 4.0 * (50.0 - t[(t >= 49.0) & (t <= 50.0)])
    return [{'name': 'summary.global_quantities.ip.value', 't': t, 'v': ip},
            {'name': 'lh_antennas.antenna[0].power_forward.data',
             't': t, 'v': lh}]


def _segmentAt(block, t):
    for s in block['segments']:
        if s['t0'] <= t <= s['t1']:
            return s
    raise AssertionError('no segment holds %g' % t)


def test_the_cut_labels_every_phase_of_the_shot():
    block = segment_phases(_syntheticShot())
    # the window is the samples' span: from the first sample to the last
    assert block['window'] == [pytest.approx(0.0),
                               pytest.approx(99.75, abs=0.5)]

    assert 'current_off' in _segmentAt(block, 5)['labels']
    assert 'ramp_up' in _segmentAt(block, 15)['labels']
    # the flat-top with the auxiliary source on, named for the source
    at_40 = _segmentAt(block, 40)['labels']
    assert 'flat_top' in at_40
    assert any(l.startswith('aux_heating:') for l in at_40)
    # and off again on either side of it
    assert any(l.startswith('aux_off:') for l in
               _segmentAt(block, 25)['labels'])
    assert any(l.startswith('aux_off:') for l in
               _segmentAt(block, 60)['labels'])
    # the fall from the flat-top to the floor ends the flat-top segment,
    # and the shot's tail is off
    assert 'disruption' in _segmentAt(block, 80.5)['labels']
    assert 'current_off' in _segmentAt(block, 90)['labels']
    # every signal is read on every interval it spans
    for s in block['segments']:
        assert 'summary.global_quantities.ip.value' in s['states']
        assert 'lh_antennas.antenna[0].power_forward.data' in s['states']


def test_the_plateaus_of_every_signal_are_in_the_answer():
    block = segment_phases(_syntheticShot())
    by_name = {s['name']: s for s in block['signals']}
    ip = by_name['summary.global_quantities.ip.value']
    assert ip['role'] == 'current'
    values = sorted(p['value'] for p in ip['plateaus'])
    assert values[0] == pytest.approx(0.0, abs=0.2)
    assert values[-1] == pytest.approx(1.0, abs=0.2)
    lh = by_name['lh_antennas.antenna[0].power_forward.data']
    assert lh['role'] == 'aux_lh'
    assert any(p['value'] == pytest.approx(4.0, abs=0.5)
               for p in lh['plateaus'])


def test_a_west_current_running_negative_is_cut_by_magnitude():
    # 0 to -1 and back: the value falls while the discharge builds, so the
    # direction must be read on the magnitude, not the sign
    t = np.arange(0.0, 100.0, 0.25)
    ip = np.zeros(t.size)
    ip[(t >= 10.0) & (t < 20.0)] = \
        -(t[(t >= 10.0) & (t < 20.0)] - 10.0) / 10.0
    ip[(t >= 20.0) & (t <= 80.0)] = -1.0
    ip[(t > 80.0) & (t <= 81.0)] = \
        -1.0 + (t[(t > 80.0) & (t <= 81.0)] - 80.0)
    block = segment_phases([{'name': 'I_p', 't': t, 'v': ip}])
    labels = [l for s in block['segments'] for l in s['labels']]
    assert 'ramp_up' in labels
    assert 'flat_top' in labels
    assert 'disruption' in labels
    # and the level is read by the value's magnitude: -1 is the flat-top
    assert any(p['value'] == pytest.approx(-1.0, abs=0.2)
               for p in block['signals'][0]['plateaus'])


def test_the_named_disruption_instant_labels_its_interval():
    t = np.arange(0.0, 100.0, 0.25)
    ip = np.zeros(t.size)
    ip[(t >= 20.0)] = 1.0
    block = segment_phases([{'name': 'summary.global_quantities.ip.value',
                             't': t, 'v': ip}],
                           disruption_time=60.0)
    assert 'disruption' in _segmentAt(block, 60)['labels']


def test_an_interval_no_plateau_covers_is_a_transition_when_it_steps():
    # a signal that leaves its held level for a step too short to be a
    # plateau is a transition: named for the signal that carries it, on
    # the interval the step leaves behind
    t = np.arange(0.0, 100.0, 0.25)
    h98 = np.full(t.size, 0.5)
    h98[(t >= 48.5) & (t <= 49.25)] = 1.0
    # the excursion is held one second: below the default floor, so it is
    # the step the cut is made of, not a plateau
    block = segment_phases([{'name': 'h_98', 't': t, 'v': h98}])
    labels = [l for s in block['segments'] for l in s['labels']]
    assert any(l.startswith('transition:') for l in labels)


# ---------------------------------------------------------------------------
# the cut's own refusals: a cut the caller did not ask for is refused
# ---------------------------------------------------------------------------

def test_no_signals_is_refused_by_name():
    with pytest.raises(ValueError, match='signals'):
        segment_phases([])


def test_a_signal_entry_without_a_name_is_refused_by_name():
    t = np.arange(0.0, 10.0, 0.5)
    with pytest.raises(ValueError, match='name'):
        segment_phases([{'t': t, 'v': t}])


def test_signals_with_no_common_window_are_refused_by_name():
    t1 = np.arange(0.0, 10.0, 0.5)
    t2 = np.arange(20.0, 30.0, 0.5)
    with pytest.raises(ValueError, match='common time window'):
        segment_phases([{'name': 'a', 't': t1, 'v': t1},
                        {'name': 'b', 't': t2, 'v': t2}])


def test_a_signal_with_no_plateau_is_refused_by_name():
    # `a` holds one value for all its samples: a level the signal never
    # leaves has no transition either side, so no plateau to cut on -- the
    # whole ask dies on it, by name. A cut that ignored it would be a cut
    # the caller did not ask for
    t1 = np.arange(0.0, 100.0, 0.5)
    v1 = np.full(t1.size, 2.0)
    # `b` holds two: with `a` out of the ask the cut would have something
    # to cut on, which is why the refusal must name `a`
    t2 = [0.0, 10.0, 20.0]
    v2 = [1.0, 2.0, 1.0]
    with pytest.raises(ValueError, match='no plateau'):
        segment_phases([{'name': 'a', 't': t1, 'v': v1},
                        {'name': 'b', 't': t2, 'v': v2}])
