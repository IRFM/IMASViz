# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The coupling reads report their progress, on one scale, and stop where a
refusal stands.

Chantier progression temps réel, phase 2. The three reads of
`VizAnalysis.coupling` and the `windowed_coupling` gesture take an optional
`progress(percent, message, partial_data=None)` callback: the stages of the
read on their share, the loops that carry a long shot every tenth of the way
through them, the gesture's own reads and guard mapped so the whole call
moves on one scale and never backwards.

What is pinned: the reports (ints 0..100, non-decreasing, ending at 100,
every message a sentence), the refusal (the reports stop where the raise
stands -- a surface must not be told a read finished when it did not), the
leave-out (no callback, same answer), and at the gesture level the cache
hit (the reports say so and still end at 100). The pure layer needs no Qt
and no case; the gesture runs on the FakeCore the test_229 pattern builds.
"""

import numpy as np
import pytest

# core first, then the mixins: the entry point decides which half finds the
# name it needs defined (the pattern test_209 and test_226 set)
import imasviz.VizAgent.core  # noqa: F401
from imasviz.VizAgent.core_analysis import AnalysisOps
from imasviz.VizAgent.core_cache import CacheOps
from imasviz.VizAgent.data_cache import CACHE_HOME_ENV
from imasviz.VizAnalysis.coupling import (
    rolling_correlation, wavelet_coherence, windowed_lag)

URI_A = 'imas:hdf5?path=/data/west/3/65930/0'
PATH_A = 'magnetics.b_field_pol_probe[0].data'
PATH_B = 'summary.global_quantities.ip'


class Recorder:
    """The callback a read reports to, and what it heard."""

    def __init__(self):
        self.reports = []

    def __call__(self, percent, message, partial_data=None):
        self.reports.append((percent, message, partial_data))

    def percents(self):
        return [percent for percent, _message, _data in self.reports]

    def messages(self):
        return [message for _percent, message, _data in self.reports]


def _pair(n=800):
    """Two leaves on one clock -- [30, 37.99] s, one step per 1/100 s --
    and a two-sample (0.02 s) lag of the second against the first."""
    t = 30.0 + 0.01 * np.arange(n)
    a = np.sin(2.0 * np.pi * 5.0 * t)
    b = np.sin(2.0 * np.pi * 5.0 * (t - 0.02))
    return t, a, b


def _assert_well_spoken(rec):
    """The contract of the reports, whichever read said them."""
    percents = rec.percents()
    assert percents, 'a read with a callback said nothing at all'
    assert all(isinstance(p, int) and 0 <= p <= 100 for p in percents)
    assert all(later >= earlier
               for earlier, later in zip(percents, percents[1:])), \
        'the reports went backwards: %s' % (percents,)
    assert percents[0] <= 10
    assert percents[-1] == 100
    for message in rec.messages():
        assert isinstance(message, str) and message.strip()


# ---------------------------------------------------------------- the pure reads


def test_the_rolling_read_reports_its_stages():
    t, a, b = _pair()
    rec = Recorder()
    answer = rolling_correlation(t, a, b, 80.0, progress=rec)
    _assert_well_spoken(rec)
    assert 'valid_fraction' in answer


def test_the_lag_read_reports_its_stages():
    t, a, b = _pair()
    rec = Recorder()
    answer = windowed_lag(t, a, b, 80.0, progress=rec)
    _assert_well_spoken(rec)
    assert 'median_lag' in answer


def test_the_coherence_read_reports_its_stages():
    t, a, b = _pair()
    rec = Recorder()
    answer = wavelet_coherence(t, a, b, 80.0, progress=rec)
    _assert_well_spoken(rec)
    assert 'peak' in answer


def test_a_refusal_stops_the_reports_where_it_stands():
    """A pair the read refuses: the one report said before the raise is all
    a surface gets -- it must not be told the read went on, or finished."""
    t, a, _b = _pair()
    rec = Recorder()
    with pytest.raises(ValueError):
        rolling_correlation(t, a, a[:-10], 80.0, progress=rec)
    assert len(rec.reports) == 1
    assert rec.percents() == [5]
    assert rec.messages()[0]


def test_left_out_nothing_is_said_and_the_answer_is_the_same():
    t, a, b = _pair()
    plain = rolling_correlation(t, a, b, 80.0)
    rec = Recorder()
    watched = rolling_correlation(t, a, b, 80.0, progress=rec)
    assert plain.keys() == watched.keys()
    assert plain['valid_fraction'] == watched['valid_fraction']
    assert plain['max'] == watched['max']
    assert rec.reports  # and the watched one did speak


# ---------------------------------------------------------------- the gesture


def _curves():
    t, a, b = _pair()
    return {PATH_A: (t, a), PATH_B: (t, b)}


class FakeCore(CacheOps, AnalysisOps):
    """The two mixins on a stand-in: every read is counted and answered
    from the synthetic curves, the log lines are recorded, and no case,
    window or session is needed to ask the gestures anything (the pattern
    test_226 sets). The coherence picture is a stub: it answers None, so
    the gesture draws no window and the test needs no Qt."""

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

    def _drawCouplingFigure(self, uri, block, path, path_b, figure_key):
        return None


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return FakeCore()


def test_the_gesture_moves_on_one_scale(core):
    """The whole call -- reads, guard, computation, the answer -- on one
    scale that never goes backwards, ending at 100."""
    rec = Recorder()
    answer = core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                                    progress=rec)
    _assert_well_spoken(rec)
    assert 'valid_fraction' in answer
    assert core.reads == [PATH_A, PATH_B]
    messages = ' '.join(rec.messages())
    assert 'reading' in messages
    assert PATH_B in messages


def test_the_gesture_reports_the_lag_and_the_coherence_methods(core):
    for method in ('lag', 'coherence'):
        rec = Recorder()
        answer = core.windowed_coupling(URI_A, PATH_A, PATH_B,
                                        method=method, progress=rec)
        _assert_well_spoken(rec)
        assert answer['method'] == method


def test_the_gesture_reports_a_cache_hit(core):
    """The second ask reads nothing: the reports say the block is served
    from the cache, skip the computation, and still end at 100."""
    core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling')
    reads_after_first = len(core.reads)
    rec = Recorder()
    core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                           progress=rec)
    assert len(core.reads) == reads_after_first
    _assert_well_spoken(rec)
    assert any('cache' in message for message in rec.messages())


def test_the_gesture_refusal_stops_the_reports(core):
    """Two clocks: the guard refuses, and the reports stop where it stands
    -- no 100, no 'ready'."""
    t, a, _b = _pair()
    other = 30.0 + 0.02 * np.arange(400)
    core.curves[PATH_B] = (other, np.sin(2.0 * np.pi * 5.0 * other))
    rec = Recorder()
    with pytest.raises(ValueError):
        core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                               progress=rec)
    assert rec.reports
    assert 100 not in rec.percents()
    assert not any('ready' in message for message in rec.messages())