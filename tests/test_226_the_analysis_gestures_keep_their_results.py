# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The analysis gestures keep their results, and the second ask is a read.

What is pinned here is the wiring of the store into the computing gestures --
`spectrum`, `cross_correlation`, `align_signals`, `detect_events`,
`windowed_coupling`, `greenwald`, the campaign trend -- on a stand-in whose
reads answer synthetic curves and are counted:

* a computation reads the case once; the ask of it again reads nothing and
  answers the same numbers, the log naming that it came from the cache;
* what changes the answer changes the key: another number of peaks, another
  band, another window, another order of the two signals, another threshold
  -- each is another entry and another read, and the first ask is never
  answered by the second's parameters;
* the marks a figure asked for are replayed on a hit, because the window is
  part of what the ask answered;
* a refusal is made before the cache is asked: a half-named band leaves no
  entry and no read;
* and without the store the gestures run exactly as they did before it
  existed -- every ask reads, every ask computes.
"""

import sys

import numpy as np
import pytest

# core first, then core_analysis: the two import each other, and the
# entry point decides which half finds the name it needs defined (the
# pattern test_209 sets)
import imasviz.VizAgent.core  # noqa: F401
from imasviz.VizAgent.core_analysis import AnalysisOps
from imasviz.VizAgent.core_cache import CacheOps
from imasviz.VizAgent.data_cache import CACHE_HOME_ENV

URI_A = 'imas:hdf5?path=/data/west/3/54924/0'
URI_B = 'imas:hdf5?path=/data/west/3/54925/0'

PATH_A = 'magnetics.a'
PATH_B = 'magnetics.b'
PATH_C = 'magnetics.c'
PATH_NE = 'core.ne'
PATH_IP = 'core.ip'
PATH_AREA = 'core.area'


def _curves():
    """Synthetic curves the pure analysis layer computes on: a 50 Hz sine
    and a lagged copy of it on one clock, a 10 Hz sine on a slower one, and
    the three leaves a Greenwald fraction is read off."""
    x = np.linspace(0.0, 1.0, 1000)
    xc = np.linspace(0.0, 1.0, 500)
    xg = np.linspace(0.0, 1.0, 800)
    return {
        PATH_A: (x, np.sin(2.0 * np.pi * 50.0 * x)),
        PATH_B: (x, np.sin(2.0 * np.pi * 50.0 * (x - 0.02))),
        PATH_C: (xc, np.sin(2.0 * np.pi * 10.0 * xc)),
        PATH_NE: (xg, 1.0e19 * (1.0 + 0.1 * xg)),
        PATH_IP: (xg, np.linspace(0.5, 2.0, 800)),
        PATH_AREA: (xg, np.linspace(5.0, 20.0, 800)),
    }


class FakeCore(CacheOps, AnalysisOps):
    """The two mixins on a stand-in: every read is counted and answered
    from the synthetic curves, the log lines are recorded, and no case,
    window or session is needed to ask the gestures anything.

    `AnalysisOps._readCurveSignal` delegates to `_readSignalForEvents`, so
    the one override counts every curve read of every gesture; the campaign
    reads through `get_signal`, counted separately, and the event marks are
    replayed through the two stubs -- what is pinned is that the replay
    happens on a hit, not the marks themselves.
    """

    def __init__(self, curves):
        self.curves = curves
        self.shot_curves = {}
        self.reads = []
        self.shot_reads = []
        self.marker_calls = []
        self.lines = []

    def _logFor(self, cases, line):
        self.lines.append(line)

    def _readSignalForEvents(self, uri, path, along, indices):
        self.reads.append(path)
        x, y = self.curves[path]
        return list(x), list(y)

    def get_signal(self, uri, path, along=None, indices=None):
        self.shot_reads.append((uri, path))
        y = self.shot_curves[uri]
        return {'kind': 'curve',
                'x': [float(i) for i in range(len(y))],
                'y': list(y)}

    def _windowForKey(self, figure_key):
        return ('record', figure_key)

    def _addEventMarkers(self, frame, figure_key, block):
        self.marker_calls.append((figure_key, block['count']))
        return 7


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return FakeCore(_curves())


def test_spectrum_computes_once_and_is_read_back(core):
    first = core.spectrum(URI_A, PATH_A)
    assert core.reads == [PATH_A]
    assert abs(first['dominant']['frequency'] - 50.0) < 2.0

    second = core.spectrum(URI_A, PATH_A)
    assert core.reads == [PATH_A], 'a hit reads nothing'
    assert second == first
    assert any('served from the cache' in line for line in core.lines)

    listing = core.cache_list(operation='spectrum')
    assert listing['count'] == 1
    assert listing['entries'][0]['operation'] == 'spectrum'
    assert listing['entries'][0]['signals'] == [PATH_A]


def test_the_key_separates_what_changes_the_answer(core):
    """Another number of peaks, another band: another entry, another read --
    and the first ask is answered by its own parameters, not by the last
    computation's."""
    core.spectrum(URI_A, PATH_A, n_peaks=3)
    core.spectrum(URI_A, PATH_A, n_peaks=7)
    assert len(core.reads) == 2
    assert core.cache_list(operation='spectrum')['count'] == 2

    core.spectrum(URI_A, PATH_A, n_peaks=3)
    assert len(core.reads) == 2, 'the first ask is still held'

    core.spectrum(URI_A, PATH_A, band_low=40.0, band_high=60.0)
    assert len(core.reads) == 3
    assert core.cache_list(operation='spectrum')['count'] == 3


def test_correlation_keeps_the_order_of_the_two_signals(core):
    """A correlation of A against B is not the key of the correlation of B
    against A: the two lags are opposite, and one entry would answer the
    wrong one."""
    core.cross_correlation(URI_A, PATH_A, PATH_B)
    core.cross_correlation(URI_A, PATH_B, PATH_A)
    assert len(core.reads) == 4
    assert core.cache_list(operation='correlation')['count'] == 2

    core.cross_correlation(URI_A, PATH_A, PATH_B)
    core.cross_correlation(URI_A, PATH_B, PATH_A)
    assert len(core.reads) == 4, 'both orders are held, both are hits'


def test_align_is_one_entry_per_grid(core):
    core.align_signals(URI_A, PATH_A, PATH_C)
    assert len(core.reads) == 2
    first = core.align_signals(URI_A, PATH_A, PATH_C)
    assert len(core.reads) == 2
    assert core.align_signals(URI_A, PATH_A, PATH_C) == first

    core.align_signals(URI_A, PATH_A, PATH_C, dt_ms=2.0)
    assert len(core.reads) == 4
    assert core.cache_list(operation='align')['count'] == 2


def test_detect_events_replays_the_marks_on_a_hit(core):
    first = core.detect_events(URI_A, PATH_A, 'lh', threshold=0.5,
                               figure_key='SlicesPlot1')
    assert core.reads == [PATH_A]
    assert first['count'] > 0
    assert core.marker_calls == [('SlicesPlot1', first['count'])]

    second = core.detect_events(URI_A, PATH_A, 'lh', threshold=0.5,
                                figure_key='SlicesPlot1')
    assert core.reads == [PATH_A], 'a hit reads nothing'
    assert second == first
    assert core.marker_calls == [('SlicesPlot1', first['count'])] * 2, \
        'the marks are replayed on the window the hit answers'
    assert any('served from the cache' in line for line in core.lines)

    core.detect_events(URI_A, PATH_A, 'lh', threshold=0.9)
    assert len(core.reads) == 2, 'another gate is another computation'
    assert core.cache_list(operation='events_lh')['count'] == 2


def test_coupling_caches_the_block_and_rebuilds_the_answer(core):
    first = core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                                   window_ms=80.0)
    assert len(core.reads) == 2

    second = core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                                    window_ms=80.0)
    assert len(core.reads) == 2, 'a hit reads nothing'
    assert second == first

    core.windowed_coupling(URI_A, PATH_A, PATH_B, method='rolling',
                           window_ms=120.0)
    assert len(core.reads) == 4
    assert core.cache_list(operation='coupling_rolling')['count'] == 2


def test_greenwald_keeps_the_three_reads(core):
    first = core.greenwald(URI_A, PATH_NE, PATH_IP, PATH_AREA)
    assert len(core.reads) == 3
    second = core.greenwald(URI_A, PATH_NE, PATH_IP, PATH_AREA)
    assert len(core.reads) == 3, 'a hit reads nothing'
    assert second == first
    assert core.cache_list(operation='greenwald')['count'] == 1


def test_the_campaign_is_one_entry_across_its_shots(core):
    core.shot_curves[URI_A] = [1.0, 2.0, 3.0]
    core.shot_curves[URI_B] = [4.0, 5.0, 6.0]

    first = core.campaign([URI_A, URI_B], PATH_A)
    assert len(core.shot_reads) == 2
    second = core.campaign([URI_A, URI_B], PATH_A)
    assert len(core.shot_reads) == 2, 'a hit reads no shot'
    assert second == first
    assert any('served from the cache' in line for line in core.lines)

    listing = core.cache_list(shot='54924')
    assert listing['count'] == 1
    assert listing['entries'][0]['operation'] == 'trend'

    # the campaign in the other order is another computation: the trend
    # runs in campaign order, and one entry would answer the wrong slope
    core.campaign([URI_B, URI_A], PATH_A)
    assert len(core.shot_reads) == 4
    assert core.cache_list(operation='trend')['count'] == 2


def test_a_refusal_is_made_before_the_cache_is_asked(core):
    """A computation the arguments refuse leaves no read and no entry: the
    cache is asked of a computation that stands."""
    with pytest.raises(ValueError):
        core.spectrum(URI_A, PATH_A, band_low=40.0)
    with pytest.raises(ValueError):
        core.windowed_coupling(URI_A, PATH_A, PATH_B, method='bogus')
    assert core.reads == []
    assert core.cache_list()['count'] == 0


def test_without_a_store_the_gestures_run_unchanged(tmp_path, monkeypatch):
    """No lmdb on the path: every ask reads and computes, as it did before
    the store existed -- the cache costs the analysis nothing."""
    monkeypatch.setitem(sys.modules, 'lmdb', None)
    core = FakeCore(_curves())

    first = core.spectrum(URI_A, PATH_A)
    second = core.spectrum(URI_A, PATH_A)
    assert len(core.reads) == 2
    assert first == second
    assert any('unavailable' in line for line in core.lines)

    core.detect_events(URI_A, PATH_A, 'lh', threshold=0.5)
    core.detect_events(URI_A, PATH_A, 'lh', threshold=0.5)
    assert len(core.reads) == 4