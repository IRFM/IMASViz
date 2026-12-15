# Copyright holders : Commissariat à l’Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.

# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************

"""One record per long tool call, and the events its surfaces read.

A tool call that takes minutes must not leave the surface that asked with
nothing to show while it runs and no way to ask again once it has: the
`GuiDispatcher` already answers a wait that ran out with "the gesture is
still running there and must not be asked again", and today that result has
nowhere to land. The registry is that landing place. `start` hands back a
`job_id`, `progress` and the terminal `complete` / `fail` move the job and
append the event a page or a transcript reads, `get` answers the record as
it stands, and `drain_events` takes the events no surface has taken yet.

It is plain Python on purpose -- a `threading.Lock` and a list, no Qt --
because the threads that meet here do not share an event loop: the gesture
runs on the GUI thread (the dispatcher puts it there), a worker may compute
off it, and a stream thread drains the events for a page. A Qt signal would
belong to the thread that built it; a lock belongs to nobody.

The events carry the shape the surfaces agree on -- `job_id`, `tool_name`,
`status`, `progress`, `message`, `partial_data`, plus `result` or `error` on
the two terminal ones -- and the event list is bounded: a job nobody drains
must not grow the process. Past the bound the oldest event is the one
dropped; the record itself stays whole, because it is appended to by the
same calls that append the events, and the record is the authority `get`
answers.
"""

import threading
import time
import uuid
from collections import deque

RUNNING = 'running'
COMPLETED = 'completed'
ERROR = 'error'

EVENT_BOUND = 1000


class JobRegistry:
    """The jobs of one session, and the events none of its surfaces took.

    Built once per session and held by whoever drives the long calls; asked
    from any thread. A refusal is a `ValueError` with the reason in words:
    an unknown job, and a job that is already closed, are both named.
    """

    def __init__(self, event_bound=EVENT_BOUND):
        self._lock = threading.Lock()
        self._jobs = {}
        self._events = deque(maxlen=event_bound)

    # -- the lifecycle ------------------------------------------------------

    def start(self, tool_name, params=None):
        """Open a job for `tool_name` and answer its `job_id`.

        The job stands at `running` from this call until `complete` or
        `fail` closes it; the opening is an event like every move of the
        job is. `params` rides in the record only -- what a surface wants to
        say the call was asked with -- and is never read back here.
        """
        job_id = uuid.uuid4().hex
        record = {'job_id': job_id,
                  'tool_name': tool_name,
                  'status': RUNNING,
                  'progress': None,
                  'message': None,
                  'partial_data': None,
                  'result': None,
                  'error': None,
                  'params': params,
                  'started_at': time.time(),
                  'finished_at': None}
        with self._lock:
            self._jobs[job_id] = record
            self._append(record)
        return job_id

    def progress(self, job_id, progress=None, message=None,
                 partial_data=None):
        """Move a running job and say so.

        A field named `None` is left as it was: an event says what the call
        moved, not what it did not. The move is an event carrying the whole
        state the job holds after it, so a surface that joins the stream
        mid-job reads the same picture a fresh one does.
        """
        with self._lock:
            record = self._job(job_id)
            self._open_for(record, 'moved')
            if progress is not None:
                record['progress'] = progress
            if message is not None:
                record['message'] = message
            if partial_data is not None:
                record['partial_data'] = partial_data
            self._append(record)

    def complete(self, job_id, result=None):
        """Close a job as `completed`, carrying its `result`."""
        with self._lock:
            record = self._job(job_id)
            self._open_for(record, 'completed')
            record['status'] = COMPLETED
            record['result'] = result
            record['finished_at'] = time.time()
            self._append(record)

    def fail(self, job_id, error):
        """Close a job as `error`, naming the `error` that closed it.

        The `message` of the record becomes the error text too: the
        stream carries the six fields of the contract and `message` is
        the one a card reads, so a job that closed as `error` wearing
        the message of its last move would show the flag and say
        nothing of why. `job_status` still answers `error` whole.
        """
        with self._lock:
            record = self._job(job_id)
            self._open_for(record, 'failed')
            record['status'] = ERROR
            record['error'] = str(error)
            record['message'] = str(error)
            record['finished_at'] = time.time()
            self._append(record)

    # -- what a surface reads -------------------------------------------------

    def get(self, job_id):
        """The record of one job as it stands, a copy of it.

        The copy is shallow and whole enough for a surface: a page reads the
        state, it does not move the job. An unknown job is refused by name.
        """
        with self._lock:
            return dict(self._job(job_id))

    def drain_events(self):
        """Every event no surface has taken yet, in order, and nothing left.

        A stream asks this on a timer and sends what comes; a second drain
        answers the events that arrived since, never the ones already sent.
        """
        with self._lock:
            events = list(self._events)
            self._events.clear()
        return events

    # -- internals -------------------------------------------------------------

    def _job(self, job_id):
        record = self._jobs.get(job_id)
        if record is None:
            raise ValueError('the job registry holds no job %s: it was '
                             'never started here, or the session that '
                             'started it is gone.' % (job_id,))
        return record

    def _open_for(self, record, what):
        if record['status'] != RUNNING:
            raise ValueError('job %s is %s, so it cannot be %s: a job is '
                             'closed once, by complete or by fail.'
                             % (record['job_id'], record['status'], what))

    def _append(self, record):
        event = {'job_id': record['job_id'],
                 'tool_name': record['tool_name'],
                 'status': record['status'],
                 'progress': record['progress'],
                 'message': record['message'],
                 'partial_data': record['partial_data']}
        if record['status'] == COMPLETED:
            event['result'] = record['result']
        elif record['status'] == ERROR:
            event['error'] = record['error']
        self._events.append(event)