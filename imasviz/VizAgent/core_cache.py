# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""The persistent store of the analysis reads, and the three asks about it.

The gestures of ``core_analysis`` compute things a later ask may want again
-- a correlation, a spectrum, the events of a leaf -- and the reads they run
on are the expensive half of the computation. The helpers here are the seam
they use: ``_cacheKeyFor`` builds the deterministic key of one computation,
``_cacheGet`` answers a held result and ``_cachePut`` keeps a fresh one, and
none of the three ever costs the computation it serves -- a store that
cannot be opened is one named log line and a run without the cache, because
the cache is a convenience and an analysis refused for it is a refusal the
user did not ask for.

The three asks are the inspection the agent orchestrates its next computation
with: ``cache_list`` (the keys held, narrowed by operation or shot),
``cache_info`` (one key's metadata -- the arrays it holds with their shape
and dtype, the parameters of the computation, the dates -- without the
payload being loaded) and ``cache_stats`` (the state of the store). The two
first refuse by name when the store is not there -- an inspection with no
store is not an inspection -- while ``stats`` answers the state either way,
because "it is not there, here is why" is the state.
"""


class CacheOps:
    """The session's store of intermediate analysis data, and its three asks."""

    # -- the seam the analysis gestures use ----------------------------

    def _cacheStore(self):
        """The store, opened once per session, or None when it cannot be.

        The failure is named once in the log of the session and not retried
        per gesture: a session without the store runs its analyses as it did
        before the store existed, and the line says why nothing is kept.
        """
        if getattr(self, '_cacheTried', False):
            return getattr(self, '_cacheStoreRef', None)
        self._cacheTried = True
        self._cacheWhy = ''
        from imasviz.VizAgent.data_cache import (AnalysisCache,
                                                 CacheUnavailable)
        try:
            self._cacheStoreRef = AnalysisCache()
        except (CacheUnavailable, ValueError, OSError) as exc:
            self._cacheStoreRef = None
            self._cacheWhy = str(exc)
            self._logFor(
                [], 'the intermediate-data cache is unavailable: %s -- the '
                'analysis runs without it, and nothing is kept between '
                'runs.' % exc)
        return self._cacheStoreRef

    def _cacheKeyFor(self, operation, signals, uri=None, params=None,
                     shot=None):
        """The deterministic key of one computation, or None when the store
        is not there -- a gesture serves itself either way.

        `shot` names the shot label directly, for a computation over several
        cases (a campaign); left out, the label comes off `uri`.
        """
        if self._cacheStore() is None:
            return None
        from imasviz.VizAgent.data_cache import makeKey, shotLabelOf
        label = shot if shot is not None else shotLabelOf(uri)
        return makeKey(operation, signals, label, params)

    def _cacheGet(self, key):
        """The result one key holds, or None -- a miss, a store that is not
        there, and an entry that no longer reads are all the same answer:
        the computation runs. An entry that cannot be read is named and
        taken out, so the next ask of it recomputes instead of meeting the
        same corruption twice."""
        if not key:
            return None
        store = self._cacheStore()
        if store is None:
            return None
        try:
            return store.get(key)
        except Exception as exc:
            self._logFor(
                [], 'the cache entry "%s" could not be read (%s): it is '
                'taken out, and the computation runs again.' % (key, exc))
            try:
                store.remove(key)
            except Exception:
                pass
            return None

    def _cachePut(self, key, payload, operation='', signals=(), uri=None,
                  params=None, shot=None, summary=''):
        """Keep one fresh result under its key. A failure is named in the
        log of the session and costs the gesture nothing: the answer stands,
        the store simply did not keep it."""
        if not key:
            return
        store = self._cacheStore()
        if store is None:
            return
        try:
            _record, evicted = store.put(
                key, payload, operation=operation, signals=signals,
                shot=shot if shot is not None else '',
                params=params, summary=summary)
        except Exception as exc:
            self._logFor([], 'the cache could not keep "%s": %s' % (key, exc))
            return
        for gone in evicted:
            self._logFor(
                [], 'the cache budget took out "%s" -- least recently used.'
                % gone)

    # -- the three asks -------------------------------------------------

    def _requireCache(self):
        """The store, or a refusal naming why there is none."""
        store = self._cacheStore()
        if store is None:
            raise ValueError(
                'the intermediate-data cache is unavailable: %s -- there is '
                'nothing to inspect. On this node, "pip install --user lmdb" '
                'answers the missing package.'
                % (getattr(self, '_cacheWhy', '') or 'the store refused the '
                   'open'))
        return store

    def cache_list(self, operation=None, shot=None, limit=None):
        """The keys the store holds, most recently used first.

        `operation` and `shot` narrow by substring -- the shot filter answers
        ``54924`` for a key labelled ``54924_0``, which is how a shot is
        typed. `limit` caps the answer, 100 left out. Each entry carries the
        registry of its key -- operation, signals, shot, parameters, dates,
        size and the arrays it holds -- which is what lets the next
        computation be chosen without any of them being loaded.
        """
        store = self._requireCache()
        entries = store.entries(operation=operation, shot=shot,
                                limit=100 if limit is None else int(limit))
        return {'home': store.path, 'count': len(entries),
                'entries': entries}

    def cache_info(self, key):
        """The metadata of one key -- the arrays it holds with their shape
        and dtype, the parameters of the computation, the dates -- without
        the payload being loaded. A key the store does not hold is refused
        by name, the count of the entries it does hold among them."""
        store = self._requireCache()
        record = store.metadata(str(key))
        if record is None:
            held = len(store.entries())
            raise ValueError(
                'the cache holds no key "%s": %d %s stand%s.'
                % (key, held, 'entry' if held == 1 else 'entries',
                   '' if held == 0 else
                   ' -- inspect_cache(action="list") names them'))
        return record

    def cache_stats(self):
        """The state of the store: where it is, what it holds, the capacity
        it is kept under -- or, when there is no store, the line that says
        why and what answers it."""
        store = self._cacheStore()
        if store is None:
            return {'available': False, 'why': getattr(self, '_cacheWhy', ''),
                    'answer': 'pip install --user lmdb'}
        stats = store.stats()
        stats['available'] = True
        return stats