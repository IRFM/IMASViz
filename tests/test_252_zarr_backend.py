# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The fast Zarr backend, switched on by preference for named IDS only.

Three things are pinned here:

* **the preferences** -- ``Zarr_backend`` off by default,
  ``Zarr_cache_dir`` ``~/.imasviz/cache``, ``Zarr_cache_size`` 2 GiB,
  ``Zarr_ids`` ``equilibrium,edge_profiles``; ``cacheSize`` and
  ``idsList`` are the readers ``build()`` answers with, and a bad
  line costs its own option;
* **the routing** -- an IDS named in ``Zarr_ids`` goes through the
  Zarr entry, every other IDS through imas-core, and a backend that
  cannot be installed, serialised or opened falls back to imas-core
  with a named log line instead of refusing the read;
* **the read itself**, on the reference case: ``equilibrium``
  occurrence 0 read through the backend answers the same values
  imas-core answers, and the store holds it afterwards.
"""

import gc
import importlib.util
import logging
import sys

import numpy as np
import pytest

from imasviz.VizDataSource import QVizZarrBackend
from imasviz.VizDataSource.QVizDBEntryRegistry import QVizDBEntryRegistry
from imasviz.VizUtils.QVizGlobalValues import QVizPreferences

from conftest import CASE_DATA_DICTIONARY_VERSION, case_uri_or_skip

URI = 'imas:hdf5?path=/data/west/3/54924/0'


@pytest.fixture
def zarr_prefs(monkeypatch):
    """The Zarr preferences as a user who switched the backend on would hold them."""
    monkeypatch.setattr(QVizPreferences, 'Zarr_backend', 1)
    monkeypatch.setattr(QVizPreferences, 'Zarr_cache_dir', '~/.imasviz/cache')
    monkeypatch.setattr(QVizPreferences, 'Zarr_cache_bytes', 2 * 1024 ** 3)
    monkeypatch.setattr(QVizPreferences, 'Zarr_ids', 'equilibrium,edge_profiles')
    return QVizPreferences


# ---------------------------------------------------------------------------
# The preferences.

def test_the_zarr_backend_is_off_by_default_and_carries_the_slow_ids():
    assert QVizPreferences.Zarr_backend == 0
    assert QVizPreferences.Zarr_cache_dir == '~/.imasviz/cache'
    assert QVizPreferences.Zarr_cache_bytes == 2 * 1024 ** 3
    assert QVizPreferences.Zarr_ids == 'equilibrium,edge_profiles'


@pytest.mark.parametrize('text,expected', [
    ('2GB', 2 * 10 ** 9), ('2GiB', 2 * 1024 ** 3),
    ('512MiB', 512 * 1024 ** 2), ('512 MiB', 512 * 1024 ** 2),
    ('1024', 1024), ('1.5GB', int(1.5 * 10 ** 9)),
    ('256KB', 256 * 10 ** 3), ('256KiB', 256 * 1024),
])
def test_cacheSize_reads_the_human_spellings(text, expected):
    assert QVizPreferences.cacheSize(text) == expected


@pytest.mark.parametrize('text', ['2parsecs', 'GB', '', '2.5.1GB', '-1GB'])
def test_cacheSize_refuses_what_it_does_not_know(text):
    with pytest.raises(ValueError):
        QVizPreferences.cacheSize(text)


def test_idsList_is_a_comma_separated_list_of_base_names():
    assert QVizPreferences.idsList('equilibrium, edge_profiles') == \
        'equilibrium,edge_profiles'
    assert QVizPreferences.idsList('magnetics') == 'magnetics'
    with pytest.raises(ValueError):
        QVizPreferences.idsList(' , ')


# ---------------------------------------------------------------------------
# The routing questions QVizZarrBackend answers.

def test_filtered_answers_only_for_the_named_ids(zarr_prefs):
    assert QVizZarrBackend.filtered('equilibrium')
    assert QVizZarrBackend.filtered('edge_profiles')
    assert QVizZarrBackend.filtered('equilibrium_1')
    assert not QVizZarrBackend.filtered('magnetics')
    assert not QVizZarrBackend.filtered('equilibrium_x')


def test_filtered_is_false_when_the_switch_is_off(monkeypatch):
    monkeypatch.setattr(QVizPreferences, 'Zarr_backend', 0)
    monkeypatch.setattr(QVizPreferences, 'Zarr_ids', 'equilibrium')
    assert not QVizZarrBackend.filtered('equilibrium')


def test_zarrUri_adds_the_store_and_keeps_the_case(zarr_prefs, monkeypatch):
    monkeypatch.setattr(QVizPreferences, 'Zarr_cache_dir', '/tmp/store.zarr')
    assert QVizZarrBackend.zarrUri(URI) == \
        URI + ';zarr_store=/tmp/store.zarr'
    # An URI already carrying the store is returned as it is.
    assert QVizZarrBackend.zarrUri(URI + ';zarr_store=/elsewhere') == \
        URI + ';zarr_store=/elsewhere'


# ---------------------------------------------------------------------------
# The registry's second entry slot.

class _StubEntry:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def test_the_zarr_entry_is_held_beside_the_core_entry():
    QVizDBEntryRegistry.reset()
    try:
        core, zarr = _StubEntry(), _StubEntry()
        assert QVizDBEntryRegistry.acquire(URI, build=lambda: core) is core
        assert QVizDBEntryRegistry.acquire_zarr(
            URI, build=lambda: zarr) is zarr
        # The second acquire takes the entry already open, not a new one.
        assert QVizDBEntryRegistry.acquire_zarr(URI) is zarr
        assert QVizDBEntryRegistry.zarr_entry(URI) is zarr
        assert QVizDBEntryRegistry.release_zarr(URI) == 1
        assert not zarr.closed
        assert QVizDBEntryRegistry.release_zarr(URI) == 0
        assert zarr.closed
        # Over-releasing is ignored, as release() ignores it.
        assert QVizDBEntryRegistry.release_zarr(URI) == 0
        assert QVizDBEntryRegistry.release(URI) == 0
        assert core.closed
    finally:
        QVizDBEntryRegistry.reset()


def test_drop_closes_the_zarr_entry_too():
    QVizDBEntryRegistry.reset()
    try:
        zarr = _StubEntry()
        QVizDBEntryRegistry.acquire_zarr(URI, build=lambda: zarr)
        assert QVizDBEntryRegistry.drop(URI) is True
        assert zarr.closed
    finally:
        QVizDBEntryRegistry.reset()


# ---------------------------------------------------------------------------
# entryFor: the decision, with the backend itself stubbed out.

def _source():
    from imasviz.VizDataSource.QVizIMASDataSource import QVizIMASDataSource
    return QVizIMASDataSource('case', URI)


def test_entryFor_routes_a_named_ids_through_the_zarr_entry(zarr_prefs,
                                                            monkeypatch):
    serialised = []
    zarr_entry = _StubEntry()
    monkeypatch.setattr(QVizZarrBackend, 'ensureInstalled', lambda: True)
    monkeypatch.setattr(QVizZarrBackend, 'ensureSerialized',
                        lambda uri, name, occ: serialised.append((name, occ)))
    monkeypatch.setattr(QVizDBEntryRegistry, 'acquire_zarr',
                        lambda *args, **kwargs: zarr_entry)
    entry, from_zarr = _source().entryFor('equilibrium', 0)
    assert entry is zarr_entry
    assert from_zarr is True
    assert serialised == [('equilibrium', 0)]


def test_entryFor_keeps_an_unnamed_ids_on_imas_core(zarr_prefs, monkeypatch):
    core = _StubEntry()
    monkeypatch.setattr(QVizDBEntryRegistry, 'entry', lambda *args: core)
    entry, from_zarr = _source().entryFor('magnetics', 0)
    assert entry is core
    assert from_zarr is False


def test_entryFor_falls_back_to_imas_core_when_the_backend_cannot_open(
        zarr_prefs, monkeypatch, caplog):
    core = _StubEntry()
    monkeypatch.setattr(QVizDBEntryRegistry, 'entry', lambda *args: core)
    monkeypatch.setattr(QVizZarrBackend, 'ensureInstalled', lambda: True)

    def refuse(*args, **kwargs):
        raise RuntimeError('no store here')

    monkeypatch.setattr(QVizDBEntryRegistry, 'acquire_zarr', refuse)
    entry, from_zarr = _source().entryFor('equilibrium', 0)
    assert entry is core
    assert from_zarr is False
    assert 'imas-core' in caplog.text


# ---------------------------------------------------------------------------
# The package is absent: the switch is on, imas_zarr_* is not importable.

@pytest.fixture
def missing_backend(monkeypatch):
    """``imas_fast_data_access`` as if it were not installed.

    ``sys.modules[name] = None`` makes the import raise ``ImportError``,
    and the state ``QVizZarrBackend`` caches is put back afterwards, so
    a later test sees the package again.
    """
    monkeypatch.setitem(sys.modules, 'imas_zarr_backend', None)
    monkeypatch.setitem(sys.modules, 'imas_zarr_cache', None)
    monkeypatch.setattr(QVizZarrBackend, '_installed', None)
    monkeypatch.setattr(QVizZarrBackend, '_readers', {})
    monkeypatch.setattr(QVizZarrBackend, '_unavailableNamed', set())


def test_ensureInstalled_answers_false_when_the_package_is_missing(
        missing_backend):
    assert QVizZarrBackend.ensureInstalled() is False
    # The answer is cached: a second ask does not import again.
    assert QVizZarrBackend.ensureInstalled() is False


def test_noteUnavailable_names_the_absence_once_per_case(missing_backend):
    assert QVizZarrBackend.noteUnavailable(URI) is True
    assert QVizZarrBackend.noteUnavailable(URI) is False
    assert QVizZarrBackend.noteUnavailable(URI + '/other') is True


def test_ensureSerialized_refuses_by_name_when_the_package_is_missing(
        zarr_prefs, missing_backend):
    with pytest.raises(ValueError, match='imas_zarr_backend'):
        QVizZarrBackend.ensureSerialized(URI, 'equilibrium', 0)


def test_entryFor_reads_through_imas_core_when_the_package_is_missing(
        zarr_prefs, missing_backend, monkeypatch, caplog):
    core = _StubEntry()
    monkeypatch.setattr(QVizDBEntryRegistry, 'entry', lambda *args: core)
    source = _source()

    entry, from_zarr = source.entryFor('equilibrium', 0)
    assert entry is core
    assert from_zarr is False
    # A second read of another occurrence of the same case still falls
    # back, but names the absence only once.
    entry, from_zarr = source.entryFor('equilibrium', 1)
    assert entry is core
    assert from_zarr is False
    assert caplog.text.count('not importable') == 1


# ---------------------------------------------------------------------------
# Visibility: a serialisation, and a cached instance, say so.

def test_ensureSerialized_says_so_in_the_log_when_it_serialises(
        zarr_prefs, monkeypatch, caplog):
    """A first serialisation is named in the log of the case; a second ask
    for an occurrence the store already holds is not."""
    import types

    calls = []
    filled = {}

    class _Reader:
        def __init__(self, *args, **kwargs):
            pass

        def filled_paths(self, uri):
            return filled

    fake = types.ModuleType('imas_zarr_cache')
    fake.FastImasZarrReader = _Reader
    fake.resolve_ids_name = lambda name, occurrence: name
    fake.serialize_uris_to_zarr = lambda *args, **kwargs: calls.append(
        (args, kwargs))
    monkeypatch.setitem(sys.modules, 'imas_zarr_cache', fake)
    monkeypatch.setattr(QVizZarrBackend, '_installed', True)
    monkeypatch.setattr(QVizZarrBackend, '_readers', {})

    with caplog.at_level(logging.INFO, logger=URI):
        QVizZarrBackend.ensureSerialized(URI, 'equilibrium', 0)
    assert len(calls) == 1
    assert calls[0][1]['ids_filter'] == ['equilibrium']
    assert 'Serialised equilibrium occurrence 0' in caplog.text

    filled['equilibrium'] = ['time']            # the store holds it now
    caplog.clear()
    with caplog.at_level(logging.INFO, logger=URI):
        QVizZarrBackend.ensureSerialized(URI, 'equilibrium', 0)
    assert len(calls) == 1, 'already serialised: no second serialisation'
    assert 'Serialised' not in caplog.text


def test_get_says_so_when_it_serves_a_cached_filtered_ids(
        zarr_prefs, monkeypatch, caplog):
    """The cache is consulted before the entry is chosen, so a cached
    instance of a named IDS may have been read through imas-core: the
    log of the case says so, and says nothing for an unnamed IDS."""
    QVizDBEntryRegistry.reset()
    try:
        core = _StubEntry()
        QVizDBEntryRegistry.acquire(URI, build=lambda: core)
        QVizDBEntryRegistry.cache_ids(URI, 'equilibrium/0', core, lazy=True)
        QVizDBEntryRegistry.cache_ids(URI, 'magnetics/0', core, lazy=True)
        source = _source()

        with caplog.at_level(logging.INFO, logger=URI):
            assert source.get('equilibrium', 0) is core
        assert 'cached' in caplog.text

        caplog.clear()
        with caplog.at_level(logging.INFO, logger=URI):
            assert source.get('magnetics', 0) is core
        assert 'cached' not in caplog.text
    finally:
        QVizDBEntryRegistry.reset()


def test_drop_cached_ids_forgets_only_the_named_ids():
    QVizDBEntryRegistry.reset()
    try:
        other = URI + '/other'
        for uri in (URI, other):
            QVizDBEntryRegistry.acquire(uri, build=lambda: _StubEntry())
            QVizDBEntryRegistry.cache_ids(uri, 'equilibrium/0', _StubEntry(),
                                          lazy=True)
            QVizDBEntryRegistry.cache_ids(uri, 'magnetics/0', _StubEntry(),
                                          lazy=True)
        QVizDBEntryRegistry.cache_ids(URI, 'equilibrium/1', _StubEntry(),
                                      lazy=True)

        assert QVizDBEntryRegistry.drop_cached_ids({'equilibrium'}) == 3
        for uri in (URI, other):
            assert set(QVizDBEntryRegistry.ids_cache(uri)) == {'magnetics/0'}
            key = QVizDBEntryRegistry._key(uri, 'r', None)
            assert QVizDBEntryRegistry._records[key]['lazy'] == {'magnetics/0'}
    finally:
        QVizDBEntryRegistry.reset()


def test_onPreferencesSaved_forgets_the_install_and_the_named_cache(
        zarr_prefs, monkeypatch):
    QVizDBEntryRegistry.reset()
    try:
        QVizDBEntryRegistry.acquire(URI, build=lambda: _StubEntry())
        QVizDBEntryRegistry.cache_ids(URI, 'equilibrium/0', _StubEntry(),
                                      lazy=True)
        QVizDBEntryRegistry.cache_ids(URI, 'magnetics/0', _StubEntry(),
                                      lazy=True)
        monkeypatch.setattr(QVizZarrBackend, '_installed', False)
        monkeypatch.setattr(QVizZarrBackend, '_unavailableNamed', {URI})

        QVizZarrBackend.onPreferencesSaved()

        assert QVizZarrBackend._installed is None
        assert QVizZarrBackend._unavailableNamed == set()
        assert set(QVizDBEntryRegistry.ids_cache(URI)) == {'magnetics/0'}
    finally:
        QVizDBEntryRegistry.reset()


# ---------------------------------------------------------------------------
# The read itself, on the reference case.

@pytest.mark.case
def test_a_filtered_ids_read_through_the_backend_answers_the_core_values(
        tmp_path, monkeypatch):
    # No qapp: this test drives no widget, and pytest-qt's event-loop
    # exception hook would turn the h5py deallocation noise the
    # serialisation leaves behind into a failure of a read that
    # answered correctly.
    if importlib.util.find_spec('imas_zarr_backend') is None:
        pytest.skip('the imas_zarr_backend package is not installed')
    uri = case_uri_or_skip()
    if uri is None:
        pytest.skip('the reference case is not on disk')
    from imasviz.VizDataSource.QVizDataSourceFactory import \
        QVizDataSourceFactory

    monkeypatch.setattr(QVizPreferences, 'Zarr_cache_dir', str(tmp_path))
    monkeypatch.setattr(QVizPreferences, 'Zarr_cache_bytes', 2 * 1024 ** 3)
    monkeypatch.setattr(QVizPreferences, 'Zarr_ids', 'equilibrium')

    # Two phases, each closed before the other starts: a lazy imas-core
    # IDS and a lazy Zarr IDS read through one source leave h5py
    # handles behind that the pytest-qt hook reports as failures,
    # while either read alone is clean.
    def read(backend_on):
        monkeypatch.setattr(QVizPreferences, 'Zarr_backend',
                            1 if backend_on else 0)
        source = QVizDataSourceFactory().create(uri)
        source.dd_version = CASE_DATA_DICTIONARY_VERSION
        ids = None
        try:
            source.open()
            ids = source.get('equilibrium', 0)
            if backend_on:
                # The read really went through the Zarr entry, not
                # through the imas-core fallback.
                assert QVizDBEntryRegistry.zarr_entry(
                    uri, 'r', CASE_DATA_DICTIONARY_VERSION) is not None
            return (np.asarray(ids.time, dtype=float),
                    np.asarray(
                        ids.time_slice[0].global_quantities.ip,
                        dtype=float))
        finally:
            source.remove_entry('equilibrium', 0)
            ids = None
            gc.collect()
            source.close()
            QVizDBEntryRegistry.reset()
            gc.collect()

    core_time, core_ip = read(backend_on=False)
    zarr_time, zarr_ip = read(backend_on=True)
    np.testing.assert_array_equal(zarr_time, core_time)
    np.testing.assert_array_equal(zarr_ip, core_ip)
