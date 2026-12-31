# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
import threading


class QVizDBEntryRegistry:
    """The imas.DBEntry objects currently in use, one per case.

    A case is opened once whatever asks for it: the shot view, a plugin, a
    second selection. Callers acquire a reference when they need the entry and
    release it when they are done; the entry is closed, and the IDS instances
    read from it are dropped, when the last reference goes. Keeping a closed
    entry around is what used to make the next load fail, since IMAS-Python
    refuses to re-open an entry built from an URI.

    The key carries the mode and the data dictionary pin because IMAS-Python
    settles both when the entry is built: the same case cannot be shared
    between a reader and a writer, nor between two dictionary versions.

    A case may hold a second entry, the fast Zarr backend's (see
    ``QVizZarrBackend``), beside the imas-core one: the same key, a second
    slot and its own reference count. The IDS instances read through either
    entry share the one cache of the record -- an IDS is always read through
    one entry or the other, never both -- and the lazy instances are dropped
    when the core entry closes, as before; a lazy instance read through the
    Zarr entry is a window on the store, and dropping it with the core entry
    is only a cache eviction, not a correctness matter.

    An IDS instance is kept here only as long as it can still be read, which
    depends on how it was read (see cache_ids): that is what decides whether
    the last release drops the cache or leaves it alone.
    """

    _records = {}
    _lock = threading.Lock()

    @staticmethod
    def _key(uri, mode, dd_version):
        return (uri, mode, dd_version)

    @staticmethod
    def acquire(uri, mode='r', dd_version=None, build=None):
        """Returns the entry for this case, building it when none is open.

        build() has to return an entry that is already usable: an AL5 entry
        opens at construction and cannot be opened again, while an AL4 entry
        needs an explicit open(). Which of the two applies is the data source's
        business, not this registry's.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            if record is None:
                record = {'entry': None, 'count': 0, 'zarr_entry': None,
                          'zarr_count': 0, 'ids': {}, 'lazy': set()}
                QVizDBEntryRegistry._records[key] = record
            if record['entry'] is None:
                if build is None:
                    raise ValueError(
                        'No entry is open for ' + str(uri) +
                        ' and no build callable was given to create one.')
                record['entry'] = build()
            record['count'] += 1
            return record['entry']

    @staticmethod
    def acquire_zarr(uri, mode='r', dd_version=None, build=None):
        """The fast Zarr backend's entry for this case, building it when none is open.

        Beside the imas-core entry of the same record: the two entries are
        opened, counted and closed independently, and only the IDS named in
        the ``Zarr_ids`` preference are ever read through this one. `build()`
        has to return an entry that is already usable, as `acquire` asks.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            if record is None:
                record = {'entry': None, 'count': 0, 'zarr_entry': None,
                          'zarr_count': 0, 'ids': {}, 'lazy': set()}
                QVizDBEntryRegistry._records[key] = record
            if record['zarr_entry'] is None:
                if build is None:
                    raise ValueError(
                        'No Zarr entry is open for ' + str(uri) +
                        ' and no build callable was given to create one.')
                record['zarr_entry'] = build()
            record['zarr_count'] += 1
            return record['zarr_entry']

    @staticmethod
    def release_zarr(uri, mode='r', dd_version=None):
        """Gives back one reference on the Zarr entry; the last one closes it.

        Releasing more often than acquiring is ignored, as `release` does.
        The IDS instances stay in the record's cache: a whole one outlives
        its entry, and a lazy one is dropped with the core entry, as
        `release` does for it.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            if record is None or record['zarr_count'] <= 0:
                return 0
            record['zarr_count'] -= 1
            if record['zarr_count'] > 0:
                return record['zarr_count']
            if record['zarr_entry'] is not None:
                record['zarr_entry'].close()
                record['zarr_entry'] = None
            return 0

    @staticmethod
    def zarr_entry(uri, mode='r', dd_version=None):
        """The Zarr entry open for this case, None while nobody holds one."""
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            return record['zarr_entry'] if record is not None else None

    @staticmethod
    def release(uri, mode='r', dd_version=None):
        """Gives back one reference; the last one closes the case.

        Releasing more often than acquiring is ignored: a caller that lost its
        reference must not close the file under another user's feet.

        An IDS instance read **whole** outlives the entry: the read copied it
        into memory, and the views and the export go on reading it. An instance
        read **lazily** does not -- it is a window on the open file, and
        IMAS-Python answers `RuntimeError: Cannot lazy load the requested data:
        the data entry is no longer available for reading.` for any part of it
        that had not been read yet. So the last release drops the lazy ones and
        keeps the rest; both are dropped by drop(), when nobody displays the
        case any more.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            if record is None or record['count'] <= 0:
                return 0
            record['count'] -= 1
            if record['count'] > 0:
                return record['count']
            if record['entry'] is not None:
                record['entry'].close()
                record['entry'] = None
                for name in record['lazy']:
                    record['ids'].pop(name, None)
                record['lazy'].clear()
            return 0

    @staticmethod
    def drop(uri, mode='r', dd_version=None):
        """Forgets the case and the IDS instances loaded from it.

        Closes the entry if it happens to be open. This is what a shot view
        calls when it goes away: until then the loaded IDSs are kept in memory,
        as they were when each data source owned its own cache.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.pop(key, None)
            if record is None:
                return False
            if record['entry'] is not None:
                record['entry'].close()
            if record.get('zarr_entry') is not None:
                record['zarr_entry'].close()
            return True

    @staticmethod
    def cache_ids(uri, name, ids_instance, mode='r', dd_version=None,
                  lazy=False):
        """Keeps one IDS instance read from this case, saying how it was read.

        Read whole (`lazy=False`), the instance is a copy in memory and stays
        readable after the entry is closed. Read lazily (`lazy=True`), it is a
        window on the open file: IMAS-Python answers `RuntimeError: Cannot lazy
        load the requested data: the data entry is no longer available for
        reading.` for any part of it not read yet, once the entry is closed. The
        flag is what lets release() tell the two apart instead of keeping a
        handle that has gone blind.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            if record is None:
                raise ValueError(
                    'No entry is held for %s: %s cannot be cached there.'
                    % (uri, name))
            record['ids'][name] = ids_instance
            if lazy:
                record['lazy'].add(name)
            else:
                record['lazy'].discard(name)
            return ids_instance

    @staticmethod
    def ids_cache(uri, mode='r', dd_version=None):
        """IDS instances loaded from this case, shared by all its users.

        Keyed IDSName/occurrence. Empty and throwaway for a case never opened:
        it is only writable once an entry has been acquired for it.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            return record['ids'] if record is not None else {}

    @staticmethod
    def drop_cached_ids(base_names):
        """Forgets the cached instances of the IDS named, of every case.

        Keys are ``IDSName/occurrence`` with the base name as asked, so
        a name in `base_names` drops every occurrence of it, whatever
        the case. This is the preferences save's work: an instance
        read before the fast backend was switched on would otherwise
        keep being served from the cache, which `get()` consults
        before it ever asks which entry a read goes through. The
        instances themselves are not destroyed -- the views hold
        their own reference -- only the next ask re-reads. Returns
        how many entries were dropped.
        """
        with QVizDBEntryRegistry._lock:
            dropped = 0
            for record in QVizDBEntryRegistry._records.values():
                for name in [name for name in record['ids']
                             if name.split('/', 1)[0] in base_names]:
                    del record['ids'][name]
                    record['lazy'].discard(name)
                    dropped += 1
            return dropped

    @staticmethod
    def count(uri, mode='r', dd_version=None):
        """Number of references currently held on this case."""
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            return record['count'] if record is not None else 0

    @staticmethod
    def entry(uri, mode='r', dd_version=None):
        """The entry open for this case, None when nobody holds one.

        The only way to reach an entry without taking a reference: a caller that
        reads through it has to hold one, otherwise the entry it reads can be
        closed underneath it.
        """
        key = QVizDBEntryRegistry._key(uri, mode, dd_version)
        with QVizDBEntryRegistry._lock:
            record = QVizDBEntryRegistry._records.get(key)
            return record['entry'] if record is not None else None

    @staticmethod
    def live_entries():
        """The entries currently open, one per case."""
        with QVizDBEntryRegistry._lock:
            return [record['entry'] for record in QVizDBEntryRegistry._records.values()
                    if record['entry'] is not None]

    @staticmethod
    def known_cases():
        """The cases the registry holds something for, open or not."""
        with QVizDBEntryRegistry._lock:
            return list(QVizDBEntryRegistry._records.keys())

    @staticmethod
    def reset():
        """Forgets every entry without closing them; for tests only."""
        with QVizDBEntryRegistry._lock:
            QVizDBEntryRegistry._records = {}
