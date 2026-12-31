# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under the CeCILL-C license.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
import logging
from functools import partial
import imas
from imas.dd_zip import dd_xml_versions
from packaging.version import Version
from PySide6.QtWidgets import QProgressBar
from imasviz.VizDataAccess.QVizIDSViewParser import QVizIDSViewParser
from imasviz.VizDataSource.QVizDBEntryRegistry import QVizDBEntryRegistry
from imasviz.VizDataSource import QVizZarrBackend


def caseLabel(uri):
    """Short human readable name for the case a source points to.

    Used in window titles and, when a figure mixes cases, leading the legend
    (or panel title) of each trace. Both URI spellings are understood: the parameter form
    (database=…;shot=…;run=…) and the path form (…/<db>/<dd>/<shot>/<run>).
    Falls back to the URI itself when neither can be read, so nothing is lost.

    The Access Layer 4 'legacy parameters' used to be read first, because that
    is what an AL4 entry was built from; nothing builds an entry from them any
    more, so the URI is the one place the case is spelled.
    """
    database, shot, run = _readCaseFromUri(uri)
    if database is None or shot is None:
        return uri
    return '{} {}.{}'.format(database, shot, 0 if run is None else run)


def _uriParameters(uri):
    """The `key=value` terms an IMAS URI carries after its question mark."""
    parameters = {}
    question = uri.find('?')
    if question != -1:
        for term in uri[question + 1:].split(';'):
            if '=' in term:
                key, value = term.split('=', 1)
                parameters[key] = value
    return parameters


def _readCaseFromUri(uri):
    parameters = _uriParameters(uri)

    if 'path' in parameters:
        parts = [part for part in parameters['path'].rstrip('/').split('/') if part]
        if len(parts) >= 4:
            return parts[-4], parts[-2], parts[-1]
        return None, None, None

    return (parameters.get('database'), parameters.get('shot'),
            parameters.get('run'))


def caseUri(backendId, user, database, shot, run, dataVersion, options=''):
    """Spell the URI of a case from the parameters the user gives.

    This is the inverse of `_readCaseFromUri`, and it is the only place that
    spells it. The Access Layer used to be asked for it through
    ``_al_lowlevel.al_build_uri_from_legacy_parameters``; that module is not in
    the Access Layer bindings this application runs on (IMAS-Python 2.3.0), so
    every call answered ``ImportError`` -- including the first statement of the
    *Export to IDS* handler and the command line's ``-u -d -s -r -b`` path. The
    spelling here is the one the Access Layer documents, and it is the one the
    cases on disk are opened with.

    `dataVersion` is the version of the **data**, not of the Access Layer: it
    becomes the directory the pulse is stored under,
    ``<database>/<version>/<shot>/<run>``, so a case written with the Access
    Layer's own major version lands where no reader looks for it.
    """
    backend = {13: 'hdf5', 12: 'mdsplus'}.get(backendId)
    if backend is None:
        raise ValueError('Unknown backend %r: HDF5 (13) or MDSplus (12).'
                         % (backendId,))
    if not dataVersion:
        raise ValueError('No data version given to build a case URI.')
    uri = 'imas:%s?user=%s;shot=%s;run=%s;database=%s;version=%s' % (
        backend, user, shot, run, database, dataVersion)
    if options:
        uri += ';' + options.lstrip(';')
    return uri


def hdf5PathUri(runFolderPath, options=''):
    """The URI of a local HDF5 case from the folder that holds its ``*.h5`` files.

    The **new** spelling, and the one the reference case is opened with in the
    tests: ``imas:hdf5?path=<runFolder>`` where the run folder is
    ``<imasdb>/<database>/<dataVersion>/<shot>/<run>``. Unlike `caseUri` it
    carries no derived parameter at all -- the path is the whole description of
    the case -- so a case moved on disk is a case the reader still finds, and
    the user is never shown a parameter set they would have to explain back to
    themselves. `caseUri` stays for the legacy fields and for MDS+, whose local
    form this stack spells only the parameter way.

    Empty folders are refused rather than opened, mirroring the refusal the
    legacy spelling gives for a missing version: an empty path is a case the
    reader finds, that it then refuses for no visible reason.
    """
    if not runFolderPath:
        raise ValueError('No case folder given to build a path URI.')
    uri = 'imas:hdf5?path=' + runFolderPath
    if options:
        uri += ';' + options.lstrip(';')
    return uri


# The node an IDS names the dictionary its data was written with. Asked through
# `list_all_occurrences`, it answers per occurrence without reading the IDS.
DD_VERSION_NODE = 'ids_properties/version_put/data_dictionary'


def _storedVersionFrom(error):
    """The on-disk dictionary version spelled in a major-mismatch refusal.

    The Access Layer's sentence is `On-disk data is stored in DD 3.35.0
    which has a different major version than the requested DD version
    (4.1.1)`; the first number is the version `convert_ids` has to start
    from. A message that does not spell it answers 'unknown' rather
    than guessing.
    """
    import re
    match = re.search(r'stored in DD ([0-9]+(?:\.[0-9]+)*)', str(error))
    return match.group(1) if match else 'unknown'


def dataVersionFromUri(uri):
    """The **data** version an URI spells, or None when it spells none.

    Both spellings carry it: `caseUri` writes `version=3`, and a path case lives
    under `<database>/<data version>/<shot>/<run>` -- so `.../west/3/54924/0`
    spells 3 as its third-last part. Only the major is kept here, which is what
    both spellings write and all the URI ever asks of it.
    """
    version = _uriParameters(uri).get('version')
    if version:
        return version.split('.')[0]
    if 'path' in _uriParameters(uri):
        parts = [part for part in _uriParameters(uri)['path'].rstrip('/').split('/')
                 if part]
        if len(parts) >= 4:
            return parts[-3]
    return None


def candidateDDVersions(uri):
    """Data dictionary versions to ask this case with, best guess first.

    An entry built from an URI with no `dd_version` settles on the version
    `IMAS_VERSION` names, or on the newest one the distribution bundles -- 4.1.1
    measured here with the variable unset -- and `DBEntry.get` then refuses every
    IDS of a case stored under another **major**: `RuntimeError: On-disk data is
    stored in DD 3.35.0 which has a different major version than the requested DD
    version (4.1.1)`. The major is therefore the one thing worth reading off the
    URI, and the newest dictionary inside it is the best first guess because
    IMAS-Python converts between minors of one major (measured: the reference
    case, written with 3.35.0, reads whole at 3.37.1 and at 3.42.2).
    """
    versions = sorted(dd_xml_versions(), key=Version)
    newest = {}
    for version in versions:
        newest[version.split('.')[0]] = version
    guesses = []
    major = dataVersionFromUri(uri)
    if major in newest:
        guesses.append(newest[major])
    if versions[-1] not in guesses:
        guesses.append(versions[-1])
    return guesses


class QVizIMASDataSource:

    # A source only ever reads a case; writing one happens through a separate
    # entry of its own (QVizExportToIDS.openForWriting), built at the data
    # dictionary the exported IDSs were read at and never shared with this one.
    MODE = 'r'

    # IMAS-Python can hand back a window on the file instead of a copy of it:
    # `get(..., lazy=True)` builds the IDS structure and reads a node when it is
    # first asked for. Measured on the reference case, the walk of `equilibrium`
    # occurrence 0 -- which is what a shot view costs -- answers **3,99 s and
    # +122,8 Mo** read whole against **0,10 s and +7,7 Mo** read lazily, for an
    # identical tree (7203 elements, 7030 leaves); `core_profiles` occurrence 0
    # answers 5,04 s / +115,4 Mo against 0,04 s / +2,6 Mo. Three IDSs held at
    # once cost +3,8 Mo lazily against +246,8 Mo read whole.
    #
    # The price is that a lazy instance is a window on the *open* file, so it
    # stops reading once the entry closes (see QVizDBEntryRegistry.cache_ids). A
    # shot view holds its own reference on the case for as long as its tree
    # shows nodes of it -- which is what `createEmptyIDSsTree` already does --
    # and the registry forgets a lazy instance with the entry that fed it.
    LAZY_READS = True

    def __init__(self, name, uri):
        self.generatedDataTree = None
        # The walks this source started and has not finished. A parser is a
        # QThread, and a QThread whose Python wrapper dies while it runs takes
        # the process with it: `generatedDataTree` alone is one slot, so a
        # second load would drop the reference on a walk still reading the case.
        self.runningParsers = set()
        self.progressBar = None
        self.name = name
        self.uri = uri
        # Pins the data dictionary used to open the entry. Left to None, the case
        # is asked which one it was written with (`pinToCaseDictionary`); an
        # explicit value here is never overruled.
        self.dd_version = None
        # Set by `pinToCaseDictionary` when the pin was already on the source:
        # an explicit pin is a deliberate choice, and `get` must not convert
        # around a refusal it produces. A pin the discovery itself settles
        # leaves it unset, which is what lets the fallback convert.
        self._explicit_dd_version = False

    @property
    def db_entry(self):
        """The entry open for this case, None while nobody holds one.

        Read through the registry instead of owned here: an entry built from an
        URI cannot be re-opened once closed, so a source keeping its own
        reference around ends up handing out a handle nobody can use.
        """
        return QVizDBEntryRegistry.entry(self.uri, self.MODE, self.dd_version)

    @property
    def data_entries(self):
        """IDS instances loaded from this case, shared with its other users.

        Keyed IDSName/occurrence. The dictionary belongs to the registry record,
        so it outlives both this source and the entry it was read through: an
        entry loads whole IDSs in memory. forget_case() drops it.
        """
        return QVizDBEntryRegistry.ids_cache(self.uri, self.MODE, self.dd_version)

    @staticmethod
    def build_uri(backend_id, shot, run, user_name, db_name, data_version,
                  options):
        """The URI of a case, spelled from the five parameters the user gives.

        It used to answer a pair, `(uri, legacy_attributes)`: under Access Layer
        4 an entry could not be built from an URI at all, only from those five
        numbers. The major version the Access Layer reports here has been 5 on
        every stack this application has run on (AL_VERSION is 5.7.1 on the
        stack of the README), so that second answer was always an empty dict,
        and nothing built an entry from it.
        """
        return caseUri(backend_id, user_name, db_name, shot, run, data_version,
                       options)
        

    def load(self, dataTreeView, IDSName, occurrence=0, sliceSelection=None,
             asynch=True):
        """Walk one occurrence of one IDS and let the view build its tree.

        The walk runs in the parser's own thread when `asynch` is asked for, and
        hands the shadow tree to the frame with a Qt event; it runs here when it
        is not. Measured, this method overrode its own argument with
        `asynch = False` and then handed the walk to a fresh `QThreadPool` per
        load -- a pool the caller never sees and cannot wait on -- so the walk
        was off-thread while its result was applied to the tree directly, from
        that thread, instead of through the event the parser posts for it.
        """
        self.progressBar = QProgressBar()
        self.progressBar.setWindowTitle("Loading '" + IDSName + "'...")

        self.progressBar.setMaximum(0)
        self.progressBar.setMinimum(0)
        self.progressBar.setGeometry(100, 150, 500, 25)
        self.progressBar.show()

        self.generatedDataTree = QVizIDSViewParser(self.uri, dataTreeView, IDSName,
                                                   occurrence, sliceSelection,
                                                   asynch)
        self.generatedDataTree.setProgressBar(self.progressBar)
        self.generatedDataTree.dataSource = self

        # The load belongs to the view that asked for it: the view says whether
        # it is already building this occurrence, and the walk tells it when it
        # is done, on the thread the finished signal is delivered on.
        dataTreeView.beginLoad(IDSName, occurrence)
        parser = self.generatedDataTree
        if asynch:
            self.runningParsers.add(parser)
            parser.finished.connect(partial(self._loadFinished, dataTreeView,
                                            IDSName, occurrence, parser))
            parser.start()
        else:
            try:
                parser.run()
            finally:
                dataTreeView.endLoad(IDSName, occurrence)

    def _loadFinished(self, dataTreeView, IDSName, occurrence, parser):
        """Take a finished walk off the list of the ones held alive.

        Delivered on the thread that owns the view, which is where the tree it
        built belongs. The walk is dropped here rather than when `load` returns:
        the call returns as soon as the thread is started, and a parser garbage
        collected mid-walk is a crash, not a bug report.

        The bar goes down here too, whatever the walk met. It used to be taken
        down by the walk itself on the failure paths, which lost the thread -- a
        window closed from the thread that does not own it never comes back from
        `close()`, and with it go `finished`, the parser and the record that this
        occurrence is still being loaded. An accepted walk has its bar closed by
        the frame once the tree is drawn; closing it again here is harmless.
        """
        parser.closeProgressBar()
        self.runningParsers.discard(parser)
        dataTreeView.endLoad(IDSName, occurrence)

    def createDBEntry(self, mode):
        """Builds an entry on this case and returns it; it is not kept here.

        An URI is the whole description of a case. The five numbers Access Layer
        4 needed instead -- `imas.DBEntry(backend_id, db_name, shot, run, user,
        version)` -- went with the branch that asked `getVersion()` for them; on
        every stack this application has run on that answer was 5, so that
        branch had been unreachable here for as long as the Access Layer
        bindings have been IMAS-Python's.
        """
        # A case may have been written with a data dictionary other than the
        # one the Access Layer loads by default; IMAS-Python refuses to read
        # an IDS across a DD major version, so the pin has to be given here.
        if self.dd_version:
            return imas.DBEntry(self.uri, mode, dd_version=self.dd_version)
        return imas.DBEntry(self.uri, mode)

    def createZarrEntry(self, mode):
        """Builds the fast Zarr backend's entry for this case; not kept here.

        The same case, the same pin, on the ``zarr_store=`` URI: the
        backend's monkeypatch routes the entry to the store, and the
        IDS named in ``Zarr_ids`` are read from it. The backend is
        installed first, once per process; a package that cannot be
        imported is a refusal the caller falls back from, not a
        traceback in the middle of a load.
        """
        if not QVizZarrBackend.ensureInstalled():
            raise ValueError(
                'The fast Zarr backend is switched on but the '
                'imas_zarr_backend package is not importable.')
        if self.dd_version:
            return imas.DBEntry(QVizZarrBackend.zarrUri(self.uri), mode,
                                dd_version=self.dd_version)
        return imas.DBEntry(QVizZarrBackend.zarrUri(self.uri), mode)

    def entryFor(self, IDSName, occurrence=0):
        """The entry a read of this occurrence goes through, and whether it is the Zarr one.

        The IDS named in ``Zarr_ids`` are read through the fast Zarr
        backend when it is switched on; everything else through the
        imas-core entry of `db_entry`, which is what `open()` took a
        reference on. The Zarr entry is acquired on first use and
        handed back by `close()`, and this occurrence is serialised
        into the store first when the store does not hold it yet.
        A backend that cannot be installed, serialised or opened is
        not a refusal of the read: the imas-core entry is answered
        instead, and the reason is named in the log of the case, so
        the switch never stops a load.
        """
        if not QVizZarrBackend.filtered(IDSName):
            return self.db_entry, False
        if not QVizZarrBackend.ensureInstalled():
            # The package is absent (or its install failed): the read
            # is imas-core's, and the absence is named once per case
            # rather than on every load.
            if QVizZarrBackend.noteUnavailable(self.uri):
                logging.getLogger(self.uri).error(
                    'The fast Zarr backend is switched on but the '
                    'imas_zarr_backend package is not importable; %s '
                    'occurrence %d of %s will be read through imas-core '
                    'instead.' % (IDSName, occurrence, self.uri))
            return self.db_entry, False
        try:
            QVizZarrBackend.ensureSerialized(self.uri, IDSName, occurrence)
            return QVizDBEntryRegistry.acquire_zarr(
                self.uri, self.MODE, self.dd_version,
                build=partial(self.createZarrEntry, self.MODE)), True
        except Exception as error:
            logging.getLogger(self.uri).error(
                'The fast Zarr backend cannot carry %s occurrence %d of %s '
                '(%s: %s); reading it through imas-core instead.'
                % (IDSName, occurrence, self.uri,
                   type(error).__name__, error))
            return self.db_entry, False

    def pinToCaseDictionary(self):
        """Opens this case at the data dictionary its own IDSs were written with.

        An entry built from an URI with no `dd_version` settles on the version
        `IMAS_VERSION` names, or on the newest one the distribution bundles --
        4.1.1 measured here, with the variable unset. `DBEntry.get` then refuses
        every IDS of a case stored under another **major**, while
        `list_all_occurrences` answers anyway: the shot view is built, the IDS
        names are coloured as holding data, and every load dies afterwards. That
        is how a real session reached the user -- a case of 2019 written with DD
        3.35.0, opened at 4.1.1, and `'NoneType' object has no attribute
        'metadata'` where the refusal should have been.

        The case answers the question for one price: asking a filled IDS for the
        `ids_properties/version_put/data_dictionary` node names the version each
        occurrence was written with, without reading the IDS (0,41 s for the four
        occurrences of `equilibrium` here; the other occurrences of the case may
        name other minors -- `magnetics` answers 3.35.0 and 3.37.0 -- and the
        first one found wins, IMAS-Python converting between minors of one major).
        That node can only be asked of an entry whose major already matches, so
        the major comes from the URI and the guess is probed.
        """
        if self.dd_version:
            # A pin handed to the source before it was opened: a deliberate
            # choice, which `get` must not second-guess with a conversion.
            self._explicit_dd_version = True
            return self.dd_version
        for candidate in candidateDDVersions(self.uri):
            version = self._probeCaseDictionary(candidate)
            if version:
                self.dd_version = version
                logging.getLogger(self.uri).info(
                    "Opening %s at data dictionary %s, the version its IDSs were "
                    "written with." % (self.uri, version))
                return version
        logging.getLogger(self.uri).warning(
            "Cannot ask %s which data dictionary it was written with: the case is "
            "opened at the version IMAS_VERSION names, or the newest bundled one. "
            "An IDS stored in another major version will be read converted, "
            "whole, to that version." % self.uri)
        return None

    def _probeCaseDictionary(self, candidate):
        """The dictionary the first filled IDS of this case names; else None.

        The names are asked of the candidate's factory, in the factory's own
        order, and an IDS the case does not hold answers without occurrences --
        measured: the whole inventory of the reference case costs 0,10 s that
        way, so stopping at the first filled one stays cheap.
        """
        try:
            entry = imas.DBEntry(self.uri, self.MODE, dd_version=candidate)
        except Exception:
            # A case that cannot be opened at all is refused by `open()`, which
            # carries the Access Layer's own sentence; guessing here would only
            # bury it.
            return None
        try:
            for idsName in imas.IDSFactory(candidate).ids_names():
                try:
                    _, versions = entry.list_all_occurrences(idsName, DD_VERSION_NODE)
                except Exception:
                    continue
                for version in versions:
                    if str(version):
                        return str(version)
            return None
        finally:
            entry.close()

    def open(self):
        """Takes a reference on the entry for this case, opening the case when
        nobody holds it yet. Must be paired with close().
        """
        try:
            # Before the registry key, not inside `buildEntry`: the record is
            # keyed by (uri, mode, dd_version), so a pin settled while the entry
            # was built would leave the case held under one key and looked up
            # under another.
            self.pinToCaseDictionary()
            QVizDBEntryRegistry.acquire(
                self.uri, self.MODE, self.dd_version, build=self.buildEntry)
            return 0
        except Exception as error:
            # The Access Layer's own sentence, carried as the reason of a
            # ValueError so the log panel of the case shows it. It used to be
            # printed on the console and re-raised bare, which left the panel
            # with a bare exception and the console with the only clue.
            raise ValueError("Cannot open %s: %s: %s"
                             % (self.uri, type(error).__name__, error))

    def buildEntry(self):
        """Builds the entry the registry will share, already usable.

        An entry built from an URI opens at construction and refuses a second
        open(); under Access Layer 4 it had to be opened explicitly, which is
        what this method's version test was for. It runs once per case, not
        once per IDS, which is what used to make the second IDS of a shot view
        fail.
        """
        return self.createDBEntry(self.MODE)

    def get(self, IDSName, occurrence):
        """Reads one IDS occurrence once, and hands the same instance to the next ask.

        A refusal is raised with what was asked, of which case, at which
        dictionary, and why. It used to be caught here -- `except BaseException`
        around the read, logged as a bare `str(e)` into the log panel of the
        *session* instead of the log of the case it belongs to -- after which the
        function returned None **and cached it**. The caller then died further
        away on that None, and the sentence the Access Layer had actually given
        sat one line above in a different log. Measured on the reference case,
        that is the whole path a real session took: `On-disk data is stored in DD
        3.35.0 which has a different major version than the requested DD version
        (4.1.1)` became `'NoneType' object has no attribute 'metadata'` at
        `QVizIDSViewParser.py:283`. An IDS the case does not hold answers the same
        way: `DataEntryException: IDS 'amns_data', occurrence 0 is empty.`

        One refusal is answered instead: a `RuntimeError` whose sentence
        says the on-disk data is stored in a different major version than
        the requested one, when the case was opened without an explicit
        pin. That is the state `IMAS_VERSION` unset leaves behind when
        the pin could not be asked (the URI spells no major and no probe
        answered): the occurrence is read whole at the version it was
        stored with and converted to the entry's version, and cached
        whole. An explicit pin keeps the refusal above -- converting
        around it would overrule a deliberate choice.
        """
        key = IDSName + "/" + str(occurrence)
        if key in self.data_entries:
            if QVizZarrBackend.filtered(IDSName):
                # The cache is consulted before the entry is chosen, so
                # this instance may have been read through imas-core,
                # before the backend was switched on. Saying so is what
                # lets a slow first load be told from a store that is
                # not being used.
                logging.getLogger(self.uri).info(
                    "Serving the cached %s occurrence %d of %s, read "
                    "before this ask; the Zarr backend carries this IDS, "
                    "so a fresh ask would come from the store."
                    % (IDSName, occurrence, self.uri))
            return self.data_entries[key]

        logging.getLogger(self.uri).info(
            "Loading '%s' with occurrence %s" % (IDSName, occurrence))
        entry, from_zarr = self.entryFor(IDSName, occurrence)
        if entry is None:
            raise ValueError("The case %s is not open: cannot read %s occurrence %d."
                             % (self.uri, IDSName, occurrence))
        try:
            ids_instance = entry.get(IDSName, occurrence,
                                     lazy=self.LAZY_READS)
        except Exception as error:
            if from_zarr:
                # Any refusal through the Zarr entry is the backend's
                # problem, not the case's: serialise it once more and
                # ask again, then read through imas-core rather than
                # refuse the load.
                ids_instance = self._getThroughZarrAgain(IDSName, occurrence,
                                                         entry)
            elif (isinstance(error, RuntimeError)
                  and 'different major version' in str(error)
                  and not self._explicit_dd_version):
                # The entry settled on a version of another major than the
                # one this IDS was stored with -- the pin could not be
                # asked, because the URI spells no major and no probe
                # answered. Convert instead of refusing: the whole
                # occurrence, at the on-disk version, then `convert_ids`
                # to the version the entry asked for. An explicit pin is
                # not converted around: the refusal below is its answer.
                ids_instance = self._readConverted(entry, IDSName, occurrence,
                                                   error)
                QVizDBEntryRegistry.cache_ids(self.uri, key, ids_instance,
                                              self.MODE, self.dd_version,
                                              lazy=False)
                return ids_instance
            else:
                raise ValueError("Cannot read %s occurrence %d of %s, opened at data "
                                 "dictionary %s: %s: %s"
                                 % (IDSName, occurrence, self.uri,
                                    entry.dd_version,
                                    type(error).__name__, error))
        QVizDBEntryRegistry.cache_ids(self.uri, key, ids_instance, self.MODE,
                                      self.dd_version, lazy=self.LAZY_READS)
        return ids_instance

    def _getThroughZarrAgain(self, IDSName, occurrence, entry):
        """One more try through the Zarr entry, then imas-core.

        Any refusal from the backend -- a ``KeyError`` for an
        occurrence the store does not hold, whatever the manifest
        said, or a ``DataEntryException`` for one it cannot serve --
        gets one more serialisation and one more ask. If that still
        refuses, the read falls back to the imas-core entry rather
        than refuse the load.
        """
        try:
            QVizZarrBackend.ensureSerialized(self.uri, IDSName, occurrence)
            return entry.get(IDSName, occurrence, lazy=self.LAZY_READS)
        except Exception as error:
            logging.getLogger(self.uri).error(
                'The fast Zarr backend still cannot carry %s occurrence %d '
                'of %s (%s: %s); reading it through imas-core instead.'
                % (IDSName, occurrence, self.uri,
                   type(error).__name__, error))
            core = self.db_entry
            if core is None:
                raise ValueError(
                    "The case %s is not open: cannot read %s occurrence %d."
                    % (self.uri, IDSName, occurrence))
            try:
                return core.get(IDSName, occurrence, lazy=self.LAZY_READS)
            except Exception as coreError:
                raise ValueError("Cannot read %s occurrence %d of %s, opened at data "
                                 "dictionary %s: %s: %s"
                                 % (IDSName, occurrence, self.uri,
                                    core.dd_version,
                                    type(coreError).__name__, coreError))

    def _readConverted(self, entry, IDSName, occurrence, error):
        """One occurrence read at its on-disk version, then converted.

        `convert_ids` refuses a lazy IDS (`NotImplementedError: IDS
        conversion is not implemented for lazy-loaded IDSs`), so the
        occurrence is read whole with `autoconvert=False` -- the only
        spelling that keeps it at the version it was stored with -- and
        then converted to `entry.dd_version`, the version the entry asked
        for (the one `IMAS_VERSION` names, or the newest bundled one
        when it does not). The caller caches the result whole, never
        lazy: a converted IDS is a copy in memory, not a window on the
        file. A failure of the re-read or of the conversion is a
        `ValueError` naming everything, and nothing is cached.
        """
        storedVersion = _storedVersionFrom(error)
        logging.getLogger(self.uri).warning(
            "Reading %s occurrence %d of %s whole at the version it was "
            "stored with (%s) and converting it to data dictionary %s: "
            "the case was opened without a pin, at a major version its "
            "IDSs were not written with." % (IDSName, occurrence, self.uri,
                                             storedVersion, entry.dd_version))
        try:
            stored = entry.get(IDSName, occurrence,
                               lazy=False, autoconvert=False)
            return imas.convert_ids(stored, entry.dd_version)
        except Exception as fallback:
            raise ValueError(
                "Cannot read %s occurrence %d of %s, opened at data "
                "dictionary %s, converting it from the version it was "
                "stored with: %s: %s (the plain read answered %s: %s)"
                % (IDSName, occurrence, self.uri, entry.dd_version,
                   type(fallback).__name__, fallback,
                   type(error).__name__, error))

    def remove_entry(self, IDSName, occurrence):
        key = IDSName + "/" + str(occurrence)
        if self.data_entries.get(key) is not None:
            del self.data_entries[key]

    def close(self):
        """Hands our reference back; whoever drops the last one closes the case.

        Nothing is remembered here: db_entry reads the registry, so the entry
        disappears from this source as soon as the last reference is gone.
        Keeping a closed entry around made the next open() try to re-open it,
        which IMAS-Python refuses for an entry built from an URI. The Zarr
        entry is given back the same way; releasing it when nobody took it
        is ignored, as `release` ignores an over-release.
        """
        QVizDBEntryRegistry.release(self.uri, self.MODE, self.dd_version)
        QVizDBEntryRegistry.release_zarr(self.uri, self.MODE, self.dd_version)

    def forget_case(self):
        """Forgets this case and the IDS instances loaded from it.

        A shot view calls it when it goes away, releasing the reference it held
        on the case. Until then the loaded IDSs stay in memory, as they did when
        each data source owned its own cache.
        """
        return QVizDBEntryRegistry.drop(self.uri, self.MODE, self.dd_version)

    def dataKey(self, vizTreeNode):
        """Defines the unique key attached to each data which can be plotted.
        """
        return self.name + "::" + self.uri + '::' + vizTreeNode.getPath() + '::' + str(vizTreeNode.getOccurrence())

    def dataKey2(self, figureKey):
        """Defines the unique key attached to a figure
        """
        return self.name + "::" + self.uri + '::' + str(figureKey)

    def getShortLabel(self):
        return caseLabel(self.uri)

    def getLongLabel(self):
        return "URI:" + self.uri

    def getKey(self):
        return self.getLongLabel()

    def getName(self):
        return self.getShortLabel()
