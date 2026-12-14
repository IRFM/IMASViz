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
"""The hybrid threshold: a long call that outlives the wait becomes a job.

Chantier « progression temps réel des appels MCP », phase 3b. The loop's
dispatch of a gesture of the long set (``_LONG_GESTURES``, one name today:
``windowed_coupling``) opens a job in the session's registry BEFORE the
call, and the wait on the other side of the ``GuiDispatcher`` is the
threshold -- nothing new is measured, and a call that answers under it is
the plain synchronous call it was before: job opened and closed with the
answer, nothing else moved. A call that runs the wait out is handed
``{'status': 'started', 'job_id': ...}`` instead of the timeout refusal
the same wait used to wear: the gesture goes on on the GUI thread, and
its answer lands in the registry where ``job_status`` reads it back.
The call is spelled the way the model is offered it --
``analyze_signal(action="coupling", ...)``, the gesture being a member of
the group -- and the job is opened for the GESTURE behind it, the record
``job_status`` answers by.

What is pinned, on stand-in cores and stand-in dispatchers -- the loop is
the unit under test here, no case and no GUI thread:

* the set and the signatures agree: every gesture declared long takes the
  ``progress`` keyword (the reports themselves are pinned by test_232);
* the fast shape: the answer stands, the claim on the figure it drew
  stands, and the job is closed with that answer;
* the timed-out shapes: the started answer and the job -- with the
  gesture going on and closing the job late, carrying the progress it
  was reported -- and the refusal shape, the job closing as ``error``;
* the refusal that lands before the gesture -- a parameter the tool does
  not take -- closes the job the loop opened, so no call of the set
  leaves a job standing at ``running`` forever;
* the grounding: a ``started`` answer grounds no figure claim -- the
  draw has not happened yet -- while the repeat guard still knows the
  call ran, and a call of no other kind opens no job, timeouts included;
* the page's own button path (``WebSession.callGesture``) reaches
  ``_dispatch`` with no job id, and runs the gesture plain.
"""

import threading
import time

import pytest

from imasviz.VizAgent.agent import AgentLoop, _LONG_GESTURES, _takesProgress
from imasviz.VizAgent.core import McpGuiCore
from imasviz.VizAgent.jobs import COMPLETED, ERROR, RUNNING, JobRegistry
from imasviz.VizAgent.llm_client import LLMResponse

from test_110_agent_loop import FakeDispatcher

# The offered spelling of the long gesture: `windowed_coupling` is a
# member of the `analyze_signal` group, not a tool of its own -- the loop
# opens the job for the GESTURE (`gestureOf`), and the model is answered
# in the vocabulary it was offered.
COUPLING_CALL = {'action': 'coupling',
                 'uri': 'imas:hdf5?path=/data/west/3/65930/0',
                 'path': 'magnetics.b_field_pol_probe[0].data',
                 'path_b': 'summary.global_quantities.ip'}
FIGURE_KEY = 'Plot1'


class JobCore:
    """The one long gesture of the contract on a stand-in, plus the two
    reads the loop's guards ask of a session: the standing figures
    (``list_windows``) and the job registry every job call lands in.

    The gesture records the ``progress`` writer it was handed, sleeps
    ``delay`` seconds before answering -- the shape of a call the wait
    runs out on -- reports the ``reports`` it carries once it wakes, and
    answers ``answer``; or raises ``error``, the refusal the job closes
    as. The reports are ``(percent, message)`` pairs, the shape the
    registry's ``progress`` takes.

    ``gate`` -- a ``threading.Event`` the gesture waits on before it
    reports -- is what makes the still-running shape deterministic: the
    test asserts the open job, sets the gate, and the gesture goes on.
    """

    def __init__(self, answer=None, error=None, reports=(), delay=0.0,
                 gate=None, held=()):
        self.jobs = JobRegistry()
        self.answer = dict(answer if answer is not None
                           else {'method': 'rolling', 'max': 0.9})
        self.error = error
        self.reports = tuple(reports)
        self.delay = delay
        self.gate = gate
        self.gestures = []
        self._open = set(held)

    def list_windows(self):
        return [{'kind': 'Plot', 'label': 'Plot %s' % k[4:], 'key': k,
                 'visible': True, 'cases': []} for k in sorted(self._open)]

    def windowed_coupling(self, uri, path, path_b, method='rolling',
                          figure_key=None, progress=None, **kwargs):
        self.gestures.append({'progress': progress})
        if self.gate is not None:
            self.gate.wait(timeout=10)
        elif self.delay:
            time.sleep(self.delay)
        if self.error is not None:
            raise ValueError(self.error)
        if progress is not None:
            for percent, message in self.reports:
                progress(percent, message)
        answer = dict(self.answer)
        if figure_key and 'figure' not in answer:
            answer['figure'] = figure_key
        return answer


class WaitedOutDispatcher:
    """The wait that ran out after the gesture went on and finished where
    it was put: the function runs to its end -- the job closes in the
    registry -- but the answer never comes back to the caller, which
    reads the timeout alone. A gesture that raises keeps its exception on
    the GUI thread with the answer: the waiter is gone, and the job is
    where the refusal lands."""

    def call(self, function, timeout=300.0):
        try:
            function()
        except Exception:
            pass  # the GUI thread carries it on; the wait is over
        raise TimeoutError(
            'The GUI thread did not answer in %.0f s; the gesture is still '
            'running there and must not be asked again.' % timeout)


class StillRunningDispatcher:
    """The real dispatcher's shape, with a short wait: the function runs
    on a thread of its own and the caller waits up to the wait for it --
    the long gesture does not answer in time, and the wait runs out with
    the gesture still on the thread; the fast read the guards ask for
    (``list_windows``) answers within it, the way it does on the GUI
    thread. Every thread it started is kept -- the guards make their own
    calls through the dispatcher, and the gesture's is the first."""

    WAIT = 0.2

    def __init__(self):
        self.threads = []

    def call(self, function, timeout=300.0):
        result = {}

        def run():
            try:
                result['value'] = function()
            except BaseException as error:
                result['error'] = error

        thread = threading.Thread(target=run, daemon=True)
        self.threads.append(thread)
        thread.start()
        thread.join(self.WAIT)
        if thread.is_alive():
            raise TimeoutError(
                'The GUI thread did not answer in %.0f s; the gesture is '
                'still running there and must not be asked again.'
                % timeout)
        if 'error' in result:
            raise result['error']
        return result.get('value')


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    """The loop reads the tools mode from the preference when it is not
    pinned; every test here pins it anyway -- the pattern test_143 keeps
    -- and ``HOME`` is pointed at the test's own folder so a preference a
    test leaves behind never reaches the user's real one."""
    monkeypatch.setenv('HOME', str(tmp_path))


def runTurn(core, responses, prompt, dispatcher=None, max_turns=12):
    """One scripted ask on a ``hide``-shape loop, with the transcript
    artifact (``fullLine``, which carries every line) and the finish of
    the loop captured: the stand-in LLM pops ``responses`` in order and
    ignores the re-anchor the loop hands it."""
    class ScriptedLLM:
        def __init__(self, queue):
            self.responses = list(queue)

        def chat(self, messages, tools=None, **kwargs):
            if not self.responses:
                raise AssertionError('ScriptedLLM: no more scripted '
                                     'responses')
            return self.responses.pop(0)

    agent = AgentLoop(core=core, llm=ScriptedLLM(responses),
                      dispatcher=dispatcher or FakeDispatcher(),
                      main_window=None, api=None)
    agent.tools_mode = 'hide'
    live, full, errors = [], [], []
    agent.transcriptLine.connect(live.append)
    agent.fullLine.connect(full.append)
    agent.askFinished.connect(errors.append)
    agent.ask(prompt, max_turns=max_turns)
    return {'live': live, 'full': full, 'finished': errors}


def _the_job(core):
    """The one job the turn opened -- the registry's record, the
    authority ``get`` answers and the events carry. The test reads the
    dict directly: the registry has no listing, and every turn here
    opens exactly one job (or none, which the count pins)."""
    records = list(core.jobs._jobs.values())
    assert len(records) == 1, \
        'the turn opened %d jobs, not one' % len(records)
    return records[0]


def _couplingCall(**extra):
    return LLMResponse(tool_calls=[
        {'name': 'analyze_signal', 'args': dict(COUPLING_CALL, **extra)}],
        content='')


# ------------------------------------------------------------ set and signature

def test_every_long_gesture_takes_the_progress_keyword():
    """``_LONG_GESTURES`` declares which gestures are kept as jobs; the
    signature is what decides how a call is built -- ``_runAsJob`` injects
    the ``progress`` writer only where the method takes one. A name
    declared long and not taking the keyword would fail here rather than
    answer a ``TypeError`` on every one of its calls, so the set and the
    gestures cannot drift apart."""
    assert _LONG_GESTURES, \
        'the set is the contract of the chantier; it is not empty today'
    for gesture in _LONG_GESTURES:
        method = getattr(McpGuiCore, gesture, None)
        assert method is not None, \
            '%s is declared long but the core does not hold it' % gesture
        assert _takesProgress(method), \
            '%s is declared long; its signature must take progress' % gesture
    # the signature decides, the set declares: a method without the
    # keyword answers False, and its calls stay plain
    def plain(uri):
        return uri
    assert _takesProgress(plain) is False


# ------------------------------------------------------------ the fast shape

def test_a_long_call_under_the_budget_answers_plainly_and_keeps_its_job(qapp):
    """The threshold is the dispatcher's wait, and a call that answers
    under it is the plain synchronous call it was before: the answer
    stands, the claim on the figure it drew stands on it, and the job --
    opened before the call like every call of the set -- is closed with
    that answer. Nothing else moved."""
    core = JobCore(held=(FIGURE_KEY,))
    out = runTurn(core, [
        _couplingCall(figure_key=FIGURE_KEY),
        LLMResponse(content='Le couplage est tracé sur %s.' % FIGURE_KEY,
                    tool_calls=None, finish_reason='stop'),
    ], 'couple les deux signaux')
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'REFUSAL' not in joined
    assert 'started' not in joined, \
        'a call under the wait is not handed the started shape'
    job = _the_job(core)
    assert job['status'] == COMPLETED
    assert job['tool_name'] == 'windowed_coupling'
    assert job['result'] == {'method': 'rolling', 'max': 0.9,
                             'figure': FIGURE_KEY}


# ------------------------------------------------------------ the timed-out shape

def test_a_long_call_that_outlives_the_wait_is_handed_a_job(qapp):
    """The wait ran out: the caller is not left with the timeout refusal
    the same wait used to wear and a gesture running with its answer
    nowhere to land -- it is handed the started shape, the job carries
    the id, and the gesture went on and closed the job with its answer."""
    core = JobCore()
    out = runTurn(core, [
        _couplingCall(),
        LLMResponse(content='Le calcul a dépassé le budget d\'attente : le '
                            'job le porte, et job_status en relira la '
                            'réponse.', tool_calls=None,
                    finish_reason='stop'),
    ], 'couple les deux signaux', dispatcher=WaitedOutDispatcher())
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'REFUSAL' not in joined
    assert 'status=started' in joined
    assert 'job_id=' in joined
    job = _the_job(core)
    assert job['status'] == COMPLETED, \
        'the gesture went on on the GUI thread and closed its job'
    assert job['result'] == {'method': 'rolling', 'max': 0.9}


def test_a_job_still_running_carries_the_progress_and_closes_late(qapp):
    """The wait ran out with the gesture still on the thread: the job
    stands open at ``running``, nothing reported yet -- and the gesture
    took the ``progress`` writer the job opened for it, reported through
    it, and closed the job with its answer when it finished. The record
    is mutated in place, so the same dict reads the late state."""
    gate = threading.Event()
    core = JobCore(reports=((15, 'reading the first series'),
                            (45, 'the coupling is computed')),
                   gate=gate)
    dispatcher = StillRunningDispatcher()
    out = runTurn(core, [
        _couplingCall(),
        LLMResponse(content='Le calcul est en cours ; sa réponse atterrira '
                            'dans le job.', tool_calls=None,
                    finish_reason='stop'),
    ], 'couple les deux signaux', dispatcher=dispatcher)
    assert out['finished'] == [None]
    job = _the_job(core)
    assert job['status'] == RUNNING
    assert job['progress'] is None, \
        'the gesture is held at the gate: nothing has been reported yet'
    gate.set()
    dispatcher.threads[0].join(timeout=10)
    assert callable(core.gestures[0]['progress']), \
        'the gesture was handed the writer, not left without one'
    assert job['status'] == COMPLETED
    assert job['progress'] == 45
    assert job['message'] == 'the coupling is computed'
    assert job['result'] == {'method': 'rolling', 'max': 0.9}


def test_a_refused_long_call_closes_its_job_with_the_reason(qapp):
    """A refusal is a close like any other: the job stands at ``error``,
    naming what stopped it -- and the caller still reads the started
    shape, because the wait ran out and the refusal travels on the
    registry rather than the timeout."""
    core = JobCore(error='the two series do not share one clock')
    out = runTurn(core, [
        _couplingCall(),
        LLMResponse(content='Le calcul a été refusé : les deux séries ne '
                            'partagent pas une horloge.',
                    tool_calls=None, finish_reason='stop'),
    ], 'couple les deux signaux', dispatcher=WaitedOutDispatcher())
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'status=started' in joined
    job = _the_job(core)
    assert job['status'] == ERROR
    assert 'clock' in job['error'], \
        'the job names the refusal that closed it: %s' % job['error']


def test_a_call_refused_before_the_gesture_closes_its_job(qapp):
    """The refusal that lands before the gesture -- a parameter the tool
    cannot do without -- never reaches ``_runAsJob``: the loop is what
    closes the job it opened, by the reason the refusal named, so no call
    of the set leaves a job standing at ``running`` forever."""
    core = JobCore()
    call = {k: v for k, v in COUPLING_CALL.items() if k != 'path_b'}
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'analyze_signal', 'args': call}],
                    content=''),
        LLMResponse(content='L\'appel a été refusé : il manque path_b.',
                    tool_calls=None, finish_reason='stop'),
    ], 'couple les deux signaux')
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'REFUSAL' in joined
    job = _the_job(core)
    assert job['status'] == ERROR
    assert 'path_b' in job['error'], \
        'the job names the refusal that closed it: %s' % job['error']


# ------------------------------------------------------------ the grounding

def test_a_started_call_grounded_no_figure_claim(qapp):
    """The started shape grounds no figure claim: the draw has not
    happened yet, so « j'ai tracé le couplage sur Plot1 » after a started
    call is a claim of work no call performed -- refused by name, and
    refused again on the second one. The job carries the figure, and
    ``job_status`` grounds it when the job closes."""
    core = JobCore(held=(FIGURE_KEY,))
    claim = 'J\'ai tracé le couplage sur %s.' % FIGURE_KEY
    out = runTurn(core, [
        _couplingCall(figure_key=FIGURE_KEY),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
        LLMResponse(content=claim, tool_calls=None, finish_reason='stop'),
    ], 'couple les deux signaux', dispatcher=WaitedOutDispatcher())
    assert out['finished'][0] is not None
    assert FIGURE_KEY in out['finished'][0], \
        'the refusal names the figure the claim stands on: %s' \
        % out['finished'][0]
    assert 'REFUSAL' in ' '.join(out['full'])


def test_a_second_identical_long_call_is_a_repeat_and_opens_no_job(qapp):
    """The repeat guard runs before the job opens: a started call is
    recorded as work this request ran, so a second identical call is
    refused as the repeat it is -- and opens no job of its own. The
    answer the first call left is the one a read takes back."""
    core = JobCore()
    out = runTurn(core, [
        _couplingCall(),
        _couplingCall(),
        LLMResponse(content='Le premier appel a déjà lancé le calcul ; sa '
                            'réponse atterrit dans le job.',
                    tool_calls=None, finish_reason='stop'),
    ], 'couple les deux signaux', dispatcher=WaitedOutDispatcher())
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'REFUSAL' in joined
    assert 'repeat' in joined
    records = list(core.jobs._jobs.values())
    assert len(records) == 1, \
        'the repeat was refused before any job opened'
    assert records[0]['status'] == COMPLETED


# ------------------------------------------------------------ the other calls

def test_a_call_that_is_not_a_long_one_still_wears_the_timeout_refusal(qapp):
    """The threshold is the set, not the dispatcher: a gesture that is
    not a long one opens no job, and a wait that runs out on it is the
    refusal it always was -- the started shape is for the set alone."""
    core = JobCore()
    out = runTurn(core, [
        LLMResponse(tool_calls=[{'name': 'list_windows', 'args': {}}],
                    content=''),
        LLMResponse(content='Voici les figures ouvertes.',
                    tool_calls=None, finish_reason='stop'),
    ], 'montre les figures', dispatcher=WaitedOutDispatcher())
    assert out['finished'] == [None]
    joined = ' '.join(out['full'])
    assert 'REFUSAL' in joined
    assert 'did not answer' in joined
    assert 'started' not in joined
    assert not core.jobs._jobs, \
        'a call of no other kind opens no job'


def test_the_page_button_path_runs_the_gesture_plain_and_opens_no_job(qapp):
    """``WebSession.callGesture`` -- the page's own button -- reaches
    ``_dispatch`` with no job id, and the gesture runs plain: no job is
    opened, the answer comes back whole. The job machinery is the loop's
    threshold, not the user's click."""
    core = JobCore()
    agent = AgentLoop(core=core, llm=None, dispatcher=None,
                      main_window=None, api=None)
    result = agent._dispatch('analyze_signal', dict(COUPLING_CALL),
                             requested_by='user')
    assert result == {'method': 'rolling', 'max': 0.9}
    assert not core.jobs._jobs