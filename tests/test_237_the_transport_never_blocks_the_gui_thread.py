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
"""Phase 6 -- the contract on the real stack: threads, sockets, page.

test_231 to test_234 pin the contract on stand-ins: the registry, the
reports, the loop's threshold on a dispatcher that is a stand-in. This
file takes the stand-ins off the three places where the contract travels
for real -- the `GuiDispatcher`'s queue (the gesture on the GUI thread,
the caller on a worker), the session's own stack (`WebSession`), and the
wire (uvicorn on a loopback socket, httpx as the page) -- and pins what
only the real shapes can say:

* the threshold is the wait a call is given -- an option of the
  dispatcher's `call`, not a constant the loop carries. It is pinned
  with a value that is not the production one (0.25 s against the
  300 s of the run), the way an options test has to: a gesture that
  answers under the wait answers plainly, and one that outlives it
  wears the timeout -- so a read of the option is told apart from the
  refusal the default would wear;
* the started shape on the real dispatcher: the wait runs out while
  the gesture is on the GUI thread, the caller is released with the
  started answer, and the GUI thread goes on serving its queue -- the
  guard's read goes behind the gesture in the queue and is served once
  the gesture finished, in order. The transport never blocked the GUI
  thread; it waited its turn there, the way production waits when a
  gesture outlives the wait;
* the whole page's path over a real server: the turn runs, the job
  opens, its progress and its completion travel the SSE stream while
  the GUI thread is inside the gesture -- the feed and the route asked
  nothing of it, which is what « the transport never blocks the GUI
  thread » means, and it is pinned by the receipt stamps of the stream
  against the gesture's own -- and `job_status` answers the record over
  the wire, the figure lifted to the top the way the grounding reads it.

The threading shape is the one test_101 and test_119 take: the test
thread owns the ``qapp`` and pumps it -- it is the GUI thread, the one
the `GuiDispatcher` was built on -- and every caller (the loop, the
page, the tool button) is a worker that does not pump. The gesture runs
where the contract puts it: on the GUI thread, inside
``processEvents``. The session of the end-to-end test carries the short
wait on its loop alone -- the session's own calls (the figure
inventory, the end of the turn) keep the dispatcher they were built
with, so only the gestures of the contract take the short wait.
"""

import asyncio
import contextlib
import inspect
import json
import socket
import threading
import time

import httpx
import pytest
import uvicorn

from PySide6.QtCore import Qt

from imasviz.VizAgent.agent import AgentLoop
from imasviz.VizAgent.core_jobs import JobOps
from imasviz.VizAgent.dispatcher import GuiDispatcher
from imasviz.VizAgent.jobs import COMPLETED, JobRegistry
from imasviz.VizAgent.llm_client import LLMResponse

from viz_web.server import _plotlyJsPath, buildApp
from viz_web.web_session import WebSession

from test_120_viz_web_routes import FakeWindow, ScriptedLLM

URI = 'imas:hdf5?path=/data/west/3/65930/0'
PATH = 'magnetics.b_field_pol_probe[0].data'
PATH_B = 'summary.global_quantities.ip'

# The offered spelling of the long gesture: `windowed_coupling` is a
# member of the `analyze_signal` group, not a tool of its own -- the
# loop opens the job for the GESTURE (`gestureOf`), and the model is
# answered in the vocabulary it was offered.
COUPLING_CALL = {'action': 'coupling', 'uri': URI, 'path': PATH,
                 'path_b': PATH_B}
FIGURE_KEY = 'Plot1'


class CouplingCore(JobOps):
    """The core of the integration tests: the real job registry (the
    one a session keeps, `JobOps` giving it the `job_status` read), the
    one long gesture of the contract, and the timeline its moves stamp.

    The gesture reports through the writer it was handed, holds the GUI
    thread for ``hold`` seconds -- the shape of a call the wait runs out
    on -- and answers. Every move stamps the monotonic instant and the
    thread that made it: the pins read the timeline to tell where the
    gesture ran (the GUI thread, the pumping one), when the wait ran out
    (against the gesture's own instants), and when the stream received
    what the registry recorded (against the gesture's finish -- the
    transport delivered it while the GUI thread was still inside).
    """

    def __init__(self, hold=1.0,
                 reports=((20, 'reading the first series'),
                          (55, 'the coupling is computed'))):
        self.jobs = JobRegistry()
        self.hold = hold
        self.reports = tuple(reports)
        self.timeline = []
        self.gestures = 0

    def list_windows(self):
        self.timeline.append(('list_windows', time.monotonic(),
                              threading.get_ident()))
        return []

    def windowed_coupling(self, uri, path, path_b, method='rolling',
                          figure_key=None, progress=None, **kwargs):
        self.gestures += 1
        self.timeline.append(('gesture_entered', time.monotonic(),
                              threading.get_ident()))
        if progress is not None:
            for percent, message in self.reports:
                progress(percent, message)
        if self.hold:
            time.sleep(self.hold)
        self.timeline.append(('gesture_finished', time.monotonic(),
                              threading.get_ident()))
        answer = {'method': method, 'max': 0.9}
        if figure_key:
            answer['figure'] = figure_key
        return answer

    # -- reading the timeline ------------------------------------------------

    def has(self, what):
        return any(name == what for name, _moment, _thread
                   in self.timeline)

    def at(self, what):
        """The instant of the FIRST `what` move, named if there is none."""
        for name, moment, _thread in self.timeline:
            if name == what:
                return moment
        raise AssertionError('nothing named %s was stamped' % what)

    def lastAt(self, what):
        """The instant of the LAST `what` move, named if there is none."""
        moments = [moment for name, moment, _thread in self.timeline
                   if name == what]
        if not moments:
            raise AssertionError('nothing named %s was stamped' % what)
        return moments[-1]

    def threadOf(self, what):
        for name, _moment, ident in self.timeline:
            if name == what:
                return ident
        raise AssertionError('nothing named %s was stamped' % what)


class ShortWaitDispatcher(GuiDispatcher):
    """The real dispatcher with a wait that is not the production one.

    The loop asks `call` without naming a timeout, so the default the
    call is given is what the threshold reads -- here 0.3 s against the
    300 s of the run, and the gesture of the test outlives it the way a
    minutes-long coupling outlives the production wait. Everything else
    is the real dispatcher: the same queue, the same delivery on the
    thread it was built on, the same `TimeoutError` that names the wait.
    The timeouts it wore are kept with their instants -- the pin that
    reads when the wait ran out reads them against the gesture's own.
    """

    WAIT = 0.3

    def __init__(self):
        super(ShortWaitDispatcher, self).__init__()
        self.timeouts = []

    def call(self, function, timeout=None):
        if timeout is None:
            timeout = self.WAIT
        try:
            return GuiDispatcher.call(self, function, timeout=timeout)
        except TimeoutError:
            self.timeouts.append(time.monotonic())
            raise


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """The session keeps the prompt history and the reports under
    ``$HOME/.imasviz``; ``HOME`` is pointed at the test's own folder so
    a run never writes into the user's real one -- the pattern test_234
    keeps."""
    monkeypatch.setenv('HOME', str(tmp_path))


def pumpUntil(qapp, condition, timeout=20.0):
    """Pump `qapp` from this thread until `condition()` answers -- the
    pump is what delivers the dispatcher's queue on this thread, the GUI
    thread of the test. A run that outlives `timeout` is a hang, and the
    timeout is named rather than waiting for the whole pytest cap."""
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(
                'pump timed out after %.0f s: the worker did not finish '
                'in the window; the dispatcher was not delivered' % timeout)
        qapp.processEvents()
        time.sleep(0.01)


def _freePort():
    """A port nobody else holds right now."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


@contextlib.contextmanager
def serving(app):
    """The app served by uvicorn on a real loopback socket -- the shape
    the run takes, not the ASGI portal of `TestClient`. The server runs
    on a thread of its own event loop and the tests answer it as httpx,
    the way the page answers it."""
    port = _freePort()
    config = uvicorn.Config(app, host='127.0.0.1', port=port,
                            log_level='error')
    uv = uvicorn.Server(config)
    uv.install_signal_handlers = lambda: None

    def _serve():
        try:
            asyncio.run(uv.serve())
        except Exception:  # torn down at the end of the test
            pass

    thread = threading.Thread(target=_serve, daemon=True,
                              name='phase6-server')
    thread.start()
    deadline = time.monotonic() + 8.0
    while not uv.started and time.monotonic() < deadline:
        time.sleep(0.05)
    if not uv.started:
        raise RuntimeError('the server did not start on port %s' % port)
    try:
        yield 'http://127.0.0.1:%d' % port
    finally:
        uv.should_exit = True
        thread.join(timeout=4.0)


def _readJobStream(response, events, stamps, timeout=20.0):
    """The SSE events read off an open stream, up to and including the
    `job_completed` one: `events` takes (name, payload) in order,
    `stamps` the monotonic instants of their receipt -- a dict of lists,
    one list per event name, so the pin reads the FIRST receipt of the
    progress. The keepalive comments are skipped -- they are the
    stream's, not the session's. The deadline is checked on every line,
    keepalives included: a stream that goes silent still sends its
    keepalive every 5 s, so the loop wakes at least that often and a
    test that never reaches its event fails at the deadline instead of
    hanging on a connection that has nothing left to say."""
    block = []
    deadline = time.monotonic() + timeout
    for line in response.iter_lines():
        if time.monotonic() > deadline:
            break
        if line.startswith(':'):
            continue  # the keepalive comment -- the stream's, not the job's
        if line == '':
            if block:
                name, data = None, None
                for item in block:
                    if item.startswith('event: '):
                        name = item[len('event: '):]
                    elif item.startswith('data: '):
                        data = json.loads(item[len('data: '):])
                block = []
                events.append((name, data))
                stamps.setdefault(name, []).append(time.monotonic())
                if name == 'job_completed':
                    break
            continue
        block.append(line)


# ------------------------------------------------------------ the budget

def test_the_threshold_is_the_dispatcher_s_own_wait():
    """The threshold is the budget the dispatcher already carries -- no
    new constant is measured for it (the chantier's first decision). The
    production wait is the default of `GuiDispatcher.call`, and the
    behavioural tests below give it a value that is NOT this default, so
    the read of the option is told apart from the refusal a default
    would wear -- the way an options test has to be built."""
    default = inspect.signature(
        GuiDispatcher.call).parameters['timeout'].default
    assert default == 300.0, \
        'the production wait is the budget the threshold reads; a change ' \
        'to it is a change to the contract and is named here first'


def test_a_call_under_the_wait_answers_and_one_over_it_times_out(qapp):
    """The threshold is the wait a call is given, and nothing else: the
    same dispatcher, the same gesture shape, one non-default wait --
    a gesture that answers under it (0.05 s against 0.25 s) answers
    plainly, and one that outlives it (1.5 s) wears the timeout the
    loop turns into a job. Both gestures ran on the GUI thread -- the
    pumping one -- which is where the contract puts them."""
    core = CouplingCore()
    dispatcher = GuiDispatcher()
    box = {}
    WAIT = 0.25  # not the production wait: the option is what is read

    def _work():
        core.hold = 0.05
        box['fast'] = dispatcher.call(
            lambda: core.windowed_coupling(URI, PATH, PATH_B),
            timeout=WAIT)
        core.hold = 1.5
        try:
            dispatcher.call(
                lambda: core.windowed_coupling(URI, PATH, PATH_B),
                timeout=WAIT)
            box['timed_out'] = False
        except TimeoutError:
            box['timed_out'] = True
            box['timeout_at'] = time.monotonic()

    worker = threading.Thread(target=_work, daemon=True)
    worker.start()
    pumpUntil(qapp, lambda: not worker.is_alive())
    worker.join(timeout=5)

    assert box['fast'] == {'method': 'rolling', 'max': 0.9}, \
        'a gesture that answers under the wait answers plainly'
    assert box['timed_out'] is True, \
        'the wait that is not the default ran out on the gesture that ' \
        'outlives it'
    assert core.gestures == 2
    assert core.threadOf('gesture_entered') == threading.get_ident(), \
        'the gesture ran on the GUI thread (the pumping one)'
    assert box['timeout_at'] < core.lastAt('gesture_finished'), \
        'the wait ran out while the gesture was still on the thread'


# ------------------------------------------------------------ the started shape

def test_a_started_job_goes_on_on_the_gui_thread_and_closes_late(qapp):
    """The started shape on the real stack: the loop opens the job, the
    wait runs out while the gesture is on the GUI thread, and the caller
    is handed the started answer -- the gesture goes on and closes the
    job with its answer. And the GUI thread was never blocked by it:
    the guard's read of the held figures went behind the gesture in the
    queue (the loop asks it through the same dispatcher once the started
    answer is in), and it was served once the gesture finished -- in
    order, on the GUI thread, the way the queue always serves."""
    core = CouplingCore(hold=1.5)
    dispatcher = ShortWaitDispatcher()
    llm = ScriptedLLM([
        LLMResponse(tool_calls=[{'name': 'analyze_signal',
                                 'args': dict(COUPLING_CALL)}],
                    content=''),
        LLMResponse(content='Le calcul a dépassé le budget d\'attente : '
                            'le job le porte, et job_status en relira la '
                            'réponse.', tool_calls=None,
                    finish_reason='stop'),
    ])
    agent = AgentLoop(core=core, llm=llm, dispatcher=dispatcher,
                      main_window=None, api=None)
    agent.tools_mode = 'hide'
    full, finished = [], []
    # Direct, as `WebSession.runTurn` connects them: the slots touch no
    # widget, and a queued emission would be delivered on a thread whose
    # loop nothing runs.
    agent.fullLine.connect(full.append, Qt.DirectConnection)
    agent.askFinished.connect(finished.append, Qt.DirectConnection)

    def _work():
        agent.ask('couple les deux signaux', max_turns=8)

    worker = threading.Thread(target=_work, daemon=True)
    worker.start()
    # The pump goes on until the queue has served the guard's read too:
    # it was posted while the gesture still held the thread, so it is
    # served only once the gesture finished -- the condition waits for
    # it rather than racing it.
    pumpUntil(qapp,
              lambda: not worker.is_alive() and core.has('list_windows'))
    worker.join(timeout=5)

    joined = '\n'.join(full)
    assert finished == [None]
    assert 'REFUSAL' not in joined
    assert 'status=started' in joined
    assert 'job_id=' in joined
    # The wait ran out while the gesture was on the GUI thread: the
    # timeout is stamped between the gesture's own instants.
    assert dispatcher.timeouts, 'the wait never ran out'
    assert core.at('gesture_entered') < dispatcher.timeouts[0] \
        < core.lastAt('gesture_finished')
    assert core.threadOf('gesture_entered') == threading.get_ident(), \
        'the gesture ran on the GUI thread (the pumping one)'
    # The guard's read was served after the gesture -- in order, on the
    # GUI thread: the started gesture did not block it, it waited its
    # turn there.
    assert core.at('list_windows') > core.lastAt('gesture_finished')
    assert core.threadOf('list_windows') == threading.get_ident()
    # The job closed late, with the answer the gesture carried, and the
    # reports the writer took.
    records = list(core.jobs._jobs.values())
    assert len(records) == 1
    job = records[0]
    assert job['status'] == COMPLETED, \
        'the gesture went on on the GUI thread and closed its job'
    assert job['tool_name'] == 'windowed_coupling'
    assert job['result'] == {'method': 'rolling', 'max': 0.9}
    assert job['progress'] == 55
    assert job['message'] == 'the coupling is computed'


# ------------------------------------------------------------ the page, end to end

def test_the_page_reads_the_job_end_to_end_over_a_real_server(qapp,
                                                              tmp_path):
    """The whole path the page travels, over a real socket: the turn
    runs on a worker, the loop's gesture is kept on the GUI thread (the
    pumping one, under the session's loop carrying the short wait), the
    job opens and its moves travel the SSE stream -- received while the
    GUI thread is still inside the gesture, which is the transport
    never asking anything of it -- and `job_status` answers the record
    over the wire, figure lifted to the top. The page itself and the
    bundle its script tag asks for are served by the same server."""
    core = CouplingCore(hold=1.2)
    llm = ScriptedLLM([
        LLMResponse(tool_calls=[{'name': 'analyze_signal',
                                 'args': dict(COUPLING_CALL,
                                              figure_key=FIGURE_KEY)}],
                    content=''),
        LLMResponse(content='Le couplage est calculé ; sa réponse atterrit '
                            'dans le job, que job_status relit.',
                    tool_calls=None, finish_reason='stop'),
    ])
    session = WebSession(app=None, window=FakeWindow(), core=core,
                         client=llm, shots_dir=str(tmp_path / 'shots'),
                         max_turns=8)
    # The options test on the session's own loop: the wait the loop's
    # gestures are given is the one that decides -- here 0.3 s, not the
    # production 300, and the gesture (1.2 s) outlives it. The session's
    # own calls (the figure inventory, the end of the turn, the page's
    # own button) keep the dispatcher they were built with.
    short = ShortWaitDispatcher()
    session.agent.dispatcher = short

    with serving(buildApp(session)) as base:
        # The page, over the real socket: the Jobs section it draws the
        # cards in, and the bundle the defer tag asks for -- the served
        # answer, the one the browser would fetch.
        page = httpx.get(base + '/', timeout=10.0)
        assert page.status_code == 200
        assert 'jobsList' in page.text
        assert '<script src="/static/plotly.min.js" defer>' in page.text
        try:
            _plotlyJsPath()
            holds_bundle = True
        except ValueError:
            holds_bundle = False
        js = httpx.get(base + '/static/plotly.min.js', timeout=60.0)
        if holds_bundle:
            assert js.status_code == 200
            assert js.headers['content-type'].startswith(
                'application/javascript')
            assert len(js.content) > 1000
        else:
            assert js.status_code == 500
            assert 'pip install plotly' in js.json()['error']

        events, stamps = [], {}
        stream_ready = threading.Event()
        turn_done = threading.Event()
        turn_box, page_box = {}, {}

        def _page():
            client = httpx.Client(timeout=httpx.Timeout(30.0))
            try:
                with client.stream('GET', base + '/api/events') \
                        as response:
                    page_box['status'] = response.status_code
                    stream_ready.set()
                    _readJobStream(response, events, stamps)
            except BaseException as e:
                page_box['error'] = e
            finally:
                stream_ready.set()
            # The read of the record, once the turn is done: the session
            # runs a turn at a time, and the button waits its lock.
            turn_done.wait(timeout=20.0)
            job_id = list(core.jobs._jobs.values())[0]['job_id']
            try:
                page_box['read'] = client.post(
                    base + '/api/tool',
                    json={'name': 'job_status',
                          'args': {'job_id': job_id}})
            except BaseException as e:
                page_box['error'] = e
            finally:
                client.close()
                page_box['done'] = True

        def _turn():
            try:
                turn_box['record'] = session.runTurn(
                    'couple les deux signaux')
            except BaseException as e:
                turn_box['error'] = e
            finally:
                turn_done.set()

        page_worker = threading.Thread(target=_page, daemon=True,
                                       name='phase6-page')
        page_worker.start()
        assert stream_ready.wait(timeout=10.0), \
            'the event stream did not open'
        turn_worker = threading.Thread(target=_turn, daemon=True,
                                       name='phase6-turn')
        turn_worker.start()
        # The pump serves the GUI thread's queue for all of them: the
        # gesture, the guard's read, the end of the turn, and the
        # button's `job_status` -- the last one waits on this pump like
        # every call through the dispatcher.
        pumpUntil(qapp,
                  lambda: page_box.get('done') and turn_done.is_set(),
                  timeout=40.0)
        page_worker.join(timeout=5)
        turn_worker.join(timeout=5)

    # The stream carried the job's moves, in order, fielded by the
    # contract -- and no more: result and error stay in the registry.
    assert 'error' not in page_box, page_box.get('error')
    assert page_box['status'] == 200
    assert [name for name, _ in events] == \
        ['job_started', 'job_progress', 'job_progress', 'job_completed']
    for _name, payload in events:
        assert set(payload) == {'job_id', 'tool_name', 'status',
                                'progress', 'message', 'partial_data'}
        assert payload['tool_name'] == 'windowed_coupling'
    # The transport delivered the progress while the GUI thread was
    # inside the gesture: the feed and the route asked nothing of it.
    # That is the pin « the transport never blocks the GUI thread »,
    # read off the receipt stamps against the gesture's own instants.
    assert core.threadOf('gesture_entered') == threading.get_ident(), \
        'the gesture ran on the GUI thread (the pumping one)'
    assert core.at('gesture_entered') < min(stamps['job_progress']) \
        < core.lastAt('gesture_finished'), \
        'the progress was received while the gesture still held the ' \
        'GUI thread -- the transport did not wait on it'
    # The turn itself: answered, no refusal, the call in the transcript.
    assert 'error' not in turn_box, turn_box.get('error')
    record = turn_box['record']
    joined = '\n'.join(record['lines'])
    assert 'REFUSAL' not in joined
    assert 'analyze_signal' in joined
    # The job closed late, with the answer -- and the read over the wire
    # answers the record, the figure lifted to the top the way the
    # grounding reads it.
    records = list(core.jobs._jobs.values())
    assert len(records) == 1
    job = records[0]
    assert job['status'] == COMPLETED
    read = page_box['read']
    assert read.status_code == 200
    result = read.json()['result']
    assert result['status'] == COMPLETED
    assert result['tool_name'] == 'windowed_coupling'
    assert result['progress'] == 55
    assert result['message'] == 'the coupling is computed'
    assert result['result'] == {'method': 'rolling', 'max': 0.9,
                                'figure': FIGURE_KEY}
    assert result['figure'] == FIGURE_KEY