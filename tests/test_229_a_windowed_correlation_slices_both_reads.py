# Copyright holders: Commissariat à l'Energie Atomique et aux Energies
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
"""The window the caller names slices both reads before the lag is read.

The 65930 field report: « calcule la correlation des 30 premières sondes de
champ poloidales avec Ip entre t=35 et t=40s ». `correlate` took no window
then -- thirty calls refused on `t_end`, then the pair routed through
`align`, which resamples. The window is `correlate`'s own now: both reads
are sliced to it, without resampling -- the pair still has to share its
clock, which is what `align` is for when it does not -- and the window
rides in the cache key, so two windows are two entries.

What is pinned: the slice (the lag of the window is the lag of the pair,
and the log names the window), the key (a hit reads nothing), the refusals
(a window holding fewer than two points names the span it asked of -- the
refusal is also what names a window on an axis that is not a clock), and
the row (the member takes the two words, `align` keeps them too).
"""

import numpy as np
import pytest

# core first, then the mixins: the entry point decides which half finds the
# name it needs defined (the pattern test_209 and test_226 set)
import imasviz.VizAgent.core  # noqa: F401
from imasviz.VizAgent.core_analysis import AnalysisOps
from imasviz.VizAgent.core_cache import CacheOps
from imasviz.VizAgent.data_cache import CACHE_HOME_ENV
from imasviz.VizAgent.tools import unknownParameters

URI_A = 'imas:hdf5?path=/data/west/3/65930/0'
PATH_A = 'magnetics.b_field_pol_probe[0].data'
PATH_B = 'summary.global_quantities.ip'


def _curves():
    """Two leaves on one clock -- [30, 44.99] s, one step per 1/100 s --
    and a two-sample (0.02 s) lag of the second against the first, so the
    lag a window answers is an integer number of samples on the grid."""
    t = 30.0 + 0.01 * np.arange(1500)
    return {PATH_A: (t, np.sin(2.0 * np.pi * 5.0 * t)),
            PATH_B: (t, np.sin(2.0 * np.pi * 5.0 * (t - 0.02)))}


class FakeCore(CacheOps, AnalysisOps):
    """The two mixins on a stand-in: every read is counted and answered
    from the synthetic curves, the log lines are recorded, and no case,
    window or session is needed to ask the gestures anything (the pattern
    test_226 sets)."""

    def __init__(self):
        self.curves = _curves()
        self.reads = []
        self.lines = []

    def _logFor(self, cases, line):
        self.lines.append(line)

    def _readSignalForEvents(self, uri, path, along, indices):
        self.reads.append(path)
        x, y = self.curves[path]
        return list(x), list(y)


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return FakeCore()


def test_the_window_slices_both_reads(core):
    """The ask the 65930 session made, on one pair: the lag answered is
    the one of the window -- two samples, 0.02 s -- and the log names the
    window it read."""
    answer = core.cross_correlation(URI_A, PATH_A, PATH_B,
                                    t_start=35.0, t_end=40.0)
    assert core.reads == [PATH_A, PATH_B]
    assert abs(answer['lag_time'] - 0.02) < 0.005
    assert answer['cache_key']
    assert any('over the window [35.0, 40.0] s' in line
               for line in core.lines)


def test_the_window_separates_two_asks(core):
    """The window rides in the key: the whole shot's correlation is not
    the window's -- two entries, two reads -- and both are hits after."""
    whole = core.cross_correlation(URI_A, PATH_A, PATH_B)
    windowed = core.cross_correlation(URI_A, PATH_A, PATH_B,
                                      t_start=35.0, t_end=40.0)
    assert len(core.reads) == 4
    assert whole['cache_key'] != windowed['cache_key']
    assert core.cache_list(operation='correlation')['count'] == 2

    core.cross_correlation(URI_A, PATH_A, PATH_B)
    core.cross_correlation(URI_A, PATH_A, PATH_B, t_start=35.0, t_end=40.0)
    assert len(core.reads) == 4, 'both asks are held, both are hits'


def test_a_window_past_the_span_is_refused_by_name(core):
    """A window on an axis that is not a clock -- or past the span the
    series holds -- answers the empty slice this refusal names: the span,
    and the count, so the ask can be answered with the axis it means."""
    with pytest.raises(ValueError) as refused:
        core.cross_correlation(URI_A, PATH_A, PATH_B,
                               t_start=50.0, t_end=60.0)
    message = str(refused.value)
    assert 'holds 0 point(s)' in message
    assert 'spans [30, 44.99]' in message


def test_a_window_of_one_point_is_refused(core):
    """A lag is read off at least two points: one point in the window is
    the same refusal, naming the count."""
    with pytest.raises(ValueError) as refused:
        core.cross_correlation(URI_A, PATH_A, PATH_B,
                               t_start=35.0, t_end=35.005)
    assert 'holds 1 point(s)' in str(refused.value)


def test_the_row_takes_the_window_and_align_keeps_it():
    """The member row decides what the call takes: `correlate` answers the
    two words now -- the refusal the session met is gone -- and `align`
    keeps them beside its own (its grid's step and filter stay strangers
    to `correlate`)."""
    assert unknownParameters(
        'cross_correlation',
        {'uri': 'u', 'path': 'p', 'path_b': 'q',
         't_start': 35.0, 't_end': 40.0}) == []
    assert unknownParameters(
        'align_signals',
        {'uri': 'u', 'path': 'p', 'path_b': 'q',
         't_start': 35.0, 't_end': 40.0, 'dt_ms': 1.0}) == []
    assert unknownParameters(
        'cross_correlation',
        {'uri': 'u', 'path': 'p', 'path_b': 'q', 'dt_ms': 1.0}) == \
        ['dt_ms']