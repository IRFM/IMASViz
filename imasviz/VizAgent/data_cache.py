# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The session's persistent store of intermediate analysis data.

The analysis gestures of a run compute things a later ask may want again --
a correlation, a spectrum, the events of a leaf -- and the reads they run on
are the expensive half of the computation. This module keeps those results
on disk, between tool calls and between runs, so the second ask of the same
computation is a read and not a recomputation.

Four decisions shape it, and each is the shape the store needs rather than a
preference:

* **LMDB**, an embedded key-value database on disk: the results stay out of
  the RAM of the session (a session that kept every array it computed would
  grow until it met the node's memory), and a restart finds them where they
  were. The store is one environment under ``~/.imasviz/cache`` (``$HOME``
  holds the runtime state of the application), or ``$IMASVIZ_CACHE_HOME``
  when it is named -- the two databases inside it are ``data`` (the payloads)
  and ``meta`` (one JSON record per key, the registry the listing, the
  inspection and the eviction answer from).
* **Deterministic keys**, built without the caller: ``<operation>_<signals>
  _<shot>`` slugified -- ``correlation_magnetics_flux_loop_flux_data_
  magnetics_bpol_probe_field_data_54924_0`` -- plus, when the computation
  takes parameters beyond the signals, a short hash of them
  (``_p1a2b3c4d``), because two asks that differ in one parameter are two
  results and one key would answer the wrong one. Clarity over brevity: the
  key says what the entry holds by its own name, which is what lets an agent
  pick a series without reading it.
* **Lossless binary**, never text: a NumPy array goes through ``np.save``
  into an in-memory buffer (the ``.npy`` format keeps dtype and shape to the
  bit), anything else through pickle. A JSON round trip of a float64 array
  is a loss of precision the physics reads would notice.
* **LRU eviction**, because LMDB keeps no order of its own: the ``meta``
  registry carries the last access and the size of every entry, and a write
  that crosses the capacity (512 MiB by default, ``$IMASVIZ_CACHE_MAX_MB``)
  takes out the least recently used entries until the store is under it
  again. A read touches the entry it answers, so what is in use is what
  stays. No first-level memory cache is kept on purpose: ``functools``
  LRU cannot be told an entry was evicted, and an in-memory copy of the
  payloads is the RAM this store exists to keep free -- LMDB reads through
  its mmap are already the fast path.

A payload larger than the whole capacity is refused by name rather than
stored over the cap: eviction could not bring the store under a budget a
single entry breaks on its own.

The store is a convenience, not a precondition: the core opens it lazily and
runs without it when it cannot (``lmdb`` not installed, folder not
writable), naming the reason once in the log of the session.
"""

import hashlib
import io
import json
import os
import pickle
import re
import time
import unicodedata

import numpy as np

# The two magics a stored blob starts with: the ``.npy`` buffer of an array,
# or the pickle of everything else. The magic is what lets a blob be read
# back without a second registry saying which it is.
NPY_MAGIC = b'NPY1'
PKL_MAGIC = b'PKL1'

DEFAULT_MAX_BYTES = 512 * 1024 * 1024
CACHE_HOME_ENV = 'IMASVIZ_CACHE_HOME'
CACHE_MAX_MB_ENV = 'IMASVIZ_CACHE_MAX_MB'

# The headroom over the capacity the data database maps: LMDB grows its file
# on demand and refuses a write past ``map_size``, so the mapping carries the
# capacity plus room for a write in flight.
_DATA_HEADROOM = 64 * 1024 * 1024
_META_MAP_SIZE = 16 * 1024 * 1024


class CacheUnavailable(RuntimeError):
    """The store cannot be opened, in the words that say why.

    Raised when ``lmdb`` is not installed or the folder refuses the open. The
    core turns it into one named log line and runs without the cache; the
    inspection tool refuses by it, because an inspection with no store is not
    an inspection.
    """


def cacheHome():
    """The folder the store lives in: ``$IMASVIZ_CACHE_HOME`` when named,
    ``~/.imasviz/cache`` when not. Read when asked, not at import: a test
    points it at a folder of its own."""
    named = os.environ.get(CACHE_HOME_ENV, '').strip()
    if named:
        return os.path.expanduser(named)
    return os.path.join(os.path.expanduser('~'), '.imasviz', 'cache')


def cacheCapacityBytes():
    """The capacity an eviction keeps the store under, in bytes:
    ``$IMASVIZ_CACHE_MAX_MB`` when named, 512 MiB when not."""
    named = os.environ.get(CACHE_MAX_MB_ENV, '').strip()
    if not named:
        return DEFAULT_MAX_BYTES
    try:
        megabytes = float(named)
    except ValueError:
        raise ValueError(
            '%s is %r, which is not a number of megabytes: the capacity of '
            'the cache is a number, as in %s=512.'
            % (CACHE_MAX_MB_ENV, named, CACHE_MAX_MB_ENV))
    if megabytes <= 0:
        raise ValueError(
            '%s is %g: the capacity of the cache must be greater than zero.'
            % (CACHE_MAX_MB_ENV, megabytes))
    return int(megabytes * 1024 * 1024)


def slugify(text):
    """One readable word per spelling: lower case, ``_`` for every run of
    characters that is not a letter or a digit, no run at either end.

    The bracket of an array of structures is part of its spelling and stays
    as a word: ``magnetics.flux_loop[3].flux.data`` slugs to
    ``magnetics_flux_loop_3_flux_data``, so two elements of one family are
    two keys and neither carries a letter that means nothing outside the
    path it came from. Accents fold rather than vanish -- a word spelled
    ``ÉCHOC`` is the word ``echoc``, not a hole beside it."""
    text = str(text or '')
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace('[', '_').replace(']', '')
    text = re.sub(r'[^0-9a-z]+', '_', text.lower())
    return text.strip('_')


def shotLabelOf(uri):
    """The shot-and-run a case URI names, for the key's last word.

    An HDF5 URI ends in the run under the shot (``.../west/3/54924/0``), so
    the last two numeric components are the pair that identifies the pulse --
    ``54924_0``. An UDA URI answers its shot through its own query words. A
    URI neither of those shapes answers is slugged whole: the label is
    deterministic per case, which is all a key needs it to be.
    """
    text = str(uri or '').strip()
    if not text:
        return 'unknown_case'
    found = re.search(r'[?&]shot=(\d+)', text)
    if found:
        return found.group(1)
    if 'path=' in text:
        path = text.split('path=', 1)[1].split('&', 1)[0]
        parts = [part for part in path.split('/') if part]
        digits = []
        for part in reversed(parts):
            if part.isdigit():
                digits.insert(0, part)
            else:
                break
        if digits:
            return '_'.join(digits[-2:])
        if parts:
            return slugify(parts[-1])
    return slugify(text)


def makeKey(operation, signals, shot, params=None):
    """The deterministic key of one computation: ``<operation>_<signals>
    _<shot>``, slugified, plus a short hash of `params` when they are given.

    The signals keep their order -- a correlation of A against B is not the
    key of the correlation of B against A, and the two answers carry opposite
    lags. The hash is what keeps two asks that differ in one parameter
    (a band, a threshold, an element) under two keys: the parameters do not
    ride in the clear because a key that spelled every threshold is no longer
    a name an agent can read, and without them two computations that answer
    differently would share one entry.
    """
    parts = [slugify(operation)]
    for signal in (signals or []):
        slug = slugify(signal)
        if slug:
            parts.append(slug)
    label = slugify(shot)
    if label:
        parts.append(label)
    key = '_'.join(parts)
    if params:
        canonical = json.dumps(params, sort_keys=True, default=str)
        key += '_p' + hashlib.sha256(
            canonical.encode('utf-8')).hexdigest()[:8]
    return key


def dumps(payload):
    """The lossless binary of one payload: the ``.npy`` buffer of an array,
    the pickle of everything else.

    ``allow_pickle=False`` on the array side is the point of the ``.npy``
    road: an array of numbers stores as numbers, and a payload that is not
    one never reaches that road at all.
    """
    if isinstance(payload, np.ndarray):
        buffer = io.BytesIO()
        np.save(buffer, payload, allow_pickle=False)
        return NPY_MAGIC + buffer.getvalue()
    return PKL_MAGIC + pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)


def loads(blob):
    """The payload a ``dumps`` blob was written from."""
    if blob.startswith(NPY_MAGIC):
        return np.load(io.BytesIO(blob[len(NPY_MAGIC):]), allow_pickle=False)
    return pickle.loads(blob[len(PKL_MAGIC):])


def describeArrays(payload):
    """What the arrays of one payload are, for the registry: one row per
    array the payload holds or is made of (one level deep), each with its
    shape and dtype.

    The inspection answers the shape and the type of what a key holds without
    loading the data, and this is the half of the record that says it: a
    registry that only knew sizes could not tell a 4000-sample curve from a
    4000-element profile without reading either.
    """
    rows = []

    def one(where, value):
        if isinstance(value, np.ndarray):
            rows.append({'where': where,
                         'shape': list(value.shape),
                         'dtype': str(value.dtype)})

    if isinstance(payload, np.ndarray):
        one('value', payload)
    elif isinstance(payload, dict):
        for name, value in payload.items():
            one(str(name), value)
    elif isinstance(payload, (list, tuple)):
        for index, value in enumerate(payload):
            one('[%d]' % index, value)
    return rows


class AnalysisCache:
    """One LMDB environment: the payloads, and the registry beside them.

    Two databases inside one environment, so a write of a payload and the
    record of it are one transaction and the registry never answers an entry
    whose data is not there (or the reverse -- a payload without a record is
    answered, and a record without a payload is a miss).
    """

    def __init__(self, path=None, max_bytes=None):
        try:
            import lmdb
        except ImportError:
            raise CacheUnavailable(
                'the intermediate-data cache needs the "lmdb" package, which '
                'is not installed: on this node, "pip install --user lmdb" '
                'answers it. Until then the analysis runs without the cache '
                '-- nothing is refused for it, nothing is kept either.')
        self.path = os.path.abspath(str(path or cacheHome()))
        self.max_bytes = int(max_bytes
                              if max_bytes is not None
                              else cacheCapacityBytes())
        if self.max_bytes <= 0:
            raise ValueError(
                'the capacity of the cache is %d bytes: it must be greater '
                'than zero.' % self.max_bytes)
        try:
            os.makedirs(self.path, exist_ok=True)
            # Measured on this node's lmdb (LMDB 0.9.36): `readahead` is a
            # keyword of the open, `commit` is not -- a write is atomic and
            # a process restart finds it; only an OS crash can lose one.
            # And the default `max_dbs` answers `MDB_DBS_FULL` on the first
            # named database: the environment is told, up front, that it
            # holds named databases -- the main one and the two here.
            self._env = lmdb.open(
                self.path, subdir=True, map_size=self.max_bytes
                + _DATA_HEADROOM, readahead=False, max_dbs=8)
        except (OSError, lmdb.Error) as exc:
            raise CacheUnavailable(
                'the cache folder %s refuses the store: %s' % (self.path, exc))
        self._data = self._env.open_db(b'data')
        self._meta = self._env.open_db(b'meta')

    # -- the write side ------------------------------------------------

    def put(self, key, payload, operation='', signals=(), shot='',
            params=None, summary=''):
        """Store one payload under one key, and answer ``(record, evicted)``.

        `record` is the registry entry written (the inspection reads it back
        without touching the payload); `evicted` names the keys the budget
        took out to keep the store under its capacity. An entry already held
        under the same key is overwritten: the record keeps its creation
        date, and the payload becomes the one just computed.
        """
        blob = dumps(payload)
        if len(blob) > self.max_bytes:
            raise ValueError(
                'the payload of "%s" is %d bytes and the cache holds %d: a '
                'single entry larger than the whole capacity cannot be '
                'evicted into the budget, so it is refused rather than '
                'stored. Name a larger %s=%d, or do not cache this '
                'computation.'
                % (key, len(blob), self.max_bytes, CACHE_MAX_MB_ENV,
                   self.max_bytes // (1024 * 1024)))
        kb = str(key).encode('utf-8')
        now = time.time()
        with self._env.begin(write=True) as tx:
            record = self._recordOf(tx, kb)
            if record is None:
                record = {'key': str(key), 'created': now}
            record.update({
                'operation': str(operation or ''),
                'signals': [str(s) for s in (signals or [])],
                'shot': str(shot or ''),
                'params': json.loads(json.dumps(params, default=str))
                if params else {},
                'last_access': now,
                'bytes': len(blob),
                'format': 'npy' if blob.startswith(NPY_MAGIC) else 'pickle',
                'arrays': describeArrays(payload),
                'summary': str(summary or ''),
            })
            tx.put(kb, blob, db=self._data)
            tx.put(kb, json.dumps(record).encode('utf-8'), db=self._meta)
            evicted = self._enforceBudget(tx, keep=str(key))
        return record, evicted

    def remove(self, key):
        """Take one entry out, payload and record alike. True when the
        payload was there."""
        kb = str(key).encode('utf-8')
        with self._env.begin(write=True) as tx:
            had = tx.delete(kb, db=self._data) is not None
            tx.delete(kb, db=self._meta)
            return had

    def clear(self):
        """Take every entry out. The count that went."""
        with self._env.begin(write=True) as tx:
            keys = list(tx.cursor(self._data).key_list())
            for kb in keys:
                tx.delete(kb, db=self._data)
                tx.delete(kb, db=self._meta)
            return len(keys)

    # -- the read side -------------------------------------------------

    def get(self, key):
        """The payload of one key, or None -- and the entry's last access
        moves to now, which is the half of the LRU that a read answers for."""
        kb = str(key).encode('utf-8')
        with self._env.begin() as tx:
            blob = tx.get(kb, db=self._data)
        if blob is None:
            return None
        payload = loads(blob)
        with self._env.begin(write=True) as tx:
            raw = tx.get(kb, db=self._meta)
            if raw is not None:
                record = json.loads(raw.decode('utf-8'))
                record['last_access'] = time.time()
                tx.put(kb, json.dumps(record).encode('utf-8'), db=self._meta)
        return payload

    def metadata(self, key):
        """The registry entry of one key, without its payload: None when the
        key is not held."""
        kb = str(key).encode('utf-8')
        with self._env.begin() as tx:
            raw = tx.get(kb, db=self._meta)
        return json.loads(raw.decode('utf-8')) if raw is not None else None

    def entries(self, operation=None, shot=None, limit=None):
        """The registry entries, most recently used first.

        `operation` and `shot` narrow by substring, case-folded -- the shot
        filter answers ``54924`` for a key labelled ``54924_0``, which is how
        a shot is typed. `limit` caps the answer, left out meaning all of
        them.
        """
        with self._env.begin() as tx:
            raws = [value for _key, value in tx.cursor(self._meta)]
        records = [json.loads(raw.decode('utf-8')) for raw in raws]
        if operation:
            needle = str(operation).lower()
            records = [r for r in records
                       if needle in r.get('operation', '').lower()]
        if shot:
            needle = str(shot).lower()
            records = [r for r in records
                       if needle in r.get('shot', '').lower()]
        records.sort(key=lambda r: r.get('last_access', 0.0), reverse=True)
        if limit is not None:
            records = records[:int(limit)]
        return records

    def stats(self):
        """The state of the store: where it is, what it holds, the capacity
        it is kept under, and the entries per operation."""
        records = self.entries()
        by_operation = {}
        for record in records:
            name = record.get('operation') or '(unnamed)'
            by_operation[name] = by_operation.get(name, 0) + 1
        return {
            'home': self.path,
            'entries': len(records),
            'total_bytes': sum(r.get('bytes', 0) for r in records),
            'max_bytes': self.max_bytes,
            'by_operation': by_operation,
        }

    def close(self):
        """Close the environment. The store keeps its payloads: the next
        open finds them where they were."""
        self._env.close()

    # -- the budget ----------------------------------------------------

    def _recordOf(self, tx, kb):
        raw = tx.get(kb, db=self._meta)
        return json.loads(raw.decode('utf-8')) if raw is not None else None

    def _enforceBudget(self, tx, keep=None):
        """Evict the least recently used entries until the store is under
        its capacity, and answer the keys that went.

        The entry just written is the newest thing in the store and the one
        the caller asked for, so it is never the one taken out -- `keep`
        names it, and a store whose only entry breaks the budget on its own
        was already refused at the write, not evicted here.
        """
        records = []
        for _key, raw in tx.cursor(self._meta):
            records.append(json.loads(raw.decode('utf-8')))
        total = sum(r.get('bytes', 0) for r in records)
        if total <= self.max_bytes:
            return []
        records.sort(key=lambda r: (r.get('last_access', 0.0),
                                    r.get('created', 0.0)))
        evicted = []
        for record in records:
            if total <= self.max_bytes:
                break
            if record.get('key') == keep:
                continue
            kb = str(record.get('key', '')).encode('utf-8')
            tx.delete(kb, db=self._data)
            tx.delete(kb, db=self._meta)
            total -= record.get('bytes', 0)
            evicted.append(record.get('key'))
        return evicted