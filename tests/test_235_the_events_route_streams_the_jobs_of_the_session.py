# Copyright holders : Commissariat à l'Energie Atomique et aux Energies
# Alternatives (CEA), France; and Laboratory for Engineering Design - LECAD,
# University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C
# open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted
# upon downloading the software and/or exercising any of the rights granted
# under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The job events reach the page: `GET /api/events`, one stream per page.

Chantier « progression temps réel des appels MCP », phase 4. The loop
keeps a long call as a job (phase 3b) and the registry records every move
of it (phase 1); the transport is the SSE extension of viz_web: a
`GET /api/events` stream the page reads with `EventSource`, the events
named by the contract -- `job_started`, `job_progress`, `job_completed`,
`job_error` -- each carrying the six fields the contract names.

What the stream owes beyond the names, and what is pinned here:

* the fan-out: the registry's `drain_events` is destructive, so a stream
  that asked it directly would take the events away from every other
  stream of the same session -- one drainer per session fans what comes
  out to every open queue, and two pages both get every event;
* the backlog: the drainer runs only while a stream listens, so the
  events of a job that ran while the page was away stay in the registry
  and arrive when it comes back -- a reconnect reads the job it missed
  the end of;
* the fields: the six the contract names, and no more -- `result` and
  `error` stay in the registry, where `job_status` answers them;
* the refusal: a core that keeps no jobs is refused by name, the way
  every route of this server is.

The feed is pinned directly (no HTTP) and through the route. The route
tests drive the registry from the test thread while a worker reads the
stream -- the shape test_120's requests take, with no `qapp` pumping,
because nothing on this path touches a widget.
"""

import json
import queue
import threading
import time

from starlette.testclient import TestClient

from imasviz.VizAgent.jobs import JobRegistry

from viz_web.server import JobFeed, buildApp
from viz_web.web_session import WebSession

from test_120_viz_web_routes import FakeWindow, ScriptedLLM


class JobCore:
    """The core a route test serves: the job registry and nothing else --
    the events route reads the registry and no gesture."""

    def __init__(self):
        self.jobs = JobRegistry()


class NoJobsCore:
    """The core the refusal is asked of: no job registry at all."""


def build(tmp_path, core=None):
    session = WebSession(app=None, window=FakeWindow(),
                         core=core if core is not None else JobCore(),
                         client=ScriptedLLM([]),
                         shots_dir=str(tmp_path / 'shots'),
                         max_turns=8)
    return session


def _collect(box, count, timeout=5.0):
    """The events a feed's queue answers, `count` of them or what came
    before the deadline."""
    events = []
    deadline = time.monotonic() + timeout
    while len(events) < count and time.monotonic() < deadline:
        try:
            events.append(box.get_nowait())
        except queue.Empty:
            time.sleep(0.01)
    return events


def _readEvents(response, count, timeout):
    """The SSE events read off the stream: `count` of them, or what came
    before the deadline. The keepalive comments are skipped -- they are
    the stream's, not the session's."""
    events = []
    block = []
    deadline = time.monotonic() + timeout
    for line in response.iter_lines():
        # The deadline is checked on **every** line, keepalives included:
        # a stream that goes silent still sends its keepalive comment
        # every PING seconds, so the loop wakes at least that often and a
        # test that never reaches its count fails at the deadline instead
        # of hanging on a connection that has nothing left to say.
        if time.monotonic() > deadline:
            break
        if line.startswith(':'):
            continue  # the keepalive comment -- the stream's, not the job's
        if line == '':
            if block:
                name, data = 'message', None
                for item in block:
                    if item.startswith('event: '):
                        name = item[len('event: '):]
                    elif item.startswith('data: '):
                        data = json.loads(item[len('data: '):])
                events.append((name, data))
                block = []
                if len(events) >= count:
                    break
            continue
        block.append(line)
    return events


def streamJobEvents(session, drive, count, timeout=15.0):
    """Open `GET /api/events` on a worker, run `drive` against the
    session's registry once the stream is open, and answer the events
    read off. The worker reads the stream while the test thread drives
    the registry; a worker that never answers fails the wait here rather
    than hanging the suite."""
    client = TestClient(buildApp(session), base_url='http://t')
    box = {'ready': threading.Event(), 'done': threading.Event()}

    def _work():
        try:
            with client.stream('GET', '/api/events') as response:
                box['status'] = response.status_code
                box['content_type'] = response.headers.get('content-type', '')
                box['ready'].set()
                box['events'] = _readEvents(response, count, timeout)
        except BaseException as e:
            box['error'] = e
        finally:
            box['done'].set()

    thread = threading.Thread(target=_work, daemon=True)
    thread.start()
    if not box['ready'].wait(timeout):
        if 'error' in box:
            raise box['error']
        raise AssertionError('the stream did not open in %s s' % timeout)
    drive()
    if not box['done'].wait(timeout):
        raise AssertionError(
            'the stream did not answer %d events in %s s' % (count, timeout))
    thread.join(timeout=5)
    if 'error' in box:
        raise box['error']
    return box


# ------------------------------------------------------------- the feed

def test_the_feed_names_the_lifecycle_of_one_job():
    """`start` -> `job_started`, every move after it -> `job_progress`,
    `complete` -> `job_completed`: the registry carries the state of the
    job, not the move that brought it -- `running` is both the opening
    and the moves -- and the feed's seen set is what tells the two
    apart. The event carries the six fields of the contract."""
    registry = JobRegistry()
    feed = JobFeed(registry)
    box = feed.subscribe()
    job_id = registry.start('windowed_coupling')
    registry.progress(job_id, progress=45, message='the coupling is computed')
    registry.complete(job_id, {'figure': 'Plot1'})
    events = _collect(box, 3)
    assert [name for name, _ in events] == \
        ['job_started', 'job_progress', 'job_completed']
    _, event = events[1]
    assert event['job_id'] == job_id
    assert event['tool_name'] == 'windowed_coupling'
    assert event['status'] == 'running'
    assert event['progress'] == 45
    assert event['message'] == 'the coupling is computed'
    assert event['partial_data'] is None


def test_the_feed_names_the_failure():
    """`fail` closes the job as `job_error` -- the reason stays in the
    registry, where `job_status` answers it; the stream says that the
    job errored, and the read says why."""
    registry = JobRegistry()
    feed = JobFeed(registry)
    box = feed.subscribe()
    job_id = registry.start('windowed_coupling')
    registry.fail(job_id, ValueError(
        'the two series do not share one clock'))
    events = _collect(box, 2)
    assert [name for name, _ in events] == ['job_started', 'job_error']


def test_two_streams_both_receive_every_event():
    """The fan-out: `drain_events` is destructive -- a stream that asked
    the registry directly would take the events away from the other --
    so one drainer offers what comes to every open queue."""
    registry = JobRegistry()
    feed = JobFeed(registry)
    first = feed.subscribe()
    second = feed.subscribe()
    job_id = registry.start('windowed_coupling')
    registry.complete(job_id, {'figure': 'Plot1'})
    a = _collect(first, 2)
    b = _collect(second, 2)
    assert [name for name, _ in a] == ['job_started', 'job_completed']
    assert [name for name, _ in b] == [name for name, _ in a]


def test_events_kept_while_nobody_listens_arrive_when_one_returns():
    """The drainer runs only while a stream listens: the events of a job
    that ran while the page was away stay in the registry, and the page
    that comes back reads them -- a reconnect reads the job it missed
    the end of, rather than a progress bar stuck at the last move it
    saw. The thread stops when the last stream leaves: nothing drains
    the registry in the gap."""
    registry = JobRegistry()
    feed = JobFeed(registry)
    box = feed.subscribe()
    feed.unsubscribe(box)
    deadline = time.monotonic() + 2.0
    while feed._thread is not None and feed._thread.is_alive():
        assert time.monotonic() < deadline, \
            'the drainer is still running with no stream to serve'
        time.sleep(0.01)
    job_id = registry.start('windowed_coupling')
    registry.complete(job_id, {'figure': 'Plot1'})
    later = feed.subscribe()
    events = _collect(later, 2)
    assert [name for name, _ in events] == \
        ['job_started', 'job_completed']


# ------------------------------------------------------------- the route

def test_the_events_route_streams_a_job_lifecycle(tmp_path):
    """The whole shape over HTTP: the stream opens, the job the session
    keeps is named and fielded, and the payload carries the six fields
    of the contract -- and no more. `result` and `error` are not on the
    wire: the stream says what moved, `job_status` says what it made."""
    session = build(tmp_path)
    registry = session.core.jobs
    holder = {}

    def drive():
        holder['job_id'] = registry.start('windowed_coupling')
        registry.progress(holder['job_id'], progress=45,
                          message='the coupling is computed')
        registry.complete(holder['job_id'], {'figure': 'Plot1'})

    box = streamJobEvents(session, drive, 3)
    assert box['status'] == 200
    assert 'text/event-stream' in box['content_type']
    assert [name for name, _ in box['events']] == \
        ['job_started', 'job_progress', 'job_completed']
    _, payload = box['events'][1]
    assert payload == {'job_id': holder['job_id'],
                       'tool_name': 'windowed_coupling',
                       'status': 'running',
                       'progress': 45,
                       'message': 'the coupling is computed',
                       'partial_data': None}


def test_the_events_route_delivers_the_backlog_on_connect(tmp_path):
    """The job ran while no stream was open: its events waited in the
    registry -- the feed is built on the first stream -- and they arrive
    when the page opens, start first and close last."""
    session = build(tmp_path)
    registry = session.core.jobs
    job_id = registry.start('windowed_coupling')
    registry.complete(job_id, {'figure': 'Plot1'})

    def drive():
        pass  # nothing to drive: the events are already recorded

    box = streamJobEvents(session, drive, 2)
    assert [name for name, _ in box['events']] == \
        ['job_started', 'job_completed']


def test_two_pages_on_one_session_both_get_every_event(tmp_path):
    """Two streams on one session, one app: both pages are subscribed
    before the job runs, and both get it -- neither takes the events
    away from the other."""
    session = build(tmp_path)
    registry = session.core.jobs
    app = buildApp(session)
    boxes = []
    for _ in range(2):
        client = TestClient(app, base_url='http://t')
        box = {'ready': threading.Event(), 'done': threading.Event()}
        boxes.append(box)

        def _work(client=client, box=box):
            try:
                with client.stream('GET', '/api/events') as response:
                    box['ready'].set()
                    box['events'] = _readEvents(response, 2, 15.0)
            except BaseException as e:
                box['error'] = e
            finally:
                box['done'].set()

        thread = threading.Thread(target=_work, daemon=True)
        thread.start()
    for box in boxes:
        assert box['ready'].wait(15.0), 'a stream did not open'
    job_id = registry.start('windowed_coupling')
    registry.complete(job_id, {'figure': 'Plot1'})
    for box in boxes:
        assert box['done'].wait(15.0), 'a stream did not answer'
        if 'error' in box:
            raise box['error']
        assert [name for name, _ in box['events']] == \
            ['job_started', 'job_completed']


def test_the_route_refuses_by_name_when_the_core_keeps_no_jobs(tmp_path):
    """The refusal the house style owes: a core with no job registry is
    refused by name, before a feed is built -- a 500 that reads as a
    sentence, never a silence the page has to guess at."""
    session = build(tmp_path, core=NoJobsCore())
    client = TestClient(buildApp(session), base_url='http://t')
    response = client.get('/api/events')
    assert response.status_code == 500
    assert 'job registry' in response.json()['error']