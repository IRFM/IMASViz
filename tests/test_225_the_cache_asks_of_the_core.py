# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The three asks about the intermediate-data store, and the seam the
analysis gestures use.

What is pinned here is the contract the store makes to the session, and the
one the session makes back:

* the asks answer off one store -- what a gesture kept, ``cache_list``
  names, ``cache_info`` describes without the payload, ``cache_stats``
  reports the state;
* **the analysis never pays for the cache** -- a store that cannot be
  opened is one named log line, the key helpers answer None, and the
  computation runs as it did before the store existed; the two inspection
  asks refuse by name instead, because an inspection with no store is not
  an inspection, while ``stats`` answers the absence as the state;
* an entry that no longer reads costs the computation nothing: it is named,
  taken out, and the next ask of it recomputes;
* the tool resolves to its member, and a member of a merged group is
  checked against its own row -- ``cache_info`` without its key is an
  incomplete call, refused by name.
"""

import sys

import pytest

from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.core_cache import CacheOps
from imasviz.VizAgent.data_cache import CACHE_HOME_ENV
from imasviz.VizAgent.tools import (missingParameters, missingParameterRefusal,
                                    resolveCall, gestureOf)


class RecordingCore(CacheOps):
    """The cache mixin on a stand-in: the log lines are recorded, and no
    case, window or session is needed to ask it anything."""

    def __init__(self):
        self.lines = []

    def _logFor(self, cases, line):
        self.lines.append(line)


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'cache'))
    return RecordingCore()


def test_the_three_asks_answer_off_one_store(core):
    key = core._cacheKeyFor('correlation', ['magnetics.a', 'magnetics.b'],
                            uri='imas:hdf5?path=/data/west/3/54924/0',
                            params={'along': 'time'})
    assert key is not None
    assert key.startswith('correlation_magnetics_a_magnetics_b_54924_0')
    assert '_p' in key, 'the parameters are part of the uniqueness'
    core._cachePut(key, {'lag_samples': 3}, operation='correlation',
                   signals=['magnetics.a', 'magnetics.b'],
                   uri='imas:hdf5?path=/data/west/3/54924/0',
                   params={'along': 'time'}, summary='lag 3 samples')

    listing = core.cache_list()
    assert listing['count'] == 1
    assert listing['entries'][0]['key'] == key
    assert listing['entries'][0]['summary'] == 'lag 3 samples'

    info = core.cache_info(key)
    assert info['operation'] == 'correlation'
    assert info['params'] == {'along': 'time'}

    stats = core.cache_stats()
    assert stats['available'] is True
    assert stats['entries'] == 1
    assert stats['total_bytes'] > 0


def test_the_listing_filters_by_operation_and_shot(core):
    core._cachePut('k1', {'a': 1}, operation='correlation', shot='54924_0')
    core._cachePut('k2', {'a': 2}, operation='spectrum', shot='55799_0')
    assert core.cache_list(operation='correlation')['count'] == 1
    assert core.cache_list(shot='55799')['count'] == 1
    assert core.cache_list(operation='spectrum', shot='54924')['count'] == 0
    with pytest.raises(ValueError) as refused:
        core.cache_info('no_such_key')
    assert 'no_such_key' in str(refused.value)


def test_the_analysis_never_pays_for_a_cache_that_is_not_there(
        tmp_path, monkeypatch):
    """No lmdb on the path: the key helpers answer None, the put and the
    get cost nothing, and the computation would run -- the session names
    the absence once in its log instead."""
    monkeypatch.setitem(sys.modules, 'lmdb', None)
    core = RecordingCore()
    assert core._cacheKeyFor('correlation', ['a'],
                             uri='imas:hdf5?path=/x/1/2/3') is None
    assert core._cacheGet('any_key') is None
    core._cachePut('any_key', {'a': 1})  # costs nothing, raises nothing
    assert any('unavailable' in line for line in core.lines)

    with pytest.raises(ValueError) as refused:
        core.cache_list()
    assert 'lmdb' in str(refused.value)
    with pytest.raises(ValueError):
        core.cache_info('any_key')
    # The absence is the state, and stats answers it.
    stats = core.cache_stats()
    assert stats['available'] is False
    assert 'lmdb' in stats['why']
    assert stats['answer'] == 'pip install --user lmdb'


def test_an_entry_that_no_longer_reads_costs_the_computation_nothing(
        core):
    """A corrupt payload -- a bit rot, a half-written file of an older
    release -- is named, taken out, and answered as a miss: the gesture
    recomputes instead of meeting the same corruption twice."""
    key = core._cacheKeyFor('spectrum', ['equilibrium.f'],
                            uri='imas:hdf5?path=/data/west/3/54924/0')
    core._cachePut(key, {'dominant': 1200.0}, operation='spectrum',
                   uri='imas:hdf5?path=/data/west/3/54924/0')
    store = core._cacheStore()
    corrupt = b'not a blob this store can read'
    with store._env.begin(write=True) as tx:
        tx.put(key.encode('utf-8'), corrupt, db=store._data)
    assert core._cacheGet(key) is None
    assert any('could not be read' in line for line in core.lines)
    # Taken out, payload and record alike: the next ask recomputes.
    assert store.metadata(key) is None


def test_the_core_answers_the_three_gestures():
    for name in ('cache_list', 'cache_info', 'cache_stats'):
        assert callable(getattr(McpGuiCore, name, None)), \
            'McpGuiCore does not answer %s' % name


def test_the_tool_resolves_to_its_member():
    gesture, args = resolveCall('inspect_cache', {'action': 'list',
                                                  'operation': 'correlation'})
    assert gesture == 'cache_list'
    assert args == {'operation': 'correlation'}
    assert gestureOf('inspect_cache', {'action': 'info'}) == 'cache_info'
    assert gestureOf('inspect_cache', {'action': 'stats'}) == 'cache_stats'


def test_info_without_its_key_is_an_incomplete_call():
    missing = missingParameters('cache_info', {})
    assert missing == ['key']
    text = missingParameterRefusal('cache_info', missing)
    assert 'key' in text
    assert missingParameters('cache_list', {}) == []
    assert missingParameters('cache_stats', {}) == []