# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The intermediate-data store: its keys, its bytes, its budget.

Four properties are pinned here, and each is one the store's contract makes
load-bearing rather than one a test happens to like:

* the key is **deterministic and explicit** -- the same computation builds
  the same key, two computations that differ in one parameter build two
  keys, and the key says what the entry holds by its own name;
* the bytes are **lossless** -- a float64 array comes back to the bit, its
  dtype and its shape, and the registry says so without the payload being
  loaded;
* the store **survives the process** -- what one open wrote, the next open
  finds;
* the budget is **LRU** -- a write past the capacity takes out the least
  recently used entries, a read moves an entry out of the way, and a single
  payload larger than the whole capacity is refused by name rather than
  stored over it.
"""

import os
import sys

import numpy as np
import pytest

from imasviz.VizAgent.data_cache import (
    CACHE_HOME_ENV,
    CACHE_MAX_MB_ENV,
    AnalysisCache,
    CacheUnavailable,
    cacheCapacityBytes,
    cacheHome,
    describeArrays,
    dumps,
    loads,
    makeKey,
    shotLabelOf,
    slugify,
)


# --- the key -----------------------------------------------------------

def test_the_key_of_one_computation_is_deterministic():
    key = makeKey('correlation',
                  ['magnetics.flux_loop[3].flux.data',
                   'magnetics.bpol_probe[0].field.data'],
                  '54924_0', {'along': 'time'})
    again = makeKey('correlation',
                    ['magnetics.flux_loop[3].flux.data',
                     'magnetics.bpol_probe[0].field.data'],
                    '54924_0', {'along': 'time'})
    assert key == again
    # Clarity over brevity: the operation, the signals and the shot are all
    # in the clear, so the entry says what it holds by its name alone.
    assert key.startswith('correlation_magnetics_flux_loop_3_flux_data_'
                          'magnetics_bpol_probe_0_field_data_54924_0')
    # ... and the parameters that are not in the clear are a hash, so two
    # asks differing in one parameter are two keys.
    other = makeKey('correlation',
                    ['magnetics.flux_loop[3].flux.data',
                     'magnetics.bpol_probe[0].field.data'],
                    '54924_0', {'along': 'psi'})
    assert other != key
    same = makeKey('correlation',
                   ['magnetics.flux_loop[3].flux.data',
                    'magnetics.bpol_probe[0].field.data'],
                   '54924_0', {'along': 'time'})
    assert same == key


def test_the_order_of_the_signals_is_part_of_the_key():
    """A correlation of A against B is not the correlation of B against A:
    the two answers carry opposite lags, so they cannot share an entry."""
    forward = makeKey('correlation', ['a.x', 'b.y'], '54924_0')
    backward = makeKey('correlation', ['b.y', 'a.x'], '54924_0')
    assert forward != backward


def test_the_shot_label_comes_off_the_uri():
    assert shotLabelOf('imas:hdf5?path=/data/west/3/54924/0') == '54924_0'
    # Without the run component the trailing pair is (machine, shot) --
    # deterministic per case, which is all the key needs it to be, and the
    # shot is still in the label, so the listing's filter finds it.
    assert shotLabelOf('imas:hdf5?path=/data/west/3/54924') == '3_54924'
    # An UDA URI answers its shot through its own query words.
    assert shotLabelOf('imas:uda?user=u&machine=west&shot=45210') == '45210'
    # A URI of neither shape is slugged whole -- deterministic per case,
    # which is all the key needs it to be.
    assert shotLabelOf('') == 'unknown_case'
    assert shotLabelOf('something://odd') == 'something_odd'


def test_slugify_keeps_one_readable_word_per_spelling():
    assert slugify('magnetics.flux_loop[3].flux.data') == \
        'magnetics_flux_loop_3_flux_data'
    assert slugify('  ÉCHOC // shot 45210 ') == 'echoc_shot_45210'


# --- the bytes ---------------------------------------------------------

def test_an_array_comes_back_to_the_bit():
    array = np.random.default_rng(7).standard_normal((37, 11))
    blob = dumps(array)
    back = loads(blob)
    assert isinstance(back, np.ndarray)
    assert back.dtype == array.dtype
    assert back.shape == array.shape
    assert np.array_equal(back, array)


def test_a_payload_of_mixed_kinds_comes_back_whole():
    payload = {'lag_samples': 3, 'lag_time': 0.0125,
               'curve': np.arange(9, dtype=np.float64).reshape(3, 3),
               'paths': ['a', 'b'], 'none': None}
    back = loads(dumps(payload))
    assert back['lag_samples'] == 3
    assert back['lag_time'] == 0.0125
    assert np.array_equal(back['curve'], payload['curve'])
    assert back['paths'] == ['a', 'b']
    assert back['none'] is None


def test_the_registry_says_what_the_arrays_are():
    payload = {'x': np.zeros((5, 4), dtype=np.float32),
               'y': np.zeros(5, dtype=np.int64), 'name': 'probe'}
    rows = describeArrays(payload)
    assert {'where': 'x', 'shape': [5, 4], 'dtype': 'float32'} in rows
    assert {'where': 'y', 'shape': [5], 'dtype': 'int64'} in rows
    assert len(rows) == 2


# --- the store ---------------------------------------------------------

def _store(tmp_path, **kwargs):
    return AnalysisCache(path=str(tmp_path / 'cache'), **kwargs)


def test_what_one_open_wrote_the_next_open_finds(tmp_path):
    store = _store(tmp_path)
    array = np.arange(12, dtype=np.float64).reshape(4, 3)
    record, evicted = store.put('coupling_54924_0', {'lag': 2.0},
                                operation='coupling', signals=['equilibrium.f'],
                                shot='54924_0')
    assert evicted == []
    assert record['operation'] == 'coupling'
    store.put('wave_54924_0', array, operation='spectrum',
              shot='54924_0')
    store.close()

    again = _store(tmp_path)
    back = again.get('wave_54924_0')
    assert np.array_equal(back, array)
    assert again.get('coupling_54924_0') == {'lag': 2.0}
    again.close()


def test_the_metadata_answers_without_the_payload(tmp_path):
    store = _store(tmp_path)
    store.put('corr_54924_0',
              {'lag': np.arange(6, dtype=np.float64)},
              operation='correlation', signals=['a', 'b'], shot='54924_0',
              params={'along': 'time'}, summary='lag 3 samples')
    record = store.metadata('corr_54924_0')
    assert record is not None
    assert record['operation'] == 'correlation'
    assert record['shot'] == '54924_0'
    assert record['params'] == {'along': 'time'}
    assert record['summary'] == 'lag 3 samples'
    assert record['bytes'] > 0
    assert record['arrays'] == [{'where': 'lag', 'shape': [6],
                                 'dtype': 'float64'}]
    assert store.metadata('no_such_key') is None
    store.close()


def test_the_listing_filters_by_operation_and_shot(tmp_path):
    store = _store(tmp_path)
    for index in range(4):
        store.put('k%d' % index, {'i': index},
                  operation='correlation' if index % 2 else 'spectrum',
                  shot='54924_0' if index < 2 else '55799_0')
    assert len(store.entries()) == 4
    assert len(store.entries(operation='correlation')) == 2
    assert len(store.entries(shot='54924')) == 2
    assert len(store.entries(operation='spectrum', shot='55799')) == 1
    assert len(store.entries(limit=2)) == 2
    # Most recently used first: the last written is the first answered.
    assert store.entries()[0]['key'] == 'k3'
    store.close()


def _measuredEntryBytes(tmp_path):
    """The bytes one payload of the tests below costs, measured rather
    than guessed: the budgets are set off it, so a payload whose size moves
    with the numpy build does not move the test either."""
    probe = AnalysisCache(path=str(tmp_path / 'probe'), max_bytes=10 ** 7)
    payload = {'v': np.zeros(20, dtype=np.float64)}
    probe.put('probe', payload)
    size = probe.metadata('probe')['bytes']
    probe.close()
    return payload, size


def test_the_budget_evicts_the_least_recently_used(tmp_path):
    """The write that crosses the capacity takes out the entry written
    least recently, and the store answers the ones that stay."""
    payload, size = _measuredEntryBytes(tmp_path)
    store = _store(tmp_path, max_bytes=int(size * 2.5))
    store.put('a', payload, operation='a', shot='1')
    store.put('b', payload, operation='a', shot='1')
    # Two entries fit the budget; the third crosses it, and the oldest
    # -- 'a', written first and read never -- is what goes.
    store.put('c', payload, operation='a', shot='1')
    held = {r['key'] for r in store.entries()}
    assert 'a' not in held
    assert {'b', 'c'} <= held
    assert store.get('a') is None
    store.close()


def test_a_read_moves_the_entry_out_of_the_way_of_the_eviction(tmp_path):
    """'a' was written first, but read a moment ago: the crossing takes
    'b', the one read least recently, and not the one just read."""
    import time

    payload, size = _measuredEntryBytes(tmp_path)
    store = _store(tmp_path, max_bytes=int(size * 2.5))
    store.put('a', payload, operation='a', shot='1')
    time.sleep(0.01)
    store.put('b', payload, operation='a', shot='1')
    time.sleep(0.01)
    assert store.get('a') is not None
    store.put('c', payload, operation='a', shot='1')
    held = {r['key'] for r in store.entries()}
    assert 'b' not in held
    assert {'a', 'c'} <= held
    store.close()


def test_a_payload_larger_than_the_whole_capacity_is_refused(tmp_path):
    store = _store(tmp_path, max_bytes=64)
    with pytest.raises(ValueError) as refused:
        store.put('big', {'v': np.zeros(100, dtype=np.float64)})
    assert 'capacity' in str(refused.value)
    # The refusal costs nothing: the store still holds what it held.
    assert store.entries() == []
    store.close()


def test_the_capacity_and_the_folder_answer_the_environment(tmp_path,
                                                            monkeypatch):
    monkeypatch.setenv(CACHE_HOME_ENV, str(tmp_path / 'elsewhere'))
    assert cacheHome() == str(tmp_path / 'elsewhere')
    monkeypatch.setenv(CACHE_MAX_MB_ENV, '32')
    assert cacheCapacityBytes() == 32 * 1024 * 1024
    monkeypatch.setenv(CACHE_MAX_MB_ENV, 'not a number')
    with pytest.raises(ValueError) as refused:
        cacheCapacityBytes()
    assert CACHE_MAX_MB_ENV in str(refused.value)
    monkeypatch.setenv(CACHE_MAX_MB_ENV, '0')
    with pytest.raises(ValueError):
        cacheCapacityBytes()
    monkeypatch.delenv(CACHE_MAX_MB_ENV)
    monkeypatch.delenv(CACHE_HOME_ENV)
    assert cacheHome().endswith(os.path.join('.imasviz', 'cache'))


def test_a_store_without_lmdb_refuses_by_name(monkeypatch):
    """The module imports without lmdb -- the sweep walks every module of
    the package -- and the open refuses by name, because an inspection with
    no store is not an inspection."""
    monkeypatch.setitem(sys.modules, 'lmdb', None)
    with pytest.raises(CacheUnavailable) as refused:
        AnalysisCache(path='/tmp/never')
    assert 'lmdb' in str(refused.value)