# Copyright holders : Commissariat à l'Energie Atomique et aux Energies Alternatives (CEA), France;
# and Laboratory for Engineering Design - LECAD, University of Ljubljana, Slovenia
# CEA and LECAD authorize the use of the METIS software under the CeCILL-C open source license https://cecill.info/licences/Licence_CeCILL-C_V1-en.html
# The terms and conditions of the CeCILL-C license are deemed to be accepted upon downloading the software and/or exercising any of the rights granted under this.
#
# ****************************************************
#     Authors L. Fleury, X. Li, D. Penko
# ****************************************************
"""The routes the page talks to: the agent streamed, the gestures answered.

One Starlette application, one `WebSession`. Every route is refused by name
where it cannot answer -- a refusal is a value the page prints, in the words
the application names, and never a silence the user has to guess at.

The agent's turn is a stream, not a reply: `POST /api/agent` answers a
`text/event-stream`, and the lines of the transcript come down as the loop
writes them, the images at the end. The loop itself runs on a thread of its
own (the LLM call takes seconds and the page must stay responsive while it
does), and the line it feeds into a queue is drained by the page -- the
same signal-into-worker pattern the REPL runs, read from the socket instead
of the console.

The long calls the loop keeps as jobs stream their progress the same way:
`GET /api/events` is a stream that never ends, the registry's events named
`job_started` / `job_progress` / `job_completed` / `job_error`, fanned out
by one drainer per session (`JobFeed`) so every open page gets every event
and a page that reconnects reads the job it missed the end of.

Every gesture of the core is answered by `POST /api/tool` through the
session's `callGesture`, which is the same call the agent makes: a named
refusal reads the same in the JSON the page shows and in the transcript a
turn leaves. Nothing here reaches the widgets directly -- the one that
reaches them is the `GuiDispatcher`, on the GUI thread.

The page draws with Plotly, and the bundle it draws with is the one the
node holds: `GET /static/plotly.min.js` serves `plotly/package_data/
plotly.min.js` off the installed plotly package -- no CDN (the page is
reached through a tunnel), no vendored copy in the repository -- and a
node without the package answers the named refusal as JSON.
"""

import asyncio
import base64
import json
import os
import queue
import threading
import time

from starlette.applications import Starlette
from starlette.responses import (FileResponse, JSONResponse, Response,
                                 StreamingResponse)
from starlette.routing import Route

_HERE = os.path.dirname(os.path.abspath(__file__))
_INDEX = os.path.join(_HERE, 'static', 'index.html')


def _default(o):
    """One value of a gesture's answer, made JSON.

    An array becomes its list, a scalar its number, a byte string its
    base64; whatever still cannot be told is told as it is named. The
    core's answers are mostly plain, but `get_signal` is the one that reads
    raw arrays, so the page gets the shape it drew, not a type error.
    """
    import numpy as np
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (bytes, bytearray)):
        return base64.b64encode(o).decode('ascii')
    return str(o)


def _jsonable(value):
    try:
        return json.loads(json.dumps(value, default=_default))
    except (TypeError, ValueError):
        return value if isinstance(value, str) else str(value)


# The fields of the event the stream carries -- the contract the page
# reads. `result` and `error` stay in the registry, where `job_status`
# answers them: the stream says what moved, the read says what it made.
_JOB_FIELDS = ('job_id', 'tool_name', 'status', 'progress', 'message',
               'partial_data')


def _jobPayload(event):
    """The six fields of the contract, off one registry event."""
    return {field: event.get(field) for field in _JOB_FIELDS}


def _offer(box, item):
    """One event to one stream's queue, dropping the oldest when the
    stream has fallen behind: the newest progress event carries the state
    of the job whole (the registry appends the state after the move), and
    a job that closed is worth more than the moves between two reads."""
    try:
        box.put_nowait(item)
    except queue.Full:
        try:
            box.get_nowait()
        except queue.Empty:
            pass
        try:
            box.put_nowait(item)
        except queue.Full:
            pass


def _plotlyJsPath():
    """The plotly.js bundle the installed plotly package carries.

    The page draws with the library the node holds, not a CDN copy: the
    plotly Python package bundles the full plotly.js under
    `package_data/plotly.min.js`, and serving it from there keeps the
    page off the network -- it is reached through a tunnel, where a CDN
    would not answer -- and the repository free of a four-megabyte
    vendored file. The refusal is named: no plotly, or no bundle in the
    package, is a sentence the page prints, the way every refusal here
    is. Resolved per ask, so the route is testable without the package.
    """
    try:
        import plotly
    except ImportError:
        raise ValueError(
            'plotly is not installed on this node: the page draws with the '
            'bundle the plotly package carries, and `pip install plotly` is '
            'what puts it there.')
    path = os.path.join(os.path.dirname(plotly.__file__),
                        'package_data', 'plotly.min.js')
    if not os.path.isfile(path):
        raise ValueError(
            'the installed plotly carries no plotly.min.js bundle: %s.'
            % path)
    return path


class JobFeed:
    """One session's job events, fanned out to every open stream.

    The registry is the source and `drain_events` is destructive: a
    stream that asked it directly would take the events away from every
    other stream of the same session, and an event drained by a stream
    whose page has gone away would be lost. So one drainer thread per
    feed asks the registry, and what comes is offered to every queue the
    open streams hold -- each page gets every event, and a stream that
    falls behind drops the oldest event rather than growing the registry
    around it.

    The drainer runs only while a stream is subscribed: with none, the
    events stay in the registry -- which is what lets a reconnecting
    page read the job it missed the end of.
    """

    POLL = 0.05   # seconds the idle drainer waits before asking again
    QUEUE = 500   # events one stream may fall behind before the oldest goes
    PING = 5.0    # seconds between the keepalive comments of an idle stream

    def __init__(self, registry):
        self._registry = registry
        self._lock = threading.Lock()
        self._subscribers = []
        self._seen = set()
        self._thread = None

    def subscribe(self):
        """One stream's queue, and the drainer started if none runs."""
        box = queue.Queue(maxsize=self.QUEUE)
        with self._lock:
            self._subscribers.append(box)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run,
                                                daemon=True)
                self._thread.start()
        return box

    def unsubscribe(self, box):
        with self._lock:
            if box in self._subscribers:
                self._subscribers.remove(box)

    def _run(self):
        from imasviz.VizAgent.jobs import COMPLETED, ERROR
        while True:
            with self._lock:
                # The check and the drain are one hold of the lock: a
                # subscriber that left before it left the events of its
                # job in the registry for the stream that comes back,
                # and a subscriber that arrived after it is named here.
                if not self._subscribers:
                    return
                events = self._registry.drain_events()
                targets = list(self._subscribers)
                named = [(self._name(event, COMPLETED, ERROR), event)
                         for event in events]
            for name, event in named:
                for box in targets:
                    _offer(box, (name, event))
            if not events:
                time.sleep(self.POLL)

    def _name(self, event, completed, error):
        """The name one registry event wears on the stream.

        The registry carries the state of the job, not the move that
        brought it: `running` is both the opening of a job and every
        move after it. The set of jobs this feed has already named is
        what tells the two apart -- the first event of a job is its
        start, and every event after it is a progress.
        """
        status = event['status']
        if status == completed:
            return 'job_completed'
        if status == error:
            return 'job_error'
        job_id = event['job_id']
        if job_id in self._seen:
            return 'job_progress'
        self._seen.add(job_id)
        return 'job_started'


def buildApp(session):
    """The one Starlette app of one `WebSession`, with every route.

    Each handler closes over the session the app was built for: one page,
    one session, the same bookkeeping the application sees on screen, which
    is the answer the tools panel and the *Windows* menu read.
    """
    # ---------------------------------------------------------------- the page

    async def index(request):
        if not os.path.isfile(_INDEX):
            return JSONResponse(
                {'error': 'the page is not where it is named: %s' % _INDEX},
                status_code=500)
        with open(_INDEX, 'r', encoding='utf-8') as f:
            # No cache: the page is a dev shell with its whole script inlined,
            # and it is edited in place. Served with no Cache-Control the
            # browser holds the copy it last fetched (an old notes section
            # whose `notesInit` names a variable the new one declares), and a
            # reload then reads `Uncaught ReferenceError: ... is not defined`
            # out of the console instead of the buttons it clicks. Revalidate
            # every load, the way the stream already does.
            return Response(
                f.read(), media_type='text/html; charset=utf-8',
                headers={'Cache-Control': 'no-cache, must-revalidate',
                         'Pragma': 'no-cache', 'Expires': '0'})

    # ------------------------------------------------------------- plotly.js

    async def plotlyJs(request):
        """The plotly.js bundle the page draws with, off the installed package.

        Served as `application/javascript` for the `defer` script tag the
        page holds; a node without the package answers the named refusal
        as JSON, and the page prints that sentence beside its Jobs
        section instead of drawing. The browser holds the copy it
        fetched -- a four-megabyte bundle is fetched once, not once per
        page load."""
        try:
            path = _plotlyJsPath()
        except ValueError as e:
            return JSONResponse({'error': str(e)}, status_code=500)
        return FileResponse(path, media_type='application/javascript',
                            headers={'Cache-Control': 'public, max-age=300'})

    # ------------------------------------------------------------------- health

    async def health(request):
        cases = _jsonable(session.dispatcher.call(session.core.list_cases))
        return JSONResponse({
            'ok': True,
            'version': _version(),
            'llm': session.llmFields(),
            'turns': len(session.turns),
            'cases': cases,
        })

    # -------------------------------------------------------------------- tools

    async def tools(request):
        from imasviz.VizAgent.tools import TOOLS
        return JSONResponse({
            'tools': [{
                'name': one['function']['name'],
                'description': one['function']['description'],
                'parameters': one['function']['parameters'],
            } for one in TOOLS],
        })

    # -------------------------------------------------------------------- agent

    async def runAgent(request):
        body = await request.json()
        prompt = (body or {}).get('prompt') or ''
        if not prompt.strip():
            return JSONResponse(
                {'error': 'no prompt: name what to ask.'}, status_code=400)

        out = queue.Queue()

        def worker():
            try:
                record = session.runTurn(prompt, onLine=lambda line: out.put(('line', line)))
                out.put(('done', record))
            except Exception as e:
                out.put(('error', str(e)))

        threading.Thread(target=worker, daemon=True).start()

        def stream():
            yield _sse('begin', {'prompt': prompt, 'turn': len(session.turns) + 1})
            while True:
                kind, payload = out.get()
                if kind == 'line':
                    yield _sse('line', {'text': payload})
                elif kind == 'done':
                    yield _sse('done', _turnEvent(payload))
                    break
                else:
                    yield _sse('done', {'error': payload})
                    break

        return StreamingResponse(
            stream(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    async def stopAgent(request):
        session.stop()
        return JSONResponse({'stop': 'asked; the loop stops at the next turn'})

    # ----------------------------------------------------------- job events

    feeds = {}

    def jobFeed():
        """The one feed of this session, built on the first stream that
        asks -- a core that keeps no jobs is refused by name before
        this is reached, so the registry is there by then."""
        if 'feed' not in feeds:
            feeds['feed'] = JobFeed(session.core.jobs)
        return feeds['feed']

    async def jobEvents(request):
        """The session's job events as a stream -- the progress of the
        long calls the loop keeps as jobs, named and fielded by the
        contract: `job_started`, `job_progress`, `job_completed`,
        `job_error`, each carrying `job_id`, `tool_name`, `status`,
        `progress`, `message` and `partial_data`.

        The stream is a view, not the source: the registry keeps the
        events while no stream listens, so a page that reconnects reads
        the job it missed the end of. The result and the error stay in
        the registry -- `job_status` answers them, and the grounding a
        figure needs is the read's, not the stream's."""
        if getattr(session.core, 'jobs', None) is None:
            return JSONResponse(
                {'error': 'this session keeps no jobs: its core holds no '
                          'job registry.'}, status_code=500)
        box = jobFeed().subscribe()

        async def stream():
            try:
                last_ping = time.monotonic()
                while True:
                    got = False
                    while True:
                        try:
                            name, event = box.get_nowait()
                        except queue.Empty:
                            break
                        got = True
                        yield _sse(name, _jsonable(_jobPayload(event)))
                    if not got:
                        # The keepalive comment: it keeps the connection
                        # warm through a proxy, and it is what lets the
                        # server notice a page that went away -- a dead
                        # stream stops taking events off the feed.
                        now = time.monotonic()
                        if now - last_ping >= JobFeed.PING:
                            last_ping = now
                            yield ': keepalive\n\n'
                    await asyncio.sleep(JobFeed.POLL)
            finally:
                jobFeed().unsubscribe(box)

        return StreamingResponse(
            stream(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    # --------------------------------------------------------------------- tool

    async def tool(request):
        body = await request.json()
        name = (body or {}).get('name')
        args = (body or {}).get('args') or {}
        if not name:
            return JSONResponse(
                {'error': 'no gesture name: name one from /api/tools.'},
                status_code=400)
        answer = session.callGesture(name, args)
        if answer['error'] is not None:
            return JSONResponse(answer, status_code=400)
        return JSONResponse({'name': name, 'result': _jsonable(answer['result'])})

    # -------------------------------------------------------------------- turns

    async def turnList(request):
        return JSONResponse({'turns': [_turnSummary(one) for one in session.turns]})

    async def turnOne(request):
        number = _turnNumber(request)
        record = next((one for one in session.turns if one['n'] == number), None)
        if record is None:
            return JSONResponse(
                {'error': 'no such turn: this session holds %d.'
                          % len(session.turns)}, status_code=404)
        return JSONResponse(record)

    async def shot(request):
        number = _turnNumber(request)
        record = next((one for one in session.turns if one['n'] == number), None)
        name = request.path_params['name']
        if record is None or name not in record['image_files']:
            return JSONResponse(
                {'error': 'no such image on turn %s: it holds %s'
                          % (number, record and record['image_files'] or [])},
                status_code=404)
        path = os.path.join(record['dir'], name)
        if not os.path.isfile(path):
            return JSONResponse({'error': 'the image is not on disk: %s' % name},
                                status_code=404)
        with open(path, 'rb') as f:
            return Response(f.read(), media_type='image/png')

    async def shotDelete(request):
        """Take one capture off the disk and off the turn's record.

        A turn the session does not hold is a 404, the way the read
        refuses it, and the refusals the session names -- a place where
        a file is named, an image the record does not hold, the file
        gone from disk -- are the 400s it reads back as a sentence.
        """
        number = _turnNumber(request)
        record = next((one for one in session.turns if one['n'] == number), None)
        if record is None:
            return JSONResponse(
                {'error': 'no such turn: this session holds %d.'
                          % len(session.turns)}, status_code=404)
        name = request.path_params['name']
        try:
            session.deleteShot(name, record)
        except ValueError as e:
            return JSONResponse({'error': str(e)}, status_code=400)
        return JSONResponse({
            'turn': number,
            'deleted': name,
            'remaining': record['image_files'],
        })

    # ------------------------------------------------------------------ reports

    async def reportList(request):
        # The names the reports folder holds, by name: whatever turn or
        # session wrote them (the page fills its section from this at
        # load and after every request, because the folder is where a
        # report either is or is not -- and the page names that folder,
        # so a report the user asked for that is not among these names
        # is one a tool did not write there). A subdirectory is not a
        # report: the listing keeps the files. The empty list while the
        # folder does not exist yet -- the state before the core's first
        # write, and the one a test points the session at a fresh HOME
        # for.
        folder = session.reportsFolder()
        names = [name for name in sorted(session.reportsOnDisk())
                 if name.endswith('.html')
                 and os.path.isfile(os.path.join(folder, name))]
        return JSONResponse({'folder': folder, 'reports': names})

    async def report(request):
        name = request.path_params['name']
        if os.sep in name or '/' in name or '\\' in name or name.startswith('.'):
            return JSONResponse(
                {'error': 'a report name is a file, not a place: name one.'},
                status_code=400)
        base = session.reportsFolder()
        path = os.path.realpath(os.path.join(base, name))
        if not path.startswith(base + os.sep) or not os.path.isfile(path):
            return JSONResponse(
                {'error': 'no such report: %r (the folder holds the ones '
                          'the core wrote).' % name}, status_code=404)
        with open(path, 'r', encoding='utf-8') as f:
            return Response(f.read(), media_type='text/html; charset=utf-8')

    # --------------------------------------------------------------------- /llm

    async def llmGet(request):
        return JSONResponse(session.llmFields())

    async def llmSet(request):
        body = await request.json()
        field = (body or {}).get('field')
        value = (body or {}).get('value')
        if field is None or value is None:
            return JSONResponse(
                {'error': 'name the field and its value: {field, value}.'},
                status_code=400)
        try:
            setLlmField(session, field, value)
        except ValueError as e:
            return JSONResponse({'error': str(e)}, status_code=400)
        return JSONResponse(session.llmFields())

    # ------------------------------------------------------------ transcript mode

    async def toolsModeGet(request):
        # The mode in force now -- pinned on this session if the user or
        # `/tools` asked this run, the preference otherwise (the panel,
        # the client and the page share the same file, and this reads the
        # same one).
        from imasviz.VizUtils import QVizPreferences
        return JSONResponse({'mode': _currentToolsMode(session),
                             'modes': list(QVizPreferences.AGENT_TOOLS_MODES)})

    async def toolsModeSet(request):
        body = await request.json()
        mode = (body or {}).get('mode')
        if mode is None:
            return JSONResponse(
                {'error': 'name the mode: {mode: hide | off | verbose}.'},
                status_code=400)
        try:
            setToolsMode(session, mode)
        except ValueError as e:
            return JSONResponse({'error': str(e)}, status_code=400)
        return JSONResponse({'mode': _currentToolsMode(session)})

    # ---------------------------------------------------------------- history

    async def history(request):
        # The one prompt history the whole application shares: a turn of the
        # panel, the client or this page is recallable here, and `new session`
        # cannot reach it. Newest first, capped by `limit` when it is named;
        # an empty list is an answer, as the panel's menu is empty before a
        # prompt has run, and a store that refuses to read is a 400, named.
        from imasviz.VizAgent.QVizPromptHistory import QVizPromptHistory
        limit = request.query_params.get('limit')
        if limit is not None:
            try:
                limit = int(limit)
            except (TypeError, ValueError):
                return JSONResponse(
                    {'error': 'limit must be a number: %r' % limit},
                    status_code=400)
        try:
            prompts = QVizPromptHistory.mostRecentFirst(limit)
        except ValueError as e:
            return JSONResponse({'error': str(e)}, status_code=400)
        return JSONResponse({'prompts': prompts})

    return Starlette(routes=[
        Route('/', index),
        Route('/static/plotly.min.js', plotlyJs, methods=['GET']),
        Route('/api/health', health, methods=['GET']),
        Route('/api/tools', tools, methods=['GET']),
        Route('/api/agent', runAgent, methods=['POST']),
        Route('/api/agent/stop', stopAgent, methods=['POST']),
        Route('/api/events', jobEvents, methods=['GET']),
        Route('/api/tool', tool, methods=['POST']),
        Route('/api/turns', turnList, methods=['GET']),
        Route('/api/turns/{n}', turnOne, methods=['GET']),
        Route('/api/turns/{n}/shots/{name}', shot, methods=['GET']),
        Route('/api/history', history, methods=['GET']),
        Route('/api/turns/{n}/shots/{name}', shotDelete, methods=['DELETE']),
        Route('/api/reports', reportList, methods=['GET']),
        Route('/api/reports/{name}', report, methods=['GET']),
        Route('/api/llm', llmGet, methods=['GET']),
        Route('/api/llm', llmSet, methods=['POST']),
        Route('/api/tools_mode', toolsModeGet, methods=['GET']),
        Route('/api/tools_mode', toolsModeSet, methods=['POST']),
    ])


# --------------------------------------------------------------------- helpers

def _version():
    try:
        from imasviz.VizUtils import QVizGlobalValues
        return QVizGlobalValues.IMAS_VIZ_VERSION
    except Exception:
        return 'unknown'


def _turnNumber(request):
    raw = request.path_params['n']
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError('turn %r is not a number' % raw)


def _turnEvent(record):
    """The `done` event: what the page renders, and where the history holds it.

    `reports` is the record's own: the names the reports folder did not
    hold before the turn and holds after it -- the page fills the Reports
    section from it, the way it fills the images from `images`."""
    return {'turn': record['n'],
            'prompt': record['prompt'],
            'error': record['error'],
            'dir': record['dir'],
            'refusals': record['refusals'],
            'images': record['images'],
            # The address of every picture of this turn -- the page's
            # Focus and Screenshot buttons take that name to
            # manage_window(action="focus") and get_screenshot.
            'image_windows': record.get('image_windows', []),
            # The windows this turn closed for good: the page drops the
            # cards they named from its gallery, so a close the loop did
            # is not a figure the page keeps under the reader's eyes
            # while the transcript says it is closed.
            'closed': record.get('closed') or [],
            'reports': record.get('reports') or []}


def _turnSummary(record):
    """One line of the turn list, with the pictures and their addresses.

    `image_windows` is what the page rebuilds its gallery from on load:
    every picture of every turn, with the name the buttons send to
    `manage_window(action="focus")` and `get_screenshot` -- the pictures
    are on disk under
    the turn's `dir`, and `/api/turns/{n}/shots/{name}` serves them.
    """
    return {'n': record['n'],
            'prompt': record['prompt'],
            'error': record['error'],
            'image_files': record['image_files'],
            'image_windows': record.get('image_windows', []),
            'reports': record.get('reports') or [],
            'dir': record['dir']}


def _sse(event, payload):
    """One line of the stream, in the shape the page parses: `event:` and
    a single `data:` line holding JSON -- so a newline in a transcript
    line cannot split the block the reader is between."""
    return 'event: %s\ndata: %s\n\n' % (event, json.dumps(payload))


def setLlmField(session, field, value):
    """Set one of the /llm fields, on the session and, for the three the
    GUI reads too, in the one preferences file it and the REPL share.

    The rules are the REPL's, imported rather than recopied: a field the
    client does not answer, an endpoint that is not an http URL, and each
    number it rejects, are refused by name.
    """
    from imasviz.VizUtils import QVizPreferences
    from viz_cli.commands import LLM_FIELDS, LLM_FILE_FIELDS

    if field not in LLM_FIELDS:
        raise ValueError(
            'this client does not answer the field "%s": its fields are %s.'
            % (field, ', '.join(LLM_FIELDS)))

    if field == 'endpoint':
        if not value.startswith(('http://', 'https://')):
            raise ValueError('%r is not an endpoint: name it as '
                             'http://host:port/v1.' % value)
        persist = LLM_FILE_FIELDS['endpoint']
        QVizPreferences.persist(**{persist: value})
        setattr(QVizPreferences, persist, value)
        session.client.apply()
    elif field == 'model':
        kept = '' if value == 'auto' else value
        persist = LLM_FILE_FIELDS['model']
        QVizPreferences.persist(**{persist: kept})
        setattr(QVizPreferences, persist, kept)
        session.client.apply()
    elif field == 'key':
        persist = LLM_FILE_FIELDS['key']
        QVizPreferences.persist(**{persist: value})
        setattr(QVizPreferences, persist, value)
        session.client.apply()
    elif field == 'max_turns':
        number = _number(field, value, min=1)
        session.max_turns = number
    elif field == 'temperature':
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError('%r is not a temperature: name it as a number.'
                             % value)
        if not 0.0 <= number <= 2.0:
            raise ValueError('%s is outside 0 to 2, the range the endpoints '
                             'here take.' % value)
        session.client.temperature = number
    elif field == 'max_tokens':
        session.client.max_tokens = _number(field, value, min=1)


def _number(field, value, min=1):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError('%r is not a number for %s: name it as an integer.'
                         % (value, field))
    if number < min:
        raise ValueError('%s is outside the range the loop takes: %d and up.'
                         % (value, min))
    return number


def _currentToolsMode(session):
    """The transcript mode in force for this session: the one pinned on its
    loop when it is (`/tools` or a set asked this run), the preference
    otherwise. Reading the same file the panel and the CLI write is what
    keeps the three sides answering the same mode to a reader asking."""
    agent = getattr(session, 'agent', None)
    if agent is not None and getattr(agent, 'tools_mode', None) is not None:
        return agent.tools_mode
    from imasviz.VizUtils import QVizPreferences
    return QVizPreferences.AgentToolsMode


def setToolsMode(session, mode):
    """Set the mode a turn wears: the three names the panel and the CLI take
    (anything else is refused by name), pinned on this session's loop (the
    very next turn of it wears it) and in the preferences file the panel
    and the CLI read too -- one mode, the same three surfaces. The mode of
    the live view: it is never what the on-disk `transcript.txt` wears,
    which stays the full render the `fullLine` leaves there.
    """
    from imasviz.VizUtils import QVizPreferences
    try:
        mode = QVizPreferences.toolsMode(mode)
    except ValueError as e:
        raise ValueError(str(e))
    session.agent.tools_mode = mode
    QVizPreferences.persist(AgentToolsMode=mode)
