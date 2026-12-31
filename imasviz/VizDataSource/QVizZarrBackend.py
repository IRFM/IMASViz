# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The fast Zarr backend of ``imas_fast_data_access``, asked through.

IMASViz reads a case through ``imas.DBEntry``. When the ``Zarr_backend``
preference is on, the IDS named in ``Zarr_ids`` are instead read
through the package's own backend: ``imas_zarr_backend.install()``
monkeypatches ``DBEntry._select_implementation`` so an URI carrying a
``zarr_store=`` parameter is routed to ``ZarrDBEntryImpl``, which
serves the IDS from a Zarr store serialised from the HDF5 case. This
module is the only place that knows that package exists; the data
source asks it three questions -- is the backend on for this IDS, what
URI opens this case on the store, and is this occurrence serialised
yet -- and falls back to the Access Layer's own reading, with a named
log line, whenever an answer cannot be given.

The backend is strict: a tensor the store does not hold raises
``KeyError`` and no serialisation is triggered from inside it. So the
serialisation is this module's work, on demand: the first ask for a
serialised IDS of a case serialises just that occurrence, additively,
with the cache size the preferences hold, and the ask is then retried
once. The manifest the store keeps (``filled_paths``, read through
``FastImasZarrReader``) says whether the work is still to do; a store
whose manifest is not there yet is serialised the same way, the call
being idempotent.
"""

import logging
import os
import re

from imasviz.VizUtils.QVizGlobalValues import QVizPreferences

_installed = None
_readers = {}
_unavailableNamed = set()


def enabled():
    """Whether the fast backend is switched on in the preferences."""
    return bool(QVizPreferences.Zarr_backend)


def cacheDir():
    """The folder of the Zarr store, ``~`` expanded.

    The preference is a path as the user typed it; ``~`` is expanded
    here, at the use, so a preferences file copied between machines
    keeps meaning the same folder. An empty preference answers the
    default, ``~/.imasviz/cache``.
    """
    path = QVizPreferences.Zarr_cache_dir.strip()
    if not path:
        path = '~/.imasviz/cache'
    return os.path.expanduser(path)


def cacheBytes():
    """The total size the store may grow to, in bytes (``Zarr_cache_size``)."""
    return int(QVizPreferences.Zarr_cache_bytes)


def _baseName(idsName):
    """The IDS name without its occurrence suffix: ``equilibrium_1`` -> ``equilibrium``."""
    return re.sub(r'_\d+$', '', str(idsName))


def filtered(idsName):
    """Whether the backend carries this IDS when it is switched on.

    The preference names base names; every occurrence of a named IDS is
    carried, and a name spelled with its occurrence (``equilibrium_1``)
    answers for its base name. An IDS not named is always read through
    imas-core, whether the switch is on or not.
    """
    if not enabled():
        return False
    return _baseName(idsName) in (
        token.strip() for token in QVizPreferences.Zarr_ids.split(',')
        if token.strip())


def ensureInstalled():
    """Install the backend's monkeypatch, once; False when it cannot be.

    The package is an external dependency, not part of this tree: a
    missing ``imas_zarr_backend`` is a named refusal, not a traceback
    in the middle of a load. The install is process-global and
    idempotent (``install()`` itself answers when already installed),
    and the answer is remembered so a load does not import it again --
    any error from the install, not only a missing package, is cached
    the same way.
    """
    global _installed
    if _installed is not None:
        return _installed
    try:
        from imas_zarr_backend import install
        install()
    except Exception:
        _installed = False
    else:
        _installed = True
    return _installed


def noteUnavailable(uri):
    """Whether the absence of the backend has not been named for this case yet.

    The fallback is taken on every read, but the log line that names
    it is said once per case: an absent package is a fact of the
    session, not a failure of each load.
    """
    if uri in _unavailableNamed:
        return False
    _unavailableNamed.add(uri)
    return True


def zarrUri(uri):
    """The URI of this case on the Zarr store: the case URI plus ``zarr_store=``.

    The store is a folder, not a file: ``zarr_store`` names the root
    the package opens, and the backend's own URI splitter takes the
    parameter off the query before handing the rest to the Access
    Layer. A URI already carrying ``zarr_store`` is returned as it is.
    """
    if 'zarr_store=' in uri:
        return uri
    separator = ';' if '?' in uri else '?'
    return '%s%szarr_store=%s' % (uri, separator, cacheDir())


def _reader():
    """A strict ``FastImasZarrReader`` over the cache, shared per folder.

    ``auto_serialize=False``: this module serialises itself, and the
    reader is only asked what the store already holds. One reader per
    cache folder, so a case opened twice does not reopen the store.
    """
    path = cacheDir()
    if path not in _readers:
        from imas_zarr_cache import FastImasZarrReader
        _readers[path] = FastImasZarrReader(path, auto_serialize=False)
    return _readers[path]


def _is_serialised(uri, idsName, occurrence):
    """Whether the store's manifest names this occurrence of this IDS.

    The manifest (``filled_paths``) is written only after a successful
    serialisation, so its silence is the answer "not yet" -- including
    when the store does not exist at all. A manifest that does not
    exist yet is read as empty, and the serialisation that follows is
    idempotent, so the cost of being wrong is one skip.
    """
    try:
        return _reader().filled_paths(uri).get(
            _resolvedName(idsName, occurrence)) is not None
    except Exception:
        return False


def _resolvedName(idsName, occurrence):
    """The IDS name as the store keys it: ``equilibrium`` at occurrence 1
    is ``equilibrium_1``. Asked of the package itself, not re-spelled
    here, so the two never disagree."""
    from imas_zarr_cache import resolve_ids_name
    return resolve_ids_name(idsName, occurrence)


def ensureSerialized(uri, idsName, occurrence):
    """Serialise this occurrence into the store when it is not there yet.

    Additive, so the other IDS of the case already in the store are
    kept, and bounded by the cache size of the preferences, so the
    least recently used cases are evicted past it. Raises whatever the
    serialisation raises: the caller falls back to imas-core and names
    it in the log of the case.
    """
    if not ensureInstalled():
        # Fail fast, by name, rather than import the package again on
        # every read: the caller falls back to imas-core.
        raise ValueError(
            'The fast Zarr backend is switched on but the '
            'imas_zarr_backend package is not importable.')
    if _is_serialised(uri, idsName, occurrence):
        return
    from imas_zarr_cache import serialize_uris_to_zarr
    serialize_uris_to_zarr(
        [uri],
        cacheDir(),
        ids_filter=[_resolvedName(idsName, occurrence)],
        additive=True,
        max_cache_bytes=cacheBytes(),
    )
    logging.getLogger(uri).info(
        'Serialised %s occurrence %d of %s into the Zarr store at %s; '
        'later reads of it come from the store.'
        % (idsName, occurrence, uri, cacheDir()))
    _readers.pop(cacheDir(), None)


def onPreferencesSaved():
    """What a save of the preferences owes the backend.

    The install answer is forgotten, so a package installed while the
    application is running is tried again at the next ask instead of
    staying refused for the rest of the session. The cached instances
    of the IDS the preferences now name are dropped too: `get()`
    serves the cache before it ever asks which entry a read goes
    through, so an occurrence read through imas-core before the
    switch was turned on would otherwise keep answering imas-core
    until the process ends. Dropping the cache entry does not kill
    the instance -- the views hold their own reference -- it only
    makes the next `get()` ask again, through the backend this time.
    """
    global _installed
    _installed = None
    _unavailableNamed.clear()
    from imasviz.VizDataSource.QVizDBEntryRegistry import QVizDBEntryRegistry
    names = {token.strip() for token in QVizPreferences.Zarr_ids.split(',')
             if token.strip()}
    if enabled() and names:
        QVizDBEntryRegistry.drop_cached_ids(names)
